import groq
import httpx
import pytest
from conftest import FakeGroq, reply

import brain as brain_module
import config
import providers
from brain import Brain


@pytest.fixture
def tool_log(monkeypatch):
    log = []

    def make(name):
        def run(**kwargs):
            log.append((name, kwargs))
            return f"{name} result"
        return run
    monkeypatch.setattr(brain_module, "TOOL_FUNCTIONS",
                        {n: make(n) for n in brain_module.TOOL_FUNCTIONS})
    return log


def bad_request(body):
    response = httpx.Response(400, request=httpx.Request("POST", "https://groq.test"))
    return groq.BadRequestError(f"Error code: 400 - {body}", response=response, body=body)


def test_plain_answer():
    b = Brain(FakeGroq(reply("Hello.")))
    assert b.think("hi") == "Hello."
    assert [m["role"] for m in b.history] == ["system", "user", "assistant"]


def test_info_tool_result_goes_back_to_the_model(tool_log):
    llm = FakeGroq(reply(calls=[("web_search", {"query": "news"})]), reply("Here it is."))
    assert Brain(llm).think("news?") == "Here it is."
    assert tool_log == [("web_search", {"query": "news"})]
    assert llm.requests[1]["messages"][-1] == {
        "role": "tool", "tool_call_id": "c0", "content": "web_search result"}


def test_only_one_action_runs_per_question(tool_log):
    llm = FakeGroq(reply(calls=[("open_website", {"site": "a.com"}), ("open_website", {"site": "b.com"})]))
    assert Brain(llm).think("open it") == "open_website result"
    assert tool_log == [("open_website", {"site": "a.com"})]


def test_null_arguments_are_accepted(tool_log):
    llm = FakeGroq(reply(calls=[("get_current_datetime", "null")]), reply("Noon."))
    Brain(llm).think("time?")
    assert tool_log == [("get_current_datetime", {})]


def test_unknown_tool_is_reported_not_run():
    result, ok = brain_module._run_tool("format_disk", "{}")
    assert not ok and "Unknown tool" in result


def test_tool_call_written_as_text_is_recovered(tool_log):
    text = 'Sure. <function=web_search>{"query": "x", "o": {"a": 1}}</function>'
    llm = FakeGroq(reply(text), reply("Found it."))
    assert Brain(llm).think("look") == "Found it."
    assert tool_log == [("web_search", {"query": "x", "o": {"a": 1}})]


def test_function_tags_are_never_spoken():
    b = Brain(None)
    assert b._finish('Done. <function=web_search>{"query":"x"}</function>') == "Done."


@pytest.mark.parametrize("generation", [
    '<function=web_search{"query": "it\'s"}</function>',
    '{"name": "web_search", "arguments": {"query": "it\'s"}}',
])
def test_tool_use_failed_error_is_recovered(tool_log, generation):
    error = bad_request({"error": {"code": "tool_use_failed", "failed_generation": generation}})
    llm = FakeGroq(error, reply("Recovered."))
    assert Brain(llm).think("look") == "Recovered."
    assert tool_log == [("web_search", {"query": "it's"})]


def test_announcing_a_search_forces_a_real_one(tool_log):
    llm = FakeGroq(reply("Let me search for that."),
                   reply(calls=[("web_search", {"query": "x"})]), reply("Answer."))
    assert Brain(llm).think("x?") == "Answer."


@pytest.mark.parametrize("error", [RuntimeError("offline"), bad_request({"error": {"message": "no such model"}})])
def test_provider_failure_becomes_a_spoken_apology(error):
    assert "couldn't reach my brain" in Brain(FakeGroq(error)).think("hi")


def test_failure_while_recovering_does_not_crash(tool_log):
    llm = FakeGroq(reply('<function=web_search>{"query":"x"}</function>'), RuntimeError("offline"))
    assert "couldn't reach my brain" in Brain(llm).think("hi")


def test_trimmed_history_never_starts_with_an_orphaned_tool_result():
    b = Brain(None)
    for _ in range(6):
        b.history += [{"role": "user", "content": "q"}, {"role": "assistant", "content": "", "tool_calls": []},
                      {"role": "tool", "content": "1"}, {"role": "tool", "content": "2"},
                      {"role": "assistant", "content": "a"}]
        b._trim()
        assert [m["role"] for m in b.history[:2]] == ["system", "user"]
        assert len(b.history) <= config.MAX_HISTORY_TURNS + 1


def test_gemini_is_used_when_groq_fails(monkeypatch):
    monkeypatch.setattr(config, "GEMINI_API_KEY", "g")
    monkeypatch.setattr(providers, "_call_gemini", lambda messages, tools: reply("From Gemini."))
    assert Brain(FakeGroq(RuntimeError("429"))).think("hi") == "From Gemini."
