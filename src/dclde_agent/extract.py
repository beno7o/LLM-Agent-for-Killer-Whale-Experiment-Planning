"""Part 1: the LLM reads the dataset paper and fills in the deployment table; then it is scored.

For every row of Table 1 the model gets the provider's Methods section, the Technical Validation section and
the row itself, and returns one JSON object (schema-constrained decoding). Table fields are copied from the
row; text fields (annotation completeness etc.) have to be read from the prose.

Two prompt variants (same model, same inputs, schema-constrained decoding in both):
  direct    the model fills in the labels directly;
  evidence  for every text field the model first copies the sentence(s) that decide it (<field>_evidence) and
            then gives the label; the JSON is generated in schema order, so the quote comes before the label.

Scoring compares each field with the hand-verified table (data/deployments.csv). For table fields a
mismatch where the model copied the paper's own (wrong) value is counted separately as a paper error.
Outputs: results/extraction/<variant>/ (raw.jsonl, deployments_extracted.csv, field_results.csv, scores.md).

Run: python -m dclde_agent.extract [--variant direct|evidence]            (extract, then score)
     python -m dclde_agent.extract [--variant ...] --score                (score an existing extraction)
"""
import argparse
import copy
import json
import sys
import time

import pandas as pd

from dclde_agent import config, llm, paper

TABLE_FIELDS = ["dataset", "location", "lat", "lon", "depth_m", "fs_khz", "recorder", "first_annotation",
                "last_annotation", "total_annotations", "preprocessing", "annotation_level"]
TEXT_FIELDS = ["kw_annotation", "other_annotation", "uncertain_kw", "detector_preselected", "lowpass_khz"]
OUT_DIR = config.RESULTS / "extraction"
VARIANTS = ("direct", "evidence")

SCHEMA = {
    "type": "object",
    "properties": {
        "dataset": {"type": "string"}, "location": {"type": "string"},
        "lat": {"type": ["number", "null"]}, "lon": {"type": ["number", "null"]},
        "depth_m": {"type": "string"}, "fs_khz": {"type": "number"}, "recorder": {"type": "string"},
        "first_annotation": {"type": "string"}, "last_annotation": {"type": "string"},
        "total_annotations": {"type": "integer"}, "preprocessing": {"type": "string"},
        "annotation_level": {"type": "string"},
        "kw_annotation": {"type": "string", "enum": ["complete", "pulsed_calls_only", "weak"]},
        "other_annotation": {"type": "string", "enum": ["weak", "file_level", "none"]},
        "uncertain_kw": {"type": "string", "enum": ["flagged", "excluded", "not_stated"]},
        "detector_preselected": {"type": "boolean"},
        "lowpass_khz": {"type": ["number", "null"]},
        "notes": {"type": "string"},
    },
    "required": TABLE_FIELDS + TEXT_FIELDS + ["notes"],
    "additionalProperties": False,
}

SYSTEM = """You extract deployment metadata from a scientific data paper about killer whale (KW) recordings.
Use only the text and the table row you are given. Answer with one JSON object.

Copy these fields from the Table 1 row exactly as printed (numbers as numbers, NA as null):
dataset, location, lat, lon, depth_m (as text, e.g. "42" or "8-10"), fs_khz, recorder, first_annotation,
last_annotation, total_annotations, preprocessing, annotation_level.

Read the provider text (and the Technical Validation section) for these fields:
- kw_annotation: how completely killer whale calls were annotated in the provided audio files. The paper calls
  annotations strong when all calls are annotated and weak when some calls are likely not annotated.
  "complete" = KW pulsed calls AND whistles are strongly / fully / completely annotated.
  "pulsed_calls_only" = KW pulsed calls are strong, but whistles or other KW call types are weak or not covered.
  "weak" = KW labels are weak, e.g. only the output of an automatic detector was reviewed, so calls the detector
  missed have no label. Echolocation clicks do not count.
- other_annotation: labels for other classes (humpback whale, other biological, abiotic sounds).
  "weak" = annotated incompletely or opportunistically; "file_level" = labels for whole files without start/end
  times; "none" = no other classes annotated.
- uncertain_kw: "flagged" if uncertain KW calls are included and marked as uncertain; "excluded" if the text says
  no uncertain calls were included; "not_stated" otherwise.
- detector_preselected: true if an automatic detector or classifier chose which recordings or periods the analysts
  annotated (or the analysts only reviewed detector output); false otherwise.
- lowpass_khz: the frequency in kHz above which the provided audio is low-pass / anti-alias filtered or
  attenuated, if the text states one; otherwise null.
- notes: one short sentence on conflicts between the text and Table 1 for this deployment or other caveats for
  machine learning use; "" if there are none.
If the text says something that applies only to some of the provider's deployments (e.g. moored vs. field
recordings), use what applies to this row."""

