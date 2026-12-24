"""MAHORAGA - always-on background listener (now with clear feedback).

Wake words: "Mahoraga", "Dabi" or "Doffy" - each answers in its own voice (see
WAKE_PROFILES in config.py). With config.WAKE_MODE = "openwakeword" it is the
ready-made "Hey Jarvis" model instead.
It BEEPS the instant it catches the wake word, and prints exactly what
it is doing at every step, so you can SEE whether it's listening and hearing
you. The wake words are stripped before the brain sees them, so it just
answers as MAHORAGA instead of arguing about its name.

Run it (visible, to watch it):   python mahoraga_background.py
Stop it:                         Ctrl+C
"""
import threading
import time

import numpy as np
from groq import Groq

import config
import stt
import tts
from brain import Brain
from wake import compile_profiles, match_profile, strip_wake

SAMPLE_RATE = config.SAMPLE_RATE
FRAME = 1280            # 80 ms chunks, what openWakeWord expects

# Which wake-word model to listen for.
#   "hey_jarvis"      -> built-in free model (say "Hey Jarvis")
#   "mahoraga.onnx"   -> your trained model (put the file in this folder, then
#                        change the line below to "mahoraga.onnx")
WAKE_WORD_MODEL = "hey_jarvis"

WAKE_THRESHOLD = 0.4    # lower = easier to trigger (was 0.5)
NEAR_THRESHOLD = 0.30   # show "hearing something" once score climbs past this
SILENCE_RMS = 450       # below this counts as silence (raise if it cuts you off)
SILENCE_HOLD = 0.9      # seconds of silence that ends your question
MAX_SECONDS = 12        # hard cap on a single question

# Interrupting MAHORAGA mid-reply:
# Preferred: say "STOP" — detected locally by Vosk (offline, tiny model,
#            auto-downloads on first run).
# Fallback:  if Vosk isn't installed, saying the wake word again interrupts.
# (We can't use plain loudness — the mic hears MAHORAGA's own voice from the
# speakers and it kept cutting itself off. Both methods above are word-specific.)
STOP_WORDS = {"stop", "shut up", "be quiet", "okay stop"}
BARGE_IN_THRESHOLD = 0.5

_vosk_model = None


def _load_vosk():
    """Load (and on first run, auto-download) the small offline recognizer."""
    global _vosk_model
    if _vosk_model is not None:
        return _vosk_model
    try:
        import vosk
        vosk.SetLogLevel(-1)  # silence its debug spam
        _vosk_model = vosk.Model(lang="en-us")  # ~40MB, cached after first download
    except Exception as e:
        print(f'   (say-"stop" needs the vosk package — pip install vosk. '
              f'Until then, say the wake word to interrupt. [{e}])')
        _vosk_model = False
    return _vosk_model


def beep(freq=880, ms=160):
    """Short tone so you know it heard the wake word (Windows)."""
    try:
        import winsound
        winsound.Beep(freq, ms)
    except Exception:
        pass


def record_question(stream):
    """After the wake word, capture audio until you stop talking."""
    frames, spoke, silent, start = [], False, 0.0, time.time()
    while time.time() - start < MAX_SECONDS:
        chunk, _ = stream.read(FRAME)
        chunk = chunk.flatten()
        frames.append(chunk)
        rms = float(np.sqrt(np.mean(chunk.astype(np.float32) ** 2)))
        if rms > SILENCE_RMS:
            spoke, silent = True, 0.0
        elif spoke:
            silent += FRAME / SAMPLE_RATE
            if silent > SILENCE_HOLD:
                break
    if not spoke:
        return None
    return stt.write_wav(np.concatenate(frames))


