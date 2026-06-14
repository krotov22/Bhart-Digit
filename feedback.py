"""
feedback.py — Quality scoring, feed health monitoring, and auto-tuning.

Implements data-driven feedback loops for continuous pipeline improvement.
"""

import logging
import re
import time
from datetime import datetime, timezone

import feedparser  # type: ignore[import-untyped]

from config import (
    RSS_FEEDS, QUALITY_READABILITY_TARGET,
    QUALITY_SUMMARY_MIN_WORDS, QUALITY_SUMMARY_MAX_WORDS,
    FEED_HEALTH_FAILURE_THRESHOLD,
)
from database import (
    get_connection, insert_quality_score, insert_feed_health, insert_metric,
)

logger = logging.getLogger(__name__)


def _flesch_reading_ease(text: str) -> float:
    """Simplified Flesch Reading Ease score. Higher = easier to read."""
    sentences = max(1, len(re.findall(r'[.!?]+', text)))
    words_list = text.split()
    word_count = max(1, len(words_list))
    syllable_count = 0
    for word in words_list:
        word = word.lower().strip(".,!?;:")
        vowels = re.findall(r'[aeiouy]+', word)
        syllable_count += max(1, len(vowels))
    score = 206.835 - 1.015 * (word_count / sentences) - 84.6 * (syllable_count / word_count)
    return round(max(0, min(100, score)), 1)


def _length_compliance_score(text: str) -> float:
    """Score how well summary length matches target range (0.0-1.0)."""
    word_count = len(text.split())
    if QUALITY_SUMMARY_MIN_WORDS <= word_count <= QUALITY_SUMMARY_MAX_WORDS:
        return 1.0
    elif word_count < QUALITY_SUMMARY_MIN_WORDS:
        return round(word_count / QUALITY_SUMMARY_MIN_WORDS, 2)
    else:
        excess = word_count - QUALITY_SUMMARY_MAX_WORDS
        penalty = min(1.0, excess / QUALITY_SUMMARY_MAX_WORDS)
        return round(max(0.0, 1.0 - penalty), 2)


def score_summary_quality(article_id: int, summary: str) -> dict:
    """Score the quality of a generated summary."""
    if not summary or summary == "Summary unavailable.":
        insert_quality_score(article_id, 0.0, 0.0, 0.0)
        return {"readability": 0.0, "length_compliance": 0.0, "overall": 0.0}
    readability = _flesch_reading_ease(summary)
    length_comp = _length_compliance_score(summary)
    readability_norm = min(1.0, readability / QUALITY_READABILITY_TARGET)
    overall = round((readability_norm * 0.6 + length_comp * 0.4), 2)
    insert_quality_score(article_id, readability, length_comp, overall)
    return {"readability": readability, "length_compliance": length_comp, "overall": overall}


def score_batch_quality(article_records: list[dict]) -> dict:
    """Score quality for a batch of articles and return aggregate stats."""
    scores = []
    for rec in article_records:
        if rec.get("summary"):
            scores.append(score_summary_quality(rec["id"], rec["summary"]))
    if not scores:
        return {"avg_readability": 0.0, "avg_overall": 0.0, "count": 0}
    return {
        "avg_readability": round(sum(s["readability"] for s in scores) / len(scores), 1),
        "avg_overall": round(sum(s["overall"] for s in scores) / len(scores), 2),
        "count": len(scores),
    }


def check_feed_health() -> dict[str, dict]:
    """Check health of all configured RSS feeds."""
    logger.info("Running feed health check for %d sources", len(RSS_FEEDS))
    results = {}
    for source_name, feed_url in RSS_FEEDS.items():
        start = time.time()
        try:
            feed = feedparser.parse(feed_url, request_headers={"User-Agent": "BharatDigest/1.0"})
            response_ms = round((time.time() - start) * 1000, 1)
            is_reachable = bool(feed.entries) and not (feed.bozo and not feed.entries)
            articles_found = len(feed.entries)
            now = datetime.now(timezone.utc)
            ages = []
            for entry in feed.entries[:5]:
                for key in ("published_parsed", "updated_parsed"):
                    struct = entry.get(key)
                    if struct:
                        try:
                            pub_dt = datetime(*struct[:6], tzinfo=timezone.utc)
                            age_min = (now - pub_dt).total_seconds() / 60
                            if age_min >= 0:
                                ages.append(age_min)
                        except Exception:
                            pass
                        break
            avg_age = round(sum(ages) / len(ages), 1) if ages else 0.0
            insert_feed_health(source_name, is_reachable, articles_found, avg_age, response_ms)
            results[source_name] = {"reachable": is_reachable, "articles": articles_found,
                                     "avg_age_minutes": avg_age, "response_ms": response_ms}
            logger.info("  %s: %s | %d articles | %.0fms",
                        source_name, "✅" if is_reachable else "❌", articles_found, response_ms)
        except Exception as exc:
            response_ms = round((time.time() - start) * 1000, 1)
            insert_feed_health(source_name, False, response_time_ms=response_ms)
            results[source_name] = {"reachable": False, "articles": 0, "error": str(exc)}
            logger.warning("  %s: ❌ Error — %s", source_name, exc)
    return results


def generate_recommendations(digest_id: int) -> list[str]:
    """Analyse historical data and generate actionable auto-tuning recommendations."""
    recs = []
    try:
        with get_connection() as conn:
            # Check failing feeds
            for row in conn.execute(
                "SELECT source_name, COUNT(*) AS total, "
                "SUM(CASE WHEN is_reachable=0 THEN 1 ELSE 0 END) AS fails "
                "FROM feed_health GROUP BY source_name HAVING total >= 3"
            ).fetchall():
                r = dict(row)
                rate = r["fails"] / r["total"]
                if rate > FEED_HEALTH_FAILURE_THRESHOLD:
                    recs.append(f"⚠️ {r['source_name']} has {rate*100:.0f}% failure rate. Consider disabling.")
            # Check slow feeds
            for row in conn.execute(
                "SELECT source_name, ROUND(AVG(response_time_ms),0) AS avg_ms "
                "FROM feed_health WHERE checked_at > datetime('now','-7 days') "
                "GROUP BY source_name HAVING avg_ms > 5000"
            ).fetchall():
                r = dict(row)
                recs.append(f"🐢 {r['source_name']} averages {r['avg_ms']:.0f}ms. Consider caching.")
            # Check quality
            row = dict(conn.execute(
                "SELECT ROUND(AVG(overall_quality),2) AS avg_q, COUNT(*) AS cnt "
                "FROM quality_scores WHERE scored_at > datetime('now','-7 days')"
            ).fetchone())
            if row["cnt"] > 0 and row["avg_q"] and row["avg_q"] < 0.5:
                recs.append(f"📝 Low summary quality ({row['avg_q']}). Revise prompt.")
            # Check relevance
            row2 = conn.execute(
                "SELECT ROUND(AVG(relevance_score),1) AS avg_r FROM articles "
                "WHERE digest_id=? AND relevance_score IS NOT NULL", (digest_id,)
            ).fetchone()
            if row2:
                r2 = dict(row2)
                if r2["avg_r"] and r2["avg_r"] < 5:
                    recs.append(f"🎯 Avg relevance {r2['avg_r']}/10. Filter low-scoring articles.")
    except Exception as exc:
        logger.warning("Recommendation generation failed: %s", exc)
    if not recs:
        recs.append("✅ All systems healthy — no action needed!")
    try:
        insert_metric(digest_id, "auto_recommendations", " | ".join(recs))
    except Exception:
        pass
    return recs
