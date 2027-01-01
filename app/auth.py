from __future__ import annotations

import hashlib
import hmac
import re
import secrets
import time
from typing import Any, Dict, List, Optional

from fastapi import HTTPException, Request

from app.db import (
    db_get_chat_lock_credentials,
    db_get_usage_today,
    db_is_signup_open,
    db_set_chat_lock_credentials,
    get_conn,
    hash_session_token,
    log_event,
)

SESSION_COOKIE_NAME = "neuron_session"
SESSION_TTL_SECONDS = 30 * 24 * 3600  # 30 days persistent login
PBKDF2_ITERATIONS = 210_000


def _clean_username(username: str) -> str:
    u = (username or "").strip().lower()
    if not re.fullmatch(r"[a-z0-9._-]{3,32}", u):
        raise ValueError("Username must be 3–32 characters (letters, numbers, ., _, -).")
    return u


def _hash_password(password: str, salt_hex: Optional[str] = None) -> tuple[str, str]:
    if not password or len(password) < 4:
        raise ValueError("Password must be at least 4 characters.")
    salt = salt_hex or secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        bytes.fromhex(salt),
        PBKDF2_ITERATIONS,
    )
    return dk.hex(), salt


def _verify_password(password: str, expected_hash: str, salt_hex: str) -> bool:
    try:
        actual_hash, _ = _hash_password(password, salt_hex=salt_hex)
        return hmac.compare_digest(actual_hash, expected_hash)
    except Exception:
        return False


def _row_to_public_user(row: Any) -> Dict[str, Any]:
    uname = row["username"]
    return {
        "username": uname,
        "display_name": row["display_name"] or uname,
        "role": row["role"],
        "disabled": bool(row["disabled"]),
        "daily_limit": int(row["daily_limit"]) if "daily_limit" in row.keys() and row["daily_limit"] is not None else 0,
        "usage_today": db_get_usage_today(uname),
        "onboarded": bool(row["onboarded"]) if "onboarded" in row.keys() and row["onboarded"] is not None else False,
        "accepted_version": str(row["accepted_version"] or "") if "accepted_version" in row.keys() else "",
        "created_at": int(row["created_at"]),
        "last_login_at": int(row["last_login_at"]),
    }


def set_user_accepted_version(username: str, version: str) -> Dict[str, Any]:
    clean_ver = (version or "").strip()[:32]
    conn = get_conn()
    try:
        conn.execute("UPDATE users SET accepted_version=? WHERE username=?", (clean_ver, username))
        conn.commit()
        row = conn.execute("SELECT * FROM users WHERE username=?", (username,)).fetchone()
        if not row:
            raise ValueError("Account not found.")
    finally:
        conn.close()
    return _row_to_public_user(row)


def update_user_profile(username: str, display_name: str) -> Dict[str, Any]:
    clean_name = re.sub(r"\s+", " ", (display_name or "").strip())[:50]
    if len(clean_name) < 1:
        raise ValueError("Please enter your name.")
    conn = get_conn()
    try:
        conn.execute(
            "UPDATE users SET display_name=?, onboarded=1 WHERE username=?",
            (clean_name, username),
        )
        conn.commit()
        row = conn.execute("SELECT * FROM users WHERE username=?", (username,)).fetchone()
        if not row:
            raise ValueError("Account not found.")
    finally:
        conn.close()
    log_event(username, "profile_update", f"name_set={len(clean_name)}chars")
    return _row_to_public_user(row)


def has_any_users() -> bool:
    conn = get_conn()
    try:
        return conn.execute("SELECT 1 FROM users LIMIT 1").fetchone() is not None
    finally:
        conn.close()


def register_user(username: str, password: str, display_name: str = "", admin_override: bool = False) -> Dict[str, Any]:
    uname = _clean_username(username)
    dname = (display_name or uname).strip()[:60]
    pw_hash, salt = _hash_password(password)
    now = int(time.time())

    conn = get_conn()
    try:
        if conn.execute("SELECT 1 FROM users WHERE username=?", (uname,)).fetchone():
            raise ValueError("That username is already taken.")

        user_count = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        is_first = user_count == 0
        if not is_first and not admin_override and not db_is_signup_open():
            raise ValueError("Public signup is currently closed (invite-only mode). Ask the Admin to create your account.")
        role = "admin" if is_first else "user"
        final_display = dname or ("Karan Kumar" if is_first else uname)

        conn.execute(
            """
            INSERT INTO users
                (username, display_name, role, password_hash, salt, disabled, created_at, last_login_at)
            VALUES (?, ?, ?, ?, ?, 0, ?, ?)
            """,
            (uname, final_display, role, pw_hash, salt, now, now),
        )
        raw_token = secrets.token_urlsafe(32)
        conn.execute("DELETE FROM sessions WHERE expires_at < ?", (now,))
        conn.execute(
            "INSERT INTO sessions (token_hash, username, created_at, expires_at) VALUES (?, ?, ?, ?)",
            (hash_session_token(raw_token), uname, now, now + SESSION_TTL_SECONDS),
        )
        conn.commit()
        row = conn.execute("SELECT * FROM users WHERE username=?", (uname,)).fetchone()
    finally:
        conn.close()

    log_event(uname, "register", f"role={role}")
    return {"user": _row_to_public_user(row), "token": raw_token}


