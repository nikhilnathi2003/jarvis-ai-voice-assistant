"""LLM output must never reach a shell, and only listed apps may start."""
import pytest

import config
import launcher
import tools

ATTACKS = [
    'x & calc',
    'x; touch pwned',
    'notepad & del /q *',
    r'C:\Windows\System32\calc.exe',
    '%COMSPEC% /c calc',
    '',
]


@pytest.mark.parametrize("name", ATTACKS)
def test_open_app_refuses_anything_not_on_the_list(launched, name):
    assert "on my list" in tools.open_app(name=name)
    assert launched == []


def test_open_app_starts_known_and_configured_apps(launched, monkeypatch):
    monkeypatch.setattr(config, "EXTRA_APPS", {"Discord": r"C:\Apps\Discord.exe"})
    assert tools.open_app(name="Notepad") == "Opening Notepad."
    assert tools.open_app(app="discord") == "Opening discord."
    assert launched == [("notepad", ""), (r"C:\Apps\Discord.exe", "")]


@pytest.mark.parametrize("url", [
    'https://a.com/" & calc & "',
    'https://a.com/ --gpu-launcher=calc',
    "https://a.com/\r\ncalc",
])
def test_urls_are_encoded_into_one_harmless_argument(launched, url):
    tools.open_website(site=url)
    [(target, argument)] = launched
    assert target == "chrome"
    assert argument.startswith("https://a.com/")
    assert not set(argument) & set('" \r\n<>|^\\')


@pytest.mark.parametrize("url", ["file:///etc/passwd", "javascript:alert(1)", "https://", ""])
def test_safe_url_rejects_non_web_addresses(url):
    with pytest.raises(ValueError):
        launcher.safe_url(url)


def test_safe_url_leaves_normal_urls_alone():
    url = "https://www.google.com/search?q=a+b%20c&hl=en#top"
    assert launcher.safe_url(url) == url


def test_browser_choice_and_fallback(launched, monkeypatch):
    tools.open_website(site="github", browser="Edge")
    monkeypatch.setattr(config, "DEFAULT_BROWSER", "")
    tools.open_website(site="github")
    assert launched == [("msedge", "https://github.com"), ("https://github.com", "")]


def test_missing_browser_falls_back_to_default(monkeypatch):
    opened = []

    def startfile(target, arguments=""):
        if target == "chrome":
            raise OSError("not found")
        opened.append(target)

    monkeypatch.setattr(launcher, "IS_WINDOWS", True)
    monkeypatch.setattr(launcher, "_startfile", startfile)
    launcher.open_url("https://example.com", "chrome")
    assert opened == ["https://example.com"]


@pytest.mark.parametrize("site,spoken", [
    ("youtube", "YouTube"), ("spotify", "Spotify"), ("whatsapp", "WhatsApp"),
    ("gmail", "Gmail"), ("example.com", "Example"), ("best pizza near me", "Google"),
])
def test_spoken_labels(launched, site, spoken):
    assert tools.open_website(site=site) == f"Opening {spoken}."
