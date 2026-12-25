from __future__ import annotations

import base64
import hashlib
import json
import os
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from cryptography.fernet import Fernet, InvalidToken

from app.config import DATA_DIR

DB_PATH = DATA_DIR / "neuron.db"
KEY_PATH = DATA_DIR / ".db_key"
_DB_LOCK = threading.RLock()
_FERNET_CACHE: Optional[Fernet] = None


def _get_fernet() -> Fernet:
    global _FERNET_CACHE
    if _FERNET_CACHE is not None:
        return _FERNET_CACHE

    env_key = os.getenv("DB_ENCRYPTION_KEY", "").strip()
    if env_key:
        try:
            _FERNET_CACHE = Fernet(env_key.encode("utf-8"))
        except ValueError:
            derived = base64.urlsafe_b64encode(hashlib.sha256(env_key.encode("utf-8")).digest())
            _FERNET_CACHE = Fernet(derived)
        return _FERNET_CACHE

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    if KEY_PATH.exists():
        raw_key = KEY_PATH.read_bytes().strip()
    else:
        raw_key = Fernet.generate_key()
        KEY_PATH.write_bytes(raw_key)
        try:
            os.chmod(KEY_PATH, 0o600)
        except Exception:
            pass

    _FERNET_CACHE = Fernet(raw_key)
    return _FERNET_CACHE


def encrypt_text(plain: str) -> str:
    if plain is None:
        plain = ""
    return _get_fernet().encrypt(str(plain).encode("utf-8")).decode("ascii")


def decrypt_text(token: str, fallback: str = "") -> str:
    if not token:
        return fallback
    try:
        return _get_fernet().decrypt(token.encode("ascii")).decode("utf-8")
    except (InvalidToken, Exception):
        return fallback


def hash_session_token(raw_token: str) -> str:
    return hashlib.sha256((raw_token or "").encode("utf-8")).hexdigest()


def get_conn() -> sqlite3.Connection:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH), timeout=15.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode = WAL;")
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA busy_timeout = 5000;")
    return conn


