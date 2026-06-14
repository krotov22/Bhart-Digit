"""
webhook_server.py — FastAPI webhook server for n8n workflow integrations.

Provides REST API endpoints that n8n workflows call for:
- Logging pipeline runs
- Storing feed health data
- Fetching weekly analytics
- Triggering the Python pipeline from n8n

Usage:
    pip install fastapi uvicorn
    uvicorn webhook_server:app --host 0.0.0.0 --port 8000
"""

import json
import logging
from datetime import datetime, timezone
from typing import Optional

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from database import (
    init_db, get_connection, insert_feed_health,
    fetch_all_digests, fetch_feed_health_history,
    fetch_quality_scores, fetch_all_metrics,
)

# ---------------------------------------------------------------------------
# App setup
# ---------------------------------------------------------------------------
app = FastAPI(
    title="Bharat Digest Webhook API",
    description="REST API for n8n workflow integrations",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Ensure DB exists
init_db()


# ---------------------------------------------------------------------------
# Request/Response models
# ---------------------------------------------------------------------------
class RunLogRequest(BaseModel):
    article_count: int
    run_timestamp: str
    status: str


class FeedHealthRequest(BaseModel):
    totalFeeds: int
    healthyCount: int
    warningCount: int
    criticalCount: int
    report: Optional[str] = None


class TriggerResponse(BaseModel):
    status: str
    message: str
    digest_id: Optional[int] = None


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------
@app.get("/")
async def root():
    """Health check endpoint."""
    return {
        "service": "Bharat Digest Webhook API",
        "status": "running",
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


@app.post("/api/log-run")
async def log_run(request: RunLogRequest):
    """
    Called by n8n Daily Digest workflow after completing a run.
    Logs the run metadata.
    """
    logger.info(
        "Run logged: %d articles, status=%s, time=%s",
        request.article_count, request.status, request.run_timestamp,
    )
    return {
        "status": "logged",
        "article_count": request.article_count,
        "timestamp": request.run_timestamp,
    }


@app.post("/api/feed-health")
async def log_feed_health(request: FeedHealthRequest):
    """
    Called by n8n Feed Health Monitor workflow.
    Stores aggregated health check results.
    """
    logger.info(
        "Feed health: %d/%d healthy, %d warnings, %d critical",
        request.healthyCount, request.totalFeeds,
        request.warningCount, request.criticalCount,
    )
    return {
        "status": "logged",
        "healthy": request.healthyCount,
        "total": request.totalFeeds,
    }


@app.get("/api/weekly-stats")
async def get_weekly_stats():
    """
    Called by n8n Weekly Analytics Report workflow.
    Returns aggregated stats for the past week.
    """
    try:
        with get_connection() as conn:
            # Digest stats
            digest_row = conn.execute("""
                SELECT
                    COUNT(*) AS total_digests,
                    SUM(total_articles) AS total_articles,
                    SUM(articles_sent) AS total_sent,
                    ROUND(AVG(total_articles), 1) AS avg_articles_per_run
                FROM digests
                WHERE run_timestamp > datetime('now', '-7 days')
            """).fetchone()

            # Quality stats
            quality_row = conn.execute("""
                SELECT
                    ROUND(AVG(overall_quality), 2) AS avg_quality,
                    ROUND(AVG(readability_score), 1) AS avg_readability,
                    COUNT(*) AS scored_articles
                FROM quality_scores
                WHERE scored_at > datetime('now', '-7 days')
            """).fetchone()

            # Feed health stats
            health_row = conn.execute("""
                SELECT
                    COUNT(DISTINCT source_name) AS total_feeds,
                    ROUND(AVG(is_reachable) * 100, 1) AS uptime_pct,
                    ROUND(AVG(response_time_ms), 0) AS avg_response_ms
                FROM feed_health
                WHERE checked_at > datetime('now', '-7 days')
            """).fetchone()

            # Sentiment breakdown
            sentiment_rows = conn.execute("""
                SELECT sentiment, COUNT(*) AS cnt
                FROM articles
                WHERE sentiment IS NOT NULL
                AND digest_id IN (
                    SELECT id FROM digests
                    WHERE run_timestamp > datetime('now', '-7 days')
                )
                GROUP BY sentiment
            """).fetchall()

            # Top topics
            topic_rows = conn.execute("""
                SELECT topic_primary, COUNT(*) AS cnt
                FROM articles
                WHERE topic_primary IS NOT NULL
                AND digest_id IN (
                    SELECT id FROM digests
                    WHERE run_timestamp > datetime('now', '-7 days')
                )
                GROUP BY topic_primary
                ORDER BY cnt DESC
                LIMIT 5
            """).fetchall()

        d = dict(digest_row) if digest_row else {}
        q = dict(quality_row) if quality_row else {}
        h = dict(health_row) if health_row else {}

        return {
            "period": "last_7_days",
            "total_digests": d.get("total_digests", 0),
            "total_articles": d.get("total_articles", 0),
            "total_sent": d.get("total_sent", 0),
            "avg_articles_per_run": d.get("avg_articles_per_run", 0),
            "avg_quality": q.get("avg_quality", 0),
            "avg_readability": q.get("avg_readability", 0),
            "scored_articles": q.get("scored_articles", 0),
            "feed_uptime": f"{h.get('uptime_pct', 0)}%",
            "avg_response_ms": h.get("avg_response_ms", 0),
            "sentiments": {dict(r)["sentiment"]: dict(r)["cnt"] for r in sentiment_rows},
            "top_topics": {dict(r)["topic_primary"]: dict(r)["cnt"] for r in topic_rows},
        }

    except Exception as exc:
        logger.error("Failed to fetch weekly stats: %s", exc)
        raise HTTPException(status_code=500, detail=str(exc))


@app.post("/api/trigger-pipeline")
async def trigger_pipeline():
    """
    Webhook endpoint to trigger the Python pipeline from n8n.
    Runs the full pipeline in-process.
    """
    try:
        from main import run_pipeline
        run_pipeline()
        return {"status": "completed", "message": "Pipeline executed successfully"}
    except Exception as exc:
        logger.error("Pipeline trigger failed: %s", exc)
        raise HTTPException(status_code=500, detail=str(exc))


@app.get("/api/recent-digests")
async def get_recent_digests():
    """Return the 10 most recent digest runs."""
    digests = fetch_all_digests()
    return {"digests": digests[:10]}


@app.get("/api/feed-health-history")
async def get_feed_health_history():
    """Return recent feed health records."""
    history = fetch_feed_health_history(50)
    return {"history": history}
