"""Agent tests without a real LLM: guardrail helpers, and the full loop driven by a scripted fake model
(talking to the real MCP server over stdio)."""
import asyncio
import json

import pytest
from openai.types.chat import ChatCompletion

from dclde_agent import agent, config, llm


def test_numbers_in():
    text = "4,853 calls at 96 kHz (16.5 kHz low-pass) on 2017-07-08 in HE_67391498 and StrGeoN1, lon -123.19."
    assert agent.numbers_in(text) == {4853, 96, 16.5, 2017, 7, 8, -123.19}


def test_ungrounded():
    tools_out = '{"kw":4853,"lat":48.52,"lon":-123.19}'
    assert agent.ungrounded("HaroStraitNorth has 4,853 calls at 48.52 N, 123.19 W; 3 sides.", tools_out) == []
    assert agent.ungrounded("HaroStraitNorth has about 5,000 calls.", tools_out) == [5000]
    assert agent.ungrounded("4,853 killer whale and 473 abiotic", '{"rows":{"X":[4853,0,473,0]}}') == []


def test_split_from():
    answer = 'Plan:\n```json\n{"train": ["A"], "validation": [], "test": ["B"], "background_from": []}\n```'
    assert agent.split_from(answer)["test"] == ["B"]
    assert agent.split_from("no json here") is None
    assert agent.split_from('```json\n{"answer": 3}\n```') is None


