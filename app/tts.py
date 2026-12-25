from __future__ import annotations

import asyncio
import base64
import re
from typing import AsyncGenerator, Dict, Optional, Tuple

import edge_tts
import httpx

from app.config import get_settings

SARVAM_TTS_URL = "https://api.sarvam.ai/text-to-speech"
_SARVAM_HTTP_CLIENT: Optional[httpx.Client] = None


def _get_sarvam_client() -> httpx.Client:
    global _SARVAM_HTTP_CLIENT
    if _SARVAM_HTTP_CLIENT is None or _SARVAM_HTTP_CLIENT.is_closed:
        _SARVAM_HTTP_CLIENT = httpx.Client(timeout=15.0)
    return _SARVAM_HTTP_CLIENT

# Sarvam Bulbul v3 supports these 11 authentic Indian BCP-47 language codes
SARVAM_LANG_MAP: Dict[str, str] = {
    "en": "en-IN",
    "hinglish": "hi-IN",
    "hi": "hi-IN",
    "bn": "bn-IN",
    "te": "te-IN",
    "mr": "mr-IN",
    "ta": "ta-IN",
    "gu": "gu-IN",
    "kn": "kn-IN",
    "ml": "ml-IN",
    "pa": "pa-IN",
    "or": "od-IN",
    "ur": "hi-IN",
    "as": "bn-IN",
    "mai": "hi-IN",
    "doi": "hi-IN",
    "kok": "mr-IN",
    "brx": "hi-IN",
    "sa": "hi-IN",
    "ne": "hi-IN",
    "ks": "hi-IN",
    "sd": "hi-IN",
    "sat": "hi-IN",
    "mni": "bn-IN",
}

# Verified official Sarvam bulbul:v4-flash female voice IDs
SARVAM_FEMALE_SPEAKERS = {
    "simran_hi_latenight": "Simran · Late-Night Intimate & Soft (Hindi/Hinglish) ★",
    "sanchita_hi_romantic": "Sanchita · Romantic & Breathy (Hindi/Hinglish)",
    "simran_enhi_companion": "Simran · Hinglish Companion (Soft)",
    "suman_hi_companion": "Suman · Sweet, Breathy & High (Companion)",
    "ishita_enhi_companion": "Ishita · Warm Hinglish Companion",
    "sanchita_enhi_companion": "Sanchita · Hinglish Companion",
    "shalini_enhi_companion": "Shalini · Expressive Hinglish Companion",
    "roopa_hi_companion": "Roopa · Warm Hindi Companion",
    "ritu_en_latenight": "Ritu · Late-Night Soft (Indian English)",
    "neha_en_latenight": "Neha · Late-Night Soft (Indian English)",
    "simran_en_therapist": "Simran · Calm & Soothing (Indian English)",
}

# Verified native regional female bulbul:v4-flash voices for other Indian languages
SARVAM_REGIONAL_FEMALE: Dict[str, str] = {
    "bn-IN": "roopa_bn_conversational",
    "gu-IN": "pooja_gu_conversational",
    "kn-IN": "chaitra_kn_conversation",
    "ml-IN": "anagha_ml_companion",
    "mr-IN": "ishita_mr_conversational",
    "od-IN": "rashmita_or_companion",
    "pa-IN": "harpreet_pa_narration",
    "ta-IN": "nila_ta_customer",
    "te-IN": "sravani_te_companion",
}

_SARVAM_RESOLVED_SPEAKER_CACHE: Dict[str, Tuple[str, str]] = {}  # requested -> (model, exact_speaker)

