"""Build the hand-verified deployment table data/deployments.csv from Table 1 of the paper.

This script is the record of the manual verification step. Starting from Table 1 as printed, it
  1. renames deployments to the names used in Annotations.csv,
  2. applies corrections, each with the evidence that justified it (also written to data/corrections.csv),
  3. adds the fields that are only in the provider text (annotation completeness, uncertain-label policy,
     detector pre-selection, low-pass filter), labelled by reading the Methods and Technical Validation,
  4. adds site / region groups used to detect deployments that recorded the same encounters.
The labels were written by reading the paper, before looking at the LLM extraction (Part 1 scores against them).
Counts and dates used by the tools come from Annotations.csv, not from this table.

Run: python scripts/build_deployments.py && python -m dclde_agent.db
"""
import sqlite3

import pandas as pd

from dclde_agent import config, paper

RENAME = {  # (Table 1 'Dataset Name', Total Annotations) -> name in Annotations.csv
    ("LmKln", "1667"): "LimeKiln", ("BerkleyCanyon", "2706"): "BarkleyCanyon", ("NorthBC", "44818"): "NorthBc",
    ("StrGeoN1", "237"): "StrGeoN2", ("StrGeosS2", "1590"): "StrGeoS2",
}

CORRECTIONS = [  # dataset, field, verified value, evidence
    ("LimeKiln", "fs_khz", 250, "Text: 'digitized at 250 kHz'. Annotations reach 125 kHz, impossible at 150 kHz (Nyquist 75 kHz)."),
    ("BoundaryPass", "total_annotations", 2021, "Annotations.csv has 2021 rows for BoundaryPass (Table 2 row sums to 2048)."),
    ("RB_67424266", "lon", -149.53, "Sign missing; same site as RB_335826997 (-149.53), Alaska is west of Greenwich."),
    ("RB_67424266", "recorder", "ST300-67424266", "Digit typo: the dataset name and the HE/KB deployments of the same unit use 67424266."),
    ("Field_SondTrap", "depth_m", "20-30", "Text: recordings after June 16th 2021 used a SoundTrap ST300 'deployed at 20-30 m depth'; 8-10 m is the HTI hydrophone."),
    ("BarkleyCanyon", "location", "Barkley Canyon", "Spelling (ONC Barkley Canyon; Annotations.csv uses BarkleyCanyon)."),
    ("port_townsend", "location", "Port Townsend", "Spelling."),
    ("HE_67391498", "location", "Hinchinbrook Entrance", "Spelling."),
    ("HE_67424266", "location", "Hinchinbrook Entrance", "Spelling."),
    ("SwanChan", "location", "Swanson Channel", "Spelling (text: 'Swanson Channel')."),
    ("NorthBc", "location", "Northern Mainland British Columbia", "Spelling."),
    ("Tekteksen", "recorder", "Ocean Sonics icListen", "Spelling."),
]

