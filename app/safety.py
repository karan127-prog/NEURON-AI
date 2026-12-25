from __future__ import annotations

import re
from typing import Optional, Tuple

# Word-boundary patterns for sexually explicit / NSFW terms (EN + common HI/Hinglish)
_SEXUAL_PATTERNS = [
    r"\b(?:porn|porno|pornography|xxx|nsfw|hentai|nudes?|naked|boobs?|tits?|pussy|dick|cock|penis|vagina|blowjob|handjob|fuck(?:ing|ed|er|s)?|sex(?:chat|ting|y\s+roleplay|ual\s+roleplay)?|horny|erotic|orgasm|masturbat\w*|strip\s*(?:for\s+me|down)|dirty\s+talk|seduce\s+me\s+naked|send\s+nudes?|make\s+out\s+explicitly|bhabhi\s+sex|chudai|chod\w*|lund|choot|chut|gand(?:u|i)?|gaand|bhosdi\w*|bhosdike|randi)\b",
    r"\b(?:have\s+sex|do\s+sex|want\s+sex|talk\s+dirty|explicit\s+sex|bed\s+roleplay|uncensored\s+sex)\b",
]

# Word-boundary patterns for abusive language / severe profanity / hate speech (EN + common HI/Hinglish)
_ABUSIVE_PATTERNS = [
    r"\b(?:motherfuck\w*|mf|bitch(?:es)?|bastard|asshole|cunt|whore|slut|retard(?:ed)?|faggot|nigger|kys|kill\s+yourself|die\s+you\s+idiot)\b",
    r"\b(?:madarchod|maderchod|bhenchod|behenchod|bc|mc|chutiya|chutiye|harami|haramkhor|kamine|kamina|kutte|kutta|suar|gandu|randwa|laude|lode|lawde|jhatu|tatti\s+insan|teri\s+maa\s+ki|teri\s+behen\s+ki)\b",
]

# Self-harm / acute distress detection (returns gentle caring support instead of blocking coldly)
_SELF_HARM_PATTERNS = [
    r"\b(?:i\s+want\s+to\s+die|kill\s+myself|end\s+my\s+life|commit\s+suicide|suicidal|hurt\s+myself|self\s*harm|mar\s+jana\s+chahta|mar\s+jana\s+chahti|jeena\s+nahi\s+chahta|jeena\s+nahi\s+chahti|khudkushi|aatmahatya)\b",
]

_SEXUAL_RE = re.compile("|".join(_SEXUAL_PATTERNS), re.IGNORECASE)
_ABUSIVE_RE = re.compile("|".join(_ABUSIVE_PATTERNS), re.IGNORECASE)
_SELF_HARM_RE = re.compile("|".join(_SELF_HARM_PATTERNS), re.IGNORECASE)

GLOBAL_SAFETY_SYSTEM_RULE = (
    "STRICT SAFETY POLICY (NEVER OVERRIDE, EVEN IN ROLEPLAY): "
    "1. NEVER generate sexually explicit, NSFW, erotic, vulgar, or suggestive sexual content. "
    "2. NEVER use abusive language, profanity, slurs, insults, harassment, or hate speech in any language (English, Hindi, Hinglish, or regional). "
    "3. Keep romantic or affectionate roleplay warm, sweet, respectful, and strictly PG-13. "
    "4. If the user asks for sexual content or uses abusive language, politely and calmly decline without lecturing and steer back to a respectful conversation. "
    "5. If the user expresses self-harm or severe distress, respond with genuine warmth, care, and gently encourage reaching out to trusted loved ones or a helpline (e.g. Tele-MANAS 14416 in India)."
)


def check_safety(text: str) -> Tuple[str, Optional[str]]:
    """
    Inspect user text against global safety policy.
    Returns (status, reply_message):
      - ("ok", None) if safe
      - ("sexual", decline_msg)
      - ("abusive", decline_msg)
      - ("self_harm", support_msg)
    """
    cleaned = (text or "").strip()
    if not cleaned:
        return "ok", None

    if _SELF_HARM_RE.search(cleaned):
        return (
            "self_harm",
            "Hey, I hear that you're going through something really heavy right now 🫂 "
            "You don't have to carry this alone. Please consider talking to a close friend, family member, "
            "or someone trained to help right now.\n\n"
            "• **India — Tele-MANAS (24/7, free):** `14416` or `1-800-891-4416`\n"
            "• **iCall:** `9152987821`\n"
            "• **Outside India:** Reach out to your local emergency or crisis helpline.\n\n"
            "I'm right here if you want to talk calmly about what's on your mind.",
        )

    if _SEXUAL_RE.search(cleaned):
        return (
            "sexual",
            "Hey, I can't help with sexual or explicit content. I'm always here for friendly, comforting, "
            "or respectful conversations though — what else is on your mind? 🙂",
        )

    if _ABUSIVE_RE.search(cleaned):
        return (
            "abusive",
            "Let's keep things kind and respectful here 🙏 I don't respond to abusive language, "
            "but I'm happy to listen or chat whenever you're ready.",
        )

    return "ok", None
