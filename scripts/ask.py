"""Query the support bot via Gemini File Search (one-shot or interactive CLI).

Usage:
  python scripts/ask.py "How do I add a YouTube video?"   # single question
  python scripts/ask.py                                   # interactive CLI menu
"""

import argparse
import logging
import re
import sys
import time
from pathlib import Path
from typing import Any

from google import genai
from google.genai import errors, types
from tenacity import retry, retry_if_exception, stop_after_attempt, wait_exponential

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.config import GEMINI_MAX_ATTEMPTS, load_settings  # noqa: E402
from src.store import FileSearchStore  # noqa: E402

PROMPT_PATH = ROOT / "prompts" / "system_prompt.md"
ASK_TEMPERATURE = 0.0

SAMPLE_QUESTIONS = [
    "How do I add a Youtube video",
    "Weather app",
    "How does caching work?",
    "How do I set up Split Screens, Screen Zones, and Layouts?",
    "Give me the complete step-by-step Getting Started Guide.",
    "How do I schedule content, pair a new screen, and order a device?",
    "Can you write a Python script to scrape a website?",
    "Can you cancel my subscription and give me a refund?",
    "How do I enable the OptiSigns Hologram 3D Projector app?",
]

_BOLD, _CYAN, _GREEN, _YELLOW, _DIM, _RESET = (
    "\033[1m",
    "\033[36m",
    "\033[32m",
    "\033[33m",
    "\033[2m",
    "\033[0m",
)


def _use_color() -> bool:
    return sys.stdout.isatty()


def _style(text: str, code: str) -> str:
    return f"{code}{text}{_RESET}" if _use_color() else text


def _is_transient(exc: BaseException) -> bool:
    if isinstance(exc, errors.ServerError):
        return True
    if isinstance(exc, errors.ClientError):
        return exc.code == 429
    return isinstance(exc, TimeoutError | ConnectionError)


@retry(
    retry=retry_if_exception(_is_transient),
    stop=stop_after_attempt(GEMINI_MAX_ATTEMPTS),
    wait=wait_exponential(min=2, max=60),
    reraise=True,
)
def ask_question(
    client: Any,
    model: str,
    store_name: str,
    system_prompt: str,
    question: str,
) -> tuple[str, int]:
    """Send one question grounded on the File Search store; return (answer, grounding_chunks)."""
    resp = client.models.generate_content(
        model=model,
        contents=question,
        config=types.GenerateContentConfig(
            system_instruction=system_prompt,
            temperature=ASK_TEMPERATURE,
            tools=[types.Tool(file_search=types.FileSearch(file_search_store_names=[store_name]))],
        ),
    )
    text = (resp.text or "").strip()
    cand = resp.candidates[0] if getattr(resp, "candidates", None) else None
    gm = getattr(cand, "grounding_metadata", None)
    chunks = getattr(gm, "grounding_chunks", None) if gm else None
    return text, len(chunks) if chunks else 0


def format_answer(answer: str, grounding_chunks: int, elapsed_s: float) -> str:
    """Highlight Article URL lines and show concise citation/bullet stats."""
    lines = []
    bullets = 0
    for line in answer.splitlines():
        if line.lstrip().startswith(("* ", "- ", "• ")) and not re.match(
            r"^\s*[-*•]\s*https?://", line
        ):
            bullets += 1
        if re.match(r"^\s*Article URL:\s*https?://", line):
            lines.append(_style(line, _GREEN))
        else:
            lines.append(line)
    cited_urls = set(re.findall(r"https?://support\.optisigns\.com/hc/[^\s)\]>]+", answer))
    meta = (
        f"[bullets={bullets} | cited_articles={len(cited_urls)} | "
        f"grounding_chunks={grounding_chunks} | {elapsed_s:.1f}s]"
    )
    footer = _style(meta, _DIM)
    return "\n".join(lines) + "\n\n" + footer


def _print_banner(model: str, store_name: str) -> None:
    bar = _style("=" * 64, _CYAN)
    print(f"\n{bar}")
    print(_style("  Support Bot CLI  (Gemini File Search RAG)", _BOLD + _CYAN))
    print(_style(f"  Model: {model}  |  Store: {store_name}", _DIM))
    print(f"{bar}")
    print("  Type a question, pick a sample number (1-9), or use:")
    print(f"  {_style('/samples', _YELLOW)} list demo prompts   {_style('/quit', _YELLOW)} exit\n")


def _print_samples() -> None:
    print(_style("\nDemo / Evaluation Prompts:", _BOLD))
    for i, q in enumerate(SAMPLE_QUESTIONS, start=1):
        print(f"  {_style(str(i), _YELLOW)}. {q}")
    print()


def _resolve_input(raw: str) -> str | None:
    if raw.isdigit():
        idx = int(raw)
        if 1 <= idx <= len(SAMPLE_QUESTIONS):
            return SAMPLE_QUESTIONS[idx - 1]
    return raw


def _run_interactive(client: Any, model: str, store_name: str, system_prompt: str) -> None:
    _print_banner(model, store_name)
    _print_samples()
    while True:
        try:
            raw = input(_style("You > ", _BOLD + _CYAN)).strip()
        except (EOFError, KeyboardInterrupt):
            print("\nBye!")
            return
        if not raw:
            continue
        if raw.lower() in {"/quit", "/exit", "quit", "exit", "q"}:
            print("Bye!")
            return
        if raw.lower() in {"/samples", "/help", "samples", "help"}:
            _print_samples()
            continue
        question = _resolve_input(raw) or raw
        if raw.isdigit():
            print(_style(f"Asking: {question}", _DIM))
        print(_style("Searching knowledge base...", _DIM))
        t0 = time.monotonic()
        try:
            answer, chunks = ask_question(client, model, store_name, system_prompt, question)
        except Exception as exc:
            print(_style(f"Error: {exc}\n", _YELLOW))
            continue
        print("\n" + _style("OptiBot:", _BOLD + _GREEN))
        print(format_answer(answer, chunks, time.monotonic() - t0) + "\n")


def main() -> int:
    parser = argparse.ArgumentParser(description="Ask the support bot via Gemini File Search.")
    parser.add_argument("question", nargs="*", help="Question to ask (omit for interactive CLI)")
    args = parser.parse_args()

    settings = load_settings(require_gemini=True)
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")
    system_prompt = PROMPT_PATH.read_text(encoding="utf-8")

    store = FileSearchStore(
        api_key=settings.gemini_api_key,
        store_name=settings.file_search_store_name,
    )
    store_name = store.get_or_create(settings.file_search_store_display_name)
    client = genai.Client(api_key=settings.gemini_api_key)

    if args.question:
        question = " ".join(args.question)
        t0 = time.monotonic()
        answer, chunks = ask_question(
            client, settings.gemini_model, store_name, system_prompt, question
        )
        print(format_answer(answer, chunks, time.monotonic() - t0))
        return 0

    _run_interactive(client, settings.gemini_model, store_name, system_prompt)
    return 0


if __name__ == "__main__":
    sys.exit(main())