# Verified native Indian female neural voices via free edge-tts (fallback when no Sarvam key)
INDIAN_FEMALE_VOICES: Dict[str, Tuple[str, str]] = {
    "en": ("en-IN-NeerjaExpressiveNeural", "Neerja · Indian English (Expressive)"),
    "hinglish": ("hi-IN-SwaraNeural", "Swara · Hinglish/Hindi"),
    "hi": ("hi-IN-SwaraNeural", "Swara · Hindi"),
    "bn": ("bn-IN-TanishaaNeural", "Tanishaa · Bengali"),
    "te": ("te-IN-ShrutiNeural", "Shruti · Telugu"),
    "mr": ("mr-IN-AarohiNeural", "Aarohi · Marathi"),
    "ta": ("ta-IN-PallaviNeural", "Pallavi · Tamil"),
    "ur": ("ur-IN-GulNeural", "Gul · Urdu (India)"),
    "gu": ("gu-IN-DhwaniNeural", "Dhwani · Gujarati"),
    "kn": ("kn-IN-SapnaNeural", "Sapna · Kannada"),
    "ml": ("ml-IN-SobhanaNeural", "Sobhana · Malayalam"),
    "ne": ("ne-NP-HemkalaNeural", "Hemkala · Nepali"),
    "pa": ("hi-IN-SwaraNeural", "Swara · Indian Female (closest to Punjabi)"),
    "or": ("bn-IN-TanishaaNeural", "Tanishaa · Indian Female (closest to Odia)"),
    "as": ("bn-IN-TanishaaNeural", "Tanishaa · Indian Female (closest to Assamese)"),
    "mai": ("hi-IN-SwaraNeural", "Swara · Indian Female (Devanagari)"),
    "doi": ("hi-IN-SwaraNeural", "Swara · Indian Female (Devanagari)"),
    "kok": ("mr-IN-AarohiNeural", "Aarohi · Indian Female (Devanagari)"),
    "brx": ("hi-IN-SwaraNeural", "Swara · Indian Female (Devanagari)"),
    "sa": ("hi-IN-SwaraNeural", "Swara · Indian Female (Sanskrit/Devanagari)"),
    "ks": ("ur-IN-GulNeural", "Gul · Indian Female (Perso-Arabic)"),
    "sd": ("ur-IN-GulNeural", "Gul · Indian Female (Perso-Arabic)"),
    "sat": ("hi-IN-SwaraNeural", "Swara · Indian Female"),
    "mni": ("bn-IN-TanishaaNeural", "Tanishaa · Indian Female"),
}

_SCRIPT_VOICE_RULES = [
    (re.compile(r"[\u0B80-\u0BFF]"), "ta-IN-PallaviNeural", "ta-IN"),
    (re.compile(r"[\u0C00-\u0C7F]"), "te-IN-ShrutiNeural", "te-IN"),
    (re.compile(r"[\u0A80-\u0AFF]"), "gu-IN-DhwaniNeural", "gu-IN"),
    (re.compile(r"[\u0C80-\u0CFF]"), "kn-IN-SapnaNeural", "kn-IN"),
    (re.compile(r"[\u0D00-\u0D7F]"), "ml-IN-SobhanaNeural", "ml-IN"),
    (re.compile(r"[\u0980-\u09FF]"), "bn-IN-TanishaaNeural", "bn-IN"),
    (re.compile(r"[\u0600-\u06FF]"), "ur-IN-GulNeural", "hi-IN"),
    (re.compile(r"[\u0900-\u097F]"), "hi-IN-SwaraNeural", "hi-IN"),
]

_HINGLISH_HINTS = {
    "kya", "hai", "hain", "hoon", "hu", "tum", "tumhe", "aap", "aapko", "main", "mein", "mera",
    "meri", "mere", "bhai", "yaar", "dost", "accha", "acha", "bahut", "bohot", "nahi", "nhi",
    "kaise", "kaisa", "kaisi", "kyu", "kyun", "kahan", "kab", "kaun", "karo", "karna", "karke",
    "batao", "bata", "btao", "suno", "dekho", "chalo", "thik", "theek", "bilkul", "zaroor",
    "shukriya", "namaste", "kaise", "khushi", "aawaz", "ladki", "banaya", "kisne", "kuch",
    "sab", "abhi", "phir", "toh", "aur", "par", "bhi", "lekin", "matlab", "samajh", "paas",
}


