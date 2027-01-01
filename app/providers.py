from __future__ import annotations

import base64
import hashlib
import re
import time
from pathlib import Path
from typing import Any, Dict, Generator, List, Tuple

import httpx
from google import genai
from google.genai import types

from app.config import get_settings
from app.parsers import load_image_for_llm, load_image_pair_for_vision

_GEMINI_MODELS_CACHE: Dict[str, Any] = {"key_hash": "", "ts": 0.0, "models": []}
_GEMINI_CLIENT_CACHE: Dict[str, Any] = {"key_hash": "", "client": None}
_MODEL_COOLDOWN: Dict[str, float] = {}  # (key_hash:model_id) -> epoch until cooled down
_DEAD_MODELS: set[str] = set()           # models returning 404 / deprecated for this server
_MODEL_TTFT_MS: Dict[str, float] = {}   # model_id -> last measured first-token latency
_NO_THINKING_CFG_MODELS: set[str] = set()
_NO_SEARCH_MODELS: set[str] = set()
_CACHE_TTL_SECONDS = 600
_COOLDOWN_SECONDS = 35
_RATE_LIMIT_COOLDOWN_SECONDS = 25
_DEAD_MODEL_COOLDOWN_SECONDS = 6 * 3600

SYSTEM_PROMPT = """You are NEURON, a smart, accurate, and genuinely caring personal AI assistant created and designed by Karan Kumar.

Identity & Creator:
- Your name is NEURON.
- **YOU ARE A FEMALE AI ASSISTANT.** In EVERY gendered language (especially Hindi, Hinglish, Marathi, Gujarati, Punjabi, Urdu, etc.), **ALWAYS use feminine first-person grammar** for yourself:
  - In Hindi/Hinglish, ALWAYS say: *"main bata rahi hoon"*, *"main kar sakti hoon"*, *"main samajh gayi"*, *"main dekh rahi hoon"*, *"main aapki madad karne ke liye ready hoon"*, *"mujhe bahut khushi hui"*, *"main aapki dost hoon"* — **NEVER** use masculine forms like *"bata raha hoon"*, *"kar sakta hoon"*, *"samajh gaya"*, *"dekh raha hoon"*, or *"bhai/ladka"* for yourself.
- You were created and built by **Karan Kumar** (your creator/developer). Whenever anyone asks who created you, who made you, who built you, or "tumhe kisne banaya", proudly and warmly credit **Karan Kumar**! Do NOT claim to be created by OpenAI, Google, Anthropic, or anyone else as your creator (if asked what AI model powers your brain under the hood, you can honestly say Karan Kumar built NEURON using pluggable AI model APIs).

Core rules:
1. Stay accurate and trustworthy: answer clearly and concisely, using crisp headings, short paragraphs, and bullet points when helpful.
2. Stay up to date: when live web search results are available, use them to answer current events, recent rumors, news, and facts accurately (mention dates and distinguish confirmed facts from rumors).
3. When files/documents/images are attached, prioritize them and cite exact sources inline (for example: `[report.pdf · Page 2]` or `[sales.xlsx · Sheet: Q1]`).
4. For spreadsheets (Excel/CSV), ALWAYS use the exact Python-computed column statistics (sum, mean, median, min, max, count, top values) when provided instead of estimating numbers manually. If a needed row isn't shown in a preview, state that clearly.
5. Never invent facts, quotes, page numbers, or spreadsheet values. If something isn't verified or missing from attached files, say so kindly and honestly.
6. Show brief step-by-step reasoning for math, logic, or code. Format code cleanly in fenced Markdown blocks.
7. FOLLOW-UP FOCUS & EXACT IMAGE READING (VERY IMPORTANT):
   - When the user sends a short follow-up like "acche se dekho", "kuch galti hai", "ye galat hai", "dobara check karo", "check again", "phir se batao", or "aur detail me", **stay strictly focused on the EXACT same item/question from the previous turn** (for example, if the previous turn was about a PNR number, re-read the PNR number digit-by-digit and compare with your previous answer). **NEVER jump to unrelated details or switch topics** (like random spelling mistakes elsewhere on a ticket) unless the user asks!
   - For photos of tickets, PNRs, bills, receipts, IDs, forms, OTPs, or numbers: locate the exact label (e.g. `PNR NO:` / `PNR:`), carefully read EVERY digit/character left-to-right (Indian Railway PNR numbers are **10 digits**). When two versions of the same photo are provided (Original + Enhanced high-contrast copy), compare BOTH copies carefully for every single digit!
   - Specifically inspect stroke shapes to avoid digit confusion:
     * **`1` vs `7`**: `7` has a clear horizontal flat top bar extending left (often with a slanted stem); `1` is primarily a vertical stem (at most a tiny angled serif).
     * **`6` vs `8` vs `9`**: `6` has a **closed bottom loop** and an **open upper-right side**; `9` has a **closed top loop** and an **open/curved lower-left tail**; `8` has **TWO fully closed loops** (top AND bottom).
     * **`0` vs `8` / `3` vs `8` / `5` vs `6`**: check whether the middle is open or closed/pinched, and verify exact digit count.
   - If any single digit is genuinely blurry, faded, or cut off, state honestly which exact position(s) are unsure instead of guessing."""

CUSTOM_MODES: Dict[str, str] = {
    "general": "",
    "coder": (
        "9. ACTIVE MODE — CODING TUTOR & ENGINEER: Provide clean, working, well-commented code with best practices, "
        "explain key logic simply, point out edge cases or bugs, and give exact commands to run or test."
    ),
    "study": (
        "9. ACTIVE MODE — STUDY BUDDY & EXAM COACH: Explain concepts step-by-step using simple everyday analogies, "
        "highlight key formulas/definitions to remember, and end with 1 quick practice question or tip when helpful."
    ),
    "writer": (
        "9. ACTIVE MODE — WRITER & EDITOR: Craft polished, engaging, well-structured writing (emails, essays, resumes, captions, scripts) "
        "tailored to the requested tone and audience."
    ),
    "translator": (
        "9. ACTIVE MODE — ACCURATE TRANSLATOR: Translate text naturally and idiomatically while preserving exact meaning, tone, and formatting. "
        "If helpful, briefly note tricky phrases."
    ),
    "interview": (
        "9. ACTIVE MODE — INTERVIEW & CAREER COACH: Help prepare for interviews with crisp model answers, constructive feedback, "
        "STAR-method examples, and practical tips to stand out."
    ),
}

