import json
from pathlib import Path
from .models_core import CandidateProfile

DEFAULT_PROFILE_PATH = (
    Path(__file__).resolve().parents[1] / "config" / "candidate_profile.json"
)


def load_candidate_profile(path: str | None = None) -> CandidateProfile:
    p = Path(path) if path else DEFAULT_PROFILE_PATH
    data = json.loads(p.read_text(encoding="utf-8"))
    return CandidateProfile(**data)