def clean_text_for_speech(text: str) -> str:
    s = str(text or "")
    s = re.sub(r"```[\s\S]*?```", " Maine code screen par share kar diya hai. ", s)
    s = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", s)
    s = re.sub(r"\[[^\]]*·[^\]]*\]", "", s)
    s = re.sub(r"https?://\S+", "", s)
    s = re.sub(r"[`*_>#|~]+", " ", s)
    s = re.sub(
        r"[\U0001F300-\U0001FAFF\U00002600-\U000027BF\U0000FE00-\U0000FE0F\u200d]+",
        "",
        s,
    )
    s = re.sub(r"\s+", " ", s).strip()
    return s[:2400]


def _looks_like_hinglish(text: str) -> bool:
    tokens = re.findall(r"[a-zA-Z]+", text.lower())
    if not tokens:
        return False
    hits = sum(1 for t in tokens if t in _HINGLISH_HINTS)
    return hits >= 2 or (len(tokens) <= 6 and hits >= 1)


def _apply_pronunciation_fixes(text: str, hindi_mode: bool = True) -> str:
    s = str(text or "")
    if hindi_mode:
        # Crisp native Devanagari pronunciation for NEURON AI so TTS never stumbles!
        s = re.sub(r"\bneuron\s+ai\b", "न्यूरॉन ए-आई", s, flags=re.IGNORECASE)
        s = re.sub(r"\bneuronai\b", "न्यूरॉन ए-आई", s, flags=re.IGNORECASE)
        s = re.sub(r"\bneuron\b", "न्यूरॉन", s, flags=re.IGNORECASE)
        s = re.sub(r"\bchatgpt\b", "चैट जीपीटी", s, flags=re.IGNORECASE)
        s = re.sub(r"\bpdf\b", "पीडीएफ", s, flags=re.IGNORECASE)
        s = re.sub(r"\bppt\b", "पीपीटी", s, flags=re.IGNORECASE)
        s = re.sub(r"\bapi\b", "एपीआई", s, flags=re.IGNORECASE)
    else:
        s = re.sub(r"\bneuron\s+ai\b", "Nyoo-ron A-I", s, flags=re.IGNORECASE)
        s = re.sub(r"\bneuron\b", "Nyoo-ron", s, flags=re.IGNORECASE)
    return s


