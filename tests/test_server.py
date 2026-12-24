import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

import server


class EchoBrain:
    def think(self, text):
        return f"you said {text}"


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(server, "_web_brain", EchoBrain())
    monkeypatch.setattr(server, "terminal_voice", False)
    with TestClient(server.app, base_url="http://localhost:8000") as c:
        yield c


def test_page_and_question(client):
    assert "MAHORAGA" in client.get("/").text
    r = client.post("/ask", json={"text": "hi"}, headers={"Origin": "http://localhost:8000"})
    assert r.json() == {"reply": "you said hi"}


def test_only_reachable_from_this_computer():
    assert server.HOST == "127.0.0.1"


@pytest.mark.parametrize("origin", ["https://evil.example", "null", "http://localhost:9999"])
def test_other_websites_cannot_ask(client, origin):
    # sent the way a cross-site "simple request" is: no JSON content type, no preflight
    r = client.post("/ask", content=b'{"text": "open youtube"}', headers={"Origin": origin})
    assert r.status_code in (403, 422)
    r = client.post("/ask", json={"text": "open youtube"}, headers={"Origin": origin})
    assert r.status_code == 403


def test_dns_rebinding_host_is_refused(client):
    assert client.post("/ask", json={"text": "x"}, headers={"Host": "evil.example"}).status_code == 400


def test_websocket_checks_origin(client):
    with client.websocket_connect("/ws", headers={"Origin": "http://localhost:8000", "Host": "localhost:8000"}):
        pass
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect("/ws", headers={"Origin": "https://evil.example", "Host": "localhost:8000"}):
            pass


def test_empty_and_huge_questions_are_rejected(client):
    assert client.post("/ask", json={"text": ""}).status_code == 422
    assert client.post("/ask", json={"text": "x" * 2001}).status_code == 422


def test_demo_mode_answers_without_a_key():
    from brain import Brain
    from demo_server import FALLBACK, ScriptedLLM
    b = Brain(ScriptedLLM(delay=0))
    assert b.think("What time is it?").startswith("It's ")
    assert b.think("Capital of France?") == FALLBACK
