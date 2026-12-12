"""Read access to the parsed dataset paper in data/paper/ (written by scripts/fetch_paper.py)."""
import json
import re

import pandas as pd

from dclde_agent import config

# Methods subsection heading (abbreviation in brackets) -> 'Provider' value used in Table 1
SECTION_TO_TABLE = {"JASCO/VPFA": "JASCO/VPFA", "JASCO/VPFA/ONC": "JASCO/VPFA/ONC", "SMRU": "SMRU", "ONC": "ONC",
                    "Orcasound": "Orca Sound", "SIO": "SIO", "SIMRES": "SIMRES", "DFO CRP": "DFO CRP",
                    "DFO WDLP": "DFO WDLP", "UAF": "UAF_NGOS"}
# Table 1 'Provider' -> 'Provider' column of Annotations.csv
TABLE_TO_CSV = {"JASCO/VPFA": "JASCO_VFPA", "JASCO/VPFA/ONC": "JASCO_VFPA_ONC", "SMRU": "SMRUConsulting", "ONC": "ONC",
                "Orca Sound": "OrcaSound", "SIO": "SIO", "SIMRES": "SIMRES", "DFO CRP": "DFO_CRP",
                "DFO WDLP": "DFO_WDLP", "UAF_NGOS": "UAF_NGOS"}


def _require(name: str):
    path = config.PAPER_DIR / name
    if not path.exists():
        raise FileNotFoundError(f"{path} is missing: run `python scripts/fetch_paper.py` first")
    return path


def table1() -> pd.DataFrame:
    """Table 1 exactly as printed in the paper (one row per deployment, provider/location filled down)."""
    return pd.read_csv(_require("table1.csv"), dtype=str, keep_default_na=False)


def context() -> dict[str, str]:
    return json.loads(_require("context.json").read_text(encoding="utf-8"))


def provider_sections() -> dict[str, dict]:
    """Table 1 provider name -> {'heading', 'intro', 'Deployment', 'Processing', 'Annotation'}."""
    out = {}
    for sec in json.loads(_require("providers.json").read_text(encoding="utf-8")):
        m = re.search(r"\(([^()]+)\)\s*$", sec["heading"])
        key = m.group(1) if m else sec["heading"]
        out[SECTION_TO_TABLE[key]] = sec
    return out


def section_text(table_provider: str) -> str:
    """Methods text for one provider (DFO sections also get the shared DFO introduction)."""
    sec = provider_sections()[table_provider]
    parts = [f"## {sec['heading']}", sec["intro"]]
    if table_provider.startswith("DFO"):
        parts.insert(1, context()["Fisheries & Oceans Canada (DFO) (intro)"])
    for name in ("Deployment", "Processing", "Annotation"):
        parts += [f"### {name}", sec.get(name, "")]
    return "\n".join(p for p in parts if p)
