# MAHORAGA: a Jarvis-style voice assistant

A Windows-first Python voice assistant that wakes on its name, answers out loud, and can search the web, open sites and apps, play YouTube and read your screen.

![The wheel UI answering three typed questions](docs/demo.gif)

*The real web UI and server, recorded in demo mode: the answers are scripted sample text, not a live language model. Only the clock is real, because it goes through the actual tool-calling code. ([MP4](docs/demo.mp4), [screenshot](docs/screenshot.png))*

## Quick start

Needs Python 3.11 or newer.

**Look around without any key** (Windows, macOS or Linux):

```bash
git clone https://github.com/nikhilnathi2003/jarvis-ai-voice-assistant.git
cd jarvis-ai-voice-assistant
pip install -r requirements.txt
python demo_server.py          # open http://localhost:8000 and type "What can you do?"
```

**For real:** get a free key at [console.groq.com](https://console.groq.com), then

```bash
copy .env.example .env         # macOS / Linux: cp .env.example .env
# paste the key after GROQ_API_KEY= in .env
```

and pick a mode:

| Mode | Start it with | What you get |
| --- | --- | --- |
| Always-on voice | `python mahoraga_background.py`, or double-click `mahoraga_silent.vbs` for no window | Say "Mahoraga", "Dabi" or "Doffy" and then your question. Each name answers in its own voice. Say "stop" to interrupt. |
| Visual wheel | `python server.py`, or double-click `start_mahoraga.bat` | The page above. Click *Activate* and say "Mahoraga ...", or type. |
| Terminal | `python main.py` | Press Enter, talk, press Enter. |

Things to try: "what's the latest on ...", "open GitHub in Edge", "open Notepad", "play lo-fi beats", "what does this error on my screen say?"

## How it works

```
microphone ─► wake word (Vosk, offline) ─► Whisper on Groq ─┐
browser    ─► Web Speech API, or typed text ────────────────┤
                                                            ▼
                       Brain: LLM + tool calls ◄──► web search, clock, open site/app,
                       (Groq, Gemini as fallback)   YouTube, read screen, click answer
                                                            │
                          edge-tts / browser voice ◄────────┘
```

Most of the logic is in `brain.py`, because small, fast models are unreliable at calling tools:

- Tool calls that come back malformed, as plain text, or as an API error are parsed and run anyway.
- "Let me search for that" with no search behind it is caught, and the model is told to actually do it.
- An action (open, play, click) runs once per question, so a confused model can't open ten tabs.
- If Groq fails or hits its rate limit, the same conversation continues on Gemini, if you set a key for it.

## Safety

The model's output decides what opens on your computer, and it reads web pages, so it is treated as untrusted:

- **No shell.** Apps are looked up in a fixed list (`tools.py`, plus `EXTRA_APPS` in `config.py`). URLs must be http(s) and are percent-encoded. Neither is ever put into a command line.
- **Local only.** The web server listens on 127.0.0.1 and rejects requests that other websites send through your browser.
- **Clicking.** `answer_screen_question` moves your mouse and clicks. By default it does so without asking; set `CLICK_CONFIRM = True` in `config.py` to require a spoken "yes" first.

## Configuration

Keys and model names live in `.env` ([`.env.example`](.env.example) lists every variable). Personality, voices, wake words, default browser and extra apps are in `config.py`. Everything the assistant does, including what you asked, is written to `mahoraga.log` next to the code.

## Limitations

- Opening desktop apps, the wake-word beep and the two launchers are Windows only. The rest is plain Python, but Windows is the target.
- It needs the internet. Your question goes to Groq (and Gemini, if configured), the reply text to Microsoft's edge-tts, and screenshots to Groq when you ask about your screen. In the wheel, Chrome's speech recognition sends audio to Google.
- Voice in the wheel needs Chrome or Edge. Typing works in any browser.
- "Mahoraga" isn't in the recognizer's vocabulary, so it is matched through sound-alikes such as "maharaja". Some of them ("coffee", "toffee") are ordinary words and can wake it by accident; edit `WAKE_PROFILES` to taste.
- Providers retire models. If you get "model not found" in `mahoraga.log`, set a current one in `.env`.
- The tests replace every external service. Microphone, speakers and live APIs are not covered by CI.

## Development

```bash
pip install -r requirements-dev.txt
pytest
```

```
config.py                 settings, voices, wake words, personality
brain.py                  conversation, tool-call loop and recovery
providers.py              Groq / Gemini calls with fallback
tools.py                  the tools and the schemas the model sees
launcher.py               opens URLs and programs without a shell
wake.py                   wake-word text matching
stt.py, tts.py            speech to text, text to speech
mahoraga_background.py    always-on listener
server.py                 web server for the wheel
mahoraga_wheel.html       the wheel UI
main.py                   terminal version
demo_server.py            the wheel with scripted answers, no key needed
tests/                    pytest suite
```
