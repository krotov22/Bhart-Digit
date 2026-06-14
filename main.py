"""
main.py — Orchestrator: runs the full Bharat Daily Digest pipeline
using the n8n-style WorkflowEngine.

Usage:
    python main.py
"""

import json
import logging
import sys
from datetime import datetime, timezone

from config import LOG_PATH
from database import (
    init_db, create_digest, insert_article, update_article_summary,
    update_article_ai_fields, mark_article_sent, update_digest_status,
    insert_step_performance,
)
from fetcher import fetch_top_articles
from summariser import summarise_article
from ai_engine import analyse_article
from analyser import run_analysis
from advanced_analytics import run_advanced_analytics
from feedback import score_batch_quality, check_feed_health, generate_recommendations
from experiments import ExperimentRunner
from formatter import format_digest
from sender import send_telegram_message
from workflow_engine import WorkflowEngine


def _setup_logging() -> None:
    """Configure dual logging to console and digest.log."""
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    fmt = logging.Formatter(
        "%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    console = logging.StreamHandler(sys.stdout)
    console.setFormatter(fmt)
    root.addHandler(console)
    file_handler = logging.FileHandler(str(LOG_PATH), encoding="utf-8")
    file_handler.setFormatter(fmt)
    root.addHandler(file_handler)


logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Pipeline step functions (each receives a shared context dict)
# ---------------------------------------------------------------------------
def step_fetch_articles(ctx: dict) -> list:
    """STEP: Fetch articles from RSS feeds."""
    articles = fetch_top_articles()
    if not articles:
        raise RuntimeError("No articles fetched — aborting run")
    ctx["raw_articles"] = articles
    logger.info("Fetched %d articles", len(articles))
    return articles


def step_store_articles(ctx: dict) -> list:
    """STEP: Store raw articles in SQLite."""
    digest_id = ctx["digest_id"]
    articles = ctx["raw_articles"]
    records: list[dict] = []
    for art in articles:
        art_id = insert_article(
            digest_id=digest_id, source=art.source, title=art.title,
            url=art.url, published_at=art.published_at_iso,
        )
        records.append({
            "id": art_id, "source": art.source, "title": art.title,
            "url": art.url, "content": art.content,
            "published_at": art.published_at_iso, "summary": "",
        })
    ctx["article_records"] = records
    update_digest_status(digest_id, status="running", total_articles=len(records))
    logger.info("Stored %d articles in database", len(records))
    return records


def step_summarise_articles(ctx: dict) -> int:
    """STEP: Generate AI summaries for each article."""
    records = ctx["article_records"]
    count = 0
    for rec in records:
        try:
            summary = summarise_article(rec["title"], rec["content"])
            rec["summary"] = summary or "Summary unavailable."
            update_article_summary(rec["id"], rec["summary"])
            count += 1
        except Exception as exc:
            logger.error("Summary failed for '%s': %s", rec["title"][:50], exc)
            rec["summary"] = "Summary unavailable."
    logger.info("Summarised %d/%d articles", count, len(records))
    return count


def step_ai_analysis(ctx: dict) -> int:
    """STEP: Run sentiment, topic, relevance, and entity analysis."""
    records = ctx["article_records"]
    count = 0
    for rec in records:
        try:
            analysis = analyse_article(rec["title"], rec["content"])
            rec.update(analysis)
            update_article_ai_fields(
                rec["id"],
                sentiment=analysis["sentiment"],
                sentiment_confidence=analysis["sentiment_confidence"],
                topic_primary=analysis["topic_primary"],
                topic_secondary=analysis["topic_secondary"],
                relevance_score=analysis["relevance_score"],
                entities_json=json.dumps(analysis["entities"]),
            )
            count += 1
        except Exception as exc:
            logger.error("AI analysis failed for '%s': %s", rec["title"][:50], exc)
    logger.info("AI-analysed %d/%d articles", count, len(records))
    return count


def step_quality_scoring(ctx: dict) -> dict:
    """STEP: Score summary quality (readability, length compliance)."""
    records = ctx["article_records"]
    quality = score_batch_quality(records)
    ctx["quality_stats"] = quality
    logger.info("Quality scored: avg=%.2f, readability=%.1f",
                quality["avg_overall"], quality["avg_readability"])
    return quality


def step_run_analytics(ctx: dict) -> dict:
    """STEP: Execute core SQL-based analytics queries."""
    metrics = run_analysis(ctx["digest_id"])
    ctx["metrics"] = metrics
    return metrics


def step_advanced_analytics(ctx: dict) -> dict:
    """STEP: Run advanced SQL analytics (CTEs, window functions)."""
    adv = run_advanced_analytics(ctx["digest_id"])
    ctx["advanced_metrics"] = adv
    return adv


def step_feed_health(ctx: dict) -> dict:
    """STEP: Check and log feed health metrics."""
    health = check_feed_health()
    ctx["feed_health"] = health
    return health


def step_format_digest(ctx: dict) -> str:
    """STEP: Format the digest message for Telegram."""
    metrics = ctx.get("metrics", {})
    records = ctx["article_records"]
    run_ts = ctx["run_timestamp"]
    message = format_digest(records, metrics, run_ts)
    ctx["message"] = message
    return message


def step_send_telegram(ctx: dict) -> bool:
    """STEP: Deliver digest via Telegram Bot API."""
    message = ctx["message"]
    sent_ok = send_telegram_message(message)
    ctx["sent_ok"] = sent_ok
    if sent_ok:
        for rec in ctx["article_records"]:
            mark_article_sent(rec["id"])
    return sent_ok


def step_finalise(ctx: dict) -> str:
    """STEP: Update digest status, generate recommendations."""
    digest_id = ctx["digest_id"]
    sent_ok = ctx.get("sent_ok", False)
    records = ctx.get("article_records", [])
    status = "completed" if sent_ok else "send_failed"
    sent_count = len(records) if sent_ok else 0
    update_digest_status(digest_id, status=status, articles_sent=sent_count)

    # Generate auto-tuning recommendations
    recs = generate_recommendations(digest_id)
    ctx["recommendations"] = recs
    for r in recs:
        logger.info("💡 Recommendation: %s", r)

    logger.info("Pipeline finished — status: %s", status)
    return status


# ---------------------------------------------------------------------------
# Pipeline orchestration
# ---------------------------------------------------------------------------
def run_pipeline() -> None:
    """Execute the complete digest pipeline using the WorkflowEngine."""
    run_ts = datetime.now(timezone.utc).isoformat()

    # Initialise
    init_db()
    digest_id = create_digest(run_ts)
    logger.info("Created digest #%d", digest_id)

    # Set up experiments
    runner = ExperimentRunner()
    runner.ensure_experiments_exist()

    # Build shared context
    ctx = {
        "digest_id": digest_id,
        "run_timestamp": run_ts,
        "experiment_runner": runner,
    }

    # Configure workflow engine
    engine = WorkflowEngine(workflow_name="BharatDigestPipeline")

    engine.register_step("fetch_articles", step_fetch_articles,
                         description="Fetch from 8 RSS feeds", max_retries=2)
    engine.register_step("store_articles", step_store_articles,
                         description="Save to SQLite", depends_on=["fetch_articles"])
    engine.register_step("summarise_articles", step_summarise_articles,
                         description="GPT-4o-mini summaries", depends_on=["store_articles"])
    engine.register_step("ai_analysis", step_ai_analysis,
                         description="Sentiment + topics + relevance", depends_on=["store_articles"])
    engine.register_step("quality_scoring", step_quality_scoring,
                         description="Summary quality scoring", depends_on=["summarise_articles"])
    engine.register_step("run_analytics", step_run_analytics,
                         description="Core SQL analytics", depends_on=["store_articles"])
    engine.register_step("advanced_analytics", step_advanced_analytics,
                         description="Advanced SQL (CTEs, windows)", depends_on=["store_articles"])
    engine.register_step("feed_health_check", step_feed_health,
                         description="Feed health monitoring")
    engine.register_step("format_digest", step_format_digest,
                         description="Format Telegram message", depends_on=["summarise_articles", "run_analytics"])
    engine.register_step("send_telegram", step_send_telegram,
                         description="Deliver via Telegram", max_retries=2, depends_on=["format_digest"])
    engine.register_step("finalise", step_finalise,
                         description="Close pipeline run", depends_on=["send_telegram"])

    # Execute
    result = engine.execute(initial_context=ctx)

    # Save step performance to database
    for sr in result.step_results:
        try:
            insert_step_performance(
                digest_id=digest_id, step_name=sr.step_name,
                started_at=sr.started_at, completed_at=sr.completed_at,
                duration_seconds=sr.duration_seconds, status=sr.status,
                error_message=sr.error_message,
            )
        except Exception:
            pass

    if result.status == "failed":
        update_digest_status(digest_id, status="error")


def main() -> None:
    """Entry point."""
    _setup_logging()
    run_pipeline()


if __name__ == "__main__":
    main()
