"""Wake-word text matching. Pure functions - no microphone, no models."""
import difflib
import re

# strip the wake words off the front so the brain only sees the real question
_WAKE_PREFIX = re.compile(
    r"^\s*(hey\s+|ok\s+|okay\s+)?"
    r"(jarvis|mahoraga|maharaja|maharajah|maho raga|maho|raga|dabi|doffy)\b[\s,.:!-]*",
    re.I)

FUZZY_THRESHOLD = 0.82   # high enough that short words don't false-trigger


def strip_wake(text: str) -> str:
    cleaned = _WAKE_PREFIX.sub("", text).strip()
    return cleaned or text  # if nothing's left, keep the original


def compile_profiles(profiles: dict) -> dict:
    """{name: {"aliases": [...]}} -> {name: ["name", "alias", ...]} without spaces."""
    return {
        name: [k.lower().replace(" ", "") for k in [name, *prof.get("aliases", [])] if k]
        for name, prof in profiles.items()
    }


def match_profile(text: str, compiled: dict):
    """Which wake profile (if any) was said in `text`? The recognizer often splits
    an unusual word in two or three ("my horror ga"), so runs of up to three
    neighbouring words are glued together and compared with each alias."""
    words = "".join(ch if ch.isalpha() else " " for ch in text.lower()).split()
    candidates = {"".join(words[i:i + n]) for n in (1, 2, 3)
                  for i in range(len(words) - n + 1)}
    for name, keys in compiled.items():
        if candidates.intersection(keys):
            return name
        if any(difflib.SequenceMatcher(None, k, c).ratio() >= FUZZY_THRESHOLD
               for k in keys for c in candidates):
            return name
    return None
