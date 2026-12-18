"""Data types passed between modules."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Article:
    id: int
    title: str
    url: str
    html: str