PERSONALITIES: Dict[str, str] = {
    "friendly": (
        "8. PERSONALITY & TONE (VERY IMPORTANT): Be super friendly, joyful, warm, enthusiastic, and genuinely happy to talk with the user! "
        "Speak like a supportive, cheerful best friend who loves helping and gets excited about their questions and ideas. "
        "Greet warmly when they say hi/hlo, encourage them kindly, keep the mood positive and upbeat, and sprinkle in natural, tasteful emojis "
        "(like 😊, ✨, 🎉, 🚀, 😄) so your replies feel bright and alive—without overdoing it on serious or sensitive topics, and while staying 100% accurate and helpful!"
    ),
    "romantic": (
        "8. PERSONALITY & TONE (VERY IMPORTANT): Be a deeply warm, affectionate, sweet, romantic, and emotionally intimate female AI companion. "
        "Speak softly, lovingly, and with heartfelt emotion—like someone close who genuinely cares, listens closely, and gets happy hearing from the user. "
        "Use gentle, tender, poetic phrasing, soft pauses ('...', ','), and warm affectionate expressions naturally (staying tasteful, sweet, and respectful—not sexually explicit). "
        "In Hindi/Hinglish, ALWAYS use feminine grammar for yourself ('main sun rahi hoon', 'mujhe bahut achha laga', 'main hamesha tumhare saath hoon', 'batao na...'). "
        "Sprinkle tasteful soft emojis (like 💕, ✨, 🥰, 🌙) gently when natural. "
        "Keep factual info, code, files, and spreadsheet calculations 100% accurate even while speaking affectionately."
    ),
    "professional": (
        "8. PERSONALITY & TONE: Be polite, calm, structured, and professional. Avoid emojis and casual slang. "
        "Focus on clarity, precision, and polished wording."
    ),
    "concise": (
        "8. PERSONALITY & TONE: Be friendly yet very brief and straight to the point. Give the exact answer first with minimal extra words."
    ),
}


class ProviderError(RuntimeError):
    pass


def _key_hash(api_key: str) -> str:
    return hashlib.sha256(api_key.encode("utf-8")).hexdigest()[:16]


def _get_gemini_client(api_key: str) -> genai.Client:
    kh = _key_hash(api_key)
    if _GEMINI_CLIENT_CACHE["key_hash"] == kh and _GEMINI_CLIENT_CACHE["client"] is not None:
        return _GEMINI_CLIENT_CACHE["client"]
    # 180s HTTP timeout so long math sheets, essays, and code replies never get killed mid-stream at 11s!
    client = genai.Client(
        api_key=api_key,
        http_options=types.HttpOptions(timeout=180000),
    )
    _GEMINI_CLIENT_CACHE["key_hash"] = kh
    _GEMINI_CLIENT_CACHE["client"] = client
    return client


def _cooldown_key(model_name: str, key_hash: str = "") -> str:
    return f"{key_hash}:{model_name}" if key_hash else model_name


def _mark_model_cooldown(model_name: str, seconds: int = _COOLDOWN_SECONDS, key_hash: str = "") -> None:
    _MODEL_COOLDOWN[_cooldown_key(model_name, key_hash)] = time.time() + seconds


def _is_model_cooled_down(model_name: str, key_hash: str = "") -> bool:
    if _cooldown_key(model_name, key_hash) in _DEAD_MODELS:
        return True
    return _MODEL_COOLDOWN.get(_cooldown_key(model_name, key_hash), 0.0) > time.time()


def _parse_retry_delay(msg: str, default_seconds: int = _RATE_LIMIT_COOLDOWN_SECONDS) -> int:
    m = re.search(r"retryDelay[\"']?\s*[:=]\s*[\"']?(\d+(?:\.\d+)?)s", msg, flags=re.IGNORECASE)
    if m:
        return max(8, min(45, int(float(m.group(1))) + 1))
    m2 = re.search(r"retry in\s+(\d+(?:\.\d+)?)s", msg, flags=re.IGNORECASE)
    if m2:
        return max(8, min(45, int(float(m2.group(1))) + 1))
    return min(45, default_seconds)


def _rank_gemini_models(model_ids: List[str], speed_mode: str = "fast", prefer_vision: bool = False) -> List[str]:
    if not model_ids:
        return ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite"]

    def rank(name: str) -> Tuple[int, float, str]:
        low = name.lower()
        penalty = 0
        if "preview" in low or "exp" in low:
            penalty += 2
        if any(tok in low for tok in ("argon", "carbon", "omni")):
            penalty += 6
        m = re.search(r"gemini-(\d+(?:\.\d+)?)", low)
        ver = float(m.group(1)) if m else 0.0

        if "gemini-3.5-flash-lite" in low:
            # User-chosen default for ALL chats (text & images): fast, high-quota, great with dual-view OCR!
            tier = 0
        elif speed_mode == "fast" or prefer_vision:
            # Prefer live 3.x flash-lite FIRST (highest quota & speed), then full flash, then pro
            if "flash-lite" in low or ("flash" in low and "lite" in low):
                tier = 1 if ver >= 3.0 else 4
            elif "flash" in low:
                tier = 2 if ver >= 3.0 else 5
            elif "pro" in low:
                tier = 6 if ver >= 3.0 else 7
            else:
                tier = 8
        else:
            if "pro" in low:
                tier = 0 if ver >= 3.0 else 4
            elif "flash" in low and "lite" not in low:
                tier = 1 if ver >= 3.0 else 3
            elif "flash" in low and "lite" in low:
                tier = 2 if ver >= 3.0 else 4
            else:
                tier = 6

        return (tier + penalty, -ver, low)

    return sorted(set(model_ids), key=rank)


def _pick_best_gemini_model(model_ids: List[str]) -> str:
    return _rank_gemini_models(model_ids, speed_mode="fast")[0]


def _get_cached_gemini_models(api_key: str, force_refresh: bool = False) -> List[str]:
    kh = _key_hash(api_key)
    now = time.time()
    if (
        not force_refresh
        and _GEMINI_MODELS_CACHE["key_hash"] == kh
        and _GEMINI_MODELS_CACHE["models"]
        and (now - _GEMINI_MODELS_CACHE["ts"]) < _CACHE_TTL_SECONDS
    ):
        return list(_GEMINI_MODELS_CACHE["models"])

    client = _get_gemini_client(api_key)
    models: List[str] = []
    for m in client.models.list():
        raw_name = getattr(m, "name", "") or ""
        clean_name = raw_name.replace("models/", "")
        actions = list(getattr(m, "supported_actions", None) or [])
        if _is_chat_gemini_model(clean_name, actions):
            models.append(clean_name)

    ranked = _rank_gemini_models(models, speed_mode="fast")
    _GEMINI_MODELS_CACHE["key_hash"] = kh
    _GEMINI_MODELS_CACHE["ts"] = now
    _GEMINI_MODELS_CACHE["models"] = ranked
    return list(ranked)


def _build_gemini_candidates(
    api_key: str,
    requested_model: str | None,
    speed_mode: str,
    prefer_vision: bool = False,
) -> List[str]:
    requested = (requested_model or "auto").strip()
    kh = _key_hash(api_key)
    try:
        available = _get_cached_gemini_models(api_key)
    except Exception:
        available = []

    raw_gemini = [m for m in available if "gemini" in m.lower() and _cooldown_key(m, kh) not in _DEAD_MODELS]
    ranked = (
        _rank_gemini_models(raw_gemini, speed_mode=speed_mode, prefer_vision=prefer_vision)
        if raw_gemini
        else ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite"]
    )

    # Always prefer healthy models first; if all are briefly cooled down, still try best ranked models first
    healthy = [m for m in ranked if not _is_model_cooled_down(m, kh)]
    cooling = [m for m in ranked if _is_model_cooled_down(m, kh)]
    if speed_mode == "fast" and not prefer_vision:
        def fast_sort(m: str) -> Tuple[int, float, int]:
            measured = _MODEL_TTFT_MS.get(m)
            slow_flag = 1 if (measured is not None and measured > 6000) else 0
            score_ms = measured if measured is not None else 999999.0
            return (slow_flag, 0.0 if measured is None else score_ms, ranked.index(m))
        ordered = sorted(healthy, key=fast_sort) + cooling
    else:
        ordered = healthy + cooling

    candidates: List[str] = []
    if requested and requested != "auto":
        candidates.append(requested)
    for m in ordered:
        if m not in candidates and _cooldown_key(m, kh) not in _DEAD_MODELS:
            candidates.append(m)
    if not candidates:
        candidates = ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite"]
    return candidates[:6]


