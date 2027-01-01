from __future__ import annotations

import hashlib
import json
import re
import secrets
import time
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import Depends, FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app.auth import (
    SESSION_COOKIE_NAME,
    SESSION_TTL_SECONDS,
    _hash_password,
    _verify_password,
    admin_delete_user,
    admin_update_user,
    create_device_session,
    delete_own_account,
    get_session_user,
    has_any_users,
    has_chat_lock_pin,
    list_all_users,
    login_or_register_external,
    login_user,
    logout_token,
    register_user,
    require_admin,
    require_user,
    set_chat_lock_pin,
    set_user_accepted_version,
    update_user_profile,
    verify_chat_lock_pin,
)
from app.personal import ensure_preset_characters, generate_personal_reply
from app.safety import check_safety
from app.oauth import (
    build_oauth_authorize_url,
    create_and_send_email_otp,
    exchange_oauth_code,
    get_oauth_availability,
    verify_email_otp,
    verify_oauth_state,
)
from app.charts import build_chart_spec_prompt, create_chart_png
from app.config import DATA_DIR, STATIC_DIR, UPLOADS_DIR, get_public_status, get_settings, mask_secret, update_settings
from app.db import (
    decrypt_text,
    encrypt_text,
    get_conn,
    get_key_source,
    db_clear_personal_msgs,
    db_create_personal_char,
    db_delete_personal_char,
    db_get_guest_count,
    db_get_personal_char,
    db_consume_guest_message,
    db_add_personal_msg,
    db_list_personal_chars,
    db_list_personal_msgs,
    db_add_memory,
    db_add_reminder,
    db_add_saved_message,
    db_create_backup_file,
    db_create_shared_chat,
    db_delete_chat,
    db_delete_file,
    db_delete_generated,
    db_delete_reminder,
    db_delete_saved_message,
    db_get_announcement,
    db_get_biometric_cred,
    db_get_creator,
    db_get_admin_analytics,
    db_get_file,
    db_get_file_blob,
    db_reset_usage_today,
    db_save_file_blob,
    db_get_generated,
    db_get_chat,
    db_get_memories,
    db_get_meta,
    db_get_shared_chat,
    db_get_usage_today,
    db_get_user_daily_limit,
    db_get_user_gemini_key,
    db_insert_file,
    db_is_chat_locked,
    db_is_signup_open,
    db_list_chats,
    db_list_files,
    db_list_generated,
    db_list_reminders,
    db_list_saved_messages,
    db_record_usage,
    db_replace_memories,
    db_set_announcement,
    db_set_biometric_cred,
    db_set_chat_locked,
    db_set_creator,
    db_set_meta,
    db_set_signup_open,
    db_set_user_gemini_key,
    db_update_reminder,
    db_upsert_chat,
    get_db_stats_and_logs,
    is_postgres,
    log_event,
)
from app.smart_helpers import detect_chart_intent, extract_auto_memory, extract_reminder_intent
from app.web_reader import extract_urls, fetch_url_context
from app.generators import (
    GENERATED_DIR,
    KIND_META,
    _safe_slug,
    build_spec_prompt,
    create_docx_file,
    create_image_file,
    create_pdf_file,
    create_pptx_file,
    create_xlsx_file,
    detect_creation_intent,
    extract_json_object,
    extract_requested_page_count,
    register_generated_file,
)
from app.parsers import SUPPORTED_EXTENSIONS, parse_file, select_relevant_context
from app.providers import CUSTOM_MODES, INDIAN_LANGUAGES, ProviderError, generate_reply, list_models, stream_reply, transcribe_audio_bytes
from app.search import should_skip_web_search, smart_live_search, tavily_search
from app.tts import INDIAN_FEMALE_VOICES, SARVAM_FEMALE_SPEAKERS, synthesize_speech_bytes

MAX_UPLOAD_BYTES = 25 * 1024 * 1024  # 25 MB
REGISTRY_PATH = DATA_DIR / "files.json"
MEMORY_PATH = DATA_DIR / "memory.json"

DEFAULT_MEMORY = {
    "creator": "Karan Kumar",
    "items": [],
}


def _load_memory(username: str = "", is_admin: bool = False) -> Dict[str, Any]:
    return {
        "creator": db_get_creator(),
        "items": db_get_memories(username) if username else [],
    }


def _save_memory(mem: Dict[str, Any], username: str = "", is_admin: bool = False) -> Dict[str, Any]:
    creator = db_get_creator()
    if is_admin and mem.get("creator") is not None:
        creator = db_set_creator(mem.get("creator"))
    saved_items = db_replace_memories(username, mem.get("items") or []) if username else []
    return {"creator": creator, "items": saved_items}


def _memory_prompt_text(user: Dict[str, Any]) -> str:
    mem = _load_memory(user["username"], is_admin=(user.get("role") == "admin"))
    lines: List[str] = [f"- Current user's name: {user.get('display_name') or user['username']} (role: {user.get('role', 'user')})"]
    if mem["creator"] and mem["creator"] != "Karan Kumar":
        lines.append(f"- Creator/Builder of NEURON: {mem['creator']}")
    for it in mem["items"]:
        lines.append(f"- {it}")
    return "\n".join(lines)


def _can_access_entry(entry: Dict[str, Any], user: Dict[str, Any]) -> bool:
    if user.get("role") == "admin":
        return True
    return entry.get("owner") == user["username"]


def _user_safe_status(user: Dict[str, Any]) -> Dict[str, Any]:
    raw = get_public_status()
    if user.get("role") == "admin":
        return raw
    # Hide sensitive key previews, account IDs, and local paths from non-admin users!
    return {
        "app_name": "NEURON",
        "web_search": {"provider": "tavily", "configured": raw["web_search"]["configured"]},
        "image_gen": {"provider": raw["image_gen"]["provider"], "cloudflare_configured": raw["image_gen"]["cloudflare_configured"]},
        "tts": {"provider": raw["tts"]["provider"], "sarvam_configured": raw["tts"]["sarvam_configured"]},
        "providers": {
            "gemini": {"configured": raw["providers"]["gemini"]["configured"], "model": raw["providers"]["gemini"]["model"]},
            "ollama": {"configured": raw["providers"]["ollama"]["configured"], "model": raw["providers"]["ollama"]["model"]},
            "openai_compat": {"configured": raw["providers"]["openai_compat"]["configured"], "model": raw["providers"]["openai_compat"]["model"]},
        },
    }

app = FastAPI(title="NEURON", version="1.0.0")
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


def _load_registry() -> Dict[str, Dict[str, Any]]:
    if not REGISTRY_PATH.exists():
        return {}
    try:
        return json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _save_registry(reg: Dict[str, Dict[str, Any]]) -> None:
    REGISTRY_PATH.write_text(json.dumps(reg, ensure_ascii=False, indent=2), encoding="utf-8")


def _safe_filename(name: str) -> str:
    base = Path(name or "file").name
    cleaned = re.sub(r"[^a-zA-Z0-9._\- ()]+", "_", base).strip()
    return cleaned or "file"


def _public_file_meta(entry: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "id": entry["id"],
        "original_name": entry["original_name"],
        "kind": entry["kind"],
        "extension": entry["extension"],
        "size_bytes": entry["size_bytes"],
        "summary": entry["summary"],
        "uploaded_at": entry["uploaded_at"],
        "is_scanned": entry.get("is_scanned", False),
    }


class ChatMessage(BaseModel):
    role: str
    content: str


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=40000)
    provider: str = "gemini"
    model: Optional[str] = None
    speed_mode: str = "fast"
    web_search: bool = False
    language: str = "en"
    personality: str = "friendly"
    custom_mode: str = "general"
    create_kind: Optional[str] = None
    file_ids: List[str] = Field(default_factory=list)
    context_file_ids: List[str] = Field(default_factory=list)
    voice_call: bool = False
    history: List[ChatMessage] = Field(default_factory=list)


class MemoryRequest(BaseModel):
    creator: Optional[str] = None
    items: List[str] = Field(default_factory=list)


class TTSRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=6000)
    language: str = "en"


class GenerateRequest(BaseModel):
    kind: str
    prompt: str = Field(..., min_length=1, max_length=20000)
    provider: str = "gemini"
    model: Optional[str] = None
    language: str = "en"
    file_ids: List[str] = Field(default_factory=list)


def _build_generation_history_context(history: Optional[List[Dict[str, str]]], max_chars: int = 18000) -> str:
    if not history:
        return ""
    lines: List[str] = []
    for m in history[-10:]:
        role = "USER" if (m.get("role") == "user") else "ASSISTANT"
        txt = (m.get("content") or "").strip()
        if txt:
            lines.append(f"[{role}]: {txt}")
    joined = "\n\n".join(lines)
    if len(joined) > max_chars:
        joined = joined[-max_chars:]
    return joined


