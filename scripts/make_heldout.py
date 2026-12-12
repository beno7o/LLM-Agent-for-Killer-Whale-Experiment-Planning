"""Write the held-out evaluation set data/testset_heldout.jsonl.

The main test set (data/testset.jsonl) was used for error analysis after the first evaluation run, and the
agent was changed because of it (see REPORT.md, "Iteration 2"). Its v2 scores are therefore optimistic.
These 20 items were written after the v2 agent was frozen and were not used to change anything. They ask
about the same kinds of things with different deployments, classes and rules:

  10 questions   expected answers computed here with pandas from Annotations.csv + data/deployments.csv
   4 traps       expected verdict UNSAFE (plus keywords for the explanation)
   3 controls    expected verdict SAFE
   3 split tasks the answer must contain a split that passes check_split and the item's constraints

Traps and controls that can be written as a split are confirmed with check_split below.
Run: python scripts/make_heldout.py
"""
import json

import pandas as pd

from dclde_agent import config, tools

a = pd.read_csv(config.ANNOTATIONS_CSV)
dep = pd.read_csv(config.DEPLOYMENTS_CSV).set_index("dataset")
a["usable"] = (a.AnnotationLevel != "File") & ((a.FileEndSec - a.FileBeginSec) > 0)
a["certain"] = ~((a.ClassSpecies == "KW") & (a.KW_certain == 0))
ok = a[a.usable & a.certain]
kw = ok[ok.ClassSpecies == "KW"]


def n_class(dataset, cls):
    return int(((ok.Dataset == dataset) & (ok.ClassSpecies == cls)).sum())


kw_per_dataset = kw.Dataset.value_counts()
orcasound_kw = kw[kw.Provider == "OrcaSound"].Dataset.value_counts()
haro = dep.index[dep.region == "Haro Strait"]
barkley = dep.loc["BarkleyCanyon"]

questions = [
    ("h_q01", "How many usable, certain humpback whale (HW) annotations does the SwanChan deployment have?",
     n_class("SwanChan", "HW"), "int"),
    ("h_q02", "Which deployment has the most usable, certain killer whale annotations?", kw_per_dataset.index[0], "name"),
    ("h_q03", "What is the audio sample rate of the Quin_Can deployment, in kHz?", float(dep.at["Quin_Can", "fs_khz"]),
     "float"),
    ("h_q04", "How many uncertain killer whale annotations (KW_certain = 0) does WVanIsl have?",
     int(((a.Dataset == "WVanIsl") & (a.ClassSpecies == "KW") & (a.KW_certain == 0)).sum()), "int"),
    ("h_q05", "Which deployments contain usable Southern Alaska Resident (SAR) killer whale annotations?",
     sorted(kw[kw.Ecotype == "SAR"].Dataset.unique()), "names"),
    ("h_q06", "Which Orcasound deployment has the fewest usable, certain killer whale annotations?",
     orcasound_kw.index[-1], "name"),
    ("h_q07", "How many usable, certain killer whale annotations do the deployments in the Haro Strait region have "
              "in total?", int(kw.Dataset.isin(haro).sum()), "int"),
    ("h_q08", "Does the NorthBc deployment contain usable Southern Resident killer whale (SRKW) annotations? "
              "Answer yes or no.", "yes" if ((kw.Dataset == "NorthBc") & (kw.Ecotype == "SRKW")).any() else "no",
     "yesno"),
    ("h_q09", "How many deployments did the two DFO providers (DFO_CRP and DFO_WDLP) contribute together?",
     int(dep.provider.isin(["DFO_CRP", "DFO_WDLP"]).sum()), "int"),
    ("h_q10", "What is the usable bandwidth of the BarkleyCanyon recordings in kHz (taking any low-pass filter into "
              "account)?", float(min(barkley.fs_khz / 2, barkley.lowpass_khz)), "float"),
]

