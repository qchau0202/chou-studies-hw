"""Pure conversion: article HTML -> clean, deterministic Markdown (+ slug and hash)."""

import hashlib
import re
import unicodedata

from bs4 import BeautifulSoup
from markdownify import markdownify

from src.config import SLUG_MAX_LEN
from src.models import Article

_DROP_TAGS = ["script", "style", "noscript", "button", "form", "svg"]
_EMBED_TAGS = ["iframe", "video"]


def slugify(title: str) -> str:
    """Lowercase ASCII words joined by hyphens, at most SLUG_MAX_LEN chars."""
    ascii_title = unicodedata.normalize("NFKD", title).encode("ascii", "ignore").decode()
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_title.lower()).strip("-")
    return slug[:SLUG_MAX_LEN].rstrip("-") or "article"


def filename(article: Article) -> str:
    return f"{article.id}-{slugify(article.title)}.md"


def _code_language(el) -> str:
    """Use a `language-xxx` class as the fence hint, except Zendesk's placeholder `auto`."""
    code = el.find("code") or el
    for cls in code.get("class", []):
        if cls.startswith("language-") and cls != "language-auto":
            return cls.removeprefix("language-")
    return ""


def _clean(html: str) -> BeautifulSoup:
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup.find_all(_DROP_TAGS):
        tag.decompose()
    # Embedded videos would vanish in Markdown; keep them as plain links.
    for tag in soup.find_all(_EMBED_TAGS):
        src = str(tag.get("src") or "")
        if not src:
            tag.decompose()
            continue
        link = soup.new_tag("a", href="https:" + src if src.startswith("//") else src)
        link.string = str(tag.get("title") or "Video")
        tag.replace_with(link)
    return soup


def html_to_markdown(html: str) -> str:
    """Convert an article body to Markdown (headings, lists, code, tables, links kept)."""
    return markdownify(
        str(_clean(html)),
        heading_style="ATX",
        bullets="-",
        # Backslash breaks survive trailing-whitespace stripping in normalize().
        newline_style="BACKSLASH",
        code_language_callback=_code_language,
        escape_underscores=False,
        table_infer_header=True,
    )


def normalize(text: str) -> str:
    """Make output deterministic so the hash only changes when content does."""
    text = text.replace("\r\n", "\n").replace("\xa0", " ").replace("\u200b", "")
    text = "\n".join(line.rstrip() for line in text.split("\n"))
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip() + "\n"


def to_markdown(article: Article) -> str:
    """Full file: title, URL at top and bottom (so retrieved chunks carry a citation)."""
    url_line = f"Article URL: {article.url}"
    body = html_to_markdown(article.html)
    return normalize(f"# {article.title}\n\n{url_line}\n\n{body}\n\n---\n{url_line}\n")


def content_hash(markdown: str) -> str:
    return hashlib.sha256(markdown.encode("utf-8")).hexdigest()
