"""The assistant's connection to the real world: web search, clock, and actions.

web_search uses Tavily if a key is set, else DuckDuckGo (no key).
open_website opens sites ("open YouTube"), optionally in a specific browser.
open_app launches desktop programs ("open Spotify", "open Notepad").
"""
import datetime
import re
from urllib.parse import quote_plus, urlparse

import requests

import config
import launcher

try:
    from ddgs import DDGS
except ImportError:  # older package name
    from duckduckgo_search import DDGS  # type: ignore


# ---------------- web search ----------------
def _search_tavily(query: str, max_results: int = 5) -> str:
    resp = requests.post(
        "https://api.tavily.com/search",
        json={"api_key": config.TAVILY_API_KEY, "query": query,
              "max_results": max_results, "include_answer": True,
              "topic": "news", "days": 14},  # bias toward the last 2 weeks
        timeout=20,
    )
    resp.raise_for_status()
    data = resp.json()
    lines = []
    if data.get("answer"):
        lines.append(f"Summary: {data['answer']}")
    for r in data.get("results", []):
        date = r.get("published_date", "date unknown")
        lines.append(f"- [{date}] {r.get('title','')}: {r.get('content','')} ({r.get('url','')})")
    return "\n".join(lines) or "No results found."


def _search_duckduckgo(query: str, max_results: int = 5) -> str:
    with DDGS() as ddgs:
        # timelimit='m' = results from roughly the last month, for freshness
        results = list(ddgs.text(query, max_results=max_results, timelimit="m"))
        if not results:  # fall back to unrestricted if nothing recent found
            results = list(ddgs.text(query, max_results=max_results))
    if not results:
        return "No results found."
    return "\n".join(
        f"- {r.get('title','')}: {r.get('body','')} ({r.get('href','')})" for r in results
    )


def web_search(query: str) -> str:
    """Search the live web and return a short, readable result block, with
    today's date attached so the model can judge what's actually current."""
    today = datetime.datetime.now().strftime("%A, %B %d, %Y")
    try:
        if config.TAVILY_API_KEY:
            body = _search_tavily(query)
        else:
            body = _search_duckduckgo(query)
    except Exception as e:
        return f"Search failed: {e}"
    return f"(Today's date is {today}. Weigh results by their date — prefer the newest and be skeptical of anything undated or that contradicts today's date.)\n{body}"


def get_current_datetime() -> str:
    """Return the user's current local date and time."""
    return datetime.datetime.now().astimezone().strftime("%A, %d %B %Y, %I:%M %p %Z")


# ---------------- open websites / apps ----------------
_SITES = {
    "youtube": "https://www.youtube.com", "gmail": "https://mail.google.com",
    "google": "https://www.google.com", "maps": "https://maps.google.com",
    "google maps": "https://maps.google.com", "drive": "https://drive.google.com",
    "github": "https://github.com", "reddit": "https://www.reddit.com",
    "twitter": "https://x.com", "x": "https://x.com",
    "instagram": "https://www.instagram.com", "facebook": "https://www.facebook.com",
    "linkedin": "https://www.linkedin.com", "netflix": "https://www.netflix.com",
    "amazon": "https://www.amazon.ca", "whatsapp": "https://web.whatsapp.com",
    "chatgpt": "https://chat.openai.com", "claude": "https://claude.ai",
    "spotify": "https://open.spotify.com",
}

_BROWSERS = {
    "chrome": "chrome", "google chrome": "chrome",
    "edge": "msedge", "microsoft edge": "msedge",
    "firefox": "firefox", "brave": "brave",
}

_APP_ALIASES = {
    "chrome": "chrome", "google chrome": "chrome",
    "edge": "msedge", "microsoft edge": "msedge",
    "firefox": "firefox", "brave": "brave",
    "notepad": "notepad", "calculator": "calc", "calc": "calc",
    "paint": "mspaint", "file explorer": "explorer", "explorer": "explorer",
    "command prompt": "cmd", "cmd": "cmd", "powershell": "powershell",
    "terminal": "wt", "windows terminal": "wt",
    "task manager": "taskmgr", "settings": "ms-settings:",
    "word": "winword", "microsoft word": "winword",
    "excel": "excel", "powerpoint": "powerpnt",
    "vs code": "code", "vscode": "code", "visual studio code": "code", "code": "code",
    "spotify": "spotify", "camera": "microsoft.windows.camera:",
    "photos": "ms-photos:", "calendar": "outlookcal:", "mail": "outlookmail:",
}


