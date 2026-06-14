"""
database.py — SQLite schema creation and CRUD operations.

Manages core tables and new AI-strategy tables (step_performance,
quality_scores, feed_health, experiments, experiment_results) plus
typed helper functions for every database interaction.
"""

import json
import sqlite3
from datetime import datetime, timezone
from typing import Optional

from config import DB_PATH


# ---------------------------------------------------------------------------
# Schema
# ---------------------------------------------------------------------------
_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS digests (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    run_timestamp   TEXT    NOT NULL,
    total_articles  INTEGER NOT NULL DEFAULT 0,
    articles_sent   INTEGER NOT NULL DEFAULT 0,
    status          TEXT    NOT NULL DEFAULT 'pending'
);

CREATE TABLE IF NOT EXISTS articles (
    id                   INTEGER PRIMARY KEY AUTOINCREMENT,
    digest_id            INTEGER NOT NULL,
    source               TEXT    NOT NULL,
    title                TEXT    NOT NULL,
    url                  TEXT    NOT NULL,
    published_at         TEXT,
    summary              TEXT,
    sent_to_telegram     INTEGER NOT NULL DEFAULT 0,
    sentiment            TEXT,
    sentiment_confidence REAL,
    topic_primary        TEXT,
    topic_secondary      TEXT,
    relevance_score      INTEGER,
    entities_json        TEXT,
    FOREIGN KEY (digest_id) REFERENCES digests(id)
);

CREATE TABLE IF NOT EXISTS run_metrics (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    digest_id    INTEGER NOT NULL,
    metric_name  TEXT    NOT NULL,
    metric_value TEXT    NOT NULL,
    FOREIGN KEY (digest_id) REFERENCES digests(id)
);

CREATE TABLE IF NOT EXISTS step_performance (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    digest_id       INTEGER NOT NULL,
    step_name       TEXT    NOT NULL,
    started_at      TEXT,
    completed_at    TEXT,
    duration_seconds REAL,
    status          TEXT    NOT NULL DEFAULT 'pending',
    error_message   TEXT,
    FOREIGN KEY (digest_id) REFERENCES digests(id)
);

CREATE TABLE IF NOT EXISTS quality_scores (
    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    article_id         INTEGER NOT NULL,
    readability_score  REAL,
    length_compliance  REAL,
    overall_quality    REAL,
    scored_at          TEXT,
    FOREIGN KEY (article_id) REFERENCES articles(id)
);

CREATE TABLE IF NOT EXISTS feed_health (
    id                    INTEGER PRIMARY KEY AUTOINCREMENT,
    source_name           TEXT    NOT NULL,
    checked_at            TEXT    NOT NULL,
    is_reachable          INTEGER NOT NULL DEFAULT 1,
    articles_found        INTEGER,
    avg_article_age_minutes REAL,
    response_time_ms      REAL
);

CREATE TABLE IF NOT EXISTS experiments (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    name           TEXT    NOT NULL,
    description    TEXT,
    variants_json  TEXT    NOT NULL,
    status         TEXT    NOT NULL DEFAULT 'active',
    created_at     TEXT    NOT NULL,
    ended_at       TEXT
);

CREATE TABLE IF NOT EXISTS experiment_results (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    experiment_id   INTEGER NOT NULL,
    variant         TEXT    NOT NULL,
    article_id      INTEGER,
    metric_name     TEXT    NOT NULL,
    metric_value    REAL    NOT NULL,
    recorded_at     TEXT    NOT NULL,
    FOREIGN KEY (experiment_id) REFERENCES experiments(id)
);
"""


def get_connection() -> sqlite3.Connection:
    """Return a new SQLite connection with row-factory enabled."""
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    return conn


def init_db() -> None:
    """Create tables if they don't already exist."""
    with get_connection() as conn:
        conn.executescript(_SCHEMA_SQL)


# ---------------------------------------------------------------------------
# Digest CRUD
# ---------------------------------------------------------------------------
def create_digest(run_timestamp: str, total_articles: int = 0) -> int:
    """Insert a new digest row and return its ID."""
    with get_connection() as conn:
        cursor = conn.execute(
            "INSERT INTO digests (run_timestamp, total_articles, status) "
            "VALUES (?, ?, 'running')",
            (run_timestamp, total_articles),
        )
        return cursor.lastrowid  # type: ignore[return-value]


def update_digest_status(
    digest_id: int,
    *,
    status: str,
    total_articles: Optional[int] = None,
    articles_sent: Optional[int] = None,
) -> None:
    """Update digest status and optional counters."""
    with get_connection() as conn:
        if total_articles is not None:
            conn.execute(
                "UPDATE digests SET total_articles = ? WHERE id = ?",
                (total_articles, digest_id),
            )
        if articles_sent is not None:
            conn.execute(
                "UPDATE digests SET articles_sent = ? WHERE id = ?",
                (articles_sent, digest_id),
            )
        conn.execute(
            "UPDATE digests SET status = ? WHERE id = ?",
            (status, digest_id),
        )


