"""Data types passed between modules."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Article:
    id: int
    title: str
    url: str
    html: str


@dataclass(frozen=True)
class LocalDoc:
    article_id: int
    filename: str
    markdown: str
    content_hash: str


@dataclass(frozen=True)
class RemoteDoc:
    name: str
    content_hash: str


@dataclass(frozen=True)
class UpdateOp:
    local: LocalDoc
    remote: RemoteDoc


@dataclass(frozen=True)
class SyncPlan:
    to_add: list[LocalDoc]
    to_update: list[UpdateOp]
    skipped: int
    to_remove: list[RemoteDoc]


@dataclass(frozen=True)
class SyncResult:
    added: int
    updated: int
    skipped: int
    removed: int
    failed: int
    estimated_chunks_uploaded: int
    duration_s: float

    @property
    def ok(self) -> bool:
        return self.failed == 0
