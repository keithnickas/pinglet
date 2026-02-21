from __future__ import annotations

import json
from typing import Any, Dict, List, Optional


def extract_jsonld_objects(html: str) -> List[Dict[str, Any]]:
    """
    Extract JSON-LD <script type="application/ld+json"> blocks from HTML.
    Returns a list of parsed JSON objects (dicts).
    """
    out: List[Dict[str, Any]] = []
    marker = 'type="application/ld+json"'
    idx = 0

    while True:
        idx = html.find(marker, idx)
        if idx == -1:
            break
        start = html.find(">", idx)
        end = html.find("</script>", start)
        if start == -1 or end == -1:
            break

        raw = html[start + 1 : end].strip()
        idx = end + 9

        if not raw:
            continue

        try:
            data = json.loads(raw)
        except Exception:
            continue

        # JSON-LD can be a dict or list of dicts
        if isinstance(data, list):
            for item in data:
                if isinstance(item, dict):
                    out.append(item)
        elif isinstance(data, dict):
            out.append(data)

    return out


def find_jobposting(jsonlds: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """
    Return the first JSON-LD object that looks like a schema.org JobPosting.
    """
    for obj in jsonlds:
        t = obj.get("@type")
        if t == "JobPosting":
            return obj
        # Sometimes it's a graph container
        if (
            t in ("@graph", None)
            and "@graph" in obj
            and isinstance(obj["@graph"], list)
        ):
            for g in obj["@graph"]:
                if isinstance(g, dict) and g.get("@type") == "JobPosting":
                    return g
    return None