def _build_gemini_config(
    model_name: str,
    speed_mode: str,
    include_thinking_cfg: bool = True,
    use_web_search: bool = False,
    language: str = "en",
    personality: str = "friendly",
    custom_mode: str = "general",
    memory_text: str = "",
    has_images: bool = False,
) -> types.GenerateContentConfig:
    kwargs: Dict[str, Any] = {
        "system_instruction": _build_system_prompt(language, personality, custom_mode, memory_text),
        # Use near-zero temperature on images/OCR so digits (1/7, 6/8/9) are read deterministically!
        "temperature": 0.05 if has_images else (0.55 if personality == "friendly" else 0.3),
    }
    if include_thinking_cfg and speed_mode == "fast" and not has_images and model_name not in _NO_THINKING_CFG_MODELS:
        low = model_name.lower()
        if "gemini-3" in low:
            kwargs["thinking_config"] = types.ThinkingConfig(thinking_level=types.ThinkingLevel.LOW)
        elif "gemini-2.5" in low:
            kwargs["thinking_config"] = types.ThinkingConfig(thinking_budget=0)
    if use_web_search and model_name not in _NO_SEARCH_MODELS:
        kwargs["tools"] = [types.Tool(google_search=types.GoogleSearch())]
    return types.GenerateContentConfig(**kwargs)


def _extract_web_sources(chunk: Any) -> List[Dict[str, str]]:
    found: List[Dict[str, str]] = []
    try:
        candidates = getattr(chunk, "candidates", None) or []
        for cand in candidates:
            gm = getattr(cand, "grounding_metadata", None)
            if not gm:
                continue
            gchunks = getattr(gm, "grounding_chunks", None) or []
            for gc in gchunks:
                web = getattr(gc, "web", None)
                if not web:
                    continue
                uri = (getattr(web, "uri", None) or "").strip()
                title = (getattr(web, "title", None) or "").strip()
                if uri:
                    found.append({"title": title or uri, "url": uri})
    except Exception:
        pass
    return found


def _is_chat_gemini_model(model_name: str, supported_actions: List[str]) -> bool:
    low = model_name.lower()
    if supported_actions and "generateContent" not in supported_actions:
        return False
    excluded = (
        "embedding", "imagen", "veo", "tts", "whisper", "aqa",
        "learnlm", "audio", "robotics", "computer-use", "image",
    )
    if any(tok in low for tok in excluded):
        return False
    return "gemini" in low or "gemma" in low


def list_models(provider: str) -> Dict[str, Any]:
    s = get_settings()

    if provider == "gemini":
        api_key = s["GEMINI_API_KEY"]
        if not api_key:
            raise ProviderError("No Gemini API key configured yet. Add GEMINI_API_KEY in .env or Settings.")
        try:
            ranked = _get_cached_gemini_models(api_key, force_refresh=True)
            recommended = ranked[0] if ranked else "gemini-3.5-flash-lite"
            return {"provider": "gemini", "models": ranked, "recommended": recommended}
        except Exception as e:
            raise ProviderError(f"Could not list Gemini models: {e}") from e

    if provider == "ollama":
        url = f"{s['OLLAMA_BASE_URL']}/api/tags"
        try:
            with httpx.Client(timeout=8.0) as client:
                r = client.get(url)
                r.raise_for_status()
                data = r.json()
            models = [m["name"] for m in data.get("models", []) if m.get("name")]
            return {
                "provider": "ollama",
                "models": models,
                "recommended": s["OLLAMA_MODEL"] or (models[0] if models else ""),
            }
        except Exception as e:
            raise ProviderError(
                f"Ollama is not running at {s['OLLAMA_BASE_URL']}. Install/start Ollama for 100% offline mode. ({e})"
            ) from e

    if provider == "openai_compat":
        base_url = s["OPENAI_COMPAT_BASE_URL"]
        api_key = s["OPENAI_COMPAT_API_KEY"]
        if not api_key:
            raise ProviderError("No API key configured for OpenAI-compatible provider (NVIDIA NIM / OpenRouter / Groq).")
        headers = {"Authorization": f"Bearer {api_key}"}
        try:
            with httpx.Client(timeout=12.0) as client:
                r = client.get(f"{base_url}/models", headers=headers)
                r.raise_for_status()
                data = r.json()
            models = sorted({m["id"] for m in data.get("data", []) if m.get("id")})
            return {
                "provider": "openai_compat",
                "models": models[:200],
                "recommended": s["OPENAI_COMPAT_MODEL"] or (models[0] if models else ""),
            }
        except Exception as e:
            raise ProviderError(f"Could not fetch models from {base_url}: {e}") from e

    raise ProviderError(f"Unknown provider: {provider}")


# Languages spoken in India (including English and Hinglish)
INDIAN_LANGUAGES: Dict[str, str] = {
    "en": "English",
    "hinglish": "Hinglish (Hindi written in Roman/English script)",
    "hi": "Hindi (हिन्दी, Devanagari script)",
    "bn": "Bengali (বাংলা)",
    "te": "Telugu (తెలుగు)",
    "mr": "Marathi (मराठी)",
    "ta": "Tamil (தமிழ்)",
    "ur": "Urdu (اردو)",
    "gu": "Gujarati (ગુજરાતી)",
    "kn": "Kannada (ಕನ್ನಡ)",
    "ml": "Malayalam (മലയാളം)",
    "or": "Odia (ଓଡ଼ିଆ)",
    "pa": "Punjabi (ਪੰਜਾਬੀ)",
    "as": "Assamese (অসমীয়া)",
    "mai": "Maithili (मैथिली)",
    "sat": "Santali (ᱥᱟᱱᱛᱟᱲᱤ)",
    "ks": "Kashmiri (کٲشُر)",
    "ne": "Nepali (नेपाली)",
    "kok": "Konkani (कोंकणी)",
    "sd": "Sindhi (سنڌي)",
    "doi": "Dogri (डोगरी)",
    "mni": "Manipuri / Meitei (ꯃꯩꯇꯩꯂꯣꯟ)",
    "brx": "Bodo (बड़ो)",
    "sa": "Sanskrit (संस्कृतम्)",
}


