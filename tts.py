"""Mouth: turn reply text into spoken audio.

Primary: edge-tts (natural neural voice, free, needs internet) played via pygame.
Fallback: pyttsx3 (offline, robotic) if edge-tts or playback fails.

A per-call `voice` can be passed so different wake words answer in different
voices; if omitted it uses config.TTS_VOICE.

Barge-in: pass `interrupt_check` (returns True to stop instantly).
"""
import asyncio
import os
import tempfile

import config

_pyttsx_engine = None


async def _synthesize(text: str, path: str, voice: str):
    import edge_tts
    await edge_tts.Communicate(text, voice).save(path)


def _speak_edge(text: str, interrupt_check=None, voice=None) -> bool:
    fd, path = tempfile.mkstemp(suffix=".mp3")
    os.close(fd)
    try:
        import pygame

        asyncio.run(_synthesize(text, path, voice or config.TTS_VOICE))

        pygame.mixer.init()
        try:
            pygame.mixer.music.load(path)
            pygame.mixer.music.play()
            clock = pygame.time.Clock()
            while pygame.mixer.music.get_busy():
                if interrupt_check is not None and interrupt_check():
                    pygame.mixer.music.stop()
                    break
                clock.tick(15)
            pygame.mixer.music.unload()
        finally:
            pygame.mixer.quit()
        return True
    except Exception as e:
        print(f"(edge-tts unavailable, using offline voice: {e})")
        return False
    finally:
        try:
            os.remove(path)
        except OSError:
            pass


def _speak_offline(text: str):
    global _pyttsx_engine
    try:
        import pyttsx3
        if _pyttsx_engine is None:
            _pyttsx_engine = pyttsx3.init()
        _pyttsx_engine.say(text)
        _pyttsx_engine.runAndWait()
    except Exception as e:
        print(f"(TTS failed entirely: {e})")


def speak(text: str, interrupt_check=None, voice=None):
    """Speak text aloud in `voice` (or the default). Stops early if
    interrupt_check() returns True mid-speech."""
    if not text:
        return
    if not _speak_edge(text, interrupt_check, voice):
        _speak_offline(text)  # offline engine can't switch voice or be interrupted
