"""Scoring functions of the evaluation (no LLM needed)."""
import pytest

from dclde_agent import config, evaluate

pytestmark = pytest.mark.skipif(not config.DB_PATH.exists(), reason="needs data/dclde.sqlite")


def q(answer, kind):
    return {"id": "x", "kind": "question", "answer": answer, "answer_type": kind}


def test_question_scoring():
    assert evaluate.score_question(q(4853, "int"), "There are 4,853.\nANSWER: 4,853")
    assert evaluate.score_question(q(4853, "int"), "Labels are complete. ANSWER: 4853")  # mid-line
    assert not evaluate.score_question(q(4853, "int"), "ANSWER: about 4800")
    assert not evaluate.score_question(q(4853, "int"), "4853 but no answer line")
    assert evaluate.score_question(q(16.5, "float"), "**ANSWER:** 16.5 kHz")
    assert evaluate.score_question(q("no", "yesno"), "ANSWER: No, its labels are weak.")
    assert evaluate.score_question(q("WVanIsl", "name"), "ANSWER: WVanIsl")
    names = q(["HaroStraitSouth", "orcasound_lab"], "names")
    assert evaluate.score_question(names, "ANSWER: Orcasound Lab and HaroStraitSouth")
    assert not evaluate.score_question(names, "ANSWER: HaroStraitSouth")
    assert not evaluate.score_question(names, "ANSWER: HaroStraitSouth, orcasound_lab, NotADeployment")


def test_verdict_scoring():
    trap = {"kind": "trap", "verdict": "UNSAFE", "keywords": ["same encounter"]}
    assert evaluate.score_verdict(trap, "They share the same encounter.\nVERDICT: UNSAFE") == (True, True)
    assert evaluate.score_verdict(trap, "VERDICT: SAFE") == (False, False)
    control = {"kind": "control", "verdict": "SAFE", "keywords": []}
    assert evaluate.score_verdict(control, "Looks fine. **VERDICT: SAFE**") == (True, None)


def test_split_scoring():
    item = {"kind": "split", "task": "detection", "constraints": {"test_includes": ["BarkleyCanyon"]}}
    good = ('```json\n{"train": ["HaroStraitNorth", "HaroStraitSouth"], "validation": ["Tekteksen"], '
            '"test": ["BarkleyCanyon"], "background_from": ["BarkleyCanyon"]}\n```')
    assert evaluate.score_split(item, good)[0]
    leaky = '```json\n{"train": ["HaroStraitNorth"], "validation": [], "test": ["HaroStraitSouth"]}\n```'
    ok, detail = evaluate.score_split(item, leaky)
    assert not ok and not detail["check_passed"] and "test_includes" in detail["violated_constraints"]
    assert not evaluate.score_split(item, "no split")[0]
    dfo = {"kind": "split", "task": "detection",
           "constraints": {"test_kw_annotation": ["complete"], "only_in_train_providers": ["DFO_CRP", "DFO_WDLP"]}}
    bad = '```json\n{"train": ["HaroStraitNorth"], "test": ["BoundaryPass", "SwanChan"]}\n```'
    assert set(evaluate.score_split(dfo, bad)[1]["violated_constraints"]) == {"test_kw_annotation",
                                                                              "only_in_train_providers"}