def init_db() -> None:
    with _DB_LOCK:
        _get_fernet()
        conn = get_conn()
        try:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS users (
                    username TEXT PRIMARY KEY,
                    display_name TEXT NOT NULL,
                    role TEXT NOT NULL DEFAULT 'user',
                    password_hash TEXT NOT NULL,
                    salt TEXT NOT NULL,
                    disabled INTEGER NOT NULL DEFAULT 0,
                    created_at INTEGER NOT NULL,
                    last_login_at INTEGER NOT NULL
                );

                CREATE TABLE IF NOT EXISTS sessions (
                    token_hash TEXT PRIMARY KEY,
                    username TEXT NOT NULL,
                    created_at INTEGER NOT NULL,
                    expires_at INTEGER NOT NULL,
                    FOREIGN KEY (username) REFERENCES users(username) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS chats (
                    id TEXT PRIMARY KEY,
                    owner TEXT NOT NULL,
                    title_enc TEXT NOT NULL,
                    custom_title INTEGER NOT NULL DEFAULT 0,
                    created_at INTEGER NOT NULL,
                    updated_at INTEGER NOT NULL,
                    FOREIGN KEY (owner) REFERENCES users(username) ON DELETE CASCADE
                );
                CREATE INDEX IF NOT EXISTS idx_chats_owner_updated ON chats(owner, updated_at DESC);

                CREATE TABLE IF NOT EXISTS messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    chat_id TEXT NOT NULL,
                    role TEXT NOT NULL,
                    content_enc TEXT NOT NULL,
                    meta_json_enc TEXT NOT NULL,
                    created_at INTEGER NOT NULL,
                    FOREIGN KEY (chat_id) REFERENCES chats(id) ON DELETE CASCADE
                );
                CREATE INDEX IF NOT EXISTS idx_messages_chat ON messages(chat_id, id ASC);

                CREATE TABLE IF NOT EXISTS memories (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    owner TEXT NOT NULL,
                    fact_enc TEXT NOT NULL,
                    created_at INTEGER NOT NULL,
                    FOREIGN KEY (owner) REFERENCES users(username) ON DELETE CASCADE
                );
                CREATE INDEX IF NOT EXISTS idx_memories_owner ON memories(owner, id ASC);

                CREATE TABLE IF NOT EXISTS app_meta (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS files (
                    id TEXT PRIMARY KEY,
                    owner TEXT,
                    original_name TEXT NOT NULL,
                    stored_path TEXT NOT NULL,
                    kind TEXT NOT NULL,
                    extension TEXT NOT NULL,
                    mime_type TEXT NOT NULL,
                    size_bytes INTEGER NOT NULL,
                    summary TEXT NOT NULL,
                    is_scanned INTEGER NOT NULL DEFAULT 0,
                    parsed_enc TEXT NOT NULL,
                    uploaded_at INTEGER NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_files_owner ON files(owner, uploaded_at DESC);

                CREATE TABLE IF NOT EXISTS generated_files (
                    id TEXT PRIMARY KEY,
                    owner TEXT,
                    kind TEXT NOT NULL,
                    label TEXT NOT NULL,
                    title TEXT NOT NULL,
                    filename TEXT NOT NULL,
                    mime_type TEXT NOT NULL,
                    stored_path TEXT NOT NULL,
                    size_bytes INTEGER NOT NULL,
                    summary TEXT NOT NULL,
                    created_at INTEGER NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_gen_owner ON generated_files(owner, created_at DESC);

                CREATE TABLE IF NOT EXISTS audit_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    actor TEXT NOT NULL,
                    action TEXT NOT NULL,
                    detail TEXT NOT NULL,
                    created_at INTEGER NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_audit_time ON audit_logs(created_at DESC);

                CREATE TABLE IF NOT EXISTS usage_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT NOT NULL,
                    kind TEXT NOT NULL DEFAULT 'chat',
                    day_key TEXT NOT NULL,
                    created_at INTEGER NOT NULL,
                    FOREIGN KEY (username) REFERENCES users(username) ON DELETE CASCADE
                );
                CREATE INDEX IF NOT EXISTS idx_usage_user_day ON usage_logs(username, day_key);

                CREATE TABLE IF NOT EXISTS reminders (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    owner TEXT NOT NULL,
                    text_enc TEXT NOT NULL,
                    due_at INTEGER NOT NULL,
                    done INTEGER NOT NULL DEFAULT 0,
                    created_at INTEGER NOT NULL,
                    FOREIGN KEY (owner) REFERENCES users(username) ON DELETE CASCADE
                );
                CREATE INDEX IF NOT EXISTS idx_reminders_owner ON reminders(owner, done, due_at ASC);
                """
            )
            # Safe additive schema upgrades for existing neuron.db files
            _ensure_column(conn, "users", "daily_limit", "INTEGER NOT NULL DEFAULT 0")
            _ensure_column(conn, "users", "chat_lock_hash", "TEXT NOT NULL DEFAULT ''")
            _ensure_column(conn, "users", "chat_lock_salt", "TEXT NOT NULL DEFAULT ''")
            _ensure_column(conn, "chats", "pinned", "INTEGER NOT NULL DEFAULT 0")
            _ensure_column(conn, "chats", "locked", "INTEGER NOT NULL DEFAULT 0")
            conn.commit()
            _migrate_legacy_json(conn)
        finally:
            conn.close()


def _ensure_column(conn: sqlite3.Connection, table: str, column: str, col_def: str) -> None:
    existing = {r["name"] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()}
    if column not in existing:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {col_def}")


def _migrate_legacy_json(conn: sqlite3.Connection) -> None:
    now = int(time.time())

    # 1. auth.json -> users + sessions
    auth_json = DATA_DIR / "auth.json"
    if auth_json.exists():
        try:
            data = json.loads(auth_json.read_text(encoding="utf-8"))
            for u in (data.get("users") or {}).values():
                conn.execute(
                    """
                    INSERT OR IGNORE INTO users
                        (username, display_name, role, password_hash, salt, disabled, created_at, last_login_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        u["username"],
                        u.get("display_name") or u["username"],
                        u.get("role", "user"),
                        u["password_hash"],
                        u["salt"],
                        1 if u.get("disabled") else 0,
                        int(u.get("created_at") or now),
                        int(u.get("last_login_at") or now),
                    ),
                )
            for raw_tok, sess in (data.get("sessions") or {}).items():
                if int(sess.get("expires_at") or 0) > now and sess.get("username"):
                    conn.execute(
                        "INSERT OR IGNORE INTO sessions (token_hash, username, created_at, expires_at) VALUES (?, ?, ?, ?)",
                        (hash_session_token(raw_tok), sess["username"], now, int(sess["expires_at"])),
                    )
            conn.commit()
            auth_json.rename(DATA_DIR / "auth.json.migrated.bak")
            print("[NEURON DB] Migrated auth.json -> neuron.db", flush=True)
        except Exception as e:
            print(f"[NEURON DB] auth.json migration warning: {e}", flush=True)

    # 2. memory.json -> app_meta + memories
    mem_json = DATA_DIR / "memory.json"
    if mem_json.exists():
        try:
            data = json.loads(mem_json.read_text(encoding="utf-8"))
            creator = str(data.get("creator") or "Karan Kumar").strip()
            conn.execute(
                "INSERT OR IGNORE INTO app_meta (key, value) VALUES (?, ?)",
                ("creator", creator),
            )
            by_user = data.get("by_user") or {}
            # Migrate any top-level items to the first admin if present
            if not by_user and data.get("items"):
                admin_row = conn.execute("SELECT username FROM users WHERE role='admin' ORDER BY created_at LIMIT 1").fetchone()
                if admin_row:
                    by_user[admin_row["username"]] = data["items"]
            for uname, items in by_user.items():
                exists_user = conn.execute("SELECT 1 FROM users WHERE username=?", (uname,)).fetchone()
                if not exists_user:
                    continue
                cnt = conn.execute("SELECT COUNT(*) FROM memories WHERE owner=?", (uname,)).fetchone()[0]
                if cnt == 0:
                    for fact in (items or []):
                        s = str(fact or "").strip()
                        if s:
                            conn.execute(
                                "INSERT INTO memories (owner, fact_enc, created_at) VALUES (?, ?, ?)",
                                (uname, encrypt_text(s), now),
                            )
            conn.commit()
            mem_json.rename(DATA_DIR / "memory.json.migrated.bak")
            print("[NEURON DB] Migrated memory.json -> neuron.db", flush=True)
        except Exception as e:
            print(f"[NEURON DB] memory.json migration warning: {e}", flush=True)

    # 3. files.json -> files (chunks/preview encrypted!)
    files_json = DATA_DIR / "files.json"
    if files_json.exists():
        try:
            reg = json.loads(files_json.read_text(encoding="utf-8"))
            for fid, entry in (reg or {}).items():
                parsed_payload = {
                    "chunks": entry.get("chunks") or [],
                    "preview": entry.get("preview") or "",
                    "sheets": entry.get("sheets") or [],
                    "page_count": entry.get("page_count"),
                    "width": entry.get("width"),
                    "height": entry.get("height"),
                }
                conn.execute(
                    """
                    INSERT OR IGNORE INTO files
                        (id, owner, original_name, stored_path, kind, extension, mime_type, size_bytes, summary, is_scanned, parsed_enc, uploaded_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        fid,
                        entry.get("owner"),
                        entry.get("original_name", "file"),
                        entry.get("stored_path", ""),
                        entry.get("kind", "text"),
                        entry.get("extension", ""),
                        entry.get("mime_type", "application/octet-stream"),
                        int(entry.get("size_bytes") or 0),
                        entry.get("summary", ""),
                        1 if entry.get("is_scanned") else 0,
                        encrypt_text(json.dumps(parsed_payload, ensure_ascii=False)),
                        int(entry.get("uploaded_at") or now),
                    ),
                )
            conn.commit()
            files_json.rename(DATA_DIR / "files.json.migrated.bak")
            print("[NEURON DB] Migrated files.json -> neuron.db", flush=True)
        except Exception as e:
            print(f"[NEURON DB] files.json migration warning: {e}", flush=True)

    # 4. generated.json -> generated_files
    gen_json = DATA_DIR / "generated.json"
    if gen_json.exists():
        try:
            reg = json.loads(gen_json.read_text(encoding="utf-8"))
            for gid, entry in (reg or {}).items():
                conn.execute(
                    """
                    INSERT OR IGNORE INTO generated_files
                        (id, owner, kind, label, title, filename, mime_type, stored_path, size_bytes, summary, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        gid,
                        entry.get("owner"),
                        entry.get("kind", "pdf"),
                        entry.get("label", "Document"),
                        entry.get("title", "Document"),
                        entry.get("filename", "file"),
                        entry.get("mime_type", "application/octet-stream"),
                        entry.get("stored_path", ""),
                        int(entry.get("size_bytes") or 0),
                        entry.get("summary", ""),
                        int(entry.get("created_at") or now),
                    ),
                )
            conn.commit()
            gen_json.rename(DATA_DIR / "generated.json.migrated.bak")
            print("[NEURON DB] Migrated generated.json -> neuron.db", flush=True)
        except Exception as e:
            print(f"[NEURON DB] generated.json migration warning: {e}", flush=True)


# ---------------------------------------------------------------------------
# Audit Log
# ---------------------------------------------------------------------------
def log_event(actor: str, action: str, detail: str = "") -> None:
    with _DB_LOCK:
        conn = get_conn()
        try:
            conn.execute(
                "INSERT INTO audit_logs (actor, action, detail, created_at) VALUES (?, ?, ?, ?)",
                ((actor or "system")[:64], action[:64], (detail or "")[:300], int(time.time())),
            )
            conn.commit()
        finally:
            conn.close()


def get_db_stats_and_logs(log_limit: int = 30) -> Dict[str, Any]:
    with _DB_LOCK:
        conn = get_conn()
        try:
            counts = {
                tbl: conn.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0]
                for tbl in ("users", "sessions", "chats", "messages", "memories", "files", "generated_files", "reminders", "usage_logs", "audit_logs")
            }
            logs = [
                dict(row)
                for row in conn.execute(
                    "SELECT id, actor, action, detail, created_at FROM audit_logs ORDER BY id DESC LIMIT ?",
                    (log_limit,),
                ).fetchall()
            ]
        finally:
            conn.close()

    return {
        "db_file": DB_PATH.name,
        "encrypted": True,
        "encryption_algo": "Fernet (AES-128-CBC + HMAC-SHA256)",
        "password_hash": "PBKDF2-HMAC-SHA256 (210k rounds)",
        "size_bytes": DB_PATH.stat().st_size if DB_PATH.exists() else 0,
        "signup_open": db_is_signup_open(),
        "counts": counts,
        "recent_logs": logs,
    }