def _to_url(text: str) -> str:
    t = (text or "").strip()
    low = t.lower().rstrip("/")
    if low in _SITES:
        return _SITES[low]
    if t.startswith(("http://", "https://")):
        return t
    if "." in t and " " not in t:
        return "https://" + t
    return "https://www.google.com/search?q=" + quote_plus(t)


_SITE_LABELS = {"youtube": "YouTube", "github": "GitHub", "chatgpt": "ChatGPT",
                "linkedin": "LinkedIn", "whatsapp": "WhatsApp", "x": "Twitter"}


def _label(page: str) -> str:
    """A clean, speakable name for a URL (e.g. 'YouTube' not the full link)."""
    for site, url in _SITES.items():
        if page == url:
            return _SITE_LABELS.get(site, site.title())
    host = (urlparse(page).hostname or "").removeprefix("www.")
    name = host.split(".")[0] or "the page"
    return _SITE_LABELS.get(name, name.capitalize())


def _browser_exe(browser: str = "") -> str:
    """Program name for a browser, or "" for the system default."""
    wanted = (browser or "").strip().lower()
    return _BROWSERS.get(wanted) or _BROWSERS.get(config.DEFAULT_BROWSER, "")


def open_website(site: str = "", url: str = "", query: str = "", browser: str = "") -> str:
    """Open a website, optionally in a named browser (chrome/edge/firefox/brave)."""
    page = _to_url(site or url or query)
    try:
        launcher.open_url(page, _browser_exe(browser))
        return f"Opening {_label(page)}."
    except Exception as e:
        return f"Couldn't open it: {e}"


def play_youtube(query: str = "", video: str = "") -> str:
    """Find the top YouTube result for a query and open it playing directly —
    no clicking needed, the watch page itself is the top result.
    If the user refers to what's ON THEIR SCREEN ("the first video", "this
    one"), we read the screen first to get the real title, then play that."""
    q = (query or video).strip()
    if not q:
        return "Tell me what to play."

    # "first video on the screen" etc. -> actually look at the screen
    screen_ref = re.search(
        r"\bon (the |my )?screen\b|\b(first|top|this|that) (video|one)\b", q, re.I)
    if screen_ref:
        title = read_screen(
            "Look at the YouTube page. What is the title of the FIRST/topmost "
            "video shown? Reply with ONLY the exact title text, nothing else.")
        if title and not title.lower().startswith(("i couldn't", "screen reading failed")):
            q = title.strip().strip('"')

    try:
        from yt_dlp import YoutubeDL
        opts = {"quiet": True, "no_warnings": True, "extract_flat": True,
                "noplaylist": True, "skip_download": True}
        with YoutubeDL(opts) as ydl:
            info = ydl.extract_info(f"ytsearch1:{q}", download=False)
        entries = (info or {}).get("entries") or []
        if not entries:
            return f"I couldn't find anything on YouTube for {q}."
        entry = entries[0]
        vid_url = entry.get("url") or f"https://www.youtube.com/watch?v={entry.get('id','')}"
        title = entry.get("title") or q
        launcher.open_url(vid_url, _browser_exe())
        return f"Playing {title} on YouTube."
    except ImportError:
        return ("The yt-dlp package isn't installed — run: pip install yt-dlp")
    except Exception as e:
        return f"Couldn't play that: {e}"


def open_app(name: str = "", app: str = "") -> str:
    """Launch a desktop application by name (Spotify, Notepad, Chrome, etc.).
    Only names in _APP_ALIASES / config.EXTRA_APPS work: the name comes from the
    LLM, so it is looked up, never run."""
    label = (name or app).strip()
    apps = {**_APP_ALIASES, **{k.lower(): v for k, v in config.EXTRA_APPS.items()}}
    target = apps.get(label.lower())
    if not target:
        return (f"I don't have {label or 'that app'} on my list of apps. "
                "You can add it to the apps list in the settings.")
    try:
        launcher.open_program(target)
        return f"Opening {label}."
    except Exception as e:
        return f"Couldn't open {label}: {e}"