def _run_generation(
    kind: str,
    prompt: str,
    provider: str,
    model: Optional[str],
    language: str,
    attached_files: List[Dict[str, Any]],
    owner: Optional[str] = None,
    history: Optional[List[Dict[str, str]]] = None,
) -> Dict[str, Any]:
    kind = (kind or "").strip().lower()
    unique_tag = uuid.uuid4().hex[:8]
    chat_ctx = _build_generation_history_context(history)
    if kind == "chart":
        doc_context, _ = select_relevant_context(attached_files, prompt, max_total_chars=30000)
        if chat_ctx:
            doc_context = (
                f"PREVIOUS CONVERSATION CONTEXT (use this if the user refers to 'this', 'iska', 'above', or earlier data):\n\n{chat_ctx}\n\n---\n\n{doc_context}"
            ).strip()
        spec_prompt = build_chart_spec_prompt(prompt)
        res = generate_reply(
            provider=provider,
            model=model,
            message=spec_prompt,
            history=[],
            doc_context=doc_context,
            attached_files=attached_files,
            speed_mode="fast",
            web_search=False,
            language="en",
            personality="concise",
            api_key_override=db_get_user_gemini_key(owner) if owner else "",
        )
        spec = extract_json_object(res["reply"])
        title = str(spec.get("title") or "Chart").strip()
        filename = f"{_safe_slug(spec.get('filename') or title, 'neuron_chart')}.png"
        out_path = GENERATED_DIR / f"{unique_tag}_{filename}"
        try:
            create_chart_png(spec, out_path)
        except Exception as e:
            out_path.unlink(missing_ok=True)
            raise ProviderError(f"Failed to render chart: {e}") from e
        summary = str(spec.get("summary") or f"Generated chart: {title}").strip()
        gen_file = register_generated_file(
            kind="image",
            title=title,
            filename=filename,
            stored_path=out_path,
            summary=summary,
            owner=owner,
        )
        log_event(owner or "system", "generate_chart", filename)
        return {
            "reply": f"📊 Yay! Here's your chart — **{title}**! 😊✨\n\n{summary}",
            "file": gen_file,
            "model": res["model"],
            "provider": res["provider"],
        }

    if kind not in KIND_META:
        raise HTTPException(status_code=400, detail=f"Unsupported creation type: {kind}")

    lang = language if language in INDIAN_LANGUAGES else "en"
    lang_label = INDIAN_LANGUAGES[lang]

    if kind == "image":
        slug = _safe_slug(prompt[:40], "neuron_image")
        filename = f"{slug}.png"
        out_path = GENERATED_DIR / f"{unique_tag}_{filename}"
        try:
            used_model, used_provider = create_image_file(prompt, out_path)
        except Exception as e:
            out_path.unlink(missing_ok=True)
            raise ProviderError(str(e)) from e
        gen_file = register_generated_file(
            kind="image",
            title=prompt[:60],
            filename=filename,
            stored_path=out_path,
            summary=f"Created image for: {prompt[:80]}",
            owner=owner,
        )
        log_event(owner or "system", "generate_image", filename)
        return {
            "reply": f"Yay! ✨ I created your image for **\"{prompt[:80]}\"**! You can preview it right here or click **Download** below. 😊",
            "file": gen_file,
            "model": used_model,
            "provider": used_provider,
        }

    target_count = extract_requested_page_count(prompt)
    doc_context, _ = select_relevant_context(attached_files, prompt, max_total_chars=30000)
    if chat_ctx:
        doc_context = (
            "PREVIOUS CONVERSATION CONTEXT (IMPORTANT: if the user says 'iska', 'this', 'above', 'these notes', "
            "'convert this', or asks to make a PDF/Word/Excel/PPT from what was just discussed, build the document "
            "STRICTLY from this conversation context — do NOT invent an unrelated topic like a NEURON guide!):\n\n"
            f"{chat_ctx}\n\n---\n\n{doc_context}"
        ).strip()
    spec_prompt = build_spec_prompt(kind, prompt, lang_label, target_count=target_count)
    res = generate_reply(
        provider=provider,
        model=model,
        message=spec_prompt,
        history=[],
        doc_context=doc_context,
        attached_files=attached_files,
        speed_mode="fast",
        web_search=False,
        language="en",
        personality="concise",
        api_key_override=db_get_user_gemini_key(owner) if owner else "",
    )

    spec = extract_json_object(res["reply"])
    # For PDF/Word: flow NATURALLY with ZERO artificial half-empty page breaks!
    # Keep generating rich additional sections (code examples, tables, tips, solved Qs) until actual PDF page count >= target_count!
    if kind in ("pdf", "docx") and target_count:
        spec["page_break_each"] = False
        secs = list(spec.get("sections") or [])
        target_min_words = target_count * 380

        def _count_spec_words(sec_list: List[Dict[str, Any]]) -> int:
            total = 0
            for s in sec_list:
                total += len(str(s.get("heading") or "").split())
                for p in (s.get("paragraphs") or []):
                    total += len(str(p).split())
                for b in (s.get("bullets") or []):
                    total += len(str(b).split())
                total += len(str(s.get("code") or "").split())
                total += len(str(s.get("tip") or "").split())
                tbl = s.get("table")
                if isinstance(tbl, dict):
                    for r in (tbl.get("rows") or []):
                        total += sum(len(str(c).split()) for c in r)
            return total

        for _round in range(3):
            if _count_spec_words(secs) >= target_min_words:
                break
            if kind == "pdf":
                try:
                    from pypdf import PdfReader
                    probe_p = GENERATED_DIR / f"_probe_{unique_tag}.pdf"
                    create_pdf_file({**spec, "sections": secs, "page_break_each": False}, probe_p)
                    actual_pages = len(PdfReader(str(probe_p)).pages)
                    probe_p.unlink(missing_ok=True)
                    if actual_pages >= target_count:
                        break
                    pages_left = target_count - actual_pages
                except Exception:
                    pages_left = max(2, int((target_min_words - _count_spec_words(secs)) / 380))
            else:
                pages_left = max(2, int((target_min_words - _count_spec_words(secs)) / 380))

            add_n = max(2, min(6, pages_left + 1))
            existing_heads = ", ".join(str(s.get("heading") or "") for s in secs[:25])
            cont_prompt = (
                f"Add {add_n} MORE deeply detailed, textbook-quality sections for the {target_count}-page {kind.upper()} on "
                f"'{spec.get('title') or prompt}' so every page is genuinely FULL (no filler, no fluff). "
                f"Cover deeper subtopics, worked examples, code snippets, comparison tables, solved exam Q&As, common mistakes, and revision checklists. "
                f"Do NOT repeat these existing headings: {existing_heads}. "
                f"Each section MUST have: 3 rich paragraphs + 5-7 detailed bullets + a `code` example (if technical) + a 4-6 row `table` + a `tip`. "
                f"Return ONLY valid JSON: {{\"sections\": [...]}} in {lang_label}."
            )
            try:
                cont_res = generate_reply(
                    provider=provider, model=model, message=cont_prompt, history=[], doc_context=doc_context,
                    attached_files=[], speed_mode="fast", web_search=False, language="en", personality="concise",
                    api_key_override=db_get_user_gemini_key(owner) if owner else "",
                )
                cont_spec = extract_json_object(cont_res["reply"])
                extra_secs = list(cont_spec.get("sections") or [])
                if not extra_secs:
                    break
                secs.extend(extra_secs)
                spec["sections"] = secs
            except Exception:
                break
        spec["sections"] = secs
    elif kind == "pptx" and target_count:
        needed_content = max(1, target_count - 1)
        slides = list(spec.get("slides") or [])
        if 0 < len(slides) < needed_content:
            missing = needed_content - len(slides)
            existing_titles = ", ".join(str(s.get("title") or "") for s in slides[:15])
            cont_prompt = (
                f"Generate {missing} MORE distinct slides to complete a {target_count}-slide presentation on '{spec.get('title') or prompt}'. "
                f"Do NOT repeat these existing slide titles: {existing_titles}. "
                f"Return ONLY valid JSON: {{\"slides\": [{{\"title\":\"...\",\"bullets\":[\"...\"],\"notes\":\"...\"}}]}} with EXACTLY {missing} slides in {lang_label}."
            )
            try:
                cont_res = generate_reply(
                    provider=provider, model=model, message=cont_prompt, history=[], doc_context=doc_context,
                    attached_files=[], speed_mode="fast", web_search=False, language="en", personality="concise",
                    api_key_override=db_get_user_gemini_key(owner) if owner else "",
                )
                cont_spec = extract_json_object(cont_res["reply"])
                extra_slides = list(cont_spec.get("slides") or [])
                if extra_slides:
                    slides.extend(extra_slides[:missing])
                    spec["slides"] = slides
            except Exception:
                pass
    title = str(spec.get("title") or prompt[:50]).strip()
    ext = KIND_META[kind]["ext"]
    filename = f"{_safe_slug(spec.get('filename') or title, 'neuron_' + kind)}{ext}"
    out_path = GENERATED_DIR / f"{unique_tag}_{filename}"

    try:
        if kind == "pdf":
            create_pdf_file(spec, out_path)
        elif kind == "docx":
            create_docx_file(spec, out_path)
        elif kind == "xlsx":
            create_xlsx_file(spec, out_path)
        elif kind == "pptx":
            create_pptx_file(spec, out_path)
    except Exception as e:
        out_path.unlink(missing_ok=True)
        raise ProviderError(f"Failed to build {ext.upper()} file: {e}") from e

    summary = str(spec.get("summary") or f"Created {KIND_META[kind]['label']}: {title}").strip()
    gen_file = register_generated_file(
        kind=kind,
        title=title,
        filename=filename,
        stored_path=out_path,
        summary=summary,
        owner=owner,
    )
    log_event(owner or "system", f"generate_{kind}", filename)
    emoji_map = {"pdf": "📕", "docx": "📘", "xlsx": "📊", "pptx": "📽️"}
    reply = (
        f"{emoji_map.get(kind, '📄')} Yay! Your **{KIND_META[kind]['label']}** — **{title}** — is ready! 😊✨\n\n"
        f"{summary}\n\nClick **Download** on the card below to save `{filename}`!"
    )
    return {
        "reply": reply,
        "file": gen_file,
        "model": res["model"],
        "provider": res["provider"],
    }


class SettingsRequest(BaseModel):
    GEMINI_API_KEY: Optional[str] = None
    GEMINI_MODEL: Optional[str] = None
    TAVILY_API_KEY: Optional[str] = None
    CF_ACCOUNT_ID: Optional[str] = None
    CF_API_TOKEN: Optional[str] = None
    SARVAM_API_KEY: Optional[str] = None
    SARVAM_SPEAKER: Optional[str] = None
    SARVAM_PACE: Optional[str] = None
    OLLAMA_BASE_URL: Optional[str] = None
    OLLAMA_MODEL: Optional[str] = None
    OPENAI_COMPAT_BASE_URL: Optional[str] = None
    OPENAI_COMPAT_API_KEY: Optional[str] = None
    OPENAI_COMPAT_MODEL: Optional[str] = None
    GOOGLE_CLIENT_ID: Optional[str] = None
    GOOGLE_CLIENT_SECRET: Optional[str] = None
    GITHUB_CLIENT_ID: Optional[str] = None
    GITHUB_CLIENT_SECRET: Optional[str] = None
    FACEBOOK_APP_ID: Optional[str] = None
    FACEBOOK_APP_SECRET: Optional[str] = None
    TWITTER_CLIENT_ID: Optional[str] = None
    TWITTER_CLIENT_SECRET: Optional[str] = None
    RESEND_API_KEY: Optional[str] = None
    EMAIL_FROM: Optional[str] = None
    SMTP_HOST: Optional[str] = None
    SMTP_PORT: Optional[str] = None
    SMTP_USER: Optional[str] = None
    SMTP_PASS: Optional[str] = None
    GROQ_API_KEY: Optional[str] = None
    ADMIN_EMAIL: Optional[str] = None


class EmailOtpSendRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=254)


class EmailOtpVerifyRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=254)
    code: str = Field(..., min_length=4, max_length=8)


class CodeRunRequest(BaseModel):
    language: str = Field(..., min_length=1, max_length=32)
    code: str = Field(..., min_length=1, max_length=16000)
    stdin: Optional[str] = Field("", max_length=4000)


_WANDBOX_COMPILERS: Dict[str, str] = {
    "python": "cpython-head",
    "py": "cpython-head",
    "python3": "cpython-head",
    "c": "gcc-13.2.0-c",
    "cpp": "gcc-13.2.0",
    "c++": "gcc-13.2.0",
    "cc": "gcc-13.2.0",
    "cxx": "gcc-13.2.0",
    "csharp": "mono-6.12.0.199",
    "cs": "mono-6.12.0.199",
    "c#": "mono-6.12.0.199",
    "java": "openjdk-jdk-21+35",
    "javascript": "nodejs-20.17.0",
    "js": "nodejs-20.17.0",
    "node": "nodejs-20.17.0",
    "typescript": "typescript-5.6.2",
    "ts": "typescript-5.6.2",
    "go": "go-1.26.11",
    "golang": "go-1.26.11",
    "rust": "rust-1.99.1",
    "rs": "rust-1.99.1",
    "php": "php-8.3.12",
    "ruby": "ruby-3.4.9",
    "rb": "ruby-3.4.9",
    "bash": "bash",
    "sh": "bash",
    "shell": "bash",
    "sql": "sqlite-3.46.1",
    "sqlite": "sqlite-3.46.1",
    "swift": "swift-6.0.1",
    "r": "r-4.4.1",
    "lua": "lua-5.4.7",
    "perl": "perl-5.44.0",
    "pl": "perl-5.44.0",
    "scala": "scala-3.5.1",
    "haskell": "ghc-9.10.1",
    "hs": "ghc-9.10.1",
    "pascal": "fpc-3.2.2",
    "groovy": "groovy-4.0.23",
    "julia": "julia-1.10.5",
    "nim": "nim-2.4.2",
    "zig": "zig-0.17.1",
    "elixir": "elixir-1.17.3",
    "erlang": "erlang-27.1",
    "ocaml": "ocaml-5.2.0",
    "d": "dmd-2.109.1",
    "crystal": "crystal-1.13.3",
}


class ProfileUpdateRequest(BaseModel):
    display_name: str = Field(..., min_length=1, max_length=50)


class PersonalCharRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=40)
    gender: Optional[str] = Field("", max_length=20)
    relation: Optional[str] = Field("Best Friend", max_length=50)
    tone: Optional[str] = Field("Warm, supportive, natural listener", max_length=80)
    language: Optional[str] = Field("hinglish", max_length=20)
    backstory: Optional[str] = Field("", max_length=600)


class PersonalChatRequest(BaseModel):
    character_id: str = Field(..., min_length=2, max_length=64)
    message: str = Field(..., min_length=1, max_length=2000)


class AuthRegisterRequest(BaseModel):
    username: str
    password: str
    display_name: Optional[str] = ""


class AuthLoginRequest(BaseModel):
    username: str
    password: str


class AdminUserUpdateRequest(BaseModel):
    role: Optional[str] = None
    disabled: Optional[bool] = None
    new_password: Optional[str] = None
    daily_limit: Optional[int] = None


class AdminSignupModeRequest(BaseModel):
    signup_open: bool


class ReminderCreateRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=240)
    due_at: int


class ReminderUpdateRequest(BaseModel):
    done: bool


class ChatUpsertRequest(BaseModel):
    title: str = "New Chat"
    customTitle: bool = False
    pinned: Optional[bool] = None
    folder: Optional[str] = None
    messages: List[Dict[str, Any]] = Field(default_factory=list)


class SavedMessageRequest(BaseModel):
    content: str = Field(..., min_length=1, max_length=8000)
    note: str = ""


class AnnouncementRequest(BaseModel):
    text: str = Field("", max_length=300)


class BiometricCredRequest(BaseModel):
    cred_id: str = Field(..., max_length=512)


class BiometricUnlockRequest(BaseModel):
    cred_id: str = Field(..., min_length=4, max_length=512)


class ChatLockPinRequest(BaseModel):
    new_pin: str = Field(..., min_length=4, max_length=16)
    current_pin: Optional[str] = None


class ChatUnlockRequest(BaseModel):
    pin: str = Field(..., min_length=1, max_length=32)


class DeleteAccountRequest(BaseModel):
    password: str = Field(..., min_length=1, max_length=128)


class UserApiKeyRequest(BaseModel):
    gemini_api_key: str = Field(..., max_length=256)


# Ephemeral in-memory unlock tokens (auto-cleared on server restart)
_UNLOCK_TOKENS: Dict[str, tuple[str, str, float]] = {}
_UNLOCK_TTL_SECONDS = 30 * 60


def _issue_unlock_token(username: str, chat_id: str) -> str:
    now = time.time()
    expired = [k for k, (_, _, exp) in _UNLOCK_TOKENS.items() if exp < now]
    for k in expired:
        _UNLOCK_TOKENS.pop(k, None)
    token = secrets.token_urlsafe(24)
    _UNLOCK_TOKENS[token] = (username, chat_id, now + _UNLOCK_TTL_SECONDS)
    return token


def _verify_unlock_token(token: Optional[str], username: str, chat_id: str) -> bool:
    if not token:
        return False
    rec = _UNLOCK_TOKENS.get(token.strip())
    if not rec:
        return False
    owner, cid, exp = rec
    if exp < time.time():
        _UNLOCK_TOKENS.pop(token.strip(), None)
        return False
    return owner == username and cid == chat_id


def _revoke_chat_unlock(username: str, chat_id: str) -> None:
    to_drop = [k for k, (u, c, _) in _UNLOCK_TOKENS.items() if u == username and c == chat_id]
    for k in to_drop:
        _UNLOCK_TOKENS.pop(k, None)