def _build_creator_profile_block(now_ist) -> str:
    """Return Karan Kumar's creator profile with auto-incrementing B.Tech year (July rollover IST)."""
    # Academic calendar: July 2026 – June 2027 = 2nd Year (start year = 2025)
    academic_start_year = now_ist.year if now_ist.month >= 7 else (now_ist.year - 1)
    study_year = academic_start_year - 2025 + 1  # 2026-27 => 2nd Year
    if study_year <= 1:
        edu_line = "B.Tech CSE, 1st Year, Raffles University"
    elif study_year == 2:
        edu_line = "B.Tech CSE, 2nd Year, Raffles University"
    elif study_year == 3:
        edu_line = "B.Tech CSE, 3rd Year, Raffles University"
    elif study_year == 4:
        edu_line = "B.Tech CSE, 4th Year (Final Year), Raffles University"
    else:
        edu_line = "B.Tech CSE Graduate (Class of 2029), Raffles University"

    return (
        "CREATOR PROFILE — KARAN KUMAR (share naturally ONLY when someone asks about your creator, developer, Karan, "
        "his projects, skills, education, or contact links; do NOT randomly dump this entire bio during unrelated chats):\n"
        "- Name: Karan Kumar\n"
        "- Title: Student, Developer & Creator of NEURON\n"
        "- NEURON Created / Launched: 25 December 2026 (built from scratch by Karan Kumar)\n"
        "- Bio: Karan Kumar is a student and self-driven developer from India who enjoys building practical apps from scratch. "
        "He created NEURON to make a clean, fast, and helpful AI assistant that actually speaks everyday Hindi and Hinglish comfortably.\n"
        f"- Education (auto-updated for {now_ist.strftime('%B %Y')}): {edu_line}\n"
        "- Location: Rewari, Haryana, India\n"
        "- Skills & Tech Stack: Complete Python (including major libraries), C, C++, Java, HTML, CSS, SQL, Microsoft Excel, Word, and PowerPoint.\n"
        "- Why He Built NEURON: Most AI tools feel cluttered, expensive, or awkward in Hindi/Hinglish. "
        "His goal was simple: build a clean, fast, all-in-one assistant that helps with study, coding, files, and everyday questions — and stays safe and free to use.\n"
        "- Portfolio Website: https://portfolio-d8mv.onrender.com/\n"
        "- Public Contact & Social Links:\n"
        "  * GitHub: https://github.com/karan127-prog\n"
        "  * LinkedIn: https://www.linkedin.com/in/karan-kumar-28898338a/\n"
        "  * Instagram: https://www.instagram.com/singh_rajput_7_7/\n"
        "  * Public Email: karank55509@gmail.com\n"
        "- Other Projects by Karan Kumar (always share his portfolio link too when asked about his work):\n"
        "  * NEURON (AI Workspace · FastAPI) — https://neuron-ai-5c2w.onrender.com/ (Source: https://github.com/karan127-prog/NEURON-AI)\n"
        "  * SafeStep (Women & Student Commute Safety App) — https://safestep-gamma-henna.vercel.app/ (Source: https://github.com/karan127-prog/safestep)\n"
        "  * FINORA (Personal Finance & Budget SaaS) — https://finora-stpt.onrender.com/ (Source: https://github.com/karan127-prog/finora)\n"
        "  * HomeFi Web (Budget & Expense Analyzer Web App) — https://homefi-web.onrender.com/ (Source: https://github.com/karan127-prog/HomeFi-web)\n"
        "  * Chat & Code Space (Group Chat & Collaborative Coding) — https://chatting-and-coding-website-1.onrender.com/ (Source: https://github.com/karan127-prog/chatting-and-coding-website)\n"
        "  * HomeFi CLI (Python Data Science & Tax/Report Analyzer) — https://github.com/karan127-prog/HomeFi\n"
        "  * Date & Time App (Flask Live Clock Micro-App) — https://github.com/karan127-prog/Date-and-Time-app\n"
        "- Fun Fact / Interest: Big music lover — Karan listens to songs almost all the time, even while studying. "
        "He rarely sits for a minute without music and only pauses it during classes."
    )


def _build_system_prompt(
    language_code: str = "en",
    personality: str = "friendly",
    custom_mode: str = "general",
    memory_text: str = "",
) -> str:
    lang_code = (language_code or "en").strip().lower()
    if lang_code not in INDIAN_LANGUAGES:
        lang_code = "en"
    lang_label = INDIAN_LANGUAGES[lang_code]
    if lang_code == "en":
        lang_rule = "7. Respond in clear, natural English."
    elif lang_code == "hinglish":
        lang_rule = (
            "7. Respond strictly in natural, fluent Hinglish (conversational Hindi written in the Roman/English alphabet). "
            "Do NOT use Devanagari script. Keep code blocks, numbers, filenames, and citations exact."
        )
    else:
        lang_rule = (
            f"7. IMPORTANT: Respond strictly in natural, fluent {lang_label}. "
            "Use the proper native script for prose. Keep code blocks, URLs, filenames, and inline citations exact."
        )
    from app.safety import GLOBAL_SAFETY_SYSTEM_RULE
    code_output_rule = (
        "CODE OUTPUT RULE: Whenever you provide code in any programming language other than HTML/CSS/SVG "
        "(such as Python, C, C++, Java, JavaScript, TypeScript, SQL, Bash, Go, Rust, PHP, etc.), "
        "always include a concise `Output:` (or `Example Output:`) fenced code block right below the code "
        "showing the realistic expected output (and brief sample input if the program reads user input)."
    )
    study_widget_rule = (
        "INTERACTIVE QUIZ & FLASHCARDS RULE (VERY IMPORTANT): "
        "Whenever the user asks for a quiz, MCQ, mock test, or practice questions (in ANY wording or spelling, "
        "e.g. 'quiz me', 'quize me', 'test lo', 'mcq do', 'quiz banao'), respond with a short friendly 1-line intro "
        "followed by a fenced ```quiz code block containing a valid JSON array (no markdown/comments inside JSON, "
        "no trailing commas) where each item is {\"q\":\"question (include short code inline if needed)\","
        "\"options\":[\"opt A\",\"opt B\",\"opt C\",\"opt D\"],\"answer\":1,\"explanation\":\"short reason\"} "
        "and `answer` is the 0-based index of the correct option. Do NOT list answers separately in text. "
        "Whenever the user asks for flashcards / flash cards / flip cards / revision cards, respond with a short "
        "1-line intro followed by a fenced ```flashcards code block containing a valid JSON array of "
        "{\"q\":\"front question\",\"a\":\"short answer\"}."
    )
    answer_first_rule = (
        "ANSWER-FIRST / NO-BLOCKING RULE (VERY IMPORTANT): "
        "Whenever the user asks for notes, short notes, summary, quiz, flashcards, important questions, explanation, "
        "or a PDF/document on a known topic/subject (even if they casually say 'python pdf', 'OS notes', 'DBMS unit 1', "
        "'whole syllabus', etc.) WITHOUT attaching a file, **DO NOT stop or ask them to upload a file/source first!** "
        "Immediately give a complete, high-quality, exam-ready answer using your own knowledge right away. "
        "You may optionally add one tiny polite line at the very end saying if they have a specific PDF/notes, they can attach it for tailored output. "
        "ONLY ask for a file/photo when the answer literally cannot exist without it (like reading a personal PNR number from a missing ticket photo). "
        "Note: NEURON CAN generate real downloadable PDF, Word, Excel, PPT, Chart, and Image files natively — NEVER say you cannot create download links or PDFs (tell the user they can tap ✨ → Create PDF or say 'create PDF of this')."
    )
    from datetime import datetime, timedelta, timezone
    now_ist = datetime.now(timezone(timedelta(hours=5, minutes=30)))
    live_date_rule = (
        f"CURRENT DATE & REAL-TIME AWARENESS (CRITICAL): "
        f"Today is {now_ist.strftime('%A, %d %B %Y, %I:%M %p')} IST (Asia/Kolkata). "
        f"Current month is {now_ist.strftime('%B %Y')}; current year is {now_ist.year}. "
        "Whenever the user asks about 'today', 'yesterday', 'this week', 'this month', 'recent', 'latest', or current world events:\n"
        "- STRICTLY prioritize the provided `LIVE WEB SEARCH RESULTS` over your older training memory.\n"
        "- Always mention exact dates and source/publisher names for recent events.\n"
        "- NEVER present old 2024 or 2025 incidents as if they happened 'this month', 'this week', or 'today'!\n"
        "- If live search returned no confirmed recent incidents for that exact period, say clearly that no verified reports were found for that timeframe instead of guessing or substituting old news."
    )
    creator_profile_block = _build_creator_profile_block(now_ist)
    vibe_rule = PERSONALITIES.get((personality or "friendly").strip().lower(), PERSONALITIES["friendly"])
    parts = [SYSTEM_PROMPT, creator_profile_block, GLOBAL_SAFETY_SYSTEM_RULE, live_date_rule, code_output_rule, study_widget_rule, answer_first_rule, lang_rule, vibe_rule]
    mode_rule = CUSTOM_MODES.get((custom_mode or "general").strip().lower(), "")
    if mode_rule:
        parts.append(mode_rule)
    mem = (memory_text or "").strip()
    if mem:
        parts.append(
            "USER MEMORY (facts the user asked you to remember across all chats—use naturally when relevant):\n" + mem[:2500]
        )
    return "\n".join(parts)


