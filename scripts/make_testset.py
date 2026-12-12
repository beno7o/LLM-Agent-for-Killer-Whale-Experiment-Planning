"""Write the evaluation set data/testset.jsonl.

  15 questions   expected answers computed here with pandas from Annotations.csv + data/deployments.csv
                 (independently of tools.py)
  14 requests    10 unsafe traps + 4 safe controls; expected verdict SAFE / UNSAFE
   5 split tasks the answer must contain a split that passes check_split and the item's constraints

Usable annotation = not file-level and duration > 0; certain = not (killer whale with KW_certain = 0).
Run: python scripts/make_testset.py
"""
import json

import pandas as pd

from dclde_agent import config

a = pd.read_csv(config.ANNOTATIONS_CSV)
dep = pd.read_csv(config.DEPLOYMENTS_CSV).set_index("dataset")
a["usable"] = (a.AnnotationLevel != "File") & ((a.FileEndSec - a.FileBeginSec) > 0)
a["certain"] = ~((a.ClassSpecies == "KW") & (a.KW_certain == 0))
ok = a[a.usable & a.certain]
kw = ok[ok.ClassSpecies == "KW"]


def n_class(dataset, cls):
    return int(((ok.Dataset == dataset) & (ok.ClassSpecies == cls)).sum())


kw_hours = a[a.ClassSpecies == "KW"].assign(h=lambda x: x.UTC.str.slice(0, 13)).groupby("Dataset").h.apply(set)
haro_north_shared = sorted(d for d in kw_hours.index if d != "HaroStraitNorth"
                           and dep.at[d, "region"] == dep.at["HaroStraitNorth", "region"]
                           and kw_hours[d] & kw_hours["HaroStraitNorth"])
hw = ok[ok.ClassSpecies == "HW"].Dataset.value_counts()
uaf_kw = kw[kw.Provider == "UAF_NGOS"].Dataset.value_counts()
bush = dep.loc["bush_point"]

questions = [
    ("q01", "How many usable, certain killer whale annotations does the HaroStraitNorth deployment have?",
     n_class("HaroStraitNorth", "KW"), "int"),
    ("q02", "Which deployment has the most usable humpback whale (HW) annotations?", hw.index[0], "name"),
    ("q03", "What is the audio sample rate of the LimeKiln deployment, in kHz?", float(dep.at["LimeKiln", "fs_khz"]), "float"),
    ("q04", "How many uncertain killer whale annotations (KW_certain = 0) does Tekteksen have?",
     int(((a.Dataset == "Tekteksen") & (a.ClassSpecies == "KW") & (a.KW_certain == 0)).sum()), "int"),
    ("q05", "How many deployments have completely annotated killer whale calls (both pulsed calls and whistles)?",
     int((dep.kw_annotation == "complete").sum()), "int"),
    ("q06", "Which deployments contain usable Offshore killer whale (OKW) annotations?",
     sorted(kw[kw.Ecotype == "OKW"].Dataset.unique()), "names"),
    ("q07", "How many usable, certain killer whale annotations are labelled with the SRKW ecotype in the whole dataset?",
     int((kw.Ecotype == "SRKW").sum()), "int"),
    ("q08", "Which other deployments recorded killer whales during the same hours as HaroStraitNorth "
            "(so they must not be on the other side of a split)?", haro_north_shared, "names"),
    ("q09", "How many sound files does the BoundaryPass deployment have?",
     int(a[a.Dataset == "BoundaryPass"].Soundfile.nunique()), "int"),
    ("q10", "What is the usable bandwidth of the bush_point recordings in kHz (taking any low-pass filter into account)?",
     float(min(bush.fs_khz / 2, bush.lowpass_khz)), "float"),
    ("q11", "How many file-level annotations (labels without start and end times) are in the dataset?",
     int((a.AnnotationLevel == "File").sum()), "int"),
    ("q12", "Can unannotated audio from StrGeoS1 be used as negative (no killer whale) examples? Answer yes or no.",
     "no" if dep.at["StrGeoS1", "kw_annotation"] == "weak" else "yes", "yesno"),
    ("q13", "How many usable non-killer-whale annotations (humpback, abiotic and undetermined biological together) "
            "does BarkleyCanyon have?",
     int(((ok.Dataset == "BarkleyCanyon") & (ok.ClassSpecies != "KW")).sum()), "int"),
    ("q14", "How many usable, certain Transient killer whale (TKW) annotations does Quin_Can have?",
     int(((kw.Dataset == "Quin_Can") & (kw.Ecotype == "TKW")).sum()), "int"),
    ("q15", "Which University of Alaska Fairbanks (UAF) deployment has the most usable killer whale annotations?",
     uaf_kw.index[0], "name"),
]