# ---------------- look at the screen (vision) ----------------
def _strip_thinking(text: str) -> str:
    """Reasoning models may put their scratch work in <think> tags - drop it."""
    return re.sub(r"<think>.*?(</think>|$)", "", text or "", flags=re.DOTALL).strip()


def read_screen(question: str = "") -> str:
    """Screenshot the screen and answer a question about what's shown."""
    try:
        import base64
        import io
        from PIL import ImageGrab
        img = ImageGrab.grab()              # capture the current screen
        img.thumbnail((1400, 1400))         # shrink to keep it fast
        buf = io.BytesIO()
        img.convert("RGB").save(buf, format="JPEG", quality=70)
        b64 = base64.b64encode(buf.getvalue()).decode()
    except Exception as e:
        return f"I couldn't capture the screen: {e}"

    ask = question.strip() or "the question or content shown on screen"
    prompt = (
        f"Look at this screenshot and address: {ask}. "
        "Answer concisely in 1-2 sentences suitable to be spoken aloud. "
        "If it's a multiple-choice question, state the correct option clearly "
        "and give a brief reason. Do not describe the whole screen."
    )
    try:
        from groq import Groq
        client = Groq(api_key=config.GROQ_API_KEY)
        resp = client.chat.completions.create(
            model=config.VISION_MODEL,
            messages=[{
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {"type": "image_url",
                     "image_url": {"url": f"data:image/jpeg;base64,{b64}"}},
                ],
            }],
            temperature=0.2,
            max_tokens=1500,
        )
        return _strip_thinking(resp.choices[0].message.content) or \
            "I couldn't make out anything useful on the screen."
    except Exception as e:
        return f"Screen reading failed: {e}"


# ---------------- click something on screen (guarded) ----------------
# This is the one tool that MOVES YOUR MOUSE AND CLICKS. With
# config.CLICK_CONFIRM = True it asks _confirm_click() for your explicit "yes"
# first (and refuses if there is no way to ask). With the default, False, it
# clicks straight away. The confirmation function is injected by the voice loop.
_confirm_click = None          # set by mahoraga_background.py
_speak = None                  # optional: speak the confirmation prompt


def set_click_confirmer(confirm_fn, speak_fn=None):
    global _confirm_click, _speak
    _confirm_click = confirm_fn
    _speak = speak_fn


def _vision_locate(prompt: str):
    """Ask the vision model to return JSON: what it will click + x,y in a
    1000x1000 normalized grid. Returns (label, nx, ny) or (None, ..)."""
    import base64
    import io
    import json as _json
    from PIL import ImageGrab
    from groq import Groq

    img = ImageGrab.grab()
    W, H = img.size
    small = img.copy()
    small.thumbnail((1400, 1400))
    buf = io.BytesIO()
    small.convert("RGB").save(buf, format="JPEG", quality=70)
    b64 = base64.b64encode(buf.getvalue()).decode()

    client = Groq(api_key=config.GROQ_API_KEY)
    resp = client.chat.completions.create(
        model=config.VISION_MODEL,
        messages=[{"role": "user", "content": [
            {"type": "text", "text": prompt +
             " Respond ONLY as compact JSON: "
             '{"label": "<what you will click>", "x": <0-1000>, "y": <0-1000>} '
             "where x,y are the CENTER of the thing to click on a 1000-by-1000 "
             "grid over the screen (0,0 top-left). No other text."},
            {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}},
        ]}],
        temperature=0.0,
        max_tokens=1500,
    )
    raw = _strip_thinking(resp.choices[0].message.content)
    m = re.search(r"\{.*\}", raw, re.DOTALL)
    if not m:
        return None, None, None, W, H
    try:
        d = _json.loads(m.group(0))
        return str(d.get("label", "that")), float(d["x"]), float(d["y"]), W, H
    except Exception:
        return None, None, None, W, H


