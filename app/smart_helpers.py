from __future__ import annotations

import datetime
import re
import time
from typing import Optional, Tuple


def extract_auto_memory(message: str) -> Optional[str]:
    """Detect natural 'remember this' requests in English or Hinglish."""
    text = (message or "").strip()
    if len(text) < 10 or len(text) > 280:
        return None

    patterns = [
        r"(?:please\s+)?remember\s+(?:that\s+)?(.+)",
        r"(?:save|add)\s+(?:this\s+)?(?:to|in)\s+(?:your\s+)?memory\s*[:\-]?\s*(.+)",
        r"(?:yaad\s+rakh(?:na|o|iye))\s+(?:ki\s+|ke\s+)?(.+)",
        r"(?:note\s+kar\s*(?:lo|lena|le))\s+(?:ki\s+|ke\s+)?(.+)",
    ]
    for pat in patterns:
        m = re.match(pat, text, flags=re.IGNORECASE)
        if m:
            fact = m.group(1).strip().rstrip(".")
            if len(fact) >= 4:
                return fact[0].upper() + fact[1:]
    return None


def extract_reminder_intent(message: str) -> Optional[Tuple[str, int]]:
    """Parse simple natural reminders like 'remind me in 15 minutes to drink water' or 'at 8 pm'."""
    text = (message or "").strip()
    low = text.lower()
    if not re.search(r"\b(remind\s+me|yaad\s+dila(?:na|o|dena)|reminder)\b", low):
        return None

    now = int(time.time())

    # Pattern 1: in N minutes/hours/seconds
    m_rel = re.search(r"\bin\s+(\d+)\s*(sec(?:ond)?s?|min(?:ute)?s?|h(?:ou)?rs?)\b", low)
    if m_rel:
        qty = int(m_rel.group(1))
        unit = m_rel.group(2)
        mult = 1 if unit.startswith("s") else (60 if unit.startswith("m") else 3600)
        due_at = now + max(1, qty) * mult
        task = re.sub(r"\b(remind\s+me|in\s+\d+\s*(?:sec(?:ond)?s?|min(?:ute)?s?|h(?:ou)?rs?)|to|set\s+a\s+reminder)\b", " ", text, flags=re.IGNORECASE)
        task = re.sub(r"\s+", " ", task).strip(" .,:-") or "Reminder from NEURON AI"
        return task, due_at

    # Pattern 2: Hinglish "10 min baad yaad dilana <task>"
    m_hi = re.search(r"\b(\d+)\s*(min(?:ute)?|ghant[ea]|hour|sec)\s*baad\b", low)
    if m_hi:
        qty = int(m_hi.group(1))
        unit = m_hi.group(2)
        mult = 1 if unit.startswith("s") else (60 if unit.startswith("m") else 3600)
        due_at = now + max(1, qty) * mult
        task = re.sub(r"\b(\d+\s*(?:min(?:ute)?|ghant[ea]|hour|sec)\s*baad|yaad\s+dila(?:na|o|dena)|mujhe)\b", " ", text, flags=re.IGNORECASE)
        task = re.sub(r"\s+", " ", task).strip(" .,:-") or "Reminder from NEURON AI"
        return task, due_at

    # Pattern 3: at HH[:MM] am/pm
    m_abs = re.search(r"\bat\s+(\d{1,2})(?::(\d{2}))?\s*(am|pm)?\b", low)
    if m_abs:
        hour = int(m_abs.group(1))
        minute = int(m_abs.group(2) or 0)
        ampm = (m_abs.group(3) or "").lower()
        if ampm == "pm" and hour < 12:
            hour += 12
        elif ampm == "am" and hour == 12:
            hour = 0
        if 0 <= hour <= 23 and 0 <= minute <= 59:
            dt_now = datetime.datetime.now()
            dt_target = dt_now.replace(hour=hour, minute=minute, second=0, microsecond=0)
            if dt_target <= dt_now:
                dt_target += datetime.timedelta(days=1)
            task = re.sub(r"\b(remind\s+me|at\s+\d{1,2}(?::\d{2})?\s*(?:am|pm)?|to|set\s+a\s+reminder)\b", " ", text, flags=re.IGNORECASE)
            task = re.sub(r"\s+", " ", task).strip(" .,:-") or "Reminder from NEURON AI"
            return task, int(dt_target.timestamp())

    return None


def detect_chart_intent(message: str) -> bool:
    low = (message or "").lower()
    if not re.search(r"\b(chart|graph|plot|pie\s*chart|bar\s*chart|line\s*chart)\b", low):
        return False
    return bool(re.search(r"\b(create|make|generate|draw|show|plot|build|banao|bana\s*do|banado)\b", low))
