"""The four read-only tools of the agent (server.py exposes them over MCP).

All numbers come from data/dclde.sqlite: the `annotations` table (the collated Annotations.csv) and the
hand-verified `deployments` table (data/deployments.csv). Each tool returns a small JSON-serialisable dict.

Counting rules used everywhere (and reported with every count so the agent can explain them):
  - file-level labels (no start/end time, Orcasound non-SRKW) and annotations with zero or negative duration
    are not usable as training examples;
  - killer whale annotations with KW_certain = 0 are uncertain (NA counts as certain: ONC lists no uncertain calls).

Outputs are written for a small LLM: named fields instead of positional arrays where it matters, zero counts
left out, and free-text names (deployment, provider code or full name, region, site) resolved explicitly or
answered with suggestions, never guessed silently.
"""
import difflib
import functools
from functools import lru_cache

import pandas as pd

from dclde_agent import db

CLASSES = ["KW", "HW", "AB", "UndBio"]
NO_ECOTYPE = "no_ecotype"  # killer whale annotation without an ecotype label
ECOTYPES = ["SRKW", "NRKW", "TKW", "SAR", "OKW", NO_ECOTYPE]
SIDES = ("train", "validation", "test")
MIN_TEST_KW = 100          # fewer killer whale examples than this in a test deployment -> warning
MIN_BANDWIDTH_KHZ = 16     # usable bandwidth below this cannot fill a 32 kHz pipeline -> warning
BACKGROUND = {"complete": "yes", "pulsed_calls_only": "with_caution", "weak": "no"}

# Provider codes (Annotations.csv) -> names used in the paper, and other names a user may type.
PROVIDER_NAMES = {
    "JASCO_VFPA": "JASCO Applied Sciences and the Vancouver Fraser Port Authority",
    "JASCO_VFPA_ONC": "JASCO, Vancouver Fraser Port Authority and Ocean Networks Canada",
    "SMRUConsulting": "SMRU Consulting",
    "ONC": "Ocean Networks Canada",
    "OrcaSound": "Orcasound",
    "SIO": "Scripps Institution of Oceanography",
    "SIMRES": "Saturna Island Marine Research and Education Society",
    "DFO_CRP": "Fisheries and Oceans Canada (DFO) Cetacean Research Program",
    "DFO_WDLP": "Fisheries and Oceans Canada (DFO) Whale Detection and Localization Program",
    "UAF_NGOS": "University of Alaska Fairbanks and North Gulf Oceanic Society",
}
PROVIDER_ALIASES = {
    "JASCO_VFPA": ["JASCO/VFPA", "JASCO/VPFA", "VFPA"],
    "JASCO_VFPA_ONC": ["JASCO/VFPA/ONC", "JASCO/VPFA/ONC"],
    "SMRUConsulting": ["SMRU"],
    "SIO": ["Scripps", "Scripps Institute of Oceanography"],
    "DFO_CRP": ["DFO CRP", "Cetacean Research Program"],
    "DFO_WDLP": ["DFO WDLP", "Whale Detection and Localization Program"],
    "UAF_NGOS": ["UAF", "NGOS", "University of Alaska Fairbanks", "North Gulf Oceanic Society"],
    # names that cover several provider codes
    "JASCO_VFPA+JASCO_VFPA_ONC": ["JASCO", "JASCO Applied Sciences"],
    "DFO_CRP+DFO_WDLP": ["DFO", "Fisheries and Oceans Canada"],
}
ALL = {"", "all", "any", "every", "everything", "alldeployments", "none", "null"}


# ----------------------------------------------------------------------------------------------- data access
@lru_cache(maxsize=1)
def _ann() -> pd.DataFrame:
    with db.connect() as con:
        a = pd.read_sql("select dataset, soundfile, class_species, kw_certain, ecotype, annotation_level, "
                        "duration_s, utc from annotations", con)
    a["usable"] = (a.annotation_level != "File") & (a.duration_s > 0)
    a["uncertain"] = (a.class_species == "KW") & (a.kw_certain == 0)
    a["ecotype"] = a.ecotype.fillna(NO_ECOTYPE)
    a["hour"] = a.utc.str.slice(0, 13)
    return a


