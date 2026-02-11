import argparse
from pathlib import Path

from app.registry.company_registry_tool import enrich_registry


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--in", dest="in_csv", required=True)
    parser.add_argument("--out", dest="out_csv", required=True)
    args = parser.parse_args()

    in_path = Path(args.in_csv).expanduser().resolve()
    out_path = Path(args.out_csv).expanduser().resolve()

    enrich_registry(str(in_path), str(out_path))
    print(f"Wrote enriched registry to: {out_path}")


if __name__ == "__main__":
    main()