def login_user(username: str, password: str) -> Dict[str, Any]:
    uname = (username or "").strip().lower()
    now = int(time.time())
    conn = get_conn()
    try:
        row = conn.execute("SELECT * FROM users WHERE username=?", (uname,)).fetchone()
        if not row or not _verify_password(password, row["password_hash"], row["salt"]):
            log_event(uname or "unknown", "login_failed", "invalid credentials")
            raise ValueError("Invalid username or password.")
        if row["disabled"]:
            log_event(uname, "login_blocked", "account disabled")
            raise ValueError("This account has been disabled by the Admin.")

        conn.execute("UPDATE users SET last_login_at=? WHERE username=?", (now, uname))
        raw_token = secrets.token_urlsafe(32)
        conn.execute("DELETE FROM sessions WHERE expires_at < ?", (now,))
        conn.execute(
            "INSERT INTO sessions (token_hash, username, created_at, expires_at) VALUES (?, ?, ?, ?)",
            (hash_session_token(raw_token), uname, now, now + SESSION_TTL_SECONDS),
        )
        conn.commit()
        updated = conn.execute("SELECT * FROM users WHERE username=?", (uname,)).fetchone()
    finally:
        conn.close()

    log_event(uname, "login", "success")
    return {"user": _row_to_public_user(updated), "token": raw_token}


def create_device_session(username: str) -> Dict[str, Any]:
    """Create a fresh persistent session token for an already-verified account (used by Desktop JARVIS pairing)."""
    uname = (username or "").strip().lower()
    now = int(time.time())
    conn = get_conn()
    try:
        row = conn.execute("SELECT * FROM users WHERE username=?", (uname,)).fetchone()
        if not row:
            raise ValueError("Account not found.")
        if row["disabled"]:
            raise ValueError("This account has been disabled.")
        raw_token = secrets.token_urlsafe(32)
        conn.execute("DELETE FROM sessions WHERE expires_at < ?", (now,))
        conn.execute(
            "INSERT INTO sessions (token_hash, username, created_at, expires_at) VALUES (?, ?, ?, ?)",
            (hash_session_token(raw_token), uname, now, now + SESSION_TTL_SECONDS),
        )
        conn.commit()
    finally:
        conn.close()
    log_event(uname, "device_pair_login", "paired desktop JARVIS")
    return {"user": _row_to_public_user(row), "token": raw_token}


def logout_token(raw_token: Optional[str]) -> None:
    if not raw_token:
        return
    tok_hash = hash_session_token(raw_token)
    conn = get_conn()
    try:
        row = conn.execute("SELECT username FROM sessions WHERE token_hash=?", (tok_hash,)).fetchone()
        conn.execute("DELETE FROM sessions WHERE token_hash=?", (tok_hash,))
        conn.commit()
        if row:
            log_event(row["username"], "logout", "session revoked")
    finally:
        conn.close()


def get_session_user(raw_token: Optional[str]) -> Optional[Dict[str, Any]]:
    if not raw_token:
        return None
    tok_hash = hash_session_token(raw_token)
    now = int(time.time())
    conn = get_conn()
    try:
        row = conn.execute(
            """
            SELECT u.*, s.expires_at
            FROM sessions s
            JOIN users u ON u.username = s.username
            WHERE s.token_hash = ?
            """,
            (tok_hash,),
        ).fetchone()
        if not row:
            return None
        if int(row["expires_at"]) < now:
            conn.execute("DELETE FROM sessions WHERE token_hash=?", (tok_hash,))
            conn.commit()
            return None
        if row["disabled"]:
            return None
        return _row_to_public_user(row)
    finally:
        conn.close()


def list_all_users() -> List[Dict[str, Any]]:
    conn = get_conn()
    try:
        rows = conn.execute(
            "SELECT * FROM users ORDER BY CASE WHEN role='admin' THEN 0 ELSE 1 END, created_at ASC"
        ).fetchall()
        return [_row_to_public_user(r) for r in rows]
    finally:
        conn.close()