# ---------------------------------------------------------------------------
# Global Settings (Signup Open/Invite-Only) & Online Safe DB Backup
# ---------------------------------------------------------------------------
def db_get_meta(key: str, default: str = "") -> str:
    with _DB_LOCK:
        conn = get_conn()
        try:
            row = conn.execute("SELECT value FROM app_meta WHERE key=?", (key,)).fetchone()
            return str(row["value"]) if row else default
        finally:
            conn.close()


def db_set_meta(key: str, value: str) -> None:
    with _DB_LOCK:
        conn = get_conn()
        try:
            conn.execute(
                "INSERT INTO app_meta (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (key, str(value)),
            )
            conn.commit()
        finally:
            conn.close()


def db_is_signup_open() -> bool:
    return db_get_meta("signup_open", "1") != "0"


def db_set_signup_open(is_open: bool) -> bool:
    db_set_meta("signup_open", "1" if is_open else "0")
    return is_open


def db_create_backup_file(out_path: Path) -> Path:
    """Create a consistent SQLite snapshot using the online backup API (safe in WAL mode)."""
    with _DB_LOCK:
        src = get_conn()
        dst = sqlite3.connect(str(out_path))
        try:
            src.backup(dst)
        finally:
            dst.close()
            src.close()
    return out_path


# ---------------------------------------------------------------------------
# Usage Quotas & Reminders
# ---------------------------------------------------------------------------
def _today_key() -> str:
    return time.strftime("%Y-%m-%d", time.localtime())


