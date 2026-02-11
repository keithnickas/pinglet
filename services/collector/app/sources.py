from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, TypedDict, Literal, NotRequired


SourceType = Literal["greenhouse", "lever", "abbott"]  # we’ll add ashby next


class Source(TypedDict):
    type: SourceType
    token: NotRequired[str]
    company: str
    startUrl: NotRequired[str]
    queryParams: NotRequired[dict[str, Any]]
    searchText: NotRequired[str]
    keywords: NotRequired[str]  # for Abbott web scraper
    tenant: NotRequired[str]  # for Workday
    site: NotRequired[str]  # for Workday
    sites: NotRequired[List[str]]  # for Workday (alternative to site)
    locale: NotRequired[str]  # for Workday
    shards: NotRequired[List[str]]  # for Workday
    limit: NotRequired[int]  # for all fetchers
    enrich: NotRequired[int]  # for Abbott web scraper (how many to fetch details for)


SOURCES_PATH = Path(__file__).resolve().parent.parent / "sources.json"


def load_sources() -> list[dict]:
    if not SOURCES_PATH.exists():
        return []

    data = json.loads(SOURCES_PATH.read_text(encoding="utf-8"))
    sources = data.get("sources", [])
    out = []
    for s in sources:
        if "type" in s and "company" in s:
            out.append(s)  # keep all fields
    return out
