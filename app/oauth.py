from __future__ import annotations

import hashlib
import hmac
import re
import secrets
import time
from typing import Any, Dict, Optional, Tuple
from urllib.parse import urlencode

import httpx

from app.config import get_settings
from app.db import get_conn, log_event

# Ephemeral CSRF state tokens for OAuth flows (10-minute TTL)
_OAUTH_STATES: Dict[str, Tuple[str, float]] = {}
_OAUTH_STATE_TTL = 600
_OTP_TTL_SECONDS = 5 * 60
_OTP_RESEND_COOLDOWN = 30
_OTP_MAX_ATTEMPTS = 5
_OTP_PBKDF2_ROUNDS = 100_000


def _issue_oauth_state(provider: str) -> str:
    now = time.time()
    for k in [k for k, (_, exp) in _OAUTH_STATES.items() if exp < now]:
        _OAUTH_STATES.pop(k, None)
    st = secrets.token_urlsafe(24)
    _OAUTH_STATES[st] = (provider, now + _OAUTH_STATE_TTL)
    return st


def verify_oauth_state(state: str, provider: str) -> bool:
    rec = _OAUTH_STATES.pop((state or "").strip(), None)
    if not rec:
        return False
    expected_provider, exp = rec
    return expected_provider == provider and exp >= time.time()


def get_oauth_availability() -> Dict[str, bool]:
    s = get_settings()
    return {
        "google": bool(s.get("GOOGLE_CLIENT_ID") and s.get("GOOGLE_CLIENT_SECRET")),
        "github": bool(s.get("GITHUB_CLIENT_ID") and s.get("GITHUB_CLIENT_SECRET")),
        "facebook": bool(s.get("FACEBOOK_APP_ID") and s.get("FACEBOOK_APP_SECRET")),
        "phone_otp": bool(
            s.get("FAST2SMS_API_KEY")
            or (s.get("TWILIO_ACCOUNT_SID") and s.get("TWILIO_AUTH_TOKEN") and s.get("TWILIO_PHONE_NUMBER"))
        ),
    }


def build_oauth_authorize_url(provider: str, redirect_uri: str) -> str:
    s = get_settings()
    p = (provider or "").lower()
    st = _issue_oauth_state(p)

    if p == "google":
        cid = s.get("GOOGLE_CLIENT_ID")
        if not (cid and s.get("GOOGLE_CLIENT_SECRET")):
            raise ValueError("Google Sign-In is not configured yet. Add GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET in Admin → API Keys or Render Environment.")
        params = {
            "client_id": cid,
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "scope": "openid email profile",
            "state": st,
            "prompt": "select_account",
        }
        return f"https://accounts.google.com/o/oauth2/v2/auth?{urlencode(params)}"

    if p == "github":
        cid = s.get("GITHUB_CLIENT_ID")
        if not (cid and s.get("GITHUB_CLIENT_SECRET")):
            raise ValueError("GitHub Sign-In is not configured yet. Add GITHUB_CLIENT_ID and GITHUB_CLIENT_SECRET in Admin → API Keys or Render Environment.")
        params = {
            "client_id": cid,
            "redirect_uri": redirect_uri,
            "scope": "read:user user:email",
            "state": st,
        }
        return f"https://github.com/login/oauth/authorize?{urlencode(params)}"

    if p == "facebook":
        aid = s.get("FACEBOOK_APP_ID")
        if not (aid and s.get("FACEBOOK_APP_SECRET")):
            raise ValueError("Facebook Sign-In is not configured yet. Add FACEBOOK_APP_ID and FACEBOOK_APP_SECRET in Admin → API Keys or Render Environment.")
        params = {
            "client_id": aid,
            "redirect_uri": redirect_uri,
            "scope": "public_profile,email",
            "state": st,
            "response_type": "code",
        }
        return f"https://www.facebook.com/v20.0/dialog/oauth?{urlencode(params)}"

    raise ValueError(f"Unsupported OAuth provider: {provider}")


