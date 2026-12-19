# Implementation Strategy & Requirements Traceability

> **Living document.** Updated whenever any design choice, API constraint, milestone status, or
> deliverable changes. Maps every requirement from `OptiSigns_-_Fullstack_Intern_Take-Home_Test.pdf`
> to the exact code, tests, and verified evidence in this repository.

---

## 1. Current Status Overview

| Milestone | Scope | Status | Verification |
|---|---|---|---|
| **1a** | Project scaffold, `.gitignore`, `.env.sample`, `pyproject.toml`, verbatim prompt, reference transcript | Done | `ruff check .` clean, git initialized without `.env` |
| **1b** | Gemini File Search API spike (create, upload + metadata, list, `generate_content`, delete) | Done | Confirmed `custom_metadata` persists, max chunk size is `512`, default model is `gemini-3.5-flash-lite` |
| **2** | Zendesk Help Center API client (`src/zendesk.py`) | Done | Fetched **399** published articles; all 8 reference IDs verified (`pytest -m network`) |
| **3** | Pure HTML → Markdown converter (`src/converter.py`) & `out/` export | Done | 399 `.md` files byte-identical across consecutive exports; 14 unit tests pass |
| **4** | Gemini File Search store wrapper (`src/store.py`) + chunk estimator | Done | 9 unit tests + live 3-article create/reuse/upload/list/delete smoke test passed |
| **5** | Pure differ (`src/differ.py`), concurrent sync (`src/sync.py`), `main.py`, 3-run delta check | Done | 31 offline tests + Pyright `0 errors`; full production sync `added=399 failed=0 estimated_chunks=1631` (`771.4s`) → 2nd run `added=0 updated=0 skipped=399` (`14.8s`) |
| **6** | Query CLI (`scripts/ask.py` one-shot + interactive UI), 9-question eval, Q1 screenshot in `docs/` | Done (awaiting user screenshot) | All 9 eval questions passed on 399-doc store (`supportkbstore-amu1a3nkeuyr`); interactive CLI with `1-9` presets ready for video demo |
| **7** | `Dockerfile` (`ENTRYPOINT ["python"]`, `CMD ["main.py"]`) + daily GitHub Actions cron & logs | In Progress (Docker verified; first Actions run pending user secrets + push) | `docker build` (`34.4s` on `python:3.12-slim`) + both `docker run` modes exited `0` (`skipped=399` in `15.9s`); zero `.env` in `/app` |
| **8** | Concise `README.md` (≤ 1 page), final lint/test/secret audit | Pending | — |

---

## 2. Requirements Mapping (PDF → Implementation)

### Part 0 — Warm-up
- **Trial account & real OptiBot behavior:** Completed and recorded in [`docs/reference-optibot-transcript.md`](reference-optibot-transcript.md) (9 Q&A pairs covering standard how-to, multi-part, off-topic, account-action, and non-existent feature queries).
- **AI platform:** Google Gemini API (`google-genai` SDK) with managed File Search store. API key loaded strictly from `.env` / environment variables (`.env` is gitignored; template in [`.env.sample`](../.env.sample)).

