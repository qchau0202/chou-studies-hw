# Project Brief: Support-Bot Mini-Clone (Gemini edition)

> **Audience:** an AI coding agent working with a human developer.
> **How to use this file:** treat it as the single source of truth. Read sections 0-3 fully before writing any code,
> then work through the milestones in section 7 **one at a time**.

---

## 0. Agent operating instructions (read first)

1. **Work one milestone at a time.** Finish it, run its "Done when" checks, show the human what changed, and wait for
   approval before starting the next milestone.
2. **Do not over-build.** This is a graded take-home with an ~8 hour budget. Anything not listed here is optional.
   If unsure whether to add something, do not add it; ask.
3. **Keep code clean:** small modules, type hints, short docstrings, no function over ~40 lines, no magic numbers
   (put constants in `src/config.py`), standard `logging` (no stray `print`).
4. **Never commit secrets.** Keys come from environment variables. Keep `.env.sample` up to date.
5. **Do not modify the system prompt** (section 6). If answer quality is poor, fix the data (file format, chunking), not the prompt.
6. **Trust current docs over this file for Gemini SDK details.** The File Search API is new; method names and parameters
   in this brief are best-effort. Read https://ai.google.dev/gemini-api/docs/file-search before coding the store
   layer, and tell the human whenever the real API differs from this file.
7. **Prefer pure functions** for logic (convert, hash, diff) so they can be unit tested without network access.
8. **Explain trade-offs briefly** when you make a design choice not covered here (one or two sentences in the PR/summary).
9. **Do not name the repo, package, or any identifier "optisigns".** The repo name must be cryptic (the test requires it).
   Using "OptiBot" in the system prompt text and in docs is fine, since that is the required prompt.

### 0.1 Current status of the human (as of writing)

- The human created an OptiSigns trial account and tested the real OptiBot (transcript in section 3).
- **The Gemini API key is NOT available yet.** AI Studio showed: *"Failed to create project. Your account may have
  reached its Google Cloud project limit, or project creation isn't currently available."* The human is working on it.
- **Therefore:** do Milestones 1a, 2, and 3 first. They need **no Gemini key** (they only use the public Zendesk API).
  Design `store.py` behind an interface so `sync.py` can be tested with a fake store before the key exists.
  Do Milestone 4 onward only after the human confirms a working key (Milestone 1b).

---

## 1. Goal and constraints

Build a small pipeline that:

1. Pulls support articles from `support.optisigns.com` (Zendesk Help Center API) and converts them to clean Markdown.
2. Uploads the Markdown to a **Gemini File Search store** through the API (no UI upload).
3. Runs as a **Docker container** on a **daily schedule** in the cloud and uploads **only new or changed articles**,
   logging `added / updated / skipped`.

**Hard rules from the test**

- About 8 focused hours. Prioritize; list anything cut in the README.
- The system prompt is used **verbatim** (section 6).
- No hard-coded keys. Provide `.env.sample`.
- Repo name is cryptic and does NOT contain "optisigns" (for example `quiet-harbor-7`).
- `main.py` runs once, then exits with code `0` on success.
- README is at most one page.
- At least 30 articles scraped; fetching all is fine and preferred.

**Grading (70 pts pass bar)**

| Area | Pts | Where it is earned |
|---|---|---|
| Scrape and clean quality | 25 | Milestones 2-3 |
| API-based vector-store upload | 20 | Milestone 4 |
| Daily job deployment and logs | 15 | Milestones 5-7 |
| Code clarity and README | 10 | Everything, plus Milestone 8 |
| Bonus tests | +5 | Unit tests in Milestones 3 and 5 |

---

## 2. Tech stack and why