def _check_user_quota(user: Dict[str, Any]) -> None:
    if user.get("role") == "admin":
        return
    limit = db_get_user_daily_limit(user["username"])
    if limit > 0:
        used = db_get_usage_today(user["username"])
        if used >= limit:
            raise HTTPException(
                status_code=429,
                detail=f"Daily message limit reached ({used}/{limit}). Ask the Admin to increase your quota!",
            )


from datetime import datetime, timezone

def _set_session_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        httponly=True,
        samesite="lax",
        max_age=SESSION_TTL_SECONDS,
        expires=datetime.fromtimestamp(time.time() + SESSION_TTL_SECONDS, tz=timezone.utc),
        path="/",
    )


ACCOUNTS_COOKIE_NAME = "neuron_accounts"
MAX_SAVED_ACCOUNTS = 5
_ADMIN_SWITCH_FAILS: Dict[str, tuple[int, float]] = {}


def _read_saved_accounts(request: Request) -> Dict[str, str]:
    raw = request.cookies.get(ACCOUNTS_COOKIE_NAME) or ""
    if not raw:
        return {}
    plain = decrypt_text(raw, fallback="")
    if not plain:
        return {}
    try:
        data = json.loads(plain)
        if not isinstance(data, dict):
            return {}
        out: Dict[str, str] = {}
        for k, v in data.items():
            if isinstance(k, str) and isinstance(v, str) and k.strip() and v.strip():
                out[k.strip().lower()] = v.strip()
        return out
    except Exception:
        return {}


def _write_saved_accounts(response: Response, accounts: Dict[str, str]) -> None:
    if not accounts:
        response.delete_cookie(ACCOUNTS_COOKIE_NAME, path="/")
        return
    # Keep at most MAX_SAVED_ACCOUNTS (most recently added/updated at end)
    items = list(accounts.items())[-MAX_SAVED_ACCOUNTS:]
    trimmed = dict(items)
    enc = encrypt_text(json.dumps(trimmed, separators=(",", ":")))
    response.set_cookie(
        key=ACCOUNTS_COOKIE_NAME,
        value=enc,
        httponly=True,
        samesite="lax",
        max_age=SESSION_TTL_SECONDS,
        expires=datetime.fromtimestamp(time.time() + SESSION_TTL_SECONDS, tz=timezone.utc),
        path="/",
    )


def _remember_account(request: Request, response: Response, username: str, raw_token: str) -> None:
    uname = (username or "").strip().lower()
    if not uname or not raw_token:
        return
    saved = _read_saved_accounts(request)
    # Also retain the currently active session if it wasn't in the vault yet
    cur_tok = request.cookies.get(SESSION_COOKIE_NAME)
    if cur_tok:
        cur_user = get_session_user(cur_tok)
        if cur_user:
            saved.setdefault(cur_user["username"].lower(), cur_tok)
    saved.pop(uname, None)
    saved[uname] = raw_token
    _write_saved_accounts(response, saved)


def _forget_account(request: Request, response: Response, username: str) -> None:
    uname = (username or "").strip().lower()
    saved = _read_saved_accounts(request)
    if uname in saved:
        saved.pop(uname, None)
        _write_saved_accounts(response, saved)


def _has_custom_admin_switch_pin() -> bool:
    return bool(db_get_meta("admin_switch_pin_hash", "").strip() and db_get_meta("admin_switch_pin_salt", "").strip())


def _has_any_admin_switch_pin(username: str) -> bool:
    return _has_custom_admin_switch_pin() or has_chat_lock_pin(username)


def _verify_admin_switch_pin(target_username: str, pin: str) -> None:
    uname = (target_username or "").strip().lower()
    now = time.time()
    fails, lock_until = _ADMIN_SWITCH_FAILS.get(uname, (0, 0.0))
    if lock_until > now:
        wait_s = int(lock_until - now) + 1
        raise HTTPException(
            status_code=429,
            detail=f"Too many wrong PIN attempts. Wait {wait_s}s and try again.",
        )
    custom_hash = db_get_meta("admin_switch_pin_hash", "").strip()
    custom_salt = db_get_meta("admin_switch_pin_salt", "").strip()
    if custom_hash and custom_salt:
        ok = _verify_password(pin or "", custom_hash, custom_salt)
    elif has_chat_lock_pin(uname):
        ok = verify_chat_lock_pin(uname, pin or "")
    else:
        raise HTTPException(
            status_code=403,
            detail="Admin account has no Switch PIN set yet. Log in directly with Google/Email, then set an Admin Switch PIN in Settings → Admin.",
        )
    if not ok:
        fails += 1
        lock_until = (now + 60.0) if fails >= 5 else 0.0
        _ADMIN_SWITCH_FAILS[uname] = (0 if fails >= 5 else fails, lock_until)
        log_event(uname, "admin_switch_failed", f"attempt={fails}")
        raise HTTPException(status_code=403, detail="Incorrect Admin Switch PIN.")
    _ADMIN_SWITCH_FAILS.pop(uname, None)


GUEST_COOKIE_NAME = "neuron_guest_id"
GUEST_MSG_LIMIT = 4
GUEST_IP_DAILY_LIMIT = 16