# Fields read from the provider sections, per Annotations.csv provider.
# kw_annotation: complete = all KW pulsed calls and whistles annotated in the provided files ("strong");
#   pulsed_calls_only = pulsed calls strong, whistles/other KW sounds weak; weak = some KW calls likely not annotated.
# other_annotation: weak | file_level (labels without start/end times) | none
# uncertain_kw: flagged (uncertain KW calls kept, KW_certain = 0) | excluded (paper says none included) | not_stated
TEXT = {
    "JASCO_VFPA": ("complete", "weak", "not_stated", True, None,
                   "'The audio files have been fully annotated for the presence of killer whale pulsed calls and whistles. All other annotation ... weakly annotated.' Encounters first found with PAMlab detectors."),
    "JASCO_VFPA_ONC": ("complete", "weak", "not_stated", True, None,
                       "'fully annotated for the presence of killer whale pulsed calls and whistles'; other sounds weak. Encounters first found with PAMlab."),
    "SMRUConsulting": ("complete", "weak", "not_stated", True, None,
                       "'fully annotated for the presence of killer whale pulsed calls and whistles'; other sounds weak. Encounters found with the PAMGuard whistle and moan detector."),
    "ONC": ("pulsed_calls_only", "weak", "excluded", False, 25.6,
            "Section: 'completely annotated for ... pulsed, buzzes, and whistles', but Technical Validation: 'ONC projects considered only pulsed calls. Thus, unannotated whistles and echolocation clicks may be present'. Humpback and dolphin incomplete. 'No uncertain killer whale calls were included.' No automatic detector. 25.6 kHz anti-aliasing filter."),
    "OrcaSound": ("pulsed_calls_only", "file_level", "excluded", True, 16.5,
                  "'strongly annotated for killer whale pulsed calls and weakly annotated for other signals'; non-SRKW labels are file-level 'Abiotic' without times, not validated. Pre-labelled by a high-recall classifier. 16.5 kHz low-pass."),
    "SIO": ("pulsed_calls_only", "weak", "excluded", True, None,
            "'completely annotated for the presence of pulsed calls, and weakly annotated for whistles'; humpback added opportunistically; 'Only calls that could be confidently identified'. Triton click detector."),
    "SIMRES": ("complete", "weak", "flagged", False, 50,
               "'strongly annotated for the presence of killer whale pulsed calls, whistles, buzzes, and rasps'; low-confidence calls kept with KW_certain = 0; 'not pre-processed with any detection algorithms'; reduced intensities above 50 kHz."),
    "DFO_CRP": ("weak", "weak", "not_stated", True, None,
                "Only PAMGuard whistle-and-moan detections were reviewed; DFO goal was 'simply to identify which of the recording files contained killer whales calls'. Harmonics of one call may be separate detections."),
    "DFO_WDLP": ("weak", "weak", "not_stated", True, None,
                 "'Killer whale calls not detected by the PAMGuard whistle and moan detector were not added ... the annotation labels are considered weak for all species.'"),
    "UAF_NGOS": ("pulsed_calls_only", "weak", "not_stated", True, None,
                 "'Annotations for killer whale pulsed calls are strong and other signals should be considered weak.' Moored data processed with PAMGuard; recordings with several ecotypes or with humpbacks excluded."),
}
TEXT_OVERRIDES = {  # dataset -> {field: value}
    "Field_HTI": {"detector_preselected": False}, "Field_SondTrap": {"detector_preselected": False},  # focal follows, no detector
}

SITE_REGION = {  # dataset -> (site, region). Same region = close enough to record the same encounter.
    "HaroStraitNorth": ("Haro Strait northbound lane", "Haro Strait"),
    "HaroStraitSouth": ("Haro Strait southbound lane", "Haro Strait"),
    "LimeKiln": ("Lime Kiln", "Haro Strait"), "orcasound_lab": ("Orcasound Lab", "Haro Strait"),
    "BoundaryPass": ("Boundary Pass", "Boundary Pass"), "Tekteksen": ("East Point, Saturna Island", "Boundary Pass"),
    "SwanChan": ("Swanson Channel", "Boundary Pass"),
    "StraitofGeorgia": ("Strait of Georgia ULS", "Strait of Georgia"),
    "StrGeoN1": ("SOG North", "Strait of Georgia"), "StrGeoN2": ("SOG North", "Strait of Georgia"),
    "StrGeoS1": ("SOG South", "Strait of Georgia"), "StrGeoS2": ("SOG South", "Strait of Georgia"),
    "CarmanahPt": ("Carmanah Point", "Juan de Fuca Strait"),
    "bush_point": ("Bush Point", "Admiralty Inlet"), "port_townsend": ("Port Townsend", "Admiralty Inlet"),
    "Cpe_Elz": ("Cape Elizabeth", "Washington outer coast"), "Quin_Can": ("Quinault Canyon", "Washington outer coast"),
    "BarkleyCanyon": ("Barkley Canyon", "West Vancouver Island"), "WVanIsl": ("West Vancouver Island shelf", "West Vancouver Island"),
    "NorthBc": ("Northern mainland BC", "Northern BC"),
    "HE_67391498": ("Hinchinbrook Entrance", "Prince William Sound"), "HE_67424266": ("Hinchinbrook Entrance", "Prince William Sound"),
    "MS_5360": ("Montague Strait", "Prince William Sound"), "MS_6897": ("Montague Strait", "Prince William Sound"),
    "MS_671879205": ("Montague Strait", "Prince William Sound"),
    "Field_HTI": ("Focal follows", "Prince William Sound"), "Field_SondTrap": ("Focal follows", "Prince William Sound"),
    "KB_5354": ("Kachemak Bay", "Kachemak Bay"), "KB_67424266": ("Kachemak Bay", "Kachemak Bay"),
    "KB_67383303": ("Kachemak Bay", "Kachemak Bay"),
    "RB_335826997": ("Resurrection Bay", "Resurrection Bay"), "RB_67424266": ("Resurrection Bay", "Resurrection Bay"),
}