# evidence variant: a quote field before every text field (property order = generation order)
SCHEMA_EVIDENCE = copy.deepcopy(SCHEMA)
SCHEMA_EVIDENCE["properties"] = {}
for _k, _v in SCHEMA["properties"].items():
    if _k in TEXT_FIELDS:
        SCHEMA_EVIDENCE["properties"][f"{_k}_evidence"] = {"type": "string"}
    SCHEMA_EVIDENCE["properties"][_k] = _v
SCHEMA_EVIDENCE["required"] = list(SCHEMA_EVIDENCE["properties"])
SYSTEM_EVIDENCE = SYSTEM + """

Before each of these text fields, fill in <field>_evidence: copy the sentence(s) from the text that decide the
field, word for word and short (or "not stated" if the text says nothing about it). Then choose the label that
this evidence supports."""


def prompt_for(row: pd.Series) -> str:
    tv = paper.context()["Technical Validation"]
    fields = "\n".join(f"{k}: {v if v != '' else '(blank)'}" for k, v in row.items())
    return f"{paper.section_text(row['Provider'])}\n\n## Technical Validation (applies to all providers)\n{tv}\n\n## Table 1 row\n{fields}"


def extract(variant: str = "direct") -> pd.DataFrame:
    out_dir = OUT_DIR / variant
    out_dir.mkdir(parents=True, exist_ok=True)
    system, schema = (SYSTEM_EVIDENCE, SCHEMA_EVIDENCE) if variant == "evidence" else (SYSTEM, SCHEMA)
    t1 = paper.table1()
    rows = []
    with (out_dir / "raw.jsonl").open("w", encoding="utf-8") as raw:
        for i, row in t1.iterrows():
            messages = [{"role": "system", "content": system}, {"role": "user", "content": prompt_for(row)}]
            start = time.time()
            resp = llm.chat(messages, json_schema=schema, max_tokens=2000)
            seconds = round(time.time() - start, 1)
            text = llm.text_of(resp.choices[0].message)
            try:
                out, error = llm.parse_json(text), ""
            except json.JSONDecodeError as e:
                out, error = {}, f"invalid JSON: {e}"
            raw.write(json.dumps({"row": i, "variant": variant, "model": config.LLM_MODEL, "seconds": seconds,
                                  "prompt_tokens": resp.usage.prompt_tokens,
                                  "completion_tokens": resp.usage.completion_tokens, "response": text,
                                  "error": error}, ensure_ascii=False) + "\n")
            rows.append({"row": i, "provider": paper.TABLE_TO_CSV[row["Provider"]], **out})
            print(f"row {i:2d} {row['Dataset Name']:<16} {seconds:5.1f}s  prompt {resp.usage.prompt_tokens} tok"
                  f"{'  ' + error if error else ''}")
    df = pd.DataFrame(rows)
    df.to_csv(out_dir / "deployments_extracted.csv", index=False)
    return df


def _norm(value):
    """Comparable form: numbers as floats, text case-folded without spaces/dashes differences, NA -> None."""
    if value is None or (isinstance(value, float) and pd.isna(value)) or str(value).strip() in ("", "NA", "nan", "None"):
        return None
    if isinstance(value, bool) or str(value) in ("True", "False", "true", "false"):
        return str(value).lower() == "true"
    try:
        return round(float(str(value).replace("−", "-")), 4)
    except ValueError:
        return " ".join(str(value).replace("–", "-").replace(" - ", "-").casefold().split())