def _hash_id(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _client_ip_hash(request: Request) -> str:
    fwd = (request.headers.get("x-forwarded-for") or "").split(",")[0].strip()
    raw_ip = fwd or (request.client.host if request.client else "unknown")
    return _hash_id(f"ip:{raw_ip}")


def _set_guest_cookie(response: Response, raw_guest_id: str) -> None:
    response.set_cookie(
        key=GUEST_COOKIE_NAME,
        value=raw_guest_id,
        httponly=True,
        samesite="lax",
        max_age=30 * 86400,
        expires=datetime.fromtimestamp(time.time() + 30 * 86400, tz=timezone.utc),
        path="/",
    )


APP_VERSION = "3.9.4"
APP_UPDATE_NOTES = "Upgraded Hinglish/Hindi/English Speech-to-Text powered by Gemini native audio (/api/stt)!"
APP_CHANGELOG = [
    "Added POST /api/stt powered by Gemini 3.5 Flash-Lite native audio understanding — dramatically more accurate for Hinglish, Hindi, accents, and proper nouns like 'NEURON' and 'Bhojpuri' than legacy Google web STT.",
    "Desktop JARVIS now records at your USB mic's native sample rate, resamples cleanly, and uses /api/stt automatically for voice commands (with seamless fallback).",
]


def _get_beta_testers_list() -> List[str]:
    raw = db_get_meta("beta_testers", "")
    return [x.strip().lower() for x in re.split(r"[,;\s]+", raw) if x.strip()]


def _get_public_version() -> str:
    pub = re.sub(r"[^0-9.]", "", db_get_meta("public_version", "").strip())
    return pub or APP_VERSION


def _is_beta_user(user: Optional[Dict[str, Any]]) -> bool:
    if not user:
        return False
    if user.get("role") == "admin":
        return True
    testers = set(_get_beta_testers_list())
    if not testers:
        return False
    uname = str(user.get("username") or "").strip().lower()
    if uname and uname in testers:
        return True
    email = str(user.get("email") or "").strip().lower()
    if not email and uname:
        try:
            conn = get_conn()
            try:
                row = conn.execute("SELECT email FROM users WHERE username=?", (uname,)).fetchone()
                email = str(row["email"] or "").strip().lower() if row and "email" in row.keys() else ""
            finally:
                conn.close()
        except Exception:
            email = ""
    return bool(email and email in testers)


def _effective_version_for_user(user: Optional[Dict[str, Any]]) -> str:
    return APP_VERSION if _is_beta_user(user) else _get_public_version()


@app.get("/api/health")
def api_health() -> Dict[str, str]:
    """Instant, zero-DB health check for Render (never leaks beta APP_VERSION and never stalls on DB cold-starts)."""
    return {
        "status": "ok",
        "app": "NEURON",
        "db": "postgresql" if is_postgres() else "sqlite",
        "key_source": get_key_source(),
    }


@app.get("/api/version")
def api_version(request: Request) -> Dict[str, Any]:
    user = get_session_user(request.cookies.get(SESSION_COOKIE_NAME))
    is_beta = _is_beta_user(user)
    pub_ver = _get_public_version()
    eff_ver = APP_VERSION if is_beta else pub_ver
    if eff_ver == APP_VERSION:
        notes = APP_UPDATE_NOTES
        changelog = APP_CHANGELOG
    else:
        notes = db_get_meta("public_update_notes", "").strip() or f"Public release v{eff_ver}"
        raw_cl = db_get_meta("public_changelog_json", "").strip()
        try:
            parsed_cl = json.loads(raw_cl) if raw_cl else []
            changelog = parsed_cl if isinstance(parsed_cl, list) else []
        except Exception:
            changelog = []
    out: Dict[str, Any] = {
        "version": eff_ver,
        "notes": notes,
        "changelog": changelog,
        "app": "NEURON",
    }
    # Only expose beta metadata to Admin/beta testers — zero clues for regular users or guests!
    if is_beta and eff_ver != pub_ver:
        out["is_beta_preview"] = True
        out["public_version"] = pub_ver
    return out


@app.get("/privacy")
def serve_privacy() -> FileResponse:
    return FileResponse(STATIC_DIR / "privacy.html")


@app.get("/.well-known/assetlinks.json")
def serve_assetlinks() -> FileResponse:
    return FileResponse(
        STATIC_DIR / ".well-known" / "assetlinks.json",
        media_type="application/json",
        headers={"Cache-Control": "public, max-age=300"},
    )


def _resolve_release_index(user: Optional[Dict[str, Any]]) -> Path:
    """Serve the exact frozen HTML snapshot for a user's accepted_version (or public_version for guests)."""
    if user:
        ver = re.sub(r"[^0-9.]", "", str(user.get("accepted_version") or "").strip())
    else:
        ver = _get_public_version()
    if ver and ver != APP_VERSION:
        snap = STATIC_DIR / "releases" / f"v{ver}" / "index.html"
        if snap.is_file():
            return snap
    return STATIC_DIR / "index.html"


@app.get("/")
def serve_index(request: Request) -> Response:
    user = get_session_user(request.cookies.get(SESSION_COOKIE_NAME))
    target = _resolve_release_index(user)
    saved = _read_saved_accounts(request)
    if len(saved) > 1:
        html = target.read_text(encoding="utf-8")
        if 'id="switch-account-btn"' not in html and "</body>" in html:
            shim_tag = '  <script src="/static/account_switcher_shim.js?v=1"></script>\n</body>'
            html = html.replace("</body>", shim_tag, 1)
            return HTMLResponse(content=html, headers={"Cache-Control": "no-store"})
    return FileResponse(target, headers={"Cache-Control": "no-store"})


@app.get("/api/auth/me")
def api_auth_me(request: Request, response: Response) -> Dict[str, Any]:
    token = request.cookies.get(SESSION_COOKIE_NAME)
    user = get_session_user(token)
    guest_used = 0
    if user and not user.get("accepted_version"):
        # First-time pin of existing legacy accounts to their effective version; future updates require explicit Update click
        user = set_user_accepted_version(user["username"], _effective_version_for_user(user))
    if user:
        user = dict(user)
        user["is_beta"] = bool(user.get("role") != "admin" and _is_beta_user(user))
    if not user:
        raw_gid = (request.cookies.get(GUEST_COOKIE_NAME) or "").strip()
        if not raw_gid:
            raw_gid = secrets.token_urlsafe(24)
            _set_guest_cookie(response, raw_gid)
        guest_used = db_get_guest_count(_hash_id(f"g:{raw_gid}"))
    return {
        "authenticated": bool(user),
        "setup_required": not has_any_users(),
        "signup_open": db_is_signup_open(),
        "auth_providers": get_oauth_availability(),
        "guest_limit": GUEST_MSG_LIMIT,
        "guest_used": guest_used,
        "guest_remaining": max(0, GUEST_MSG_LIMIT - guest_used),
        "latest_version": _effective_version_for_user(user),
        "user": user,
    }


_JUDGE0_LANG_IDS: Dict[str, int] = {
    "python": 71, "py": 71, "python3": 71,
    "c": 50, "cpp": 54, "c++": 54, "cc": 54, "cxx": 54,
    "java": 62, "javascript": 63, "js": 63, "node": 63,
    "typescript": 74, "ts": 74, "go": 60, "golang": 60,
    "rust": 73, "rs": 73, "csharp": 51, "cs": 51, "c#": 51,
    "php": 68, "ruby": 72, "rb": 72, "bash": 46, "sh": 46, "shell": 46,
    "sql": 82, "sqlite": 82, "swift": 83, "r": 80, "lua": 64,
    "perl": 85, "pl": 85, "scala": 81, "haskell": 61, "hs": 61,
}


@app.post("/api/code/run")
def api_code_run(payload: CodeRunRequest, user: Dict[str, Any] = Depends(require_user)) -> Dict[str, Any]:
    import httpx
    lang_key = (payload.language or "").strip().lower()
    j0_id = _JUDGE0_LANG_IDS.get(lang_key)
    compiler = _WANDBOX_COMPILERS.get(lang_key)
    if not j0_id and not compiler:
        raise HTTPException(
            status_code=400,
            detail=f"Live execution isn't available for '{payload.language}' yet. Python, JS, HTML, CSS & SVG run instantly in your browser!",
        )

    headers = {
        "User-Agent": "Mozilla/5.0 (compatible; NEURON-AI/3.4; +https://neuron-ai-5c2w.onrender.com)",
        "Accept": "application/json",
        "Content-Type": "application/json",
    }
    t0 = time.perf_counter()
    errors: List[str] = []

    # 1) Try Judge0 CE public sandbox
    if j0_id:
        try:
            with httpx.Client(timeout=18.0) as client:
                r = client.post(
                    "https://ce.judge0.com/submissions/?base64_encoded=false&wait=true",
                    headers=headers,
                    json={
                        "source_code": payload.code,
                        "language_id": j0_id,
                        "stdin": payload.stdin or "",
                    },
                )
                if r.status_code < 400:
                    d = r.json()
                    status_id = int((d.get("status") or {}).get("id") or 0)
                    return {
                        "ok": status_id == 3,
                        "exit_code": "0" if status_id == 3 else str(status_id or "1"),
                        "compiler": f"judge0:{lang_key}",
                        "stdout": str(d.get("stdout") or ""),
                        "stderr": str(d.get("stderr") or ""),
                        "compiler_error": str(d.get("compile_output") or ""),
                        "compiler_message": str((d.get("status") or {}).get("description") or ""),
                        "elapsed_ms": int((time.perf_counter() - t0) * 1000),
                    }
                errors.append(f"Judge0 HTTP {r.status_code}")
        except Exception as e:
            errors.append(f"Judge0 {type(e).__name__}")

    # 2) Fallback: Wandbox public sandbox
    if compiler:
        try:
            with httpx.Client(timeout=18.0) as client:
                r = client.post(
                    "https://wandbox.org/api/compile.json",
                    headers=headers,
                    json={"compiler": compiler, "code": payload.code, "stdin": payload.stdin or ""},
                )
                if r.status_code < 400:
                    data = r.json()
                    return {
                        "ok": str(data.get("status", "0")) == "0",
                        "exit_code": str(data.get("status", "")),
                        "compiler": compiler,
                        "stdout": str(data.get("program_output") or ""),
                        "stderr": str(data.get("program_error") or ""),
                        "compiler_error": str(data.get("compiler_error") or ""),
                        "compiler_message": str(data.get("compiler_message") or ""),
                        "elapsed_ms": int((time.perf_counter() - t0) * 1000),
                    }
                errors.append(f"Wandbox HTTP {r.status_code}")
        except Exception as e:
            errors.append(f"Wandbox {type(e).__name__}")

    raise HTTPException(
        status_code=502,
        detail=f"Remote compiler sandbox for {payload.language} is temporarily unavailable ({', '.join(errors)}). Note: Python, JavaScript, HTML, CSS & SVG run directly inside your browser!",
    )


@app.post("/api/user/accept-update")
def api_user_accept_update(user: Dict[str, Any] = Depends(require_user)) -> Dict[str, Any]:
    target_ver = _effective_version_for_user(user)
    updated = set_user_accepted_version(user["username"], target_ver)
    log_event(user["username"], "accept_update", f"version={target_ver}")
    return {"ok": True, "version": target_ver, "user": updated}


def _external_base_url(request: Request) -> str:
    proto = request.headers.get("x-forwarded-proto") or request.url.scheme or "https"
    host = request.headers.get("x-forwarded-host") or request.headers.get("host") or request.url.netloc
    return f"{proto}://{host}".rstrip("/")


@app.get("/api/auth/oauth/{provider}/start")
def api_oauth_start(provider: str, request: Request) -> Response:
    from fastapi.responses import RedirectResponse
    from urllib.parse import quote
    p = provider.lower()
    if p not in {"google", "github", "facebook", "twitter"}:
        raise HTTPException(status_code=404, detail="Unknown OAuth provider.")
    redirect_uri = f"{_external_base_url(request)}/api/auth/oauth/{p}/callback"
    try:
        auth_url = build_oauth_authorize_url(p, redirect_uri)
        return RedirectResponse(url=auth_url, status_code=302)
    except ValueError as e:
        return RedirectResponse(url=f"/?auth_error={quote(str(e))}", status_code=302)


@app.get("/api/auth/oauth/{provider}/callback")
def api_oauth_callback(provider: str, request: Request, code: str = "", state: str = "", error: str = "") -> Response:
    from fastapi.responses import RedirectResponse
    from urllib.parse import quote
    p = provider.lower()
    if p not in {"google", "github", "facebook", "twitter"}:
        return RedirectResponse(url=f"/?auth_error={quote('Unknown login provider.')}", status_code=302)
    if error:
        return RedirectResponse(url=f"/?auth_error={quote(error)}", status_code=302)
    code_verifier = verify_oauth_state(state, p)
    if not code or code_verifier is None:
        return RedirectResponse(url=f"/?auth_error={quote('Login session expired. Please try again.')}", status_code=302)
    redirect_uri = f"{_external_base_url(request)}/api/auth/oauth/{p}/callback"
    try:
        profile = exchange_oauth_code(p, code, redirect_uri, code_verifier=code_verifier)
        res = login_or_register_external(
            provider=profile["provider"],
            oauth_id=profile["oauth_id"],
            display_name=profile.get("display_name", ""),
            email=profile.get("email", ""),
        )
        resp = RedirectResponse(url="/", status_code=302)
        _set_session_cookie(resp, res["token"])
        _remember_account(request, resp, res["user"]["username"], res["token"])
        return resp
    except Exception as e:
        return RedirectResponse(url=f"/?auth_error={quote(str(e)[:180])}", status_code=302)


@app.post("/api/auth/email/send-code")
def api_email_send_code(payload: EmailOtpSendRequest) -> Dict[str, Any]:
    try:
        return create_and_send_email_otp(payload.email)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/api/auth/email/verify-code")
def api_email_verify_code(payload: EmailOtpVerifyRequest, request: Request, response: Response) -> Dict[str, Any]:
    try:
        email = verify_email_otp(payload.email, payload.code)
        default_name = email.split("@")[0].replace(".", " ").replace("_", " ").title()[:40] or "User"
        res = login_or_register_external(
            provider="email",
            oauth_id=email,
            email=email,
            display_name=default_name,
        )
        _set_session_cookie(response, res["token"])
        _remember_account(request, response, res["user"]["username"], res["token"])
        return {"user": res["user"]}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


_DEVICE_PAIR_CODES: Dict[str, tuple[str, float]] = {}  # code -> (username, expires_at)
_DEVICE_PAIR_FAILS: Dict[str, tuple[int, float]] = {}


class DeviceExchangeRequest(BaseModel):
    code: str


@app.post("/api/auth/device-code")
def api_create_device_code(user: Dict[str, Any] = Depends(require_user)) -> Dict[str, Any]:
    now = time.time()
    # Prune expired codes
    for k in [c for c, (_, exp) in _DEVICE_PAIR_CODES.items() if exp < now]:
        _DEVICE_PAIR_CODES.pop(k, None)
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    code = "".join(secrets.choice(alphabet) for _ in range(6))
    _DEVICE_PAIR_CODES[code] = (user["username"], now + 120.0)
    log_event(user["username"], "device_code_created", "120s TTL")
    return {"code": code, "expires_in": 120}


@app.post("/api/auth/device-exchange")
def api_exchange_device_code(payload: DeviceExchangeRequest, request: Request) -> Dict[str, Any]:
    now = time.time()
    ip_key = _client_ip_hash(request)
    fails, lock_until = _DEVICE_PAIR_FAILS.get(ip_key, (0, 0.0))
    if lock_until > now:
        raise HTTPException(status_code=429, detail="Too many invalid codes. Wait 60 seconds and try again.")
    code = re.sub(r"[^A-Z0-9]", "", (payload.code or "").strip().upper())
    entry = _DEVICE_PAIR_CODES.pop(code, None)
    if not entry or entry[1] < now:
        fails += 1
        _DEVICE_PAIR_FAILS[ip_key] = (0 if fails >= 6 else fails, (now + 60.0) if fails >= 6 else 0.0)
        raise HTTPException(status_code=400, detail="Invalid or expired pairing code. Generate a fresh code in Settings.")
    _DEVICE_PAIR_FAILS.pop(ip_key, None)
    try:
        res = create_device_session(entry[0])
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return {"ok": True, "user": res["user"], "token": res["token"]}


@app.patch("/api/auth/profile")
def api_update_profile(payload: ProfileUpdateRequest, user: Dict[str, Any] = Depends(require_user)) -> Dict[str, Any]:
    try:
        updated = update_user_profile(user["username"], payload.display_name)
        return {"user": updated}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/api/auth/register")
def api_auth_register(payload: AuthRegisterRequest, request: Request, response: Response) -> Dict[str, Any]:
    try:
        res = register_user(payload.username, payload.password, payload.display_name or "")
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    _set_session_cookie(response, res["token"])
    _remember_account(request, response, res["user"]["username"], res["token"])
    return {"user": res["user"]}


@app.post("/api/auth/login")
def api_auth_login(payload: AuthLoginRequest, request: Request, response: Response) -> Dict[str, Any]:
    try:
        res = login_user(payload.username, payload.password)
    except ValueError as e:
        raise HTTPException(status_code=401, detail=str(e))
    _set_session_cookie(response, res["token"])
    _remember_account(request, response, res["user"]["username"], res["token"])
    return {"user": res["user"]}


@app.post("/api/auth/logout")
def api_auth_logout(request: Request, response: Response) -> Dict[str, Any]:
    token = request.cookies.get(SESSION_COOKIE_NAME)
    user = get_session_user(token)
    logout_token(token)
    if user:
        _forget_account(request, response, user["username"])
    response.delete_cookie(SESSION_COOKIE_NAME, path="/")
    return {"ok": True}


class SwitchAccountRequest(BaseModel):
    username: str
    pin: Optional[str] = None


class RemoveSavedAccountRequest(BaseModel):
    username: str
    pin: Optional[str] = None


@app.get("/api/auth/accounts")
def api_list_saved_accounts(request: Request, response: Response) -> Dict[str, Any]:
    cur_tok = request.cookies.get(SESSION_COOKIE_NAME)
    cur_user = get_session_user(cur_tok)
    cur_uname = cur_user["username"].lower() if cur_user else ""
    saved = _read_saved_accounts(request)
    if cur_user and cur_tok and cur_uname not in saved:
        saved[cur_uname] = cur_tok
        _write_saved_accounts(response, saved)

    valid_saved: Dict[str, str] = {}
    accounts_out: List[Dict[str, Any]] = []
    dirty = False
    for uname, tok in saved.items():
        u = get_session_user(tok)
        if not u:
            dirty = True
            continue
        actual_uname = u["username"].lower()
        valid_saved[actual_uname] = tok
        is_active = bool(cur_uname and actual_uname == cur_uname)
        is_admin = u.get("role") == "admin"
        is_beta = bool(not is_admin and _is_beta_user(u))
        accounts_out.append({
            "username": u["username"],
            "display_name": u.get("display_name") or u["username"],
            "role": u.get("role", "user"),
            "is_beta": is_beta,
            "is_active": is_active,
            "requires_pin": bool(is_admin and not is_active),
            "pin_set": _has_any_admin_switch_pin(u["username"]) if is_admin else False,
        })
    if dirty:
        _write_saved_accounts(response, valid_saved)
    accounts_out.sort(key=lambda a: (0 if a["is_active"] else 1, 0 if a["role"] == "admin" else 1, a["display_name"].lower()))
    return {
        "accounts": accounts_out,
        "active_username": cur_user["username"] if cur_user else "",
        "max_accounts": MAX_SAVED_ACCOUNTS,
    }


@app.post("/api/auth/switch-account")
def api_switch_account(payload: SwitchAccountRequest, request: Request, response: Response) -> Dict[str, Any]:
    target_uname = (payload.username or "").strip().lower()
    if not target_uname:
        raise HTTPException(status_code=400, detail="Missing target account.")
    saved = _read_saved_accounts(request)
    cur_tok = request.cookies.get(SESSION_COOKIE_NAME)
    cur_user = get_session_user(cur_tok)
    cur_uname = cur_user["username"].lower() if cur_user else ""
    target_tok = saved.get(target_uname)
    if not target_tok and target_uname == cur_uname and cur_tok:
        target_tok = cur_tok
    if not target_tok:
        raise HTTPException(status_code=404, detail="Saved account not found on this device.")
    target_user = get_session_user(target_tok)
    if not target_user:
        saved.pop(target_uname, None)
        _write_saved_accounts(response, saved)
        raise HTTPException(status_code=401, detail="That saved session expired. Please log in again.")

    # Security rule: ALWAYS require Admin Chat Lock PIN when switching INTO an Admin account from another account!
    if target_user.get("role") == "admin" and cur_uname != target_user["username"].lower():
        _verify_admin_switch_pin(target_user["username"], payload.pin or "")

    # Ensure current account stays saved in vault when switching away
    if cur_user and cur_tok and cur_uname not in saved:
        saved[cur_uname] = cur_tok
        _write_saved_accounts(response, saved)

    _set_session_cookie(response, target_tok)
    log_event(target_user["username"], "account_switch", f"from={cur_uname or 'none'}")
    return {"ok": True, "user": target_user}


@app.post("/api/auth/accounts/remove")
def api_remove_saved_account(payload: RemoveSavedAccountRequest, request: Request, response: Response) -> Dict[str, Any]:
    target_uname = (payload.username or "").strip().lower()
    saved = _read_saved_accounts(request)
    cur_tok = request.cookies.get(SESSION_COOKIE_NAME)
    cur_user = get_session_user(cur_tok)
    cur_uname = cur_user["username"].lower() if cur_user else ""
    target_tok = saved.get(target_uname)
    if not target_tok:
        raise HTTPException(status_code=404, detail="Saved account not found.")
    target_user = get_session_user(target_tok)
    # Require Admin PIN if someone tries to remove an Admin account while NOT logged in as that Admin
    if target_user and target_user.get("role") == "admin" and cur_uname != target_user["username"].lower():
        _verify_admin_switch_pin(target_user["username"], payload.pin or "")
    logout_token(target_tok)
    saved.pop(target_uname, None)
    _write_saved_accounts(response, saved)
    logged_out_active = bool(target_uname == cur_uname)
    if logged_out_active:
        response.delete_cookie(SESSION_COOKIE_NAME, path="/")
    return {"ok": True, "removed": target_uname, "logged_out_active": logged_out_active}


@app.post("/api/auth/delete-account")
def api_auth_delete_account(
    payload: DeleteAccountRequest,
    request: Request,
    response: Response,
    user: Dict[str, Any] = Depends(require_user),
) -> Dict[str, Any]:
    try:
        paths = delete_own_account(user["username"], payload.password)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    for p_str in paths:
        try:
            Path(p_str).unlink(missing_ok=True)
        except Exception:
            pass
    to_drop = [k for k, (u, _, _) in _UNLOCK_TOKENS.items() if u == user["username"]]
    for k in to_drop:
        _UNLOCK_TOKENS.pop(k, None)
    _forget_account(request, response, user["username"])
    response.delete_cookie(SESSION_COOKIE_NAME, path="/")
    return {"ok": True, "deleted": user["username"]}


@app.get("/api/user/api-key")
def api_get_user_api_key(admin: Dict[str, Any] = Depends(require_admin)) -> Dict[str, Any]:
    key = db_get_user_gemini_key(admin["username"])
    return {"configured": bool(key), "preview": mask_secret(key)}


@app.post("/api/user/api-key")
def api_set_user_api_key(
    payload: UserApiKeyRequest,
    admin: Dict[str, Any] = Depends(require_admin),
) -> Dict[str, Any]:
    raw = (payload.gemini_api_key or "").strip()
    if raw == "__CLEAR__":
        db_set_user_gemini_key(admin["username"], "")
        log_event(admin["username"], "user_api_key_cleared", "removed personal Gemini key")
        return {"ok": True, "configured": False, "preview": ""}
    if len(raw) < 12:
        raise HTTPException(status_code=400, detail="Please enter a valid Gemini API key.")
    db_set_user_gemini_key(admin["username"], raw)
    log_event(admin["username"], "user_api_key_set", "saved encrypted personal Gemini key")
    return {"ok": True, "configured": True, "preview": mask_secret(raw)}


@app.get("/api/admin/users")
def api_admin_list_users(admin: Dict[str, Any] = Depends(require_admin)) -> Dict[str, Any]:
    users = []
    for u in list_all_users():
        item = dict(u)
        item["is_beta"] = bool(item.get("role") != "admin" and _is_beta_user(item))
        users.append(item)
    return {"users": users}


class AdminResetLimitsRequest(BaseModel):
    username: Optional[str] = None
    all: bool = False


class AdminRolloutRequest(BaseModel):
    beta_testers: Optional[str] = None
    publish_public: bool = False
    public_version: Optional[str] = None


class AdminSwitchPinRequest(BaseModel):
    current_pin: Optional[str] = None
    new_pin: str


@app.get("/api/admin/switch-pin")
def api_admin_get_switch_pin(admin: Dict[str, Any] = Depends(require_admin)) -> Dict[str, Any]:
    custom_set = _has_custom_admin_switch_pin()
    chat_set = has_chat_lock_pin(admin["username"])
    mode = "custom" if custom_set else ("chat_lock" if chat_set else "none")
    return {
        "custom_pin_set": custom_set,
        "chat_lock_pin_set": chat_set,
        "effective_mode": mode,
    }


@app.post("/api/admin/switch-pin")
def api_admin_set_switch_pin(
    payload: AdminSwitchPinRequest,
    admin: Dict[str, Any] = Depends(require_admin),
) -> Dict[str, Any]:
    clean_new = (payload.new_pin or "").strip()
    if len(clean_new) < 4 or len(clean_new) > 16:
        raise HTTPException(status_code=400, detail="Admin Switch PIN must be 4–16 digits or characters.")
    if _has_custom_admin_switch_pin():
        cur_hash = db_get_meta("admin_switch_pin_hash", "").strip()
        cur_salt = db_get_meta("admin_switch_pin_salt", "").strip()
        if not payload.current_pin or not _verify_password(payload.current_pin.strip(), cur_hash, cur_salt):
            raise HTTPException(status_code=400, detail="Current Admin Switch PIN is incorrect.")
    new_hash, new_salt = _hash_password(clean_new)
    db_set_meta("admin_switch_pin_hash", new_hash)
    db_set_meta("admin_switch_pin_salt", new_salt)
    _ADMIN_SWITCH_FAILS.pop(admin["username"].lower(), None)
    log_event(admin["username"], "admin_switch_pin_updated", "updated dedicated Admin Switch PIN")
    return {
        "ok": True,
        "custom_pin_set": True,
        "effective_mode": "custom",
    }


@app.get("/api/admin/rollout")
def api_admin_get_rollout(admin: Dict[str, Any] = Depends(require_admin)) -> Dict[str, Any]:
    pub = _get_public_version()
    return {
        "latest_version": APP_VERSION,
        "public_version": pub,
        "beta_testers": ", ".join(_get_beta_testers_list()),
        "is_live_for_all": pub == APP_VERSION,
    }


@app.post("/api/admin/rollout")
def api_admin_update_rollout(
    payload: AdminRolloutRequest,
    admin: Dict[str, Any] = Depends(require_admin),
) -> Dict[str, Any]:
    if payload.beta_testers is not None:
        cleaned = ", ".join(x.strip().lower() for x in re.split(r"[,;\s]+", payload.beta_testers) if x.strip())
        db_set_meta("beta_testers", cleaned)
        # Lock public_version to current version if unset so FUTURE deploys stay beta-first automatically!
        if cleaned and not db_get_meta("public_version", "").strip():
            db_set_meta("public_version", APP_VERSION)
    if payload.publish_public:
        db_set_meta("public_version", APP_VERSION)
        db_set_meta("public_update_notes", APP_UPDATE_NOTES)
        db_set_meta("public_changelog_json", json.dumps(APP_CHANGELOG))
    elif payload.public_version:
        pv = re.sub(r"[^0-9.]", "", payload.public_version.strip())
        if pv:
            db_set_meta("public_version", pv)
    pub = _get_public_version()
    testers = ", ".join(_get_beta_testers_list())
    log_event(admin["username"], "rollout_update", f"public={pub} beta={testers or 'none'}")
    return {
        "ok": True,
        "latest_version": APP_VERSION,
        "public_version": pub,
        "beta_testers": testers,
        "is_live_for_all": pub == APP_VERSION,
    }


@app.get("/api/admin/analytics")
def api_admin_analytics(admin: Dict[str, Any] = Depends(require_admin)) -> Dict[str, Any]:
    return db_get_admin_analytics(days=7)


@app.post("/api/admin/reset-limits")
def api_admin_reset_limits(
    payload: AdminResetLimitsRequest,
    admin: Dict[str, Any] = Depends(require_admin),
) -> Dict[str, Any]:
    target = None if payload.all else ((payload.username or "").strip().lower() or None)
    if not payload.all and not target:
        raise HTTPException(status_code=400, detail="Specify username or all=true.")
    cleared = db_reset_usage_today(target)
    log_event(admin["username"], "reset_limits", f"target={target or 'ALL'} cleared={cleared}")
    return {"ok": True, "target": target or "ALL", "cleared": cleared}


@app.get("/api/admin/db-stats")
def api_admin_db_stats(admin: Dict[str, Any] = Depends(require_admin)) -> Dict[str, Any]:
    return get_db_stats_and_logs(log_limit=25)


@app.post("/api/admin/signup-mode")
def api_admin_signup_mode(
    payload: AdminSignupModeRequest,
    admin: Dict[str, Any] = Depends(require_admin),
) -> Dict[str, Any]:
    state = db_set_signup_open(payload.signup_open)
    log_event(admin["username"], "signup_mode", f"open={state}")
    return {"signup_open": state}


@app.post("/api/admin/users")
def api_admin_create_user(
    payload: AuthRegisterRequest,
    admin: Dict[str, Any] = Depends(require_admin),
) -> Dict[str, Any]:
    try:
        res = register_user(payload.username, payload.password, payload.display_name or "", admin_override=True)
        log_event(admin["username"], "admin_create_user", f"target={res['user']['username']}")
        return {"user": res["user"]}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.get("/api/admin/db-backup")
def api_admin_db_backup(admin: Dict[str, Any] = Depends(require_admin)) -> FileResponse:
    ts = time.strftime("%Y%m%d_%H%M%S", time.localtime())
    ext = "json" if is_postgres() else "db"
    backup_path = DATA_DIR / f"neuron_backup_{ts}.{ext}"
    db_create_backup_file(backup_path)
    log_event(admin["username"], "db_backup", backup_path.name)
    media = "application/json" if is_postgres() else "application/octet-stream"
    return FileResponse(backup_path, media_type=media, filename=backup_path.name)


@app.get("/api/reminders")
def api_list_reminders(user: Dict[str, Any] = Depends(require_user)) -> Dict[str, Any]:
    return {"reminders": db_list_reminders(user["username"])}


@app.post("/api/reminders")
def api_create_reminder(
    payload: ReminderCreateRequest,
    user: Dict[str, Any] = Depends(require_user),
) -> Dict[str, Any]:
    rem = db_add_reminder(user["username"], payload.text, payload.due_at)
    log_event(user["username"], "create_reminder", payload.text[:60])
    return {"reminder": rem}


@app.patch("/api/reminders/{reminder_id}")
def api_update_reminder(
    reminder_id: int,
    payload: ReminderUpdateRequest,
    user: Dict[str, Any] = Depends(require_user),
) -> Dict[str, Any]:
    if not db_update_reminder(user["username"], reminder_id, payload.done):
        raise HTTPException(status_code=404, detail="Reminder not found.")
    return {"ok": True}


@app.delete("/api/reminders/{reminder_id}")
def api_delete_reminder(reminder_id: int, user: Dict[str, Any] = Depends(require_user)) -> Dict[str, Any]:
    if not db_delete_reminder(user["username"], reminder_id):
        raise HTTPException(status_code=404, detail="Reminder not found.")
    return {"deleted": reminder_id}


@app.get("/api/chat-lock/status")
def api_chat_lock_status(user: Dict[str, Any] = Depends(require_user)) -> Dict[str, Any]:
    return {"pin_set": has_chat_lock_pin(user["username"])}


@app.post("/api/chat-lock/pin")
def api_chat_lock_set_pin(
    payload: ChatLockPinRequest,
    user: Dict[str, Any] = Depends(require_user),
) -> Dict[str, Any]:
    try:
        set_chat_lock_pin(user["username"], payload.new_pin, payload.current_pin)
        return {"ok": True, "pin_set": True}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.get("/api/chats")
def api_list_chats(user: Dict[str, Any] = Depends(require_user)) -> Dict[str, Any]:
    return {
        "chats": db_list_chats(user["username"], include_locked_content=False),
        "pin_set": has_chat_lock_pin(user["username"]),
        "biometric_set": bool(db_get_biometric_cred(user["username"])),
    }


@app.post("/api/chat-lock/biometric")
def api_set_biometric_cred(
    payload: BiometricCredRequest,
    user: Dict[str, Any] = Depends(require_user),
) -> Dict[str, Any]:
    if not has_chat_lock_pin(user["username"]):
        raise HTTPException(status_code=400, detail="Set a Chat Lock PIN first.")
    db_set_biometric_cred(user["username"], payload.cred_id)
    log_event(user["username"], "biometric_lock_set", "enabled fingerprint/device unlock")
    return {"ok": True, "biometric_set": bool(payload.cred_id)}


@app.post("/api/chats/{chat_id}/unlock-biometric")
def api_unlock_chat_biometric(
    chat_id: str,
    payload: BiometricUnlockRequest,
    user: Dict[str, Any] = Depends(require_user),
) -> Dict[str, Any]:
    saved_cred = db_get_biometric_cred(user["username"])
    if not saved_cred or payload.cred_id != saved_cred:
        raise HTTPException(status_code=403, detail="Biometric credential not recognized.")
    chat = db_get_chat(user["username"], chat_id)
    if not chat:
        raise HTTPException(status_code=404, detail="Chat not found.")
    tok = _issue_unlock_token(user["username"], chat_id)
    log_event(user["username"], "unlock_chat_biometric", chat_id[:16])
    return {"chat": chat, "unlock_token": tok}


@app.get("/api/saved")
def api_list_saved(user: Dict[str, Any] = Depends(require_user)) -> Dict[str, Any]:
    return {"items": db_list_saved_messages(user["username"])}


@app.post("/api/saved")
def api_add_saved(payload: SavedMessageRequest, user: Dict[str, Any] = Depends(require_user)) -> Dict[str, Any]:
    item = db_add_saved_message(user["username"], payload.content, payload.note)
    return {"item": item}


@app.delete("/api/saved/{saved_id}")
def api_delete_saved(saved_id: int, user: Dict[str, Any] = Depends(require_user)) -> Dict[str, Any]:
    if not db_delete_saved_message(user["username"], saved_id):
        raise HTTPException(status_code=404, detail="Saved message not found.")
    return {"deleted": saved_id}


@app.post("/api/chats/{chat_id}/share")
def api_share_chat(
    chat_id: str,
    request: Request,
    user: Dict[str, Any] = Depends(require_user),
) -> Dict[str, Any]:
    chat = db_get_chat(user["username"], chat_id)
    if not chat:
        raise HTTPException(status_code=404, detail="Chat not found.")
    if chat.get("locked"):
        tok = request.headers.get("X-Chat-Unlock-Token")
        if not _verify_unlock_token(tok, user["username"], chat_id):
            raise HTTPException(status_code=403, detail="Unlock this private chat first before sharing.")
    share_token = secrets.token_urlsafe(12)
    db_create_shared_chat(user["username"], share_token, chat.get("title") or "Shared Chat", chat.get("messages") or [])
    log_event(user["username"], "share_chat", share_token)
    return {"token": share_token, "url": f"/share/{share_token}"}


@app.get("/share/{token}")
def serve_shared_chat(token: str) -> Response:
    from fastapi.responses import HTMLResponse
    import html as _html
    data = db_get_shared_chat(token)
    if not data:
        return HTMLResponse(
            "<html><body style='background:#0a0a0a;color:#e5e5e5;font-family:system-ui;padding:40px;text-align:center;'><h2>Shared chat not found</h2><a href='/' style='color:#fff;'>Open NEURON</a></body></html>",
            status_code=404,
        )
    rows_html = []
    for m in data.get("messages") or []:
        is_user = m.get("role") == "user"
        who = "You" if is_user else "NEURON"
        bg = "#262626" if is_user else "#141414"
        content = _html.escape(str(m.get("content") or "")).replace("\n", "<br>")
        rows_html.append(
            f"<div style='background:{bg};border:1px solid rgba(255,255,255,0.08);border-radius:14px;padding:14px 16px;margin-bottom:12px;'>"
            f"<div style='font-size:11px;color:#9a9a9a;margin-bottom:6px;font-weight:700;text-transform:uppercase;letter-spacing:0.08em;'>{who}</div>"
            f"<div style='font-size:14px;line-height:1.6;white-space:pre-wrap;word-wrap:break-word;'>{content}</div></div>"
        )
    title_esc = _html.escape(str(data.get("title") or "Shared Chat"))
    page = f"""<!DOCTYPE html><html lang="en"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1.0">
    <title>{title_esc} — NEURON</title><meta name="theme-color" content="#0a0a0a"></head>
    <body style="margin:0;padding:24px 14px 50px;background:#0a0a0a;color:#e5e5e5;font-family:system-ui,-apple-system,sans-serif;">
    <main style="max-width:740px;margin:0 auto;">
    <div style="display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap;margin-bottom:20px;padding-bottom:14px;border-bottom:1px solid rgba(255,255,255,0.1);">
      <div><h1 style="margin:0;font-size:1.3rem;color:#f5f5f5;">{title_esc}</h1><div style="font-size:12px;color:#9a9a9a;margin-top:4px;">Read-only chat shared via NEURON</div></div>
      <a href="/" style="background:#e5e5e5;color:#0a0a0a;padding:8px 14px;border-radius:999px;font-size:12px;font-weight:700;text-decoration:none;">Open NEURON</a>
    </div>{''.join(rows_html)}</main></body></html>"""
    return HTMLResponse(page)


@app.get("/api/announcement")
def api_get_announcement() -> Dict[str, Any]:
    return db_get_announcement()


@app.post("/api/admin/announcement")
def api_set_announcement(
    payload: AnnouncementRequest,
    admin: Dict[str, Any] = Depends(require_admin),
) -> Dict[str, Any]:
    saved = db_set_announcement(payload.text)
    log_event(admin["username"], "set_announcement", payload.text[:80])
    return saved


@app.post("/api/chats/unlock-all")
def api_unlock_all_chats(
    payload: ChatUnlockRequest,
    user: Dict[str, Any] = Depends(require_user),
) -> Dict[str, Any]:
    if not has_chat_lock_pin(user["username"]):
        raise HTTPException(status_code=400, detail="No Chat Lock PIN is set.")
    if not verify_chat_lock_pin(user["username"], payload.pin):
        log_event(user["username"], "unlock_folder_failed", "bad pin")
        raise HTTPException(status_code=403, detail="Incorrect PIN.")
    all_chats = db_list_chats(user["username"], include_locked_content=True)
    locked_chats = [c for c in all_chats if c.get("locked")]
    tokens: Dict[str, str] = {}
    for c in locked_chats:
        tokens[c["id"]] = _issue_unlock_token(user["username"], c["id"])
    log_event(user["username"], "unlock_locked_folder", f"count={len(locked_chats)}")
    return {"ok": True, "chats": locked_chats, "unlock_tokens": tokens}


@app.post("/api/chats/{chat_id}/lock")
def api_lock_chat(chat_id: str, user: Dict[str, Any] = Depends(require_user)) -> Dict[str, Any]:
    if not has_chat_lock_pin(user["username"]):
        raise HTTPException(status_code=400, detail="Set a Chat Lock PIN first.")
    ok = db_set_chat_locked(user["username"], chat_id, True)
    if not ok:
        raise HTTPException(status_code=404, detail="Chat not found.")
    _revoke_chat_unlock(user["username"], chat_id)
    log_event(user["username"], "lock_chat", chat_id[:16])
    return {"ok": True, "locked": True}


@app.post("/api/chats/{chat_id}/unlock")
def api_unlock_chat(
    chat_id: str,
    payload: ChatUnlockRequest,
    user: Dict[str, Any] = Depends(require_user),
) -> Dict[str, Any]:
    if not has_chat_lock_pin(user["username"]):
        raise HTTPException(status_code=400, detail="No Chat Lock PIN is set.")
    if not verify_chat_lock_pin(user["username"], payload.pin):
        log_event(user["username"], "unlock_chat_failed", chat_id[:16])
        raise HTTPException(status_code=403, detail="Incorrect PIN.")
    chat = db_get_chat(user["username"], chat_id)
    if not chat:
        raise HTTPException(status_code=404, detail="Chat not found.")
    tok = _issue_unlock_token(user["username"], chat_id)
    log_event(user["username"], "unlock_chat", chat_id[:16])
    return {"chat": chat, "unlock_token": tok}


@app.post("/api/chats/{chat_id}/remove-lock")
def api_remove_chat_lock(
    chat_id: str,
    payload: ChatUnlockRequest,
    user: Dict[str, Any] = Depends(require_user),
) -> Dict[str, Any]:
    if not verify_chat_lock_pin(user["username"], payload.pin):
        raise HTTPException(status_code=403, detail="Incorrect PIN.")
    ok = db_set_chat_locked(user["username"], chat_id, False)
    if not ok:
        raise HTTPException(status_code=404, detail="Chat not found.")
    _revoke_chat_unlock(user["username"], chat_id)
    log_event(user["username"], "remove_chat_lock", chat_id[:16])
    return {"ok": True, "locked": False}


@app.put("/api/chats/{chat_id}")
def api_upsert_chat(
    chat_id: str,
    payload: ChatUpsertRequest,
    request: Request,
    user: Dict[str, Any] = Depends(require_user),
) -> Dict[str, Any]:
    unlock_tok = request.headers.get("X-Chat-Unlock-Token")
    unlock_verified = _verify_unlock_token(unlock_tok, user["username"], chat_id)
    try:
        saved = db_upsert_chat(
            owner=user["username"],
            chat_id=chat_id,
            title=payload.title,
            messages=payload.messages,
            custom_title=payload.customTitle,
            pinned=payload.pinned,
            folder=payload.folder,
            unlock_verified=unlock_verified,
        )
        return {"chat": saved}
    except PermissionError as e:
        raise HTTPException(status_code=403, detail=str(e))


@app.get("/api/chats/{chat_id}/export")
def api_export_chat(
    chat_id: str,
    request: Request,
    fmt: str = "md",
    unlock: Optional[str] = None,
    user: Dict[str, Any] = Depends(require_user),
) -> Response:
    chat = db_get_chat(user["username"], chat_id)
    if not chat:
        raise HTTPException(status_code=404, detail="Chat not found.")
    if chat.get("locked"):
        tok = unlock or request.headers.get("X-Chat-Unlock-Token")
        if not _verify_unlock_token(tok, user["username"], chat_id):
            raise HTTPException(status_code=403, detail="Unlock this private chat first to export it.")

    title = chat.get("title") or "NEURON Chat"
    slug = _safe_slug(title, "neuron_chat")
    if fmt == "pdf":
        sections = []
        for m in chat.get("messages") or []:
            who = "You" if m.get("role") == "user" else "NEURON"
            sections.append({"heading": who, "paragraphs": [str(m.get("content") or "")]})
        out_path = GENERATED_DIR / f"export_{uuid.uuid4().hex[:8]}_{slug}.pdf"
        create_pdf_file({"title": title, "subtitle": "Exported from NEURON", "sections": sections}, out_path)
        return FileResponse(out_path, media_type="application/pdf", filename=f"{slug}.pdf")

    lines = [f"# {title}", "", "*Exported from NEURON*", ""]
    for m in chat.get("messages") or []:
        who = "You" if m.get("role") == "user" else "NEURON"
        lines.append(f"## {who}")
        lines.append(str(m.get("content") or ""))
        lines.append("")
    md_bytes = "\n".join(lines).encode("utf-8")
    return Response(
        content=md_bytes,
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{slug}.md"'},
    )


@app.delete("/api/chats/{chat_id}")
def api_delete_chat(
    chat_id: str,
    request: Request,
    user: Dict[str, Any] = Depends(require_user),
) -> Dict[str, Any]:
    is_locked = db_is_chat_locked(user["username"], chat_id)
    if is_locked:
        tok = request.headers.get("X-Chat-Unlock-Token")
        if not _verify_unlock_token(tok, user["username"], chat_id):
            raise HTTPException(status_code=403, detail="Unlock this private chat first to delete it.")
    deleted = db_delete_chat(user["username"], chat_id, is_admin=(user.get("role") == "admin"))
    if not deleted:
        raise HTTPException(status_code=404, detail="Chat not found.")
    _revoke_chat_unlock(user["username"], chat_id)
    return {"deleted": chat_id}


@app.patch("/api/admin/users/{username}")
def api_admin_update_user(
    username: str,
    payload: AdminUserUpdateRequest,
    admin: Dict[str, Any] = Depends(require_admin),
) -> Dict[str, Any]:
    try:
        updated = admin_update_user(
            actor_username=admin["username"],
            target_username=username,
            role=payload.role,
            disabled=payload.disabled,
            new_password=payload.new_password,
            daily_limit=payload.daily_limit,
        )
        return {"user": updated}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.delete("/api/admin/users/{username}")
def api_admin_delete_user(
    username: str,
    admin: Dict[str, Any] = Depends(require_admin),
) -> Dict[str, Any]:
    try:
        admin_delete_user(admin["username"], username)
        return {"deleted": username}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.get("/api/status")
def api_status(user: Dict[str, Any] = Depends(require_user)) -> Dict[str, Any]:
    return _user_safe_status(user)


@app.post("/api/settings")
def api_update_settings(
    payload: SettingsRequest,
    admin: Dict[str, Any] = Depends(require_admin),
) -> Dict[str, Any]:
    updates = {k: v for k, v in payload.model_dump().items() if v is not None}
    return update_settings(updates)


@app.get("/api/languages")
def api_languages() -> Dict[str, Any]:
    return {
        "languages": [{"code": code, "label": label} for code, label in INDIAN_LANGUAGES.items()]
    }


@app.get("/api/voices")
def api_voices() -> Dict[str, Any]:
    return {
        "sarvam_speakers": [
            {"id": sid, "label": label} for sid, label in SARVAM_FEMALE_SPEAKERS.items()
        ],
        "edge_voices": [
            {"code": code, "voice_id": vid, "label": label}
            for code, (vid, label) in INDIAN_FEMALE_VOICES.items()
        ],
    }


@app.post("/api/tts")
async def api_tts(payload: TTSRequest, user: Dict[str, Any] = Depends(require_user)) -> Response:
    lang = payload.language if payload.language in INDIAN_LANGUAGES else "en"
    audio_bytes, media_type, engine = await synthesize_speech_bytes(payload.text, lang)
    if not audio_bytes:
        raise HTTPException(status_code=500, detail="Could not synthesize speech audio.")
    return Response(
        content=audio_bytes,
        media_type=media_type,
        headers={"Cache-Control": "no-store", "X-Neuron-Voice": engine},
    )


@app.post("/api/stt")
async def api_stt(
    audio: UploadFile = File(...),
    language: str = "hinglish",
    user: Dict[str, Any] = Depends(require_user),
) -> Dict[str, Any]:
    raw = await audio.read()
    if not raw:
        raise HTTPException(status_code=400, detail="Empty audio upload.")
    if len(raw) > 5 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Audio clip too large (max 5 MB).")
    lang = language if language in INDIAN_LANGUAGES else "hinglish"
    mime = (audio.content_type or "audio/wav").split(";")[0].strip()
    try:
        text = transcribe_audio_bytes(
            raw,
            mime_type=mime,
            language=lang,
            api_key_override=db_get_user_gemini_key(user["username"]),
        )
        return {"text": text}
    except ProviderError as e:
        raise HTTPException(status_code=502, detail=str(e))


@app.get("/api/memory")
def api_get_memory(user: Dict[str, Any] = Depends(require_user)) -> Dict[str, Any]:
    return _load_memory(user["username"], is_admin=(user.get("role") == "admin"))


@app.post("/api/memory")
def api_save_memory(payload: MemoryRequest, user: Dict[str, Any] = Depends(require_user)) -> Dict[str, Any]:
    is_admin = user.get("role") == "admin"
    return _save_memory(
        {"creator": payload.creator if is_admin else None, "items": payload.items},
        username=user["username"],
        is_admin=is_admin,
    )


@app.get("/api/models")
def api_list_models(provider: str = "gemini", user: Dict[str, Any] = Depends(require_user)) -> Dict[str, Any]:
    try:
        return list_models(provider)
    except ProviderError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.get("/api/files")
def api_list_files(user: Dict[str, Any] = Depends(require_user)) -> Dict[str, Any]:
    items = db_list_files(owner=user["username"], is_admin=(user.get("role") == "admin"))
    return {"files": [_public_file_meta(x) for x in items]}


@app.post("/api/upload")
async def api_upload_file(file: UploadFile = File(...), user: Dict[str, Any] = Depends(require_user)) -> Dict[str, Any]:
    original_name = _safe_filename(file.filename or "upload")
    ext = Path(original_name).suffix.lower()
    if ext not in SUPPORTED_EXTENSIONS:
        supported = ", ".join(sorted(SUPPORTED_EXTENSIONS))
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file type '{ext}'. Supported types: {supported}",
        )

    content = await file.read()
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=400, detail="File exceeds 25 MB limit.")
    if not content:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")

    file_id = uuid.uuid4().hex[:12]
    stored_path = UPLOADS_DIR / f"{file_id}{ext}"
    stored_path.write_bytes(content)

    try:
        parsed = parse_file(stored_path, original_name)
    except Exception as e:
        stored_path.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail=f"Could not read '{original_name}': {e}")

    entry: Dict[str, Any] = {
        "id": file_id,
        "owner": user["username"],
        "original_name": original_name,
        "stored_path": str(stored_path),
        "size_bytes": len(content),
        "uploaded_at": int(time.time()),
        **parsed,
    }

    db_insert_file(entry)
    # Persist encrypted file bytes in DB (<= 8 MB) so photos/PDFs survive Render redeploys & restarts forever!
    db_save_file_blob(file_id, content)
    log_event(user["username"], "upload_file", original_name)
    return {"file": _public_file_meta(entry), "preview": entry.get("preview", "")}


