from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from cryptography.fernet import Fernet, InvalidToken

from app.config import DATA_DIR

DB_PATH = DATA_DIR / "neuron.db"
KEY_PATH = DATA_DIR / ".db_key"
_DB_LOCK = threading.RLock()
_FERNET_CACHE: Optional[Fernet] = None


def _get_database_url() -> str:
    raw = os.getenv("DATABASE_URL", "").strip()
    if raw.startswith("postgres://"):
        raw = "postgresql://" + raw[len("postgres://"):]
    return raw


def is_postgres() -> bool:
    return _get_database_url().startswith("postgresql://")


class _DualRow(dict):
    """Row supporting both column-name (row['col']) and positional (row[0]) lookup."""
    def __init__(self, data: Dict[str, Any]):
        super().__init__(data)
        self._vals = list(data.values())

    def __getitem__(self, key: Any) -> Any:
        if isinstance(key, int):
            return self._vals[key]
        return super().__getitem__(key)


def _translate_sql_for_pg(sql: str) -> str:
    """Translate our simple SQLite SQL subset cleanly into PostgreSQL SQL."""
    s = sql
    # Schema types
    s = re.sub(r"\bINTEGER\s+PRIMARY\s+KEY\s+AUTOINCREMENT\b", "BIGSERIAL PRIMARY KEY", s, flags=re.IGNORECASE)
    # Handle INSERT OR IGNORE -> INSERT ... ON CONFLICT DO NOTHING
    insert_or_ignore = bool(re.search(r"^\s*INSERT\s+OR\s+IGNORE\s+INTO\b", s, flags=re.IGNORECASE))
    if insert_or_ignore:
        s = re.sub(r"^\s*INSERT\s+OR\s+IGNORE\s+INTO\b", "INSERT INTO", s, flags=re.IGNORECASE)
        s = s.rstrip().rstrip(";") + " ON CONFLICT DO NOTHING"
    # Replace ? placeholders outside single-quoted string literals
    out: List[str] = []
    in_sq = False
    for ch in s:
        if ch == "'":
            in_sq = not in_sq
            out.append(ch)
        elif ch == "?" and not in_sq:
            out.append("%s")
        else:
            out.append(ch)
    return "".join(out)


class _PgCursorWrapper:
    def __init__(self, cur: Any):
        self._cur = cur
        self.rowcount = cur.rowcount

    def fetchone(self) -> Optional[_DualRow]:
        row = self._cur.fetchone()
        if row is None:
            return None
        return _DualRow(row)

    def fetchall(self) -> List[_DualRow]:
        rows = self._cur.fetchall() or []
        return [_DualRow(r) for r in rows]


class _PgConnWrapper:
    def __init__(self, raw_conn: Any):
        self._conn = raw_conn

    def execute(self, sql: str, params: tuple = ()) -> _PgCursorWrapper:
        pg_sql = _translate_sql_for_pg(sql)
        cur = self._conn.execute(pg_sql, params or None)
        return _PgCursorWrapper(cur)

    def executescript(self, script: str) -> None:
        for stmt in script.split(";"):
            clean = stmt.strip()
            if not clean:
                continue
            self._conn.execute(_translate_sql_for_pg(clean))

    def commit(self) -> None:
        self._conn.commit()

    def close(self) -> None:
        self._conn.close()


_FERNET_KEY_SOURCE = "file"


def get_key_source() -> str:
    _get_fernet()
    return _FERNET_KEY_SOURCE


def _get_fernet() -> Fernet:
    global _FERNET_CACHE, _FERNET_KEY_SOURCE
    if _FERNET_CACHE is not None:
        return _FERNET_CACHE

    env_key = os.getenv("DB_ENCRYPTION_KEY", "").strip()
    if env_key:
        try:
            _FERNET_CACHE = Fernet(env_key.encode("utf-8"))
        except ValueError:
            derived = base64.urlsafe_b64encode(hashlib.sha256(env_key.encode("utf-8")).digest())
            _FERNET_CACHE = Fernet(derived)
        _FERNET_KEY_SOURCE = "env"
        return _FERNET_CACHE

    # On cloud hosts without persistent disk (e.g. Render Free + Neon Postgres),
    # derive a stable key from DATABASE_URL instead of an ephemeral data/.db_key that vanishes on every deploy!
    db_url = _get_database_url()
    if db_url:
        derived = base64.urlsafe_b64encode(
            hashlib.sha256(f"neuron-ai-fernet-v1:{db_url}".encode("utf-8")).digest()
        )
        _FERNET_CACHE = Fernet(derived)
        _FERNET_KEY_SOURCE = "database_url"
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
    _FERNET_KEY_SOURCE = "file"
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