def db_get_usage_today(username: str) -> int:
    with _DB_LOCK:
        conn = get_conn()
        try:
            return int(
                conn.execute(
                    "SELECT COUNT(*) FROM usage_logs WHERE username=? AND day_key=?",
                    (username, _today_key()),
                ).fetchone()[0]
            )
        finally:
            conn.close()


def db_get_user_daily_limit(username: str) -> int:
    with _DB_LOCK:
        conn = get_conn()
        try:
            row = conn.execute("SELECT daily_limit, role FROM users WHERE username=?", (username,)).fetchone()
            if not row or row["role"] == "admin":
                return 0  # Admin is always unlimited
            return int(row["daily_limit"] or 0)
        finally:
            conn.close()


def db_record_usage(username: str, kind: str = "chat") -> None:
    with _DB_LOCK:
        conn = get_conn()
        try:
            conn.execute(
                "INSERT INTO usage_logs (username, kind, day_key, created_at) VALUES (?, ?, ?, ?)",
                (username, kind[:20], _today_key(), int(time.time())),
            )
            conn.commit()
        finally:
            conn.close()


def db_add_memory(username: str, fact: str) -> bool:
    clean = str(fact or "").strip()[:280]
    if not clean:
        return False
    existing = db_get_memories(username)
    if any(x.lower() == clean.lower() for x in existing):
        return False
    with _DB_LOCK:
        conn = get_conn()
        try:
            if len(existing) >= 60:
                oldest = conn.execute("SELECT id FROM memories WHERE owner=? ORDER BY id ASC LIMIT 1", (username,)).fetchone()
                if oldest:
                    conn.execute("DELETE FROM memories WHERE id=?", (oldest["id"],))
            conn.execute(
                "INSERT INTO memories (owner, fact_enc, created_at) VALUES (?, ?, ?)",
                (username, encrypt_text(clean), int(time.time())),
            )
            conn.commit()
            return True
        finally:
            conn.close()


