"""
summariser.py — OpenAI GPT-4o-mini integration with prompt engineering.

Sends each article's title + content to the API and returns a concise
2-sentence summary written for tier-2 Indian readers.
"""

import logging
import os
import time
from typing import Optional

from google import genai
from google.genai import types
from dotenv import load_dotenv

from config import (
    GEMINI_MODEL,
    GEMINI_MAX_TOKENS,
    GEMINI_TEMPERATURE,
    MAX_RETRIES,
    RETRY_BACKOFF_BASE,
    ENV_PATH,
)

load_dotenv(ENV_PATH)
logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Prompts
# ---------------------------------------------------------------------------
SYSTEM_PROMPT = (
    "You are a news summariser for tier-2 Indian town readers. "
    "Write in simple, clear English that anyone with a Class 10 education "
    "can understand. Avoid jargon. Focus on what matters to daily life — "
    "jobs, government schemes, local events, and essential services."
)

USER_PROMPT_TEMPLATE = (
    "Summarise this article in exactly 2 sentences. Be direct and "
    "informative. Do not start with 'The article says' or similar phrases.\n"
    "Title: {title}\n"
    "Content: {content}"
)


def _get_client() -> genai.Client:
    """Initialise and return the Google GenAI client."""
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise EnvironmentError(
            "GEMINI_API_KEY is not set. Add it to .env or export it."
        )
    return genai.Client(api_key=api_key)


def summarise_article(title: str, content: str) -> Optional[str]:
    """
    Generate a 2-sentence summary for a single article.

    Returns the summary string on success or None if all retries fail.
    """
    # Truncate content to ~3 000 chars to stay within token budget
    truncated_content = content[:3000] if content else "(no content available)"

    user_prompt = USER_PROMPT_TEMPLATE.format(
        title=title, content=truncated_content
    )

    client = _get_client()

    for attempt in range(1, MAX_RETRIES + 1):
        try:
            logger.info("Summarising '%s' (attempt %d/%d)", title[:60], attempt, MAX_RETRIES)
            response = client.models.generate_content(
                model=GEMINI_MODEL,
                contents=[user_prompt],
                config=types.GenerateContentConfig(
                    system_instruction=SYSTEM_PROMPT,
                    temperature=GEMINI_TEMPERATURE,
                    max_output_tokens=GEMINI_MAX_TOKENS,
                )
            )
            summary = response.text
            if summary:
                summary = summary.strip()
            logger.info("Summary generated for '%s'", title[:60])
            return summary

        except Exception as exc:
            wait = RETRY_BACKOFF_BASE ** attempt
            logger.warning(
                "Gemini call failed for '%s' (attempt %d): %s — retrying in %.1fs",
                title[:60], attempt, exc, wait,
            )
            if attempt < MAX_RETRIES:
                time.sleep(wait)

    logger.error("Giving up on summarising '%s' after %d attempts", title[:60], MAX_RETRIES)
    return None


def summarise_batch(
    articles: list[dict],
) -> list[dict]:
    """
    Summarise a list of article dicts in place.

    Each dict must have 'title' and 'content' keys. A 'summary' key
    is added with the result (or a fallback message on failure).

    Returns the same list for convenience.
    """
    for article in articles:
        summary = summarise_article(article["title"], article.get("content", ""))
        article["summary"] = summary or "Summary could not be generated."
    return articles
