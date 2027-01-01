"""NEURON Desktop JARVIS Companion (Windows · 100% Free)
-------------------------------------------------------
- Always-on hands-free "Hey NEURON" listener running quietly in background.
- Shows a tiny, sleek, frameless, translucent floating orb WITHOUT stealing focus
  or opening your browser — keep coding, studying, or browsing uninterrupted!
- Answers out loud using NEURON's voice (server /api/tts -> local edge-tts fallback).
- Automatically saves every voice turn straight into your real NEURON chat history!

Usage:
  python neuron_jarvis.py --login      # Sign in once (Email OTP or Username/Password)
  python neuron_jarvis.py              # Run hands-free listener + floating overlay
  python neuron_jarvis.py --test-hud   # Preview the transparent floating orb (3s)
  python neuron_jarvis.py --lang en    # Set speech language (en / hinglish / hi)
  python neuron_jarvis.py --logout     # Clear saved local session
"""
from __future__ import annotations

import argparse
import asyncio
import ctypes
import difflib
import getpass
import io
import json
import math
import os
import pathlib
import queue
import re
import socket
import struct
import sys
import tempfile
import threading
import time
import wave
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional, Tuple

import httpx

# Lazy-imported audio/UI libs so --help / --login work even before audio deps finish
try:
    import tkinter as tk
except Exception:
    tk = None  # type: ignore

APP_TITLE = "NEURON"
DEFAULT_SERVER = "https://neuron-ai-5c2w.onrender.com"
CONFIG_DIR = pathlib.Path(os.environ.get("APPDATA") or pathlib.Path.home()) / "NEURON-Jarvis"
SESSION_FILE = CONFIG_DIR / "session.json"
LOG_FILE = CONFIG_DIR / "jarvis.log"
SESSION_COOKIE_NAME = "neuron_session"

SAMPLE_RATE = 16000
BLOCK_SECONDS = 0.08
WAKE_RE = re.compile(
    r"\b(?:(?:hey|hi|hay|hai|a|play|hello|ok|okay|suno|yo|oye)\s+)?(?:neurone|neuron|nuron|nyuron|neuran|nevron|nyron|neurom|newron|niron|niran|neeran|nirone|neoro|neon|new\s*ron|new\s*run|jarvis|jarvish)\b[\s,.:!?-]*(.*)",
    flags=re.IGNORECASE,
)

_WAKE_TARGETS = ("neuron", "neurone", "nuron", "niran", "jarvis")
_WAKE_PREFIXES = {"hey", "hi", "hay", "hai", "a", "play", "hello", "ok", "okay", "suno", "yo", "oye"}
_WAKE_IGNORE_WORDS = {"anyone", "everyone", "someone", "around", "normal", "neural", "natural", "environment", "learn", "return", "iron", "near", "never", "nine", "none", "noon", "born", "turn"}


def match_wake_phrase(text: str) -> Optional[str]:
    """Return trailing command (possibly empty string '') if text contains a wake phrase, else None."""
    raw = (text or "").strip()
    if not raw:
        return None
    m = WAKE_RE.search(raw)
    if m:
        return (m.group(1) or "").strip()
    # Fuzzy phonetic fallback for Google STT spelling quirks (e.g. 'hey niran', 'a neurone', 'hey nuran')
    words = list(re.finditer(r"[A-Za-z]+", raw))
    for idx, wm in enumerate(words):
        w = wm.group(0).lower()
        if len(w) < 4 or w in _WAKE_IGNORE_WORDS:
            continue
        best = max(difflib.SequenceMatcher(None, w, tgt).ratio() for tgt in _WAKE_TARGETS)
        has_prefix = idx > 0 and words[idx - 1].group(0).lower() in _WAKE_PREFIXES
        if best >= 0.78 or (has_prefix and best >= 0.66):
            trailing = raw[wm.end():].lstrip(" ,.:!?-")
            return trailing
    return None


def log_msg(msg: str) -> None:
    line = f"[{datetime.now().strftime('%H:%M:%S')}] {msg}"
    try:
        print(line, flush=True)
    except Exception:
        pass
    try:
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        with LOG_FILE.open("a", encoding="utf-8") as f:
            f.write(line + "\n")
    except Exception:
        pass
SLEEP_PHRASES = {
    "stop", "go to sleep", "sleep", "sleep neuron", "bye", "bye neuron",
    "so jao", "bas", "thank you neuron", "thanks neuron", "shut up", "band karo",
}

SPEECH_LOCALES = {
    "en": "en-IN",
    "hinglish": "en-IN",
    "hi": "hi-IN",
}
EDGE_VOICES = {
    "en": "en-IN-NeerjaNeural",
    "hinglish": "hi-IN-SwaraNeural",
    "hi": "hi-IN-SwaraNeural",
}


