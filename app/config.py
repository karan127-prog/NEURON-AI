from __future__ import annotations

import os
from pathlib import Path
from typing import Dict, Any
from dotenv import load_dotenv, set_key

BASE_DIR = Path(__file__).resolve().parent.parent
ENV_PATH = BASE_DIR / ".env"
UPLOADS_DIR = BASE_DIR / "uploads"
DATA_DIR = BASE_DIR / "data"
STATIC_DIR = BASE_DIR / "static"

UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
DATA_DIR.mkdir(parents=True, exist_ok=True)

ALLOWED_ENV_KEYS = {
    "GEMINI_API_KEY",
    "GEMINI_MODEL",
    "TAVILY_API_KEY",
    "CF_ACCOUNT_ID",
    "CF_API_TOKEN",
    "SARVAM_API_KEY",
    "SARVAM_SPEAKER",
    "SARVAM_PACE",
    "OLLAMA_BASE_URL",
    "OLLAMA_MODEL",
    "OPENAI_COMPAT_BASE_URL",
    "OPENAI_COMPAT_API_KEY",
    "OPENAI_COMPAT_MODEL",
    "GROQ_API_KEY",
    "GOOGLE_CLIENT_ID",
    "GOOGLE_CLIENT_SECRET",
    "GITHUB_CLIENT_ID",
    "GITHUB_CLIENT_SECRET",
    "FACEBOOK_APP_ID",
    "FACEBOOK_APP_SECRET",
    "TWITTER_CLIENT_ID",
    "TWITTER_CLIENT_SECRET",
    "RESEND_API_KEY",
    "EMAIL_FROM",
    "SMTP_HOST",
    "SMTP_PORT",
    "SMTP_USER",
    "SMTP_PASS",
    "ADMIN_EMAIL",
}

DEFAULT_OPENAI_COMPAT_URL = "https://integrate.api.nvidia.com/v1"
DEFAULT_OLLAMA_URL = "http://localhost:11434"


def reload_env() -> None:
    if ENV_PATH.exists():
        load_dotenv(ENV_PATH, override=True)


reload_env()


def mask_secret(value: str) -> str:
    value = (value or "").strip()
    if not value:
        return ""
    if len(value) <= 6:
        return "•" * len(value)
    prefix = value[:3] if value.startswith("AQ.") else value[:4]
    return f"{prefix}••••{value[-4:]}"


def get_settings() -> Dict[str, str]:
    reload_env()
    return {
        "GEMINI_API_KEY": os.getenv("GEMINI_API_KEY", "").strip(),
        "GEMINI_MODEL": os.getenv("GEMINI_MODEL", "auto").strip() or "auto",
        "TAVILY_API_KEY": os.getenv("TAVILY_API_KEY", "").strip(),
        "CF_ACCOUNT_ID": os.getenv("CF_ACCOUNT_ID", "").strip(),
        "CF_API_TOKEN": os.getenv("CF_API_TOKEN", "").strip(),
        "SARVAM_API_KEY": os.getenv("SARVAM_API_KEY", "").strip(),
        "SARVAM_SPEAKER": (os.getenv("SARVAM_SPEAKER", "simran_hi_latenight").strip() or "simran_hi_latenight").lower(),
        "SARVAM_PACE": os.getenv("SARVAM_PACE", "0.85").strip() or "0.85",
        "OLLAMA_BASE_URL": (os.getenv("OLLAMA_BASE_URL", DEFAULT_OLLAMA_URL).strip() or DEFAULT_OLLAMA_URL).rstrip("/"),
        "OLLAMA_MODEL": os.getenv("OLLAMA_MODEL", "").strip(),
        "OPENAI_COMPAT_BASE_URL": (os.getenv("OPENAI_COMPAT_BASE_URL", DEFAULT_OPENAI_COMPAT_URL).strip() or DEFAULT_OPENAI_COMPAT_URL).rstrip("/"),
        "OPENAI_COMPAT_API_KEY": os.getenv("OPENAI_COMPAT_API_KEY", "").strip(),
        "OPENAI_COMPAT_MODEL": os.getenv("OPENAI_COMPAT_MODEL", "").strip(),
        "GROQ_API_KEY": os.getenv("GROQ_API_KEY", "").strip(),
        "GOOGLE_CLIENT_ID": os.getenv("GOOGLE_CLIENT_ID", "").strip(),
        "GOOGLE_CLIENT_SECRET": os.getenv("GOOGLE_CLIENT_SECRET", "").strip(),
        "GITHUB_CLIENT_ID": os.getenv("GITHUB_CLIENT_ID", "").strip(),
        "GITHUB_CLIENT_SECRET": os.getenv("GITHUB_CLIENT_SECRET", "").strip(),
        "FACEBOOK_APP_ID": os.getenv("FACEBOOK_APP_ID", "").strip(),
        "FACEBOOK_APP_SECRET": os.getenv("FACEBOOK_APP_SECRET", "").strip(),
        "TWITTER_CLIENT_ID": os.getenv("TWITTER_CLIENT_ID", "").strip(),
        "TWITTER_CLIENT_SECRET": os.getenv("TWITTER_CLIENT_SECRET", "").strip(),
        "RESEND_API_KEY": os.getenv("RESEND_API_KEY", "").strip(),
        "EMAIL_FROM": os.getenv("EMAIL_FROM", "").strip(),
        "SMTP_HOST": os.getenv("SMTP_HOST", "smtp.gmail.com").strip() or "smtp.gmail.com",
        "SMTP_PORT": os.getenv("SMTP_PORT", "465").strip() or "465",
        "SMTP_USER": os.getenv("SMTP_USER", "").strip(),
        "SMTP_PASS": os.getenv("SMTP_PASS", "").strip(),
        "ADMIN_EMAIL": (os.getenv("ADMIN_EMAIL", "karank55509@gmail.com").strip() or "karank55509@gmail.com").lower(),
    }


