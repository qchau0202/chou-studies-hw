"""Project constants and settings loaded from the environment."""

import os
from dataclasses import dataclass

from dotenv import load_dotenv

ZENDESK_PAGE_SIZE = 100
HTTP_TIMEOUT_S = 30
HTTP_MAX_ATTEMPTS = 4
SLUG_MAX_LEN = 60

DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"
DEFAULT_STORE_DISPLAY_NAME = "support-kb-store"
# Gemini File Search caps white-space chunk size at 512 tokens (verified in Milestone 1b).
CHUNK_MAX_TOKENS = 512
CHUNK_OVERLAP_TOKENS = 64
STORE_LIST_PAGE_SIZE = 20
STORE_POLL_INTERVAL_S = 2.0
STORE_UPLOAD_TIMEOUT_S = 180.0
GEMINI_MAX_ATTEMPTS = 5
DEFAULT_UPLOAD_WORKERS = 4


@dataclass(frozen=True)
class Settings:
    zendesk_base_url: str
    zendesk_locale: str
    log_level: str
    gemini_api_key: str = ""
    gemini_model: str = DEFAULT_GEMINI_MODEL
    file_search_store_name: str = ""
    file_search_store_display_name: str = DEFAULT_STORE_DISPLAY_NAME
    upload_workers: int = DEFAULT_UPLOAD_WORKERS


def _parse_workers(raw: str | None) -> int:
    if not raw:
        return DEFAULT_UPLOAD_WORKERS
    workers = int(raw)
    if workers < 1:
        raise ValueError("UPLOAD_WORKERS must be >= 1")
    return workers


def load_settings(require_gemini: bool = False) -> Settings:
    """Read settings from env (and `.env` if present). Fail fast if Gemini key is required."""
    load_dotenv()
    api_key = os.getenv("GEMINI_API_KEY") or os.getenv("API_KEY") or ""
    if require_gemini and not api_key:
        raise ValueError("Missing GEMINI_API_KEY (or API_KEY) environment variable")
    return Settings(
        zendesk_base_url=os.getenv("ZENDESK_BASE_URL", "https://support.optisigns.com"),
        zendesk_locale=os.getenv("ZENDESK_LOCALE", "en-us"),
        log_level=os.getenv("LOG_LEVEL", "INFO"),
        gemini_api_key=api_key,
        gemini_model=os.getenv("GEMINI_MODEL") or DEFAULT_GEMINI_MODEL,
        file_search_store_name=os.getenv("FILE_SEARCH_STORE_NAME", "").strip(),
        file_search_store_display_name=(
            os.getenv("FILE_SEARCH_STORE_DISPLAY_NAME") or DEFAULT_STORE_DISPLAY_NAME
        ),
        upload_workers=_parse_workers(os.getenv("UPLOAD_WORKERS")),
    )
