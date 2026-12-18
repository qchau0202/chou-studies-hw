"""Gemini File Search store wrapper (create/list/upload/delete) and local chunk estimator."""

import logging
import math
import tempfile
import time
from functools import lru_cache
from pathlib import Path
from typing import Any, Protocol

import tiktoken
from google import genai
from google.genai import errors, types
from tenacity import retry, retry_if_exception, stop_after_attempt, wait_exponential

from src.config import (
    CHUNK_MAX_TOKENS,
    CHUNK_OVERLAP_TOKENS,
    DEFAULT_STORE_DISPLAY_NAME,
    GEMINI_MAX_ATTEMPTS,
    STORE_LIST_PAGE_SIZE,
    STORE_POLL_INTERVAL_S,
    STORE_UPLOAD_TIMEOUT_S,
)
from src.models import LocalDoc, RemoteDoc

log = logging.getLogger(__name__)


class DocumentStore(Protocol):
    """Minimal store interface so sync.py can be unit-tested with fakes."""

    def get_or_create(self, display_name: str = DEFAULT_STORE_DISPLAY_NAME) -> str: ...

    def list_remote_state(self) -> dict[int, RemoteDoc]: ...

    def upload(self, doc: LocalDoc) -> str: ...

    def delete(self, doc_name: str) -> None: ...


@lru_cache(maxsize=1)
def _encoding() -> tiktoken.Encoding | None:
    try:
        return tiktoken.get_encoding("cl100k_base")
    except Exception:
        log.warning("tiktoken BPE cache unavailable; estimating chunks from word count")
        return None


def estimate_chunks(
    text: str,
    max_tokens: int = CHUNK_MAX_TOKENS,
    overlap: int = CHUNK_OVERLAP_TOKENS,
) -> int:
    """Estimate chunk count locally (the File Search API does not return chunk counts)."""
    if not text.strip():
        return 0
    enc = _encoding()
    tokens = len(enc.encode(text)) if enc is not None else len(text.split())
    if tokens <= max_tokens:
        return 1
    step = max(1, max_tokens - overlap)
    return 1 + math.ceil((tokens - max_tokens) / step)


def _is_transient(exc: BaseException) -> bool:
    """Retry 429, 5xx ServerError, and transient network drops."""
    if isinstance(exc, errors.ServerError):
        return True
    if isinstance(exc, errors.ClientError):
        return exc.code == 429
    return isinstance(exc, TimeoutError | ConnectionError)


_gemini_retry = retry(
    retry=retry_if_exception(_is_transient),
    stop=stop_after_attempt(GEMINI_MAX_ATTEMPTS),
    wait=wait_exponential(min=2, max=60),
    reraise=True,
)


def _parse_metadata(doc: Any) -> tuple[int, str] | None:
    """Extract (article_id, content_hash) from a Document's custom_metadata."""
    meta = {m.key: m.string_value for m in (doc.custom_metadata or []) if m.key}
    raw_id, digest = meta.get("article_id"), meta.get("content_hash")
    if not raw_id or not digest:
        return None
    try:
        return int(raw_id), digest
    except ValueError:
        return None


