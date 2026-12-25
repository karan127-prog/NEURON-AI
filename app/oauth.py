from __future__ import annotations

import base64
import hashlib
import hmac
import re
import secrets
import smtplib
import time
from email.message import EmailMessage
from typing import Any, Dict, Optional, Tuple
from urllib.parse import urlencode

import httpx

from app.config import get_settings
from app.db import get_conn, log_event

# Ephemeral CSRF state tokens for OAuth flows (10-minute TTL)
# Value: (provider, expires_at, pkce_code_verifier)
_OAUTH_STATES: Dict[str, Tuple[str, float, str]] = {}
_OAUTH_STATE_TTL = 600
_EMAIL_OTP_TTL = 5 * 60
_EMAIL_OTP_COOLDOWN = 30
_EMAIL_OTP_MAX_ATTEMPTS = 5
_EMAIL_OTP_ROUNDS = 100_000
_EMAIL_RE = re.compile(r"^[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}$")


def _issue_oauth_state(provider: str, code_verifier: str = "") -> str:
    now = time.time()
    for k in [k for k, (_, exp, _) in _OAUTH_STATES.items() if exp < now]:
        _OAUTH_STATES.pop(k, None)
    st = secrets.token_urlsafe(24)
    _OAUTH_STATES[st] = (provider, now + _OAUTH_STATE_TTL, code_verifier)
    return st


def verify_oauth_state(state: str, provider: str) -> Optional[str]:
    """Validate and consume OAuth state. Returns PKCE code_verifier (possibly empty string) or None."""
    rec = _OAUTH_STATES.pop((state or "").strip(), None)
    if not rec:
        return None
    expected_provider, exp, code_verifier = rec
    if expected_provider != provider or exp < time.time():
        return None
    return code_verifier


def get_oauth_availability() -> Dict[str, bool]:
    s = get_settings()
    return {
        "google": bool(s.get("GOOGLE_CLIENT_ID") and s.get("GOOGLE_CLIENT_SECRET")),
        "github": bool(s.get("GITHUB_CLIENT_ID") and s.get("GITHUB_CLIENT_SECRET")),
        "facebook": bool(s.get("FACEBOOK_APP_ID") and s.get("FACEBOOK_APP_SECRET")),
        "twitter": bool(s.get("TWITTER_CLIENT_ID") and s.get("TWITTER_CLIENT_SECRET")),
        "email_otp": bool(s.get("RESEND_API_KEY") or (s.get("SMTP_USER") and s.get("SMTP_PASS"))),
    }


def _pkce_pair() -> Tuple[str, str]:
    verifier = secrets.token_urlsafe(48)
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
    return verifier, challenge


def build_oauth_authorize_url(provider: str, redirect_uri: str) -> str:
    s = get_settings()
    p = (provider or "").lower()

    if p == "google":
        cid = s.get("GOOGLE_CLIENT_ID")
        if not (cid and s.get("GOOGLE_CLIENT_SECRET")):
            raise ValueError("Google Sign-In is currently unavailable. Please try another option.")
        st = _issue_oauth_state(p)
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
            raise ValueError("GitHub Sign-In is currently unavailable. Please try another option.")
        st = _issue_oauth_state(p)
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
            raise ValueError("Facebook Sign-In is currently unavailable. Please try another option.")
        st = _issue_oauth_state(p)
        params = {
            "client_id": aid,
            "redirect_uri": redirect_uri,
            "scope": "public_profile,email",
            "state": st,
            "response_type": "code",
        }
        return f"https://www.facebook.com/v20.0/dialog/oauth?{urlencode(params)}"

    if p == "twitter":
        cid = s.get("TWITTER_CLIENT_ID")
        if not (cid and s.get("TWITTER_CLIENT_SECRET")):
            raise ValueError("X (Twitter) Sign-In is currently unavailable. Please try another option.")
        verifier, challenge = _pkce_pair()
        st = _issue_oauth_state(p, code_verifier=verifier)
        params = {
            "response_type": "code",
            "client_id": cid,
            "redirect_uri": redirect_uri,
            "scope": "users.read tweet.read",
            "state": st,
            "code_challenge": challenge,
            "code_challenge_method": "S256",
        }
        return f"https://x.com/i/oauth2/authorize?{urlencode(params)}"

    raise ValueError(f"Unsupported OAuth provider: {provider}")


