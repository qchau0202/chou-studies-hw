"""Orchestrate fetch -> convert -> diff -> concurrent delta upload -> summary log."""

import logging
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed

from src import converter, differ, zendesk
from src.config import Settings
from src.models import Article, LocalDoc, SyncPlan, SyncResult, UpdateOp
from src.store import DocumentStore, estimate_chunks

log = logging.getLogger(__name__)

ArticleFetcher = Callable[[str, str, int | None], list[Article]]


def prepare_docs(articles: list[Article]) -> list[LocalDoc]:
    """Convert raw articles into normalized Markdown documents with content hashes."""
    docs: list[LocalDoc] = []
    for article in articles:
        md = converter.to_markdown(article)
        docs.append(
            LocalDoc(
                article_id=article.id,
                filename=converter.filename(article),
                markdown=md,
                content_hash=converter.content_hash(md),
            )
        )
    return docs


def _add_one(store: DocumentStore, doc: LocalDoc) -> int:
    store.upload(doc)
    return estimate_chunks(doc.markdown)


def _update_one(store: DocumentStore, op: UpdateOp) -> int:
    # Upload new version first so a failed upload never leaves the article missing.
    store.upload(op.local)
    store.delete(op.remote.name)
    return estimate_chunks(op.local.markdown)


def _remove_one(store: DocumentStore, doc_name: str) -> int:
    store.delete(doc_name)
    return 0


def _apply_plan(
    store: DocumentStore,
    plan: SyncPlan,
    workers: int,
) -> tuple[int, int, int, int, int]:
    """Run adds, updates, and removals concurrently; log and count per-item failures."""
    added = updated = removed = failed = est_chunks = 0
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(_add_one, store, d): ("add", d.filename) for d in plan.to_add}
        futures.update(
            {
                pool.submit(_update_one, store, op): ("update", op.local.filename)
                for op in plan.to_update
            }
        )
        futures.update(
            {pool.submit(_remove_one, store, r.name): ("remove", r.name) for r in plan.to_remove}
        )
        for fut in as_completed(futures):
            kind, label = futures[fut]
            try:
                chunks = fut.result()
            except Exception:
                log.exception("Failed to %s %s", kind, label)
                failed += 1
                continue
            est_chunks += chunks
            if kind == "add":
                added += 1
            elif kind == "update":
                updated += 1
            else:
                removed += 1
    return added, updated, removed, failed, est_chunks


def run_sync(
    settings: Settings,
    store: DocumentStore,
    fetch_articles: ArticleFetcher = zendesk.fetch_articles,
    limit: int | None = None,
    prune_removed: bool = False,
) -> SyncResult:
    """Fetch articles, diff against remote store metadata, upload only the delta."""
    t0 = time.monotonic()
    articles = fetch_articles(settings.zendesk_base_url, settings.zendesk_locale, limit)
    local_docs = prepare_docs(articles)
    store.get_or_create(settings.file_search_store_display_name)
    remote = store.list_remote_state()

    # Never prune on partial (--limit) runs or we would wipe the rest of the store.
    plan = differ.build_plan(remote, local_docs, prune_removed=prune_removed and limit is None)
    log.info(
        "Sync plan: add=%d update=%d skip=%d remove=%d (workers=%d)",
        len(plan.to_add),
        len(plan.to_update),
        plan.skipped,
        len(plan.to_remove),
        settings.upload_workers,
    )
    added, updated, removed, failed, est_chunks = _apply_plan(store, plan, settings.upload_workers)
    duration = time.monotonic() - t0
    result = SyncResult(
        added=added,
        updated=updated,
        skipped=plan.skipped,
        removed=removed,
        failed=failed,
        estimated_chunks_uploaded=est_chunks,
        duration_s=duration,
    )
    log.info(
        "added=%d updated=%d skipped=%d removed=%d failed=%d "
        "estimated_chunks=%d docs_in_store=%d duration=%.1fs",
        result.added,
        result.updated,
        result.skipped,
        result.removed,
        result.failed,
        result.estimated_chunks_uploaded,
        len(remote) + result.added - result.removed,
        result.duration_s,
    )
    return result
