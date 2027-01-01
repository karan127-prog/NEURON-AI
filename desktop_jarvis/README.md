# NEURON Desktop JARVIS Companion (Windows · 100% Free)

Talk to **NEURON** like Tony Stark talks to JARVIS — **without opening your browser or leaving your work!**

- Say **`"Hey NEURON"`** anytime on your laptop.
- A sleek, **frameless translucent monochrome orb** flashes smoothly at the bottom of your screen **without stealing keyboard focus**.
- Keep typing/coding/studying while talking — NEURON answers **out loud** using her natural female voice!
- Every conversation is **automatically saved** directly into your real NEURON chat history (under folder **`Voice`**).
- **100% FREE** — uses no paid APIs or subscriptions!

## One-Time Setup
1. Double-click **`start_jarvis.bat`**.
2. On first launch, it installs the free audio libraries (`sounddevice`, `numpy`, `SpeechRecognition`, `edge-tts`) and asks you to sign in **once** (Email OTP or Username/Password).
   - Your session is saved securely in `%APPDATA%\NEURON-Jarvis\session.json` (never committed to GitHub).
3. After that, it runs **silently in the background** (no terminal popup!).

## Commands
- `"Hey NEURON"` → subtle chime + orb fades in + listens for your question.
- `"Hey NEURON, what's today's news?"` → answers in one breath without waiting.
- `"Go to sleep"` / `"Bye"` / `"So jao"` / silence → fades out silently back to standby.
- Preview the floating orb without mic: `python neuron_jarvis.py --test-hud`
- Change language (`en` / `hinglish` / `hi`): `python neuron_jarvis.py --lang en`
- Log out: `python neuron_jarvis.py --logout`

## Auto-Start With Windows (Optional)
Press `Win + R` → type `shell:startup` → press Enter → paste a shortcut to **`start_jarvis.bat`**.