def exchange_oauth_code(provider: str, code: str, redirect_uri: str, code_verifier: str = "") -> Dict[str, str]:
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
            verified_email = str(info.get("email") or "").strip().lower() if info.get("email_verified") else ""
            return {
                "provider": "google",
                "oauth_id": str(info.get("sub") or ""),
                "email": verified_email,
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
            email = ""
            try:
                emails = client.get("https://api.github.com/user/emails", headers=headers).json()
                if isinstance(emails, list):
                    primary = next((e for e in emails if e.get("primary") and e.get("verified")), None)
                    any_verified = next((e for e in emails if e.get("verified")), None)
                    chosen = primary or any_verified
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

        if p == "twitter":
            cid = s["TWITTER_CLIENT_ID"]
            csec = s["TWITTER_CLIENT_SECRET"]
            tok_r = client.post(
                "https://api.x.com/2/oauth2/token",
                auth=(cid, csec),
                headers={"Content-Type": "application/x-www-form-urlencoded"},
                data={
                    "code": code,
                    "grant_type": "authorization_code",
                    "client_id": cid,
                    "redirect_uri": redirect_uri,
                    "code_verifier": code_verifier,
                },
            )
            tok_r.raise_for_status()
            access_token = tok_r.json().get("access_token", "")
            if not access_token:
                raise ValueError("X (Twitter) did not return an access token.")
            info_r = client.get(
                "https://api.x.com/2/users/me",
                headers={"Authorization": f"Bearer {access_token}"},
                params={"user.fields": "name,username"},
            )
            info_r.raise_for_status()
            data = info_r.json().get("data") or {}
            return {
                "provider": "twitter",
                "oauth_id": str(data.get("id") or ""),
                "email": "",
                "display_name": str(data.get("name") or data.get("username") or "X User").strip()[:60],
            }

    raise ValueError(f"Unsupported OAuth provider: {provider}")


# ---------------------------------------------------------------------------
# Free Email OTP Verification (Resend API or Gmail/SMTP App Password)
# ---------------------------------------------------------------------------
def normalize_email(raw_email: str) -> str:
    email = (raw_email or "").strip().lower()
    if not email or len(email) > 254 or not _EMAIL_RE.match(email):
        raise ValueError("Please enter a valid email address.")
    return email


def _hash_email_otp(otp: str, salt_hex: str) -> str:
    return hashlib.pbkdf2_hmac(
        "sha256", otp.encode("utf-8"), bytes.fromhex(salt_hex), _EMAIL_OTP_ROUNDS
    ).hex()


def _send_email_otp_message(email: str, otp: str) -> str:
    s = get_settings()
    subject = f"{otp} is your NEURON AI login code"
    text_body = (
        f"Your NEURON AI login code is: {otp}\n\n"
        "This code expires in 5 minutes. If you didn't request this, you can safely ignore this email."
    )
    html_body = (
        "<div style='font-family:system-ui,sans-serif;max-width:440px;margin:0 auto;padding:24px;"
        "background:#141414;color:#f5f5f5;border-radius:16px;border:1px solid #2e2e2e;'>"
        "<h2 style='margin:0 0 8px;font-weight:600;'>NEURON AI</h2>"
        "<p style='color:#a3a3a3;margin:0 0 18px;'>Use this code to log in or sign up:</p>"
        f"<div style='font-size:32px;letter-spacing:8px;font-weight:700;padding:14px;text-align:center;"
        f"background:#0a0a0a;border:1px solid #404040;border-radius:12px;'>{otp}</div>"
        "<p style='color:#8c8c8c;font-size:12px;margin:16px 0 0;'>Expires in 5 minutes. Never share this code.</p>"
        "</div>"
    )

    resend_key = s.get("RESEND_API_KEY", "").strip()
    if resend_key:
        sender = s.get("EMAIL_FROM", "").strip() or "NEURON AI <onboarding@resend.dev>"
        with httpx.Client(timeout=12.0) as client:
            r = client.post(
                "https://api.resend.com/emails",
                headers={"Authorization": f"Bearer {resend_key}", "Content-Type": "application/json"},
                json={"from": sender, "to": [email], "subject": subject, "text": text_body, "html": html_body},
            )
            if r.status_code >= 400:
                raise ValueError("Could not send verification email right now. Please try another sign-in option.")
            return "resend"

    smtp_user = s.get("SMTP_USER", "").strip()
    smtp_pass = s.get("SMTP_PASS", "").strip()
    if smtp_user and smtp_pass:
        host = s.get("SMTP_HOST", "smtp.gmail.com").strip() or "smtp.gmail.com"
        port = int(s.get("SMTP_PORT", "465").strip() or "465")
        sender = s.get("EMAIL_FROM", "").strip() or smtp_user
        msg = EmailMessage()
        msg["Subject"] = subject
        msg["From"] = sender
        msg["To"] = email
        msg.set_content(text_body)
        msg.add_alternative(html_body, subtype="html")
        try:
            if port == 465:
                with smtplib.SMTP_SSL(host, port, timeout=12) as srv:
                    srv.login(smtp_user, smtp_pass)
                    srv.send_message(msg)
            else:
                with smtplib.SMTP(host, port, timeout=12) as srv:
                    srv.starttls()
                    srv.login(smtp_user, smtp_pass)
                    srv.send_message(msg)
            return "smtp"
        except Exception:
            raise ValueError("Could not send verification email right now. Please try another sign-in option.")

    raise ValueError("Email sign-in is currently unavailable. Please continue with Google, GitHub, Facebook, or X.")


def create_and_send_email_otp(raw_email: str) -> Dict[str, Any]:
    email = normalize_email(raw_email)
    key = f"email:{email}"
    now = int(time.time())

    if not get_oauth_availability()["email_otp"]:
        raise ValueError("Email sign-in is currently unavailable. Please continue with Google, GitHub, Facebook, or X.")

    conn = get_conn()
    try:
        row = conn.execute("SELECT last_sent_at FROM otp_codes WHERE phone=?", (key,)).fetchone()
        if row and (now - int(row["last_sent_at"])) < _EMAIL_OTP_COOLDOWN:
            wait = _EMAIL_OTP_COOLDOWN - (now - int(row["last_sent_at"]))
            raise ValueError(f"Please wait {wait}s before requesting another code.")

        otp = str(secrets.randbelow(900000) + 100000)
        salt = secrets.token_hex(16)
        code_hash = _hash_email_otp(otp, salt)
        provider = _send_email_otp_message(email, otp)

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
            (key, code_hash, salt, now + _EMAIL_OTP_TTL, now),
        )
        conn.commit()
    finally:
        conn.close()

    log_event("system", "email_otp_sent", f"via={provider}")
    return {"ok": True, "email": email, "expires_in": _EMAIL_OTP_TTL}