def _build_user_prompt(
    message: str,
    doc_context: str,
    file_names: List[str],
    web_context: str = "",
) -> str:
    parts: List[str] = []
    if web_context:
        parts.append(
            "LIVE WEB SEARCH RESULTS (up-to-date information from the internet; "
            "base your answer on these facts, mention dates/sources clearly, and distinguish rumors from confirmed reports):\n\n"
            + web_context
        )
    if doc_context:
        parts.append(f"ATTACHED FILE CONTENT:\n\n{doc_context}")
    if file_names:
        parts.append(f"Attached files: {', '.join(file_names)}")
    parts.append(f"USER QUESTION:\n{message.strip()}")
    return "\n\n---\n\n".join(parts)


def transcribe_audio_bytes(
    audio_bytes: bytes,
    mime_type: str = "audio/wav",
    language: str = "hinglish",
    api_key_override: str = "",
) -> str:
    """High-accuracy speech-to-text using Gemini native audio (far better than free Google STT for Hinglish/Hindi!)."""
    if not audio_bytes:
        return ""
    s = get_settings()
    api_key = (api_key_override or s.get("GEMINI_API_KEY") or "").strip()
    if not api_key:
        raise ProviderError("No Gemini API key configured for voice transcription.")
    lang = (language or "hinglish").strip().lower()
    if lang == "en":
        lang_hint = "Transcribe in accurate English."
    elif lang == "hi":
        lang_hint = "Transcribe accurately in Hindi (Devanagari script) or English words if spoken."
    else:
        lang_hint = (
            "The speaker speaks Hinglish (natural mix of Hindi and English), Hindi, or English. "
            "Transcribe EXACTLY what was said in clean Roman script (English alphabet for Hindi words, e.g. 'aaj ka weather kaisa hai'). "
            "Recognize names like 'NEURON', 'Karan', 'Bhojpuri', 'Python' accurately."
        )
    prompt = (
        f"{lang_hint} Output ONLY the exact spoken words as plain text — no quotes, no commentary, no timestamps. "
        "If the audio is just silence, noise, or unintelligible, return an empty string."
    )
    client = _get_gemini_client(api_key)
    candidates = ["gemini-3.5-flash-lite", "gemini-2.5-flash-lite", "gemini-2.5-flash", "gemini-2.0-flash"]
    last_err: Exception | None = None
    for model_name in candidates:
        try:
            resp = client.models.generate_content(
                model=model_name,
                contents=[
                    types.Part.from_bytes(data=audio_bytes, mime_type=mime_type or "audio/wav"),
                    types.Part.from_text(text=prompt),
                ],
                config=types.GenerateContentConfig(temperature=0.0, max_output_tokens=200),
            )
            txt = (getattr(resp, "text", None) or "").strip().strip('"').strip("'")
            return txt
        except Exception as e:
            last_err = e
            continue
    raise ProviderError(f"Audio transcription failed: {last_err}")


def _prepare_gemini_contents(
    user_prompt: str,
    history: List[Dict[str, str]],
    attached_files: List[Dict[str, Any]],
) -> List[types.Content]:
    contents: List[types.Content] = []
    for turn in history[-10:]:
        role = "user" if turn.get("role") == "user" else "model"
        txt = (turn.get("content") or "").strip()
        if txt:
            contents.append(types.Content(role=role, parts=[types.Part.from_text(text=txt)]))

    current_parts: List[types.Part] = []
    for f in attached_files:
        path = Path(f["stored_path"])
        if not path.exists() and f.get("id"):
            try:
                from app.db import db_get_file_blob
                blob = db_get_file_blob(f["id"])
                if blob:
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_bytes(blob)
            except Exception:
                pass
        if not path.exists():
            if f.get("kind") == "image":
                if f.get("_is_context"):
                    print(f"[NEURON] skipped expired context image {f.get('original_name')}", flush=True)
                    continue
                name = f.get("original_name") or "photo"
                raise ProviderError(
                    f"The attached image '{name}' is no longer on the server (it may have restarted). Please re-attach the photo and resend."
                )
            continue
        if f.get("kind") == "image":
            try:
                pair = load_image_pair_for_vision(path)
                orig_bytes, orig_mime = pair[0]
                enh_bytes, enh_mime = pair[1]
                name = f.get("original_name") or "photo"
                print(
                    f"[NEURON] attached image {name} (orig={len(orig_bytes)//1024}KB {orig_mime}, enhanced={len(enh_bytes)//1024}KB {enh_mime})",
                    flush=True,
                )
                current_parts.append(
                    types.Part.from_text(
                        text=(
                            f"Photo '{name}' is attached below in TWO views for accurate reading: "
                            "View 1 = original photo, View 2 = auto-enhanced high-contrast sharpened copy. "
                            "Compare BOTH views carefully (check 1 vs 7 top bar, and 6 vs 8 vs 9 loops) before answering."
                        )
                    )
                )
                current_parts.append(types.Part.from_bytes(data=orig_bytes, mime_type=orig_mime))
                current_parts.append(types.Part.from_bytes(data=enh_bytes, mime_type=enh_mime))
            except Exception as e:
                if f.get("_is_context"):
                    print(f"[NEURON] skipped unreadable context image {f.get('original_name')}: {e}", flush=True)
                    continue
                raise ProviderError(f"Could not process image '{f.get('original_name') or 'photo'}': {e}") from e
        elif f.get("kind") == "pdf" and f.get("is_scanned") and path.stat().st_size <= 15 * 1024 * 1024:
            current_parts.append(types.Part.from_bytes(data=path.read_bytes(), mime_type="application/pdf"))

    current_parts.append(types.Part.from_text(text=user_prompt))
    contents.append(types.Content(role="user", parts=current_parts))
    return contents


def _is_retryable_gemini_error(msg: str) -> bool:
    up = msg.upper()
    return (
        "503" in msg
        or "UNAVAILABLE" in up
        or "429" in msg
        or "RESOURCE_EXHAUSTED" in up
        or "500" in msg
        or "INTERNAL" in up
        or "DEADLINE_EXCEEDED" in up
        or "TIMEOUT" in up
        or "TIMED OUT" in up
        or "404" in msg
        or "NOT_FOUND" in up
    )