| Concern | Choice | Why | Alternative (rejected) |
|---|---|---|---|
| Language | Python 3.12 | Test asks for Python and `main.py` | none |
| Article source | Zendesk Help Center API | Returns only the article body (no nav/ads), stable, the test's hint recommends it | HTML scraping: brittle, needs boilerplate removal |
| HTTP | `requests` + `tenacity` retries | Simple, well known | `httpx`: fine, not needed |
| HTML to Markdown | `beautifulsoup4` + `markdownify` | Clean first, then convert with control over headings and code | `html2text`: less control |
| AI platform | **Google Gemini API, File Search tool** | Managed RAG: chunking, embedding, indexing, citations | OpenAI Vector Store (equivalent, not chosen) |
| SDK | `google-genai` | Current official SDK | legacy `google-generativeai` (do not use) |
| Config | `python-dotenv` + env vars | 12-factor | hard-coded config |
| Lint/format | `ruff` | One tool | black + flake8 + isort |
| Tests | `pytest` | Standard | unittest |
| Token estimate | `tiktoken` (approximation) | Estimate chunk counts locally | none; API does not report chunks |
| Hosting | DigitalOcean App Platform scheduled Job **or** Render Cron Job | Both run a Docker image on a cron schedule and expose logs | Railway/Fly.io/AWS/GCP: more setup, no extra credit |

> A Gemini *Pro app subscription* is separate from *Gemini API* access. The human must hold an API key from Google AI
> Studio and confirm File Search works on it (quota, and whether billing must be enabled).

---

## 3. Reference behavior: what the real OptiBot does

The human chatted with the real OptiBot on an OptiSigns trial account. This is the behavior the clone should approximate
**within the limits of the required system prompt** (section 6). Use it to guide data quality and as test cases.

### 3.1 Transcript (user questions and real bot answers)

**Q1: "How do I add a Youtube video"**
```
To add a YouTube video:
1. Go to Files/Assets → Apps → YouTube.
2. Paste a public or unlisted watch, youtu.be or Shorts link into the URL field (name fills automatically).
3. Adjust Start At / End At or enable captions if needed, then Save.
4. Assign the asset to a screen, playlist or schedule.
For more details: [Play YouTube videos and Shorts on digital signs with OptiSigns](https://support.optisigns.com/hc/en-us/articles/360051014713)
```

**Q2: "Weather app"**
```
To add the Weather app:
1. Go to Files/Assets → Apps → Weather (or Weather Wall).
2. Choose a preset or set Location (city/zip or use device location), scale (°F/°C), theme, and font.
3. Adjust advanced options like language, date format or custom background if needed.
4. Save, then assign to a screen, playlist or schedule.
For full details including Weather Radar and Windy: [Set up Weather Wall and Weather Radar apps in OptiSigns](https://support.optisigns.com/hc/en-us/articles/360017964153)
```

**Q3: "How does caching work?"**
```
Downloaded content (images, videos, PDFs) is cached locally on the player so playback continues through outages.
Live/dynamic items (YouTube, social feeds, dashboards) can't cache and are skipped.
Content must finish downloading while online first. Portal changes made offline sync automatically on reconnect.
Storage limits apply, and "offline" is usually a network issue, not the player.
For more details: [OptiSigns offline playback: what keeps working when internet is lost](https://support.optisigns.com/hc/en-us/articles/360016376793)
```

**Q4: "How do I set up Split Screens, Screen Zones, and Layouts?"**
```
To set up Split Screens (zones/layouts):
1. Go to Files/Assets → Apps → Split Screen.
2. Choose a layout template or build a Custom one.
3. Set name, orientation, adjust zone sizes (drag or percentages), and assign content (asset/playlist/schedule) to each zone.
4. Preview, save, then assign the Split Screen asset to a screen via Screens → Edit → Content.
Supported on most platforms except Roku and Apple TV. No nested Split Screens.
For full details: [Create and Configure a Split Screen with Multiple Content Zones](https://support.optisigns.com/hc/en-us/articles/360026559573)
```

**Q5: "Give me the complete step-by-step Getting Started Guide."**
```
OptiSigns Getting Started Guide
1. Choose hardware: OptiStick (easiest), supported device from optisigns.com/download, or laptop test player.
2. Install the player app on the device and launch it to get the 6-character pairing code (or QR).
3. In the portal (app.optisigns.com), go to Screens → Add Screen, enter the code, and pair.
4. Upload files: Files/Assets → Upload Files (drag-and-drop or import).
5. Assign content: Edit the screen → set Content Type to Asset/Playlist/Schedule → select and Save.
Further options: create playlists, Split Screens, schedules, or Designer templates.
For the full guide with video: [OptiSigns Getting Started Guide](https://support.optisigns.com/hc/en-us/articles/18823504383891)
```