def get_conn() -> Any:
    if is_postgres():
        import psycopg
        from psycopg.rows import dict_row
        db_url = _get_database_url()
        last_err: Exception | None = None
        for attempt in range(3):
            try:
                raw = psycopg.connect(db_url, row_factory=dict_row, connect_timeout=15)
                return _PgConnWrapper(raw)
            except Exception as e:
                last_err = e
                print(f"[NEURON DB] postgres connect attempt {attempt + 1}/3 failed: {str(e)[:180]}", flush=True)
                if attempt < 2:
                    time.sleep(1.5 * (attempt + 1))
        raise last_err if last_err else RuntimeError("PostgreSQL connection failed")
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

                CREATE TABLE IF NOT EXISTS saved_messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    owner TEXT NOT NULL,
                    content_enc TEXT NOT NULL,
                    note_enc TEXT NOT NULL DEFAULT '',
                    created_at INTEGER NOT NULL,
                    FOREIGN KEY (owner) REFERENCES users(username) ON DELETE CASCADE
                );
                CREATE INDEX IF NOT EXISTS idx_saved_owner ON saved_messages(owner, id DESC);

                CREATE TABLE IF NOT EXISTS shared_chats (
                    token TEXT PRIMARY KEY,
                    owner TEXT NOT NULL,
                    title_enc TEXT NOT NULL,
                    messages_json_enc TEXT NOT NULL,
                    created_at INTEGER NOT NULL,
                    FOREIGN KEY (owner) REFERENCES users(username) ON DELETE CASCADE
                );
                CREATE INDEX IF NOT EXISTS idx_shared_owner ON shared_chats(owner, created_at DESC);

                CREATE TABLE IF NOT EXISTS otp_codes (
                    phone TEXT PRIMARY KEY,
                    code_hash TEXT NOT NULL,
                    salt TEXT NOT NULL,
                    expires_at INTEGER NOT NULL,
                    attempts INTEGER NOT NULL DEFAULT 0,
                    last_sent_at INTEGER NOT NULL
                );

                CREATE TABLE IF NOT EXISTS guest_usage (
                    guest_id TEXT PRIMARY KEY,
                    ip_hash TEXT NOT NULL,
                    msg_count INTEGER NOT NULL DEFAULT 0,
                    updated_at INTEGER NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_guest_ip_time ON guest_usage(ip_hash, updated_at);

                CREATE TABLE IF NOT EXISTS personal_characters (
                    id TEXT PRIMARY KEY,
                    owner TEXT NOT NULL,
                    name TEXT NOT NULL,
                    gender TEXT NOT NULL DEFAULT '',
                    relation TEXT NOT NULL DEFAULT '',
                    tone TEXT NOT NULL DEFAULT '',
                    language TEXT NOT NULL DEFAULT 'hinglish',
                    backstory_enc TEXT NOT NULL DEFAULT '',
                    memory_enc TEXT NOT NULL DEFAULT '',
                    is_preset INTEGER NOT NULL DEFAULT 0,
                    created_at INTEGER NOT NULL,
                    FOREIGN KEY (owner) REFERENCES users(username) ON DELETE CASCADE
                );
                CREATE INDEX IF NOT EXISTS idx_pchar_owner ON personal_characters(owner, created_at ASC);

                CREATE TABLE IF NOT EXISTS personal_messages (
                    id TEXT PRIMARY KEY,
                    character_id TEXT NOT NULL,
                    owner TEXT NOT NULL,
                    role TEXT NOT NULL,
                    bubbles_json_enc TEXT NOT NULL,
                    created_at INTEGER NOT NULL,
                    FOREIGN KEY (character_id) REFERENCES personal_characters(id) ON DELETE CASCADE,
                    FOREIGN KEY (owner) REFERENCES users(username) ON DELETE CASCADE
                );
                CREATE INDEX IF NOT EXISTS idx_pmsg_char ON personal_messages(character_id, created_at ASC);

                CREATE TABLE IF NOT EXISTS file_blobs (
                    file_id TEXT PRIMARY KEY,
                    data_enc TEXT NOT NULL,
                    size_bytes INTEGER NOT NULL DEFAULT 0,
                    created_at INTEGER NOT NULL,
                    FOREIGN KEY (file_id) REFERENCES files(id) ON DELETE CASCADE
                );
                """
            )
            # Safe additive schema upgrades for existing neuron.db / Postgres DBs
            _ensure_column(conn, "users", "daily_limit", "INTEGER NOT NULL DEFAULT 0")
            _ensure_column(conn, "users", "chat_lock_hash", "TEXT NOT NULL DEFAULT ''")
            _ensure_column(conn, "users", "chat_lock_salt", "TEXT NOT NULL DEFAULT ''")
            _ensure_column(conn, "users", "gemini_api_key_enc", "TEXT NOT NULL DEFAULT ''")
            _ensure_column(conn, "users", "biometric_cred_id", "TEXT NOT NULL DEFAULT ''")
            _ensure_column(conn, "users", "email", "TEXT NOT NULL DEFAULT ''")
            _ensure_column(conn, "users", "phone", "TEXT NOT NULL DEFAULT ''")
            _ensure_column(conn, "users", "oauth_provider", "TEXT NOT NULL DEFAULT ''")
            _ensure_column(conn, "users", "oauth_id", "TEXT NOT NULL DEFAULT ''")
            _ensure_column(conn, "users", "onboarded", "INTEGER NOT NULL DEFAULT 0")
            _ensure_column(conn, "users", "accepted_version", "TEXT NOT NULL DEFAULT ''")
            _ensure_column(conn, "chats", "pinned", "INTEGER NOT NULL DEFAULT 0")
            _ensure_column(conn, "chats", "locked", "INTEGER NOT NULL DEFAULT 0")
            _ensure_column(conn, "chats", "folder", "TEXT NOT NULL DEFAULT ''")
            conn.commit()
            if not is_postgres():
                _migrate_legacy_json(conn)
        finally:
            conn.close()


def _ensure_column(conn: Any, table: str, column: str, col_def: str) -> None:
    if is_postgres():
        row = conn.execute(
            "SELECT 1 FROM information_schema.columns WHERE table_schema='public' AND table_name=? AND column_name=?",
            (table, column),
        ).fetchone()
        if not row:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {col_def}")
        return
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
        "db_file": "PostgreSQL (DATABASE_URL)" if is_postgres() else DB_PATH.name,
        "engine": "postgresql" if is_postgres() else "sqlite",
        "encrypted": True,
        "encryption_algo": "Fernet (AES-128-CBC + HMAC-SHA256)",
        "password_hash": "PBKDF2-HMAC-SHA256 (210k rounds)",
        "size_bytes": 0 if is_postgres() else (DB_PATH.stat().st_size if DB_PATH.exists() else 0),
        "signup_open": db_is_signup_open(),
        "counts": counts,
        "recent_logs": logs,
    }


# ---------------------------------------------------------------------------
# Global Settings (Signup Open/Invite-Only) & Online Safe DB Backup
# ---------------------------------------------------------------------------
_META_CACHE: Dict[str, Tuple[str, float]] = {}
_META_CACHE_TTL = 10.0


def db_get_meta(key: str, default: str = "") -> str:
    now = time.monotonic()
    cached = _META_CACHE.get(key)
    if cached and (now - cached[1]) < _META_CACHE_TTL:
        return cached[0]
    with _DB_LOCK:
        conn = get_conn()
        try:
            row = conn.execute("SELECT value FROM app_meta WHERE key=?", (key,)).fetchone()
            val = str(row["value"]) if row else default
            if row:
                _META_CACHE[key] = (val, now)
            return val
        finally:
            conn.close()


def db_set_meta(key: str, value: str) -> None:
    sval = str(value)
    with _DB_LOCK:
        conn = get_conn()
        try:
            conn.execute(
                "INSERT INTO app_meta (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (key, sval),
            )
            conn.commit()
            _META_CACHE[key] = (sval, time.monotonic())
        finally:
            conn.close()


def db_is_signup_open() -> bool:
    return db_get_meta("signup_open", "1") != "0"


def db_set_signup_open(is_open: bool) -> bool:
    db_set_meta("signup_open", "1" if is_open else "0")
    return is_open


def db_create_backup_file(out_path: Path) -> Path:
    """Create a consistent snapshot (SQLite online backup or JSON export on PostgreSQL)."""
    with _DB_LOCK:
        if is_postgres():
            conn = get_conn()
            try:
                tables = ("users", "chats", "messages", "memories", "files", "generated_files", "reminders", "app_meta", "audit_logs")
                dump: Dict[str, Any] = {"engine": "postgresql", "exported_at": int(time.time()), "tables": {}}
                for tbl in tables:
                    rows = conn.execute(f"SELECT * FROM {tbl}").fetchall()
                    dump["tables"][tbl] = [dict(r) for r in rows]
                out_path.write_text(json.dumps(dump, ensure_ascii=False, indent=2), encoding="utf-8")
            finally:
                conn.close()
            return out_path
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
    # Use IST (UTC+05:30) so daily user limits reset cleanly at 12:00 AM India time every night!
    ist_now = time.time() + (5 * 3600 + 30 * 60)
    return time.strftime("%Y-%m-%d", time.gmtime(ist_now))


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
            if is_postgres():
                row = conn.execute(
                    "INSERT INTO reminders (owner, text_enc, due_at, done, created_at) VALUES (?, ?, ?, 0, ?) RETURNING id",
                    (owner, encrypt_text(clean), int(due_at), now),
                ).fetchone()
                new_id = int(row["id"]) if row else 0
            else:
                cur = conn.execute(
                    "INSERT INTO reminders (owner, text_enc, due_at, done, created_at) VALUES (?, ?, ?, 0, ?)",
                    (owner, encrypt_text(clean), int(due_at), now),
                )
                new_id = int(cur.lastrowid)
            conn.commit()
            return {"id": new_id, "text": clean, "due_at": int(due_at), "done": False, "created_at": now}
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
# Per-User Personal Gemini API Key (BYOK — Encrypted at rest)
# ---------------------------------------------------------------------------
def db_get_user_gemini_key(username: str) -> str:
    with _DB_LOCK:
        conn = get_conn()
        try:
            row = conn.execute("SELECT gemini_api_key_enc FROM users WHERE username=?", (username,)).fetchone()
            if not row:
                return ""
            return decrypt_text(str(row["gemini_api_key_enc"] or ""), "").strip()
        finally:
            conn.close()


def db_set_user_gemini_key(username: str, api_key: str) -> None:
    clean = (api_key or "").strip()
    enc = encrypt_text(clean) if clean else ""
    with _DB_LOCK:
        conn = get_conn()
        try:
            conn.execute("UPDATE users SET gemini_api_key_enc=? WHERE username=?", (enc, username))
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
                "content": decrypt_text(mr["content_enc"], "(Message saved before permanent encryption key — unreadable)"),
                **meta,
            }
        )
    return messages


def db_list_chats(owner: str, include_locked_content: bool = False) -> List[Dict[str, Any]]:
    with _DB_LOCK:
        conn = get_conn()
        try:
            chat_rows = conn.execute(
                "SELECT id, title_enc, custom_title, pinned, locked, folder, created_at, updated_at FROM chats WHERE owner=? ORDER BY pinned DESC, updated_at DESC LIMIT 80",
                (owner,),
            ).fetchall()
            result: List[Dict[str, Any]] = []
            for cr in chat_rows:
                is_locked = bool(cr["locked"])
                folder_val = str(cr["folder"] or "")
                if is_locked and not include_locked_content:
                    result.append(
                        {
                            "id": cr["id"],
                            "title": "Locked Chat",
                            "customTitle": True,
                            "pinned": bool(cr["pinned"]),
                            "locked": True,
                            "folder": "",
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
                        "folder": folder_val,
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
                "SELECT id, owner, title_enc, custom_title, pinned, locked, folder, created_at, updated_at FROM chats WHERE id=? AND owner=?",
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
                "folder": str(cr["folder"] or ""),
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
    folder: Optional[str] = None,
    unlock_verified: bool = False,
) -> Dict[str, Any]:
    now = int(time.time())
    clean_id = str(chat_id)[:64]
    clean_title = str(title or "New Chat").strip()[:120] or "New Chat"
    with _DB_LOCK:
        conn = get_conn()
        try:
            existing = conn.execute(
                "SELECT owner, created_at, pinned, locked, folder FROM chats WHERE id=?",
                (clean_id,),
            ).fetchone()
            if existing and existing["owner"] != owner:
                raise PermissionError("Cannot modify another user's chat.")
            is_locked = bool(existing["locked"]) if existing else False
            if is_locked and not unlock_verified:
                raise PermissionError("This private chat is locked. Unlock it first.")
            created_at = int(existing["created_at"]) if existing else now
            final_pinned = (1 if pinned else 0) if pinned is not None else (int(existing["pinned"]) if existing else 0)
            final_folder = (
                str(folder or "").strip().lower()[:24]
                if folder is not None
                else (str(existing["folder"] or "") if existing else "")
            )

            conn.execute(
                """
                INSERT INTO chats (id, owner, title_enc, custom_title, pinned, locked, folder, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    title_enc=excluded.title_enc,
                    custom_title=excluded.custom_title,
                    pinned=excluded.pinned,
                    folder=excluded.folder,
                    updated_at=excluded.updated_at
                """,
                (clean_id, owner, encrypt_text(clean_title), 1 if custom_title else 0, final_pinned, 1 if is_locked else 0, final_folder, created_at, now),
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
            return {"id": clean_id, "title": clean_title, "locked": is_locked, "folder": final_folder, "updatedAt": now * 1000}
        finally:
            conn.close()


# ---------------------------------------------------------------------------
# Saved / Starred Messages, Shared Read-Only Chats, Announcements & Biometrics
# ---------------------------------------------------------------------------
def db_add_saved_message(owner: str, content: str, note: str = "") -> Dict[str, Any]:
    clean = str(content or "").strip()[:8000]
    clean_note = str(note or "").strip()[:120]
    now = int(time.time())
    with _DB_LOCK:
        conn = get_conn()
        try:
            if is_postgres():
                row = conn.execute(
                    "INSERT INTO saved_messages (owner, content_enc, note_enc, created_at) VALUES (?, ?, ?, ?) RETURNING id",
                    (owner, encrypt_text(clean), encrypt_text(clean_note), now),
                ).fetchone()
                new_id = int(row["id"]) if row else 0
            else:
                cur = conn.execute(
                    "INSERT INTO saved_messages (owner, content_enc, note_enc, created_at) VALUES (?, ?, ?, ?)",
                    (owner, encrypt_text(clean), encrypt_text(clean_note), now),
                )
                new_id = int(cur.lastrowid)
            conn.commit()
            return {"id": new_id, "content": clean, "note": clean_note, "created_at": now}
        finally:
            conn.close()


def db_list_saved_messages(owner: str) -> List[Dict[str, Any]]:
    with _DB_LOCK:
        conn = get_conn()
        try:
            rows = conn.execute(
                "SELECT id, content_enc, note_enc, created_at FROM saved_messages WHERE owner=? ORDER BY id DESC LIMIT 100",
                (owner,),
            ).fetchall()
            return [
                {
                    "id": int(r["id"]),
                    "content": decrypt_text(r["content_enc"], ""),
                    "note": decrypt_text(r["note_enc"], ""),
                    "created_at": int(r["created_at"]),
                }
                for r in rows
            ]
        finally:
            conn.close()


def db_delete_saved_message(owner: str, saved_id: int) -> bool:
    with _DB_LOCK:
        conn = get_conn()
        try:
            cur = conn.execute("DELETE FROM saved_messages WHERE id=? AND owner=?", (int(saved_id), owner))
            conn.commit()
            return cur.rowcount > 0
        finally:
            conn.close()


def db_create_shared_chat(owner: str, token: str, title: str, messages: List[Dict[str, Any]]) -> Dict[str, Any]:
    now = int(time.time())
    clean_msgs = [
        {"role": "user" if m.get("role") == "user" else "assistant", "content": str(m.get("content") or "")}
        for m in (messages or [])[-80:]
    ]
    with _DB_LOCK:
        conn = get_conn()
        try:
            conn.execute(
                "INSERT INTO shared_chats (token, owner, title_enc, messages_json_enc, created_at) VALUES (?, ?, ?, ?, ?)",
                (token, owner, encrypt_text(str(title or "Shared Chat")[:120]), encrypt_text(json.dumps(clean_msgs, ensure_ascii=False)), now),
            )
            conn.commit()
            return {"token": token, "title": str(title or "Shared Chat")[:120], "created_at": now}
        finally:
            conn.close()


def db_get_shared_chat(token: str) -> Optional[Dict[str, Any]]:
    with _DB_LOCK:
        conn = get_conn()
        try:
            row = conn.execute(
                "SELECT token, title_enc, messages_json_enc, created_at FROM shared_chats WHERE token=?",
                (token,),
            ).fetchone()
            if not row:
                return None
            try:
                msgs = json.loads(decrypt_text(row["messages_json_enc"], "[]"))
            except Exception:
                msgs = []
            return {
                "token": row["token"],
                "title": decrypt_text(row["title_enc"], "Shared Chat"),
                "messages": msgs,
                "created_at": int(row["created_at"]),
            }
        finally:
            conn.close()


def db_get_announcement() -> Dict[str, Any]:
    raw = db_get_meta("announcement", "")
    if not raw:
        return {"text": "", "updated_at": 0}
    try:
        data = json.loads(raw)
        return {"text": str(data.get("text") or "").strip(), "updated_at": int(data.get("updated_at") or 0)}
    except Exception:
        return {"text": str(raw).strip(), "updated_at": 0}


def db_set_announcement(text: str) -> Dict[str, Any]:
    clean = str(text or "").strip()[:300]
    payload = {"text": clean, "updated_at": int(time.time()) if clean else 0}
    db_set_meta("announcement", json.dumps(payload, ensure_ascii=False))
    return payload


def db_get_biometric_cred(username: str) -> str:
    with _DB_LOCK:
        conn = get_conn()
        try:
            row = conn.execute("SELECT biometric_cred_id FROM users WHERE username=?", (username,)).fetchone()
            return str(row["biometric_cred_id"] or "") if row else ""
        finally:
            conn.close()


def db_set_biometric_cred(username: str, cred_id: str) -> None:
    with _DB_LOCK:
        conn = get_conn()
        try:
            conn.execute("UPDATE users SET biometric_cred_id=? WHERE username=?", (str(cred_id or "")[:512], username))
            conn.commit()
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
            conn.execute("DELETE FROM file_blobs WHERE file_id=?", (file_id,))
            conn.execute("DELETE FROM files WHERE id=?", (file_id,))
            conn.commit()
            return entry
        finally:
            conn.close()


MAX_DB_BLOB_BYTES = 8 * 1024 * 1024  # 8 MB cap per uploaded file for permanent encrypted DB persistence


def db_save_file_blob(file_id: str, raw_bytes: bytes) -> bool:
    if not raw_bytes or len(raw_bytes) > MAX_DB_BLOB_BYTES:
        return False
    enc = encrypt_text(base64.b64encode(raw_bytes).decode("ascii"))
    with _DB_LOCK:
        conn = get_conn()
        try:
            conn.execute(
                """
                INSERT INTO file_blobs (file_id, data_enc, size_bytes, created_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(file_id) DO UPDATE SET data_enc=excluded.data_enc, size_bytes=excluded.size_bytes
                """,
                (file_id, enc, len(raw_bytes), int(time.time())),
            )
            conn.commit()
            return True
        finally:
            conn.close()


def db_get_file_blob(file_id: str) -> Optional[bytes]:
    with _DB_LOCK:
        conn = get_conn()
        try:
            row = conn.execute("SELECT data_enc FROM file_blobs WHERE file_id=?", (file_id,)).fetchone()
            if not row or not row["data_enc"]:
                return None
            b64 = decrypt_text(row["data_enc"])
            if not b64:
                return None
            return base64.b64decode(b64.encode("ascii"))
        except Exception:
            return None
        finally:
            conn.close()


def db_reset_usage_today(username: Optional[str] = None) -> int:
    today = _today_key()
    with _DB_LOCK:
        conn = get_conn()
        try:
            if username:
                cur = conn.execute("DELETE FROM usage_logs WHERE username=? AND day_key=?", (username, today))
            else:
                cur = conn.execute("DELETE FROM usage_logs WHERE day_key=?", (today,))
            conn.commit()
            return int(getattr(cur, "rowcount", 0) or 0)
        finally:
            conn.close()


def db_get_admin_analytics(days: int = 7) -> Dict[str, Any]:
    days = max(3, min(30, int(days)))
    ist_now = time.time() + (5 * 3600 + 30 * 60)
    day_keys = [
        time.strftime("%Y-%m-%d", time.gmtime(ist_now - (days - 1 - i) * 86400))
        for i in range(days)
    ]
    day_labels = [
        time.strftime("%a", time.gmtime(ist_now - (days - 1 - i) * 86400))
        for i in range(days)
    ]
    today = day_keys[-1]
    with _DB_LOCK:
        conn = get_conn()
        try:
            counts_by_day: Dict[str, int] = {k: 0 for k in day_keys}
            for row in conn.execute(
                "SELECT day_key, COUNT(*) AS cnt FROM usage_logs WHERE day_key >= ? GROUP BY day_key",
                (day_keys[0],),
            ).fetchall():
                dk = str(row["day_key"])
                if dk in counts_by_day:
                    counts_by_day[dk] = int(row["cnt"] or 0)
            active_today = int(
                conn.execute(
                    "SELECT COUNT(DISTINCT username) FROM usage_logs WHERE day_key=?",
                    (today,),
                ).fetchone()[0]
                or 0
            )
            total_users = int(conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] or 0)
            total_files = int(conn.execute("SELECT COUNT(*) FROM files").fetchone()[0] or 0)
            total_blobs = int(conn.execute("SELECT COUNT(*) FROM file_blobs").fetchone()[0] or 0)
            blob_bytes = int(
                conn.execute("SELECT COALESCE(SUM(size_bytes), 0) FROM file_blobs").fetchone()[0] or 0
            )
            return {
                "today_ist": today,
                "messages_today": counts_by_day.get(today, 0),
                "active_users_today": active_today,
                "total_users": total_users,
                "total_files": total_files,
                "persisted_blobs": total_blobs,
                "persisted_bytes": blob_bytes,
                "days": [
                    {"day": dk, "label": lbl, "count": counts_by_day.get(dk, 0)}
                    for dk, lbl in zip(day_keys, day_labels)
                ],
            }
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


def db_get_guest_count(guest_id: str) -> int:
    if not guest_id:
        return 0
    with _DB_LOCK:
        conn = get_conn()
        try:
            row = conn.execute("SELECT msg_count FROM guest_usage WHERE guest_id=?", (guest_id,)).fetchone()
            return int(row["msg_count"]) if row else 0
        finally:
            conn.close()


def db_consume_guest_message(
    guest_id: str,
    ip_hash: str,
    max_per_guest: int = 4,
    max_per_ip_day: int = 16,
) -> Tuple[bool, int, str]:
    now = int(time.time())
    day_ago = now - 86400
    with _DB_LOCK:
        conn = get_conn()
        try:
            row = conn.execute("SELECT msg_count FROM guest_usage WHERE guest_id=?", (guest_id,)).fetchone()
            used = int(row["msg_count"]) if row else 0
            if used >= max_per_guest:
                return False, used, "guest_limit"

            ip_row = conn.execute(
                "SELECT COALESCE(SUM(msg_count), 0) AS total FROM guest_usage WHERE ip_hash=? AND updated_at >= ?",
                (ip_hash, day_ago),
            ).fetchone()
            ip_total = int(ip_row["total"] if ip_row else 0)
            if ip_total >= max_per_ip_day:
                return False, max_per_guest, "ip_limit"

            new_used = used + 1
            conn.execute(
                """
                INSERT INTO guest_usage (guest_id, ip_hash, msg_count, updated_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(guest_id) DO UPDATE SET
                    msg_count = guest_usage.msg_count + 1,
                    ip_hash = excluded.ip_hash,
                    updated_at = excluded.updated_at
                """,
                (guest_id, ip_hash, new_used, now),
            )
            conn.commit()
            return True, new_used, "ok"
        finally:
            conn.close()


# ---------------------------------------------------------------------------
# Personal Space Characters & Encrypted Messages (SQLite + PostgreSQL)
# ---------------------------------------------------------------------------
def _row_to_pchar(row: Any) -> Dict[str, Any]:
    backstory = decrypt_text(row["backstory_enc"]) if row["backstory_enc"] else ""
    mem_raw = decrypt_text(row["memory_enc"]) if row["memory_enc"] else "[]"
    try:
        mem_list = json.loads(mem_raw) if mem_raw else []
        if not isinstance(mem_list, list):
            mem_list = []
    except Exception:
        mem_list = []
    return {
        "id": row["id"],
        "owner": row["owner"],
        "name": row["name"],
        "gender": row["gender"] or "",
        "relation": row["relation"] or "",
        "tone": row["tone"] or "",
        "language": row["language"] or "hinglish",
        "backstory": backstory,
        "memory": mem_list,
        "is_preset": bool(row["is_preset"]),
        "created_at": int(row["created_at"]),
    }


def db_list_personal_chars(owner: str) -> List[Dict[str, Any]]:
    with _DB_LOCK:
        conn = get_conn()
        try:
            # Remove untouched legacy preset characters safely (preserves any chats already started)
            conn.execute(
                "DELETE FROM personal_characters WHERE owner=? AND is_preset=1 AND id NOT IN (SELECT character_id FROM personal_messages WHERE owner=?)",
                (owner, owner),
            )
            conn.commit()
            rows = conn.execute(
                "SELECT * FROM personal_characters WHERE owner=? ORDER BY is_preset DESC, created_at ASC",
                (owner,),
            ).fetchall()
            chars = [_row_to_pchar(r) for r in rows]
            for c in chars:
                cnt_row = conn.execute(
                    "SELECT COUNT(*) AS cnt, MAX(created_at) AS last_at FROM personal_messages WHERE character_id=? AND owner=?",
                    (c["id"], owner),
                ).fetchone()
                c["message_count"] = int(cnt_row["cnt"] if cnt_row else 0)
                c["last_message_at"] = int(cnt_row["last_at"] if (cnt_row and cnt_row["last_at"]) else 0)
                last_row = conn.execute(
                    "SELECT bubbles_json_enc FROM personal_messages WHERE character_id=? AND owner=? ORDER BY created_at DESC LIMIT 1",
                    (c["id"], owner),
                ).fetchone()
                preview = ""
                if last_row and last_row["bubbles_json_enc"]:
                    try:
                        b = json.loads(decrypt_text(last_row["bubbles_json_enc"]))
                        preview = str(b[-1] if isinstance(b, list) and b else "").strip()[:60]
                    except Exception:
                        preview = ""
                c["last_message"] = preview
            chars.sort(key=lambda x: (-(x["last_message_at"] or 0), -int(x["is_preset"]), x["created_at"]))
            return chars
        finally:
            conn.close()


def db_get_personal_char(char_id: str, owner: str) -> Optional[Dict[str, Any]]:
    with _DB_LOCK:
        conn = get_conn()
        try:
            row = conn.execute(
                "SELECT * FROM personal_characters WHERE id=? AND owner=?",
                (char_id, owner),
            ).fetchone()
            return _row_to_pchar(row) if row else None
        finally:
            conn.close()


def db_create_personal_char(
    char_id: str,
    owner: str,
    name: str,
    gender: str = "",
    relation: str = "",
    tone: str = "",
    language: str = "hinglish",
    backstory: str = "",
    is_preset: bool = False,
) -> Dict[str, Any]:
    now = int(time.time())
    with _DB_LOCK:
        conn = get_conn()
        try:
            conn.execute(
                """
                INSERT INTO personal_characters
                    (id, owner, name, gender, relation, tone, language, backstory_enc, memory_enc, is_preset, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    char_id,
                    owner,
                    name[:40],
                    gender[:20],
                    relation[:50],
                    tone[:80],
                    language[:20],
                    encrypt_text(backstory[:600]),
                    encrypt_text("[]"),
                    1 if is_preset else 0,
                    now,
                ),
            )
            conn.commit()
            row = conn.execute("SELECT * FROM personal_characters WHERE id=?", (char_id,)).fetchone()
            return _row_to_pchar(row)
        finally:
            conn.close()


def db_delete_personal_char(char_id: str, owner: str) -> bool:
    with _DB_LOCK:
        conn = get_conn()
        try:
            cur = conn.execute(
                "DELETE FROM personal_characters WHERE id=? AND owner=?",
                (char_id, owner),
            )
            conn.commit()
            return cur.rowcount > 0
        finally:
            conn.close()


def db_update_personal_memory(char_id: str, owner: str, memory_items: List[str]) -> None:
    clean = [str(x).strip()[:140] for x in (memory_items or []) if str(x).strip()][-12:]
    with _DB_LOCK:
        conn = get_conn()
        try:
            conn.execute(
                "UPDATE personal_characters SET memory_enc=? WHERE id=? AND owner=?",
                (encrypt_text(json.dumps(clean, ensure_ascii=False)), char_id, owner),
            )
            conn.commit()
        finally:
            conn.close()


def db_list_personal_msgs(char_id: str, owner: str, limit: int = 200) -> List[Dict[str, Any]]:
    with _DB_LOCK:
        conn = get_conn()
        try:
            rows = conn.execute(
                "SELECT * FROM personal_messages WHERE character_id=? AND owner=? ORDER BY created_at ASC LIMIT ?",
                (char_id, owner, limit),
            ).fetchall()
            out: List[Dict[str, Any]] = []
            for r in rows:
                raw = decrypt_text(r["bubbles_json_enc"]) if r["bubbles_json_enc"] else "[]"
                try:
                    bubbles = json.loads(raw)
                    if not isinstance(bubbles, list):
                        bubbles = [str(bubbles)]
                except Exception:
                    bubbles = [raw] if raw else []
                out.append(
                    {
                        "id": r["id"],
                        "character_id": r["character_id"],
                        "role": r["role"],
                        "bubbles": [str(b) for b in bubbles if str(b).strip()],
                        "created_at": int(r["created_at"]),
                    }
                )
            return out
        finally:
            conn.close()


def db_add_personal_msg(msg_id: str, char_id: str, owner: str, role: str, bubbles: List[str]) -> Dict[str, Any]:
    now = int(time.time())
    clean = [str(b).strip() for b in bubbles if str(b).strip()][:4]
    with _DB_LOCK:
        conn = get_conn()
        try:
            conn.execute(
                """
                INSERT INTO personal_messages (id, character_id, owner, role, bubbles_json_enc, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (msg_id, char_id, owner, role, encrypt_text(json.dumps(clean, ensure_ascii=False)), now),
            )
            conn.commit()
        finally:
            conn.close()
    return {"id": msg_id, "character_id": char_id, "role": role, "bubbles": clean, "created_at": now}


def db_clear_personal_msgs(char_id: str, owner: str) -> None:
    with _DB_LOCK:
        conn = get_conn()
        try:
            conn.execute("DELETE FROM personal_messages WHERE character_id=? AND owner=?", (char_id, owner))
            conn.commit()
        finally:
            conn.close()


# Initialize schema & auto-migrate legacy JSON files on import (non-fatal if DB is waking up on Render boot)
try:
    init_db()
except Exception as _boot_err:
    print(f"[NEURON DB] warning: init_db failed on import (will retry safely on startup/request): {_boot_err}", flush=True)
