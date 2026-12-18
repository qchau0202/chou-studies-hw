"""Daily sync entrypoint: fetch -> convert -> diff -> upload delta -> exit code."""

import argparse
import logging
import sys

from src.config import load_settings
from src.store import FileSearchStore
from src.sync import run_sync


def main() -> int:
    parser = argparse.ArgumentParser(description="Sync support articles into Gemini File Search.")
    parser.add_argument("--limit", type=int, default=None, help="Limit fetched articles (dev runs)")
    parser.add_argument("--prune", action="store_true", help="Delete remote docs no longer fetched")
    args = parser.parse_args()

    settings = load_settings(require_gemini=True)
    logging.basicConfig(
        level=settings.log_level,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    for noisy in ("httpx", "httpx2", "httpcore", "httpcore2"):
        logging.getLogger(noisy).setLevel(logging.WARNING)

    store = FileSearchStore(
        api_key=settings.gemini_api_key,
        store_name=settings.file_search_store_name,
    )
    result = run_sync(settings, store, limit=args.limit, prune_removed=args.prune)
    return 0 if result.ok else 1


if __name__ == "__main__":
    sys.exit(main())