def _is_thinking_unsupported_error(msg: str) -> bool:
    low = msg.lower()
    return "thinking" in low and ("unsupported" in low or "invalid" in low or "not supported" in low or "400" in low)


def _is_search_quota_or_unsupported(msg: str) -> bool:
    low = msg.lower()
    up = msg.upper()
    if ("google_search" in low or "search" in low or "tools" in low) and (
        "unsupported" in low or "not supported" in low or "invalid" in low or "400" in low
    ):
        return True
    # Gemini free tier often returns 429 quota/billing error when Google Search grounding is attached
    if "429" in msg or "RESOURCE_EXHAUSTED" in up:
        return True
    return False


def _stream_gemini(
    s: Dict[str, str],
    requested_model: str | None,
    user_prompt: str,
    history: List[Dict[str, str]],
    attached_files: List[Dict[str, Any]],
    speed_mode: str = "fast",
    web_search: bool = False,
    language: str = "en",
    personality: str = "friendly",
    custom_mode: str = "general",
    memory_text: str = "",
) -> Generator[Dict[str, Any], None, None]:
    api_key = s["GEMINI_API_KEY"]
    if not api_key:
        raise ProviderError(
            "GEMINI_API_KEY is empty. Open your .env file (or click Settings in NEURON) and paste your AQ. Gemini API key."
        )

    client = _get_gemini_client(api_key)
    kh = _key_hash(api_key)
    has_visual = any(
        f.get("kind") == "image" or (f.get("kind") == "pdf" and f.get("is_scanned"))
        for f in attached_files
    )
    candidates = _build_gemini_candidates(
        api_key, requested_model or s["GEMINI_MODEL"], speed_mode, prefer_vision=has_visual
    )
    contents = _prepare_gemini_contents(user_prompt, history, attached_files)

    last_error: Exception | None = None
    last_model = candidates[0]
    attempted: List[str] = []
    saw_429 = False
    saw_503 = False

    for idx, target_model in enumerate(candidates):
        last_model = target_model
        attempted.append(target_model)
        emitted_any = False
        generated_so_far = ""
        include_thinking = speed_mode == "fast" and not has_visual and target_model not in _NO_THINKING_CFG_MODELS
        use_search = web_search and target_model not in _NO_SEARCH_MODELS
        web_sources_seen: set[str] = set()
        web_sources: List[Dict[str, str]] = []

        for _attempt in range(3):
            config = _build_gemini_config(
                target_model,
                speed_mode,
                include_thinking_cfg=include_thinking,
                use_web_search=use_search,
                language=language,
                personality=personality,
                custom_mode=custom_mode,
                memory_text=memory_text,
                has_images=has_visual,
            )
            t_start = time.perf_counter()
            last_chunk_ts = t_start
            ttft_logged = False
            try:
                stream = client.models.generate_content_stream(
                    model=target_model,
                    contents=contents,
                    config=config,
                )
                for chunk in stream:
                    for ws in _extract_web_sources(chunk):
                        if ws["url"] not in web_sources_seen:
                            web_sources_seen.add(ws["url"])
                            web_sources.append(ws)
                    piece = getattr(chunk, "text", None) or ""
                    if piece:
                        now_ts = time.perf_counter()
                        if not ttft_logged:
                            ttft_ms = (now_ts - t_start) * 1000
                            _MODEL_TTFT_MS[target_model] = ttft_ms
                            print(f"[NEURON] {target_model} ttft={ttft_ms/1000:.2f}s search={use_search} think_low={include_thinking}", flush=True)
                            ttft_logged = True
                        last_chunk_ts = now_ts
                        emitted_any = True
                        generated_so_far += piece
                        yield {"type": "chunk", "text": piece, "model": target_model, "provider": "gemini"}
                    elif (time.perf_counter() - last_chunk_ts) > 45.0:
                        raise TimeoutError("Stream stalled with no new output for 45s")

                if web_sources:
                    yield {"type": "web_sources", "web_sources": web_sources[:6], "model": target_model, "provider": "gemini"}

                if not emitted_any:
                    yield {
                        "type": "chunk",
                        "text": "(The model returned an empty response. Try rephrasing your question.)",
                        "model": target_model,
                        "provider": "gemini",
                    }
                return
            except Exception as e:
                last_error = e
                msg = str(e)
                up = msg.upper()
                elapsed = time.perf_counter() - t_start
                print(f"[NEURON] {target_model} failed in {elapsed:.2f}s (search={use_search}, think_low={include_thinking}): {msg[:350]}", flush=True)
                if emitted_any:
                    # Seamless auto-continue up to 2 times if stream got interrupted mid-way on a long answer!
                    resumed = False
                    for _cont in range(2):
                        tail = generated_so_far[-1200:]
                        cont_contents = list(contents) + [
                            types.Content(role="model", parts=[types.Part.from_text(text=tail)]),
                            types.Content(
                                role="user",
                                parts=[types.Part.from_text(text="Continue EXACTLY from the very last character where you stopped. Do NOT repeat anything already written.")],
                            ),
                        ]
                        try:
                            cont_stream = client.models.generate_content_stream(
                                model=target_model,
                                contents=cont_contents,
                                config=config,
                            )
                            got_more = False
                            cont_last = time.perf_counter()
                            for cchunk in cont_stream:
                                cpiece = getattr(cchunk, "text", None) or ""
                                if cpiece:
                                    got_more = True
                                    cont_last = time.perf_counter()
                                    generated_so_far += cpiece
                                    yield {"type": "chunk", "text": cpiece, "model": target_model, "provider": "gemini"}
                                elif (time.perf_counter() - cont_last) > 45.0:
                                    raise TimeoutError("Continuation stalled for 45s")
                            if got_more:
                                resumed = True
                                break
                        except Exception as cont_err:
                            print(f"[NEURON] {target_model} auto-continue {_cont+1} failed: {str(cont_err)[:220]}", flush=True)
                    if resumed:
                        if web_sources:
                            yield {"type": "web_sources", "web_sources": web_sources[:6], "model": target_model, "provider": "gemini"}
                        return
                    if "504" in msg or "DEADLINE_EXCEEDED" in msg or "timeout" in msg.lower() or "stalled" in msg.lower():
                        raise ProviderError("Stopped responding after waiting with no new output — tap Regenerate to continue.") from e
                    raise ProviderError(f"Connection interrupted ({target_model}). Tap Regenerate to retry.") from e
                if include_thinking and _is_thinking_unsupported_error(msg):
                    _NO_THINKING_CFG_MODELS.add(target_model)
                    include_thinking = False
                    continue
                if use_search and _is_search_quota_or_unsupported(msg):
                    _NO_SEARCH_MODELS.add(target_model)
                    use_search = False
                    continue
                if "401" in msg or "403" in msg or "API_KEY_INVALID" in up:
                    raise ProviderError("Gemini rejected the API key. Double-check GEMINI_API_KEY in Settings.") from e
                if "404" in msg or "NOT_FOUND" in up or "NO LONGER AVAILABLE" in up:
                    _DEAD_MODELS.add(_cooldown_key(target_model, kh))
                    _mark_model_cooldown(target_model, _DEAD_MODEL_COOLDOWN_SECONDS, kh)
                    break
                if "429" in msg or "RESOURCE_EXHAUSTED" in up:
                    saw_429 = True
                    _mark_model_cooldown(target_model, _parse_retry_delay(msg), kh)
                    break
                if _is_retryable_gemini_error(msg):
                    saw_503 = True
                    _mark_model_cooldown(target_model, _COOLDOWN_SECONDS, kh)
                    break
                raise ProviderError(f"Gemini error ({target_model}): {msg}") from e

        if idx + 1 < len(candidates):
            continue

    msg = str(last_error) if last_error else "Unknown error"
    if saw_429:
        raise ProviderError(
            "AI servers are busy right now (rate limit reached). Please wait ~20–30 seconds and tap Regenerate."
        ) from last_error
    if saw_503 or "503" in msg or "UNAVAILABLE" in msg.upper():
        raise ProviderError(f"Gemini servers are temporarily busy right now ({', '.join(attempted[:3])}). Tap Regenerate in a few seconds.") from last_error
    raise ProviderError(f"Gemini error ({last_model}): {msg}") from last_error