# ---------------------------------------------------------------------------
# Article CRUD
# ---------------------------------------------------------------------------
def insert_article(
    digest_id: int,
    source: str,
    title: str,
    url: str,
    published_at: Optional[str] = None,
    summary: Optional[str] = None,
    sent_to_telegram: bool = False,
) -> int:
    """Insert an article row and return its ID."""
    with get_connection() as conn:
        cursor = conn.execute(
            "INSERT INTO articles "
            "(digest_id, source, title, url, published_at, summary, sent_to_telegram) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                digest_id,
                source,
                title,
                url,
                published_at,
                summary,
                int(sent_to_telegram),
            ),
        )
        return cursor.lastrowid  # type: ignore[return-value]


def update_article_summary(article_id: int, summary: str) -> None:
    """Set the summary for an existing article."""
    with get_connection() as conn:
        conn.execute(
            "UPDATE articles SET summary = ? WHERE id = ?",
            (summary, article_id),
        )


def update_article_ai_fields(
    article_id: int,
    *,
    sentiment: Optional[str] = None,
    sentiment_confidence: Optional[float] = None,
    topic_primary: Optional[str] = None,
    topic_secondary: Optional[str] = None,
    relevance_score: Optional[int] = None,
    entities_json: Optional[str] = None,
) -> None:
    """Update AI analysis fields for an article."""
    with get_connection() as conn:
        updates = []
        params = []
        if sentiment is not None:
            updates.append("sentiment = ?")
            params.append(sentiment)
        if sentiment_confidence is not None:
            updates.append("sentiment_confidence = ?")
            params.append(sentiment_confidence)
        if topic_primary is not None:
            updates.append("topic_primary = ?")
            params.append(topic_primary)
        if topic_secondary is not None:
            updates.append("topic_secondary = ?")
            params.append(topic_secondary)
        if relevance_score is not None:
            updates.append("relevance_score = ?")
            params.append(relevance_score)
        if entities_json is not None:
            updates.append("entities_json = ?")
            params.append(entities_json)
        if updates:
            params.append(article_id)
            conn.execute(
                f"UPDATE articles SET {', '.join(updates)} WHERE id = ?",
                params,
            )


def mark_article_sent(article_id: int) -> None:
    """Flag an article as successfully sent to Telegram."""
    with get_connection() as conn:
        conn.execute(
            "UPDATE articles SET sent_to_telegram = 1 WHERE id = ?",
            (article_id,),
        )


# ---------------------------------------------------------------------------
# Metrics CRUD
# ---------------------------------------------------------------------------
def insert_metric(digest_id: int, metric_name: str, metric_value: str) -> None:
    """Store a single metric for a digest run."""
    with get_connection() as conn:
        conn.execute(
            "INSERT INTO run_metrics (digest_id, metric_name, metric_value) "
            "VALUES (?, ?, ?)",
            (digest_id, metric_name, metric_value),
        )


# ---------------------------------------------------------------------------
# Step Performance CRUD
# ---------------------------------------------------------------------------
def insert_step_performance(
    digest_id: int,
    step_name: str,
    started_at: str,
    completed_at: str,
    duration_seconds: float,
    status: str,
    error_message: Optional[str] = None,
) -> None:
    """Record performance data for a single pipeline step."""
    with get_connection() as conn:
        conn.execute(
            "INSERT INTO step_performance "
            "(digest_id, step_name, started_at, completed_at, "
            "duration_seconds, status, error_message) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (digest_id, step_name, started_at, completed_at,
             duration_seconds, status, error_message),
        )


# ---------------------------------------------------------------------------
# Quality Scores CRUD
# ---------------------------------------------------------------------------
def insert_quality_score(
    article_id: int,
    readability_score: float,
    length_compliance: float,
    overall_quality: float,
) -> None:
    """Store quality scores for an article's summary."""
    scored_at = datetime.now(timezone.utc).isoformat()
    with get_connection() as conn:
        conn.execute(
            "INSERT INTO quality_scores "
            "(article_id, readability_score, length_compliance, "
            "overall_quality, scored_at) VALUES (?, ?, ?, ?, ?)",
            (article_id, readability_score, length_compliance,
             overall_quality, scored_at),
        )


# ---------------------------------------------------------------------------
# Feed Health CRUD
# ---------------------------------------------------------------------------
def insert_feed_health(
    source_name: str,
    is_reachable: bool,
    articles_found: int = 0,
    avg_article_age_minutes: float = 0.0,
    response_time_ms: float = 0.0,
) -> None:
    """Log a feed health check result."""
    checked_at = datetime.now(timezone.utc).isoformat()
    with get_connection() as conn:
        conn.execute(
            "INSERT INTO feed_health "
            "(source_name, checked_at, is_reachable, articles_found, "
            "avg_article_age_minutes, response_time_ms) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (source_name, checked_at, int(is_reachable),
             articles_found, avg_article_age_minutes, response_time_ms),
        )


