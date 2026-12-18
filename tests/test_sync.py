import threading

from src.config import Settings
from src.models import Article, LocalDoc, RemoteDoc
from src.sync import run_sync


class FakeStore:
    def __init__(self, fail_upload_ids: set[int] | None = None) -> None:
        self._lock = threading.Lock()
        self.docs: dict[int, RemoteDoc] = {}
        self.events: list[tuple[str, str]] = []
        self.fail_upload_ids = fail_upload_ids or set()
        self._seq = 0

    def get_or_create(self, display_name: str = "test") -> str:
        return f"fileSearchStores/{display_name}"

    def list_remote_state(self) -> dict[int, RemoteDoc]:
        with self._lock:
            return dict(self.docs)

    def upload(self, doc: LocalDoc) -> str:
        with self._lock:
            self.events.append(("upload", str(doc.article_id)))
            if doc.article_id in self.fail_upload_ids:
                raise RuntimeError(f"upload boom {doc.article_id}")
            self._seq += 1
            name = f"s/doc-{self._seq}"
            self.docs[doc.article_id] = RemoteDoc(name=name, content_hash=doc.content_hash)
            return name

    def delete(self, doc_name: str) -> None:
        with self._lock:
            self.events.append(("delete", doc_name))
            for aid, rdoc in list(self.docs.items()):
                if rdoc.name == doc_name:
                    del self.docs[aid]


def _settings(workers: int = 2) -> Settings:
    return Settings(
        zendesk_base_url="https://x.test",
        zendesk_locale="en-us",
        log_level="INFO",
        gemini_api_key="k",
        upload_workers=workers,
    )


def _article(aid: int, body: str) -> Article:
    return Article(id=aid, title=f"T{aid}", url=f"https://x.test/{aid}", html=f"<p>{body}</p>")


def test_sync_first_run_then_idempotent_second_run_then_single_update():
    store = FakeStore()
    articles = [_article(1, "one"), _article(2, "two"), _article(3, "three")]

    r1 = run_sync(_settings(), store, fetch_articles=lambda *_: articles)
    assert r1.ok and r1.added == 3 and r1.updated == 0 and r1.skipped == 0
    assert r1.estimated_chunks_uploaded >= 3

    r2 = run_sync(_settings(), store, fetch_articles=lambda *_: articles)
    assert r2.ok and r2.added == 0 and r2.updated == 0 and r2.skipped == 3

    store.events.clear()
    updated_articles = [_article(1, "one"), _article(2, "two-edited"), _article(3, "three")]
    r3 = run_sync(_settings(workers=1), store, fetch_articles=lambda *_: updated_articles)
    assert r3.ok and r3.added == 0 and r3.updated == 1 and r3.skipped == 2
    # Upload new version must happen BEFORE deleting the old document.
    assert store.events[0][0] == "upload" and store.events[1][0] == "delete"


def test_failed_update_keeps_old_doc_and_continues_other_items():
    store = FakeStore()
    initial = [_article(1, "one"), _article(2, "two")]
    run_sync(_settings(), store, fetch_articles=lambda *_: initial)
    old_doc_1 = store.docs[1]

    store.fail_upload_ids.add(1)
    changed = [_article(1, "one-v2"), _article(2, "two-v2")]
    res = run_sync(_settings(), store, fetch_articles=lambda *_: changed)

    assert not res.ok
    assert res.failed == 1
    assert res.updated == 1
    # Article 1's old document must still be present because its upload failed.
    assert store.docs[1] == old_doc_1


def test_limit_disables_pruning_safety_guard():
    store = FakeStore()
    run_sync(_settings(), store, fetch_articles=lambda *_: [_article(1, "a"), _article(2, "b")])
    res = run_sync(
        _settings(),
        store,
        fetch_articles=lambda *_: [_article(1, "a")],
        limit=1,
        prune_removed=True,
    )
    assert res.ok and res.removed == 0 and len(store.docs) == 2
