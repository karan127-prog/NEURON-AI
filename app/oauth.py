from __future__ import annotations

import base64
import hashlib
import secrets
import time
from typing import Dict, Optional, Tuple
from urllib.parse import urlencode

import httpx

from app.config import get_settings

# Ephemeral CSRF state tokens for OAuth flows (10-minute TTL)
# Value: (provider, expires_at, pkce_code_verifier)
_OAUTH_STATES: Dict[str, Tuple[str, float, str]] = {}
_OAUTH_STATE_TTL = 600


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