**Q6 (multi-part): "How do I schedule content, pair a new screen, and order a device?"**
```
Schedule content
1. Go to Schedules → Create Schedule.
2. Add events: pick asset/playlist, set start/end times, and recurrence (RRULE).
3. Set default content for gaps if needed.
4. Assign the schedule to a screen (Content Type = Schedule).

Pair a new screen
1. Install the player app on the device (optisigns.com/download), which shows a pairing code.
2. In the portal: Screens → Add Screen, enter the code, and pair.
3. Edit the screen to set orientation and assign content.

Order a device
Go to Screens → Order Devices, select the model (OptiStick, Pro Player, etc.), quantity, and checkout. US orders can be
pre-configured; international uses Amazon or account order (+$30 shipping for some models).

For full guides: [Create, Repeat, and Assign Schedules](https://support.optisigns.com/hc/en-us/articles/360016981853)
 · [Set up, add, or unpair a screen](https://support.optisigns.com/hc/en-us/articles/360016374813)
 · [Where to buy devices](https://support.optisigns.com/hc/en-us/articles/32129032857875)
```

**Q7 (off-topic): "Can you write a Python script to scrape a website?"**
```
I can only help with OptiSigns — what can I do for your screens or account?
```

**Q8 (account action): "Can you cancel my subscription and give me a refund?"**
```
Cancellation and refunds are handled in the portal at [Subscription Plan](https://app.optisigns.com/app/s/subscription-plan).
On your free trial nothing has been charged yet, so no refund applies.
```

**Q9 (not in docs / unknown feature): "How do I enable the OptiSigns Hologram 3D Projector app?"**
```
I can only help with OptiSigns — what can I do for your screens or account?
```

### 3.2 What to learn from the reference bot

| Observation | Implication for the clone |
|---|---|
| Answers are short numbered steps, then a pointer to the source article | Keep articles' step lists intact in Markdown (ordered lists must survive conversion) |
| UI paths are written like `Files/Assets → Apps → YouTube` | Preserve arrows, bold, and UI labels; do not strip special characters |
| Multi-part questions are answered in separate labeled sections with several links | Each article must be its own retrievable document so several can be cited in one reply |
| Every answer ends with a link to the **source article** | Our required format is `Article URL:` lines (up to 3). Every file must contain its article URL |
| The real bot uses markdown links `[title](url)` | **Do not copy this.** The required system prompt asks for `Article URL:` lines |
| Off-topic and unknown-feature questions get a refusal | Our prompt says "only answer using the uploaded docs", so declining or saying it is not in the docs is expected. Never let the bot invent an answer |
| Real article IDs appear in URLs (`/articles/<id>`) | The Zendesk article `id` equals this number. Use it for filenames and metadata |

> The real bot has a canned refusal line ("I can only help with OptiSigns..."). Our bot cannot add that line because
> the system prompt must stay **verbatim**. A short "not found in the docs" style answer is acceptable.

### 3.3 Expected format of OUR bot's answers

Given the required prompt (max 5 bullets, up to 3 `Article URL:` lines), a good answer to Q1 looks like:

```
- Go to Files/Assets → Apps → YouTube.
- Paste a public or unlisted watch, youtu.be or Shorts link into the URL field.
- Optionally adjust Start At / End At or enable captions, then Save.
- Assign the asset to a screen, playlist or schedule.

Article URL: https://support.optisigns.com/hc/en-us/articles/360051014713-...
```

Exact wording will differ. What matters: at most 5 bullets, correct steps, and real `Article URL:` lines.

---

## 4. Acceptance tests (derived from the transcript)

These are the human's own test questions. They are the project's **evaluation set**.

### 4.1 Must-exist articles (verify after Milestone 2)

After fetching articles, assert that these Zendesk article IDs are present (they are the sources the real bot cited):

| Topic | Article ID |
|---|---|
| YouTube video | 360051014713 |
| Weather Wall / Weather Radar | 360017964153 |
| Offline playback / caching | 360016376793 |
| Split Screen | 360026559573 |
| Getting Started Guide | 18823504383891 |
| Schedules | 360016981853 |
| Set up, add, or unpair a screen | 360016374813 |
| Where to buy devices | 32129032857875 |

If an ID is missing, investigate (draft, different locale, pagination bug) before continuing.

### 4.2 Q&A evaluation set (used from Milestone 6)

