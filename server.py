"""MAHORAGA server — gives the assistant its face AND its ears (in the browser).

    python server.py

Then open  http://localhost:8000 , click "Activate", and say:
    "Mahoraga, what's the weather in Windsor?"
...or just type the question.

The browser listens for the wake word "Mahoraga", sends your question to /ask,
the brain answers (searching the web when needed), and the browser speaks it back.
The terminal still works too (press Enter to talk) but is now optional.

/ask can open programs and look at your screen, so it only answers this computer:
the server binds to 127.0.0.1 and refuses requests that other websites make
through your browser (Host and Origin checks).
"""
import asyncio
import os
import threading
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse
from groq import Groq
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

import config
import stt
import tts
from brain import Brain

HOST = "127.0.0.1"
LOCAL_NAMES = ["localhost", "127.0.0.1"]

HERE = os.path.dirname(os.path.abspath(__file__))
_clients: set = set()
_loop = None
_web_brain = None  # brain for the browser (/ask) path
terminal_voice = True   # demo_server.py turns the terminal loop off...
page_extra = ""         # ...and adds a badge to the page


# ---------- live updates to the browser (used by the terminal path) ----------
async def _broadcast(msg: dict):
    for c in list(_clients):
        try:
            await c.send_json(msg)
        except Exception:
            _clients.discard(c)


def push(**msg):
    if _loop is not None:
        asyncio.run_coroutine_threadsafe(_broadcast(msg), _loop)


# ---------- optional terminal voice loop (press Enter to talk) ----------
def voice_loop():
    client = Groq(api_key=config.GROQ_API_KEY)
    brain = Brain(client)
    print(f"\nMAHORAGA is up. Open http://localhost:{config.PORT}, click Activate, and say 'Mahoraga ...'")
    print("(Or press Enter here to talk via the terminal instead.)\n")

    while True:
        push(type="state", value="idle")
        try:
            input("[Enter] to talk  >  ")
        except EOFError:
            return   # started without a console: browser only
        try:
            push(type="state", value="listening")
            wav = stt.record_until_enter()
            if not wav:
                continue
            push(type="state", value="thinking")
            user_text = stt.transcribe(client, wav)
            if not user_text:
                continue
            print(f"You: {user_text}")
            reply = brain.think(user_text)
            print(f"MAHORAGA: {reply}")
            push(type="reply", text=reply)
            tts.speak(reply)
        except Exception as e:
            print(f"Hit a snag this turn: {e}")
            push(type="reply", text="Sorry, I hit a snag on that one. Try me again.")


# ---------- web server ----------
@asynccontextmanager
async def lifespan(app: FastAPI):
    global _loop
    _loop = asyncio.get_running_loop()
    if terminal_voice:
        threading.Thread(target=voice_loop, daemon=True).start()
    yield


app = FastAPI(lifespan=lifespan, title="MAHORAGA")
# Blocks DNS rebinding: evil.example pointing at 127.0.0.1 still sends its own Host.
app.add_middleware(TrustedHostMiddleware, allowed_hosts=LOCAL_NAMES)


def _same_origin(headers) -> bool:
    """Browsers always send Origin on cross-site POSTs and WebSockets; tools such
    as curl send none."""
    origin = headers.get("origin")
    return origin is None or origin == f"http://{headers.get('host')}"


class Ask(BaseModel):
    text: str = Field(min_length=1, max_length=2000)


@app.get("/")
async def index():
    with open(os.path.join(HERE, "mahoraga_wheel.html"), encoding="utf-8") as f:
        return HTMLResponse(f.read() + page_extra)


@app.post("/ask")
async def ask(q: Ask, request: Request):
    """Browser sends the question here; brain answers (off the event loop)."""
    global _web_brain
    if not _same_origin(request.headers):
        raise HTTPException(status_code=403, detail="Cross-site requests are not allowed.")
    if _web_brain is None:
        _web_brain = Brain(Groq(api_key=config.GROQ_API_KEY))
    reply = await asyncio.to_thread(_web_brain.think, q.text)
    return {"reply": reply}


@app.websocket("/ws")
async def ws(sock: WebSocket):
    if not _same_origin(sock.headers):
        await sock.close(code=1008)
        return
    await sock.accept()
    _clients.add(sock)
    try:
        while True:
            await sock.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        _clients.discard(sock)


if __name__ == "__main__":
    config.require_keys()
    uvicorn.run(app, host=HOST, port=config.PORT)
