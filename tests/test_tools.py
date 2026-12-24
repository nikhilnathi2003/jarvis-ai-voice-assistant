import sys
from types import SimpleNamespace

import pytest

import config
import tools


def test_every_tool_has_a_schema_and_a_function():
    assert {t["function"]["name"] for t in tools.TOOL_SCHEMAS} == set(tools.TOOL_FUNCTIONS)


def test_web_search_adds_the_date_and_survives_failure(monkeypatch):
    monkeypatch.setattr(tools, "_search_duckduckgo", lambda q: f"- result for {q}")
    assert "Today's date is" in tools.web_search("cats")
    assert "- result for cats" in tools.web_search("cats")

    def boom(_):
        raise RuntimeError("offline")
    monkeypatch.setattr(tools, "_search_duckduckgo", boom)
    assert tools.web_search("cats") == "Search failed: offline"


@pytest.fixture
def clicks(monkeypatch):
    done = []
    monkeypatch.setitem(sys.modules, "pyautogui", SimpleNamespace(
        moveTo=lambda x, y, duration: done.append((x, y)), click=lambda: done.append("click")))
    monkeypatch.setattr(tools, "_vision_locate", lambda prompt: ("Option B", 500.0, 250.0, 2000, 1000))
    monkeypatch.setattr(tools, "_speak", None)
    monkeypatch.setattr(tools, "_confirm_click", None)
    return done


def test_click_scales_to_the_screen(clicks):
    assert tools.answer_screen_question() == "Clicked Option B."
    assert clicks == [(1000, 250), "click"]


@pytest.mark.parametrize("confirmer", [None, lambda label: False])
def test_click_confirm_never_clicks_without_a_yes(clicks, monkeypatch, confirmer):
    monkeypatch.setattr(config, "CLICK_CONFIRM", True)
    monkeypatch.setattr(tools, "_confirm_click", confirmer)
    tools.answer_screen_question()
    assert clicks == []


def test_off_screen_coordinates_are_not_clicked(clicks, monkeypatch):
    monkeypatch.setattr(tools, "_vision_locate", lambda prompt: ("B", 1700.0, 10.0, 2000, 1000))
    assert "couldn't confidently" in tools.answer_screen_question()
    assert clicks == []


def test_thinking_is_stripped_from_vision_answers():
    assert tools._strip_thinking("<think>hmm</think> It's B.") == "It's B."
    assert tools._strip_thinking("<think>ran out of tokens") == ""
