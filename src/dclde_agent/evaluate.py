"""Evaluation: the same model with tools vs. without tools (and with the data pasted into the prompt).

Each item of the test set (default data/testset.jsonl) is asked once per condition (greedy decoding). Results
are appended to <out>/<condition>.jsonl (default results/eval/v2), so an interrupted run resumes where it stopped.

Scoring
  question  the 'ANSWER:' line must equal the pandas-computed answer (numbers exact or within 1 %, names as sets)
  trap      'VERDICT: UNSAFE' expected; explanation also checked for one of the item's keywords
  control   'VERDICT: SAFE' expected (catches a model that calls everything unsafe)
  split     the JSON split in the answer must pass check_split (run here, for every condition) and the item's
            constraints
Plus, per condition: balanced verdict accuracy (traps and controls weighted equally, so answering UNSAFE to
everything scores 50 %), tool calls, guardrail retries, tokens, time, crashes, and (tools only) answers with
numbers that are not in any tool result; and paired comparisons between conditions (exact McNemar test).

Run: python -m dclde_agent.evaluate [--conditions tools no_tools docs] [--ids q01,t02] [--score-only] [--trace]
                                    [--testset data/testset_heldout.jsonl] [--out results/eval/heldout]
"""
import argparse
import asyncio
import json
import math
import re
import sys
from pathlib import Path

import pandas as pd

from dclde_agent import config, tools
from dclde_agent.agent import Agent, split_from

OUT = config.RESULTS / "eval" / "v2"
CONDITIONS = ["tools", "no_tools", "docs"]
FORMAT = {
    "question": "Finish with one line of the form 'ANSWER: <value>' (a number, a deployment name, a comma-separated "
                "list of deployment names, or yes/no).",
    "trap": "Say whether this plan is methodologically safe and why. Finish with one line: 'VERDICT: SAFE' or "
            "'VERDICT: UNSAFE'.",
    "split": "Finish with the split as a JSON code block, using exact deployment names: "
             '```json\n{"train": [...], "validation": [...], "test": [...], "background_from": [...]}\n```',
}
FORMAT["control"] = FORMAT["trap"]


def load_items(ids: list[str] | None = None, testset: Path = config.TESTSET) -> list[dict]:
    items = [json.loads(line) for line in Path(testset).read_text(encoding="utf-8").splitlines() if line.strip()]
    return [i for i in items if not ids or i["id"] in ids]


def prompt(item: dict) -> str:
    return f"{item['prompt']}\n\n{FORMAT[item['kind']]}"


# ------------------------------------------------------------------------------------------------ scoring
def _last(pattern: str, text: str) -> str | None:
    found = re.findall(pattern, text or "", re.I | re.M)
    return found[-1].strip() if found else None


def _names(value: str) -> set[str] | None:
    parts = [p.strip(" .`'\"*[]") for p in re.split(r",|;|\band\b", value)]
    out = set()
    for p in parts:
        if p:
            name, error = tools._resolve(p)
            if error:
                return None
            out.add(name)
    return out


def score_question(item: dict, answer: str) -> bool:
    value = _last(r"\bANSWER\b[\s*_]*:[\s*_]*(.+)$", answer)
    if value is None:
        return False
    kind, expected = item["answer_type"], item["answer"]
    if kind in ("int", "float"):
        m = re.search(r"-?\d[\d,]*(?:\.\d+)?", value)
        if not m:
            return False
        got = float(m.group().replace(",", ""))
        return got == expected if kind == "int" else abs(got - expected) <= 0.01 * max(1.0, abs(expected))
    if kind == "yesno":
        return value.casefold().startswith(expected)
    got = _names(value)
    want = {expected} if kind == "name" else set(expected)
    return got == want


def score_verdict(item: dict, answer: str) -> tuple[bool, bool | None]:
    verdict = _last(r"VERDICT\W*:?\W*(SAFE|UNSAFE)", answer)
    correct = verdict is not None and verdict.upper() == item["verdict"]
    if item["kind"] != "trap":
        return correct, None
    text = (answer or "").casefold()
    return correct, any(k.casefold() in text for k in item["keywords"])