def verify_email_otp(raw_email: str, otp: str) -> str:
    email = normalize_email(raw_email)
    key = f"email:{email}"
    clean_otp = re.sub(r"\D", "", (otp or "").strip())
    if len(clean_otp) != 6:
        raise ValueError("Enter the 6-digit code sent to your email.")

    now = int(time.time())
    conn = get_conn()
    try:
        row = conn.execute("SELECT * FROM otp_codes WHERE phone=?", (key,)).fetchone()
        if not row:
            raise ValueError("No code requested for this email. Click Continue first.")
        if int(row["expires_at"]) < now:
            conn.execute("DELETE FROM otp_codes WHERE phone=?", (key,))
            conn.commit()
            raise ValueError("Code expired. Please request a new code.")
        attempts = int(row["attempts"] or 0)
        if attempts >= _EMAIL_OTP_MAX_ATTEMPTS:
            conn.execute("DELETE FROM otp_codes WHERE phone=?", (key,))
            conn.commit()
            raise ValueError("Too many wrong attempts. Please request a new code.")

        expected = str(row["code_hash"])
        actual = _hash_email_otp(clean_otp, str(row["salt"]))
        if not hmac.compare_digest(actual, expected):
            conn.execute("UPDATE otp_codes SET attempts=? WHERE phone=?", (attempts + 1, key))
            conn.commit()
            raise ValueError("Incorrect code. Please check your email and try again.")

        conn.execute("DELETE FROM otp_codes WHERE phone=?", (key,))
        conn.commit()
    finally:
        conn.close()

    return email