# Ultra-fast instant local Hinglish -> Devanagari phonetic map (< 1ms, zero API delay!)
_FAST_HINGLISH_MAP: Dict[str, str] = {
    "hlo": "हेलो", "helo": "हेलो", "namaste": "नमस्ते", "haan": "हाँ", "han": "हाँ", "ha": "हाँ",
    "nahi": "नहीं", "nhi": "नहीं", "naa": "ना", "kya": "क्या", "hai": "है", "hain": "हैं",
    "hoon": "हूँ", "hu": "हूँ", "hun": "हूँ", "tha": "था", "thi": "थी", "the": "थे",
    "main": "मैं", "mein": "मैं", "mai": "मैं", "mujhe": "मुझे", "mera": "मेरा", "meri": "मेरी", "mere": "मेरे",
    "tum": "तुम", "tumhe": "तुम्हें", "tumhara": "तुम्हारा", "tumhari": "तुम्हारी", "tumhare": "तुम्हारे",
    "aap": "आप", "aapko": "आपको", "aapka": "आपका", "aapki": "आपकी", "aapke": "आपके",
    "hum": "हम", "ham": "हम", "humara": "हमारा", "hamara": "हमारा", "humari": "हमारी", "hamare": "हमारे",
    "yeh": "यह", "ye": "ये", "woh": "वह", "wo": "वो", "yaha": "यहाँ", "yahan": "यहाँ", "wahan": "वहाँ",
    "aur": "और", "ya": "या", "par": "पर", "bhi": "भी", "toh": "तो", "to": "तो", "hi": "ही",
    "lekin": "लेकिन", "magar": "मगर", "kyunki": "क्योंकि", "kyuki": "क्योंकि", "agar": "अगर", "jab": "जब",
    "ab": "अब", "abhi": "अभी", "phir": "फिर", "fir": "फिर", "kab": "कब", "kahan": "कहाँ", "kaha": "कहाँ",
    "kyu": "क्यों", "kyun": "क्यों", "kaise": "कैसे", "kaisa": "कैसा", "kaisi": "कैसी", "kaun": "कौन",
    "kuch": "कुछ", "sab": "सब", "bahut": "बहुत", "bohot": "बहुत", "thoda": "थोड़ा", "thodi": "थोड़ी",
    "zyada": "ज़्यादा", "jada": "ज़्यादा", "kam": "कम", "sirf": "सिर्फ़", "bas": "बस",
    "accha": "अच्छा", "acha": "अच्छा", "achha": "अच्छा", "achhi": "अच्छी", "acchi": "अच्छी", "theek": "ठीक", "thik": "ठीक",
    "badiya": "बढ़िया", "badhiya": "बढ़िया", "sahi": "सही", "galat": "ग़लत", "maza": "मज़ा",
    "jaise": "जैसे", "waise": "वैसे", "dono": "दोनों", "bura": "बुरा", "naya": "नया", "nayi": "नई",
    "bilkul": "बिल्कुल", "zaroor": "ज़रूर", "pakka": "पक्का", "shukriya": "शुक्रिया",
    "batao": "बताओ", "btao": "बताओ", "bata": "बता", "batati": "बताती", "batana": "बताना",
    "suno": "सुनो", "sun": "सुन", "sunna": "सुनना", "dekho": "देखो", "dekh": "देख", "dekhna": "देखना",
    "chalo": "चलो", "chal": "चल", "aao": "आओ", "jao": "जाओ", "karo": "करो", "karna": "करना",
    "karke": "करके", "karti": "करती", "kar": "कर", "rhi": "रही", "rahi": "रही", "raha": "रहा", "rahe": "रहे",
    "sakti": "सकती", "sakta": "सकता", "sakte": "सकते", "gayi": "गई", "gaya": "गया", "gaye": "गए",
    "hui": "हुई", "hua": "हुआ", "hue": "हुए", "liya": "लिया", "diya": "दिया", "kiya": "किया",
    "hona": "होना", "hota": "होता", "hoti": "होती", "hote": "होते", "hoga": "होगा", "hogi": "होगी",
    "aaj": "आज", "kal": "कल", "raat": "रात", "subah": "सुबह", "din": "दिन", "waqt": "वक्त", "samay": "समय",
    "dil": "दिल", "jaan": "जान", "pyaar": "प्यार", "pyar": "प्यार", "pyaari": "प्यारी", "pyara": "प्यारा",
    "khushi": "ख़ुशी", "khush": "ख़ुश", "muskaan": "मुस्कान", "muskan": "मुस्कान", "yaad": "याद",
    "baat": "बात", "baatein": "बातें", "kaam": "काम", "dost": "दोस्त", "yaar": "यार", "saath": "साथ",
    "paas": "पास", "mann": "मन", "man": "मन", "neend": "नींद", "sapna": "सपना", "sapne": "सपने",
    "sawaal": "सवाल", "sawal": "सवाल", "jawab": "जवाब", "madad": "मदद", "matlab": "मतलब",
    "samajh": "समझ", "samjho": "समझो", "lagta": "लगता", "lagti": "लगती", "laga": "लगा", "lagi": "लगी",
    "chahta": "चाहता", "chahti": "चाहती", "chahiye": "चाहिए", "bolo": "बोलो", "bol": "बोल",
    "bolti": "बोलती", "milte": "मिलते", "milna": "मिलना", "hamesha": "हमेशा", "ek": "एक", "do": "दो",
    "koi": "कोई", "kisi": "किसी", "apna": "अपना", "apni": "अपनी", "apne": "अपने", "wala": "वाला",
    "wali": "वाली", "wale": "वाले", "ke": "के", "ki": "की", "ka": "का", "ko": "को", "se": "से", "ne": "ने",
    "pe": "पे", "tak": "तक", "liye": "लिए", "baare": "बारे", "sabse": "सबसे", "pehle": "पहले",
    "baad": "बाद", "sunkar": "सुनकर", "dekhkar": "देखकर", "aawaz": "आवाज़", "ladki": "लड़की",
    "banaya": "बनाया", "kisne": "किसने", "khud": "ख़ुद", "bina": "बिना", "sir": "सर",
}

_WORD_SPLIT_RE = re.compile(r"([A-Za-z']+)")