def answer_screen_question(question: str = "") -> str:
    """Read a question on screen (multiple-choice / true-false), work out the
    correct option, and CLICK it. Asks to confirm first only if
    config.CLICK_CONFIRM is True."""
    ask = question.strip() or "the question shown on screen"
    prompt = (f"Look at the screen. Address: {ask}. Decide the single correct "
              "option to click (for multiple choice / true-false, pick the right "
              "answer). Point to that option's clickable location.")
    label, nx, ny, W, H = _vision_locate(prompt)
    if nx is None or not (0 <= nx <= 1000 and 0 <= ny <= 1000):
        return "I couldn't confidently find the option to click."

    px, py = int(nx / 1000 * W), int(ny / 1000 * H)
    # Confirm first only if configured to (config.CLICK_CONFIRM).
    if config.CLICK_CONFIRM:
        if _confirm_click is None:
            return (f"I'd click {label}, but I need a spoken yes first and can't "
                    "ask for one in this mode, so I left it alone.")
        if _speak:
            _speak(f"I'll click {label}. Say yes to confirm, or no to cancel.")
        if not _confirm_click(label):
            return "Okay, I won't click anything."

    try:
        import pyautogui
        pyautogui.moveTo(px, py, duration=0.3)
        pyautogui.click()
        return f"Clicked {label}."
    except ImportError:
        return "The pyautogui package isn't installed — run: pip install pyautogui"
    except Exception as e:
        return f"I found {label} but couldn't click it: {e}"


# --- Schemas the LLM sees (OpenAI / Groq tool-calling format) ---
TOOL_SCHEMAS = [
    {
        "type": "function",
        "function": {
            "name": "web_search",
            "description": ("Search the web for current, factual, or real-world information "
                            "(news, prices, weather, people, recent events, anything unsure of)."),
            "parameters": {
                "type": "object",
                "properties": {"query": {"type": "string", "description": "The search query."}},
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_current_datetime",
            "description": "Get the current local date and time.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "open_website",
            "description": ("Open a website or web page. Use for 'open YouTube', 'open Gmail', "
                            "'go to twitter'. You may name a browser to open it in."),
            "parameters": {
                "type": "object",
                "properties": {
                    "site": {"type": "string",
                             "description": "Site name or full URL, e.g. 'youtube' or 'https://youtube.com'."},
                    "browser": {"type": "string",
                                "description": "Optional: 'chrome', 'edge', 'firefox' or 'brave'. Leave empty for default."},
                },
                "required": ["site"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "open_app",
            "description": ("Open a desktop program. Use for 'open Notepad', 'open Spotify', "
                            "'open the calculator'. Use open_website for websites."),
            "parameters": {
                "type": "object",
                "properties": {
                    "name": {"type": "string", "description": "App name, e.g. 'notepad'."}
                },
                "required": ["name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "play_youtube",
            "description": ("Play a video on YouTube. Use for 'play X', 'play the first video "
                            "of X', 'put on some X music'. Finds the top result and starts it "
                            "playing directly. If the user says 'play the first video' after a "
                            "search, use the thing they searched for as the query."),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string",
                              "description": "What to play, e.g. 'Unique Gamer latest video'."}
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_screen",
            "description": ("Look at what is currently on the user's screen and answer about it. "
                            "Use whenever the user refers to something they can see — 'answer the "
                            "question on my screen', 'what does this say', 'solve this', 'read this', "
                            "'what's on my screen'."),
            "parameters": {
                "type": "object",
                "properties": {
                    "question": {"type": "string",
                                 "description": "What the user wants to know about the screen."}
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "answer_screen_question",
            "description": ("Read a multiple-choice or true/false question shown on the "
                            "user's screen, determine the correct option, and CLICK it. "
                            "Use for 'answer this question and select it', 'click the right "
                            "option', 'solve this and click it'. Only use it when the user "
                            "explicitly asked for a click. Prefer read_screen if they only want "
                            "the answer spoken, not clicked."),
            "parameters": {
                "type": "object",
                "properties": {
                    "question": {"type": "string",
                                 "description": "Optional extra detail about what to answer."}
                },
            },
        },
    },
]

TOOL_FUNCTIONS = {
    "web_search": web_search,
    "get_current_datetime": get_current_datetime,
    "open_website": open_website,
    "open_app": open_app,
    "play_youtube": play_youtube,
    "read_screen": read_screen,
    "answer_screen_question": answer_screen_question,
}