# ---------------------------------------------------------------------------
# Experiments CRUD
# ---------------------------------------------------------------------------
def create_experiment(
    name: str,
    description: str,
    variants: list[str],
) -> int:
    """Create a new experiment and return its ID."""
    created_at = datetime.now(timezone.utc).isoformat()
    with get_connection() as conn:
        cursor = conn.execute(
            "INSERT INTO experiments (name, description, variants_json, "
            "status, created_at) VALUES (?, ?, ?, 'active', ?)",
            (name, description, json.dumps(variants), created_at),
        )
        return cursor.lastrowid  # type: ignore[return-value]


def insert_experiment_result(
    experiment_id: int,
    variant: str,
    metric_name: str,
    metric_value: float,
    article_id: Optional[int] = None,
) -> None:
    """Record a single experiment metric."""
    recorded_at = datetime.now(timezone.utc).isoformat()
    with get_connection() as conn:
        conn.execute(
            "INSERT INTO experiment_results "
            "(experiment_id, variant, article_id, metric_name, "
            "metric_value, recorded_at) VALUES (?, ?, ?, ?, ?, ?)",
            (experiment_id, variant, article_id, metric_name,
             metric_value, recorded_at),
        )


def end_experiment(experiment_id: int) -> None:
    """Mark an experiment as ended."""
    ended_at = datetime.now(timezone.utc).isoformat()
    with get_connection() as conn:
        conn.execute(
            "UPDATE experiments SET status = 'ended', ended_at = ? WHERE id = ?",
            (ended_at, experiment_id),
        )


def fetch_active_experiments() -> list[dict]:
    """Return all active experiments."""
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM experiments WHERE status = 'active'"
        ).fetchall()
        return [dict(r) for r in rows]


# ---------------------------------------------------------------------------
# Query helpers (used by analyser & dashboard)
# ---------------------------------------------------------------------------
def fetch_all_digests() -> list[dict]:
    """Return every digest row as a list of dicts."""
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM digests ORDER BY run_timestamp DESC"
        ).fetchall()
        return [dict(r) for r in rows]


def fetch_articles_for_digest(digest_id: int) -> list[dict]:
    """Return all articles belonging to a digest."""
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM articles WHERE digest_id = ? ORDER BY id",
            (digest_id,),
        ).fetchall()
        return [dict(r) for r in rows]


def fetch_latest_digest() -> Optional[dict]:
    """Return the most recent digest or None."""
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM digests ORDER BY run_timestamp DESC LIMIT 1"
        ).fetchone()
        return dict(row) if row else None


def fetch_all_metrics() -> list[dict]:
    """Return every run_metrics row as a list of dicts."""
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT rm.*, d.run_timestamp FROM run_metrics rm "
            "JOIN digests d ON rm.digest_id = d.id "
            "ORDER BY d.run_timestamp DESC, rm.metric_name"
        ).fetchall()
        return [dict(r) for r in rows]


def fetch_step_performance(digest_id: Optional[int] = None) -> list[dict]:
    """Return step performance data, optionally filtered by digest."""
    with get_connection() as conn:
        if digest_id:
            rows = conn.execute(
                "SELECT sp.*, d.run_timestamp FROM step_performance sp "
                "JOIN digests d ON sp.digest_id = d.id "
                "WHERE sp.digest_id = ? ORDER BY sp.id",
                (digest_id,),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT sp.*, d.run_timestamp FROM step_performance sp "
                "JOIN digests d ON sp.digest_id = d.id "
                "ORDER BY d.run_timestamp DESC, sp.id"
            ).fetchall()
        return [dict(r) for r in rows]


def fetch_feed_health_history(limit: int = 100) -> list[dict]:
    """Return recent feed health records."""
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM feed_health ORDER BY checked_at DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return [dict(r) for r in rows]


def fetch_quality_scores(limit: int = 100) -> list[dict]:
    """Return recent quality scores with article info."""
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT qs.*, a.title, a.source, a.digest_id "
            "FROM quality_scores qs "
            "JOIN articles a ON qs.article_id = a.id "
            "ORDER BY qs.scored_at DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return [dict(r) for r in rows]


def fetch_experiment_results(experiment_id: int) -> list[dict]:
    """Return all results for an experiment."""
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM experiment_results "
            "WHERE experiment_id = ? ORDER BY recorded_at",
            (experiment_id,),
        ).fetchall()
        return [dict(r) for r in rows]


def fetch_all_experiments() -> list[dict]:
    """Return all experiments."""
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM experiments ORDER BY created_at DESC"
        ).fetchall()
        return [dict(r) for r in rows]