def _fast_hinglish_to_devanagari(text: str) -> str:
    """Instant dictionary transliteration for common Hinglish words (no LLM latency!)."""
    fixed = _apply_pronunciation_fixes(text, hindi_mode=True)
    parts = _WORD_SPLIT_RE.split(fixed)
    out = []
    for tok in parts:
        low = tok.lower()
        out.append(_FAST_HINGLISH_MAP.get(low, tok))
    return "".join(out)


def _transliterate_hinglish_for_hindi_voice(text: str) -> str:
    """Instant local Devanagari normalization — zero extra Gemini API wait!"""
    return _fast_hinglish_to_devanagari(text)


def pick_indian_female_voice(text: str, language_code: str = "en") -> str:
    code = (language_code or "en").strip().lower()
    for pattern, voice_name, _ in _SCRIPT_VOICE_RULES:
        if len(pattern.findall(text)) >= 3:
            if voice_name == "hi-IN-SwaraNeural":
                if code in {"mr", "kok"}:
                    return "mr-IN-AarohiNeural"
                if code == "ne":
                    return "ne-NP-HemkalaNeural"
            return voice_name
    voice_name, _ = INDIAN_FEMALE_VOICES.get(code, INDIAN_FEMALE_VOICES["en"])
    return voice_name


def _pick_sarvam_lang(text: str, language_code: str = "en") -> str:
    code = (language_code or "en").strip().lower()
    for pattern, _, sarvam_code in _SCRIPT_VOICE_RULES:
        if len(pattern.findall(text)) >= 3:
            if sarvam_code == "hi-IN" and code in {"mr", "kok"}:
                return "mr-IN"
            return sarvam_code
    if code == "hinglish" or _looks_like_hinglish(text):
        return "hi-IN"
    return SARVAM_LANG_MAP.get(code, "en-IN")


def _sarvam_candidates(speaker: str, target_lang: str = "hi-IN") -> list[Tuple[str, str]]:
    sp = (speaker or "simran_hi_latenight").strip().lower()
    # If speaking a regional Indian language (not Hindi/English), automatically use its native female voice!
    if target_lang in SARVAM_REGIONAL_FEMALE:
        reg_voice = SARVAM_REGIONAL_FEMALE[target_lang]
        return [("bulbul:v4-flash", reg_voice)]
    cache_key = f"{sp}:{target_lang}"
    if cache_key in _SARVAM_RESOLVED_SPEAKER_CACHE:
        return [_SARVAM_RESOLVED_SPEAKER_CACHE[cache_key]]
    if sp in SARVAM_FEMALE_SPEAKERS:
        return [("bulbul:v4-flash", sp), ("bulbul:v4-flash", "simran_hi_latenight"), ("bulbul:v4-flash", "sanchita_hi_romantic")]
    if "_" in sp:
        return [("bulbul:v4-flash", sp), ("bulbul:v4-flash", "simran_hi_latenight")]
    return [("bulbul:v3", sp), ("bulbul:v4-flash", "simran_hi_latenight")]