@app.get("/api/files/{file_id}/preview")
def api_preview_file(file_id: str, user: Dict[str, Any] = Depends(require_user)) -> Dict[str, Any]:
    entry = db_get_file(file_id)
    if not entry or not _can_access_entry(entry, user):
        raise HTTPException(status_code=404, detail="File not found.")
    return {
        "file": _public_file_meta(entry),
        "preview": entry.get("preview", ""),
    }


def _hydrate_file_if_missing(entry: Dict[str, Any]) -> Path:
    p = Path(entry["stored_path"])
    if p.exists():
        return p
    blob = db_get_file_blob(entry["id"])
    if blob:
        try:
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(blob)
        except Exception:
            pass
    return p


@app.get("/api/files/{file_id}/raw")
def api_raw_image(file_id: str, user: Dict[str, Any] = Depends(require_user)) -> FileResponse:
    entry = db_get_file(file_id)
    if not entry or not _can_access_entry(entry, user) or entry.get("kind") != "image":
        raise HTTPException(status_code=404, detail="Image not found.")
    p = _hydrate_file_if_missing(entry)
    if not p.exists():
        raise HTTPException(status_code=404, detail="Image file missing on disk.")
    return FileResponse(p, media_type=entry.get("mime_type", "image/png"), headers={"Cache-Control": "private, max-age=86400"})


