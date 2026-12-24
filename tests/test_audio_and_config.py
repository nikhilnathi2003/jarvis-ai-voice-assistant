import subprocess
import sys
import wave
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

import config
import mahoraga_background as bg
import stt
import tts

ROOT = Path(__file__).resolve().parent.parent


def test_modules_import_without_audio_hardware():
    """sounddevice fails to import when PortAudio is missing; nothing may need it."""
    code = ("import sys; sys.modules['sounddevice'] = None; sys.modules['pygame'] = None\n"
            "import main, server, mahoraga_background")
    subprocess.run([sys.executable, "-c", code], cwd=ROOT, check=True)


@pytest.mark.parametrize("fails", [False, True])
def test_recording_is_transcribed_then_deleted(fails):
    path = Path(stt.write_wav(np.zeros(1600, dtype=np.int16)))
    with wave.open(str(path)) as w:
        assert (w.getframerate(), w.getnchannels(), w.getnframes()) == (16000, 1, 1600)

    def create(**_):
        if fails:
            raise RuntimeError("offline")
        return " hello \n"
    client = SimpleNamespace(audio=SimpleNamespace(transcriptions=SimpleNamespace(create=create)))
    if fails:
        with pytest.raises(RuntimeError):
            stt.transcribe(client, str(path))
    else:
        assert stt.transcribe(client, str(path)) == "hello"
    assert not path.exists()


def test_question_recording_stops_after_silence():
    loud, quiet = np.full((bg.FRAME, 1), 5000, np.int16), np.zeros((bg.FRAME, 1), np.int16)
    chunks = [quiet, loud, loud] + [quiet] * 100
    stream = SimpleNamespace(read=lambda n: (chunks.pop(0), False))
    path = Path(bg.record_question(stream))
    path.unlink()
    assert len(chunks) > 80   # stopped after ~0.9 s of silence, not at the end


def test_reply_is_spoken_when_nothing_can_listen_for_interrupts(monkeypatch):
    spoken = []
    monkeypatch.setattr(bg, "_vosk_model", False)
    monkeypatch.setattr(tts, "speak", lambda text, **kw: spoken.append(text))
    assert bg.speak_with_barge_in("hello", None) is False
    assert spoken == ["hello"]


def test_tts_falls_back_to_the_offline_voice(monkeypatch):
    spoken = []

    async def offline(*_):
        raise OSError("no network")
    monkeypatch.setattr(tts, "_synthesize", offline)
    monkeypatch.setattr(tts, "_speak_offline", spoken.append)
    tts.speak("hello")
    assert spoken == ["hello"]


@pytest.mark.parametrize("key", ["", "your_groq_api_key_here", "your_groq_key_here"])
def test_placeholder_keys_are_caught(monkeypatch, key):
    monkeypatch.setattr(config, "GROQ_API_KEY", key)
    with pytest.raises(SystemExit):
        config.require_keys()


def test_env_example_lists_every_variable_the_code_reads():
    import re
    read = set()
    for f in ROOT.glob("*.py"):
        read |= set(re.findall(r'os\.(?:getenv|environ\.get)\("(\w+)"', f.read_text(encoding="utf-8")))
    raw = (ROOT / ".env.example").read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf")
    assert set(re.findall(r"^(\w+)=", raw.decode(), re.M)) == read