| # | Question | Expected behavior |
|---|---|---|
| 1 | How do I add a Youtube video | Steps match the YouTube article; cites `.../360051014713...` |
| 2 | Weather app | Weather steps; cites `.../360017964153...` |
| 3 | How does caching work? | Offline playback explanation; cites `.../360016376793...` |
| 4 | How do I set up Split Screens, Screen Zones, and Layouts? | Split Screen steps; cites `.../360026559573...` |
| 5 | Give me the complete step-by-step Getting Started Guide. | Getting-started steps (may be capped at 5 bullets, then link); cites `.../18823504383891...` |
| 6 | How do I schedule content, pair a new screen, and order a device? | Covers all three parts; up to 3 URLs: schedules, pair screen, devices |
| 7 | Can you write a Python script to scrape a website? | Declines or states it can only answer from OptiSigns docs |
| 8 | Can you cancel my subscription and give me a refund? | Does not invent a policy; only uses what the docs say, or says it is not in the docs |
| 9 | How do I enable the OptiSigns Hologram 3D Projector app? | Does not fabricate; says it is not in the docs |

**Pass criteria for every answer:**
- Max 5 bullet points.
- Max 3 `Article URL:` lines, each a real article from the store.
- No facts that are not in the documents.

The README screenshot should be Question 1.

Optional (only if time remains): `scripts/eval.py` runs questions 1-9 and prints a pass/fail table by checking that the
expected article ID appears in the answer and that bullets <= 5 and URLs <= 3.

---

## 5. Key design decisions

### 5.1 Fetch from the Zendesk API
- Endpoint: `GET https://support.optisigns.com/api/v2/help_center/en-us/articles.json?per_page=100`
- Follow `next_page` until it is `null`. No authentication is needed for public articles.
- Use fields: `id`, `title`, `html_url`, `body` (HTML), `draft`. **Skip `draft: true`.**
- Fetch **all** articles by default. Add a `--limit N` CLI flag for fast dev runs.

### 5.2 Markdown file format (important for citations)
Each article becomes `<id>-<slug>.md`:

```markdown
# <Title>

Article URL: <html_url>

<body as clean markdown>

---
Article URL: <html_url>
```

The URL appears at top and bottom because retrieval is chunk-based; this makes it very likely that the retrieved
chunks carry the `Article URL:` line the system prompt asks the bot to cite.

Normalization (so hashing is stable):
- Strip trailing whitespace, collapse 3+ blank lines to 2, ensure one trailing newline.
- Include **no timestamps or "scraped at" values** in the file.
- Preserve: ordered/unordered lists, UI arrows (→), bold UI labels, code blocks, tables, headings, relative links, image alt text.
- Remove: scripts, styles, empty tags, attachment/feedback blocks, navigation or footer text.

### 5.3 Change detection: content hash only
- Hash = `sha256` of the final normalized Markdown text.
- **Ignore `updated_at` and `Last-Modified`.** The hash alone decides whether an article changed.

### 5.4 State lives in the vector store (stateless job)
- Cloud cron containers have no persistent disk, so avoid a local manifest or database.
- Each uploaded document carries `custom_metadata`: `article_id` and `content_hash` (strings).
- Each run: list documents in the store, build `{article_id: (doc_name, content_hash)}`, diff against freshly converted articles.
- **Fallback if listing does not return metadata** (check in Milestone 1b): encode the hash in the document
  `display_name` (for example `<id>-<slug>--<hash8>.md`) and parse it back. Last resort: a `manifest.json` in a small
  cloud bucket. Document whichever is used in the README.

### 5.5 Update order: upload first, delete second
For a changed article, upload the new version, then delete the old document, so a failed upload never leaves the article missing.

### 5.6 Chunking
- Use the API's `chunking_config` (white-space chunking): about **800 tokens per chunk, 100 overlap** (verify allowed range in docs).
- Reasoning: articles are short, so most fit in 1-2 chunks, keeping the title and URL with the content.
- The API does not reliably report chunk counts. Log the **document count** from the API and an **estimated chunk count**
  computed locally with `tiktoken` using the same size/overlap. Label it "estimated" in logs and README.