def db_add_reminder(owner: str, text: str, due_at: int) -> Dict[str, Any]:
    clean = str(text or "").strip()[:240]
    now = int(time.time())
    with _DB_LOCK:
        conn = get_conn()
        try:
            cur = conn.execute(
                "INSERT INTO reminders (owner, text_enc, due_at, done, created_at) VALUES (?, ?, ?, 0, ?)",
                (owner, encrypt_text(clean), int(due_at), now),
            )
            conn.commit()
            return {"id": cur.lastrowid, "text": clean, "due_at": int(due_at), "done": False, "created_at": now}
        finally:
            conn.close()


def db_list_reminders(owner: str) -> List[Dict[str, Any]]:
    with _DB_LOCK:
        conn = get_conn()
        try:
            rows = conn.execute(
                "SELECT id, text_enc, due_at, done, created_at FROM reminders WHERE owner=? ORDER BY done ASC, due_at ASC LIMIT 50",
                (owner,),
            ).fetchall()
            return [
                {
                    "id": r["id"],
                    "text": decrypt_text(r["text_enc"], ""),
                    "due_at": int(r["due_at"]),
                    "done": bool(r["done"]),
                    "created_at": int(r["created_at"]),
                }
                for r in rows
            ]
        finally:
            conn.close()


def db_update_reminder(owner: str, reminder_id: int, done: bool) -> bool:
    with _DB_LOCK:
        conn = get_conn()
        try:
            cur = conn.execute(
                "UPDATE reminders SET done=? WHERE id=? AND owner=?",
                (1 if done else 0, reminder_id, owner),
            )
            conn.commit()
            return cur.rowcount > 0
        finally:
            conn.close()


def db_delete_reminder(owner: str, reminder_id: int) -> bool:
    with _DB_LOCK:
        conn = get_conn()
        try:
            cur = conn.execute("DELETE FROM reminders WHERE id=? AND owner=?", (reminder_id, owner))
            conn.commit()
            return cur.rowcount > 0
        finally:
            conn.close()


# ---------------------------------------------------------------------------
# App Meta & Per-User Encrypted Memories
# ---------------------------------------------------------------------------
def db_get_creator() -> str:
    with _DB_LOCK:
        conn = get_conn()
        try:
            row = conn.execute("SELECT value FROM app_meta WHERE key='creator'").fetchone()
            return str(row["value"]).strip() if row else "Karan Kumar"
        finally:
            conn.close()


def db_set_creator(name: str) -> str:
    clean = str(name or "Karan Kumar").strip()[:80] or "Karan Kumar"
    with _DB_LOCK:
        conn = get_conn()
        try:
            conn.execute(
                "INSERT INTO app_meta (key, value) VALUES ('creator', ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (clean,),
            )
            conn.commit()
            return clean
        finally:
            conn.close()


def db_get_memories(username: str) -> List[str]:
    with _DB_LOCK:
        conn = get_conn()
        try:
            rows = conn.execute("SELECT fact_enc FROM memories WHERE owner=? ORDER BY id ASC", (username,)).fetchall()
            return [decrypt_text(r["fact_enc"]) for r in rows if decrypt_text(r["fact_enc"])]
        finally:
            conn.close()


def db_replace_memories(username: str, items: List[str]) -> List[str]:
    clean = [str(x).strip()[:280] for x in (items or []) if str(x).strip()][:60]
    now = int(time.time())
    with _DB_LOCK:
        conn = get_conn()
        try:
            conn.execute("DELETE FROM memories WHERE owner=?", (username,))
            for fact in clean:
                conn.execute(
                    "INSERT INTO memories (owner, fact_enc, created_at) VALUES (?, ?, ?)",
                    (username, encrypt_text(fact), now),
                )
            conn.commit()
            return clean
        finally:
            conn.close()


# ---------------------------------------------------------------------------
# Private Chat Lock PIN helpers (per user)
# ---------------------------------------------------------------------------
def db_get_chat_lock_credentials(username: str) -> tuple[str, str]:
    with _DB_LOCK:
        conn = get_conn()
        try:
            row = conn.execute(
                "SELECT chat_lock_hash, chat_lock_salt FROM users WHERE username=?",
                (username,),
            ).fetchone()
            if not row:
                return "", ""
            return str(row["chat_lock_hash"] or ""), str(row["chat_lock_salt"] or "")
        finally:
            conn.close()