def _reply(content=None, tool=None, args=None):
    message = {"role": "assistant", "content": content}
    if tool:
        message["tool_calls"] = [{"id": f"call_{tool}", "type": "function",
                                  "function": {"name": tool, "arguments": json.dumps(args)}}]
    return ChatCompletion.model_validate({
        "id": "x", "object": "chat.completion", "created": 0, "model": "fake",
        "choices": [{"index": 0, "finish_reason": "tool_calls" if tool else "stop", "message": message}],
        "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15}})


@pytest.mark.skipif(not config.DB_PATH.exists(), reason="needs data/dclde.sqlite")
def test_loop_with_fake_model(monkeypatch):
    leaky = {"train": ["HaroStraitNorth", "Tekteksen"], "test": ["HaroStraitSouth"], "background_from": []}
    safe = {"train": ["HaroStraitNorth", "HaroStraitSouth", "Tekteksen"], "test": ["BoundaryPass"],
            "background_from": ["BoundaryPass"]}
    script = iter([
        _reply(tool="class_counts", args={"datasets": ["HaroStraitNorth"]}),
        _reply(f"HaroStraitNorth has 4853 calls.\n```json\n{json.dumps(leaky)}\n```"),  # leaky -> guardrail
        _reply(f"HaroStraitNorth has 4853 calls.\n```json\n{json.dumps(safe)}\n```"),
    ])
    seen = []
    monkeypatch.setattr(llm, "chat", lambda messages, **kw: (seen.append(messages[-1]), next(script))[1])

    async def run():
        async with agent.Agent("tools") as a:
            assert {t["function"]["name"] for t in a.tool_schemas} == {
                "deployment_summary", "class_counts", "annotation_notes", "check_split"}
            return await a.ask("Plan a split")

    r = asyncio.run(run())
    assert r["stopped"] == "answer"
    assert len(r["guardrail_feedback"]) == 1 and "same encounter" in r["guardrail_feedback"][0][0]
    assert r["split_check"]["passed"] and r["ungrounded_numbers"] == []
    assert seen[1]["role"] == "tool" and '"KW"' not in seen[1]["content"][:0]  # tool result went back to the model
    assert seen[2]["content"].startswith("Guardrail check failed")


def test_fit_keeps_valid_json_and_errors():
    big = {"passed": False, "errors": [f"error {i}" for i in range(5)], "warnings": ["w" * 300 for _ in range(20)],
           "counts": {"train": {"deployments": [f"D{i:02d}" for i in range(30)]}}}
    text = json.dumps(big)
    short = agent.fit(text, 1500)
    data = json.loads(short)  # still valid JSON
    assert len(short) <= 1500 and data["errors"] == big["errors"]
    assert data["warnings"][-1].endswith("more not shown")
    assert agent.fit('{"a": 1}', 1500) == '{"a": 1}'


def test_mentioned():
    names = ["LimeKiln", "orcasound_lab", "HaroStraitNorth", "HaroStraitSouth", "StrGeoN1", "StrGeoN2"]
    q = "Train on limekiln and orcasound_lab, test on HaroStraitNorth (not StrGeoN12)."
    assert agent.mentioned(q, names) == ["LimeKiln", "orcasound_lab", "HaroStraitNorth"]


def _run(monkeypatch, replies, question):
    script = iter(replies)
    seen = []
    monkeypatch.setattr(llm, "chat", lambda messages, **kw: (seen.append((messages[-1], kw)), next(script))[1])

    async def run():
        async with agent.Agent("tools") as a:
            return await a.ask(question)

    return asyncio.run(run()), seen


@pytest.mark.skipif(not config.DB_PATH.exists(), reason="needs data/dclde.sqlite")
def test_evidence_guardrail(monkeypatch):
    # 1. an answer without any tool call is sent back
    r, seen = _run(monkeypatch, [
        _reply("VERDICT: SAFE"),
        _reply(tool="check_split", args={"train": ["LimeKiln", "orcasound_lab"], "test": ["HaroStraitNorth"]}),
        _reply("Same encounter. VERDICT: UNSAFE"),
    ], "Train on LimeKiln and orcasound_lab and test on HaroStraitNorth.")
    assert "without calling any tool" in r["guardrail_feedback"][0][0] and r["stopped"] == "answer"
    # 2. a deployment named in the question but never looked up is reported
    r, _ = _run(monkeypatch, [
        _reply(tool="check_split", args={"train": ["LimeKiln"], "test": ["HaroStraitNorth"]}),
        _reply("VERDICT: SAFE"),
        _reply(tool="check_split", args={"train": ["LimeKiln", "orcasound_lab"], "test": ["HaroStraitNorth"]}),
        _reply("VERDICT: UNSAFE"),
    ], "Train on LimeKiln and orcasound_lab and test on HaroStraitNorth.")
    assert "orcasound_lab" in r["guardrail_feedback"][0][0] and len(r["guardrail_feedback"]) == 1


@pytest.mark.skipif(not config.DB_PATH.exists(), reason="needs data/dclde.sqlite")
def test_unknown_arguments_are_rejected_before_the_call(monkeypatch):
    r, seen = _run(monkeypatch, [
        _reply(tool="class_counts", args={"by": "ecotype", "include_ecotype": "OKW"}),
        _reply(tool="class_counts", args={"by": "ecotype"}),
        _reply("ANSWER: BarkleyCanyon"),
    ], "Which deployments have OKW?")
    assert r["tool_calls"][0]["error"] and not r["tool_calls"][1]["error"]
    assert "unknown argument(s) include_ecotype" in seen[1][0]["content"]


@pytest.mark.skipif(not config.DB_PATH.exists(), reason="needs data/dclde.sqlite")
def test_out_of_steps_forces_a_final_answer(monkeypatch):
    replies = [_reply(tool="deployment_summary", args={}) for _ in range(agent.MAX_STEPS)]
    r, seen = _run(monkeypatch, replies + [_reply("final answer")], "Tell me about the data.")
    assert r["stopped"] == "max_steps_forced" and r["answer"] == "final answer"
    assert seen[-1][0]["content"] == agent.FINISH and seen[-1][1]["tools"] is None


@pytest.mark.skipif(not config.DB_PATH.exists(), reason="needs data/dclde.sqlite")
def test_large_split_result_does_not_break_the_guardrail(monkeypatch):
    """Regression: a check_split result longer than TOOL_OUTPUT_CHARS used to be cut and then parsed."""
    from dclde_agent import tools
    names = list(tools._dep().index)
    split = {"train": names[:14], "validation": names[14:24], "test": names[24:], "background_from": names}
    assert len(json.dumps(tools.check_split(split["train"], split["test"], split["validation"],
                                            split["background_from"]))) > agent.TOOL_OUTPUT_CHARS
    r, _ = _run(monkeypatch, [
        _reply(tool="deployment_summary", args={}),
        _reply(f"```json\n{json.dumps(split)}\n```"),
        _reply(tool="deployment_summary", args={}),
        _reply(f"```json\n{json.dumps(split)}\n```"),
        _reply(tool="deployment_summary", args={}),
        _reply(f"```json\n{json.dumps(split)}\n```"),
        _reply(tool="deployment_summary", args={}),
        _reply(f"```json\n{json.dumps(split)}\n```"),
    ], "Propose a split.")
    assert r["split_check"]["passed"] is False and r["stopped"] == "answer_unfixed"
    assert len(r["guardrail_feedback"]) == agent.MAX_RETRIES
