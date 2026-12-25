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
    "GOOGLE_CLIENT_ID",
    "GOOGLE_CLIENT_SECRET",
    "GITHUB_CLIENT_ID",
    "GITHUB_CLIENT_SECRET",
    "FACEBOOK_APP_ID",
    "FACEBOOK_APP_SECRET",
    "FAST2SMS_API_KEY",
    "TWILIO_ACCOUNT_SID",
    "TWILIO_AUTH_TOKEN",
    "TWILIO_PHONE_NUMBER",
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
        "GOOGLE_CLIENT_ID": os.getenv("GOOGLE_CLIENT_ID", "").strip(),
        "GOOGLE_CLIENT_SECRET": os.getenv("GOOGLE_CLIENT_SECRET", "").strip(),
        "GITHUB_CLIENT_ID": os.getenv("GITHUB_CLIENT_ID", "").strip(),
        "GITHUB_CLIENT_SECRET": os.getenv("GITHUB_CLIENT_SECRET", "").strip(),
        "FACEBOOK_APP_ID": os.getenv("FACEBOOK_APP_ID", "").strip(),
        "FACEBOOK_APP_SECRET": os.getenv("FACEBOOK_APP_SECRET", "").strip(),
        "FAST2SMS_API_KEY": os.getenv("FAST2SMS_API_KEY", "").strip(),
        "TWILIO_ACCOUNT_SID": os.getenv("TWILIO_ACCOUNT_SID", "").strip(),
        "TWILIO_AUTH_TOKEN": os.getenv("TWILIO_AUTH_TOKEN", "").strip(),
        "TWILIO_PHONE_NUMBER": os.getenv("TWILIO_PHONE_NUMBER", "").strip(),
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
            "phone_otp": bool(s["FAST2SMS_API_KEY"] or (s["TWILIO_ACCOUNT_SID"] and s["TWILIO_AUTH_TOKEN"] and s["TWILIO_PHONE_NUMBER"])),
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
            "GOOGLE_CLIENT_SECRET", "GITHUB_CLIENT_SECRET", "FACEBOOK_APP_SECRET", "FAST2SMS_API_KEY", "TWILIO_AUTH_TOKEN",
        } and cleaned == "":
            continue
        if cleaned == "__CLEAR__":
            cleaned = ""
        set_key(str(ENV_PATH), key, cleaned, quote_mode="never")
        os.environ[key] = cleaned

    return get_public_status()
