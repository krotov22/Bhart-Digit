"""
fetcher.py — RSS ingestion, deduplication, and freshness filtering.

Pulls articles from all configured feeds, normalises timestamps,
removes duplicates by URL, and returns the freshest TOP_N articles
ready for summarisation.
"""

import logging
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional

import feedparser  # type: ignore[import-untyped]
from email.utils import parsedate_to_datetime

from config import RSS_FEEDS, TOP_N_ARTICLES, FEED_TIMEOUT_SECONDS, MAX_RETRIES, RETRY_BACKOFF_BASE

logger = logging.getLogger(__name__)


@dataclass
class Article:
    """Represents a single fetched article."""
    source: str
    title: str
    url: str
    published_at: Optional[datetime] = None
    content: str = ""

    @property
    def published_at_iso(self) -> Optional[str]:
        """Return ISO-8601 string or None."""
        return self.published_at.isoformat() if self.published_at else None


def _parse_date(entry: dict) -> Optional[datetime]:
    """Best-effort extraction of publication datetime from a feed entry."""
    for key in ("published", "updated", "created"):
        raw = entry.get(key)
        if raw:
            try:
                dt = parsedate_to_datetime(raw)
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
                return dt
            except Exception:
                pass
    # feedparser's struct_time fallback
    for key in ("published_parsed", "updated_parsed", "created_parsed"):
        struct = entry.get(key)
        if struct:
            try:
                return datetime(*struct[:6], tzinfo=timezone.utc)
            except Exception:
                pass
    return None


def _extract_content(entry: dict) -> str:
    """Pull the best available body text from a feed entry."""
    # content field (Atom / some RSS)
    if "content" in entry and entry["content"]:
        return entry["content"][0].get("value", "")
    # summary / description
    return entry.get("summary", entry.get("description", ""))


def _fetch_single_feed(source_name: str, feed_url: str) -> list[Article]:
    """Fetch and parse one RSS feed with retry logic."""
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            logger.info("Fetching %s (attempt %d/%d)", source_name, attempt, MAX_RETRIES)
            feed = feedparser.parse(
                feed_url,
                request_headers={"User-Agent": "BharatDigest/1.0"},
            )
            if feed.bozo and not feed.entries:
                raise RuntimeError(f"Feed parse error: {feed.bozo_exception}")

            articles: list[Article] = []
            for entry in feed.entries:
                articles.append(
                    Article(
                        source=source_name,
                        title=entry.get("title", "Untitled"),
                        url=entry.get("link", ""),
                        published_at=_parse_date(entry),
                        content=_extract_content(entry),
                    )
                )
            logger.info("Fetched %d articles from %s", len(articles), source_name)
            return articles

        except Exception as exc:
            wait = RETRY_BACKOFF_BASE ** attempt
            logger.warning(
                "Failed to fetch %s (attempt %d): %s — retrying in %.1fs",
                source_name, attempt, exc, wait,
            )
            if attempt < MAX_RETRIES:
                time.sleep(wait)

    logger.error("Giving up on %s after %d attempts", source_name, MAX_RETRIES)
    return []


def _deduplicate(articles: list[Article]) -> list[Article]:
    """Remove duplicate articles by URL."""
    seen_urls: set[str] = set()
    unique: list[Article] = []
    for article in articles:
        normalised = article.url.strip().rstrip("/")
        if normalised and normalised not in seen_urls:
            seen_urls.add(normalised)
            unique.append(article)
    return unique


def _sort_by_freshness(articles: list[Article]) -> list[Article]:
    """Sort articles newest-first; articles without dates go to the end."""
    now = datetime.now(timezone.utc)
    return sorted(
        articles,
        key=lambda a: a.published_at if a.published_at else datetime.min.replace(tzinfo=timezone.utc),
        reverse=True,
    )


def fetch_top_articles() -> list[Article]:
    """
    Main entry point: fetch all feeds → deduplicate → sort by freshness
    → return top N articles.
    """
    all_articles: list[Article] = []
    for source_name, feed_url in RSS_FEEDS.items():
        try:
            articles = _fetch_single_feed(source_name, feed_url)
            all_articles.extend(articles)
        except Exception as exc:
            logger.error("Unexpected error fetching %s: %s", source_name, exc)

    logger.info("Total raw articles fetched: %d", len(all_articles))

    unique = _deduplicate(all_articles)
    logger.info("After deduplication: %d articles", len(unique))

    sorted_articles = _sort_by_freshness(unique)
    top = sorted_articles[:TOP_N_ARTICLES]
    logger.info("Top %d articles selected for digest", len(top))

    return top
