"""Fetch public articles from the Zendesk Help Center API."""

import logging
from collections.abc import Iterator
from itertools import islice

import requests
from tenacity import retry, retry_if_exception, stop_after_attempt, wait_exponential

from src.config import HTTP_MAX_ATTEMPTS, HTTP_TIMEOUT_S, ZENDESK_PAGE_SIZE
from src.models import Article

log = logging.getLogger(__name__)


def _is_transient(exc: BaseException) -> bool:
    """Retry network errors, 429 and 5xx; fail fast on other HTTP errors."""
    if isinstance(exc, requests.HTTPError):
        status = exc.response.status_code if exc.response is not None else 0
        return status == 429 or status >= 500
    return isinstance(exc, requests.ConnectionError | requests.Timeout)


@retry(
    retry=retry_if_exception(_is_transient),
    stop=stop_after_attempt(HTTP_MAX_ATTEMPTS),
    wait=wait_exponential(min=1, max=30),
    reraise=True,
)
def _get_page(session: requests.Session, url: str) -> dict:
    resp = session.get(url, timeout=HTTP_TIMEOUT_S)
    resp.raise_for_status()
    return resp.json()


def _iter_articles(session: requests.Session, url: str | None) -> Iterator[Article]:
    """Follow `next_page` links and yield published articles."""
    while url:
        page = _get_page(session, url)
        for raw in page["articles"]:
            if raw["draft"]:
                continue
            yield Article(
                id=raw["id"], title=raw["title"], url=raw["html_url"], html=raw["body"] or ""
            )
        url = page.get("next_page")


def fetch_articles(base_url: str, locale: str, limit: int | None = None) -> list[Article]:
    """Return published articles for `locale`; stop early after `limit` if given."""
    url = (
        f"{base_url.rstrip('/')}/api/v2/help_center/{locale}/articles.json"
        f"?per_page={ZENDESK_PAGE_SIZE}"
    )
    with requests.Session() as session:
        articles = list(islice(_iter_articles(session, url), limit))
    log.info("Fetched %d articles from Zendesk", len(articles))
    return articles
