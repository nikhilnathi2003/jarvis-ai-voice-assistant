import pytest

import config
from wake import compile_profiles, match_profile, strip_wake

PROFILES = compile_profiles(config.WAKE_PROFILES)


@pytest.mark.parametrize("heard,expected", [
    ("mahoraga", "mahoraga"),
    ("hey maharaja what time is it", "mahoraga"),
    ("my horror ga", "mahoraga"),
    ("dobby open youtube", "dabi"),
    ("hello daffy", "doffy"),
    ("what a lovely day", None),
    ("i am mad about you", None),       # "maD ABout" is not "dab"
    ("", None),
])
def test_match_profile(heard, expected):
    assert match_profile(heard, PROFILES) == expected


@pytest.mark.parametrize("said,question", [
    ("Hey Jarvis, what's the time?", "what's the time?"),
    ("Mahoraga open YouTube", "open YouTube"),
    ("Mahogany tables", "Mahogany tables"),
    ("Mahoraga", "Mahoraga"),
])
def test_strip_wake(said, question):
    assert strip_wake(said) == question
