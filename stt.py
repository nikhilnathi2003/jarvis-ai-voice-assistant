"""Ears: record from the microphone and transcribe with Groq's Whisper."""
import os
import queue
import tempfile
import threading
import wave

import numpy as np

import config


def load_sounddevice():
    """Import the audio library only when the microphone is really needed, so the
    web UI and the tests also run on machines without audio support."""
    try:
        import sounddevice
        return sounddevice
    except (ImportError, OSError) as e:   # OSError = PortAudio library missing
        raise RuntimeError(f"microphone support isn't available ({e})") from e


def write_wav(audio: np.ndarray) -> str:
    """Save mono int16 samples to a temporary WAV file. The caller deletes it."""
    fd, path = tempfile.mkstemp(suffix=".wav")
    with os.fdopen(fd, "wb") as f, wave.open(f, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)  # int16 = 2 bytes
        wf.setframerate(config.SAMPLE_RATE)
        wf.writeframes(audio.tobytes())
    return path


def record_until_enter() -> str | None:
    """Record mic audio until the user presses Enter. Returns a WAV file path."""
    sd = load_sounddevice()
    print("🎙️  Listening... press Enter when you're done speaking.")
    frames: list[np.ndarray] = []
    audio_q: "queue.Queue[np.ndarray]" = queue.Queue()

    def callback(indata, _frames, _time, status):
        if status:
            print(f"(audio warning: {status})")
        audio_q.put(indata.copy())

    stop = threading.Event()
    threading.Thread(target=lambda: (input(), stop.set()), daemon=True).start()

    with sd.InputStream(
        samplerate=config.SAMPLE_RATE, channels=1, dtype="int16", callback=callback
    ):
        while not stop.is_set():
            try:
                frames.append(audio_q.get(timeout=0.1))
            except queue.Empty:
                pass

    if not frames:
        return None

    return write_wav(np.concatenate(frames, axis=0))


def transcribe(groq_client, wav_path: str) -> str:
    """Send the recorded WAV to Groq Whisper and return the text. The recording
    is deleted afterwards, also when the request fails."""
    try:
        with open(wav_path, "rb") as f:
            result = groq_client.audio.transcriptions.create(
                model=config.STT_MODEL,
                file=f,
                response_format="text",
            )
    finally:
        try:
            os.remove(wav_path)
        except OSError:
            pass
    # response_format="text" returns a plain string
    return str(result).strip()
