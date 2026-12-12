"""Final comparison with the Önlab project (run once, after everything else in this repo is done).

The Önlab ("independent lab") project built its deployment table, annotation rules and subset by hand.
This homework re-did that work independently (LLM extraction + hand verification + tools). Here the two are
compared; nothing in this repo was changed afterwards because of this comparison.

Reads (read-only): <ONLAB_REPO>/src/DCLDE/deployments.csv and rules.py (constants parsed with `ast`, not imported).
Writes: results/onlab_comparison.md

Run: python scripts/compare_onlab.py        (ONLAB_REPO defaults to ../../Önlab/onlab-cetacean)
"""
import ast
import os
from pathlib import Path

import pandas as pd

from dclde_agent import config, tools

ONLAB = Path(os.environ.get("ONLAB_REPO", config.ROOT.parents[1] / "Önlab" / "onlab-cetacean"))
OUT = config.RESULTS / "onlab_comparison.md"
FIELDS = ["provider", "location", "lat", "lon", "depth_m", "fs_khz", "recorder"]


def constants(path: Path) -> dict:
    """Module-level literal assignments of a Python file, without executing it."""
    out = {}
    for node in ast.parse(path.read_text(encoding="utf-8")).body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            try:
                out[node.targets[0].id] = ast.literal_eval(node.value)
            except ValueError:
                pass
    return out


def same(a, b) -> bool:
    if pd.isna(a) and pd.isna(b):
        return True
    try:
        return abs(float(a) - float(b)) < 1e-6
    except (TypeError, ValueError):
        return " ".join(str(a).casefold().split()) == " ".join(str(b).casefold().split())


def main() -> None:
    onlab = pd.read_csv(ONLAB / "src" / "DCLDE" / "deployments.csv").set_index("dataset")
    rules = constants(ONLAB / "src" / "DCLDE" / "rules.py")
    ours = pd.read_csv(config.DEPLOYMENTS_CSV).set_index("dataset")
    lines = ["# Comparison with the Önlab project", "",
             "Run once at the end. The homework table, tools and evaluation were finished before this comparison "
             "and were not changed because of it.", ""]

    # 1. deployment table
    common = sorted(set(ours.index) & set(onlab.index), key=str.casefold)
    lines += ["## 1. Deployment table", "",
              f"Deployments: homework {len(ours)}, Önlab {len(onlab)}, in both {len(common)}."]
    only = sorted(set(ours.index) ^ set(onlab.index))
    if only:
        lines.append(f"In only one table: {', '.join(only)}.")
    diffs = []
    for field in FIELDS:
        if field not in onlab.columns:
            continue
        for d in common:
            if not same(ours.at[d, field], onlab.at[d, field]):
                diffs.append((d, field, ours.at[d, field], onlab.at[d, field]))
    agree = len(common) * sum(f in onlab.columns for f in FIELDS) - len(diffs)
    lines += [f"Field agreement on {', '.join(f for f in FIELDS if f in onlab.columns)}: "
              f"{agree}/{agree + len(diffs)}.", "", "| dataset | field | homework | Önlab |", "|---|---|---|---|"]
    lines += [f"| {d} | {f} | {a} | {b} |" for d, f, a, b in diffs]

    # 2. completeness / background rule
    onlab_bg = set(onlab.index[onlab.kw_labels.astype(str).str.startswith("complete")])
    lines += ["", "## 2. Which deployments may provide unannotated background as negatives", "",
              "Önlab rule: `kw_labels` starts with 'complete'. Homework: `kw_annotation` = complete (yes), "
              "pulsed_calls_only (with caution, warning in check_split), weak (no, error in check_split).", "",
              "| dataset | homework kw_annotation | Önlab kw_labels | agree? |", "|---|---|---|---|"]
    n_agree = 0
    for d in common:
        mine = ours.at[d, "kw_annotation"]
        theirs = onlab.at[d, "kw_labels"]
        ok = (d in onlab_bg) == (mine != "weak")
        n_agree += ok
        lines.append(f"| {d} | {mine} | {theirs} | {'yes' if ok else '**no**'} |")
    lines.append(f"\nAgreement on allowed (complete or with caution) vs. not allowed: {n_agree}/{len(common)}.")

    # 3. leakage groups
    pairs = []
    for i, a in enumerate(ours.index):
        for b in ours.index[i + 1:]:
            if ours.at[a, "region"] == ours.at[b, "region"] and tools._shared_hours(a, b):
                pairs.append((a, b, tools._shared_hours(a, b)))
    same_group = rules.get("SAME_GROUP", {})
    lines += ["", "## 3. Deployments that recorded the same encounters", "",
              f"Önlab `SAME_GROUP` (kept on one side by hand): {same_group}.",
              "Homework check_split (shared killer whale hours within one region, computed from the annotations):", ""]
    lines += [f"- {a} / {b}: {n} shared hours" for a, b, n in pairs]

    # 4. Önlab subset under check_split
    subset = rules.get("PROPOSED_SUBSET", []) + rules.get("ADDED", [])
    lines += ["", "## 4. The Önlab subset under the homework split checker", "",
              f"Önlab subset: {', '.join(subset)}. Each deployment held out as test in turn, the rest train, "
              "background only where the homework table allows it:", "",
              "| test | passed | errors | warnings |", "|---|---|---|---|"]
    for test in subset:
        if test not in ours.index:
            continue
        train = [d for d in subset if d != test]
        bg = [test] if ours.at[test, "kw_annotation"] != "weak" else []
        r = tools.check_split(train, [test], background_from=bg)
        lines.append(f"| {test} | {r['passed']} | {'; '.join(r['errors']) or '-'} | "
                     f"{len(r['warnings'])} |")

    # 5. annotation rules
    lines += ["", "## 5. Annotation rules", "",
              "Both drop file-level labels, zero-length annotations and uncertain killer whale labels "
              "(KW_certain = 0). Önlab also drops annotations with LowFreqHz >= 16 kHz because its models see "
              f"{rules.get('SAMPLE_RATE', '?')} Hz audio; the homework tools count them (they are not model-specific)."]
    a = tools._ann()
    with __import__("sqlite3").connect(config.DB_PATH) as con:
        high = pd.read_sql("select count(*) n from annotations where low_hz >= 16000", con).n[0]
    lines.append(f"Annotations with LowFreqHz >= 16 kHz: {high} of {len(a)}.")
    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
