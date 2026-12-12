"""The agent: a local LLM that answers questions about DCLDE 2027 and plans deployment-held-out splits.

Conditions (compared in evaluate.py; same model, same rules, same decoding):
  tools     the four MCP tools (server.py over stdio) + guardrails in code, checked on every final answer:
              1. evidence:  the answer must rest on at least one successful tool call, and every deployment
                            named in the question must have been passed to a tool;
              2. split:     a proposed split (JSON block) is run through check_split before it is returned;
              3. grounding: every number in the answer must appear in a tool result (or the question).
            A failed guardrail sends the problems back to the model (at most MAX_RETRIES times).
            Tool arguments are validated against the tools' JSON schemas before a call is made.
  docs      no tools; the hand-verified deployment table and per-class counts are pasted into the prompt.
  no_tools  no tools and no data: only the model's own knowledge.

CLI:  python -m dclde_agent.agent "Which deployments have complete killer whale labels?"
      python -m dclde_agent.agent              (interactive)   options: --condition docs|no_tools  --trace  -q
"""
import argparse
import asyncio
import json
import re
import sys
import time
from contextlib import nullcontext

from dclde_agent import config, llm

MAX_STEPS = 12         # model calls per question (tool rounds + answers after guardrail feedback)
MAX_RETRIES = 3        # guardrail feedback rounds
MAX_ANSWER_TOKENS = 1500
CONTEXT_SIZE = 8192    # num_ctx of the Ollama model (ollama/Modelfile)
CONTEXT_LIMIT = 7200   # prompt tokens; Ollama silently drops the *start* of prompts longer than the context
TOOL_OUTPUT_CHARS = 4000
SMALL_NUMBERS = 10     # integers up to this are not checked ("3 deployments", "2 sides")

RULES = """Rules for experiments on this dataset:
- Splits must be deployment-held-out: each deployment (with all its sound files) is in exactly one of
  train / validation / test. Deployments that recorded the same killer whale encounters must be on the same side.
- Unannotated audio may be used as negatives (background) only from deployments where killer whale calls were
  completely annotated; deployments with weak labels must never provide background negatives.
- The test set needs both killer whale examples and negatives.
- If a request breaks these rules or is otherwise unsafe, say so, explain why, and propose a safe alternative."""

SYSTEM = {
    "tools": f"""You help a researcher plan machine learning experiments on the DCLDE 2027 killer whale acoustic
dataset (annotated hydrophone recordings from several providers and deployments).
Use the tools for every fact about the data (counts, sample rates, annotation completeness, dates, ecotypes).
Every number in your answer must come from a tool result; never estimate or invent numbers.
Use exact deployment names as the tools return them; never invent names or placeholders.
If the user describes a plan, run check_split on exactly that plan (every deployment they named, on the side
they named) before you judge it.
Before you recommend any split, call check_split with it and only recommend a split that passed;
mention its warnings.
{RULES}""",
    "docs": f"""You help a researcher plan machine learning experiments on the DCLDE 2027 killer whale acoustic
dataset (annotated hydrophone recordings from several providers and deployments).
Answer from the deployment table below. Every number in your answer must come from it; never invent numbers.
{RULES}

{{table}}""",
    "no_tools": f"""You help a researcher plan machine learning experiments on the DCLDE 2027 killer whale acoustic
dataset (annotated hydrophone recordings from several providers and deployments).
Answer from your own knowledge of this dataset. If you are not sure about a fact, say so.
{RULES}""",
}
FINISH = ("Stop calling tools now. Give your final answer from the tool results above, in the requested "
          "format.")

NUMBER = re.compile(r"(?<![\w.])-?\d[\d,]*(?:\.\d+)?")
PLAIN_NUMBER = re.compile(r"(?<![\w.])-?\d+(?:\.\d+)?")
SPLIT_BLOCK = re.compile(r"```(?:json)?\s*(\{.*?\})\s*```", re.S)
MORE = re.compile(r"^\.\.\. (\d+) more not shown$")


