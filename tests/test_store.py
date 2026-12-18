from pathlib import Path
from types import SimpleNamespace

import pytest

from src.config import CHUNK_MAX_TOKENS, CHUNK_OVERLAP_TOKENS, load_settings
from src.models import LocalDoc, RemoteDoc
from src.store import FileSearchStore, estimate_chunks


def _meta(**pairs: str) -> list[SimpleNamespace]:
    return [SimpleNamespace(key=k, string_value=v) for k, v in pairs.items()]


class FakeOperations:
    def __init__(self, ops: list[SimpleNamespace]) -> None:
        self._ops = list(ops)

    def get(self, op: SimpleNamespace) -> SimpleNamespace:
        return self._ops.pop(0)


class FakeDocuments:
    def __init__(self, docs: list[SimpleNamespace] | None = None) -> None:
        self._docs = docs or []
        self.deleted: list[tuple[str, bool]] = []

    def list(self, *, parent: str, config=None) -> list[SimpleNamespace]:
        return list(self._docs)

    def delete(self, *, name: str, config=None) -> None:
        self.deleted.append((name, bool(getattr(config, "force", False))))


class FakeStoresAPI:
    def __init__(
        self,
        stores: list[SimpleNamespace] | None = None,
        docs: list[SimpleNamespace] | None = None,
        upload_op: SimpleNamespace | None = None,
    ) -> None:
        self._stores = list(stores or [])
        self.documents = FakeDocuments(docs)
        self._upload_op = upload_op or SimpleNamespace(
            done=True,
            error=None,
            response=SimpleNamespace(document_name="stores/1/documents/d1"),
        )
        self.created: list[str] = []
        self.uploads: list[dict] = []

    def get(self, *, name: str) -> SimpleNamespace:
        return SimpleNamespace(name=name, display_name="existing")

    def list(self, *, config=None) -> list[SimpleNamespace]:
        return list(self._stores)

    def create(self, *, config=None) -> SimpleNamespace:
        display_name = getattr(config, "display_name", "")
        self.created.append(display_name)
        return SimpleNamespace(name="fileSearchStores/new-1", display_name=display_name)

    def upload_to_file_search_store(self, *, file: Path, file_search_store_name: str, config=None):
        self.uploads.append(
            {
                "exists_during_call": Path(file).exists(),
                "content": Path(file).read_text(encoding="utf-8"),
                "store": file_search_store_name,
                "config": config,
            }
        )
        return self._upload_op


def _fake_client(stores_api: FakeStoresAPI, ops: list[SimpleNamespace] | None = None):
    return SimpleNamespace(file_search_stores=stores_api, operations=FakeOperations(ops or []))


def test_estimate_chunks():
    assert estimate_chunks("") == 0
    assert estimate_chunks("hello world") == 1
    big = " ".join(["token"] * 1200)
    chunks = estimate_chunks(big, max_tokens=512, overlap=64)
    assert chunks >= 3


def test_get_or_create_reuses_by_display_name():
    api = FakeStoresAPI(
        stores=[SimpleNamespace(name="fileSearchStores/abc", display_name="my-store")]
    )
    store = FileSearchStore(client=_fake_client(api))
    assert store.get_or_create("my-store") == "fileSearchStores/abc"
    assert api.created == []


def test_get_or_create_creates_when_missing():
    api = FakeStoresAPI(stores=[])
    store = FileSearchStore(client=_fake_client(api))
    assert store.get_or_create("fresh-store") == "fileSearchStores/new-1"
    assert api.created == ["fresh-store"]


def test_get_or_create_uses_configured_store_name():
    api = FakeStoresAPI()
    store = FileSearchStore(store_name="fileSearchStores/pinned", client=_fake_client(api))
    assert store.get_or_create("ignored") == "fileSearchStores/pinned"
    assert api.created == []


def test_list_remote_state_parses_metadata_and_skips_invalid():
    docs = [
        SimpleNamespace(
            name="s/documents/1",
            custom_metadata=_meta(article_id="101", content_hash="h1"),
        ),
        SimpleNamespace(name="s/documents/2", custom_metadata=[]),
        SimpleNamespace(
            name="s/documents/3",
            custom_metadata=_meta(article_id="not-an-int", content_hash="h3"),
        ),
    ]
    store = FileSearchStore(store_name="s", client=_fake_client(FakeStoresAPI(docs=docs)))
    assert store.list_remote_state() == {101: RemoteDoc(name="s/documents/1", content_hash="h1")}


def test_upload_polls_and_sends_metadata_and_chunking(monkeypatch):
    monkeypatch.setattr("src.store.STORE_POLL_INTERVAL_S", 0.0)
    pending = SimpleNamespace(done=False, error=None, response=None)
    finished = SimpleNamespace(
        done=True,
        error=None,
        response=SimpleNamespace(document_name="s/documents/doc-99"),
    )
    api = FakeStoresAPI(upload_op=pending)
    store = FileSearchStore(store_name="s", client=_fake_client(api, ops=[finished]))

    doc = LocalDoc(article_id=42, filename="42-hi.md", markdown="# Hi\n", content_hash="abc")
    assert store.upload(doc) == "s/documents/doc-99"
    assert len(api.uploads) == 1
    up = api.uploads[0]
    assert up["exists_during_call"] is True
    assert up["content"] == "# Hi\n"
    cfg = up["config"]
    meta = {m.key: m.string_value for m in cfg.custom_metadata}
    assert meta == {"article_id": "42", "content_hash": "abc"}
    assert cfg.chunking_config.white_space_config.max_tokens_per_chunk == CHUNK_MAX_TOKENS
    assert cfg.chunking_config.white_space_config.max_overlap_tokens == CHUNK_OVERLAP_TOKENS


def test_upload_raises_on_operation_error():
    failed = SimpleNamespace(done=True, error={"message": "boom"}, response=None)
    api = FakeStoresAPI(upload_op=failed)
    store = FileSearchStore(store_name="s", client=_fake_client(api))
    doc = LocalDoc(article_id=1, filename="1-x.md", markdown="x", content_hash="h")
    with pytest.raises(RuntimeError, match="boom"):
        store.upload(doc)


def test_delete_uses_force_true():
    api = FakeStoresAPI()
    store = FileSearchStore(store_name="s", client=_fake_client(api))
    store.delete("s/documents/old-1")
    assert api.documents.deleted == [("s/documents/old-1", True)]


def test_load_settings_require_gemini_and_api_key_fallback(monkeypatch):
    monkeypatch.setattr("src.config.load_dotenv", lambda: False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("API_KEY", raising=False)
    with pytest.raises(ValueError, match="GEMINI_API_KEY"):
        load_settings(require_gemini=True)

    monkeypatch.setenv("API_KEY", "fallback-key")
    assert load_settings(require_gemini=True).gemini_api_key == "fallback-key"
