"""Opens web pages and apps WITHOUT going through a command shell.

The page / app name comes from an LLM (which in turn read a transcript, or a web
page), so it is untrusted text. Two rules keep it harmless:
  * nothing here ever builds a command line - Windows' own ShellExecute
    (os.startfile) is called directly, so `&`, `|`, `%` and quotes mean nothing;
  * URLs must be http(s) and are percent-encoded, so they can't smuggle in extra
    browser flags either.
"""
import os
import sys
import webbrowser
from urllib.parse import quote, urlsplit

IS_WINDOWS = sys.platform == "win32"

# Reserved URL characters that may stay as they are. Spaces, quotes, backslashes,
# <>|^` and control characters are not in the list, so they get %-encoded.
_URL_SAFE = "%/:=&?~#+!$,;'@()*[]"


def _startfile(target: str, arguments: str = ""):
    if arguments:
        os.startfile(target, "open", arguments)
    else:
        os.startfile(target)


def safe_url(url: str) -> str:
    """Return an encoded http(s) URL, or raise ValueError."""
    url = (url or "").strip()
    parts = urlsplit(url)
    if parts.scheme.lower() not in ("http", "https") or not parts.hostname:
        raise ValueError(f"not a web address: {url!r}")
    return quote(url, safe=_URL_SAFE)


def open_url(url: str, browser_exe: str = ""):
    """Open a URL in the named browser, or the system default one."""
    url = safe_url(url)
    if not IS_WINDOWS:
        if not webbrowser.open(url):
            raise RuntimeError("no web browser found")
        return
    if browser_exe:
        try:
            _startfile(browser_exe, url)
            return
        except OSError:
            pass  # that browser isn't installed -> use the default one
    _startfile(url)


def open_program(target: str):
    """Start a program. `target` must come from an allow-list, never from the LLM."""
    if not IS_WINDOWS:
        raise RuntimeError("opening desktop apps only works on Windows")
    _startfile(target)