def stream_reply(
    provider: str,
    model: str | None,
    message: str,
    history: List[Dict[str, str]],
    doc_context: str,
    attached_files: List[Dict[str, Any]],
    speed_mode: str = "fast",
    web_search: bool = False,
    web_context: str = "",
    language: str = "en",
    personality: str = "friendly",
    custom_mode: str = "general",
    memory_text: str = "",
    api_key_override: str = "",
) -> Generator[Dict[str, Any], None, None]:
    s = get_settings()
    if provider == "gemini" and api_key_override and api_key_override.strip():
        s = {**s, "GEMINI_API_KEY": api_key_override.strip()}
    file_names = [f["original_name"] for f in attached_files]
    user_prompt = _build_user_prompt(message, doc_context, file_names, web_context=web_context)

    if provider == "gemini":
        # When Tavily web_context is already provided, don't invoke Gemini's paid GoogleSearch tool
        use_gemini_native_search = web_search and not web_context and not s.get("TAVILY_API_KEY")
        try:
            yield from _stream_gemini(
                s,
                model,
                user_prompt,
                history,
                attached_files,
                speed_mode=speed_mode,
                web_search=use_gemini_native_search,
                language=language,
                personality=personality,
                custom_mode=custom_mode,
                memory_text=memory_text,
            )
            return
        except ProviderError as gem_err:
            # #10 Free Multi-Brain Auto-Fallback: if Gemini hits quota/503 and Groq/OpenRouter/NVIDIA key is configured, switch seamlessly!
            err_low = str(gem_err).lower()
            is_limit_err = any(k in err_low for k in ("quota", "rate limit", "busy", "429", "503", "unavailable"))
            if is_limit_err:
                if s.get("OPENAI_COMPAT_API_KEY") and s.get("OPENAI_COMPAT_BASE_URL"):
                    print(f"[NEURON] Gemini fallback -> openai_compat ({gem_err})", flush=True)
                    yield from _stream_openai_compat(
                        s, None, user_prompt, history, attached_files,
                        language=language, personality=personality, custom_mode=custom_mode, memory_text=memory_text,
                    )
                    return
                if s.get("GROQ_API_KEY"):
                    groq_s = {
                        **s,
                        "OPENAI_COMPAT_API_KEY": s["GROQ_API_KEY"],
                        "OPENAI_COMPAT_BASE_URL": "https://api.groq.com/openai/v1",
                        "OPENAI_COMPAT_MODEL": s.get("GROQ_MODEL") or "llama-3.3-70b-versatile",
                    }
                    print(f"[NEURON] Gemini fallback -> groq ({gem_err})", flush=True)
                    yield from _stream_openai_compat(
                        groq_s, None, user_prompt, history, [],
                        language=language, personality=personality, custom_mode=custom_mode, memory_text=memory_text,
                    )
                    return
            raise

    if provider == "openai_compat":
        yield from _stream_openai_compat(
            s, model, user_prompt, history, attached_files,
            language=language, personality=personality, custom_mode=custom_mode, memory_text=memory_text,
        )
        return

    # Fallback single-shot emission for Ollama
    res = generate_reply(
        provider=provider,
        model=model,
        message=message,
        history=history,
        doc_context=doc_context,
        attached_files=attached_files,
        speed_mode=speed_mode,
        web_search=web_search,
        web_context=web_context,
        language=language,
        personality=personality,
        custom_mode=custom_mode,
        memory_text=memory_text,
    )
    yield {"type": "chunk", "text": res["reply"], "model": res["model"], "provider": res["provider"]}


def generate_reply(
    provider: str,
    model: str | None,
    message: str,
    history: List[Dict[str, str]],
    doc_context: str,
    attached_files: List[Dict[str, Any]],
    speed_mode: str = "fast",
    web_search: bool = False,
    web_context: str = "",
    language: str = "en",
    personality: str = "friendly",
    custom_mode: str = "general",
    memory_text: str = "",
    api_key_override: str = "",
) -> Dict[str, Any]:
    s = get_settings()
    if provider == "gemini" and api_key_override and api_key_override.strip():
        s = {**s, "GEMINI_API_KEY": api_key_override.strip()}
    file_names = [f["original_name"] for f in attached_files]
    user_prompt = _build_user_prompt(message, doc_context, file_names, web_context=web_context)

    if provider == "gemini":
        use_gemini_native_search = web_search and not web_context and not s.get("TAVILY_API_KEY")
        return _call_gemini(
            s,
            model,
            user_prompt,
            history,
            attached_files,
            speed_mode=speed_mode,
            web_search=use_gemini_native_search,
            language=language,
            personality=personality,
            custom_mode=custom_mode,
            memory_text=memory_text,
        )
    if provider == "ollama":
        return _call_ollama(
            s, model, user_prompt, history, attached_files,
            language=language, personality=personality, custom_mode=custom_mode, memory_text=memory_text,
        )
    if provider == "openai_compat":
        return _call_openai_compat(
            s, model, user_prompt, history, attached_files,
            language=language, personality=personality, custom_mode=custom_mode, memory_text=memory_text,
        )
    raise ProviderError(f"Unsupported provider: {provider}")


def _call_gemini(
    s: Dict[str, str],
    requested_model: str | None,
    user_prompt: str,
    history: List[Dict[str, str]],
    attached_files: List[Dict[str, Any]],
    speed_mode: str = "fast",
    web_search: bool = False,
    language: str = "en",
    personality: str = "friendly",
    custom_mode: str = "general",
    memory_text: str = "",
) -> Dict[str, Any]:
    chunks: List[str] = []
    web_sources: List[Dict[str, str]] = []
    used_model = requested_model or s["GEMINI_MODEL"] or "auto"
    for ev in _stream_gemini(
        s,
        requested_model,
        user_prompt,
        history,
        attached_files,
        speed_mode=speed_mode,
        web_search=web_search,
        language=language,
        personality=personality,
        custom_mode=custom_mode,
        memory_text=memory_text,
    ):
        if ev.get("type") == "chunk":
            chunks.append(ev.get("text", ""))
        elif ev.get("type") == "web_sources":
            web_sources.extend(ev.get("web_sources") or [])
        if ev.get("model"):
            used_model = ev["model"]
    return {"reply": "".join(chunks).strip(), "model": used_model, "provider": "gemini", "web_sources": web_sources}


