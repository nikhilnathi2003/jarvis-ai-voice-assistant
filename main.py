"""MAHORAGA — a free, voice-driven assistant.

Loop: press Enter -> speak -> Whisper transcribes -> Llama thinks (and searches
the web when needed) -> edge-tts speaks the answer. Type 'q' to quit.
"""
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

        try:
            wav = stt.record_until_enter()
        except Exception as e:
            print(f"(couldn't record: {e})")
            continue
        if not wav:
            print("(heard nothing — try again)")
            continue

        try:
            user_text = stt.transcribe(client, wav)
        except Exception as e:
            print(f"(couldn't transcribe that: {e})")
            continue

        if not user_text:
            print("(couldn't make that out — try again)")
            continue

        print(f"🗣️  You: {user_text}")
        reply = brain.think(user_text)
        print(f"🤖 MAHORAGA: {reply}")
        tts.speak(reply)


if __name__ == "__main__":
    main()
