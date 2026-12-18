import pytest

from src import zendesk
from src.config import load_settings

PAGE_1 = "https://x.test/api/v2/help_center/en-us/articles.json?per_page=100"
PAGE_2 = "https://x.test/page2"


def _raw(id_: int, draft: bool = False) -> dict:
    return {"id": id_, "title": f"T{id_}", "html_url": f"u{id_}", "body": None, "draft": draft}


@pytest.fixture
def fake_pages(monkeypatch):
    pages = {
        PAGE_1: {"articles": [_raw(1), _raw(2, draft=True)], "next_page": PAGE_2},
        PAGE_2: {"articles": [_raw(3), _raw(4)], "next_page": None},
    }
    calls = []

    def fake_get_page(session, url):
        calls.append(url)
        return pages[url]

    monkeypatch.setattr(zendesk, "_get_page", fake_get_page)
    return calls


def test_follows_pagination_and_skips_drafts(fake_pages):
    articles = zendesk.fetch_articles("https://x.test/", "en-us")
    assert [a.id for a in articles] == [1, 3, 4]
    assert articles[0].html == ""  # null body becomes empty string
    assert fake_pages == [PAGE_1, PAGE_2]


def test_limit_stops_before_next_page(fake_pages):
    articles = zendesk.fetch_articles("https://x.test", "en-us", limit=1)
    assert [a.id for a in articles] == [1]
    assert fake_pages == [PAGE_1]


# Sources the real OptiBot cited (PLAN.md section 4.1).
REQUIRED_IDS = {
    360051014713,
    360017964153,
    360016376793,
    360026559573,
    18823504383891,
    360016981853,
    360016374813,
    32129032857875,
}


@pytest.mark.network
def test_live_fetch_has_required_articles():
    s = load_settings()
    articles = zendesk.fetch_articles(s.zendesk_base_url, s.zendesk_locale)
    assert len(articles) >= 30
    assert REQUIRED_IDS <= {a.id for a in articles}