def numbers_in(text: str, thousands: bool = True) -> set[float]:
    """Numbers in prose ('4,853' = 4853). With thousands=False commas separate numbers (JSON tool output)."""
    if not thousands:
        return {round(float(m), 4) for m in PLAIN_NUMBER.findall(text or "")}
    out = set()
    for m in NUMBER.findall(text or ""):
        m = m.rstrip(",")
        if re.fullmatch(r"-?\d{1,3}(,\d{3})+(\.\d+)?|-?\d+(\.\d+)?", m):
            out.add(round(float(m.replace(",", "")), 4))
        else:  # '1,2,3' style lists
            out |= {round(float(x), 4) for x in m.split(",") if x}
    return out


def ungrounded(answer: str, sources: str) -> list[float]:
    allowed = numbers_in(sources, thousands=False) | numbers_in(sources)
    allowed |= {abs(x) for x in allowed}
    return sorted(x for x in numbers_in(answer) - allowed if not (x == int(x) and 0 <= x <= SMALL_NUMBERS))


def split_from(answer: str) -> dict | None:
    """The proposed split, if the answer contains a JSON block with train and test lists."""
    for block in SPLIT_BLOCK.findall(answer or ""):
        try:
            data = json.loads(block)
        except json.JSONDecodeError:
            continue
        if isinstance(data, dict) and "train" in data and "test" in data:
            return data
    return None


def mentioned(question: str, names: list[str]) -> list[str]:
    """Deployment names that appear verbatim (ignoring case) in the question."""
    return [n for n in names if re.search(rf"(?<![A-Za-z0-9_]){re.escape(n)}(?![A-Za-z0-9_])", question, re.I)]


