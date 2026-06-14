"""
ai_engine.py — Advanced AI analysis layer using OpenAI APIs.

Provides sentiment analysis, topic classification, relevance scoring,
and entity extraction for each article — demonstrating deep AI/ML
integration skills beyond basic summarisation.
"""

import json
import logging
import os
import time
from typing import Optional

from google import genai
from google.genai import types
from dotenv import load_dotenv

from config import (
    AI_ANALYSIS_MODEL,
    AI_ANALYSIS_MAX_TOKENS,
    AI_ANALYSIS_TEMPERATURE,
    TOPIC_CATEGORIES,
    MAX_RETRIES,
    RETRY_BACKOFF_BASE,
    ENV_PATH,
)

load_dotenv(ENV_PATH)
logger = logging.getLogger(__name__)


def _get_client() -> genai.Client:
    """Initialise and return the Google GenAI client."""
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise EnvironmentError(
            "GEMINI_API_KEY is not set. Add it to .env or export it."
        )
    return genai.Client(api_key=api_key)


def _call_openai_json(system_prompt: str, user_prompt: str) -> Optional[dict]:
    """
    Make a Gemini API call expecting JSON output.

    Uses structured output via response_mime_type for reliable parsing.
    Retries with exponential backoff on failure.
    """
    client = _get_client()

    for attempt in range(1, MAX_RETRIES + 1):
        try:
            response = client.models.generate_content(
                model=AI_ANALYSIS_MODEL,
                contents=[user_prompt],
                config=types.GenerateContentConfig(
                    system_instruction=system_prompt,
                    temperature=AI_ANALYSIS_TEMPERATURE,
                    max_output_tokens=AI_ANALYSIS_MAX_TOKENS,
                    response_mime_type="application/json",
                )
            )
            content = response.text
            if content:
                return json.loads(content.strip())
            return None

        except json.JSONDecodeError as exc:
            logger.warning("JSON parse error (attempt %d): %s", attempt, exc)
        except Exception as exc:
            wait = RETRY_BACKOFF_BASE ** attempt
            logger.warning(
                "AI analysis API call failed (attempt %d): %s — retry in %.1fs",
                attempt, exc, wait,
            )
            if attempt < MAX_RETRIES:
                time.sleep(wait)

    return None


# ---------------------------------------------------------------------------
# Sentiment Analysis
# ---------------------------------------------------------------------------
_SENTIMENT_SYSTEM = (
    "You are a sentiment analysis engine for Indian news articles. "
    "Classify the overall sentiment of the article. "
    "Return JSON with exactly two keys: "
    '"label" (one of "positive", "negative", "neutral") '
    'and "confidence" (a float between 0.0 and 1.0).'
)

_SENTIMENT_USER = (
    "Analyse the sentiment of this article:\n"
    "Title: {title}\n"
    "Content: {content}\n\n"
    'Return: {{"label": "...", "confidence": 0.XX}}'
)


def analyse_sentiment(title: str, content: str) -> dict:
    """
    Classify article sentiment as positive/negative/neutral.

    Returns:
        {"label": "positive"|"negative"|"neutral", "confidence": 0.0-1.0}
    """
    truncated = content[:2000] if content else "(no content)"
    prompt = _SENTIMENT_USER.format(title=title, content=truncated)
    result = _call_openai_json(_SENTIMENT_SYSTEM, prompt)

    if result and "label" in result:
        return {
            "label": result["label"].lower(),
            "confidence": round(float(result.get("confidence", 0.5)), 2),
        }
    return {"label": "neutral", "confidence": 0.0}


# ---------------------------------------------------------------------------
# Topic Classification
# ---------------------------------------------------------------------------
_TOPIC_SYSTEM = (
    "You are a topic classification engine for Indian news. "
    "Classify the article into categories relevant to tier-2/3 Indian users. "
    "Available categories: {categories}\n\n"
    "Return JSON with exactly two keys: "
    '"primary" (the main category) and "secondary" (a related category or null).'
)

_TOPIC_USER = (
    "Classify this article into a topic category:\n"
    "Title: {title}\n"
    "Content: {content}\n\n"
    'Return: {{"primary": "...", "secondary": "..."}}'
)