def db_set_chat_lock_credentials(username: str, lock_hash: str, lock_salt: str) -> None:
    with _DB_LOCK:
        conn = get_conn()
        try:
            conn.execute(
                "UPDATE users SET chat_lock_hash=?, chat_lock_salt=? WHERE username=?",
                (lock_hash, lock_salt, username),
            )
            conn.commit()
        finally:
            conn.close()


# ---------------------------------------------------------------------------
# Encrypted Chats & Messages (per user)
# ---------------------------------------------------------------------------
def _load_chat_messages(conn: sqlite3.Connection, chat_id: str) -> List[Dict[str, Any]]:
    msg_rows = conn.execute(
        "SELECT role, content_enc, meta_json_enc, created_at FROM messages WHERE chat_id=? ORDER BY id ASC",
        (chat_id,),
    ).fetchall()
    messages: List[Dict[str, Any]] = []
    for mr in msg_rows:
        try:
            meta = json.loads(decrypt_text(mr["meta_json_enc"], "{}"))
        except Exception:
            meta = {}
        messages.append(
            {
                "role": mr["role"],
                "content": decrypt_text(mr["content_enc"], ""),
                **meta,
            }
        )
    return messages


def db_list_chats(owner: str, include_locked_content: bool = False) -> List[Dict[str, Any]]:
    with _DB_LOCK:
        conn = get_conn()
        try:
            chat_rows = conn.execute(
                "SELECT id, title_enc, custom_title, pinned, locked, created_at, updated_at FROM chats WHERE owner=? ORDER BY pinned DESC, updated_at DESC LIMIT 80",
                (owner,),
            ).fetchall()
            result: List[Dict[str, Any]] = []
            for cr in chat_rows:
                is_locked = bool(cr["locked"])
                if is_locked and not include_locked_content:
                    result.append(
                        {
                            "id": cr["id"],
                            "title": "Locked Chat",
                            "customTitle": True,
                            "pinned": bool(cr["pinned"]),
                            "locked": True,
                            "createdAt": int(cr["created_at"]) * 1000,
                            "updatedAt": int(cr["updated_at"]) * 1000,
                            "messages": [],
                        }
                    )
                    continue
                messages = _load_chat_messages(conn, cr["id"])
                result.append(
                    {
                        "id": cr["id"],
                        "title": decrypt_text(cr["title_enc"], "New Chat"),
                        "customTitle": bool(cr["custom_title"]),
                        "pinned": bool(cr["pinned"]),
                        "locked": is_locked,
                        "createdAt": int(cr["created_at"]) * 1000,
                        "updatedAt": int(cr["updated_at"]) * 1000,
                        "messages": messages,
                    }
                )
            return result
        finally:
            conn.close()


def db_get_chat(owner: str, chat_id: str) -> Optional[Dict[str, Any]]:
    with _DB_LOCK:
        conn = get_conn()
        try:
            cr = conn.execute(
                "SELECT id, owner, title_enc, custom_title, pinned, locked, created_at, updated_at FROM chats WHERE id=? AND owner=?",
                (chat_id, owner),
            ).fetchone()
            if not cr:
                return None
            return {
                "id": cr["id"],
                "title": decrypt_text(cr["title_enc"], "New Chat"),
                "customTitle": bool(cr["custom_title"]),
                "pinned": bool(cr["pinned"]),
                "locked": bool(cr["locked"]),
                "createdAt": int(cr["created_at"]) * 1000,
                "updatedAt": int(cr["updated_at"]) * 1000,
                "messages": _load_chat_messages(conn, cr["id"]),
            }
        finally:
            conn.close()


def db_is_chat_locked(owner: str, chat_id: str) -> Optional[bool]:
    with _DB_LOCK:
        conn = get_conn()
        try:
            row = conn.execute("SELECT locked FROM chats WHERE id=? AND owner=?", (chat_id, owner)).fetchone()
            if not row:
                return None
            return bool(row["locked"])
        finally:
            conn.close()


def db_set_chat_locked(owner: str, chat_id: str, locked: bool) -> bool:
    with _DB_LOCK:
        conn = get_conn()
        try:
            cur = conn.execute(
                "UPDATE chats SET locked=? WHERE id=? AND owner=?",
                (1 if locked else 0, chat_id, owner),
            )
            conn.commit()
            return cur.rowcount > 0
        finally:
            conn.close()


