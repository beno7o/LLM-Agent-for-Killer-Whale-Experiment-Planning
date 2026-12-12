"""Tool tests against the real data. Counts are recomputed independently with pandas from Annotations.csv."""
import json

import pandas as pd
import pytest

from dclde_agent import config, tools

pytestmark = pytest.mark.skipif(not (config.DB_PATH.exists() and config.ANNOTATIONS_CSV.exists()),
                                reason="needs data/dclde.sqlite and Annotations.csv")


@pytest.fixture(scope="module")
def csv():
    a = pd.read_csv(config.ANNOTATIONS_CSV)
    a["dur"] = a.FileEndSec - a.FileBeginSec
    a["usable"] = (a.AnnotationLevel != "File") & (a.dur > 0)
    a["uncertain"] = (a.ClassSpecies == "KW") & (a.KW_certain == 0)
    return a


def safe_json(result):
    return json.dumps(result, allow_nan=False)  # raises on NaN / numpy types


@pytest.mark.parametrize("dataset", ["HaroStraitNorth", "BarkleyCanyon", "orcasound_lab", "Tekteksen", "WVanIsl"])
def test_class_counts_match_pandas(csv, dataset):
    rows = csv[(csv.Dataset == dataset) & csv.usable & ~csv.uncertain]
    expected = {c: int((rows.ClassSpecies == c).sum()) for c in tools.CLASSES}
    got = tools.class_counts([dataset])
    safe_json(got)
    assert {c: got["counts"][dataset].get(c, 0) for c in tools.CLASSES} == expected
    assert 0 not in got["counts"][dataset].values()  # zero counts are left out


def test_class_counts_total_and_options(csv):
    everything = tools.class_counts(include_uncertain=True, include_file_level=True)
    usable_or_file = csv[csv.usable | (csv.AnnotationLevel == "File")]
    assert sum(everything["total"].values()) == len(usable_or_file)
    assert everything["uncertain_kw"]["counted"] and everything["file_level"]["counted"]
    eco = tools.class_counts(["Quin_Can"], by="ecotype")
    rows = csv[(csv.Dataset == "Quin_Can") & csv.usable & ~csv.uncertain & (csv.ClassSpecies == "KW")]
    assert eco["counts"]["Quin_Can"]["TKW"] == int((rows.Ecotype == "TKW").sum())


def test_class_counts_reports_uncertain_and_file_level(csv):
    """Whatever the options, the result says how many uncertain / file-level labels there are."""
    tek = csv[csv.Dataset == "Tekteksen"]
    for include in (False, True):
        r = tools.class_counts(["Tekteksen"], by="ecotype", include_uncertain=include)
        assert r["uncertain_kw"] == {"annotations": int(tek.uncertain.sum()), "counted": include}
    r = tools.class_counts(include_file_level=True)
    assert r["file_level"] == {"annotations": int((csv.AnnotationLevel == "File").sum()), "counted": True}


def test_summary_and_notes_are_json_safe():
    safe_json(tools.deployment_summary())
    safe_json(tools.deployment_summary("LimeKiln"))
    notes = tools.annotation_notes("BarkleyCanyon")
    safe_json(notes)
    assert notes["kw_annotation"] == "pulsed_calls_only" and notes["usable_bandwidth_khz"] == 25.6


def test_name_resolution():
    assert tools.deployment_summary("lime kiln")["dataset"] == "LimeKiln"
    assert tools.deployment_summary("Orcasound Lab")["dataset"] == "orcasound_lab"
    err = tools.deployment_summary("LmKln")["error"]
    assert "LimeKiln" in err  # suggestion, not a silent guess
    assert "Cpe_Elz" in tools.deployment_summary("Cpe")["error"]


@pytest.mark.parametrize("name, matched, n", [
    ("University of Alaska Fairbanks", "provider UAF_NGOS", 12), ("UAF", "provider UAF_NGOS", 12),
    ("DFO", "providers DFO_CRP and DFO_WDLP", 8), ("JASCO", "providers JASCO_VFPA and JASCO_VFPA_ONC", 4),
    ("Haro Strait", "region Haro Strait", 4), ("Orcasound", "provider OrcaSound", 3), ("all", "all deployments", 32),
    ("", "all deployments", 32)])
