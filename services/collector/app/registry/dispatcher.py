from typing import List

from app.models import JobSummary
from app.registry.loader import Company
from app.collectors import greenhouse, lever, abbott_search, ashby


def _fetch_greenhouse(c: Company) -> List[JobSummary]:
    return greenhouse.fetch(board_token=c.ats_slug, company_name=c.name)

def _fetch_lever(c: Company) -> List[JobSummary]:
    return lever.fetch(company_slug=c.ats_slug, company_name=c.name)

def _fetch_phenom_ssr(c: Company) -> List[JobSummary]:
    # keywords/limit can come from config later; keep defaults for now
    return abbott_search.fetch(
        company_name=c.name,
        careers_url=c.careers_url,
        keywords="",
        limit=200,
    )
    
def _fetch_ashby(c: Company) -> List[JobSummary]:
    return ashby.fetch(board_token=c.ats_slug, company_name=c.name) 

# ATS types you currently support
SUPPORTED_ATS = {
    "greenhouse": _fetch_greenhouse,
    "lever": _fetch_lever,
    "phenom_ssr": _fetch_phenom_ssr,
    "ashby": _fetch_ashby,
}

# ATS types that REQUIRE a slug to function
SLUG_REQUIRED = {
    "greenhouse",
    "lever",
    "ashby",
    "workable",
}
URL_REQUIRED = {"phenom_ssr"}


def is_crawlable(c: Company) -> bool:
    """
    Determines whether a company can be collected right now.
    Keeps this logic out of the runner.
    """
    if c.ats_type not in SUPPORTED_ATS:
        return False
    if c.ats_type in SLUG_REQUIRED and not c.ats_slug:
        return False
    if c.ats_type in URL_REQUIRED and not c.careers_url:
        return False
    return True


def collect_for_company(c: Company) -> List[JobSummary]:
    """
    Dispatch to correct collector based on ats_type.
    Assumes is_crawlable() already checked.
    """
    fn = SUPPORTED_ATS.get(c.ats_type)
    try:
        return fn(c)
    except Exception as e:
        print(f"[collect] failed for {c.name} ({c.ats_type}): {e}")
        return []