def db_upsert_chat(
    owner: str,
    chat_id: str,
    title: str,
    messages: List[Dict[str, Any]],
    custom_title: bool = False,
    pinned: Optional[bool] = None,
    unlock_verified: bool = False,
) -> Dict[str, Any]:
    now = int(time.time())
    clean_id = str(chat_id)[:64]
    clean_title = str(title or "New Chat").strip()[:120] or "New Chat"
    with _DB_LOCK:
        conn = get_conn()
        try:
            existing = conn.execute(
                "SELECT owner, created_at, pinned, locked FROM chats WHERE id=?",
                (clean_id,),
            ).fetchone()
            if existing and existing["owner"] != owner:
                raise PermissionError("Cannot modify another user's chat.")
            is_locked = bool(existing["locked"]) if existing else False
            if is_locked and not unlock_verified:
                raise PermissionError("This private chat is locked. Unlock it first.")
            created_at = int(existing["created_at"]) if existing else now
            final_pinned = (1 if pinned else 0) if pinned is not None else (int(existing["pinned"]) if existing else 0)

            conn.execute(
                """
                INSERT INTO chats (id, owner, title_enc, custom_title, pinned, locked, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    title_enc=excluded.title_enc,
                    custom_title=excluded.custom_title,
                    pinned=excluded.pinned,
                    updated_at=excluded.updated_at
                """,
                (clean_id, owner, encrypt_text(clean_title), 1 if custom_title else 0, final_pinned, 1 if is_locked else 0, created_at, now),
            )
            conn.execute("DELETE FROM messages WHERE chat_id=?", (clean_id,))
            for m in (messages or [])[-80:]:
                role = "user" if m.get("role") == "user" else "assistant"
                content = str(m.get("content") or "")
                meta = {k: v for k, v in m.items() if k not in {"role", "content", "streaming"}}
                conn.execute(
                    "INSERT INTO messages (chat_id, role, content_enc, meta_json_enc, created_at) VALUES (?, ?, ?, ?, ?)",
                    (
                        clean_id,
                        role,
                        encrypt_text(content),
                        encrypt_text(json.dumps(meta, ensure_ascii=False)),
                        now,
                    ),
                )
            conn.commit()
            return {"id": clean_id, "title": clean_title, "locked": is_locked, "updatedAt": now * 1000}
        finally:
            conn.close()


def db_delete_chat(owner: str, chat_id: str, is_admin: bool = False) -> bool:
    with _DB_LOCK:
        conn = get_conn()
        try:
            if is_admin:
                cur = conn.execute("DELETE FROM chats WHERE id=?", (chat_id,))
            else:
                cur = conn.execute("DELETE FROM chats WHERE id=? AND owner=?", (chat_id, owner))
            conn.commit()
            return cur.rowcount > 0
        finally:
            conn.close()


# ---------------------------------------------------------------------------
# Files (with encrypted parsed chunks & previews!)
# ---------------------------------------------------------------------------
def _row_to_file_entry(row: sqlite3.Row) -> Dict[str, Any]:
    try:
        parsed = json.loads(decrypt_text(row["parsed_enc"], "{}"))
    except Exception:
        parsed = {}
    return {
        "id": row["id"],
        "owner": row["owner"],
        "original_name": row["original_name"],
        "stored_path": row["stored_path"],
        "kind": row["kind"],
        "extension": row["extension"],
        "mime_type": row["mime_type"],
        "size_bytes": int(row["size_bytes"]),
        "summary": row["summary"],
        "is_scanned": bool(row["is_scanned"]),
        "uploaded_at": int(row["uploaded_at"]),
        "chunks": parsed.get("chunks") or [],
        "preview": parsed.get("preview") or "",
        "sheets": parsed.get("sheets") or [],
        "page_count": parsed.get("page_count"),
        "width": parsed.get("width"),
        "height": parsed.get("height"),
    }


