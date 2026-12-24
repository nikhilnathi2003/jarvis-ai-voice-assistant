"""One place that talks to the LLM providers.

Which one goes first is controlled by config.PRIMARY_PROVIDER ("gemini" or
"groq") — whichever fails, the other is tried automatically. Both speak the
same OpenAI-style "chat completions with tools" format, so the brain doesn't
care which one answered.
"""
import json
from types import SimpleNamespace

import groq as groq_sdk
import requests

import config
from log import get_logger

log = get_logger("providers")

GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"


def _to_obj(data):
    """Turn nested dicts into attribute-style objects (like the Groq SDK returns)."""
    return json.loads(json.dumps(data), object_hook=lambda d: SimpleNamespace(**d))


def _call_gemini(messages, tools=None):
    """Call Gemini through its OpenAI-compatible endpoint."""
    body = {
        "model": config.GEMINI_MODEL,
        "messages": messages,
        "temperature": 0.5,
        "max_tokens": 1024,
    }
    if tools:
        body["tools"] = tools
        body["tool_choice"] = "auto"
    resp = requests.post(
        GEMINI_URL,
        headers={"Authorization": f"Bearer {config.GEMINI_API_KEY}",
                 "Content-Type": "application/json"},
        json=body,
        timeout=45,
    )
    resp.raise_for_status()
    out = _to_obj(resp.json())
    # normalize fields the brain reads, in case they're missing
    msg = out.choices[0].message
    if not hasattr(msg, "content"):
        msg.content = ""
    if not hasattr(msg, "tool_calls"):
        msg.tool_calls = None
    return out


def _call_groq(groq_client, messages, tools=None):
    kwargs = dict(model=config.LLM_MODEL, messages=messages,
                  temperature=0.5, max_tokens=1024)
    if "gpt-oss" in config.LLM_MODEL:
        # A reasoning model: its hidden thinking counts towards max_tokens, so
        # keep that short - this is a voice assistant, it has to be quick.
        kwargs["extra_body"] = {"reasoning_effort": "low"}
    if tools:
        kwargs["tools"] = tools
        kwargs["tool_choice"] = "auto"
    return groq_client.chat.completions.create(**kwargs)


def complete(groq_client, messages, tools=None):
    """Try the primary provider (config.PRIMARY_PROVIDER); if it fails for any
    reason, automatically try the other one.

    Returns (response, provider_name_that_answered).
    Note: a Groq 'tool_use_failed' error is re-raised WITHOUT falling back —
    the brain has special recovery logic just for that one case.
    """
    order = [config.PRIMARY_PROVIDER, "groq" if config.PRIMARY_PROVIDER == "gemini" else "gemini"]
    last_error = None

    for name in order:
        try:
            if name == "groq":
                return _call_groq(groq_client, messages, tools), "groq"
            else:
                if not config.GEMINI_API_KEY:
                    raise RuntimeError("No GEMINI_API_KEY set.")
                return _call_gemini(messages, tools), "gemini"
        except groq_sdk.BadRequestError as e:
            if "tool_use_failed" in str(e):
                raise  # brain recovers from mangled tool calls itself — never fall back for this
            log.warning("%s rejected the request (%s)", name, e)
            last_error = e
        except Exception as e:
            log.warning("%s failed (%s)", name, e)
            last_error = e

    log.error("All providers failed: %s", last_error)
    raise last_error