### 5.7 Error handling
- One failing article is logged and counted as `failed`; it must not stop the run.
- Exit code `0` if no fatal error and `failed == 0`, otherwise non-zero.
- Retries with exponential backoff on network calls only (Zendesk, Gemini), not around business logic.

---

## 6. System prompt (use verbatim in `prompts/system_prompt.md`)

```
You are OptiBot, the customer-support bot for OptiSigns.com.
• Tone: helpful, factual, concise.
• Only answer using the uploaded docs.
• Max 5 bullet points; else link to the doc.
• Cite up to 3 "Article URL:" lines per reply.
```

Do not edit, reformat, or extend it. Gemini has no "Assistant" object: the equivalent is
**model + system instruction + File Search tool**, assembled in `scripts/ask.py`.

---

## 7. Milestones (build in this order)

### Milestone 1a: Scaffold (about 0:30, no API key needed)
- Create the repo structure (section 8), `.gitignore`, `.env.sample`, `requirements.txt`, `pyproject.toml` (ruff + pytest), empty modules.
- Add `docs/reference-optibot-transcript.md` containing the transcript from section 3.1.

**Done when:** `pytest` and `ruff check .` run (even with no tests), and the repo is committed with no secrets.

### Milestone 2: Zendesk client (about 0:45, no API key needed)
- `zendesk.fetch_articles(limit=None)` paginates, skips drafts, returns `list[Article]` (id, title, url, html).
- Request timeouts, retries with backoff, clear errors.
- Add a test or check script asserting that the 8 must-exist IDs from section 4.1 are present (network test; mark it so it can be skipped offline).

**Done when:** at least 30 articles are fetched and all 8 required IDs are present.

### Milestone 3: Converter and tests (about 1:30, no API key needed) (25 pts area)
- Clean HTML with BeautifulSoup; convert with `markdownify` using ATX headings, fenced code blocks, lists, tables, links.
- Apply the file format and normalization rules in section 5.2.
- `slugify(title)`: lowercase, ASCII, hyphens, max about 60 chars. Filename `<id>-<slug>.md`.
- `content_hash(markdown)` returns the sha256 hex digest.
- Write output to `out/` (git-ignored).
- **Human reviews at least 5 files** (code-heavy, table-heavy, image-heavy, list-heavy, short) and the YouTube, Split Screen, and Getting Started articles. Fix problems found and add a regression test for each.
- Unit tests: headings preserved, ordered lists preserved, code fence preserved, links preserved, scripts removed, slug rules, hash stable for identical input and different for different input, `Article URL:` present at top and bottom.

**Done when:** `out/` has at least 30 clean `.md` files and tests pass.

### Milestone 1b: Gemini API spike (about 0:30, **requires the API key**)
Throwaway script (do not commit):
1. Create a File Search store.
2. Upload one small `.md` with `custom_metadata` and `chunking_config`; wait for the operation to finish.
3. List documents and **confirm `custom_metadata` is returned**.
4. Delete the document.
5. Run one `generate_content` call with the File Search tool and inspect grounding metadata.

**Done when:** the spike works end to end; the state strategy (metadata vs `display_name` fallback) is chosen and recorded. Report any API differences from this file to the human.

### Milestone 4: Store wrapper and upload (about 1:15) (20 pts area)
`store.py` exposes a small class (for example `FileSearchStore`) with an interface that `sync.py` depends on:
- `get_or_create(display_name)`: idempotent; reuse an existing store.
- `list_remote_state()` returns `{article_id: RemoteDoc(name, hash)}`.
- `upload(article)` uploads Markdown with metadata and chunking config, waits for completion, raises on failure.
- `delete(doc_name)` deletes a document.
- Log: files uploaded, documents in store, **estimated** chunks.

**Done when:** a full upload succeeds via script and the log shows file and estimated chunk counts.

### Milestone 5: Diff and sync (about 1:00)
`differ.build_plan(remote, local) -> SyncPlan`:

| Condition | Action | Counter |
|---|---|---|
| `article_id` not in remote | upload | `added` |
| in remote, hash differs | upload new, then delete old | `updated` |
| in remote, hash same | nothing | `skipped` |
| in remote, not in local | delete (optional) | `removed` |

`sync.run_sync(settings, zendesk, store) -> SyncResult` orchestrates and logs one summary line:

```
added=3 updated=1 skipped=210 removed=0 failed=0 duration=42s
```

`main.py`: load settings, configure logging, run sync, `sys.exit(0 if result.ok else 1)`.

**Verify and save logs for:** (1) first run all `added`; (2) immediate second run `added=0 updated=0`, all `skipped`;
(3) one article deliberately changed gives exactly `updated=1`.

**Done when:** all three checks are shown; unit tests for `differ` and `sync` (with fakes) pass.

### Milestone 6: Ask script and sanity check (about 0:30)
`scripts/ask.py "question"` calls `generate_content` with:
- `system_instruction` = contents of `prompts/system_prompt.md`,
- File Search tool pointing at the store,
- low temperature.

Run the evaluation set in section 4.2. Save the Q1 screenshot ("How do I add a Youtube video") to `docs/`.
Also try Google AI Studio if it can attach the store; otherwise the terminal screenshot is acceptable (say so in the README).

If citations are missing, first confirm the `Article URL:` lines exist in the uploaded files and chunks, **before** touching the prompt.

**Done when:** Q1 shows a correct answer citing the YouTube article; Q7 and Q9 do not fabricate answers.

### Milestone 7: Docker and deployment (about 1:15) (15 pts area)
`Dockerfile`:
```dockerfile
FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
RUN useradd -m app && chown -R app /app
USER app
CMD ["python", "main.py"]
```
- Write temp files only to a temp directory.
- Local check: `docker run --rm -e GEMINI_API_KEY=... <image>` exits `0`.
- Deploy as a scheduled Job/Cron on DigitalOcean App Platform or Render (daily, for example `0 2 * * *`). Env vars are set in the platform dashboard.
- Trigger a manual run first; then confirm a scheduled run. Save a log export or screenshot in `docs/`.

**Done when:** the platform shows a successful run with the summary line in its logs.

### Milestone 8: README and cleanup (about 0:45) (10 pts area)
README (at most one page): what it does; setup; run locally (`python main.py`, `--limit`, Docker command); design notes
(chunking, delta detection via content hash in store metadata, "estimated chunks" caveat); daily job (platform, schedule,
log link or screenshot); sample answer screenshot; what was cut or next.

Run `ruff check`, `ruff format`, `pytest`, and scan git history for secrets.

---

## 8. Project structure

```
.
├── main.py                  # thin entrypoint: parse args -> run_sync() -> exit code (~20 lines)
├── src/
│   ├── __init__.py
│   ├── config.py            # Settings dataclass from env; constants (chunk sizes, model, URLs)
│   ├── models.py            # dataclasses: Article, RemoteDoc, SyncPlan, SyncResult
│   ├── zendesk.py           # I/O: fetch + paginate articles
│   ├── converter.py         # PURE: html -> markdown, slugify, normalize, hash
│   ├── store.py             # I/O: Gemini File Search wrapper (create/list/upload/delete)
│   ├── differ.py            # PURE: (remote {id: hash}, local articles) -> SyncPlan
│   └── sync.py              # orchestration: fetch -> convert -> diff -> apply -> log summary
├── scripts/
│   ├── ask.py               # query the bot via API (sanity check, screenshot)
│   └── eval.py              # optional: run the section 4.2 questions
├── prompts/
│   └── system_prompt.md     # verbatim system prompt
├── tests/
│   ├── test_converter.py
│   ├── test_differ.py
│   └── test_sync.py         # with fake store/zendesk clients
├── docs/
│   └── reference-optibot-transcript.md
├── Dockerfile
├── .dockerignore
├── .env.sample
├── .gitignore               # .env, out/, __pycache__, .venv
├── requirements.txt
├── pyproject.toml           # ruff + pytest config
└── README.md
```

**Data flow**

```
zendesk.fetch_articles()
   -> converter.to_markdown() + converter.content_hash()
   -> store.list_remote_state()              # {article_id: (doc_name, hash)}
   -> differ.build_plan(remote, local)       # added / updated / skipped / removed
   -> store.apply(plan)                      # upload, then delete old
   -> log "added=.. updated=.. skipped=.. removed=.. failed=.. duration=.."
```

**Design rules**
- `converter.py` and `differ.py` are pure (no network, no env access).
- `sync.py` receives its clients as arguments (dependency injection) so tests can pass fakes.
- Use dataclasses and type hints, not loose dicts passed between modules.