def admin_update_user(
    actor_username: str,
    target_username: str,
    role: Optional[str] = None,
    disabled: Optional[bool] = None,
    new_password: Optional[str] = None,
    daily_limit: Optional[int] = None,
) -> Dict[str, Any]:
    uname = (target_username or "").strip().lower()
    conn = get_conn()
    try:
        row = conn.execute("SELECT * FROM users WHERE username=?", (uname,)).fetchone()
        if not row:
            raise ValueError("User not found.")

        if role is not None:
            if role not in {"admin", "user"}:
                raise ValueError("Role must be 'admin' or 'user'.")
            if uname == actor_username and role != "admin":
                raise ValueError("You cannot remove your own Admin role.")
            conn.execute("UPDATE users SET role=? WHERE username=?", (role, uname))

        if disabled is not None:
            if uname == actor_username and disabled:
                raise ValueError("You cannot disable your own Admin account.")
            conn.execute("UPDATE users SET disabled=? WHERE username=?", (1 if disabled else 0, uname))
            if disabled:
                conn.execute("DELETE FROM sessions WHERE username=?", (uname,))

        if daily_limit is not None:
            lim = max(0, min(10000, int(daily_limit)))
            conn.execute("UPDATE users SET daily_limit=? WHERE username=?", (lim, uname))

        if new_password:
            pw_hash, salt = _hash_password(new_password)
            conn.execute("UPDATE users SET password_hash=?, salt=? WHERE username=?", (pw_hash, salt, uname))
            conn.execute("DELETE FROM sessions WHERE username=?", (uname,))

        conn.commit()
        updated = conn.execute("SELECT * FROM users WHERE username=?", (uname,)).fetchone()
    finally:
        conn.close()

    log_event(actor_username, "admin_update_user", f"target={uname} role={role} disabled={disabled} limit={daily_limit}")
    return _row_to_public_user(updated)


def admin_delete_user(actor_username: str, target_username: str) -> None:
    uname = (target_username or "").strip().lower()
    if uname == actor_username:
        raise ValueError("You cannot delete your own Admin account.")
    conn = get_conn()
    try:
        cur = conn.execute("DELETE FROM users WHERE username=?", (uname,))
        if cur.rowcount == 0:
            raise ValueError("User not found.")
        conn.commit()
    finally:
        conn.close()
    log_event(actor_username, "admin_delete_user", f"target={uname}")


def delete_own_account(username: str, password: str) -> List[str]:
    """Verify password and permanently delete the user's account and database records.
    Returns stored_path values of files/generated_files to unlink from disk.
    """
    uname = (username or "").strip().lower()
    conn = get_conn()
    paths_to_remove: List[str] = []
    try:
        row = conn.execute("SELECT * FROM users WHERE username=?", (uname,)).fetchone()
        if not row:
            raise ValueError("Account not found.")
        if not _verify_password(password or "", row["password_hash"], row["salt"]):
            raise ValueError("Incorrect password.")
        if row["role"] == "admin":
            admin_cnt = conn.execute("SELECT COUNT(*) FROM users WHERE role='admin'").fetchone()[0]
            total_cnt = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
            if admin_cnt <= 1 and total_cnt > 1:
                raise ValueError("You are the only Admin. Promote another user to Admin before deleting your account.")

        for fr in conn.execute("SELECT stored_path FROM files WHERE owner=?", (uname,)).fetchall():
            if fr["stored_path"]:
                paths_to_remove.append(str(fr["stored_path"]))
        for gr in conn.execute("SELECT stored_path FROM generated_files WHERE owner=?", (uname,)).fetchall():
            if gr["stored_path"]:
                paths_to_remove.append(str(gr["stored_path"]))

        conn.execute("DELETE FROM files WHERE owner=?", (uname,))
        conn.execute("DELETE FROM generated_files WHERE owner=?", (uname,))
        conn.execute("DELETE FROM users WHERE username=?", (uname,))
        conn.commit()
    finally:
        conn.close()

    log_event(uname, "self_delete_account", "user permanently deleted own account")
    return paths_to_remove