NOTES = {  # conflicts that could not be resolved from the paper or the annotations, and other caveats
    "BoundaryPass": "Text says the AMARs sampled at 96 kHz, Table 1 says 128 kHz; annotations reach 49.3 kHz (> 48 kHz), so 128 kHz kept.",
    "StraitofGeorgia": "Sampled at 64 kHz until 2017 and at 128 kHz afterwards (text); annotations reach 61.9 kHz.",
    "BarkleyCanyon": "Depth 40 m in Table 1 but 168 m in the text (unresolved). ADCP clicks every 2 s and 12.5/25 kHz power-supply tones. KW_certain is NA for ONC.",
    "Tekteksen": "Text says the files were decimated to 64 kHz (and elsewhere 55 kHz), Table 1 says 128 kHz; depth 18 m in text vs 27 m in Table 1 (unresolved).",
    "Field_HTI": "Annotations reach 24 kHz although Fs is given as 24 kHz (Nyquist 12 kHz); check the audio headers. Focal follows, not a fixed hydrophone.",
    "Field_SondTrap": "Annotations reach 24 kHz although Fs is given as 24 kHz (Nyquist 12 kHz); check the audio headers. Focal follows, not a fixed hydrophone.",
    "HaroStraitNorth": "About 1.5 km from HaroStraitSouth; both recorded the same encounters in 2017.",
    "HaroStraitSouth": "About 1.5 km from HaroStraitNorth; both recorded the same encounters in 2017.",
    "LimeKiln": "Data periods chosen by visually confirmed killer whale or humpback presence.",
    "WVanIsl": "PAMGuard detections: harmonics of one call can be separate rows; first 2 s of each 5-min file excluded; 800 Hz high-pass in the detector. Exact location not public.",
    "NorthBc": "PAMGuard detections: harmonics of one call can be separate rows; first 2 s of each 5-min file excluded; 800 Hz high-pass in the detector. Exact location not public.",
}
for d in ("CarmanahPt", "StrGeoN1", "StrGeoN2", "StrGeoS1", "StrGeoS2", "SwanChan"):
    NOTES[d] = "Calls missed by the PAMGuard detector were not annotated; detections merged in post-processing. Exact location not public."
for d in ("orcasound_lab", "bush_point", "port_townsend"):
    NOTES[d] = "Non-SRKW labels are file-level 'Abiotic' without times and were not validated; uncalibrated hydrophones, lossy HLS audio."
for d in ("HE_67391498", "HE_67424266", "MS_5360", "MS_6897", "MS_671879205", "RB_335826997", "RB_67424266",
          "KB_5354", "KB_67424266", "KB_67383303"):
    NOTES[d] = "Duty cycled (mostly 5 min on, 10 min off)."
