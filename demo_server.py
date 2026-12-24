"""Try the visual wheel without any API key:   python demo_server.py

Everything is the real app - web page, server, Brain, tool calls - except the
language model, which is replaced by the handful of scripted answers below. The
page shows a "demo mode" badge so the answers can't be mistaken for a live LLM.
"""
import json
import time
from types import SimpleNamespace

import uvicorn

import config
import server
from brain import Brain

BADGE = """
<div style="position:fixed;top:1rem;left:1rem;z-index:2;
  font:500 .72rem 'IBM Plex Mono',monospace;color:#ffcf7a;
  border:1px solid #ffcf7a66;border-radius:999px;padding:.35rem .9rem">
  DEMO MODE &middot; scripted answers, no language model connected</div>
"""

ANSWERS = [
    (("what can you do", "help"),
     "I can search the web, open sites and apps, play YouTube, tell the time and "
     "answer questions about your screen. Say my name, or just type."),
    (("who are you", "your name"),
     "I'm MAHORAGA. I adapt to whatever you throw at me."),
]
FALLBACK = ("I'm in demo mode, so I only know a few scripted lines. "
            "Add a Groq key to the .env file and I'll answer properly.")


class ScriptedLLM:
    """Stands in for the Groq client: same call, canned replies."""

    def __init__(self, delay=1.2):
        self.delay = delay   # long enough to see the wheel's "adapting" state
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, messages, **_):
        time.sleep(self.delay)
        last = messages[-1]
        if last["role"] == "tool":
            return self._reply(f"It's {last['content']}.")
        text = last["content"].lower()
        if "time" in text or "date" in text or "day is it" in text:
            return self._reply(tool="get_current_datetime")   # runs the real tool
        for keys, answer in ANSWERS:
            if any(k in text for k in keys):
                return self._reply(answer)
        return self._reply(FALLBACK)

    @staticmethod
    def _reply(text="", tool=None):
        calls = [SimpleNamespace(id="demo", function=SimpleNamespace(
            name=tool, arguments=json.dumps({})))] if tool else None
        message = SimpleNamespace(content=text, tool_calls=calls)
        return SimpleNamespace(choices=[SimpleNamespace(message=message)])


def main():
    config.PRIMARY_PROVIDER = "groq"
    server.page_extra = BADGE
    server.terminal_voice = False
    server._web_brain = Brain(ScriptedLLM())
    print(f"Demo mode: open http://localhost:{config.PORT}  (Ctrl+C to stop)")
    uvicorn.run(server.app, host=server.HOST, port=config.PORT, log_level="warning")


if __name__ == "__main__":
    main()