def login_or_register_external(
    provider: str,
    oauth_id: str,
    display_name: str = "",
    email: str = "",
    phone: str = "",
) -> Dict[str, Any]:
    """Find or create an account authenticated via Google, GitHub, Facebook, or Phone OTP."""
    p = (provider or "").strip().lower()
    oid = (oauth_id or phone or "").strip()
    if not p or not oid:
        raise ValueError("Invalid external login identity.")
    now = int(time.time())
    conn = get_conn()
    try:
        from app.config import get_settings
        admin_email = (get_settings().get("ADMIN_EMAIL") or "karank55509@gmail.com").strip().lower()
        clean_email = (email or "").strip().lower()
        is_admin_email = bool(clean_email and clean_email == admin_email)

        row = None
        if phone:
            row = conn.execute("SELECT * FROM users WHERE phone=?", (phone,)).fetchone()
        if not row:
            row = conn.execute(
                "SELECT * FROM users WHERE oauth_provider=? AND oauth_id=?",
                (p, oid),
            ).fetchone()
        if not row and clean_email:
            row = conn.execute("SELECT * FROM users WHERE email=?", (clean_email,)).fetchone()
        if not row and is_admin_email:
            # Link verified admin email to the existing local admin account if it has no email yet
            row = conn.execute(
                "SELECT * FROM users WHERE role='admin' AND (email IS NULL OR email='') ORDER BY created_at ASC LIMIT 1"
            ).fetchone()

        if row:
            if row["disabled"]:
                raise ValueError("This account has been disabled by the Admin.")
            uname = row["username"]
            if is_admin_email and row["role"] != "admin":
                conn.execute("UPDATE users SET role='admin', email=?, last_login_at=? WHERE username=?", (clean_email, now, uname))
            elif is_admin_email and not (row["email"] if "email" in row.keys() else ""):
                conn.execute("UPDATE users SET email=?, last_login_at=? WHERE username=?", (clean_email, now, uname))
            else:
                conn.execute("UPDATE users SET last_login_at=? WHERE username=?", (now, uname))
        else:
            user_count = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
            is_first = user_count == 0
            if not is_first and not is_admin_email and not db_is_signup_open():
                raise ValueError("Public signup is currently closed (invite-only mode).")
            role = "admin" if (is_first or is_admin_email) else "user"
            base = re.sub(r"[^a-z0-9]", "", (clean_email.split("@")[0] if clean_email else (phone[-10:] if phone else display_name)).lower())[:16] or p
            uname = f"{p[:2]}_{base}"[:26]
            suffix = 1
            while conn.execute("SELECT 1 FROM users WHERE username=?", (uname,)).fetchone():
                uname = f"{p[:2]}_{base[:20]}{suffix}"
                suffix += 1
            # Random unusable password hash for OAuth/OTP accounts (users can still set one later if desired)
            pw_hash, salt = _hash_password(secrets.token_urlsafe(24))
            final_display = (display_name or (f"User {phone[-4:]}" if phone else uname)).strip()[:60]
            conn.execute(
                """
                INSERT INTO users
                    (username, display_name, role, password_hash, salt, disabled, created_at, last_login_at, email, phone, oauth_provider, oauth_id)
                VALUES (?, ?, ?, ?, ?, 0, ?, ?, ?, ?, ?, ?)
                """,
                (uname, final_display, role, pw_hash, salt, now, now, clean_email, phone or "", p, oid),
            )

        raw_token = secrets.token_urlsafe(32)
        conn.execute("DELETE FROM sessions WHERE expires_at < ?", (now,))
        conn.execute(
            "INSERT INTO sessions (token_hash, username, created_at, expires_at) VALUES (?, ?, ?, ?)",
            (hash_session_token(raw_token), uname, now, now + SESSION_TTL_SECONDS),
        )
        conn.commit()
        user_row = conn.execute("SELECT * FROM users WHERE username=?", (uname,)).fetchone()
    finally:
        conn.close()

    log_event(uname, f"login_{p}", "external auth success")
    return {"user": _row_to_public_user(user_row), "token": raw_token}


def require_user(request: Request) -> Dict[str, Any]:
    token = request.cookies.get(SESSION_COOKIE_NAME)
    user = get_session_user(token)
    if not user:
        raise HTTPException(status_code=401, detail="Please log in to use NEURON.")
    return user


def require_admin(request: Request) -> Dict[str, Any]:
    user = require_user(request)
    if user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Admin access required.")
    return user


# ---------------------------------------------------------------------------
# Private Chat Lock PIN Management
# ---------------------------------------------------------------------------
def has_chat_lock_pin(username: str) -> bool:
    h, s = db_get_chat_lock_credentials(username)
    return bool(h and s)


def verify_chat_lock_pin(username: str, pin: str) -> bool:
    h, s = db_get_chat_lock_credentials(username)
    if not (h and s):
        return False
    return _verify_password(pin or "", h, s)


def set_chat_lock_pin(username: str, new_pin: str, current_pin: Optional[str] = None) -> None:
    clean_pin = (new_pin or "").strip()
    if len(clean_pin) < 4 or len(clean_pin) > 16:
        raise ValueError("Chat Lock PIN must be 4–16 digits or characters.")
    if has_chat_lock_pin(username):
        if not current_pin or not verify_chat_lock_pin(username, current_pin):
            raise ValueError("Current Chat Lock PIN is incorrect.")
    pin_hash, salt = _hash_password(clean_pin)
    db_set_chat_lock_credentials(username, pin_hash, salt)
    log_event(username, "chat_lock_pin_set", "updated private chat lock PIN")