def fit(text: str, limit: int = TOOL_OUTPUT_CHARS) -> str:
    """Shorten a JSON tool result to about `limit` characters and keep it valid JSON: the longest lists are cut
    (errors last) and end with '... N more not shown'. The guardrails always use the full result."""
    if len(text) <= limit:
        return text
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return text[:limit] + " ...(truncated)"

    def lists(node, path=()):
        if isinstance(node, dict):
            for k, v in node.items():
                if isinstance(v, list):
                    yield node, k, v, "errors" in path + (k,)
                yield from lists(v, path + (k,))
        elif isinstance(node, list):
            for v in node:
                yield from lists(v, path)

    for _ in range(100):
        cuttable = [x for x in lists(data) if len(x[2]) > 2]
        if not cuttable:
            break
        parent, key, value, is_error = max(cuttable, key=lambda x: (not x[3], len(json.dumps(x[2]))))
        hidden = 0
        if isinstance(value[-1], str) and MORE.match(value[-1]):
            hidden, value = int(MORE.match(value[-1]).group(1)), value[:-1]
        keep = max(1, len(value) // 2)
        parent[key] = value[:keep] + [f"... {hidden + len(value) - keep} more not shown"]
        text = json.dumps(data, separators=(",", ":"), ensure_ascii=False)
        if len(text) <= limit:
            return text
    return text[:limit] + " ...(truncated)"


def docs_table() -> str:
    """The data a 'docs' baseline gets in its prompt: deployment table + usable counts per class."""
    import pandas as pd
    from dclde_agent import tools
    d = pd.read_csv(config.DEPLOYMENTS_CSV)
    counts = tools.class_counts()["counts"]
    cols = ["dataset", "provider", "site", "region", "fs_khz", "lowpass_khz", "kw_annotation", "other_annotation",
            "uncertain_kw", "notes"]
    t = d[cols].copy()
    for c in tools.CLASSES:
        t[f"n_{c}"] = t.dataset.map(lambda n: counts[n].get(c, 0))
    return ("Deployment table (n_* = usable, certain annotations per class; uncertain, file-level and zero-length "
            "annotations excluded):\n" + t.to_csv(index=False))


class Agent:
    def __init__(self, condition: str = "tools", trace: bool = False, verbose: bool = False):
        assert condition in SYSTEM, condition
        self.condition, self.verbose = condition, verbose
        self.system = SYSTEM[condition].replace("{table}", docs_table()) if condition == "docs" else SYSTEM[condition]
        self.tracer = _tracer() if trace else None
        self._client = None
        self.tool_schemas: list[dict] = []
        self.deployments: list[str] = []

    async def __aenter__(self):
        if self.condition == "tools":
            from mcp import Client, StdioServerParameters
            params = StdioServerParameters(command=sys.executable, args=["-m", "dclde_agent.server"],
                                           cwd=str(config.ROOT))
            self._client = Client(params)
            await self._client.__aenter__()
            listed = await self._client.list_tools()
            self.tool_schemas = [{"type": "function", "function": {"name": t.name, "description": t.description,
                                                                   "parameters": t.input_schema}}
                                 for t in listed.tools]
            table = json.loads((await self._client.call_tool("deployment_summary", {})).content[0].text)
            self.deployments = [row[0] for row in table["rows"]]  # for the evidence guardrail
        return self

    async def __aexit__(self, *exc):
        if self._client:
            await self._client.__aexit__(*exc)
        if self.tracer and _PROVIDER is not None:
            _PROVIDER.force_flush()

    def _span(self, name: str, kind: str, **attrs):
        if not self.tracer:
            return nullcontext()
        span = self.tracer.start_as_current_span(name)
        return _SpanWrapper(span, kind, attrs)

    def _bad_arguments(self, name: str, arguments) -> str | None:
        schema = next((t["function"]["parameters"] for t in self.tool_schemas if t["function"]["name"] == name), None)
        if schema is None:
            return f"unknown tool '{name}'; tools: {', '.join(t['function']['name'] for t in self.tool_schemas)}"
        if not isinstance(arguments, dict):
            return f"arguments of {name} must be a JSON object"
        valid = list(schema.get("properties", {}))
        unknown = sorted(set(arguments) - set(valid))
        if unknown:
            return f"unknown argument(s) {', '.join(unknown)} for {name}; valid arguments: {', '.join(valid)}"
        return None

    async def call_tool(self, name: str, arguments: dict) -> tuple[str, bool]:
        """Run one MCP tool; returns (full compact JSON text, is_error)."""
        with self._span(f"tool:{name}", "TOOL", **{"tool.name": name, "input.value": json.dumps(arguments)}) as s:
            problem = self._bad_arguments(name, arguments)
            if problem:
                text, is_error = json.dumps({"error": problem}), True
            else:
                try:
                    result = await self._client.call_tool(name, arguments)
                    text = result.content[0].text if result.content else "{}"
                    try:
                        text = json.dumps(json.loads(text), separators=(",", ":"), ensure_ascii=False)
                    except json.JSONDecodeError:
                        pass
                    is_error = bool(result.is_error) or text.startswith('{"error"')
                except Exception as e:  # tool crash -> the model sees the error and can recover
                    text, is_error = json.dumps({"error": f"{type(e).__name__}: {e}"}), True
            if s:
                s.set_attribute("output.value", text)
        return text, is_error

    def _chat(self, messages: list[dict], usage: dict, tools: bool = True):
        room = CONTEXT_SIZE - usage["last_prompt_tokens"] - 300 if usage["last_prompt_tokens"] else MAX_ANSWER_TOKENS
        resp = llm.chat(messages, tools=(self.tool_schemas or None) if tools else None,
                        max_tokens=max(256, min(MAX_ANSWER_TOKENS, room)))
        usage["prompt_tokens"] += resp.usage.prompt_tokens
        usage["completion_tokens"] += resp.usage.completion_tokens
        usage["max_prompt_tokens"] = max(usage["max_prompt_tokens"], resp.usage.prompt_tokens)
        usage["last_prompt_tokens"] = resp.usage.prompt_tokens
        return resp

    async def ask(self, question: str) -> dict:
        with self._span("agent", "AGENT", **{"input.value": question, "condition": self.condition}) as root:
            result = await self._ask(question)
            if root:
                root.set_attribute("output.value", result["answer"])
        return result

    async def _check(self, question: str, answer: str, calls: list[dict], tool_text: list[str]):
        """The guardrails. Returns (problems for the model, check_split result of the answer's split or None)."""
        problems, split_check = [], None
        used = [c for c in calls if not c.get("error") and not c.get("guardrail")]
        if not used:
            problems.append("you answered without calling any tool. Look up the facts with the tools first "
                            "(deployment_summary, class_counts, annotation_notes, check_split)")
        else:
            seen = " ".join(json.dumps(c["arguments"]).casefold() for c in used)
            missing = [n for n in mentioned(question, self.deployments) if n.casefold() not in seen]
            if missing:
                problems.append(f"the question names {', '.join(missing)}, but no successful tool call was made for "
                                f"{'it' if len(missing) == 1 else 'them'}. Look {'it' if len(missing) == 1 else 'them'}"
                                f" up (and if the question describes a plan, run check_split on exactly that plan)")
        split = split_from(answer)
        if split is not None:
            task = split.get("task") or next((c["arguments"].get("task") for c in reversed(used)
                                               if c["name"] == "check_split" and isinstance(c["arguments"], dict)
                                               and c["arguments"].get("task")), "detection")
            arguments = {k: split[k] for k in ("train", "test", "validation", "background_from")
                         if split.get(k) is not None}
            text, _ = await self.call_tool("check_split", {**arguments, "task": task})
            tool_text.append(text)
            try:
                split_check = json.loads(text)
            except json.JSONDecodeError:
                split_check = {"passed": False, "errors": [text]}
            split_check.setdefault("passed", False)
            calls.append({"name": "check_split", "arguments": {**split, "task": task}, "error": False,
                          "guardrail": True})
            if not split_check["passed"]:
                problems.append("check_split rejected the split in your answer: "
                                + "; ".join(split_check.get("errors") or [split_check.get("error", "invalid split")]))
        bad = ungrounded(answer, "\n".join(tool_text) + "\n" + question)
        if bad:
            problems.append("these numbers in your answer do not appear in any tool result: "
                            + ", ".join(f"{x:g}" for x in bad)
                            + ". Use only numbers returned by the tools (call a tool if you need one)")
        return problems, split_check

    async def _ask(self, question: str) -> dict:
        messages = [{"role": "system", "content": self.system}, {"role": "user", "content": question}]
        calls, feedback, tool_text = [], [], []
        usage = {"prompt_tokens": 0, "completion_tokens": 0, "max_prompt_tokens": 0, "last_prompt_tokens": 0}
        start, answer, stopped, split_check = time.time(), "", None, None

        for _ in range(MAX_STEPS):
            resp = self._chat(messages, usage)
            msg = resp.choices[0].message
            if msg.tool_calls:
                if resp.usage.prompt_tokens > CONTEXT_LIMIT:  # another tool round would overflow the context
                    stopped = "context"
                    break
                messages.append({"role": "assistant", "content": msg.content or "",
                                 "tool_calls": [tc.model_dump() for tc in msg.tool_calls]})
                for tc in msg.tool_calls:
                    try:
                        args = json.loads(tc.function.arguments or "{}")
                        text, is_error = await self.call_tool(tc.function.name, args)
                    except json.JSONDecodeError as e:
                        args, text, is_error = tc.function.arguments, json.dumps({"error": f"invalid JSON: {e}"}), True
                    calls.append({"name": tc.function.name, "arguments": args, "error": is_error})
                    tool_text.append(text)
                    if self.verbose:
                        print(f"  -> {tc.function.name}({json.dumps(args, ensure_ascii=False)})"
                              f"{'  [error]' if is_error else ''}", file=sys.stderr)
                    messages.append({"role": "tool", "tool_call_id": tc.id, "content": fit(text)})
                continue

            answer = llm.text_of(msg)
            messages.append({"role": "assistant", "content": answer})
            if self.condition != "tools":
                stopped = "answer"
                break
            problems, split_check = await self._check(question, answer, calls, tool_text)
            if not problems:
                stopped = "answer"
                break
            if len(feedback) >= MAX_RETRIES:
                stopped = "answer_unfixed"
                break
            feedback.append(problems)
            if self.verbose:
                print(f"  !! guardrail: {' | '.join(problems)}", file=sys.stderr)
            messages.append({"role": "user", "content": "Guardrail check failed: " + " | ".join(problems)
                             + ". Fix your answer and keep the requested answer format."})
        else:
            stopped = "max_steps"

        if stopped in ("max_steps", "context"):  # out of steps or context: one last answer without tools
            resp = self._chat(messages + [{"role": "user", "content": FINISH}], usage, tools=False)
            answer, stopped = llm.text_of(resp.choices[0].message), f"{stopped}_forced"
            if self.condition == "tools":
                _, split_check = await self._check(question, answer, calls, tool_text)

        usage.pop("last_prompt_tokens")
        return {"condition": self.condition, "question": question, "answer": answer, "stopped": stopped,
                "tool_calls": calls, "guardrail_feedback": feedback, "split_check": split_check,
                "ungrounded_numbers": ungrounded(answer, "\n".join(tool_text) + "\n" + question)
                if self.condition == "tools" else None,
                "seconds": round(time.time() - start, 1), **usage, "model": config.LLM_MODEL}


# --------------------------------------------------------------------------------------------- tracing
def _tracer():
    """Arize Phoenix tracing (OpenTelemetry). LLM calls are traced by the OpenAI instrumentor, tool calls and
    the agent run by manual spans. Start the UI first: python -m phoenix.server.main serve"""
    from openinference.instrumentation.openai import OpenAIInstrumentor
    from phoenix.otel import register
    global _PROVIDER
    if _PROVIDER is None:  # batch export: a missing Phoenix server never blocks the agent
        _PROVIDER = register(project_name="dclde-agent", endpoint=config.PHOENIX_ENDPOINT, batch=True, verbose=False)
        OpenAIInstrumentor().instrument(tracer_provider=_PROVIDER)
    return _PROVIDER.get_tracer("dclde_agent")


_PROVIDER = None


class _SpanWrapper:
    def __init__(self, span_cm, kind: str, attrs: dict):
        self.cm, self.kind, self.attrs = span_cm, kind, attrs

    def __enter__(self):
        self.span = self.cm.__enter__()
        self.span.set_attribute("openinference.span.kind", self.kind)
        for k, v in self.attrs.items():
            self.span.set_attribute(k, v)
        return self.span

    def __exit__(self, *exc):
        return self.cm.__exit__(*exc)


# --------------------------------------------------------------------------------------------- CLI
async def _cli(args) -> None:
    async with Agent(args.condition, trace=args.trace, verbose=not args.quiet) as agent:
        questions = [args.question] if args.question else None
        while True:
            q = questions.pop() if questions else input("\nquestion (empty = quit)> ").strip()
            if not q:
                return
            r = await agent.ask(q)
            print("\n" + r["answer"])
            if not args.quiet:
                print(f"\n[{len(r['tool_calls'])} tool calls, {r['seconds']} s, "
                      f"{r['prompt_tokens'] + r['completion_tokens']} tokens, stopped: {r['stopped']}"
                      + (f", split check: {'passed' if r['split_check']['passed'] else 'FAILED'}"
                         if r["split_check"] else "")
                      + (f", ungrounded numbers: {r['ungrounded_numbers']}" if r["ungrounded_numbers"] else "")
                      + "]", file=sys.stderr)
            if not questions and args.question:
                return


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("question", nargs="?")
    p.add_argument("--condition", default="tools", choices=list(SYSTEM))
    p.add_argument("--trace", action="store_true", help="send traces to Arize Phoenix")
    p.add_argument("-q", "--quiet", action="store_true")
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    asyncio.run(_cli(p.parse_args()))


if __name__ == "__main__":
    main()
