# Support Knowledge-Base Sync & RAG Assistant

Scrapes all published support articles (399) from Zendesk Help Center into clean, deterministic Markdown and syncs only new or changed articles into a **Google Gemini File Search** store via API. Runs daily in Docker via GitHub Actions and includes an interactive CLI (`scripts/ask.py`) grounded on the store with the required verbatim system prompt.

## Setup

- Python 3.12+ (or Docker) and a [Google AI Studio](https://aistudio.google.com) API key.

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.sample .env   # set GEMINI_API_KEY
```

## Run Locally & Docker

```bash
# Sync all articles (or --limit 30 for a fast dev run); exits 0 on success
python main.py
python main.py --limit 30

# Query the assistant (interactive CLI with 1-9 presets, or one-shot)
python scripts/ask.py
python scripts/ask.py "How do I add a YouTube video?"

# Export Markdown locally to out/ for inspection
python scripts/export_markdown.py --limit 30

# Docker (accepts GEMINI_API_KEY or API_KEY; runs once and exits 0)
docker build -t kb-sync .
docker run --rm -e GEMINI_API_KEY=... kb-sync
docker run --rm -e API_KEY=... kb-sync main.py --limit 30

# Offline tests & lint
pytest -q -m "not network"
ruff check .
```

## Design Notes

- **Chunking:** Gemini File Search `white_space_config` with **`512` tokens/chunk and `64` token overlap** (`512` is the API's enforced upper bound; most articles fit in 1–5 chunks while keeping the `Article URL:` header/footer attached).
- **Estimated chunks:** The File Search API does not return chunk counts, so logs report exact API document counts (`docs_in_store`) alongside locally computed `tiktoken` (`cl100k_base`) **estimated** chunk counts (`estimated_chunks`, with an offline word-count fallback).
- **Stateless delta sync:** Each Markdown file is normalized and hashed (`sha256`), then stored in Gemini `custom_metadata` (`article_id`, `content_hash`). Each run lists remote metadata, diffs in memory, and uploads only `added` / `updated` articles (uploading new before deleting old, 4-worker pool). Initial run: `added=399 failed=0 estimated_chunks=1631`; immediate re-run: `added=0 updated=0 skipped=399`.

## Daily Scheduled Job & Logs

- **Platform & schedule:** [GitHub Actions (`daily-sync.yml`)](https://github.com/qchau0202/chou-studies-hw/actions/workflows/daily-sync.yml) builds and runs the `Dockerfile` daily at `02:00 UTC` (`0 2 * * *`) plus manual `workflow_dispatch`. Chosen over DigitalOcean/Render to avoid payment-card pre-auth holds while exposing direct public log URLs.
- **Last verified run:** `added=0 updated=0 skipped=399 removed=0 failed=0 estimated_chunks=0 docs_in_store=399 duration=8.0s`

![Daily scheduled job run logs](docs/daily-job-run.jpg)

## Sample Assistant Answer

*(Google AI Studio does not expose API-created File Search stores in its Playground UI, so the sanity check is demonstrated via `scripts/ask.py` using the verbatim prompt in `prompts/system_prompt.md`.)*

![Sample answer with cited URL](docs/sample-answer.png)

## Trade-offs / What Was Cut

- **Deletion pruning is opt-in (`--prune`):** Disabled by default and always blocked under `--limit` to prevent partial runs from wiping the store.
- **No web UI:** Kept to a clean CLI (`scripts/ask.py`) within the 8-hour scope.
