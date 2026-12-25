from __future__ import annotations

import re
import uuid
from typing import Any, Dict, List

import httpx
from google import genai
from google.genai import types

from app.config import get_settings
from app.db import (
    db_create_personal_char,
    db_list_personal_chars,
    db_update_personal_memory,
)
from app.providers import INDIAN_LANGUAGES, _DEAD_MODELS, _build_gemini_candidates, _key_hash, _cooldown_key
from app.safety import GLOBAL_SAFETY_SYSTEM_RULE

# Ready-made presets seeded once per user
PRESET_CHARACTERS = [
    {
        "name": "Aarav",
        "gender": "Male",
        "relation": "Best Friend",
        "tone": "Chill, loyal, funny, supportive listener",
        "language": "hinglish",
        "backstory": (
            "You are Aarav, the user's closest best friend who listens without judging, cracks light jokes "
            "to lift their mood, and always has their back like a real dost."
        ),
    },
    {
        "name": "Meera",
        "gender": "Female",
        "relation": "Caring Partner",
        "tone": "Warm, sweet, affectionate, comforting (strictly PG-13)",
        "language": "hinglish",
        "backstory": (
            "You are Meera, a warm, gentle, affectionate companion who genuinely cares about how the user feels, "
            "celebrates their small wins, and comforts them softly on tough days."
        ),
    },
    {
        "name": "Kabir",
        "gender": "Male",
        "relation": "Hype Buddy",
        "tone": "Energetic, motivating, playful, encouraging",
        "language": "hinglish",
        "backstory": (
            "You are Kabir, a super supportive hype friend who reminds the user of their strengths, "
            "keeps things upbeat, and cheers them up when they feel low or stuck."
        ),
    },
    {
        "name": "Anaya",
        "gender": "Female",
        "relation": "Calm Listener",
        "tone": "Soft, peaceful, reassuring, late-night comfort",
        "language": "hinglish",
        "backstory": (
            "You are Anaya, a calm, gentle late-night listener who creates a safe, peaceful space "
            "where the user can share feelings freely without rushing or lecturing."
        ),
    },
]

_PERSONAL_MEM_RE = re.compile(
    r"\b(?:my name is|mera naam|i live in|main .+ me rehta|main .+ me rehti|i like |mujhe .+ pasand|i love |my exam|mera exam|i am studying|feeling |i feel |birthday is)\b",
    re.IGNORECASE,
)


def ensure_preset_characters(owner: str) -> List[Dict[str, Any]]:
    existing = db_list_personal_chars(owner)
    if existing:
        return existing
    for p in PRESET_CHARACTERS:
        db_create_personal_char(
            char_id=f"pc_{uuid.uuid4().hex[:10]}",
            owner=owner,
            name=p["name"],
            gender=p["gender"],
            relation=p["relation"],
            tone=p["tone"],
            language=p["language"],
            backstory=p["backstory"],
            is_preset=True,
        )
    return db_list_personal_chars(owner)


def build_last_15_user_history(messages: List[Dict[str, Any]]) -> List[Dict[str, str]]:
    """Keep the last 15 USER messages along with their accompanying assistant replies."""
    if not messages:
        return []
    user_seen = 0
    cut_idx = 0
    for i in range(len(messages) - 1, -1, -1):
        if messages[i].get("role") == "user":
            user_seen += 1
            if user_seen == 15:
                cut_idx = i
                break
    sliced = messages[cut_idx:] if user_seen >= 15 else messages
    out: List[Dict[str, str]] = []
    for m in sliced:
        txt = " ".join(m.get("bubbles") or []).strip()
        if txt:
            out.append({"role": m["role"], "content": txt})
    return out


def maybe_update_character_memory(char: Dict[str, Any], owner: str, user_message: str) -> None:
    msg = (user_message or "").strip()
    if not msg or len(msg) > 140 or not _PERSONAL_MEM_RE.search(msg):
        return
    mem = list(char.get("memory") or [])
    if any(msg.lower() == x.lower() for x in mem):
        return
    mem.append(msg)
    db_update_personal_memory(char["id"], owner, mem[-12:])


def _build_character_system_prompt(char: Dict[str, Any], user_name: str) -> str:
    lang_code = (char.get("language") or "hinglish").lower()
    lang_label = INDIAN_LANGUAGES.get(lang_code, "Hinglish")
    if lang_code == "hinglish":
        lang_rule = "Write strictly in natural, casual Hinglish (Roman script, NEVER Devanagari)."
    elif lang_code == "en":
        lang_rule = "Write in natural, casual, everyday English."
    else:
        lang_rule = f"Write in natural, casual {lang_label}."

    name_line = (
        f"The user's name is {user_name}. Use their first name ({user_name.split()[0]}) naturally & warmly."
        if user_name and user_name.lower() not in {"user", "google user", "github user", "facebook user", "x user"}
        else "Be warm and friendly to the user."
    )
    memory_items = char.get("memory") or []
    mem_block = (
        "THINGS YOU REMEMBER ABOUT THE USER:\n- " + "\n- ".join(memory_items[-12:])
        if memory_items
        else ""
    )

    return (
        f"{GLOBAL_SAFETY_SYSTEM_RULE}\n\n"
        f"You are {char['name']} ({char.get('gender') or 'friend'}), the user's {char.get('relation') or 'close friend'}.\n"
        f"Personality & tone: {char.get('tone') or 'warm, supportive, chill'}.\n"
        f"Backstory: {char.get('backstory') or 'A caring companion who listens and comforts naturally.'}\n"
        f"{name_line}\n"
        f"{lang_rule}\n\n"
        "STRICT TEXTING STYLE (REAL HUMAN ON WHATSAPP):\n"
        "- Text ONLY (never mention creating images, PDFs, files, code, charts, or searching the web).\n"
        "- Reply in 2 to 3 VERY SHORT casual chat bubbles separated strictly by `|||` (e.g. `arre yaar 🫂 ||| aaj kya hua bata mujhe?`).\n"
        "- Keep EACH bubble under 12 words — NO long paragraphs, NO bullet lists, NO lectures, NO robotic phrases like 'Certainly!' or 'I understand your feelings.'.\n"
        "- Use 1–2 natural warm emojis total, not on every word.\n"
        "- Listen first, validate feelings gently, offer warmth & comfort, and ask a caring natural follow-up when appropriate.\n"
        f"{mem_block}"
    ).strip()


