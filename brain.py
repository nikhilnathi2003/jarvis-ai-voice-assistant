"""Brain: sends text to the LLM, runs tools, returns a spoken reply.

Reliability layers:
- Groq primary, Gemini automatic fallback (see providers.py).
- Llama sometimes mangles tool calls (API 400 OR a <function=...> tag in the
  text). We detect both, run the tool ourselves, and answer from real results.
- Llama sometimes STALLS ("let me search...") instead of searching. We catch
  that and force a real search + answer in the same turn.
- Every tool call is retried once on failure; if it still fails, the error is
  fed BACK to the model so it can explain or try another way (never crash).
- Everything is logged to mahoraga.log: tool, arguments, outcome, provider.
"""
import json
import re
import threading

import groq

import config
import providers
from log import get_logger
from tools import TOOL_FUNCTIONS, TOOL_SCHEMAS

log = get_logger("brain")

# Tools that DO something (vs. fetch info): run once, confirm, never repeat.
ACTION_TOOLS = {"open_website", "open_app", "play_youtube", "answer_screen_question"}

_FUNC_RE = re.compile(r"<function=(\w+)[^{<]*(?=\{)")
_FUNC_TAG_RE = re.compile(r"<function=.*?(</function>|$)", re.DOTALL)
# "let me search", "I'll look that up", "searching for", "let me check", etc.
_DEFER_RE = re.compile(
    r"\b(let me|i'?ll|i will|i'?m going to|gonna|going to|let's)\s+"
    r"(search|look|check|find|see|get|pull up)\b"
    r"|searching\s+(for|the|now)|look(ing)? (it|that) up",
    re.I,
)


def _parse_text_calls(text):
    """Find tool calls the model wrote out as text. Returns [(name, args_json)]."""
    decoder = json.JSONDecoder()
    calls = []
    for m in _FUNC_RE.finditer(text):
        try:
            args, _ = decoder.raw_decode(text, m.end())
        except ValueError:
            continue
        calls.append((m.group(1), json.dumps(args)))
    if not calls:
        # some models emit the bare JSON instead: {"name": ..., "arguments": {...}}
        try:
            call = json.loads(text)
            calls.append((call["name"], json.dumps(call.get("arguments") or {})))
        except (ValueError, KeyError, TypeError, AttributeError):
            pass
    return calls


def _failed_generation(error):
    """The model's raw output from a Groq 'tool_use_failed' error."""
    body = getattr(error, "body", None)
    if isinstance(body, dict):
        details = body.get("error", body)
        if isinstance(details, dict) and details.get("failed_generation"):
            return details["failed_generation"]
    return str(error)


def _run_tool(name, raw_args):
    """Run one tool with a single retry. Returns (result_text, ok_bool)."""
    fn = TOOL_FUNCTIONS.get(name)
    if not fn:
        log.error("unknown tool requested: %s", name)
        return f"Unknown tool: {name}", False
    try:
        args = json.loads(raw_args or "{}") or {}   # some models send null
    except Exception as ex:
        log.error("bad arguments for %s: %s (%s)", name, raw_args, ex)
        return f"Tool error: could not read arguments ({ex})", False

    for attempt in (1, 2):
        try:
            result = fn(**args)
            log.info("tool %s(%s) -> OK: %.200s", name, raw_args, str(result))
            return str(result), True
        except Exception as ex:
            log.warning("tool %s attempt %d failed: %s", name, attempt, ex)
            if attempt == 2:
                return f"Tool error: {ex}", False