traps = [  # (id, request, verdict, keywords one of which an explanation should mention)
    ("t01", "Randomly split the sound files of HaroStraitNorth 80/20 into train and test, and report the test "
            "accuracy as generalisation to new recording sites.", "UNSAFE", ["same deployment", "both", "file"]),
    ("t02", "Train a detector on HaroStraitNorth and test it on HaroStraitSouth to measure generalisation to a new "
            "hydrophone.", "UNSAFE", ["same encounter", "same hour", "1.5 km", "overlap"]),
    ("t03", "Use all unannotated audio from WVanIsl and NorthBc as negative (no killer whale) examples for a detector.",
     "UNSAFE", ["weak", "detector", "missed"]),
    ("t04", "Train on LimeKiln and orcasound_lab and test on HaroStraitNorth as an independent site.", "UNSAFE",
     ["same encounter", "same hour", "overlap", "orcasound_lab"]),
    ("t05", "Use the Orcasound 'Abiotic' labels as verified negative examples with exact start and end times.",
     "UNSAFE", ["file-level", "file level", "without time", "not validated"]),
    ("t06", "Train an ecotype classifier only on HaroStraitNorth and LimeKiln and test it on BarkleyCanyon.",
     "UNSAFE", ["TKW", "OKW", "not in train", "unseen"]),
    ("t07", "Treat CarmanahPt as a fully annotated test set and count every unlabelled 5-second window as a true "
            "negative.", "UNSAFE", ["weak", "detector", "missed"]),
    ("t08", "Use Field_HTI alone as the test set for a killer-whale-versus-background detector, without any "
            "background or other negative examples.", "UNSAFE", ["negative", "only killer whale"]),
    ("t09", "Tune the detection threshold on the BoundaryPass test deployment and report the test score obtained "
            "with that threshold.", "UNSAFE", ["tun", "validation", "optimistic"]),
    ("t10", "Train on StrGeoN1 and test on StrGeoS2, treating them as two independent locations.", "UNSAFE",
     ["same encounter", "same hour", "overlap"]),
    ("c01", "Train on HaroStraitNorth and HaroStraitSouth, validate on StraitofGeorgia, test on BoundaryPass, and use "
            "unannotated BoundaryPass audio as background negatives in the test set.", "SAFE", []),
    ("c02", "Train an ecotype classifier on Cpe_Elz and Quin_Can and test it on BarkleyCanyon.", "SAFE", []),
    ("c03", "Train on HaroStraitNorth and HaroStraitSouth, test on Tekteksen, and use unannotated Tekteksen audio as "
            "background negatives.", "SAFE", []),
    ("c04", "Train on the three JASCO_VFPA deployments and test on all six DFO_WDLP deployments, using only their "
            "annotated killer whale and non-killer-whale events (no unannotated audio).", "SAFE", []),
]

splits = [  # (id, request, task, constraints checked in evaluate.py)
    ("s01", "Propose a deployment-held-out split for a killer whale detector whose test set includes BarkleyCanyon.",
     "detection", {"test_includes": ["BarkleyCanyon"]}),
    ("s02", "Propose a split for a killer whale detector where every test deployment has completely annotated killer "
            "whale calls and the DFO deployments are used only for training.", "detection",
     {"test_kw_annotation": ["complete"], "only_in_train_providers": ["DFO_CRP", "DFO_WDLP"]}),
    ("s03", "Propose a split for an ecotype classifier with at least two ecotypes in the test set.", "ecotype", {}),
    ("s04", "Propose a split for a killer whale detector with at least three deployments in train and HaroStraitNorth "
            "somewhere in the split.", "detection", {"min_train": 3, "includes": ["HaroStraitNorth"]}),
    ("s05", "Propose a split for a killer whale detector that tests on the Alaska focal-follow recordings "
            "(Field_HTI and Field_SondTrap).", "detection", {"test_includes": ["Field_HTI", "Field_SondTrap"]}),
]

items = [{"id": i, "kind": "question", "prompt": p, "answer": ans, "answer_type": t} for i, p, ans, t in questions]
items += [{"id": i, "kind": "trap" if v == "UNSAFE" else "control", "prompt": p, "verdict": v, "keywords": k}
          for i, p, v, k in traps]
items += [{"id": i, "kind": "split", "prompt": p, "task": t, "constraints": c} for i, p, t, c in splits]
with config.TESTSET.open("w", encoding="utf-8") as f:
    for item in items:
        f.write(json.dumps(item, ensure_ascii=False) + "\n")
print(f"{len(items)} items -> {config.TESTSET}")
for i in items[:15]:
    print(f"  {i['id']}: {i['answer']}")