@app.delete("/api/files/{file_id}")
def api_delete_file(file_id: str, user: Dict[str, Any] = Depends(require_user)) -> Dict[str, Any]:
    entry = db_get_file(file_id)
    if not entry or not _can_access_entry(entry, user):
        raise HTTPException(status_code=404, detail="File not found.")
    db_delete_file(file_id)
    Path(entry["stored_path"]).unlink(missing_ok=True)
    log_event(user["username"], "delete_file", entry["original_name"])
    return {"deleted": file_id}


@app.post("/api/chat")
def api_chat(payload: ChatRequest, user: Dict[str, Any] = Depends(require_user)) -> Dict[str, Any]:
    t0 = time.perf_counter()

    attached_files: List[Dict[str, Any]] = []
    for fid in payload.file_ids:
        entry = db_get_file(fid)
        if entry and _can_access_entry(entry, user):
            attached_files.append(entry)

    doc_context, sources = select_relevant_context(attached_files, payload.message)
    for f in attached_files:
        if f.get("kind") == "image":
            sources.append(f"{f['original_name']} · Image")
        elif f.get("kind") == "pdf" and f.get("is_scanned") and payload.provider == "gemini":
            sources.append(f"{f['original_name']} · Scanned PDF Vision")

    web_context = ""
    web_sources: List[Dict[str, str]] = []
    if not should_skip_web_search(payload.message, has_files=bool(attached_files)):
        web_context, web_sources = smart_live_search(payload.message)

    lang = payload.language if payload.language in INDIAN_LANGUAGES else "en"
    vibe = payload.personality if payload.personality in {"friendly", "romantic", "professional", "concise"} else "friendly"
    cmode = payload.custom_mode if payload.custom_mode in CUSTOM_MODES else "general"
    mem_text = _memory_prompt_text(user)
    try:
        result = generate_reply(
            provider=payload.provider,
            model=payload.model,
            message=payload.message,
            history=[m.model_dump() for m in payload.history],
            doc_context=doc_context,
            attached_files=attached_files,
            speed_mode=payload.speed_mode,
            web_search=payload.web_search,
            web_context=web_context,
            language=lang,
            personality=vibe,
            custom_mode=cmode,
            memory_text=mem_text,
            api_key_override=db_get_user_gemini_key(user["username"]),
        )
    except ProviderError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Unexpected error: {e}")

    merged_web = web_sources or result.get("web_sources", [])
    elapsed_ms = int((time.perf_counter() - t0) * 1000)
    return {
        "reply": result["reply"],
        "provider": result["provider"],
        "model": result["model"],
        "sources": list(dict.fromkeys(sources)),
        "web_sources": merged_web[:6],
        "elapsed_ms": elapsed_ms,
    }