# ---------------------------------------------------------------------------
# Pure-Python Soft Synth Chimes (zero external audio files needed)
# ---------------------------------------------------------------------------
def _make_chime_wav(notes: List[Tuple[float, float, float]], sr: int = 22050) -> bytes:
    total_dur = max(t + d for _, t, d in notes) + 0.05
    n_samples = int(sr * total_dur)
    buf = [0.0] * n_samples
    for freq, start_t, dur in notes:
        i0 = int(start_t * sr)
        n = int(dur * sr)
        for j in range(n):
            idx = i0 + j
            if idx >= n_samples:
                break
            frac = j / max(1, n)
            env = math.sin(math.pi * frac) ** 1.4
            buf[idx] += 0.16 * env * math.sin(2.0 * math.pi * freq * (j / sr))
    out = io.BytesIO()
    with wave.open(out, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        frames = bytearray()
        for sample in buf:
            val = max(-32767, min(32767, int(sample * 32767)))
            frames += struct.pack("<h", val)
        wf.writeframes(bytes(frames))
    return out.getvalue()


def play_chime(kind: str = "wake") -> None:
    if sys.platform != "win32":
        return
    try:
        import winsound
        if kind == "wake":
            wav = _make_chime_wav([(523.25, 0.0, 0.10), (783.99, 0.08, 0.18)])
        else:
            wav = _make_chime_wav([(659.25, 0.0, 0.09), (440.0, 0.07, 0.14)])
        winsound.PlaySound(wav, winsound.SND_MEMORY | winsound.SND_ASYNC)
    except Exception:
        pass


# ---------------------------------------------------------------------------
# Native Windows MP3 Playback (winmm.dll — zero extra C deps!)
# ---------------------------------------------------------------------------
def _mci(cmd: str) -> int:
    if sys.platform != "win32":
        return 0
    return ctypes.windll.winmm.mciSendStringW(cmd, None, 0, 0)


def play_mp3_bytes_blocking(mp3_bytes: bytes, stop_event: Optional[threading.Event] = None) -> None:
    if not mp3_bytes:
        return
    if sys.platform != "win32":
        return
    alias = f"neuron_tts_{int(time.time() * 1000) % 100000}"
    fd, path = tempfile.mkstemp(prefix="neuron_jarvis_", suffix=".mp3")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(mp3_bytes)
        _mci(f"close {alias}")
        if _mci(f'open "{path}" type mpegvideo alias {alias}') != 0:
            return
        _mci(f"play {alias}")
        time.sleep(0.08)
        status_buf = ctypes.create_unicode_buffer(64)
        while True:
            if stop_event and stop_event.is_set():
                _mci(f"stop {alias}")
                break
            ctypes.windll.winmm.mciSendStringW(f"status {alias} mode", status_buf, 64, 0)
            mode = status_buf.value.strip().lower()
            if mode in {"stopped", ""}:
                break
            time.sleep(0.08)
    finally:
        _mci(f"close {alias}")
        try:
            os.unlink(path)
        except Exception:
            pass


def _strip_for_speech(text: str) -> str:
    s = re.sub(r"```[\s\S]*?```", " I've saved the code in your chat. ", text or "")
    s = re.sub(r"`([^`]+)`", r"\1", s)
    s = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", s)
    s = re.sub(r"https?://\S+", "", s)
    s = re.sub(r"[#*_~>]+", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s[:1600]


# ---------------------------------------------------------------------------
# Secure Session Storage (%APPDATA%\NEURON-Jarvis\session.json)
# ---------------------------------------------------------------------------
def load_session() -> Dict[str, Any]:
    if not SESSION_FILE.is_file():
        return {}
    try:
        data = json.loads(SESSION_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def save_session(data: Dict[str, Any]) -> None:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    SESSION_FILE.write_text(json.dumps(data, indent=2), encoding="utf-8")


def clear_session() -> None:
    try:
        SESSION_FILE.unlink(missing_ok=True)
    except Exception:
        pass


def interactive_login(server: str, lang: str = "hinglish") -> Dict[str, Any]:
    server = server.rstrip("/")
    print(f"\n=== {APP_TITLE} Desktop JARVIS Login ({server}) ===")
    print("1) Link Code from NEURON Settings (works with Google, GitHub, Facebook & X)")
    print("2) Username + Password")
    print("3) Email + 6-digit OTP")
    choice = input("Choose [1/2/3]: ").strip() or "1"

    token = ""
    user: Dict[str, Any] = {}
    with httpx.Client(timeout=20.0, follow_redirects=True) as client:
        if choice == "1":
            print("\nOpen NEURON in browser -> Settings -> App & Updates -> 'Get Link Code'")
            code = input("Enter 6-character Link Code: ").strip().upper()
            r = client.post(f"{server}/api/auth/device-exchange", json={"code": code})
            if r.status_code != 200:
                print("Pairing failed:", r.text)
                sys.exit(1)
            body = r.json() or {}
            token = body.get("token") or ""
            user = body.get("user") or {}
        elif choice == "2":
            username = input("Username: ").strip()
            password = getpass.getpass("Password: ")
            r = client.post(f"{server}/api/auth/login", json={"username": username, "password": password})
            if r.status_code != 200:
                print("Login failed:", r.text)
                sys.exit(1)
            token = client.cookies.get(SESSION_COOKIE_NAME) or ""
            user = (r.json() or {}).get("user") or {}
        else:
            email = input("Email ID: ").strip()
            s = client.post(f"{server}/api/auth/email/send-code", json={"email": email})
            if s.status_code != 200:
                print("Error sending OTP:", s.text)
                sys.exit(1)
            print("OTP sent! Check your email inbox.")
            code = input("Enter 6-digit code: ").strip()
            r = client.post(f"{server}/api/auth/email/verify-code", json={"email": email, "code": code})
            if r.status_code != 200:
                print("Login failed:", r.text)
                sys.exit(1)
            token = client.cookies.get(SESSION_COOKIE_NAME) or ""
            user = (r.json() or {}).get("user") or {}

        if not token:
            print("Login succeeded but no session token returned.")
            sys.exit(1)

    sess = {
        "server": server,
        "token": token,
        "username": user.get("username", ""),
        "display_name": user.get("display_name", user.get("username", "")),
        "language": lang,
    }
    save_session(sess)
    print(f"\nLogged in as {sess['display_name']} (@{sess['username']})!")
    print(f"Session saved locally at: {SESSION_FILE}\n")
    return sess


# ---------------------------------------------------------------------------
# NEURON Cloud Client (Streams replies + Saves directly to real DB chats!)
# ---------------------------------------------------------------------------
class NeuronCloudClient:
    def __init__(self, session: Dict[str, Any]) -> None:
        self.server = str(session.get("server") or DEFAULT_SERVER).rstrip("/")
        self.token = str(session.get("token") or "")
        self.display_name = str(session.get("display_name") or "")
        self.language = str(session.get("language") or "hinglish")
        self.chat_id = f"jarvis-{datetime.now().strftime('%Y%m%d-%H%M%S')}"
        self.chat_title = f"🎙 Voice · {datetime.now().strftime('%d %b %I:%M %p')}"
        self.messages: List[Dict[str, Any]] = []
        self.last_turn_at = 0.0

    def _cookies(self) -> Dict[str, str]:
        return {SESSION_COOKIE_NAME: self.token} if self.token else {}

    def verify_session(self) -> Optional[bool]:
        """Return True if valid, False ONLY if server explicitly says unauthenticated, None if server is waking up/offline."""
        try:
            with httpx.Client(timeout=20.0, cookies=self._cookies()) as client:
                r = client.get(f"{self.server}/api/auth/me")
                if r.status_code == 401:
                    return False
                if r.status_code != 200:
                    log_msg(f"Session check got HTTP {r.status_code} (server waking up?); continuing with saved token.")
                    return None
                data = r.json()
                if data.get("authenticated") and data.get("user"):
                    self.display_name = data["user"].get("display_name") or self.display_name
                    return True
                return False
        except Exception as e:
            log_msg(f"Session check network warning ({e}); continuing with saved token.")
            return None

    def _rotate_chat_if_stale(self) -> None:
        # Start a fresh sidebar chat entry if idle > 30 minutes
        if self.last_turn_at and (time.time() - self.last_turn_at) > 1800:
            self.chat_id = f"jarvis-{datetime.now().strftime('%Y%m%d-%H%M%S')}"
            self.chat_title = f"🎙 Voice · {datetime.now().strftime('%d %b %I:%M %p')}"
            self.messages = []

    def ask_and_save(self, user_text: str) -> str:
        self._rotate_chat_if_stale()
        clean_q = (user_text or "").strip()
        if not clean_q:
            return ""
        history = [
            {"role": m["role"], "content": m["content"]}
            for m in self.messages[-10:]
            if m.get("role") in {"user", "assistant"} and m.get("content")
        ]
        self.messages.append({"role": "user", "content": clean_q, "ts": int(time.time() * 1000)})
        if len(self.messages) == 1:
            self.chat_title = f"🎙 {clean_q[:42]}"

        reply_parts: List[str] = []
        used_model = ""
        try:
            with httpx.Client(timeout=90.0, cookies=self._cookies()) as client:
                with client.stream(
                    "POST",
                    f"{self.server}/api/chat/stream",
                    json={
                        "message": clean_q,
                        "provider": "gemini",
                        "model": "auto",
                        "speed_mode": "fast",
                        "web_search": True,
                        "voice_call": True,
                        "language": self.language,
                        "personality": "friendly",
                        "history": history,
                    },
                ) as resp:
                    if resp.status_code == 401:
                        return "Your session expired. Please run login again."
                    resp.raise_for_status()
                    for line in resp.iter_lines():
                        if not line:
                            continue
                        try:
                            ev = json.loads(line)
                        except Exception:
                            continue
                        if ev.get("type") == "chunk" and ev.get("text"):
                            reply_parts.append(ev["text"])
                        elif ev.get("type") == "meta" and ev.get("model"):
                            used_model = str(ev["model"])
        except Exception as e:
            print(f"[JARVIS] chat error: {e}", flush=True)
            return "Sorry, I couldn't reach NEURON right now."

        reply = "".join(reply_parts).strip()
        if not reply:
            return "Sorry, I didn't catch a reply."

        self.messages.append({
            "role": "assistant",
            "content": reply,
            "model": used_model,
            "ts": int(time.time() * 1000),
        })
        self.last_turn_at = time.time()
        self._save_chat_to_server()
        return reply

    def _save_chat_to_server(self) -> None:
        try:
            with httpx.Client(timeout=15.0, cookies=self._cookies()) as client:
                r = client.put(
                    f"{self.server}/api/chats/{self.chat_id}",
                    json={
                        "title": self.chat_title,
                        "customTitle": False,
                        "folder": "Voice",
                        "messages": self.messages,
                    },
                )
                if r.status_code != 200:
                    print(f"[JARVIS] save chat warning: {r.status_code}", flush=True)
        except Exception as e:
            print(f"[JARVIS] save chat error: {e}", flush=True)

    def transcribe_audio_cloud(self, pcm_bytes: bytes) -> Optional[str]:
        """High-accuracy Hinglish/Hindi/English STT via NEURON /api/stt (Gemini native audio)."""
        wav_bytes = pcm16_to_wav(pcm_bytes, SAMPLE_RATE)
        if not wav_bytes:
            return ""
        try:
            with httpx.Client(timeout=18.0, cookies=self._cookies()) as client:
                r = client.post(
                    f"{self.server}/api/stt",
                    params={"language": self.language},
                    files={"audio": ("cmd.wav", wav_bytes, "audio/wav")},
                )
                if r.status_code == 200:
                    return str((r.json() or {}).get("text") or "").strip()
                log_msg(f"Cloud STT HTTP {r.status_code} — falling back to local STT")
        except Exception as e:
            log_msg(f"Cloud STT error ({e}) — falling back to local STT")
        return None

    def synthesize_tts(self, text: str) -> bytes:
        spoken = _strip_for_speech(text)
        if not spoken:
            return b""
        # 1. Try NEURON server TTS (Sarvam / Edge-TTS Indian female voice)
        try:
            with httpx.Client(timeout=20.0, cookies=self._cookies()) as client:
                r = client.post(
                    f"{self.server}/api/tts",
                    json={"text": spoken, "language": self.language},
                )
                if r.status_code == 200 and len(r.content) > 500:
                    return r.content
        except Exception:
            pass
        # 2. Free local Edge-TTS fallback
        try:
            import edge_tts

            voice = EDGE_VOICES.get(self.language, "hi-IN-SwaraNeural")

            async def _gen() -> bytes:
                comm = edge_tts.Communicate(spoken, voice=voice)
                chunks: List[bytes] = []
                async for item in comm.stream():
                    if item.get("type") == "audio" and item.get("data"):
                        chunks.append(item["data"])
                return b"".join(chunks)

            return asyncio.run(_gen())
        except Exception as e:
            print(f"[JARVIS] local TTS fallback failed: {e}", flush=True)
            return b""


# ---------------------------------------------------------------------------
# Frameless Translucent Focus-Safe Floating Orb Overlay (tkinter + Win32)
# ---------------------------------------------------------------------------
class FloatingJarvisHUD:
    TRANSPARENT_KEY = "#010101"

    def __init__(self) -> None:
        self._cmd_q: queue.Queue[Tuple[str, Any]] = queue.Queue()
        self.root: Optional[Any] = None
        self.canvas: Optional[Any] = None
        self.visible = False
        self.mode = "idle"  # listening | thinking | speaking | idle
        self.status_text = "NEURON"
        self.subtitle_text = ""
        self._phase = 0.0
        self._orb_id = None
        self._core_id = None
        self._ring_id = None
        self._status_id = None
        self._sub_id = None

    def show(self, mode: str, status: str, subtitle: str = "") -> None:
        self._cmd_q.put(("show", (mode, status, subtitle)))

    def update(self, mode: str, status: str, subtitle: str = "") -> None:
        self._cmd_q.put(("update", (mode, status, subtitle)))

    def hide(self) -> None:
        self._cmd_q.put(("hide", None))

    def quit(self) -> None:
        self._cmd_q.put(("quit", None))

    def _apply_noactivate(self) -> None:
        if sys.platform != "win32" or not self.root:
            return
        try:
            self.root.update_idletasks()
            hwnd = ctypes.windll.user32.GetParent(self.root.winfo_id())
            if not hwnd:
                hwnd = self.root.winfo_id()
            GWL_EXSTYLE = -20
            WS_EX_NOACTIVATE = 0x08000000
            WS_EX_TOOLWINDOW = 0x00000080
            WS_EX_TOPMOST = 0x00000008
            style = ctypes.windll.user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
            ctypes.windll.user32.SetWindowLongW(
                hwnd, GWL_EXSTYLE, style | WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW | WS_EX_TOPMOST
            )
        except Exception:
            pass

    def _draw_rounded_pill(self, c: Any, x1: int, y1: int, x2: int, y2: int, r: int, **kw: Any) -> None:
        pts = [
            x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r,
            x2, y2 - r, x2, y2, x2 - r, y2, x1 + r, y2,
            x1, y2, x1, y2 - r, x1, y1 + r, x1, y1,
        ]
        c.create_polygon(pts, smooth=True, **kw)

    def run_mainloop(self) -> None:
        if tk is None:
            print("[JARVIS] tkinter unavailable — running headless.", flush=True)
            return
        root = tk.Tk()
        self.root = root
        root.overrideredirect(True)
        root.attributes("-topmost", True)
        root.attributes("-alpha", 0.88)
        root.configure(bg=self.TRANSPARENT_KEY)
        if sys.platform == "win32":
            root.attributes("-transparentcolor", self.TRANSPARENT_KEY)

        w, h = 420, 88
        sw = root.winfo_screenwidth()
        sh = root.winfo_screenheight()
        x = (sw - w) // 2
        y = sh - h - 54
        root.geometry(f"{w}x{h}+{x}+{y}")

        c = tk.Canvas(root, width=w, height=h, bg=self.TRANSPARENT_KEY, highlightthickness=0, bd=0)
        c.pack()
        self.canvas = c

        # Sleek monochrome translucent pill backdrop
        self._draw_rounded_pill(c, 4, 8, w - 4, h - 8, 34, fill="#111111", outline="#3f3f3f", width=1)
        # Pulsing monochrome orb on the left
        self._ring_id = c.create_oval(20, 18, 72, 70, outline="#7a7a7a", width=2)
        self._orb_id = c.create_oval(28, 26, 64, 62, fill="#d9d9d9", outline="#ffffff", width=1)
        self._core_id = c.create_oval(38, 36, 54, 52, fill="#ffffff", outline="")
        # Status + live 1-line subtitle
        self._status_id = c.create_text(90, 32, anchor="w", text="NEURON", fill="#f5f5f5", font=("Segoe UI", 11, "bold"))
        self._sub_id = c.create_text(90, 56, anchor="w", width=310, text="", fill="#b5b5b5", font=("Segoe UI", 9))

        self._apply_noactivate()
        root.withdraw()
        self._tick()
        root.mainloop()

    def _tick(self) -> None:
        if not self.root or not self.canvas:
            return
        while True:
            try:
                cmd, payload = self._cmd_q.get_nowait()
            except queue.Empty:
                break
            if cmd == "quit":
                self.root.destroy()
                return
            if cmd == "hide":
                self.visible = False
                self.mode = "idle"
                self.root.withdraw()
            elif cmd in {"show", "update"}:
                mode, status, subtitle = payload
                self.mode = mode
                self.status_text = status
                self.subtitle_text = (subtitle or "")[:88]
                self.canvas.itemconfigure(self._status_id, text=self.status_text)
                self.canvas.itemconfigure(self._sub_id, text=self.subtitle_text)
                if not self.visible:
                    self.visible = True
                    self.root.deiconify()
                    self.root.attributes("-topmost", True)
                    self._apply_noactivate()

        if self.visible:
            speed = {"listening": 0.24, "thinking": 0.36, "speaking": 0.45}.get(self.mode, 0.12)
            self._phase += speed
            pulse = 0.5 + 0.5 * math.sin(self._phase)
            pad = 2 + int(pulse * (7 if self.mode == "speaking" else 4))
            cx, cy = 46, 44
            r_ring = 22 + pad
            r_orb = 15 + int(pulse * (4 if self.mode == "speaking" else 2))
            self.canvas.coords(self._ring_id, cx - r_ring, cy - r_ring, cx + r_ring, cy + r_ring)
            self.canvas.coords(self._orb_id, cx - r_orb, cy - r_orb, cx + r_orb, cy + r_orb)
            ring_col = "#ffffff" if pulse > 0.55 and self.mode in {"listening", "speaking"} else "#666666"
            self.canvas.itemconfigure(self._ring_id, outline=ring_col)
            self.root.after(35, self._tick)
        else:
            self.root.after(90, self._tick)


# ---------------------------------------------------------------------------
# Microphone VAD & Free Speech Recognition (sounddevice + SpeechRecognition)
# ---------------------------------------------------------------------------
def pcm16_to_wav(pcm_bytes: bytes, sample_rate: int = SAMPLE_RATE) -> bytes:
    if not pcm_bytes:
        return b""
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm_bytes)
    return buf.getvalue()


def listen_utterance(
    max_seconds: float = 10.0,
    silence_seconds: float = 1.05,
    start_timeout: float = 6.0,
    threshold_mult: float = 2.2,
    stop_event: Optional[threading.Event] = None,
    device: Optional[int] = None,
) -> Tuple[Optional[bytes], float]:
    """Capture a single spoken utterance at the mic's native sample rate, cleanly resampled to 16kHz PCM16."""
    import numpy as np
    import sounddevice as sd

    try:
        dev_sr = int(sd.query_devices(device, "input").get("default_samplerate") or SAMPLE_RATE)
    except Exception:
        dev_sr = SAMPLE_RATE
    rec_sr = dev_sr if dev_sr in (16000, 32000, 44100, 48000) else SAMPLE_RATE

    block_size = int(rec_sr * BLOCK_SECONDS)
    frames: List[bytes] = []
    speech_started = False
    started_at = time.monotonic()
    last_voice_at = started_at
    noise_floor = 0.0025
    min_abs_threshold = 0.0038
    max_peak = 0.0

    audio_q: queue.Queue[bytes] = queue.Queue()

    def callback(indata, frame_count, time_info, status):
        audio_q.put(bytes(indata))

    with sd.RawInputStream(
        samplerate=rec_sr,
        blocksize=block_size,
        dtype="int16",
        channels=1,
        device=device,
        callback=callback,
    ):
        while True:
            if stop_event and stop_event.is_set():
                return None, max_peak
            now = time.monotonic()
            if not speech_started and (now - started_at) > start_timeout:
                return None, max_peak
            if speech_started and (now - started_at) > max_seconds:
                break
            try:
                raw = audio_q.get(timeout=0.2)
            except queue.Empty:
                continue
            arr = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
            rms = float(np.sqrt(np.mean(arr * arr))) if len(arr) else 0.0
            peak = float(np.max(np.abs(arr))) if len(arr) else 0.0
            if peak > max_peak:
                max_peak = peak
            thresh = max(min_abs_threshold, noise_floor * threshold_mult)

            if rms >= thresh:
                if not speech_started:
                    speech_started = True
                    started_at = now
                last_voice_at = now
                frames.append(raw)
            else:
                if not speech_started:
                    noise_floor = 0.92 * noise_floor + 0.08 * min(rms, 0.02)
                    # Keep ~0.64s rolling pre-buffer (8 blocks) so the first word 'Hey' is never clipped!
                    frames.append(raw)
                    if len(frames) > 8:
                        frames.pop(0)
                else:
                    frames.append(raw)
                    if (now - last_voice_at) >= silence_seconds:
                        break

    if not speech_started or len(frames) < 4:
        return None, max_peak
    arr_all = np.frombuffer(b"".join(frames), dtype=np.int16).astype(np.float32)
    # Resample cleanly from native USB mic rate (44.1/48kHz) -> 16kHz mono
    if rec_sr != SAMPLE_RATE and len(arr_all) > 0:
        n_out = int(len(arr_all) * SAMPLE_RATE / rec_sr)
        x_old = np.linspace(0.0, 1.0, len(arr_all), endpoint=False)
        x_new = np.linspace(0.0, 1.0, n_out, endpoint=False)
        arr_all = np.interp(x_new, x_old, arr_all)
    # Gentle auto-gain (cap 3.0x so USB hiss isn't amplified!)
    cur_peak = float(np.max(np.abs(arr_all))) if len(arr_all) else 0.0
    if 300.0 < cur_peak < 14000.0:
        gain = min(3.0, 20000.0 / cur_peak)
        arr_all = np.clip(arr_all * gain, -32767.0, 32767.0)
    return arr_all.astype(np.int16).tobytes(), max_peak


def transcribe_candidates(pcm_bytes: bytes, locale: str = "en-IN") -> List[str]:
    """Return top Google STT candidate transcripts (helps catch 'hey neuron' even if #1 is slightly off)."""
    import speech_recognition as sr

    rec = sr.Recognizer()
    audio = sr.AudioData(pcm_bytes, SAMPLE_RATE, 2)
    try:
        res = rec.recognize_google(audio, language=locale, show_all=True)
        if isinstance(res, dict):
            alts = res.get("alternative") or []
            return [str(a.get("transcript") or "").strip() for a in alts if a.get("transcript")]
        if isinstance(res, str) and res.strip():
            return [res.strip()]
        return []
    except sr.UnknownValueError:
        return []
    except Exception as e:
        log_msg(f"STT error: {e}")
        return []


def transcribe_pcm16(pcm_bytes: bytes, locale: str = "en-IN") -> str:
    cands = transcribe_candidates(pcm_bytes, locale=locale)
    return cands[0] if cands else ""


def _active_input_name(device: Optional[int] = None) -> str:
    try:
        import sounddevice as sd
        # Refresh PortAudio's view so newly connected Bluetooth headsets are picked up cleanly!
        sd._terminate()
        sd._initialize()
        info = sd.query_devices(device, "input")
        return str(info.get("name") or "default")
    except Exception:
        return "default"


def _hotkey_listener(hotkey_event: threading.Event, stop_event: threading.Event) -> None:
    """Register Windows global hotkey Ctrl+Shift+Space (100% reliable backup to wake word)."""
    if sys.platform != "win32":
        return
    try:
        import ctypes.wintypes as wt
        user32 = ctypes.windll.user32
        MOD_CONTROL = 0x0002
        MOD_SHIFT = 0x0004
        MOD_NOREPEAT = 0x4000
        VK_SPACE = 0x20
        HOTKEY_ID = 101
        if not user32.RegisterHotKey(None, HOTKEY_ID, MOD_CONTROL | MOD_SHIFT | MOD_NOREPEAT, VK_SPACE):
            log_msg("Hotkey Ctrl+Shift+Space already in use by another app.")
            return
        log_msg("Global hotkey ready: Ctrl+Shift+Space")
        msg = wt.MSG()
        while not stop_event.is_set():
            # Non-blocking peek so thread exits cleanly on stop_event
            if user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 1):
                if msg.message == 0x0312 and msg.wParam == HOTKEY_ID:  # WM_HOTKEY
                    log_msg("HOTKEY TRIGGERED: Ctrl+Shift+Space")
                    hotkey_event.set()
            else:
                time.sleep(0.05)
        user32.UnregisterHotKey(None, HOTKEY_ID)
    except Exception as e:
        log_msg(f"Hotkey listener error: {e}")


def _jarvis_worker(
    cloud: NeuronCloudClient,
    hud: FloatingJarvisHUD,
    stop_event: threading.Event,
    on_ready: Optional[Callable[[], None]] = None,
    device: Optional[int] = None,
    hotkey_event: Optional[threading.Event] = None,
) -> None:
    locale = SPEECH_LOCALES.get(cloud.language, "en-IN")
    last_mic_name = _active_input_name(device)
    log_msg(f"Listening on mic: {last_mic_name} (lang={cloud.language}, locale={locale})")
    if on_ready:
        on_ready()

    silent_cycles = 0
    warned_silent = False
    cycle_num = 0

    while not stop_event.is_set():
        cycle_num += 1
        # Check global hotkey first for instant zero-latency trigger!
        triggered_by_hotkey = bool(hotkey_event and hotkey_event.is_set())
        if triggered_by_hotkey:
            hotkey_event.clear()
            pending_cmd = ""
            matched_text = "Ctrl+Shift+Space"
        else:
            # Every ~25 seconds on passive standby, check if user connected/disconnected a Bluetooth headset
            if cycle_num % 4 == 0 and device is None:
                try:
                    import sounddevice as sd
                    cur_name = str(sd.query_devices(None, "input").get("name") or "default")
                    if cur_name != last_mic_name:
                        last_mic_name = cur_name
                        log_msg(f"Switched mic -> {last_mic_name}")
                except Exception:
                    pass

            # Passive standby - NO overlay visible while you work!
            try:
                pcm, peak = listen_utterance(
                    max_seconds=6.5, silence_seconds=0.95, start_timeout=4.0, stop_event=stop_event, device=device
                )
            except Exception as e:
                log_msg(f"Mic stream error: {e}")
                time.sleep(1.2)
                continue
            if hotkey_event and hotkey_event.is_set():
                continue
            if not pcm or stop_event.is_set():
                continue
            silent_cycles = 0
            warned_silent = False
            cands = transcribe_candidates(pcm, locale=locale)
            pending_cmd = None
            matched_text = ""
            for c in cands:
                hit = match_wake_phrase(c)
                if hit is not None:
                    pending_cmd = hit
                    matched_text = c
                    break
            # English fallback check on short wake utterances (en-US nails 'Hey NEURON' much better than en-IN!)
            if pending_cmd is None and locale != "en-US" and len(pcm) <= int(SAMPLE_RATE * 2 * 4.5):
                us_cands = transcribe_candidates(pcm, locale="en-US")
                for c in us_cands:
                    hit = match_wake_phrase(c)
                    if hit is not None:
                        pending_cmd = hit
                        matched_text = f"[en-US] {c}"
                        break
                if pending_cmd is None and us_cands:
                    cands = list(dict.fromkeys((cands or []) + us_cands))
            if not cands:
                continue
            log_msg(f"Heard: {cands[:4]!r} (peak={peak:.4f})")
            if pending_cmd is None:
                continue

        log_msg(f"WAKE DETECTED: {matched_text!r} -> cmd={pending_cmd!r}")
        play_chime("wake")
        first = (cloud.display_name or "").split()[0] if cloud.display_name else ""

        # Active translucent overlay session - NEVER opens browser, NEVER steals focus!
        hud.show("listening", "NEURON · Listening", pending_cmd or (f"Haan {first}, bolo!" if first else "Listening..."))

        if not pending_cmd:
            ack = f"Haan {first}, bolo." if cloud.language != "en" and first else ("Yes, I'm listening." if cloud.language == "en" else "Haan, bolo.")
            ack_audio = cloud.synthesize_tts(ack)
            if ack_audio:
                play_mp3_bytes_blocking(ack_audio, stop_event=stop_event)

        # Conversation loop: stays floating until silence or sleep phrase
        while not stop_event.is_set():
            if pending_cmd:
                user_q = pending_cmd
                pending_cmd = ""
            else:
                hud.update("listening", "NEURON · Listening", "Speak naturally…")
                q_pcm, _ = listen_utterance(
                    max_seconds=16.0, silence_seconds=1.15, start_timeout=6.5, stop_event=stop_event, device=device
                )
                if not q_pcm:
                    break
                # Prefer Gemini native audio (/api/stt) — far more accurate for Hinglish/Hindi!
                cloud_txt = cloud.transcribe_audio_cloud(q_pcm)
                user_q = cloud_txt if cloud_txt is not None else transcribe_pcm16(q_pcm, locale=locale)
                if not user_q:
                    break
                log_msg(f"Command ({'gemini' if cloud_txt is not None else 'local'}): {user_q!r}")

            low = user_q.lower().replace(".", "").replace("!", "").strip()
            if low in SLEEP_PHRASES:
                play_chime("sleep")
                break

            hud.update("thinking", "NEURON · Thinking", user_q)
            reply = cloud.ask_and_save(user_q)
            log_msg(f"Reply: {reply[:140]!r}")
            spoken_preview = _strip_for_speech(reply)
            hud.update("speaking", "NEURON · Speaking", spoken_preview)
            mp3 = cloud.synthesize_tts(reply)
            if mp3:
                play_mp3_bytes_blocking(mp3, stop_event=stop_event)

        play_chime("sleep")
        hud.hide()


def main() -> None:
    parser = argparse.ArgumentParser(description="NEURON Desktop JARVIS Companion")
    parser.add_argument("--server", default=DEFAULT_SERVER, help="NEURON server URL")
    parser.add_argument("--lang", default=None, choices=["en", "hinglish", "hi"], help="Voice language")
    parser.add_argument("--login", action="store_true", help="Sign in and save session locally")
    parser.add_argument("--logout", action="store_true", help="Delete saved local session")
    parser.add_argument("--test-hud", action="store_true", help="Preview the transparent floating orb for 4s")
    parser.add_argument("--mic", type=int, default=None, help="Input microphone device index (see --diag)")
    parser.add_argument("--diag", action="store_true", help="List mics and test live input level")
    args = parser.parse_args()

    if args.diag:
        import numpy as np
        import sounddevice as sd
        print("Default (in, out):", sd.default.device)
        for i, d in enumerate(sd.query_devices()):
            if d["max_input_channels"] > 0:
                print(f"  [{i}] {d['name']} (sr={int(d['default_samplerate'])})")
        r = sd.rec(int(1.5 * SAMPLE_RATE), samplerate=SAMPLE_RATE, channels=1, dtype="int16", device=args.mic)
        sd.wait()
        a = r.astype(np.float32) / 32768.0
        peak = float(np.max(np.abs(a)))
        rms = float(np.sqrt(np.mean(a * a)))
        print(f"Live 1.5s sample: RMS={rms:.5f} PEAK={peak:.5f}")
        if peak < 0.0001:
            print("WARNING: PURE SILENCE! Check Windows Settings -> Privacy & security -> Microphone -> Let desktop apps access your microphone, and check mute key / input volume!")
        return

    if args.logout:
        clear_session()
        print("Cleared saved NEURON Jarvis session.")
        return

    if args.test_hud:
        hud = FloatingJarvisHUD()

        def _demo():
            time.sleep(0.2)
            play_chime("wake")
            hud.show("listening", "NEURON · Listening", "Hey NEURON, what's today's news?")
            time.sleep(1.8)
            hud.update("thinking", "NEURON · Thinking", "Checking live headlines…")
            time.sleep(1.3)
            hud.update("speaking", "NEURON · Speaking", "Here are the top headlines for today!")
            time.sleep(1.8)
            play_chime("sleep")
            hud.hide()
            time.sleep(0.2)
            hud.quit()

        threading.Thread(target=_demo, daemon=True).start()
        hud.run_mainloop()
        return

    sess = load_session()
    if args.login or not sess.get("token"):
        sess = interactive_login(args.server, lang=args.lang or "hinglish")
    elif args.lang:
        sess["language"] = args.lang
        save_session(sess)

    cloud = NeuronCloudClient(sess)
    ver = cloud.verify_session()
    if ver is False:
        log_msg("Saved session is expired or invalid.")
        if sys.stdin and sys.stdin.isatty():
            print("[JARVIS] Saved session is expired or invalid. Please log in again.")
            sess = interactive_login(sess.get("server") or args.server, lang=args.lang or sess.get("language") or "hinglish")
            cloud = NeuronCloudClient(sess)
        else:
            # Running headless under pythonw.exe — flash warning HUD instead of crashing on input()!
            hud = FloatingJarvisHUD()
            def _exp():
                hud.show("idle", "NEURON · Session Expired", "Double-click start_jarvis.bat to sign in")
                time.sleep(5.0)
                hud.quit()
            threading.Thread(target=_exp, daemon=True).start()
            hud.run_mainloop()
            return

    # Single-instance guard so double-clicking start_jarvis.bat twice won't spawn duplicate listeners
    lock_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        lock_sock.bind(("127.0.0.1", 47391))
    except OSError:
        log_msg("Another NEURON JARVIS instance is already running — exiting duplicate.")
        return

    # Quick startup flash so Karan knows JARVIS is armed and quietly waiting in standby!
    hud = FloatingJarvisHUD()
    stop_event = threading.Event()
    hotkey_event = threading.Event()

    def _ready_flash():
        play_chime("wake")
        hud.show("listening", "NEURON · Ready", "Say 'Hey NEURON' or press Ctrl+Shift+Space")
        time.sleep(2.0)
        hud.hide()

    threading.Thread(target=_hotkey_listener, args=(hotkey_event, stop_event), daemon=True).start()
    t = threading.Thread(target=_jarvis_worker, args=(cloud, hud, stop_event, _ready_flash, args.mic, hotkey_event), daemon=True)
    t.start()
    try:
        hud.run_mainloop()
    finally:
        stop_event.set()


if __name__ == "__main__":
    main()
