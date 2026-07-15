"""MAHORAGA — a free, voice-driven assistant.

Loop: press Enter -> speak -> Whisper transcribes -> Llama thinks (and searches
the web when needed) -> edge-tts speaks the answer. Type 'q' to quit.
"""
import os

from groq import Groq

import config
import stt
import tts
from brain import Brain


def main():
    config.require_keys()
    client = Groq(api_key=config.GROQ_API_KEY)
    brain = Brain(client)

    print("=" * 56)
    print("  MAHORAGA online.  Press Enter to talk, or type 'q' + Enter to quit.")
    print("=" * 56)

    while True:
        cmd = input("\n[Enter] to talk  ›  ")
        if cmd.strip().lower() in {"q", "quit", "exit"}:
            print("Goodbye.")
            break

        wav = stt.record_until_enter()
        if not wav:
            print("(heard nothing — try again)")
            continue

        try:
            user_text = stt.transcribe(client, wav)
        finally:
            try:
                os.remove(wav)
            except OSError:
                pass

        if not user_text:
            print("(couldn't make that out — try again)")
            continue

        print(f"🗣️  You: {user_text}")
        reply = brain.think(user_text)
        print(f"🤖 MAHORAGA: {reply}")
        tts.speak(reply)


if __name__ == "__main__":
    main()
