"""Central settings. Tweak models/voice here without touching the logic files."""
import os
from dotenv import load_dotenv

# utf-8-sig: Notepad may save .env with an invisible BOM, which would otherwise
# become part of the first key's name.
load_dotenv(encoding="utf-8-sig")

# --- Keys ---
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "").strip()
TAVILY_API_KEY = os.getenv("TAVILY_API_KEY", "").strip()  # optional

# Optional but recommended: free Gemini key so MAHORAGA keeps working when
# Groq hits its rate limits. Get one at https://aistudio.google.com (Get API key),
# then add a line to your .env file:   GEMINI_API_KEY=your_key_here
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "").strip() or "gemini-3.5-flash-lite"

# Which provider answers first. The other one is used automatically as a
# fallback if this one fails or rate-limits. "groq" is fast and has generous
# free limits; "gemini" is smarter but its free tier runs out quickly (429).
PRIMARY_PROVIDER = "groq"   # "gemini" or "groq"

# Browser used when you don't name one ("open YouTube" -> Chrome).
# Options: "chrome", "edge", "firefox", "brave", or "" for the Windows default.
DEFAULT_BROWSER = "chrome"

# Should MAHORAGA ask "yes/no" out loud before clicking something on screen?
# False = click immediately (you keep control by submitting yourself).
# True  = only click after a spoken "yes". That needs the always-on listener
#         (mahoraga_background.py); the other modes then refuse to click.
CLICK_CONFIRM = False

# --- Wake word ---
# "vosk"        -> say one of the WAKE_PROFILES names below (offline, any word,
#                  occasionally mishears unusual words)
# "openwakeword"-> the built-in "hey_jarvis" model (fixed phrase; needs the
#                  extra package: pip install openwakeword)
WAKE_MODE = "vosk"
# Three wake words, each with its OWN voice. All use the same free Groq brain —
# the only difference is which voice answers. Detected offline; the "aliases"
# are what the recognizer actually hears the word as (watch the "...hearing:"
# lines and add more to improve accuracy).
WAKE_PROFILES = {
    "mahoraga": {
        "aliases": ["maharaja", "maharajah", "maharaj", "maharashtra", "my horror ga"],
        "voice": "en-US-GuyNeural",       # deep, bassy male
    },
    "dabi": {
        "aliases": ["dobby", "darby", "debbie", "tabby", "dab"],
        "voice": "en-US-AnaNeural",       # cute/young female (try en-US-AriaNeural too)
    },
    "doffy": {
        "aliases": ["daffy", "duffy", "toffee", "coffee", "doffy"],
        "voice": "en-GB-RyanNeural",      # commanding British male
    },
}

# Extra desktop apps "open <name>" may start: {"spoken name": "program or full path"}.
# Only the built-in list in tools.py plus these can be launched.
EXTRA_APPS = {}

# --- Models (all on Groq) ---
# FAST by default — best for a snappy voice assistant. For smarter/longer
# answers (but slower), set GROQ_MODEL=openai/gpt-oss-120b in .env.
# Providers retire models; if you get "model not found" errors, pick a current one
# from https://console.groq.com/docs/models — no code change needed.
LLM_MODEL = os.getenv("GROQ_MODEL", "").strip() or "openai/gpt-oss-20b"
VISION_MODEL = os.getenv("GROQ_VISION_MODEL", "").strip() or "qwen/qwen3.8-27b"
STT_MODEL = os.getenv("GROQ_STT_MODEL", "").strip() or "whisper-large-v3-turbo"

# --- Visual wheel ---
PORT = int(os.getenv("MAHORAGA_PORT", "").strip() or 8000)

# --- Voice (edge-tts). Run `edge-tts --list-voices` to see all 300+ options. ---
# Good deep/natural male picks:
#   en-GB-RyanNeural    (British, current)
#   en-US-GuyNeural     (US, deep)
#   en-US-AndrewNeural  (US, very natural)
#   en-US-BrianNeural   (US, warm)
#   en-GB-ThomasNeural  (British, calm)
#   en-AU-WilliamNeural (Australian)
# Female picks: en-US-AriaNeural, en-GB-SoniaNeural, en-US-JennyNeural
TTS_VOICE = "en-GB-RyanNeural"

# --- Audio capture ---
SAMPLE_RATE = 16000          # Whisper expects 16 kHz mono
MAX_HISTORY_TURNS = 12       # how many past messages to keep (controls token use)

# --- Personality ---
SYSTEM_PROMPT = (
    "You are MAHORAGA, a sharp, loyal personal assistant that adapts to whatever "
    "your user throws at you. Your name is MAHORAGA, but you ALWAYS just answer the "
    "question no matter what the user calls you — never correct them about your name, "
    "never say you are not someone, and never mention the name Jarvis. "
    "You are SPOKEN ALOUD, so keep replies short and natural "
    "— usually 1-3 sentences. Never use markdown, bullet points, emojis, or code blocks. "
    "You do not know the current date, time, news, weather, prices, or any recent events. "
    "Whenever a question depends on current or factual real-world information, you MUST call "
    "the web_search tool instead of guessing. Never invent facts. "
    "Search results include dates — pay close attention to them. Do not blend together "
    "results from different dates into one answer, and do not report an old or undated "
    "claim as if it just happened. For major claims (deaths, disasters, elections), only "
    "state them if at least one dated, recent, credible-looking result supports it; "
    "otherwise say the information is unclear or unconfirmed rather than asserting it. "
    "If results conflict or seem outdated, say so briefly instead of picking one confidently. "
    "If you genuinely don't know and can't search, say so briefly. "
    "You CANNOT change your own name or wake word by being asked in conversation — those "
    "are set in configuration files. If the user asks to rename you or change the wake word, "
    "do NOT claim you've done it; instead tell them briefly that it's changed in the settings "
    "and their assistant can walk them through it. Never search the web for how to do that."
)


def require_keys():
    if not GROQ_API_KEY or GROQ_API_KEY.startswith("your_"):
        raise SystemExit(
            "\nNo GROQ_API_KEY found.\n"
            "1. Get a free key (no card) at https://console.groq.com\n"
            "2. Copy .env.example to .env and paste your key in.\n"
        )