def speak_with_barge_in(reply: str, interrupt_model, voice=None) -> bool:
    """Speak the reply, but stop instantly if the user says "stop"
    (or, without vosk installed, the wake word). Returns True if interrupted."""
    import json as _json

    interrupted = threading.Event()
    vosk_model = _load_vosk()
    if not vosk_model and interrupt_model is None:
        tts.speak(reply, voice=voice)   # nothing to listen with -> just talk
        return False

    if vosk_model:
        from vosk import KaldiRecognizer
        # grammar-limited recognizer: it ONLY listens for these words, which
        # makes it fast and hard to false-trigger from MAHORAGA's own voice
        rec = KaldiRecognizer(vosk_model, SAMPLE_RATE,
                              _json.dumps(list(STOP_WORDS) + ["[unk]"]))

        def _watch(indata, frames_count, time_info, status):
            data = bytes(indata)
            if rec.AcceptWaveform(data):
                heard = _json.loads(rec.Result()).get("text", "")
            else:
                heard = _json.loads(rec.PartialResult()).get("partial", "")
            if any(w in heard for w in STOP_WORDS):
                interrupted.set()
    else:
        interrupt_model.reset()

        def _watch(indata, frames_count, time_info, status):
            arr = np.frombuffer(bytes(indata), dtype=np.int16)
            score = max(interrupt_model.predict(arr).values())
            if score > BARGE_IN_THRESHOLD:
                interrupted.set()

    monitor = None
    try:
        monitor = stt.load_sounddevice().RawInputStream(
            samplerate=SAMPLE_RATE, channels=1, dtype="int16",
            blocksize=FRAME, callback=_watch)
        monitor.start()
    except Exception as e:
        print(f"   (couldn't listen for interrupts this turn: {e})")

    tts.speak(reply, interrupt_check=interrupted.is_set if monitor else None, voice=voice)

    if monitor:
        monitor.stop()
        monitor.close()
    return interrupted.is_set()


def listen_yes_no(seconds=4.0) -> bool:
    """Listen briefly for a spoken yes/no using Vosk. Returns True for yes.
    Opens its own short-lived mic stream (the main one is paused while thinking)."""
    import json as _json
    model = _load_vosk()
    if not model:
        return False  # can't confirm -> safest default is "no"
    from vosk import KaldiRecognizer
    rec = KaldiRecognizer(model, SAMPLE_RATE,
                          _json.dumps(["yes", "yeah", "yep", "confirm", "do it",
                                       "no", "nope", "cancel", "stop", "[unk]"]))
    heard = ""
    result = {"val": False}

    def _cb(indata, frames_count, time_info, status):
        nonlocal heard
        raw = bytes(indata)
        if rec.AcceptWaveform(raw):
            heard += " " + _json.loads(rec.Result()).get("text", "")
        else:
            heard += " " + _json.loads(rec.PartialResult()).get("partial", "")

    try:
        with stt.load_sounddevice().RawInputStream(
                samplerate=SAMPLE_RATE, channels=1, dtype="int16",
                blocksize=FRAME, callback=_cb):
            start = time.time()
            while time.time() - start < seconds:
                if any(w in heard for w in ("yes", "yeah", "yep", "confirm", "do it")):
                    result["val"] = True
                    break
                if any(w in heard for w in ("no", "nope", "cancel", "stop")):
                    result["val"] = False
                    break
                time.sleep(0.05)
    except Exception:
        return False
    return result["val"]


def make_wake_detector():
    """Return (detect_fn, feedback_fn, wake_name).
    detect_fn(frame_int16_array) -> the wake word that was heard, or None.
    In vosk mode it listens for config.WAKE_PROFILES; in openwakeword mode it
    uses the built-in 'hey_jarvis' model."""
    if config.WAKE_MODE == "vosk":
        import json as _json
        model = _load_vosk()
        if not model:
            raise SystemExit("The offline recognizer (Vosk) could not be loaded - see the message above.")
        from vosk import KaldiRecognizer
        rec = KaldiRecognizer(model, SAMPLE_RATE)  # FULL vocabulary (no grammar)

        compiled = compile_profiles(config.WAKE_PROFILES)
        state = {"last": ""}

        def detect(frame):
            raw = np.asarray(frame).tobytes()
            if rec.AcceptWaveform(raw):
                text = _json.loads(rec.Result()).get("text", "")
            else:
                text = _json.loads(rec.PartialResult()).get("partial", "")
            state["last"] = text
            hit = match_profile(text, compiled)
            if hit:
                rec.Reset()
                state["last"] = ""
            return hit  # profile name or None

        def feedback():
            t = state["last"]
            if t and t != feedback.prev:
                feedback.prev = t
                print(f"   ...hearing: {t}")
        feedback.prev = ""
        names = "/".join(n.title() for n in config.WAKE_PROFILES)
        return detect, feedback, names

    # openwakeword mode
    try:
        import openwakeword
        import openwakeword.utils
        from openwakeword.model import Model
    except ImportError as e:
        raise SystemExit('WAKE_MODE "openwakeword" needs an extra package: '
                         f"pip install openwakeword  ({e})")
    openwakeword.utils.download_models()
    oww = Model(wakeword_models=[WAKE_WORD_MODEL], inference_framework="onnx")

    def detect(frame):
        score = max(oww.predict(np.asarray(frame).flatten()).values())
        detect.last_score = score
        return WAKE_WORD_MODEL if score > WAKE_THRESHOLD else None

    detect.last_score = 0.0
    detect.model = oww   # lets the wake word interrupt a reply when vosk is missing

    def feedback():
        if detect.last_score > NEAR_THRESHOLD:
            print(f"   ...hearing a wake-like sound (confidence {detect.last_score:.2f})")

    return detect, feedback, WAKE_WORD_MODEL.replace(".onnx", "").replace("_", " ").title()