def classify_topic(title: str, content: str) -> dict:
    """
    Classify article into Lokal-relevant topic categories.

    Returns:
        {"primary": "Jobs & Employment", "secondary": "Government Schemes"}
    """
    truncated = content[:2000] if content else "(no content)"
    system = _TOPIC_SYSTEM.format(categories=", ".join(TOPIC_CATEGORIES))
    prompt = _TOPIC_USER.format(title=title, content=truncated)
    result = _call_openai_json(system, prompt)

    if result and "primary" in result:
        return {
            "primary": result["primary"],
            "secondary": result.get("secondary"),
        }
    return {"primary": "Local News & Events", "secondary": None}


# ---------------------------------------------------------------------------
# Relevance Scoring
# ---------------------------------------------------------------------------
_RELEVANCE_SYSTEM = (
    "You are a relevance scoring engine for news targeting tier-2/3 Indian "
    "town readers. Score how relevant this article is to their daily lives. "
    "Consider: jobs, government schemes, local events, agriculture, education, "
    "health, and essential services.\n\n"
    "Return JSON with exactly two keys: "
    '"score" (integer 1-10, where 10 is extremely relevant) '
    'and "reason" (one sentence explaining the score).'
)

_RELEVANCE_USER = (
    "Score the relevance of this article for tier-2/3 Indian readers:\n"
    "Title: {title}\n"
    "Content: {content}\n\n"
    'Return: {{"score": X, "reason": "..."}}'
)


def score_relevance(title: str, content: str) -> dict:
    """
    Score article relevance (1-10) for tier-2/3 Indian audience.

    Returns:
        {"score": 8, "reason": "Directly about government job recruitment..."}
    """
    truncated = content[:2000] if content else "(no content)"
    prompt = _RELEVANCE_USER.format(title=title, content=truncated)
    result = _call_openai_json(_RELEVANCE_SYSTEM, prompt)

    if result and "score" in result:
        return {
            "score": max(1, min(10, int(result["score"]))),
            "reason": result.get("reason", ""),
        }
    return {"score": 5, "reason": "Unable to determine relevance"}


# ---------------------------------------------------------------------------
# Entity Extraction
# ---------------------------------------------------------------------------
_ENTITY_SYSTEM = (
    "You are an entity extraction engine for Indian news articles. "
    "Extract structured data relevant to tier-2/3 Indian readers.\n\n"
    "Return JSON with these keys:\n"
    '"locations" (list of Indian cities/states/districts mentioned),\n'
    '"schemes" (list of government scheme names mentioned),\n'
    '"amounts" (list of monetary amounts mentioned, e.g. "₹50,000"),\n'
    '"people" (list of key people/officials mentioned),\n'
    '"dates" (list of important dates/deadlines mentioned).\n'
    "Use empty lists if none found."
)

_ENTITY_USER = (
    "Extract entities from this article:\n"
    "Title: {title}\n"
    "Content: {content}\n\n"
    'Return: {{"locations": [...], "schemes": [...], "amounts": [...], '
    '"people": [...], "dates": [...]}}'
)


def extract_entities(title: str, content: str) -> dict:
    """
    Extract structured entities (locations, schemes, amounts, people, dates).

    Returns:
        {"locations": [...], "schemes": [...], "amounts": [...],
         "people": [...], "dates": [...]}
    """
    truncated = content[:2000] if content else "(no content)"
    prompt = _ENTITY_USER.format(title=title, content=truncated)
    result = _call_openai_json(_ENTITY_SYSTEM, prompt)

    default = {
        "locations": [], "schemes": [], "amounts": [],
        "people": [], "dates": [],
    }
    if result:
        for key in default:
            if key in result and isinstance(result[key], list):
                default[key] = result[key]
    return default


# ---------------------------------------------------------------------------
# Batch Analysis — Full AI pipeline for one article
# ---------------------------------------------------------------------------
def analyse_article(title: str, content: str) -> dict:
    """
    Run the complete AI analysis pipeline on a single article.

    Returns a dict with all AI fields: sentiment, topic, relevance, entities.
    """
    logger.info("Running AI analysis on: '%s'", title[:60])

    sentiment = analyse_sentiment(title, content)
    topic = classify_topic(title, content)
    relevance = score_relevance(title, content)
    entities = extract_entities(title, content)

    return {
        "sentiment": sentiment["label"],
        "sentiment_confidence": sentiment["confidence"],
        "topic_primary": topic["primary"],
        "topic_secondary": topic["secondary"],
        "relevance_score": relevance["score"],
        "relevance_reason": relevance["reason"],
        "entities": entities,
    }
