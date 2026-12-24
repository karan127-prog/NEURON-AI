# NEURON AI

Your personal local AI assistant web app built with Python + FastAPI.

## What It Can Do
- **Accurate Q&A** with grounded answers and file citations.
- **Reads multiple file formats**:
  - **Images** (`.png`, `.jpg`, `.jpeg`, `.webp`, `.gif`, `.bmp`) — native vision understanding
  - **PDF** (`.pdf`) — page-by-page text extraction + native Gemini PDF vision fallback for scanned PDFs
  - **Word** (`.docx`) — paragraphs, headings, and tables
  - **Excel & CSV** (`.xlsx`, `.csv`) — exact Python-computed summary stats (totals, averages, min/max, counts, top values) + row previews so math isn't guessed
  - **Text / Code** (`.txt`, `.md`, `.json`, `.log`, `.py`, `.js`, `.html`, `.css`, `.xml`, `.yaml`, `.yml`)
- **Swappable Brains**:
  - **Google Gemini** (default — free tier works with both `AQ.` and `AIza` keys)
  - **Ollama (100% Offline Privacy Mode)** — run local open models privately on your laptop
  - **OpenAI-Compatible API** — NVIDIA NIM (Nemotron), OpenRouter, or Groq

## Setup (Safe API Key Handling)
1. Open the **`.env`** file in this folder (never share it or commit it).
2. Paste your Google AI Studio API key after `GEMINI_API_KEY=`:
   ```env
   GEMINI_API_KEY=AQ.your_real_key_here
   ```
   *(Or start the app first and paste it inside the in-app **Settings** button, which writes to your local `.env`.)*
3. Double-click **`run.bat`** (or run `.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000`).
4. Open [http://127.0.0.1:8000](http://127.0.0.1:8000) in your browser.

## Privacy Note
- On **Google Gemini's free tier**, prompts and uploaded files may be reviewed or used to improve Google's services. Avoid uploading highly confidential files (passwords, bank details, private IDs) on the free tier.
- Switch the brain selector to **Ollama (Offline)** inside NEURON AI whenever you want 100% offline processing on your laptop.