### Part 1 — Scrape ⇒ Markdown (25 pts)
| PDF Requirement | Strategy & Implementation | Current State / Evidence |
|---|---|---|
| Pull ≥ 30 articles from `support.optisigns.com` | Public Zendesk Help Center API (`GET /api/v2/help_center/en-us/articles.json?per_page=100`), follows `next_page`, skips `draft: true`, retries transient HTTP `429`/`5xx`/timeouts with `tenacity`. Supports `--limit N` for fast dev runs. | **Done** (`src/zendesk.py`). Fetches all **399** published articles; `tests/test_zendesk.py` asserts ≥ 30 articles and all 8 real-bot source IDs. |
| Convert each article to clean Markdown (`<slug>.md`) | Pure pipeline in `src/converter.py`: BeautifulSoup strips `script`, `style`, `noscript`, `button`, `form`, `svg`; turns `iframe`/`video` embeds into `[Video](url)` links; `markdownify` outputs ATX headings, fenced code blocks (drops Zendesk's bogus `language-auto`), ordered/nested lists, tables, and image alt+URLs. Filename: `<id>-<slug>.md` (ASCII, max 60 chars). | **Done** (`src/converter.py`, `scripts/export_markdown.py`). 399 files exported to `out/` (gitignored). |
| Preserve relative links, code blocks, headings; remove nav/ads | Zendesk API returns article body HTML without site nav/ads. Relative `#anchor` and `/hc/...` links, UI arrows (`→`), bold labels, and `\` line breaks are preserved. Deterministic whitespace normalization (`\r\n` → `\n`, NBSP/ZWSP cleanup, max 2 consecutive newlines, single trailing newline) with zero volatile timestamps. | **Done**. Two consecutive full exports verified byte-identical (`diff -rq`). 14 unit tests in `tests/test_converter.py`. |
| Citation durability | Every file includes `Article URL: <html_url>` both immediately under `# <Title>` and after a `---` footer so retrieved chunks reliably retain the citation line. | **Done** (`src/converter.py:to_markdown`). |

### Part 2 — AI Assistant & Programmatic Vector Store (20 pts)
| PDF Requirement | Strategy & Implementation | Current State / Evidence |
|---|---|---|
| Mandatory API upload (no UI drag-and-drop) | `FileSearchStore.upload()` in `src/store.py` writes each `.md` into `tempfile.TemporaryDirectory()` and calls `client.file_search_stores.upload_to_file_search_store(...)`, polling `client.operations.get(op)` to completion. | **Done** (`src/store.py`). Full 399/399 upload succeeded (`added=399 failed=0 estimated_chunks=1631 docs_in_store=399 duration=771.4s`, store `fileSearchStores/supportkbstore-amu1a3nkeuyr`). |
| Verbatim system prompt | Stored untouched in [`prompts/system_prompt.md`](../prompts/system_prompt.md) (exact 5 lines from PDF). Quality issues are fixed via Markdown formatting and chunking, never by editing the prompt. | **Done**. Passed verbatim as `system_instruction` in Milestone 1b spike (and Milestone 6 `scripts/ask.py`). |
| Chunking strategy (explained in README) | White-space chunking via `ChunkingConfig(white_space_config=WhiteSpaceConfig(max_tokens_per_chunk=512, max_overlap_tokens=64))`. **API discovery (Milestone 1b):** Gemini File Search enforces `0 < max_tokens_per_chunk <= 512` (800 was rejected with `400 INVALID_ARGUMENT`). `512 / 64` fits most short articles in 1–5 chunks while preserving overlap context. | **Done** (`src/config.py`, `src/store.py`). |
| Log files & chunks embedded | File Search API does not return chunk counts. We log exact `docs_in_store` / `added` / `updated` counts from the API plus **estimated** chunk counts computed locally via `tiktoken` (`cl100k_base`) using the same `(512, 64)` window, with an automatic word-count fallback if the BPE file cannot be downloaded offline. | **Done** (`src/store.py:estimate_chunks`, `src/sync.py`). Always labeled `estimated_chunks`. |
| Model & sanity check screenshot ("How do I add a YouTube video?") | **API discovery (Milestone 1b):** `gemini-2.5-flash` returned `404 NOT_FOUND` for new accounts; switched default to `gemini-3.5-flash-lite`. `scripts/ask.py` supports both one-shot queries and an interactive CLI menu (`1-9` sample shortcuts, `/samples`, `/quit`, citation highlighting, `503`/`429` retries, `temperature=0.0`). | **Done (screenshot pending user capture)**. All 9 eval questions passed on the 399-doc store (Q1–Q6 & Q8 accurate with real article URLs; Q7 refuses Python scraper; Q9 confirms no Hologram 3D app). |

### Part 3 — Deploy Scraper as Daily Job (15 pts)
| PDF Requirement | Strategy & Implementation | Current State / Evidence |
|---|---|---|
| Wrap scraper-uploader in `main.py` | Thin CLI entrypoint (`main.py`) parsing `--limit` and `--prune`, configuring logging (suppressing noisy `httpx2` INFO spam), running `sync.run_sync()`, and exiting `0` iff `failed == 0` else `1`. | **Done** (`main.py`). |
| Detect new/updated articles & upload only the delta | Stateless architecture (no local DB/volume required for cloud cron containers): `sha256` hash of normalized Markdown is stored in Gemini `custom_metadata` (`article_id`, `content_hash`). On each run, `list_remote_state()` fetches remote `{article_id: RemoteDoc}`, `differ.build_plan()` computes `to_add / to_update / skipped / to_remove`. Updates **upload new first, delete old second** so failed uploads never leave an article missing. Pruning is opt-in (`--prune`) and hard-disabled whenever `--limit` is passed. | **Done** (`src/differ.py`, `src/sync.py`). Verified on 3-run temp test (`added=5` → `skipped=5` → `updated=1`) **and** full production store (`added=399` / `771.4s` → 2nd run `added=0 updated=0 skipped=399` / `14.8s`, exit `0`). |
| Upload concurrency | Benchmarked 4-worker `ThreadPoolExecutor` (`DEFAULT_UPLOAD_WORKERS = 4`, configurable via `UPLOAD_WORKERS`) on 8 real articles: `2.09s/doc` (`16.7s` total, `0` errors) vs ~`12s/doc` sequential. Cuts full 399-article initial sync from ~75 min to ~14 min; daily delta runs finish in seconds. | **Done** (`src/sync.py`, `src/config.py`). |
| Per-item fault tolerance & retries | `tenacity` exponential backoff wraps only external network calls (Zendesk `429`/`5xx`, Gemini `429`/`5xx`/network drops). A single failing article logs an exception and increments `failed` without aborting remaining items. | **Done** (`src/zendesk.py`, `src/store.py`, `src/sync.py`). |
| Log counts: `added`, `updated`, `skipped` | Single structured summary line per run: `added=.. updated=.. skipped=.. removed=.. failed=.. estimated_chunks=.. docs_in_store=.. duration=..s`. | **Done** (`src/sync.py`). |
| Dockerize (`docker run -e API_KEY=... main.py` exits `0`) | `python:3.12-slim`, non-root `app` user, `PYTHONUNBUFFERED=1`, copies only `requirements.txt`, `main.py`, `src/`, `prompts/` (zero risk of `.env` leaking into image). `ENTRYPOINT ["python"]` + `CMD ["main.py"]` supports `docker run <img>`, `docker run <img> main.py`, and `docker run <img> main.py --limit 5`. `src/config.py` accepts both `GEMINI_API_KEY` and `API_KEY`. | **Done** (`Dockerfile`, `.dockerignore`). Verified locally: `docker build` `34.4s`, `docker run --rm --env-file .env kb-sync` exited `0` (`skipped=399`, `15.9s`), `docker run ... kb-sync main.py --limit 5` exited `0` (`11.4s`). |
| Schedule once/day on cloud hosting + link/artifact of logs | GitHub Actions workflow (`.github/workflows/daily-sync.yml`): `cron: "0 2 * * *"` + manual `workflow_dispatch`, builds the same `Dockerfile` and runs `docker run --rm -e GEMINI_API_KEY -e FILE_SEARCH_STORE_NAME kb-sync`. Secrets live in repo Actions secrets; `contents: read` permission, 30-min timeout, no overlapping runs. Each run has a public log URL for `README.md`. Chosen over DigitalOcean/Render: both require a payment method (DO placed card pre-auth holds), Actions is \$0 with no card. | **In Progress** (workflow committed; needs `GEMINI_API_KEY` + `FILE_SEARCH_STORE_NAME` secrets and a first manual run). |

---

## 3. Deliverables & Grading Coverage (70 pts Pass Bar)

| Grading Area | Weight | Target Artifacts & Quality Gate |
|---|---|---|
| Scrape & clean quality | 25 pts | `src/zendesk.py`, `src/converter.py`, `tests/test_zendesk.py`, `tests/test_converter.py`, deterministic 399-file export |
| API-based vector-store upload | 20 pts | `src/store.py`, `tests/test_store.py`, full programmatic upload log with file + estimated chunk counts |
| Daily job deployment & logs | 15 pts | `main.py`, `src/differ.py`, `src/sync.py`, `Dockerfile`, `.github/workflows/daily-sync.yml` + public Actions run log link in `README.md` |
| Code clarity + README (≤ 1 page) | 10 pts | Pure/I/O separation, dataclasses, type hints (`pyright` 0 errors, `ruff` clean), concise `README.md` |
| Bonus tests | +5 pts | 31 offline unit tests (`converter`, `zendesk`, `store`, `differ`, `sync`) + 1 live `network` test |

**Hard Submission Rules Checklist:**
- [ ] GitHub repo has a **cryptic name** with no `"optisigns"` (local folder is `opti-homework`, store display name is `support-kb-store`).
- [ ] No API keys in files or git history (`.env` gitignored; `.env.sample` maintained).
- [ ] Decide before final submission whether `docs/PLAN.md` and `docs/STRATEGY.md` stay in the repo or are removed/scrubbed so the repo does not surface under `"optisigns"` searches.
- [ ] `README.md` stays ≤ 1 page with setup, local run, Docker command, chunking/delta notes, daily job log link/screenshot, and Q1 screenshot.

---

## 4. Architecture & Data Flow

```text
Zendesk Help Center API (399 published articles)
  └─ src/zendesk.py      [I/O + retries]  -> list[Article]
  └─ src/converter.py    [PURE]           -> list[LocalDoc(id, filename, markdown, sha256)]
  └─ src/store.py        [I/O + retries]  -> dict[int, RemoteDoc(name, sha256)] via custom_metadata
  └─ src/differ.py       [PURE]           -> SyncPlan(to_add, to_update, skipped, to_remove)
  └─ src/sync.py         [Orchestration]  -> 4-worker ThreadPoolExecutor (upload new -> delete old)
  └─ main.py             [CLI Entrypoint] -> summary log + exit(0 if failed == 0 else 1)
```

---

## 5. Video Demo Procedure (~2–3 min)

1. **Scrape & Clean Markdown:** Run `python scripts/export_markdown.py --limit 5 --out /tmp/demo_out` and open `out/360051014713-*.md` to show clean headings, lists, links, no nav/ads, and top/bottom `Article URL:` lines.
2. **Idempotent Delta Sync:** Show `.env.sample` + `prompts/system_prompt.md`, then run `python main.py` live to show `added=0 updated=0 skipped=399 removed=0 failed=0` (~15s, exit `0`).
3. **Interactive Bot CLI:** Launch `python scripts/ask.py`, enter `1` (YouTube), `6` (multi-part schedule/pair/order), and `7` or `9` (off-topic / unknown feature refusal). Capture Q1 terminal screenshot into `docs/sample-answer.png`.
4. **Docker, Daily Job & Tests:** Run `docker run --rm -e GEMINI_API_KEY=... <image>` (exit `0`), open the GitHub **Actions → daily-sync** run log showing the summary line, and run `pytest -q -m "not network"`.

---

## 6. Change & Decision Log

- **2026-12-18 (M1a–M3):** Established Zendesk API (399 articles, all 8 reference IDs verified) + BeautifulSoup/markdownify converter with deterministic output; fixed `bs4` 4.15 attribute typing (`Pyright` 0 errors) and configured `[tool.pyright]` / `[tool.pyrefly]` in `pyproject.toml`.
- **2026-12-18 (M1b):** Verified Gemini File Search `custom_metadata` persists on `documents.list()`. Adapted to two live API constraints vs original brief: (1) chunk size capped at **`512` tokens** (using `512 / 64` instead of `800 / 100`), (2) default model changed from `gemini-2.5-flash` (404 for new users) to **`gemini-3.5-flash-lite`**.
- **2026-12-18 (M4):** Implemented `FileSearchStore` with temp-dir-only uploads, operation polling, `force=True` deletes, `5xx`/`429` exponential backoff, `API_KEY` env fallback, and offline word-count fallback in `estimate_chunks()` when `tiktoken` cannot reach OpenAI's blob storage.
- **2026-12-18 (M5):** Benchmarked 4-worker `ThreadPoolExecutor` on 8 real articles (`16.7s`, `2.09s/doc`, `0` errors) and adopted `DEFAULT_UPLOAD_WORKERS = 4` in `src/sync.py`. Added hard safety guard disabling `--prune` whenever `--limit` is set. Verified all 3 live delta runs (`added=5` → `skipped=5` in `1.6s` → `updated=1`, `docs_in_store=5`).
- **2026-12-18 (M6):** Completed full 399-article upload to `fileSearchStores/supportkbstore-amu1a3nkeuyr` (`added=399 failed=0 estimated_chunks=1631`, `771.4s`) and verified immediate 2nd run (`added=0 updated=0 skipped=399`, `14.8s`). Built `scripts/ask.py` (one-shot + interactive CLI UI with `1–9` presets, `temperature=0.0`, `503`/`429` retries) and verified all 9 evaluation questions against the live 399-doc store.
- **2026-12-19 (M7):** Built and verified `Dockerfile` (`python:3.12-slim`, non-root `app`, `ENTRYPOINT ["python"]`, `CMD ["main.py"]`). Both default and explicit `main.py --limit 5` runs exited `0` (`15.9s` / `11.4s`); confirmed `/app` contains no `.env` or dev files. Ready for daily scheduling.
- **2026-12-19 (M7):** Switched hosting from DigitalOcean to **GitHub Actions** after DO required a payment method and placed repeated card pre-auth holds. Added `.github/workflows/daily-sync.yml` (daily `0 2 * * *` + manual trigger, builds and runs the same Docker image, secrets via repo Actions secrets). No app code changed.