def get_public_status() -> Dict[str, Any]:
    s = get_settings()
    return {
        "app_name": "NEURON AI",
        "env_file": str(ENV_PATH),
        "web_search": {
            "provider": "tavily",
            "configured": bool(s["TAVILY_API_KEY"]),
            "key_preview": mask_secret(s["TAVILY_API_KEY"]),
        },
        "image_gen": {
            "provider": "cloudflare" if (s["CF_ACCOUNT_ID"] and s["CF_API_TOKEN"]) else "gemini",
            "cloudflare_configured": bool(s["CF_ACCOUNT_ID"] and s["CF_API_TOKEN"]),
            "cf_account_id": s["CF_ACCOUNT_ID"],
            "cf_token_preview": mask_secret(s["CF_API_TOKEN"]),
        },
        "tts": {
            "provider": "sarvam" if s["SARVAM_API_KEY"] else "edge_tts",
            "sarvam_configured": bool(s["SARVAM_API_KEY"]),
            "sarvam_preview": mask_secret(s["SARVAM_API_KEY"]),
            "sarvam_speaker": s["SARVAM_SPEAKER"],
            "sarvam_pace": s["SARVAM_PACE"],
        },
        "providers": {
            "gemini": {
                "configured": bool(s["GEMINI_API_KEY"]),
                "key_preview": mask_secret(s["GEMINI_API_KEY"]),
                "model": s["GEMINI_MODEL"],
            },
            "ollama": {
                "configured": True,
                "base_url": s["OLLAMA_BASE_URL"],
                "model": s["OLLAMA_MODEL"],
            },
            "openai_compat": {
                "configured": bool(s["OPENAI_COMPAT_API_KEY"]),
                "key_preview": mask_secret(s["OPENAI_COMPAT_API_KEY"]),
                "base_url": s["OPENAI_COMPAT_BASE_URL"],
                "model": s["OPENAI_COMPAT_MODEL"],
            },
        },
        "auth_providers": {
            "google": bool(s["GOOGLE_CLIENT_ID"] and s["GOOGLE_CLIENT_SECRET"]),
            "github": bool(s["GITHUB_CLIENT_ID"] and s["GITHUB_CLIENT_SECRET"]),
            "facebook": bool(s["FACEBOOK_APP_ID"] and s["FACEBOOK_APP_SECRET"]),
            "twitter": bool(s["TWITTER_CLIENT_ID"] and s["TWITTER_CLIENT_SECRET"]),
            "email_otp": bool(s["RESEND_API_KEY"] or (s["SMTP_USER"] and s["SMTP_PASS"])),
        },
        "extras": {
            "groq_configured": bool(s["GROQ_API_KEY"]),
            "groq_preview": mask_secret(s["GROQ_API_KEY"]),
            "admin_email": s["ADMIN_EMAIL"],
            "google_client_id": s["GOOGLE_CLIENT_ID"],
            "google_secret_preview": mask_secret(s["GOOGLE_CLIENT_SECRET"]),
            "github_client_id": s["GITHUB_CLIENT_ID"],
            "github_secret_preview": mask_secret(s["GITHUB_CLIENT_SECRET"]),
            "facebook_app_id": s["FACEBOOK_APP_ID"],
            "facebook_secret_preview": mask_secret(s["FACEBOOK_APP_SECRET"]),
            "twitter_client_id": s["TWITTER_CLIENT_ID"],
            "twitter_secret_preview": mask_secret(s["TWITTER_CLIENT_SECRET"]),
            "resend_configured": bool(s["RESEND_API_KEY"]),
            "resend_preview": mask_secret(s["RESEND_API_KEY"]),
            "email_from": s["EMAIL_FROM"],
            "smtp_user": s["SMTP_USER"],
            "smtp_pass_configured": bool(s["SMTP_PASS"]),
            "smtp_pass_preview": mask_secret(s["SMTP_PASS"]),
        },
    }


def update_settings(updates: Dict[str, str]) -> Dict[str, Any]:
    if not ENV_PATH.exists():
        ENV_PATH.write_text("", encoding="utf-8")

    for key, val in updates.items():
        if key not in ALLOWED_ENV_KEYS:
            continue
        cleaned = (val or "").strip().replace("\r", "").replace("\n", "")
        # Never overwrite an existing secret with an empty string unless explicitly requested via "__CLEAR__"
        if key in {
            "GEMINI_API_KEY", "TAVILY_API_KEY", "CF_API_TOKEN", "SARVAM_API_KEY", "OPENAI_COMPAT_API_KEY",
            "GOOGLE_CLIENT_SECRET", "GITHUB_CLIENT_SECRET", "FACEBOOK_APP_SECRET", "TWITTER_CLIENT_SECRET",
            "RESEND_API_KEY", "SMTP_PASS", "GROQ_API_KEY",
        } and cleaned == "":
            continue
        if cleaned == "__CLEAR__":
            cleaned = ""
        set_key(str(ENV_PATH), key, cleaned, quote_mode="never")
        os.environ[key] = cleaned

    return get_public_status()