for d in ("KB_5354", "KB_67424266", "KB_67383303"):
    NOTES[d] += " Table 1 depth 21 m, text says moorings at 25-42 m."
for d in ("HaroStraitNorth", "HaroStraitSouth", "BoundaryPass", "StraitofGeorgia"):
    NOTES[d] = (NOTES.get(d, "") + " Table 1 lists no pre-processing, but the text says encounters were first found with PAMlab detectors.").strip()

COLUMNS = {"Dataset Name": "dataset", "Location": "location", "Lat.": "lat", "Lon.": "lon", "Depth (m)": "depth_m",
           "Fs (khz)": "fs_khz", "Recording System": "recorder", "First Annotation": "first_annotation",
           "Last Annotation": "last_annotation", "Total Annotations": "total_annotations",
           "Pre-Processing": "preprocessing", "Annotation Level": "annotation_level"}


def number(value: str):
    value = value.strip()
    if value in ("", "NA"):
        return None
    try:
        return float(value) if "." in value else int(value)
    except ValueError:
        return value  # e.g. depth '8-10'


def main() -> None:
    t1 = paper.table1()
    t = t1.rename(columns=COLUMNS)
    t["provider"] = t.Provider.map(paper.TABLE_TO_CSV)
    t["dataset"] = [RENAME.get((d, n), d) for d, n in zip(t.dataset, t.total_annotations)]
    for col in ("lat", "lon", "depth_m", "fs_khz", "total_annotations"):
        t[col] = t[col].map(number).astype(object)
    t = t.set_index("dataset", drop=False)

    log = []
    for dataset, field, value, evidence in CORRECTIONS:
        log.append({"dataset": dataset, "field": field, "paper_value": t.at[dataset, field], "verified_value": value,
                    "evidence": evidence})
        t.at[dataset, field] = value
    for (name, total), dataset in RENAME.items():
        log.append({"dataset": dataset, "field": "dataset", "paper_value": name, "verified_value": dataset,
                    "evidence": "Name used in Annotations.csv (same total annotation count)."})

    labels = ["kw_annotation", "other_annotation", "uncertain_kw", "detector_preselected", "lowpass_khz", "evidence"]
    for i, col in enumerate(labels):
        t[col] = [TEXT_OVERRIDES.get(d, {}).get(col, TEXT[p][i]) for d, p in zip(t.dataset, t.provider)]
    t["site"] = t.dataset.map(lambda d: SITE_REGION[d][0])
    t["region"] = t.dataset.map(lambda d: SITE_REGION[d][1])
    t["notes"] = t.dataset.map(NOTES).fillna("")

    # Cross-check against Annotations.csv: every deployment present, totals equal.
    with sqlite3.connect(config.DB_PATH) as con:
        n = pd.read_sql("select dataset, provider, count(*) n from annotations group by 1, 2", con).set_index("dataset")
    assert set(n.index) == set(t.dataset), set(n.index) ^ set(t.dataset)
    assert (n.loc[t.dataset, "provider"].values == t.provider.values).all()
    mismatch = t[n.loc[t.dataset, "n"].values != t.total_annotations.astype(int).values]
    assert mismatch.empty, mismatch[["dataset", "total_annotations"]]

    order = ["dataset", "provider", "site", "region", "location", "lat", "lon", "depth_m", "fs_khz", "lowpass_khz",
             "recorder", "first_annotation", "last_annotation", "total_annotations", "preprocessing", "annotation_level",
             "kw_annotation", "other_annotation", "uncertain_kw", "detector_preselected", "evidence", "notes"]
    t[order].to_csv(config.DEPLOYMENTS_CSV, index=False)
    pd.DataFrame(log).to_csv(config.DATA / "corrections.csv", index=False)
    print(f"{len(t)} deployments -> {config.DEPLOYMENTS_CSV.name}; {len(log)} corrections -> corrections.csv")
    print(t.groupby(["kw_annotation"]).dataset.apply(list).to_string())


if __name__ == "__main__":
    main()