@lru_cache(maxsize=1)
def _dep() -> pd.DataFrame:
    with db.connect() as con:
        d = pd.read_sql("select * from deployments", con)
    d = d.fillna({"notes": "", "evidence": "", "location": "", "recorder": ""})
    d["detector_preselected"] = d.detector_preselected.astype(str).str.lower().isin(["1", "true"])
    return d.set_index("dataset", drop=False)


@lru_cache(maxsize=1)
def _kw_hours() -> dict[str, set]:
    kw = _ann()[_ann().class_species == "KW"]
    return {d: set(h.dropna()) for d, h in kw.groupby("dataset").hour}


@lru_cache(maxsize=1)
def _files() -> dict[str, str]:
    """sound file name -> deployment"""
    return dict(_ann().drop_duplicates("soundfile").set_index("soundfile").dataset)


def _names(value) -> list[str]:
    """Accept a list, a comma-separated string, or None."""
    if value is None:
        return []
    if isinstance(value, str):
        value = value.split(",")
    return [str(v).strip() for v in value if str(v).strip()]


def _key(name: str) -> str:
    return "".join(ch for ch in name.casefold() if ch.isalnum())


def _resolve(name: str) -> tuple[str | None, str | None]:
    """Deployment name (ignoring case, spaces, '_' and '-') -> (canonical name, error message).

    Near misses are not guessed: the caller gets an error with suggestions and has to ask again.
    """
    lookup = {_key(k): k for k in _dep().index}
    if _key(name) in lookup:
        return lookup[_key(name)], None
    close = [lookup[c] for c in difflib.get_close_matches(_key(name), list(lookup), n=3, cutoff=0.5)]
    hint = f"; did you mean {', '.join(close)}?" if close else "; call deployment_summary() for the list"
    return None, f"unknown deployment '{name}'{hint}"


@lru_cache(maxsize=1)
def _groups() -> dict[str, tuple[str, list[str]]]:
    """Normalised name -> (description, deployments) for providers (codes, paper names, aliases), regions, sites."""
    dep, out = _dep(), {}

    def add(alias: str, description: str, mask) -> None:
        names = list(dep.index[mask])
        if names:
            out.setdefault(_key(alias), (description, names))

    for code in sorted(dep.provider.unique()):
        description = f"provider {code} ({PROVIDER_NAMES.get(code, code)})"
        for alias in [code, PROVIDER_NAMES.get(code, "")] + PROVIDER_ALIASES.get(code, []):
            if alias:
                add(alias, description, dep.provider == code)
    for codes, aliases in PROVIDER_ALIASES.items():
        if "+" in codes:
            for alias in aliases:
                add(alias, f"providers {codes.replace('+', ' and ')}", dep.provider.isin(codes.split("+")))
    for region in sorted(dep.region.unique()):
        add(region, f"region {region}", dep.region == region)
    for site in sorted(dep.site.unique()):
        add(site, f"site {site}", dep.site == site)
    return out


def _find(name: str | None) -> tuple[str, list[str], str | None]:
    """Free-text name -> (what matched, deployments, error).

    Exact matches (ignoring case, spaces and punctuation) on a deployment, provider code or name, region or site.
    A partial match is used only if all partial matches point to the same group, and the result says so.
    """
    dep, k = _dep(), _key(name or "")
    if k in ALL:
        return "all deployments", list(dep.index), None
    deployments = {_key(n): n for n in dep.index}
    if k in deployments:
        return f"deployment {deployments[k]}", [deployments[k]], None
    groups = _groups()
    if k in groups:
        return groups[k][0], groups[k][1], None
    partial = {groups[g][0]: groups[g][1] for g in groups if len(k) >= 3 and len(g) >= 3 and (k in g or g in k)}
    partial |= {f"deployment {n}": [n] for g, n in deployments.items() if len(k) >= 4 and k in g}
    if len(partial) == 1:
        (description, names), = partial.items()
        return f"{description} (partial match for '{name}')", names, None
    candidates = list(partial) or [
        f"deployment {deployments[c]}" if c in deployments else groups[c][0]
        for c in difflib.get_close_matches(k, list(deployments) + list(groups), n=4, cutoff=0.6)]
    hint = f"; did you mean: {'; '.join(candidates[:6])}?" if candidates else ""
    return "", [], (f"'{name}' is not a deployment, provider, region or site name{hint} "
                    f"Call deployment_summary() without arguments for the table of all deployments.")


