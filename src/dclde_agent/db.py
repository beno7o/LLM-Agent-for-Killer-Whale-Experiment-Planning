"""Data layer: the collated DCLDE 2027 annotation CSV and the deployment table in one SQLite file.

Run: python -m dclde_agent.db          (re-run after data/deployments.csv changes)
"""
import sqlite3

import pandas as pd

from dclde_agent import config

COLUMNS = {  # CSV column -> SQLite column
    "Soundfile": "soundfile", "Dataset": "dataset", "Provider": "provider", "ClassSpecies": "class_species",
    "KW": "kw", "KW_certain": "kw_certain", "Ecotype": "ecotype", "AnnotationLevel": "annotation_level",
    "FileBeginSec": "begin_s", "FileEndSec": "end_s", "LowFreqHz": "low_hz", "HighFreqHz": "high_hz",
    "UTC": "utc", "FileOk": "file_ok",
}


def load_annotations(path=config.ANNOTATIONS_CSV) -> pd.DataFrame:
    a = pd.read_csv(path, usecols=list(COLUMNS)).rename(columns=COLUMNS)
    a["duration_s"] = (a.end_s - a.begin_s).round(4)
    a["utc"] = pd.to_datetime(a.utc, errors="coerce", format="mixed").dt.strftime("%Y-%m-%d %H:%M:%S")
    a["kw_certain"] = a.kw_certain.astype("Int64")
    return a


def connect() -> sqlite3.Connection:
    if not config.DB_PATH.exists():
        raise FileNotFoundError(f"{config.DB_PATH} is missing: run `python -m dclde_agent.db` first")
    con = sqlite3.connect(f"file:{config.DB_PATH.as_posix()}?mode=ro", uri=True)  # tools only read
    con.row_factory = sqlite3.Row
    return con


def build() -> None:
    a = load_annotations()
    config.DATA.mkdir(exist_ok=True)
    with sqlite3.connect(config.DB_PATH) as con:
        a.to_sql("annotations", con, if_exists="replace", index=False)
        con.execute("CREATE INDEX IF NOT EXISTS idx_ann_dataset ON annotations(dataset)")
        con.execute("CREATE INDEX IF NOT EXISTS idx_ann_class ON annotations(dataset, class_species)")
        if config.DEPLOYMENTS_CSV.exists():
            pd.read_csv(config.DEPLOYMENTS_CSV).to_sql("deployments", con, if_exists="replace", index=False)
    print(f"{len(a):,} annotations, {a.dataset.nunique()} deployments -> {config.DB_PATH}")
    print("deployment table:", "loaded" if config.DEPLOYMENTS_CSV.exists() else "not yet (Part 1)")


if __name__ == "__main__":
    build()
