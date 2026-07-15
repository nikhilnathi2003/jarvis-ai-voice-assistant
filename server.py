"""MAHORAGA server — gives the assistant its face AND its ears (in the browser).

    python server.py

Then open  http://localhost:8000 , click "Activate", and say:
    "Mahoraga, what's the weather in Windsor?"

The browser listens for the wake word "Mahoraga", sends your question to /ask,
the brain answers (searching the web when needed), and the browser speaks it back.
The terminal still works too (press Enter to talk) but is now optional.
"""
import asyncio
import os
import threading
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from groq import Groq
from pydantic import BaseModel

import config
import stt
import tts
from brain import Brain

HERE = os.path.dirname(os.path.abspath(__file__))
_clients: set = set()
_loop = None
_web_brain = None  # brain for the browser (/ask) path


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
    print("\nMAHORAGA is up. Open http://localhost:8000, click Activate, and say 'Mahoraga ...'")
    print("(Or press Enter here to talk via the terminal instead.)\n")

    while True:
        push(type="state", value="idle")
        input("[Enter] to talk  >  ")
        push(type="state", value="listening")
        wav = stt.record_until_enter()
        if not wav:
            continue
        try:
            push(type="state", value="thinking")
            try:
                user_text = stt.transcribe(client, wav)
            finally:
                try:
                    os.remove(wav)
                except OSError:
                    pass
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
    threading.Thread(target=voice_loop, daemon=True).start()
    yield


app = FastAPI(lifespan=lifespan)


class Ask(BaseModel):
    text: str


@app.get("/")
async def index():
    return FileResponse(os.path.join(HERE, "mahoraga_wheel.html"))


@app.post("/ask")
async def ask(q: Ask):
    """Browser sends the spoken question here; brain answers (off the event loop)."""
    global _web_brain
    if _web_brain is None:
        _web_brain = Brain(Groq(api_key=config.GROQ_API_KEY))
    reply = await asyncio.to_thread(_web_brain.think, q.text)
    return {"reply": reply}


@app.websocket("/ws")
async def ws(sock: WebSocket):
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
    uvicorn.run(app, host="0.0.0.0", port=8000)
