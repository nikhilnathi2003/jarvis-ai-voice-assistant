"""No test touches the network, the microphone, the screen or a browser."""
import json
from types import SimpleNamespace

import pytest

import config


@pytest.fixture(autouse=True)
def fake_keys(monkeypatch):
    monkeypatch.setattr(config, "GROQ_API_KEY", "test-key")
    monkeypatch.setattr(config, "GEMINI_API_KEY", "")
    monkeypatch.setattr(config, "TAVILY_API_KEY", "")
    monkeypatch.setattr(config, "PRIMARY_PROVIDER", "groq")


@pytest.fixture
def launched(monkeypatch):
    """Pretend to be on Windows and record what would have been started."""
    import launcher
    calls = []
    monkeypatch.setattr(launcher, "IS_WINDOWS", True)
    monkeypatch.setattr(launcher, "_startfile", lambda target, arguments="": calls.append((target, arguments)))
    return calls


def reply(content="", calls=()):
    """A chat completion shaped like the Groq SDK's."""
    tool_calls = [SimpleNamespace(id=f"c{i}", function=SimpleNamespace(
        name=name, arguments=args if isinstance(args, str) else json.dumps(args)))
        for i, (name, args) in enumerate(calls)] or None
    return SimpleNamespace(choices=[SimpleNamespace(
        message=SimpleNamespace(content=content, tool_calls=tool_calls))])


class FakeGroq:
    """Returns (or raises) the queued responses in order and records the requests."""

    def __init__(self, *responses):
        self.responses = list(responses)
        self.requests = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **kwargs):
        self.requests.append({**kwargs, "messages": list(kwargs["messages"])})
        item = self.responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item
