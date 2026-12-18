"""Project constants and settings loaded from the environment."""

import os
from dataclasses import dataclass

from dotenv import load_dotenv

ZENDESK_PAGE_SIZE = 100
HTTP_TIMEOUT_S = 30
HTTP_MAX_ATTEMPTS = 4
SLUG_MAX_LEN = 60


@dataclass(frozen=True)
class Settings:
    zendesk_base_url: str
    zendesk_locale: str
    log_level: str


def load_settings() -> Settings:
    """Read settings from env (and `.env` if present)."""
    load_dotenv()
    return Settings(
        zendesk_base_url=os.getenv("ZENDESK_BASE_URL", "https://support.optisigns.com"),
        zendesk_locale=os.getenv("ZENDESK_LOCALE", "en-us"),
        log_level=os.getenv("LOG_LEVEL", "INFO"),
    )