def exchange_oauth_code(provider: str, code: str, redirect_uri: str) -> Dict[str, str]:
    s = get_settings()
    p = (provider or "").lower()

    with httpx.Client(timeout=12.0) as client:
        if p == "google":
            tok_r = client.post(
                "https://oauth2.googleapis.com/token",
                data={
                    "code": code,
                    "client_id": s["GOOGLE_CLIENT_ID"],
                    "client_secret": s["GOOGLE_CLIENT_SECRET"],
                    "redirect_uri": redirect_uri,
                    "grant_type": "authorization_code",
                },
            )
            tok_r.raise_for_status()
            access_token = tok_r.json().get("access_token", "")
            if not access_token:
                raise ValueError("Google did not return an access token.")
            info_r = client.get(
                "https://openidconnect.googleapis.com/v1/userinfo",
                headers={"Authorization": f"Bearer {access_token}"},
            )
            info_r.raise_for_status()
            info = info_r.json()
            return {
                "provider": "google",
                "oauth_id": str(info.get("sub") or ""),
                "email": str(info.get("email") or "").strip().lower(),
                "display_name": str(info.get("name") or info.get("given_name") or "Google User").strip()[:60],
            }

        if p == "github":
            tok_r = client.post(
                "https://github.com/login/oauth/access_token",
                headers={"Accept": "application/json"},
                data={
                    "client_id": s["GITHUB_CLIENT_ID"],
                    "client_secret": s["GITHUB_CLIENT_SECRET"],
                    "code": code,
                    "redirect_uri": redirect_uri,
                },
            )
            tok_r.raise_for_status()
            access_token = tok_r.json().get("access_token", "")
            if not access_token:
                raise ValueError("GitHub did not return an access token.")
            headers = {"Authorization": f"Bearer {access_token}", "Accept": "application/vnd.github+json"}
            info = client.get("https://api.github.com/user", headers=headers).json()
            email = str(info.get("email") or "").strip().lower()
            if not email:
                try:
                    emails = client.get("https://api.github.com/user/emails", headers=headers).json()
                    if isinstance(emails, list):
                        primary = next((e for e in emails if e.get("primary") and e.get("verified")), None)
                        first = emails[0] if emails else None
                        chosen = primary or first
                        if chosen:
                            email = str(chosen.get("email") or "").strip().lower()
                except Exception:
                    pass
            return {
                "provider": "github",
                "oauth_id": str(info.get("id") or ""),
                "email": email,
                "display_name": str(info.get("name") or info.get("login") or "GitHub User").strip()[:60],
            }

        if p == "facebook":
            tok_r = client.get(
                "https://graph.facebook.com/v20.0/oauth/access_token",
                params={
                    "client_id": s["FACEBOOK_APP_ID"],
                    "client_secret": s["FACEBOOK_APP_SECRET"],
                    "redirect_uri": redirect_uri,
                    "code": code,
                },
            )
            tok_r.raise_for_status()
            access_token = tok_r.json().get("access_token", "")
            if not access_token:
                raise ValueError("Facebook did not return an access token.")
            info = client.get(
                "https://graph.facebook.com/me",
                params={"fields": "id,name,email", "access_token": access_token},
            ).json()
            return {
                "provider": "facebook",
                "oauth_id": str(info.get("id") or ""),
                "email": str(info.get("email") or "").strip().lower(),
                "display_name": str(info.get("name") or "Facebook User").strip()[:60],
            }

    raise ValueError(f"Unsupported OAuth provider: {provider}")


# ---------------------------------------------------------------------------
# Phone Number + OTP System (Hashed PBKDF2 OTP + Fast2SMS / Twilio)
# ---------------------------------------------------------------------------
def normalize_phone(raw_phone: str) -> str:
    digits = re.sub(r"[^\d+]", "", (raw_phone or "").strip())
    if digits.startswith("+"):
        pure = re.sub(r"\D", "", digits)
        if len(pure) < 10 or len(pure) > 15:
            raise ValueError("Enter a valid phone number with country code (e.g. +919876543210).")
        return f"+{pure}"
    pure = re.sub(r"\D", "", digits)
    if len(pure) == 10:
        return f"+91{pure}"  # Default India country code for 10-digit numbers
    if 11 <= len(pure) <= 15:
        return f"+{pure}"
    raise ValueError("Enter a valid 10-digit mobile number.")


def _hash_otp(otp: str, salt_hex: str) -> str:
    dk = hashlib.pbkdf2_hmac("sha256", otp.encode("utf-8"), bytes.fromhex(salt_hex), _OTP_PBKDF2_ROUNDS)
    return dk.hex()