class FileSearchStore:
    """Stateless wrapper over a Gemini File Search store (state stored in custom_metadata)."""

    def __init__(
        self,
        api_key: str = "",
        store_name: str = "",
        client: Any = None,
    ) -> None:
        if client is None and not api_key:
            raise ValueError("api_key is required when client is not provided")
        self._client = client if client is not None else genai.Client(api_key=api_key)
        self._store_name = store_name

    @property
    def store_name(self) -> str:
        if not self._store_name:
            raise RuntimeError("Store not initialized; call get_or_create() first")
        return self._store_name

    @_gemini_retry
    def get_or_create(self, display_name: str = DEFAULT_STORE_DISPLAY_NAME) -> str:
        """Reuse an existing store (by resource name or display_name) or create one."""
        stores = self._client.file_search_stores
        if self._store_name:
            existing = stores.get(name=self._store_name)
            self._store_name = existing.name or self._store_name
            log.info("Using configured store %s (%s)", self._store_name, existing.display_name)
            return self._store_name

        for store in stores.list(config=types.ListFileSearchStoresConfig(page_size=20)):
            if store.display_name == display_name and store.name:
                self._store_name = store.name
                log.info("Reusing existing store %s (%s)", self._store_name, display_name)
                return self._store_name

        created = stores.create(config=types.CreateFileSearchStoreConfig(display_name=display_name))
        if not created.name:
            raise RuntimeError("Gemini API returned a FileSearchStore without a name")
        self._store_name = created.name
        log.info("Created new store %s (%s)", self._store_name, display_name)
        return self._store_name

    @_gemini_retry
    def list_remote_state(self) -> dict[int, RemoteDoc]:
        """List documents in the store and map article_id -> RemoteDoc(name, content_hash)."""
        state: dict[int, RemoteDoc] = {}
        pager = self._client.file_search_stores.documents.list(
            parent=self.store_name,
            config=types.ListDocumentsConfig(page_size=STORE_LIST_PAGE_SIZE),
        )
        for doc in pager:
            parsed = _parse_metadata(doc)
            if parsed is None or not doc.name:
                log.warning("Skipping document without valid metadata: %s", doc.name)
                continue
            article_id, digest = parsed
            if article_id in state:
                log.warning(
                    "Duplicate remote doc for article %d (%s); keeping latest", article_id, doc.name
                )
            state[article_id] = RemoteDoc(name=doc.name, content_hash=digest)
        log.info("Listed %d tracked documents in store %s", len(state), self.store_name)
        return state

    @_gemini_retry
    def _start_upload(self, file_path: Path, doc: LocalDoc) -> Any:
        config = types.UploadToFileSearchStoreConfig(
            display_name=doc.filename,
            mime_type="text/markdown",
            custom_metadata=[
                types.CustomMetadata(key="article_id", string_value=str(doc.article_id)),
                types.CustomMetadata(key="content_hash", string_value=doc.content_hash),
            ],
            chunking_config=types.ChunkingConfig(
                white_space_config=types.WhiteSpaceConfig(
                    max_tokens_per_chunk=CHUNK_MAX_TOKENS,
                    max_overlap_tokens=CHUNK_OVERLAP_TOKENS,
                )
            ),
        )
        return self._client.file_search_stores.upload_to_file_search_store(
            file=file_path,
            file_search_store_name=self.store_name,
            config=config,
        )

    @_gemini_retry
    def _get_operation(self, operation: Any) -> Any:
        return self._client.operations.get(operation)

    def _wait_for_operation(self, operation: Any, label: str) -> Any:
        deadline = time.monotonic() + STORE_UPLOAD_TIMEOUT_S
        while not operation.done:
            if time.monotonic() >= deadline:
                raise TimeoutError(f"Timed out waiting for upload of {label}")
            time.sleep(STORE_POLL_INTERVAL_S)
            operation = self._get_operation(operation)
        if getattr(operation, "error", None):
            raise RuntimeError(f"Upload failed for {label}: {operation.error}")
        return operation

    def upload(self, doc: LocalDoc) -> str:
        """Upload one Markdown document via a temp directory and wait until indexed."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            path = Path(tmp_dir) / doc.filename
            path.write_text(doc.markdown, encoding="utf-8")
            op = self._start_upload(path, doc)
        op = self._wait_for_operation(op, doc.filename)
        response = getattr(op, "response", None)
        doc_name = str(getattr(response, "document_name", "") or "")
        log.info(
            "Uploaded %s (estimated_chunks=%d)",
            doc.filename,
            estimate_chunks(doc.markdown),
        )
        return doc_name

    @_gemini_retry
    def delete(self, doc_name: str) -> None:
        """Delete a document (and its indexed chunks) from the store."""
        self._client.file_search_stores.documents.delete(
            name=doc_name,
            config=types.DeleteDocumentConfig(force=True),
        )
        log.info("Deleted document %s", doc_name)