def main():
    config.require_keys()
    sd = stt.load_sounddevice()

    detect_wake, show_feedback, wake_name = make_wake_detector()

    client = Groq(api_key=config.GROQ_API_KEY)
    brain = Brain(client)

    # Let the click tool ask for a spoken yes/no before it clicks (only used
    # if config.CLICK_CONFIRM is True).
    import tools
    tools.set_click_confirmer(
        confirm_fn=lambda label: listen_yes_no(),
        speak_fn=lambda msg: tts.speak(msg),
    )

    try:
        mic = sd.query_devices(kind="input")["name"]
    except Exception:
        mic = "default microphone"

    stream = sd.InputStream(samplerate=SAMPLE_RATE, channels=1, dtype="int16", blocksize=FRAME)
    stream.start()
    print("=" * 58)
    print("  MAHORAGA is awake and listening.")
    print(f"  Microphone: {mic}")
    print(f'  Say  "{wake_name}"  clearly, then your question.')
    print('  To interrupt while it\'s talking, say "STOP".')
    print("  You'll hear a BEEP the moment it catches the wake word.")
    print("  (Ctrl+C to stop)")
    print("=" * 58)

    last_beat = time.time()
    try:
        while True:
            frame, _ = stream.read(FRAME)
            triggered = detect_wake(frame)

            show_feedback()  # prints what it's hearing (transcript or confidence)

            # heartbeat every ~6s so you know it's still alive
            if time.time() - last_beat > 6:
                print("   [listening...]")
                last_beat = time.time()

            if triggered:
                beep()
                # Which wake word fired -> which voice answers.
                prof = config.WAKE_PROFILES.get(triggered) if config.WAKE_MODE == "vosk" else None
                voice = prof["voice"] if prof else None
                who = triggered.title() if config.WAKE_MODE == "vosk" else wake_name
                print(f"\n>>> WOKE UP as {who} — ask your question now")
                wav = record_question(stream)
                stream.stop()  # stop listening while we think + speak (no echo)
                try:
                    if not wav:
                        print("   (didn't catch any speech — try again)")
                    else:
                        text = stt.transcribe(client, wav)
                        if not text:
                            print("   (couldn't transcribe that — try again)")
                        else:
                            print(f"   You said:  {text}")
                            question = strip_wake(text)
                            if question != text:
                                print(f"   Asking brain: {question}")
                            reply = brain.think(question)
                            print(f"   {who}:  {reply}\n")
                            interrupted = speak_with_barge_in(
                                reply, getattr(detect_wake, "model", None), voice=voice)
                            if interrupted:
                                print("   (interrupted — stopped and listening)")
                except Exception as e:
                    print(f"   (snag this turn: {e})")
                finally:
                    stream.start()
                    last_beat = time.time()
                    print(f'   Back to listening. Say "{wake_name}" again.\n')
    except KeyboardInterrupt:
        pass
    finally:
        stream.stop()
        stream.close()


if __name__ == "__main__":
    main()