def db_insert_file(entry: Dict[str, Any]) -> None:
    parsed_payload = {
        "chunks": entry.get("chunks") or [],
        "preview": entry.get("preview") or "",
        "sheets": entry.get("sheets") or [],
        "page_count": entry.get("page_count"),
        "width": entry.get("width"),
        "height": entry.get("height"),
    }
    with _DB_LOCK:
        conn = get_conn()
        try:
            conn.execute(
                """
                INSERT INTO files
                    (id, owner, original_name, stored_path, kind, extension, mime_type, size_bytes, summary, is_scanned, parsed_enc, uploaded_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    entry["id"],
                    entry.get("owner"),
                    entry["original_name"],
                    entry["stored_path"],
                    entry["kind"],
                    entry["extension"],
                    entry["mime_type"],
                    int(entry["size_bytes"]),
                    entry["summary"],
                    1 if entry.get("is_scanned") else 0,
                    encrypt_text(json.dumps(parsed_payload, ensure_ascii=False)),
                    int(entry["uploaded_at"]),
                ),
            )
            conn.commit()
        finally:
            conn.close()


def db_list_files(owner: Optional[str] = None, is_admin: bool = False) -> List[Dict[str, Any]]:
    with _DB_LOCK:
        conn = get_conn()
        try:
            if is_admin:
                rows = conn.execute("SELECT * FROM files ORDER BY uploaded_at DESC").fetchall()
            else:
                rows = conn.execute("SELECT * FROM files WHERE owner=? ORDER BY uploaded_at DESC", (owner,)).fetchall()
            return [_row_to_file_entry(r) for r in rows]
        finally:
            conn.close()


def db_get_file(file_id: str) -> Optional[Dict[str, Any]]:
    with _DB_LOCK:
        conn = get_conn()
        try:
            row = conn.execute("SELECT * FROM files WHERE id=?", (file_id,)).fetchone()
            return _row_to_file_entry(row) if row else None
        finally:
            conn.close()


def db_delete_file(file_id: str) -> Optional[Dict[str, Any]]:
    with _DB_LOCK:
        conn = get_conn()
        try:
            row = conn.execute("SELECT * FROM files WHERE id=?", (file_id,)).fetchone()
            if not row:
                return None
            entry = _row_to_file_entry(row)
            conn.execute("DELETE FROM files WHERE id=?", (file_id,))
            conn.commit()
            return entry
        finally:
            conn.close()


# ---------------------------------------------------------------------------
# Generated Files
# ---------------------------------------------------------------------------
def _row_to_gen_entry(row: sqlite3.Row) -> Dict[str, Any]:
    gid = row["id"]
    kind = row["kind"]
    return {
        "id": gid,
        "owner": row["owner"],
        "kind": kind,
        "label": row["label"],
        "title": row["title"],
        "filename": row["filename"],
        "mime_type": row["mime_type"],
        "stored_path": row["stored_path"],
        "size_bytes": int(row["size_bytes"]),
        "summary": row["summary"],
        "created_at": int(row["created_at"]),
        "download_url": f"/api/generated/{gid}/download",
        "view_url": f"/api/generated/{gid}/view" if kind == "image" else None,
    }


def db_insert_generated(entry: Dict[str, Any], owner: Optional[str] = None) -> None:
    with _DB_LOCK:
        conn = get_conn()
        try:
            conn.execute(
                """
                INSERT INTO generated_files
                    (id, owner, kind, label, title, filename, mime_type, stored_path, size_bytes, summary, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    entry["id"],
                    owner if owner is not None else entry.get("owner"),
                    entry["kind"],
                    entry["label"],
                    entry["title"],
                    entry["filename"],
                    entry["mime_type"],
                    entry["stored_path"],
                    int(entry["size_bytes"]),
                    entry["summary"],
                    int(entry["created_at"]),
                ),
            )
            conn.commit()
        finally:
            conn.close()


def db_list_generated(owner: Optional[str] = None, is_admin: bool = False) -> List[Dict[str, Any]]:
    with _DB_LOCK:
        conn = get_conn()
        try:
            if is_admin:
                rows = conn.execute("SELECT * FROM generated_files ORDER BY created_at DESC").fetchall()
            else:
                rows = conn.execute("SELECT * FROM generated_files WHERE owner=? ORDER BY created_at DESC", (owner,)).fetchall()
            return [_row_to_gen_entry(r) for r in rows]
        finally:
            conn.close()


def db_get_generated(gen_id: str) -> Optional[Dict[str, Any]]:
    with _DB_LOCK:
        conn = get_conn()
        try:
            row = conn.execute("SELECT * FROM generated_files WHERE id=?", (gen_id,)).fetchone()
            return _row_to_gen_entry(row) if row else None
        finally:
            conn.close()


def db_delete_generated(gen_id: str) -> Optional[Dict[str, Any]]:
    with _DB_LOCK:
        conn = get_conn()
        try:
            row = conn.execute("SELECT * FROM generated_files WHERE id=?", (gen_id,)).fetchone()
            if not row:
                return None
            entry = _row_to_gen_entry(row)
            conn.execute("DELETE FROM generated_files WHERE id=?", (gen_id,))
            conn.commit()
            return entry
        finally:
            conn.close()


# Initialize schema & auto-migrate legacy JSON files on import
init_db()
