#!/usr/bin/env python3
import argparse
import json
import sys
from pathlib import Path

from dotenv import load_dotenv


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

load_dotenv(ROOT / ".env")

from core.prompt_library.refresh import refresh_prompt_library
from core.prompt_library.source_loader import validate_source_packs


def main() -> int:
    parser = argparse.ArgumentParser(description="Refresh the Velocity Prompt Library.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--validate-sources", action="store_true", help="Validate source registry JSON and exit.")
    mode.add_argument("--dry-run", action="store_true", help="Collect and generate without writing storage files.")
    mode.add_argument("--write", action="store_true", help="Write entries, evidence, run reports, and state files.")
    parser.add_argument("--limit-sources", type=int, default=None, help="Limit how many enabled sources are processed.")
    parser.add_argument("--source", default=None, help="Process one source id.")
    args = parser.parse_args()

    if args.validate_sources:
        print(json.dumps(validate_source_packs(), indent=2, sort_keys=True))
        return 0

    run = refresh_prompt_library(
        dry_run=not args.write,
        limit_sources=args.limit_sources,
        source_id=args.source,
    )
    print(run.model_dump_json(indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