def _send_sms_otp(phone: str, otp: str) -> str:
    s = get_settings()
    msg = f"Your NEURON AI login OTP is {otp}. Valid for 5 minutes. Do not share it."

    # 1) Fast2SMS (popular Indian SMS gateway)
    f2s_key = s.get("FAST2SMS_API_KEY", "").strip()
    if f2s_key:
        ten_digit = re.sub(r"\D", "", phone)[-10:]
        with httpx.Client(timeout=10.0) as client:
            r = client.post(
                "https://www.fast2sms.com/dev/bulkV2",
                headers={"authorization": f2s_key, "Content-Type": "application/json"},
                json={"route": "otp", "variables_values": otp, "numbers": ten_digit},
            )
            if r.status_code >= 400:
                raise ValueError(f"Fast2SMS failed ({r.status_code}): check FAST2SMS_API_KEY.")
            return "fast2sms"

    # 2) Twilio (global + India SMS)
    sid = s.get("TWILIO_ACCOUNT_SID", "").strip()
    tok = s.get("TWILIO_AUTH_TOKEN", "").strip()
    sender = s.get("TWILIO_PHONE_NUMBER", "").strip()
    if sid and tok and sender:
        with httpx.Client(timeout=12.0) as client:
            r = client.post(
                f"https://api.twilio.com/2010-04-01/Accounts/{sid}/Messages.json",
                auth=(sid, tok),
                data={"From": sender, "To": phone, "Body": msg},
            )
            if r.status_code >= 400:
                raise ValueError(f"Twilio SMS failed ({r.status_code}): verify Twilio credentials.")
            return "twilio"

    raise ValueError(
        "SMS OTP provider is not configured yet. Admin: add FAST2SMS_API_KEY or TWILIO_* credentials in Render Environment Variables or Settings → API Keys."
    )


def create_and_send_phone_otp(raw_phone: str) -> Dict[str, Any]:
    phone = normalize_phone(raw_phone)
    now = int(time.time())

    # Check SMS provider BEFORE storing anything so users get an instant clear message
    if not get_oauth_availability()["phone_otp"]:
        raise ValueError(
            "Phone OTP SMS is not configured yet. Admin: add FAST2SMS_API_KEY or Twilio keys in Render Environment or Admin → API Keys."
        )

    conn = get_conn()
    try:
        row = conn.execute("SELECT last_sent_at FROM otp_codes WHERE phone=?", (phone,)).fetchone()
        if row and (now - int(row["last_sent_at"])) < _OTP_RESEND_COOLDOWN:
            wait = _OTP_RESEND_COOLDOWN - (now - int(row["last_sent_at"]))
            raise ValueError(f"Please wait {wait}s before requesting another OTP.")

        otp = str(secrets.randbelow(900000) + 100000)
        salt = secrets.token_hex(16)
        code_hash = _hash_otp(otp, salt)
        provider = _send_sms_otp(phone, otp)

        conn.execute(
            """
            INSERT INTO otp_codes (phone, code_hash, salt, expires_at, attempts, last_sent_at)
            VALUES (?, ?, ?, ?, 0, ?)
            ON CONFLICT(phone) DO UPDATE SET
                code_hash=excluded.code_hash,
                salt=excluded.salt,
                expires_at=excluded.expires_at,
                attempts=0,
                last_sent_at=excluded.last_sent_at
            """,
            (phone, code_hash, salt, now + _OTP_TTL_SECONDS, now),
        )
        conn.commit()
    finally:
        conn.close()

    log_event("system", "otp_sent", f"phone=***{phone[-4:]} via={provider}")
    return {"ok": True, "phone": phone, "expires_in": _OTP_TTL_SECONDS, "provider": provider}


def verify_phone_otp(raw_phone: str, otp: str) -> str:
    phone = normalize_phone(raw_phone)
    clean_otp = re.sub(r"\D", "", (otp or "").strip())
    if len(clean_otp) != 6:
        raise ValueError("Enter the 6-digit OTP.")

    now = int(time.time())
    conn = get_conn()
    try:
        row = conn.execute("SELECT * FROM otp_codes WHERE phone=?", (phone,)).fetchone()
        if not row:
            raise ValueError("No OTP requested for this number. Tap Send OTP first.")
        if int(row["expires_at"]) < now:
            conn.execute("DELETE FROM otp_codes WHERE phone=?", (phone,))
            conn.commit()
            raise ValueError("OTP expired. Please request a new OTP.")
        attempts = int(row["attempts"] or 0)
        if attempts >= _OTP_MAX_ATTEMPTS:
            conn.execute("DELETE FROM otp_codes WHERE phone=?", (phone,))
            conn.commit()
            raise ValueError("Too many wrong OTP attempts. Please request a new OTP.")

        expected = str(row["code_hash"])
        actual = _hash_otp(clean_otp, str(row["salt"]))
        if not hmac.compare_digest(actual, expected):
            conn.execute("UPDATE otp_codes SET attempts=? WHERE phone=?", (attempts + 1, phone))
            conn.commit()
            raise ValueError("Incorrect OTP. Please try again.")

        conn.execute("DELETE FROM otp_codes WHERE phone=?", (phone,))
        conn.commit()
    finally:
        conn.close()

    return phone
