"""
analyser.py — pandas / SQLite metrics and SQL-based reporting.

Runs five analysis queries after each pipeline run and persists
the results to the run_metrics table.
"""

import logging
import re
from collections import Counter
from datetime import datetime, timezone

import pandas as pd

from database import get_connection, insert_metric

logger = logging.getLogger(__name__)

_STOP_WORDS = frozenset({
    "a", "an", "the", "and", "or", "but", "in", "on", "at", "to", "for",
    "of", "with", "by", "from", "is", "are", "was", "were", "be", "been",
    "have", "has", "had", "do", "does", "did", "will", "would", "not", "no",
    "it", "its", "this", "that", "he", "she", "they", "we", "you", "i",
    "as", "if", "so", "up", "out", "about", "into", "over", "after",
    "s", "t", "vs", "new", "says", "said", "news", "india",
})


def _articles_per_source(df: pd.DataFrame, digest_id: int) -> str:
    dist = df.groupby("source").size().to_dict()
    result = "; ".join(f"{s}: {c}" for s, c in sorted(dist.items()))
    insert_metric(digest_id, "articles_per_source", result)
    return result


def _top_keywords(df: pd.DataFrame, digest_id: int) -> str:
    words: list[str] = []
    for title in df["title"].dropna():
        tokens = re.findall(r"[a-zA-Z]{3,}", title.lower())
        words.extend(t for t in tokens if t not in _STOP_WORDS)
    most_common = Counter(words).most_common(5)
    result = "; ".join(f"{w} ({c})" for w, c in most_common)
    insert_metric(digest_id, "top_keywords", result)
    return result


def _avg_lag(df: pd.DataFrame, digest_id: int, run_ts: str) -> str:
    run_dt = datetime.fromisoformat(run_ts)
    if run_dt.tzinfo is None:
        run_dt = run_dt.replace(tzinfo=timezone.utc)
    lags: list[float] = []
    for pub in df["published_at"].dropna():
        try:
            pub_dt = datetime.fromisoformat(pub)
            if pub_dt.tzinfo is None:
                pub_dt = pub_dt.replace(tzinfo=timezone.utc)
            delta = (run_dt - pub_dt).total_seconds() / 60
            if delta >= 0:
                lags.append(delta)
        except Exception:
            pass
    avg = round(sum(lags) / len(lags), 1) if lags else 0.0
    result = f"{avg} minutes"
    insert_metric(digest_id, "avg_publish_to_digest_lag", result)
    return result


def _processed_vs_sent(df: pd.DataFrame, digest_id: int) -> str:
    total = len(df)
    sent = int(df["sent_to_telegram"].sum())
    result = f"processed={total}, sent={sent}"
    insert_metric(digest_id, "processed_vs_sent", result)
    return result


def _weekly_trend(digest_id: int) -> str:
    with get_connection() as conn:
        df_d = pd.read_sql_query("SELECT run_timestamp FROM digests", conn)
    if df_d.empty:
        result = "No historical data"
        insert_metric(digest_id, "weekly_trend", result)
        return result
    df_d["dow"] = pd.to_datetime(df_d["run_timestamp"]).dt.day_name()
    trend = df_d["dow"].value_counts().sort_index().to_dict()
    result = "; ".join(f"{d}: {c}" for d, c in trend.items())
    insert_metric(digest_id, "weekly_trend", result)
    return result


def run_analysis(digest_id: int) -> dict[str, str]:
    """Execute all five analysis queries for the given digest run."""
    logger.info("Running analysis for digest %d", digest_id)
    with get_connection() as conn:
        df = pd.read_sql_query(
            "SELECT * FROM articles WHERE digest_id = ?",
            conn, params=(digest_id,),
        )
    with get_connection() as conn:
        row = conn.execute(
            "SELECT run_timestamp FROM digests WHERE id = ?", (digest_id,)
        ).fetchone()
        run_ts = row["run_timestamp"] if row else datetime.now(timezone.utc).isoformat()

    if df.empty:
        logger.warning("No articles for digest %d", digest_id)
        insert_metric(digest_id, "note", "No articles to analyse")
        return {"note": "No articles to analyse"}

    return {
        "articles_per_source": _articles_per_source(df, digest_id),
        "top_keywords": _top_keywords(df, digest_id),
        "avg_publish_to_digest_lag": _avg_lag(df, digest_id, run_ts),
        "processed_vs_sent": _processed_vs_sent(df, digest_id),
        "weekly_trend": _weekly_trend(digest_id),
    }