@app.get("/api/generated")
def api_list_generated(user: Dict[str, Any] = Depends(require_user)) -> Dict[str, Any]:
    items = db_list_generated(owner=user["username"], is_admin=(user.get("role") == "admin"))
    return {"files": [{k: v for k, v in x.items() if k != "stored_path"} for x in items]}


@app.post("/api/generate")
def api_generate(payload: GenerateRequest, user: Dict[str, Any] = Depends(require_user)) -> Dict[str, Any]:
    t0 = time.perf_counter()
    attached_files = []
    for fid in payload.file_ids:
        entry = db_get_file(fid)
        if entry and _can_access_entry(entry, user):
            attached_files.append(entry)
    try:
        result = _run_generation(
            kind=payload.kind,
            prompt=payload.prompt,
            provider=payload.provider,
            model=payload.model,
            language=payload.language,
            attached_files=attached_files,
            owner=user["username"],
        )
    except ProviderError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Generation failed: {e}")
    result["elapsed_ms"] = int((time.perf_counter() - t0) * 1000)
    return result


@app.get("/api/generated/{gen_id}/download")
def api_download_generated(gen_id: str, user: Dict[str, Any] = Depends(require_user)) -> FileResponse:
    entry = db_get_generated(gen_id)
    if not entry or not _can_access_entry(entry, user):
        raise HTTPException(status_code=404, detail="Generated file not found.")
    p = Path(entry["stored_path"])
    if not p.exists():
        raise HTTPException(status_code=404, detail="File missing on disk.")
    return FileResponse(p, media_type=entry["mime_type"], filename=entry["filename"])


@app.get("/api/generated/{gen_id}/view")
def api_view_generated(gen_id: str, user: Dict[str, Any] = Depends(require_user)) -> FileResponse:
    entry = db_get_generated(gen_id)
    if not entry or not _can_access_entry(entry, user):
        raise HTTPException(status_code=404, detail="Generated file not found.")
    p = Path(entry["stored_path"])
    if not p.exists():
        raise HTTPException(status_code=404, detail="File missing on disk.")
    return FileResponse(p, media_type=entry["mime_type"])


@app.delete("/api/generated/{gen_id}")
def api_delete_generated(gen_id: str, user: Dict[str, Any] = Depends(require_user)) -> Dict[str, Any]:
    entry = db_get_generated(gen_id)
    if not entry or not _can_access_entry(entry, user):
        raise HTTPException(status_code=404, detail="Generated file not found.")
    db_delete_generated(gen_id)
    Path(entry["stored_path"]).unlink(missing_ok=True)
    log_event(user["username"], "delete_generated", entry["filename"])
    return {"deleted": gen_id}