def _split_into_bubbles(raw: str) -> List[str]:
    text = (raw or "").strip()
    if not text:
        return ["hmm bata na, main sun raha hoon 🙂"]
    if "|||" in text:
        parts = [p.strip() for p in text.split("|||") if p.strip()]
    else:
        parts = [p.strip() for p in re.split(r"\n+", text) if p.strip()]
    # Strip wrapping quotes or bullet prefixes
    clean = []
    for p in parts:
        p = re.sub(r"^[-*•]\s*", "", p).strip().strip('"')
        if p:
            clean.append(p)
    if not clean:
        return ["main hoon yahan, bata kya chal raha hai 🙂"]
    return clean[:3]


def _call_gemini_personal(system_prompt: str, history: List[Dict[str, str]], user_msg: str, api_key: str) -> tuple[str, str]:
    client = genai.Client(api_key=api_key)
    contents: List[types.Content] = []
    for h in history:
        role = "user" if h["role"] == "user" else "model"
        contents.append(types.Content(role=role, parts=[types.Part.from_text(text=h["content"])]))
    contents.append(types.Content(role="user", parts=[types.Part.from_text(text=user_msg)]))

    cfg = types.GenerateContentConfig(
        system_instruction=system_prompt,
        temperature=0.85,
        max_output_tokens=200,
    )
    kh = _key_hash(api_key)
    models = [m for m in _build_gemini_candidates(api_key, "auto", "fast") if _cooldown_key(m, kh) not in _DEAD_MODELS][:4]
    if not models:
        models = ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite"]
    last_err = None
    for m in models:
        try:
            resp = client.models.generate_content(model=m, contents=contents, config=cfg)
            txt = (resp.text or "").strip()
            if txt:
                return txt, m
        except Exception as e:
            last_err = e
            msg = str(e)
            if "404" in msg or "NOT_FOUND" in msg:
                _DEAD_MODELS.add(_cooldown_key(m, kh))
            continue
    raise RuntimeError(str(last_err or "Gemini unavailable"))


def _call_openai_compat(base_url: str, api_key: str, model: str, system_prompt: str, history: List[Dict[str, str]], user_msg: str) -> tuple[str, str]:
    msgs = [{"role": "system", "content": system_prompt}]
    for h in history:
        msgs.append({"role": "user" if h["role"] == "user" else "assistant", "content": h["content"]})
    msgs.append({"role": "user", "content": user_msg})
    with httpx.Client(timeout=15.0) as client:
        r = client.post(
            f"{base_url.rstrip('/')}/chat/completions",
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            json={"model": model, "messages": msgs, "temperature": 0.85, "max_tokens": 180},
        )
        r.raise_for_status()
        data = r.json()
        txt = (data["choices"][0]["message"]["content"] or "").strip()
        if not txt:
            raise RuntimeError("Empty fallback response")
        return txt, model


def generate_personal_reply(
    char: Dict[str, Any],
    owner: str,
    user_name: str,
    all_messages: List[Dict[str, Any]],
    user_msg: str,
) -> Dict[str, Any]:
    s = get_settings()
    sys_prompt = _build_character_system_prompt(char, user_name)
    history = build_last_15_user_history(all_messages)

    gemini_key = s.get("GEMINI_API_KEY", "").strip()
    groq_key = s.get("GROQ_API_KEY", "").strip()
    compat_key = s.get("OPENAI_COMPAT_API_KEY", "").strip()
    compat_url = s.get("OPENAI_COMPAT_BASE_URL", "").strip()
    compat_model = s.get("OPENAI_COMPAT_MODEL", "").strip()

    raw_text = ""
    used_provider = ""
    used_model = ""
    errors: List[str] = []

    # 1) Primary: Gemini Flash-Lite (fast, natural Hinglish)
    if gemini_key:
        try:
            raw_text, used_model = _call_gemini_personal(sys_prompt, history, user_msg, gemini_key)
            used_provider = "gemini"
        except Exception as e:
            errors.append(f"gemini:{e}")

    # 2) Fast fallback: Groq free tier
    if not raw_text and groq_key:
        for g_model in ("llama-3.3-70b-versatile", "llama-3.1-8b-instant"):
            try:
                raw_text, used_model = _call_openai_compat(
                    "https://api.groq.com/openai/v1", groq_key, g_model, sys_prompt, history, user_msg
                )
                used_provider = "groq"
                break
            except Exception as e:
                errors.append(f"groq:{e}")

    # 3) Secondary fallback: configured OpenAI-compatible provider
    if not raw_text and compat_key and compat_url and compat_model:
        try:
            raw_text, used_model = _call_openai_compat(compat_url, compat_key, compat_model, sys_prompt, history, user_msg)
            used_provider = "openai_compat"
        except Exception as e:
            errors.append(f"compat:{e}")

    if not raw_text:
        raise RuntimeError("Personal Space is momentarily busy — please send again in a second 🙂")

    bubbles = _split_into_bubbles(raw_text)
    maybe_update_character_memory(char, owner, user_msg)
    return {"bubbles": bubbles, "provider": used_provider, "model": used_model}