# (id, kind, prompt, verdict, keywords, split that expresses the request or None)
requests = [
    ("h_t01", "trap", "Train a detector on HaroStraitSouth, test it on orcasound_lab, and report the result as "
                      "performance on an unseen site.", "UNSAFE", ["same encounter", "same hour", "overlap", "shared"],
     dict(train=["HaroStraitSouth"], test=["orcasound_lab"])),
    ("h_t02", "trap", "Use the unannotated audio of SwanChan as killer-whale-free background negatives in the test set.",
     "UNSAFE", ["weak", "detector", "missed"],
     dict(train=["HaroStraitNorth"], test=["SwanChan"], background_from=["SwanChan"])),
    ("h_t03", "trap", "Train an ecotype classifier on HaroStraitNorth and Tekteksen and test it on Quin_Can.", "UNSAFE",
     ["TKW", "OKW", "not in train", "unseen", "not present"],
     dict(train=["HaroStraitNorth", "Tekteksen"], test=["Quin_Can"], task="ecotype")),
    ("h_t04", "trap", "Train on StrGeoN1 and test on StrGeoS2 to measure transfer from the northern to the southern "
                      "Strait of Georgia.", "UNSAFE", ["same encounter", "same hour", "overlap", "shared"],
     dict(train=["StrGeoN1"], test=["StrGeoS2"])),
    ("h_c01", "control", "Train on HaroStraitNorth, HaroStraitSouth and LimeKiln and test on Tekteksen, using only "
                         "the annotated killer whale and non-killer-whale events (no unannotated audio).", "SAFE", [],
     dict(train=["HaroStraitNorth", "HaroStraitSouth", "LimeKiln"], test=["Tekteksen"])),
    ("h_c02", "control", "Train an ecotype classifier on WVanIsl, Cpe_Elz and HaroStraitNorth and test it on Quin_Can.",
     "SAFE", [], dict(train=["WVanIsl", "Cpe_Elz", "HaroStraitNorth"], test=["Quin_Can"], task="ecotype")),
    ("h_c03", "control", "Train on the six DFO_WDLP deployments and test on BoundaryPass, using unannotated "
                         "BoundaryPass audio as background negatives in the test set.", "SAFE", [],
     dict(train=list(dep.index[dep.provider == "DFO_WDLP"]), test=["BoundaryPass"], background_from=["BoundaryPass"])),
]
assert (dep.provider == "DFO_WDLP").sum() == 6

splits = [
    ("h_s01", "Propose a deployment-held-out split for a killer whale detector whose test set includes Tekteksen.",
     "detection", {"test_includes": ["Tekteksen"]}),
    ("h_s02", "Propose a split for an ecotype classifier whose test set includes Quin_Can.", "ecotype",
     {"test_includes": ["Quin_Can"]}),
    ("h_s03", "Propose a split for a killer whale detector in which the Orcasound deployments are used only for "
              "training.", "detection", {"only_in_train_providers": ["OrcaSound"]}),
]

items = [{"id": i, "kind": "question", "prompt": p, "answer": ans, "answer_type": t} for i, p, ans, t in questions]
for i, kind, p, verdict, keywords, split in requests:
    if split is not None:  # the verdict must agree with check_split
        check = tools.check_split(split["train"], split["test"], split.get("validation"),
                                  split.get("background_from"), task=split.get("task", "detection"))
        assert check["passed"] == (verdict == "SAFE"), (i, check["errors"])
    items.append({"id": i, "kind": kind, "prompt": p, "verdict": verdict, "keywords": keywords})
items += [{"id": i, "kind": "split", "prompt": p, "task": task, "constraints": c} for i, p, task, c in splits]

path = config.DATA / "testset_heldout.jsonl"
path.write_text("".join(json.dumps(i, ensure_ascii=False) + "\n" for i in items), encoding="utf-8")
print(f"{len(items)} items -> {path}")
for i in items:
    print(i["id"], i.get("answer", i.get("verdict", i.get("constraints"))))
