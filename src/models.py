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