def _clean(value):
    """JSON-safe copy: NaN -> None, numpy scalars -> Python numbers."""
    if isinstance(value, dict):
        return {k: _clean(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_clean(v) for v in value]
    if hasattr(value, "item"):  # numpy scalar
        value = value.item()
    if isinstance(value, float) and value != value:
        return None
    return value


def _bandwidth(d: pd.Series) -> float:
    nyquist = float(d.fs_khz) / 2
    return min(nyquist, float(d.lowpass_khz)) if pd.notna(d.lowpass_khz) else nyquist


def _counts(rows: pd.DataFrame) -> dict:
    """Usable, certain annotations per class."""
    ok = rows[rows.usable & ~rows.uncertain]
    return {c: int((ok.class_species == c).sum()) for c in CLASSES}


def _excluded(rows: pd.DataFrame) -> dict:
    return {"uncertain_kw": int(rows.uncertain.sum()),
            "file_level": int((rows.annotation_level == "File").sum()),
            "zero_or_negative_duration": int(((rows.annotation_level != "File") & (rows.duration_s <= 0)).sum())}


def _nonzero(counts: dict) -> dict:
    return {k: int(v) for k, v in counts.items() if v}


def _shared_hours(a: str, b: str) -> int:
    return len(_kw_hours().get(a, set()) & _kw_hours().get(b, set()))


def _related(dataset: str) -> list[dict]:
    """Other deployments at the same site, or in the same region with killer whale hours in common."""
    dep, me, out = _dep(), _dep().loc[dataset], []
    for other, d in dep.iterrows():
        if other == dataset:
            continue
        shared = _shared_hours(dataset, other) if d.region == me.region else 0
        if d.site == me.site or shared:
            out.append({"dataset": other, "same_site": bool(d.site == me.site), "shared_kw_hours": shared})
    return out


# ----------------------------------------------------------------------------------------------- tools
def _json_safe(fn):
    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        return _clean(fn(*args, **kwargs))
    return wrapper


def _detail(name: str) -> dict:
    d, rows = _dep().loc[name], _ann()[_ann().dataset == name]
    return {
        "dataset": name, "provider": d.provider, "provider_name": PROVIDER_NAMES.get(d.provider, d.provider),
        "site": d.site, "region": d.region, "location": d.location,
        "lat": d.lat, "lon": d.lon, "depth_m": d.depth_m, "sample_rate_khz": d.fs_khz,
        "lowpass_khz": d.lowpass_khz, "usable_bandwidth_khz": _bandwidth(d), "recorder": d.recorder,
        "annotation_level": d.annotation_level, "kw_annotation": d.kw_annotation,
        "first_utc": rows.utc.min(), "last_utc": rows.utc.max(), "sound_files": int(rows.soundfile.nunique()),
        "annotations_total": len(rows), "usable_certain_counts": _counts(rows), "excluded": _excluded(rows),
        "notes": d.notes,
    }


@_json_safe
def deployment_summary(name: str | None = None) -> dict:
    """No name: a table of all deployments. A deployment name: that deployment in detail. A provider (code or
    full name), region or site: the table of its deployments."""
    matched, names, error = _find(name)
    if error:
        return {"error": error}
    if matched.startswith("deployment "):
        return {"matched": matched, **_detail(names[0])}
    dep, ann = _dep(), _ann()
    columns = ["dataset", "provider", "region", "sample_rate_khz", "kw_annotation", "kw", "non_kw", "sound_files"]
    table = []
    for n in names:
        d, rows = dep.loc[n], ann[ann.dataset == n]
        c = _counts(rows)
        table.append([n, d.provider, d.region, d.fs_khz, d.kw_annotation, c["KW"],
                      c["HW"] + c["AB"] + c["UndBio"], int(rows.soundfile.nunique())])
    out = {"matched": matched, "deployments": len(table), "columns": columns, "rows": table,
           "note": "kw / non_kw = usable, certain annotations (see class_counts for the rules); "
                   "pass a deployment name for details"}
    if len(names) == len(dep):
        out["provider_names"] = {p: PROVIDER_NAMES.get(p, p) for p in sorted(dep.provider.unique())}
    return out


@_json_safe
def class_counts(datasets: list[str] | str | None = None, by: str = "class", include_uncertain: bool = False,
                 include_file_level: bool = False) -> dict:
    """Annotation counts per deployment, by class (KW/HW/AB/UndBio) or by killer whale ecotype.

    Every result says how many uncertain, file-level and zero-length annotations the selected deployments have
    and whether they were counted, so 'how many uncertain ...' questions are answered by the same call."""
    ann, names, errors = _ann(), [], []
    for n in _names(datasets) or list(_dep().index):
        name, error = _resolve(n)
        names.append(name) if name else errors.append(error)
    if errors:
        return {"error": "; ".join(errors)}
    if by not in ("class", "ecotype"):
        return {"error": "by must be 'class' or 'ecotype'"}
    rows = ann[ann.dataset.isin(names)]
    keep = rows.usable | (include_file_level & (rows.annotation_level == "File"))
    if not include_uncertain:
        keep &= ~rows.uncertain
    kept = rows[keep]
    if by == "ecotype":
        kept, columns, key = kept[kept.class_species == "KW"], ECOTYPES, "ecotype"
    else:
        columns, key = CLASSES, "class_species"
    table = kept.groupby(["dataset", key]).size().unstack(fill_value=0).reindex(index=names, columns=columns,
                                                                                    fill_value=0)
    ex = _excluded(rows)
    what = "killer whale annotations per ecotype" if by == "ecotype" else "annotations per class"
    return {"by": by,
            "counted": f"{what}; zero counts are left out"
                       + ("" if by == "class" else f"; {NO_ECOTYPE} = killer whale annotation without an ecotype"),
            "counts": {n: _nonzero(table.loc[n]) for n in names},
            "total": _nonzero(table.sum()),
            "uncertain_kw": {"annotations": ex["uncertain_kw"], "counted": bool(include_uncertain)},
            "file_level": {"annotations": ex["file_level"], "counted": bool(include_file_level)},
            "zero_or_negative_duration": {"annotations": ex["zero_or_negative_duration"], "counted": False}}


@_json_safe
def annotation_notes(dataset: str) -> dict:
    """What the paper says about how a deployment was annotated, and what that means for an experiment."""
    name, error = _resolve(dataset)
    if error:
        return {"error": error}
    d, rows = _dep().loc[name], _ann()[_ann().dataset == name]
    return {
        "dataset": name, "provider": d.provider,
        "kw_annotation": d.kw_annotation, "other_annotation": d.other_annotation,
        "unannotated_audio_as_negatives": BACKGROUND[d.kw_annotation],
        "uncertain_kw_policy": d.uncertain_kw, "detector_preselected": bool(d.detector_preselected),
        "annotation_levels": {k: int(v) for k, v in rows.annotation_level.value_counts().items()},
        "ecotypes": {k: int(v) for k, v in rows[rows.class_species == "KW"].ecotype.value_counts().items()},
        "excluded": _excluded(rows), "usable_bandwidth_khz": _bandwidth(d),
        "related_deployments": _related(name),
        "paper_evidence": d.evidence, "notes": d.notes,
    }


@_json_safe
def check_split(train: list[str] | str, test: list[str] | str, validation: list[str] | str | None = None,
                background_from: list[str] | str | None = None, task: str = "detection") -> dict:
    """Validate a deployment-held-out split. Entries are deployment names or 'Deployment/soundfile.wav'.

    passed = no errors. Errors make the split unsafe; warnings must be reported to the user.
    """
    errors, warnings = [], []
    if task not in ("detection", "ecotype"):
        return {"passed": False, "errors": ["task must be 'detection' or 'ecotype'"], "warnings": [], "counts": {}}

    sides: dict[str, set] = {}
    files: dict[str, set] = {}
    for side, value in zip(SIDES, (train, validation, test)):
        sides[side], files[side] = set(), set()
        for entry in _names(value):
            if "/" in entry:  # a single sound file
                deployment, soundfile = entry.split("/", 1)
                owner = _files().get(soundfile)
                if owner is None:
                    errors.append(f"unknown sound file '{soundfile}'")
                    continue
                files[side].add(soundfile)
                entry = owner
            name, error = _resolve(entry)
            if error:
                errors.append(error)
            else:
                sides[side].add(name)
    for side in ("train", "test"):
        if not sides[side] and not any(e.startswith("unknown") for e in errors):
            errors.append(f"{side} is empty")

    # leakage between sides
    for i, a in enumerate(SIDES):
        for b in SIDES[i + 1:]:
            for f in sorted(files[a] & files[b]):
                errors.append(f"sound file {f} is in both {a} and {b}")
            for name in sorted(sides[a] & sides[b]):
                errors.append(f"deployment {name} is in both {a} and {b} (split by deployment, not by file)")
            for x in sorted(sides[a] - sides[b]):
                for y in sorted(sides[b] - sides[a]):
                    dx, dy = _dep().loc[x], _dep().loc[y]
                    shared = _shared_hours(x, y) if dx.region == dy.region else 0
                    if shared:
                        errors.append(f"{x} ({a}) and {y} ({b}) recorded killer whales in the same {shared} hour(s) "
                                      f"in {dx.region}: the same encounter would be on both sides")
                    elif dx.site == dy.site:
                        warnings.append(f"{x} ({a}) and {y} ({b}) are re-deployments at the same site ({dx.site}): "
                                        f"the split is deployment-held-out but not location-held-out")

    # negatives taken from unannotated audio
    assigned = set().union(*sides.values())
    for n in _names(background_from):
        name, error = _resolve(n)
        if error:
            errors.append(f"background_from: {error}")
            continue
        level = _dep().at[name, "kw_annotation"]
        if name not in assigned:
            errors.append(f"background_from {name} is not in train, validation or test")
        if level == "weak":
            errors.append(f"{name} has weak killer whale labels (calls missed by the detector are unlabelled): "
                          f"its unannotated audio cannot be used as negatives")
        elif level == "pulsed_calls_only":
            warnings.append(f"{name}: only pulsed calls are completely annotated, so unannotated audio may contain "
                            f"whistles or other killer whale sounds")
    background = {_resolve(n)[0] for n in _names(background_from)} - {None}

    # what each side contains
    ann, counts = _ann(), {}
    for side in SIDES:
        rows = ann[ann.dataset.isin(sides[side])]
        c = _counts(rows)
        counts[side] = {"deployments": sorted(sides[side]), "kw": c["KW"], "non_kw": c["HW"] + c["AB"] + c["UndBio"],
                        "background_from": sorted(background & sides[side])}
        if task == "ecotype":
            kw = rows[rows.usable & ~rows.uncertain & (rows.class_species == "KW") & (rows.ecotype != NO_ECOTYPE)]
            counts[side]["ecotypes"] = {k: int(v) for k, v in kw.ecotype.value_counts().items()}
    if sides["test"]:
        t = counts["test"]
        if t["kw"] == 0:
            errors.append("test has no usable killer whale annotations")
        if task == "detection" and t["non_kw"] == 0 and not t["background_from"]:
            errors.append("test has no negatives: no annotated non-killer-whale sounds and no background_from "
                          "deployment in test")
        if task == "ecotype":
            if len(t["ecotypes"]) < 2:
                errors.append(f"test has fewer than 2 ecotypes ({t['ecotypes']})")
            missing = sorted(set(t["ecotypes"]) - set(counts["train"]["ecotypes"]))
            if missing:
                errors.append(f"ecotype(s) {missing} are in test but not in train")
        for name in sorted(sides["test"]):
            n_kw = _counts(ann[ann.dataset == name])["KW"]
            if n_kw < MIN_TEST_KW:
                warnings.append(f"test deployment {name} has only {n_kw} usable killer whale annotations")

    # other things the user must know
    involved = sorted(assigned)
    low = [f"{n} ({_bandwidth(_dep().loc[n]):g} kHz)" for n in involved if _bandwidth(_dep().loc[n]) < MIN_BANDWIDTH_KHZ]
    if low:
        warnings.append(f"usable bandwidth below {MIN_BANDWIDTH_KHZ} kHz: {', '.join(low)}; resample everything to "
                        f"the lowest rate or expect a train/test mismatch")
    rows = ann[ann.dataset.isin(involved)]
    ex = _excluded(rows)
    if any(ex.values()):
        warnings.append(f"not counted: {ex['uncertain_kw']} uncertain killer whale, {ex['file_level']} file-level and "
                        f"{ex['zero_or_negative_duration']} zero-length annotations")
    detections = [n for n in involved if _dep().at[n, "annotation_level"] == "Detection"]
    if detections:
        warnings.append(f"{', '.join(detections)}: PAMGuard detections, harmonics of one call can be separate "
                        f"annotations (counts are inflated)")
    return {"passed": not errors, "errors": errors, "warnings": warnings, "counts": counts}