def score(variant: str = "direct") -> pd.DataFrame:
    out_dir = OUT_DIR / variant
    ext = pd.read_csv(out_dir / "deployments_extracted.csv", dtype=str, keep_default_na=False)
    ref = pd.read_csv(config.DEPLOYMENTS_CSV, dtype=str, keep_default_na=False)
    t1 = paper.table1()
    printed = dict(zip(["dataset", "location", "lat", "lon", "depth_m", "fs_khz", "recorder", "first_annotation",
                        "last_annotation", "total_annotations", "preprocessing", "annotation_level"],
                       ["Dataset Name", "Location", "Lat.", "Lon.", "Depth (m)", "Fs (khz)", "Recording System",
                        "First Annotation", "Last Annotation", "Total Annotations", "Pre-Processing", "Annotation Level"]))
    records = []
    for _, e in ext.iterrows():
        i = int(e["row"])
        r = ref.iloc[i]  # deployments.csv keeps Table 1 row order
        for field in TABLE_FIELDS + TEXT_FIELDS:
            got, want = _norm(e.get(field)), _norm(r[field])
            paper_value = _norm(t1.iloc[i][printed[field]]) if field in printed else None
            if got == want:
                outcome = "correct"
            elif field in printed and got == paper_value and paper_value != want:
                outcome = "paper_error_copied"
            else:
                outcome = "wrong"
            records.append({"row": i, "dataset": r["dataset"], "provider": r["provider"], "field": field,
                            "group": "table" if field in TABLE_FIELDS else "text", "extracted": e.get(field),
                            "verified": r[field], "outcome": outcome})
    s = pd.DataFrame(records)
    s.to_csv(out_dir / "field_results.csv", index=False)

    by_field = (s.assign(correct=s.outcome.eq("correct"), copied=s.outcome.eq("paper_error_copied"))
                .groupby(["group", "field"], sort=False)[["correct", "copied"]].agg(["sum", "count"]))
    lines = [f"# Part 1: LLM extraction of the deployment table ({variant} prompt)", "",
             f"Model: `{config.LLM_MODEL}`, {len(ext)} Table 1 rows, reference: `data/deployments.csv` (hand-verified).", "",
             "| group | field | correct | paper error copied | wrong |", "|---|---|---|---|---|"]
    for (group, field), row in by_field.iterrows():
        n = row[("correct", "count")]
        c, p = row[("correct", "sum")], row[("copied", "sum")]
        lines.append(f"| {group} | {field} | {c}/{n} | {p} | {n - c - p} |")
    for group in ("table", "text"):
        g = s[s.group == group]
        acc = g.outcome.eq("correct").mean()
        acc_llm = g.outcome.isin(["correct", "paper_error_copied"]).mean()
        lines.append(f"\n**{group} fields:** {acc:.1%} match the verified table; {acc_llm:.1%} match what the paper prints.")
    wrong = s[s.outcome == "wrong"]
    lines += ["", "## Wrong fields", "", "| dataset | field | extracted | verified |", "|---|---|---|---|"]
    lines += [f"| {w.dataset} | {w.field} | {w.extracted} | {w.verified} |" for w in wrong.itertuples()]
    raw = pd.read_json(out_dir / "raw.jsonl", lines=True)
    lines += ["", f"Time: {raw.seconds.sum():.0f} s total, {raw.seconds.mean():.1f} s per row; "
                  f"{raw.prompt_tokens.mean():.0f} prompt tokens per row; JSON errors: {(raw.error != '').sum()}."]
    (out_dir / "scores.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    return s


def main() -> None:
    p = argparse.ArgumentParser(description="Part 1: extract the deployment table from the paper and score it")
    p.add_argument("--variant", choices=VARIANTS, default="direct")
    p.add_argument("--score", action="store_true", help="only score an existing extraction")
    a = p.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if not a.score:
        extract(a.variant)
    score(a.variant)


if __name__ == "__main__":
    main()