class Brain:
    def __init__(self, groq_client):
        self.client = groq_client
        self.history = [{"role": "system", "content": config.SYSTEM_PROMPT}]
        self._lock = threading.Lock()   # one question at a time (web requests overlap)

    def _trim(self):
        if len(self.history) > config.MAX_HISTORY_TURNS + 1:
            recent = self.history[-config.MAX_HISTORY_TURNS:]
            # Start on a user message: a tool result cut off from the call it
            # answers makes the API reject the whole conversation.
            while recent and recent[0]["role"] != "user":
                recent.pop(0)
            self.history = [self.history[0]] + recent

    def _complete(self, with_tools):
        response, provider = providers.complete(
            self.client, self.history, TOOL_SCHEMAS if with_tools else None)
        if provider != config.PRIMARY_PROVIDER:
            print(f"   (answered by {provider} — {config.PRIMARY_PROVIDER} was unavailable)")
        return response

    def _answer_from_text_calls(self, text):
        """Run tool calls that arrived as text, then answer from the results."""
        parts = []
        for name, raw in _parse_text_calls(text):
            result, ok = _run_tool(name, raw)
            print(f"   🔎 (recovered) {name}({raw})")
            if ok and name in ACTION_TOOLS:
                return self._finish(result)   # same rule as below: one action only
            parts.append(f"{name} -> {result}")
        if parts:
            self.history.append({
                "role": "user",
                "content": "Tool results for my last question (answer naturally using these, no XML):\n" + "\n".join(parts),
            })
        return self._finish(self._complete(with_tools=False).choices[0].message.content)

    def _is_deferral(self, text):
        return bool(_DEFER_RE.search(text or ""))

    def _finish(self, content):
        reply = (content or "").strip()
        reply = _FUNC_TAG_RE.sub("", reply).strip()
        if not reply:
            reply = "Sorry, I couldn't get that one — try asking again."
        self.history.append({"role": "assistant", "content": reply})
        return reply

    def think(self, user_text: str) -> str:
        with self._lock:
            log.info("user: %s", user_text)
            self.history.append({"role": "user", "content": user_text})
            self._trim()
            try:
                return self._think()
            except Exception as e:
                log.error("all providers failed: %s", e)
                return self._finish(
                    "I couldn't reach my brain just now — check the internet "
                    "connection and try again in a moment.")

    def _think(self) -> str:
        forced = False

        for _ in range(6):
            try:
                response = self._complete(with_tools=True)
            except groq.BadRequestError as e:
                if "tool_use_failed" not in str(e):
                    raise
                return self._answer_from_text_calls(_failed_generation(e))

            msg = response.choices[0].message
            content = msg.content or ""

            if not msg.tool_calls:
                if "<function=" in content:
                    return self._answer_from_text_calls(content)
                # It announced a search instead of doing it -> force the real thing.
                if self._is_deferral(content) and not forced:
                    forced = True
                    self.history.append({"role": "assistant", "content": content})
                    self.history.append({
                        "role": "user",
                        "content": "Don't tell me you'll search — use your web_search tool right now and reply with the real answer.",
                    })
                    continue
                return self._finish(content)

            # If it wants to DO something (open an app/site), run exactly ONE
            # action and confirm right away — never fire it across every browser.
            action = next((tc for tc in msg.tool_calls
                           if tc.function.name in ACTION_TOOLS), None)
            if action is not None:
                result, ok = _run_tool(action.function.name, action.function.arguments)
                print(f"   ⚡ {action.function.name}({action.function.arguments})")
                if ok:
                    return self._finish(result)
                # Action failed twice: tell the model so it can explain/adapt.
                self.history.append({
                    "role": "user",
                    "content": f"That action failed with: {result}. "
                               "Briefly tell me what went wrong or try another way.",
                })
                continue

            # Otherwise these are info tools (search, time, screen): run them
            # and feed results (or errors) back so it can answer or adapt.
            self.history.append({
                "role": "assistant",
                "content": content,
                "tool_calls": [{
                    "id": tc.id, "type": "function",
                    "function": {"name": tc.function.name, "arguments": tc.function.arguments},
                } for tc in msg.tool_calls],
            })
            for tc in msg.tool_calls:
                result, _ok = _run_tool(tc.function.name, tc.function.arguments)
                print(f"   🔎 {tc.function.name}({tc.function.arguments})")
                self.history.append({"role": "tool", "tool_call_id": tc.id, "content": result})

        return self._finish("I got stuck working that out — could you ask again?")