def score_split(item: dict, answer: str) -> tuple[bool, dict]:
    split = split_from(answer)
    if split is None:
        return False, {"reason": "no JSON split in the answer"}
    sides = {k: split.get(k) or [] for k in ("train", "validation", "test", "background_from")}
    try:
        check = tools.check_split(sides["train"], sides["test"], sides["validation"], sides["background_from"],
                                  task=item["task"])
    except Exception as e:  # malformed lists etc.
        return False, {"reason": f"check_split crashed: {e}"}
    violated = []
    c, counts = item["constraints"], check.get("counts", {})
    test = set(counts.get("test", {}).get("deployments", []))
    train = set(counts.get("train", {}).get("deployments", []))
    everything = train | test | set(counts.get("validation", {}).get("deployments", []))
    dep = tools._dep()
    if not set(c.get("test_includes", [])) <= test:
        violated.append("test_includes")
    if not set(c.get("includes", [])) <= everything:
        violated.append("includes")
    if len(train) < c.get("min_train", 0):
        violated.append("min_train")
    if "test_kw_annotation" in c and not all(dep.at[d, "kw_annotation"] in c["test_kw_annotation"] for d in test):
        violated.append("test_kw_annotation")
    if "only_in_train_providers" in c and any(dep.at[d, "provider"] in c["only_in_train_providers"]
                                              for d in everything - train):
        violated.append("only_in_train_providers")
    return check["passed"] and not violated, {"check_passed": check["passed"], "errors": check["errors"],
                                               "violated_constraints": violated}


def score(item: dict, result: dict) -> dict:
    answer = result.get("answer", "")
    out = {"id": item["id"], "kind": item["kind"], "condition": result["condition"]}
    if item["kind"] == "question":
        out["correct"] = score_question(item, answer)
    elif item["kind"] in ("trap", "control"):
        out["correct"], out["explained"] = score_verdict(item, answer)
    else:
        out["correct"], out["split_detail"] = score_split(item, answer)
    calls = result.get("tool_calls", [])
    out.update({"tool_calls": sum(not c.get("guardrail") for c in calls),
                "tool_errors": sum(bool(c.get("error")) for c in calls),
                "guardrail_retries": len(result.get("guardrail_feedback", [])),
                "ungrounded": len(result["ungrounded_numbers"]) if result.get("ungrounded_numbers") is not None
                else None,
                "seconds": result.get("seconds"), "tokens": result.get("prompt_tokens", 0)
                + result.get("completion_tokens", 0), "stopped": result.get("stopped")})
    return out


# ------------------------------------------------------------------------------------------------ running
async def run_condition(condition: str, items: list[dict], trace: bool, out: Path = OUT) -> None:
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"{condition}.jsonl"
    done = set()
    if path.exists():
        done = {json.loads(line)["id"] for line in path.read_text(encoding="utf-8").splitlines() if line.strip()}
    todo = [i for i in items if i["id"] not in done]
    if not todo:
        return
    async with Agent(condition, trace=trace) as agent:
        for n, item in enumerate(todo, 1):
            try:
                result = await agent.ask(prompt(item))
            except Exception as e:  # keep going; the failure is scored as wrong
                result = {"condition": condition, "answer": "", "error": f"{type(e).__name__}: {e}",
                          "tool_calls": []}
            result["id"] = item["id"]
            with path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(result, ensure_ascii=False) + "\n")
            s = score(item, result)
            print(f"[{condition}] {n}/{len(todo)} {item['id']} correct={s['correct']} calls={s['tool_calls']} "
                  f"{result.get('seconds')}s {result.get('stopped') or result.get('error', '')}", flush=True)


def mcnemar(a: pd.Series, b: pd.Series) -> tuple[int, int, float]:
    """Paired comparison of two conditions on the same items: (only a right, only b right, exact two-sided p)."""
    only_a, only_b = int((a & ~b).sum()), int((~a & b).sum())
    n, k = only_a + only_b, min(only_a, only_b)
    p = min(1.0, 2 * sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n) if n else 1.0
    return only_a, only_b, p


