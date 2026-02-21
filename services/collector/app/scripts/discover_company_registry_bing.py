import argparse
from pathlib import Path

from app.registry.company_registry_tool import (
    BingWebSearchClient,
    discover_ats_hosts,
    write_csv,
)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--api-key", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--limit", type=int, default=50)
    args = parser.parse_args()

    out_path = Path(args.out).expanduser().resolve()

    client = BingWebSearchClient(api_key=args.api_key)
    queries = [
        "site:boards.greenhouse.io (engineer OR developer OR frontend OR fullstack) remote",
        "site:jobs.lever.co (frontend OR fullstack) remote",
        "site:jobs.ashbyhq.com (frontend OR full-stack) remote",
        "site:apply.workable.com (frontend OR full stack) remote",
    ]

    rows = discover_ats_hosts(client, queries, limit_per_query=args.limit)
    write_csv(str(out_path), rows)
    print(f"Wrote discovered rows to: {out_path}")


if __name__ == "__main__":
    main()