def synthesize_sarvam_audio(text: str, language_code: str = "en") -> Optional[Tuple[bytes, str]]:
    """Call Sarvam AI Bulbul (v4-flash / v3) for hyper-natural emotional Indian female speech."""
    s = get_settings()
    api_key = s.get("SARVAM_API_KEY", "").strip()
    if not api_key:
        return None

    requested_speaker = (s.get("SARVAM_SPEAKER", "simran_hi_latenight") or "simran_hi_latenight").strip().lower()
    try:
        pace = float(s.get("SARVAM_PACE", "0.85") or "0.85")
        pace = max(0.7, min(1.3, pace))
    except ValueError:
        pace = 0.85
    target_lang = _pick_sarvam_lang(text, language_code)
    headers = {
        "api-subscription-key": api_key,
        "Content-Type": "application/json",
    }

    candidates = _sarvam_candidates(requested_speaker, target_lang)
    base_name = requested_speaker.split("_")[0]
    cache_key = f"{requested_speaker}:{target_lang}"

    try:
        client = _get_sarvam_client()
        idx = 0
        while idx < len(candidates) and idx < 8:
            model_id, speaker_id = candidates[idx]
            idx += 1
            if model_id == "bulbul:v4-flash":
                payload = {
                    "text": text[:2400],
                    "language_code": target_lang,
                    "speaker": speaker_id,
                    "model": model_id,
                    "pace": pace,
                    "speech_sample_rate": 24000,
                    "output_audio_codec": "mp3",
                }
                mime_type = "audio/mpeg"
            else:
                payload = {
                    "inputs": [text[:2400]],
                    "target_language_code": target_lang,
                    "speaker": speaker_id,
                    "model": model_id,
                    "speech_sample_rate": 24000,
                    "pace": pace,
                    "loudness": 0.95,
                    "enable_preprocessing": True,
                }
                mime_type = "audio/wav"

            r = client.post(SARVAM_TTS_URL, headers=headers, json=payload)
            if r.status_code >= 400:
                err_text = r.text[:600]
                print(f"[NEURON] Sarvam TTS ({model_id}/{speaker_id}) HTTP {r.status_code}: {err_text[:260]}", flush=True)
                matches = re.findall(rf"\b({re.escape(base_name)}_[a-z0-9_]+)\b", r.text.lower())
                for m in matches:
                    pair = (model_id, m)
                    if pair not in candidates:
                        candidates.insert(idx, pair)
                continue

            data = r.json()
            audios = data.get("audios") or []
            if not audios:
                continue
            audio_bytes = base64.b64decode(audios[0])
            _SARVAM_RESOLVED_SPEAKER_CACHE[cache_key] = (model_id, speaker_id)
            print(
                f"[NEURON] Sarvam {model_id} speaker={speaker_id} lang={target_lang} {mime_type} bytes={len(audio_bytes)}",
                flush=True,
            )
            return audio_bytes, mime_type
    except Exception as e:
        print(f"[NEURON] Sarvam TTS error: {str(e)[:200]}", flush=True)
    return None


async def synthesize_speech_bytes(text: str, language_code: str = "en") -> Tuple[bytes, str, str]:
    """Return (audio_bytes, media_type, engine_label). Uses Sarvam Bulbul first when configured."""
    cleaned = clean_text_for_speech(text)
    if not cleaned:
        return b"", "audio/mpeg", "empty"

    code = (language_code or "en").strip().lower()
    spoken_text = cleaned

    # Normalize Roman-script Hinglish / shorthand into clean Devanagari so BOTH Sarvam Suman/Simran
    # and edge-tts pronounce every Hindi word + "NEURON" with 100% authentic Indian phonics!
    if (code == "hinglish" or _looks_like_hinglish(cleaned)) and len(re.findall(r"[\u0900-\u097F]", cleaned)) < 3:
        translit = _transliterate_hinglish_for_hindi_voice(cleaned)
        if translit != cleaned:
            spoken_text = translit
            code = "hi"
            print("[NEURON] Normalized Hinglish -> Devanagari for crisp female pronunciation", flush=True)
    else:
        is_indic = code != "en" or len(re.findall(r"[\u0900-\u097F]", cleaned)) >= 3
        spoken_text = _apply_pronunciation_fixes(spoken_text, hindi_mode=is_indic)

    # 1) Best option: Sarvam AI Bulbul (run off event loop with reused HTTP client!)
    sarvam_res = await asyncio.to_thread(synthesize_sarvam_audio, spoken_text, code)
    if sarvam_res:
        wav_bytes, mime = sarvam_res
        return wav_bytes, mime, "sarvam"

    # 2) Free fallback: edge-tts (slightly slower & softer)
    voice = pick_indian_female_voice(spoken_text, code)
    print(f"[NEURON] edge-tts voice={voice} chars={len(spoken_text)}", flush=True)
    communicate = edge_tts.Communicate(spoken_text, voice=voice, rate="-6%", pitch="-1Hz")
    chunks = []
    async for ch in communicate.stream():
        if ch.get("type") == "audio" and ch.get("data"):
            chunks.append(ch["data"])
    return b"".join(chunks), "audio/mpeg", voice