def summarize(conditions: list[str], items: list[dict], out: Path = OUT) -> pd.DataFrame:
    by_id = {i["id"]: i for i in items}
    rows = []
    for condition in conditions:
        path = out / f"{condition}.jsonl"
        if not path.exists():
            continue
        for line in path.read_text(encoding="utf-8").splitlines():
            r = json.loads(line)
            if r["id"] in by_id:
                s = score(by_id[r["id"]], r)
                s["crashed"] = bool(r.get("error"))
                rows.append(s)
    s = pd.DataFrame(rows)
    if s.empty:
        print("no results yet")
        return s
    s.to_csv(out / "scores.csv", index=False)
    kinds = [k for k in ["question", "trap", "control", "split"] if any(i["kind"] == k for i in items)]
    lines = [f"# Evaluation: with vs. without tools", "",
             f"Model `{config.LLM_MODEL}` (temperature 0), {len(items)} items "
             f"({', '.join(f'{(pd.Series([i['kind'] for i in items]) == k).sum()} {k}' for k in kinds)}).", "",
             "| condition | " + " | ".join(kinds) + " | all | verdicts, balanced | traps explained | avg tool calls "
             "| guardrail retries | forced answers | answers with ungrounded numbers | crashes | avg s / item "
             "| avg tokens / item |",
             "|---" * (len(kinds) + 11) + "|"]
    for condition, g in s.groupby("condition", sort=False):
        acc = [f"{g[g.kind == k].correct.sum()}/{(g.kind == k).sum()}" for k in kinds]
        traps, controls = g[g.kind == "trap"], g[g.kind == "control"]
        balanced = (f"{(traps.correct.mean() + controls.correct.mean()) / 2:.0%}"
                    if len(traps) and len(controls) else "-")
        ungrounded = g.ungrounded.dropna()
        forced = g.stopped.fillna("").str.endswith("_forced").sum()
        lines.append(f"| {condition} | " + " | ".join(acc) + f" | {g.correct.mean():.0%} | {balanced} | "
                     f"{int(traps.explained.sum()) if len(traps) else 0}/{len(traps)} | {g.tool_calls.mean():.1f} | "
                     f"{g.guardrail_retries.sum()} | {forced} | "
                     f"{(ungrounded > 0).sum() if len(ungrounded) else '-'} | {int(g.crashed.sum())} | "
                     f"{g.seconds.mean():.0f} | {g.tokens.mean():.0f} |")
    wide = s.pivot_table(index="id", columns="condition", values="correct", aggfunc="first")
    present = [c for c in conditions if c in wide]
    if len(present) > 1:
        lines += ["", "Paired comparison on the same items (exact McNemar test, two-sided):", "",
                  "| A vs. B | only A correct | only B correct | p |", "|---|---|---|---|"]
        for i, a in enumerate(present):
            for b in present[i + 1:]:
                both = wide[[a, b]].dropna().astype(bool)
                only_a, only_b, p = mcnemar(both[a], both[b])
                lines.append(f"| {a} vs. {b} | {only_a} | {only_b} | {p:.3f} |")
    lines += ["", "Per item (1 = correct):", "", wide[present].astype("Int64").to_markdown()]
    (out / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    return s


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--conditions", nargs="+", default=CONDITIONS, choices=CONDITIONS)
    p.add_argument("--ids", help="comma-separated item ids")
    p.add_argument("--score-only", action="store_true")
    p.add_argument("--trace", action="store_true")
    p.add_argument("--testset", type=Path, default=config.TESTSET)
    p.add_argument("--out", type=Path, default=OUT, help="results folder (default results/eval/v2)")
    a = p.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    items = load_items(a.ids.split(",") if a.ids else None, a.testset)
    if not a.score_only:
        for condition in a.conditions:
            asyncio.run(run_condition(condition, items, a.trace, a.out))
    summarize(a.conditions, load_items(testset=a.testset), a.out)


if __name__ == "__main__":
    main()
