import csv
from dataclasses import dataclass
from typing import List, NotRequired
from pathlib import Path
import os


@dataclass
class Company:
    name: str
    ats_type: str
    ats_slug: str = ""
    careers_url: str = ""
    search_keywords: str = ""
    search_limit: int = 100
    priority_weight: float = 1.0


def load_registry(csv_path: str) -> List[Company]:
    # Resolve the path: prefer the given path (relative to CWD),
    # otherwise try relative to the package `app` directory.
    p = Path(csv_path)
    tried = [str(p)]

    if not p.is_absolute() and not p.exists():
        # loader.py is in app/registry; app root is parent of this file's parent
        module_root = Path(__file__).resolve().parent.parent
        candidate = module_root / csv_path
        tried.append(str(candidate))
        if candidate.exists():
            p = candidate

    if not p.exists():
        raise FileNotFoundError(f"Could not find registry CSV. Tried: {tried}")

    with open(p, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        out: List[Company] = []
        for r in reader:
            out.append(
                Company(
                    name=(r.get("name") or "").strip(),
                    ats_type=(r.get("ats_type") or "").strip(),
                    ats_slug=(r.get("ats_slug") or "").strip(),
                    careers_url=(r.get("careers_url") or "").strip(),
                    search_keywords=(r.get("search_keywords") or "").strip(),
                    search_limit=int(r.get("search_limit") or 100),
                    priority_weight=float(r.get("priority_weight") or 1.0),
                )
            )
        return out