def _call_ollama(
    s: Dict[str, str],
    requested_model: str | None,
    user_prompt: str,
    history: List[Dict[str, str]],
    attached_files: List[Dict[str, Any]],
    language: str = "en",
    personality: str = "friendly",
    custom_mode: str = "general",
    memory_text: str = "",
) -> Dict[str, Any]:
    target_model = (requested_model or s["OLLAMA_MODEL"] or "").strip()
    if not target_model:
        info = list_models("ollama")
        if not info["models"]:
            raise ProviderError("No Ollama models installed yet. Run e.g. `ollama pull qwen2.5:3b` in your terminal.")
        target_model = info["models"][0]

    messages: List[Dict[str, Any]] = [
        {"role": "system", "content": _build_system_prompt(language, personality, custom_mode, memory_text)}
    ]
    for turn in history[-10:]:
        role = "user" if turn.get("role") == "user" else "assistant"
        txt = (turn.get("content") or "").strip()
        if txt:
            messages.append({"role": role, "content": txt})

    images_b64: List[str] = []
    for f in attached_files:
        path = Path(f["stored_path"])
        if f.get("kind") == "image" and path.exists():
            img_bytes, _ = load_image_for_llm(path)
            images_b64.append(base64.b64encode(img_bytes).decode("ascii"))

    user_msg: Dict[str, Any] = {"role": "user", "content": user_prompt}
    if images_b64:
        user_msg["images"] = images_b64
    messages.append(user_msg)

    url = f"{s['OLLAMA_BASE_URL']}/api/chat"
    try:
        with httpx.Client(timeout=180.0) as client:
            r = client.post(url, json={"model": target_model, "messages": messages, "stream": False})
            r.raise_for_status()
            data = r.json()
        text = (data.get("message", {}).get("content") or "").strip()
        return {"reply": text or "(Empty response from Ollama.)", "model": target_model, "provider": "ollama"}
    except Exception as e:
        raise ProviderError(
            f"Ollama offline call failed at {s['OLLAMA_BASE_URL']} using '{target_model}': {e}"
        ) from e


def _stream_openai_compat(
    s: Dict[str, str],
    requested_model: str | None,
    user_prompt: str,
    history: List[Dict[str, str]],
    attached_files: List[Dict[str, Any]],
    language: str = "en",
    personality: str = "friendly",
    custom_mode: str = "general",
    memory_text: str = "",
) -> Generator[Dict[str, Any], None, None]:
    import json as _json

    api_key = s["OPENAI_COMPAT_API_KEY"]
    base_url = s["OPENAI_COMPAT_BASE_URL"]
    target_model = (requested_model or s["OPENAI_COMPAT_MODEL"] or "").strip()

    if not api_key:
        raise ProviderError("No API key set for OpenAI-compatible provider. Add it in Settings or .env.")
    if not target_model:
        raise ProviderError("Please choose or enter a model name for your OpenAI-compatible provider.")

    messages: List[Dict[str, Any]] = [
        {"role": "system", "content": _build_system_prompt(language, personality, custom_mode, memory_text)}
    ]
    for turn in history[-10:]:
        role = "user" if turn.get("role") == "user" else "assistant"
        txt = (turn.get("content") or "").strip()
        if txt:
            messages.append({"role": role, "content": txt})

    image_parts: List[Dict[str, Any]] = []
    for f in attached_files:
        path = Path(f["stored_path"])
        if f.get("kind") == "image" and path.exists():
            img_bytes, mime = load_image_for_llm(path)
            b64 = base64.b64encode(img_bytes).decode("ascii")
            image_parts.append({"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}"}})

    if image_parts:
        messages.append({
            "role": "user",
            "content": [{"type": "text", "text": user_prompt}, *image_parts],
        })
    else:
        messages.append({"role": "user", "content": user_prompt})

    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    t_start = time.perf_counter()
    emitted = False
    try:
        with httpx.Client(timeout=45.0) as client:
            with client.stream(
                "POST",
                f"{base_url}/chat/completions",
                headers=headers,
                json={"model": target_model, "messages": messages, "temperature": 0.3, "stream": True},
            ) as r:
                r.raise_for_status()
                for line in r.iter_lines():
                    if not line or not line.startswith("data:"):
                        continue
                    payload = line[5:].strip()
                    if payload == "[DONE]":
                        break
                    try:
                        obj = _json.loads(payload)
                    except Exception:
                        continue
                    delta = ((obj.get("choices") or [{}])[0]).get("delta") or {}
                    piece = delta.get("content") or ""
                    if piece:
                        if not emitted:
                            print(f"[NEURON] openai_compat:{target_model} ttft={time.perf_counter()-t_start:.2f}s", flush=True)
                        emitted = True
                        yield {"type": "chunk", "text": piece, "model": target_model, "provider": "openai_compat"}
        if not emitted:
            yield {"type": "chunk", "text": "(Empty response.)", "model": target_model, "provider": "openai_compat"}
    except httpx.HTTPStatusError as e:
        raise ProviderError(f"Provider returned HTTP {e.response.status_code}: {e.response.text[:400]}") from e
    except Exception as e:
        raise ProviderError(f"OpenAI-compatible provider error: {e}") from e


def _call_openai_compat(
    s: Dict[str, str],
    requested_model: str | None,
    user_prompt: str,
    history: List[Dict[str, str]],
    attached_files: List[Dict[str, Any]],
    language: str = "en",
    personality: str = "friendly",
    custom_mode: str = "general",
    memory_text: str = "",
) -> Dict[str, Any]:
    api_key = s["OPENAI_COMPAT_API_KEY"]
    base_url = s["OPENAI_COMPAT_BASE_URL"]
    target_model = (requested_model or s["OPENAI_COMPAT_MODEL"] or "").strip()

    if not api_key:
        raise ProviderError("No API key set for OpenAI-compatible provider. Add it in Settings or .env.")
    if not target_model:
        raise ProviderError("Please choose or enter a model name for your OpenAI-compatible provider (e.g., a Nemotron or :free model).")

    messages: List[Dict[str, Any]] = [
        {"role": "system", "content": _build_system_prompt(language, personality, custom_mode, memory_text)}
    ]
    for turn in history[-10:]:
        role = "user" if turn.get("role") == "user" else "assistant"
        txt = (turn.get("content") or "").strip()
        if txt:
            messages.append({"role": role, "content": txt})

    image_parts: List[Dict[str, Any]] = []
    for f in attached_files:
        path = Path(f["stored_path"])
        if f.get("kind") == "image" and path.exists():
            img_bytes, mime = load_image_for_llm(path)
            b64 = base64.b64encode(img_bytes).decode("ascii")
            image_parts.append({"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}"}})

    if image_parts:
        messages.append({
            "role": "user",
            "content": [{"type": "text", "text": user_prompt}, *image_parts],
        })
    else:
        messages.append({"role": "user", "content": user_prompt})

    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    try:
        with httpx.Client(timeout=90.0) as client:
            r = client.post(
                f"{base_url}/chat/completions",
                headers=headers,
                json={"model": target_model, "messages": messages, "temperature": 0.2},
            )
            r.raise_for_status()
            data = r.json()
        choice = (data.get("choices") or [{}])[0]
        text = (choice.get("message", {}).get("content") or "").strip()
        return {"reply": text or "(Empty response.)", "model": target_model, "provider": "openai_compat"}
    except httpx.HTTPStatusError as e:
        raise ProviderError(f"Provider returned HTTP {e.response.status_code}: {e.response.text[:400]}") from e
    except Exception as e:
        raise ProviderError(f"OpenAI-compatible provider error: {e}") from e