def test_deployment_summary_groups(name, matched, n):
    r = tools.deployment_summary(name)
    safe_json(r)
    assert r["matched"].startswith(matched) and r["deployments"] == n


def test_ambiguous_partial_name_is_not_guessed():
    err = tools.deployment_summary("Haro")["error"]
    assert "region Haro Strait" in err and "HaroStraitNorth" in err


def test_valid_split_passes():
    r = tools.check_split(train=["HaroStraitNorth", "Tekteksen", "Cpe_Elz"], validation=["StraitofGeorgia"],
                          test=["BarkleyCanyon"], background_from=["BarkleyCanyon"])
    assert r["passed"], r["errors"]
    assert any("pulsed calls" in w for w in r["warnings"])
    safe_json(r)


def test_same_encounter_on_both_sides_is_rejected():
    r = tools.check_split(train=["HaroStraitNorth"], test=["HaroStraitSouth"])
    assert not r["passed"] and "same encounter" in r["errors"][0]
    r = tools.check_split(train=["StrGeoN1"], test=["StrGeoS2"])  # 2 shared hours, same region
    assert not r["passed"]


def test_shared_hours_in_different_regions_are_not_leakage():
    r = tools.check_split(train=["WVanIsl"], test=["Cpe_Elz"])  # 5 shared hours, ~200 km apart
    assert not any("same encounter" in e for e in r["errors"])


def test_same_site_redeployment_is_a_warning():
    r = tools.check_split(train=["StrGeoN1", "HaroStraitNorth"], test=["StrGeoN2", "BoundaryPass"])
    assert r["passed"], r["errors"]
    assert any("same site" in w for w in r["warnings"])


def test_overlap_and_file_level_split_are_rejected():
    r = tools.check_split(train=["LimeKiln", "Tekteksen"], test=["LimeKiln"])
    assert any("in both train and test" in e for e in r["errors"])
    f1, f2 = tools._ann()[tools._ann().dataset == "Tekteksen"].soundfile.unique()[:2]
    r = tools.check_split(train=[f"Tekteksen/{f1}"], test=[f"Tekteksen/{f2}", "BoundaryPass"])
    assert any("Tekteksen is in both" in e for e in r["errors"])
    r = tools.check_split(train=[f"Tekteksen/{f1}"], test=[f"Tekteksen/{f1}"])
    assert any(f"sound file {f1}" in e for e in r["errors"])


def test_background_rules():
    r = tools.check_split(train=["WVanIsl"], test=["BoundaryPass"], background_from=["WVanIsl"])
    assert any("weak killer whale labels" in e for e in r["errors"])
    r = tools.check_split(train=["Tekteksen"], test=["BoundaryPass"], background_from=["LimeKiln"])
    assert any("not in train, validation or test" in e for e in r["errors"])


def test_test_side_needs_positives_and_negatives():
    r = tools.check_split(train=["HaroStraitNorth"], test=["Field_HTI"])  # UAF: killer whales only
    assert any("no negatives" in e for e in r["errors"])
    r = tools.check_split(train=["HaroStraitNorth"], test=["Field_HTI"], background_from=["Field_HTI"])
    assert not any("no negatives" in e for e in r["errors"])


def test_ecotype_task():
    r = tools.check_split(train=["HaroStraitNorth", "Field_HTI"], test=["BarkleyCanyon"], task="ecotype")
    assert any("in test but not in train" in e for e in r["errors"])  # TKW / OKW unseen in training
    r = tools.check_split(train=["WVanIsl", "Quin_Can", "Cpe_Elz", "HaroStraitNorth"], test=["BarkleyCanyon"],
                          task="ecotype")
    assert r["passed"], r["errors"]


def test_unknown_names_and_string_input():
    r = tools.check_split(train="HaroStraitNorth, Tekteksen", test=["Barkley"])
    assert not r["passed"] and "BarkleyCanyon" in r["errors"][0]
    assert tools.check_split(train="HaroStraitNorth, Tekteksen", test="BoundaryPass")["passed"]