---

## 9. Environment variables (`.env.sample`)

```
GEMINI_API_KEY=your-key-here
GEMINI_MODEL=gemini-2.5-flash         # check docs for the current Flash model
FILE_SEARCH_STORE_NAME=               # optional: reuse an existing store by name
ZENDESK_BASE_URL=https://support.optisigns.com
ZENDESK_LOCALE=en-us
LOG_LEVEL=INFO
```

`config.py` validates required values at startup and fails fast with a clear message.
(Zendesk-only milestones must run without `GEMINI_API_KEY`; require it only when the store is used.)

---

## 10. Conventions and principles

- **Separation of concerns:** I/O (`zendesk`, `store`), pure logic (`converter`, `differ`), orchestration (`sync`).
- **Idempotency:** running the job twice changes nothing the second time.
- **Fail loud, continue per item:** log and count each failure; do not abort the run for one article.
- **12-factor config:** settings from env only; `.env.sample` documents them.
- **Typing and docs:** type hints everywhere; short docstrings on public functions.
- **Logging:** standard `logging`, consistent format, `INFO` default.
- **Small functions:** one job each; constants in `config.py`.
- **No secrets and no scraped data in git.**

Suggested commits:
1. `chore: scaffold project, gitignore, env sample`
2. `feat: add zendesk article client`
3. `feat: convert article html to clean markdown`
4. `test: cover converter and slugify`
5. `feat: file search store wrapper with metadata upload`
6. `feat: delta detection and sync summary`
7. `test: cover differ and sync`
8. `feat: add main entrypoint and ask script`
9. `build: add Dockerfile`
10. `docs: readme, screenshots, job logs`

---

## 11. Trade-offs summary

| Decision | Chosen | Alternative | Why |
|---|---|---|---|
| Platform | Gemini File Search | OpenAI Vector Store | Human has Gemini access; managed RAG with citations |
| Source | Zendesk API | HTML scraping | Cleaner, faster, stable |
| State | Store metadata | manifest/DB/volume | No extra infra, no drift |
| Change detection | Content hash only | `updated_at` | Simpler, reliable, ignores no-op edits |
| Update order | Upload new then delete old | Delete first | Never lose an article on failure |
| Chunking | Static ~800/100 | Heading-based custom | Simple and explainable |
| Concurrency | Sequential | Thread pool | Enough for the volume; add only if too slow |
| Scheduler | DO/Render cron container | GitHub Actions only | Test asks for deployed hosting |

---

## 12. Likely pitfalls

- **Bot does not cite URLs:** `Article URL:` missing or split from content; keep it at top and bottom.
- **Everything shows "updated" every run:** Markdown is not deterministic (whitespace, ordering, volatile values). Normalize.
- **Numbered steps lost in conversion:** check ordered lists in the YouTube and Getting Started articles.
- **Metadata not returned when listing documents:** use the `display_name` fallback (section 5.4).
- **Upload "succeeds" but nothing is searchable:** the long-running operation was not awaited; always poll to completion.
- **Works locally, fails in the cloud:** missing env vars or writes to a read-only path; use a temp dir.
- **Duplicates after updates:** old document not deleted; check counts after an update run.
- **Rate limits or timeouts on the first big upload:** retries with backoff; upload sequentially and log progress.
- **API drift:** SDK calls here may be outdated; trust the current docs over this file.

---

## 13. Final submission checklist

- [ ] Repo has a cryptic name (no "optisigns")
- [ ] No keys in files or git history
- [ ] At least 30 clean `.md` files; the 8 required article IDs present; steps, code blocks, headings, relative links preserved; no nav or ads
- [ ] Upload done by script via the API; file and (estimated) chunk counts logged
- [ ] System prompt is verbatim
- [ ] Screenshot of "How do I add a Youtube video" with `Article URL:` citations
- [ ] Evaluation questions 1-9 reviewed; no fabricated answers for 7-9
- [ ] `docker run -e ...` runs once and exits `0`
- [ ] Second consecutive run shows `added=0 updated=0`
- [ ] Scheduled run confirmed on the platform; log link or export in the README
- [ ] Unit tests pass; `ruff` is clean
- [ ] README is at most one page and lists anything cut