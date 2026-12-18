"""Fetch articles and write them as Markdown files (for local review).

Usage: python scripts/export_markdown.py [--limit N] [--out out]
"""

import argparse
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src import converter, zendesk  # noqa: E402
from src.config import load_settings  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--out", type=Path, default=Path("out"))
    args = parser.parse_args()

    settings = load_settings()
    logging.basicConfig(level=settings.log_level, format="%(levelname)s %(name)s: %(message)s")
    articles = zendesk.fetch_articles(
        settings.zendesk_base_url, settings.zendesk_locale, args.limit
    )
    args.out.mkdir(parents=True, exist_ok=True)
    for article in articles:
        (args.out / converter.filename(article)).write_text(converter.to_markdown(article))
    logging.info("Wrote %d Markdown files to %s", len(articles), args.out)


if __name__ == "__main__":
    main()