@app.post("/api/chat/stream")
def api_chat_stream(payload: ChatRequest, request: Request) -> StreamingResponse:
    safety_status, safety_reply = check_safety(payload.message)
    if safety_status != "ok" and safety_reply:
        def safe_event():
            yield json.dumps({"type": "start"}) + "\n"
            yield json.dumps({"type": "chunk", "text": safety_reply}, ensure_ascii=False) + "\n"
            yield json.dumps(
                {"type": "done", "provider": "neuron", "model": "safety", "sources": [], "web_sources": [], "ttft_ms": 5, "elapsed_ms": 5},
                ensure_ascii=False,
            ) + "\n"
        return StreamingResponse(
            safe_event(),
            media_type="application/x-ndjson",
            headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"},
        )

    user = get_session_user(request.cookies.get(SESSION_COOKIE_NAME))
    is_guest = user is None
    guest_raw_id = ""
    guest_remaining: Optional[int] = None
    set_new_guest_cookie = False

    if is_guest:
        if payload.file_ids or payload.create_kind:
            raise HTTPException(
                status_code=401,
                detail="Log in or sign up to upload files or create images & documents.",
            )
        guest_raw_id = (request.cookies.get(GUEST_COOKIE_NAME) or "").strip()
        if not guest_raw_id:
            guest_raw_id = secrets.token_urlsafe(24)
            set_new_guest_cookie = True
        allowed, used, _ = db_consume_guest_message(
            _hash_id(f"g:{guest_raw_id}"),
            _client_ip_hash(request),
            max_per_guest=GUEST_MSG_LIMIT,
            max_per_ip_day=GUEST_IP_DAILY_LIMIT,
        )
        if not allowed:
            raise HTTPException(
                status_code=401,
                detail="You've used your 4 free messages. Log in or sign up to keep chatting — it's free!",
            )
        guest_remaining = max(0, GUEST_MSG_LIMIT - used)
    else:
        _check_user_quota(user)
        # Never count Admin against daily limits
        if user.get("role") != "admin":
            db_record_usage(user["username"], "chat")

    attached_files: List[Dict[str, Any]] = []
    if not is_guest:
        seen_fids: set[str] = set()
        for fid in payload.file_ids:
            if fid in seen_fids:
                continue
            entry = db_get_file(fid)
            if entry and _can_access_entry(entry, user):
                seen_fids.add(fid)
                attached_files.append(entry)
        for fid in payload.context_file_ids[:3]:
            if fid in seen_fids:
                continue
            entry = db_get_file(fid)
            if entry and _can_access_entry(entry, user):
                seen_fids.add(fid)
                attached_files.append({**entry, "_is_context": True})

    # Smart Auto-Memory & Natural Reminders (signed-in users only)
    saved_mem_note = ""
    if not is_guest:
        auto_mem_fact = extract_auto_memory(payload.message)
        if auto_mem_fact and db_add_memory(user["username"], auto_mem_fact):
            saved_mem_note = auto_mem_fact
            log_event(user["username"], "auto_memory", auto_mem_fact[:80])

        reminder_info = extract_reminder_intent(payload.message)
        if reminder_info:
            r_text, r_due = reminder_info
            rem = db_add_reminder(user["username"], r_text, r_due)
            due_str = time.strftime("%I:%M %p, %d %b", time.localtime(r_due))

            def rem_event():
                reply = f"⏰ Got it! I’ve set a reminder for **{due_str}**:\n\n> **{r_text}**\n\nI’ll notify you right here inside NEURON when it’s time! 😊"
                yield json.dumps({"type": "reminder", "reminder": rem}, ensure_ascii=False) + "\n"
                yield json.dumps({"type": "chunk", "text": reply}, ensure_ascii=False) + "\n"
                yield json.dumps({"type": "done", "provider": "neuron", "model": "reminders", "sources": [], "web_sources": [], "ttft_ms": 5, "elapsed_ms": 5}, ensure_ascii=False) + "\n"

            return StreamingResponse(rem_event(), media_type="application/x-ndjson", headers={"Cache-Control": "no-cache"})

    create_kind = None if is_guest else (
        payload.create_kind if payload.create_kind in (set(KIND_META) | {"chart"}) else (
            "chart" if detect_chart_intent(payload.message) else detect_creation_intent(payload.message)
        )
    )
    if create_kind:
        def gen_event():
            t0 = time.perf_counter()
            try:
                result = _run_generation(
                    kind=create_kind,
                    prompt=payload.message,
                    provider=payload.provider,
                    model=payload.model,
                    language=payload.language,
                    attached_files=attached_files,
                    owner=user["username"],
                    history=[m.model_dump() for m in payload.history[-10:]],
                )
                elapsed_ms = int((time.perf_counter() - t0) * 1000)
                yield json.dumps({"type": "generated", "file": result["file"]}, ensure_ascii=False) + "\n"
                yield json.dumps({"type": "chunk", "text": result["reply"]}, ensure_ascii=False) + "\n"
                yield json.dumps(
                    {
                        "type": "done",
                        "provider": result["provider"],
                        "model": result["model"],
                        "sources": [],
                        "web_sources": [],
                        "ttft_ms": elapsed_ms,
                        "elapsed_ms": elapsed_ms,
                    },
                    ensure_ascii=False,
                ) + "\n"
            except Exception as e:
                yield json.dumps({"type": "error", "detail": str(e)}, ensure_ascii=False) + "\n"

        return StreamingResponse(
            gen_event(),
            media_type="application/x-ndjson",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    doc_context, sources = select_relevant_context(attached_files, payload.message)
    for f in attached_files:
        if f.get("kind") == "image":
            sources.append(f"{f['original_name']} · Image")
        elif f.get("kind") == "pdf" and f.get("is_scanned") and payload.provider == "gemini":
            sources.append(f"{f['original_name']} · Scanned PDF Vision")
    deduped_sources = list(dict.fromkeys(sources))

    def event_gen():
        # Flush an immediate tiny frame so reverse proxies (Render/nginx) don't buffer the stream
        yield json.dumps({"type": "start"}) + "\n"
        t0 = time.perf_counter()
        ttft_ms: Optional[int] = None
        used_model = payload.model or "auto"
        used_provider = payload.provider
        web_sources: List[Dict[str, str]] = []
        web_context = ""

        # URL & YouTube Summarizer (signed-in users only for SSRF/quota control)
        pasted_urls = [] if is_guest else extract_urls(payload.message, limit=2)
        if pasted_urls:
            url_ctx, url_sources = fetch_url_context(pasted_urls)
            if url_ctx:
                web_context = (web_context + "\n\n" + url_ctx).strip()
                web_sources.extend(url_sources)

        if not pasted_urls and not should_skip_web_search(payload.message, has_files=bool(attached_files)):
            t_ctx, t_sources = smart_live_search(payload.message, max_results=4 if is_guest else 6)
            if t_ctx:
                web_context = (web_context + "\n\n" + t_ctx).strip()
                web_sources.extend(t_sources)

        if saved_mem_note:
            yield json.dumps({"type": "auto_memory", "fact": saved_mem_note}, ensure_ascii=False) + "\n"

        lang = payload.language if payload.language in INDIAN_LANGUAGES else "en"
        vibe = payload.personality if payload.personality in {"friendly", "romantic", "professional", "concise"} else "friendly"
        cmode = payload.custom_mode if payload.custom_mode in CUSTOM_MODES else "general"
        mem_text = "" if is_guest else _memory_prompt_text(user)
        if not is_guest:
            u_name = (user.get("display_name") or "").strip()
            if u_name and u_name.lower() not in {"user", "google user", "github user", "facebook user", "x user"}:
                first_name = u_name.split()[0]
                name_prompt = (
                    f"The signed-in user's name is {u_name} (first name: {first_name}). "
                    f"Greet them warmly by their first name when starting a conversation or when they say hi/hello, "
                    f"and address them naturally by name when helpful without overusing it."
                )
                mem_text = f"{name_prompt}\n\n{mem_text}".strip()
        if payload.voice_call:
            call_rule = (
                "LIVE PHONE CALL MODE (CRITICAL): The user is talking to you out loud on a live voice call right now. "
                "Answer naturally like a warm, real friend on a phone call — keep your reply SHORT (1 to 4 crisp spoken sentences), "
                "conversational, easy to listen to, with NO markdown tables, NO long bullet lists, NO emojis, NO raw URLs, "
                "and NO code blocks unless the user specifically asks for them."
            )
            mem_text = f"{call_rule}\n\n{mem_text}".strip()
        history_slice = [m.model_dump() for m in (payload.history[-6:] if is_guest else payload.history)]
        try:
            for ev in stream_reply(
                provider=payload.provider,
                model=payload.model,
                message=payload.message,
                history=history_slice,
                doc_context=doc_context,
                attached_files=attached_files,
                speed_mode=payload.speed_mode,
                web_search=(False if is_guest else (payload.web_search or (not web_context and not should_skip_web_search(payload.message, has_files=bool(attached_files))))),
                web_context=web_context,
                language=lang,
                personality=vibe,
                custom_mode=cmode,
                memory_text=mem_text,
                api_key_override="" if is_guest else db_get_user_gemini_key(user["username"]),
            ):
                if ev.get("model"):
                    used_model = ev["model"]
                if ev.get("provider"):
                    used_provider = ev["provider"]
                if ev.get("type") == "web_sources":
                    web_sources.extend(ev.get("web_sources") or [])
                    continue
                if ttft_ms is None:
                    ttft_ms = int((time.perf_counter() - t0) * 1000)
                yield json.dumps({"type": "chunk", "text": ev.get("text", "")}, ensure_ascii=False) + "\n"

            elapsed_ms = int((time.perf_counter() - t0) * 1000)
            done_payload: Dict[str, Any] = {
                "type": "done",
                "provider": used_provider,
                "model": used_model,
                "sources": deduped_sources,
                "web_sources": web_sources[:6],
                "ttft_ms": ttft_ms or elapsed_ms,
                "elapsed_ms": elapsed_ms,
            }
            if is_guest:
                done_payload["guest_remaining"] = guest_remaining
            yield json.dumps(done_payload, ensure_ascii=False) + "\n"
        except ProviderError as e:
            yield json.dumps({"type": "error", "detail": str(e)}, ensure_ascii=False) + "\n"
        except Exception as e:
            yield json.dumps({"type": "error", "detail": f"Unexpected error: {e}"}, ensure_ascii=False) + "\n"

    stream_resp = StreamingResponse(
        event_gen(),
        media_type="application/x-ndjson",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "X-Accel-Buffering": "no",
            "Content-Encoding": "identity",
            "Connection": "keep-alive",
        },
    )
    if set_new_guest_cookie and guest_raw_id:
        _set_guest_cookie(stream_resp, guest_raw_id)
    return stream_resp


# ---------------------------------------------------------------------------
# Personal Space API (Login + Password Gate Required · Text-Only · Unlimited)
# ---------------------------------------------------------------------------
_PS_UNLOCK_TOKENS: Dict[str, tuple[str, float]] = {}  # token -> (username, expires_at)
_PS_UNLOCK_TTL = 2 * 3600


def _issue_ps_token(username: str) -> str:
    now = time.time()
    for k in [k for k, (_, exp) in _PS_UNLOCK_TOKENS.items() if exp < now]:
        _PS_UNLOCK_TOKENS.pop(k, None)
    tok = secrets.token_urlsafe(24)
    _PS_UNLOCK_TOKENS[tok] = (username, now + _PS_UNLOCK_TTL)
    return tok


def _require_ps_unlocked(request: Request, user: Dict[str, Any] = Depends(require_user)) -> Dict[str, Any]:
    tok = (request.headers.get("x-personal-token") or "").strip()
    rec = _PS_UNLOCK_TOKENS.get(tok)
    if not rec or rec[0] != user["username"] or rec[1] < time.time():
        raise HTTPException(status_code=403, detail="Personal Space is locked. Please enter your password.")
    return user


class PersonalUnlockRequest(BaseModel):
    pin: str = Field(..., min_length=4, max_length=32)


@app.post("/api/personal/unlock")
def api_personal_unlock(payload: PersonalUnlockRequest, user: Dict[str, Any] = Depends(require_user)) -> Dict[str, Any]:
    if not has_chat_lock_pin(user["username"]):
        # First time setup: securely set password and unlock right away
        try:
            set_chat_lock_pin(user["username"], payload.pin)
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))
        return {"ok": True, "token": _issue_ps_token(user["username"]), "pin_set": True}
    if not verify_chat_lock_pin(user["username"], payload.pin):
        log_event(user["username"], "personal_unlock_failed", "wrong password")
        raise HTTPException(status_code=403, detail="Incorrect password. Please try again.")
    log_event(user["username"], "personal_unlock", "success")
    return {"ok": True, "token": _issue_ps_token(user["username"]), "pin_set": True}


@app.post("/api/personal/lock")
def api_personal_lock(request: Request) -> Dict[str, Any]:
    tok = (request.headers.get("x-personal-token") or "").strip()
    _PS_UNLOCK_TOKENS.pop(tok, None)
    return {"ok": True}


@app.get("/api/personal/characters")
def api_personal_list_chars(user: Dict[str, Any] = Depends(_require_ps_unlocked)) -> Dict[str, Any]:
    return {"characters": ensure_preset_characters(user["username"])}


@app.post("/api/personal/characters")
def api_personal_create_char(payload: PersonalCharRequest, user: Dict[str, Any] = Depends(_require_ps_unlocked)) -> Dict[str, Any]:
    combined = f"{payload.name} {payload.relation} {payload.tone} {payload.backstory}"
    status, msg = check_safety(combined)
    if status in {"sexual", "abusive"}:
        raise HTTPException(status_code=400, detail=msg or "Please keep character details respectful and safe.")
    lang = (payload.language or "hinglish").strip().lower()
    if lang not in INDIAN_LANGUAGES:
        lang = "hinglish"
    char = db_create_personal_char(
        char_id=f"pc_{uuid.uuid4().hex[:10]}",
        owner=user["username"],
        name=payload.name.strip(),
        gender=(payload.gender or "").strip(),
        relation=(payload.relation or "Friend").strip(),
        tone=(payload.tone or "Warm, supportive").strip(),
        language=lang,
        backstory=(payload.backstory or "").strip(),
        is_preset=False,
    )
    char["message_count"] = 0
    char["last_message"] = ""
    char["last_message_at"] = 0
    return {"character": char}


@app.delete("/api/personal/characters/{char_id}")
def api_personal_delete_char(char_id: str, user: Dict[str, Any] = Depends(_require_ps_unlocked)) -> Dict[str, Any]:
    if not db_delete_personal_char(char_id, user["username"]):
        raise HTTPException(status_code=404, detail="Character not found.")
    return {"ok": True}


@app.get("/api/personal/messages/{char_id}")
def api_personal_list_msgs(char_id: str, user: Dict[str, Any] = Depends(_require_ps_unlocked)) -> Dict[str, Any]:
    char = db_get_personal_char(char_id, user["username"])
    if not char:
        raise HTTPException(status_code=404, detail="Character not found.")
    return {"character": char, "messages": db_list_personal_msgs(char_id, user["username"], limit=200)}


@app.delete("/api/personal/messages/{char_id}")
def api_personal_clear_msgs(char_id: str, user: Dict[str, Any] = Depends(_require_ps_unlocked)) -> Dict[str, Any]:
    char = db_get_personal_char(char_id, user["username"])
    if not char:
        raise HTTPException(status_code=404, detail="Character not found.")
    db_clear_personal_msgs(char_id, user["username"])
    return {"ok": True}


@app.post("/api/personal/chat")
def api_personal_chat(payload: PersonalChatRequest, user: Dict[str, Any] = Depends(_require_ps_unlocked)) -> Dict[str, Any]:
    char = db_get_personal_char(payload.character_id, user["username"])
    if not char:
        raise HTTPException(status_code=404, detail="Character not found.")

    text = payload.message.strip()
    if not text:
        raise HTTPException(status_code=400, detail="Message cannot be empty.")

    user_msg = db_add_personal_msg(f"pm_{uuid.uuid4().hex[:10]}", char["id"], user["username"], "user", [text])

    safety_status, safety_reply = check_safety(text)
    if safety_status != "ok" and safety_reply:
        safe_bubbles = [b.strip() for b in safety_reply.split("\n\n") if b.strip()][:3]
        ai_msg = db_add_personal_msg(f"pm_{uuid.uuid4().hex[:10]}", char["id"], user["username"], "assistant", safe_bubbles)
        return {"user_message": user_msg, "assistant_message": ai_msg, "provider": "neuron", "model": "safety"}

    all_msgs = db_list_personal_msgs(char["id"], user["username"], limit=120)
    # Exclude the user message we just saved so generate_personal_reply appends it cleanly as the final turn
    prior_msgs = [m for m in all_msgs if m["id"] != user_msg["id"]]
    try:
        res = generate_personal_reply(
            char=char,
            owner=user["username"],
            user_name=user.get("display_name") or "",
            all_messages=prior_msgs,
            user_msg=text,
        )
    except Exception as e:
        raise HTTPException(status_code=503, detail=str(e))

    ai_msg = db_add_personal_msg(f"pm_{uuid.uuid4().hex[:10]}", char["id"], user["username"], "assistant", res["bubbles"])
    return {
        "user_message": user_msg,
        "assistant_message": ai_msg,
        "provider": res["provider"],
        "model": res["model"],
    }
