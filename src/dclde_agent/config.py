"""Paths and settings. Values come from the environment or the .env file in the repo root (see .env.example)."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _load_dotenv() -> None:
    env = ROOT / ".env"
    if env.exists():
        for line in env.read_text(encoding="utf-8-sig").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_dotenv()

DATA = ROOT / "data"
PAPER_DIR = DATA / "paper"                      # text of the dataset paper (scripts/fetch_paper.py, not in git)
DB_PATH = DATA / "dclde.sqlite"                 # annotations + deployments (python -m dclde_agent.db)
DEPLOYMENTS_CSV = DATA / "deployments.csv"      # deployment table checked by hand against the paper (reference)
TESTSET = DATA / "testset.jsonl"
RESULTS = ROOT / "results"

ANNOTATIONS_CSV = Path(os.environ.get("DCLDE_ANNOTATIONS", DATA / "Annotations.csv"))
PAPER_URL = "https://www.nature.com/articles/s41597-025-05281-5"

LLM_BASE_URL = os.environ.get("LLM_BASE_URL", "http://localhost:11434/v1")
LLM_MODEL = os.environ.get("LLM_MODEL", "qwen3-8b-ctx8k")  # qwen3:8b with an 8k context, see ollama/Modelfile
LLM_API_KEY = os.environ.get("LLM_API_KEY", "ollama")
# "none" turns qwen3's thinking off on Ollama >= 0.40 (the old "/no_think" tag is ignored); empty = do not send
LLM_REASONING = os.environ.get("LLM_REASONING", "none")
LLM_SEED = int(os.environ.get("LLM_SEED", "0"))
PHOENIX_ENDPOINT = os.environ.get("PHOENIX_ENDPOINT", "http://localhost:6006/v1/traces")
