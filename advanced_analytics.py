"""
advanced_analytics.py — Complex SQL analytics with CTEs, window functions,
and cohort analysis.

Demonstrates strong SQL skills required by the JD: window functions
(ROW_NUMBER, LAG, AVG OVER), CTEs, subqueries, Shannon entropy,
anomaly detection, and cohort bucketing.
"""

import logging
import math
from collections import Counter
from datetime import datetime, timezone

import pandas as pd

from database import get_connection, insert_metric

logger = logging.getLogger(__name__)


def source_reliability_score(digest_id: int) -> str:
    """
    Track feed uptime and article quality over time using window functions.

    SQL Concepts: Window functions (AVG OVER, COUNT OVER), CTEs
    """
    query = """
    WITH feed_stats AS (
        SELECT
            source_name,
            is_reachable,
            articles_found,
            response_time_ms,
            checked_at,
            AVG(CAST(is_reachable AS REAL)) OVER (
                PARTITION BY source_name
                ORDER BY checked_at
                ROWS BETWEEN 6 PRECEDING AND CURRENT ROW
            ) AS rolling_uptime_7,
            AVG(response_time_ms) OVER (
                PARTITION BY source_name
                ORDER BY checked_at
                ROWS BETWEEN 6 PRECEDING AND CURRENT ROW
            ) AS rolling_response_time_7,
            ROW_NUMBER() OVER (
                PARTITION BY source_name
                ORDER BY checked_at DESC
            ) AS recency_rank
        FROM feed_health
    )
    SELECT
        source_name,
        ROUND(rolling_uptime_7 * 100, 1) AS uptime_pct,
        ROUND(rolling_response_time_7, 0) AS avg_response_ms
    FROM feed_stats
    WHERE recency_rank = 1
    ORDER BY uptime_pct DESC
    """
    try:
        with get_connection() as conn:
            df = pd.read_sql_query(query, conn)
        if df.empty:
            result = "No feed health data yet"
        else:
            parts = []
            for _, row in df.iterrows():
                parts.append(
                    f"{row['source_name']}: {row['uptime_pct']}% uptime, "
                    f"{row['avg_response_ms']}ms avg"
                )
            result = "; ".join(parts)
        insert_metric(digest_id, "source_reliability", result)
        return result
    except Exception as exc:
        logger.warning("Source reliability query failed: %s", exc)
        result = "Insufficient data"
        insert_metric(digest_id, "source_reliability", result)
        return result


def sentiment_trend_analysis(digest_id: int) -> str:
    """
    Rolling 7-day sentiment breakdown by source and topic.

    SQL Concepts: CTEs, GROUP BY with aggregation, window functions
    """
    query = """
    WITH recent_articles AS (
        SELECT
            a.sentiment,
            a.topic_primary,
            a.source,
            d.run_timestamp
        FROM articles a
        JOIN digests d ON a.digest_id = d.id
        WHERE a.sentiment IS NOT NULL
        ORDER BY d.run_timestamp DESC
        LIMIT 70
    ),
    sentiment_counts AS (
        SELECT
            sentiment,
            COUNT(*) AS cnt,
            ROUND(COUNT(*) * 100.0 / (SELECT COUNT(*) FROM recent_articles), 1) AS pct
        FROM recent_articles
        GROUP BY sentiment
    )
    SELECT sentiment, cnt, pct FROM sentiment_counts ORDER BY cnt DESC
    """
    try:
        with get_connection() as conn:
            df = pd.read_sql_query(query, conn)
        if df.empty:
            result = "No sentiment data yet"
        else:
            parts = [
                f"{row['sentiment']}: {row['cnt']} ({row['pct']}%)"
                for _, row in df.iterrows()
            ]
            result = "; ".join(parts)
        insert_metric(digest_id, "sentiment_trend", result)
        return result
    except Exception as exc:
        logger.warning("Sentiment trend query failed: %s", exc)
        result = "Insufficient data"
        insert_metric(digest_id, "sentiment_trend", result)
        return result


def topic_heatmap_data(digest_id: int) -> str:
    """
    Which topics appear on which days — temporal pattern detection.

    SQL Concepts: CTEs, strftime for date extraction, pivot-style aggregation
    """
    query = """
    WITH topic_days AS (
        SELECT
            a.topic_primary AS topic,
            CASE CAST(strftime('%w', d.run_timestamp) AS INTEGER)
                WHEN 0 THEN 'Sun' WHEN 1 THEN 'Mon'
                WHEN 2 THEN 'Tue' WHEN 3 THEN 'Wed'
                WHEN 4 THEN 'Thu' WHEN 5 THEN 'Fri'
                WHEN 6 THEN 'Sat'
            END AS day_of_week,
            COUNT(*) AS article_count
        FROM articles a
        JOIN digests d ON a.digest_id = d.id
        WHERE a.topic_primary IS NOT NULL
        GROUP BY a.topic_primary, strftime('%w', d.run_timestamp)
    )
    SELECT topic, day_of_week, article_count
    FROM topic_days
    ORDER BY article_count DESC
    LIMIT 20
    """
    try:
        with get_connection() as conn:
            df = pd.read_sql_query(query, conn)
        if df.empty:
            result = "No topic data yet"
        else:
            parts = [
                f"{row['topic']} on {row['day_of_week']}: {row['article_count']}"
                for _, row in df.iterrows()
            ]
            result = "; ".join(parts[:10])  # top 10 patterns
        insert_metric(digest_id, "topic_heatmap", result)
        return result
    except Exception as exc:
        logger.warning("Topic heatmap query failed: %s", exc)
        result = "Insufficient data"
        insert_metric(digest_id, "topic_heatmap", result)
        return result


def freshness_cohort_analysis(digest_id: int) -> str:
    """
    Group articles by publish-to-digest lag buckets.

    SQL Concepts: CASE WHEN bucketing, subqueries, aggregation
    """
    query = """
    SELECT
        CASE
            WHEN lag_minutes < 60 THEN '< 1 hour'
            WHEN lag_minutes BETWEEN 60 AND 240 THEN '1-4 hours'
            WHEN lag_minutes BETWEEN 241 AND 720 THEN '4-12 hours'
            WHEN lag_minutes BETWEEN 721 AND 1440 THEN '12-24 hours'
            ELSE '24+ hours'
        END AS freshness_bucket,
        COUNT(*) AS article_count,
        ROUND(AVG(lag_minutes), 1) AS avg_lag_in_bucket
    FROM (
        SELECT
            ROUND(
                (julianday(d.run_timestamp) - julianday(a.published_at)) * 1440,
                1
            ) AS lag_minutes
        FROM articles a
        JOIN digests d ON a.digest_id = d.id
        WHERE a.published_at IS NOT NULL
          AND julianday(d.run_timestamp) >= julianday(a.published_at)
    ) sub
    GROUP BY freshness_bucket
    ORDER BY MIN(lag_minutes)
    """
    try:
        with get_connection() as conn:
            df = pd.read_sql_query(query, conn)
        if df.empty:
            result = "No freshness data yet"
        else:
            parts = [
                f"{row['freshness_bucket']}: {row['article_count']} articles "
                f"(avg {row['avg_lag_in_bucket']} min)"
                for _, row in df.iterrows()
            ]
            result = "; ".join(parts)
        insert_metric(digest_id, "freshness_cohorts", result)
        return result
    except Exception as exc:
        logger.warning("Freshness cohort query failed: %s", exc)
        result = "Insufficient data"
        insert_metric(digest_id, "freshness_cohorts", result)
        return result


def source_diversity_index(digest_id: int) -> str:
    """
    Calculate Shannon entropy to measure source diversity per digest.

    Higher entropy = more diverse source distribution.
    SQL Concepts: Aggregation + Python-side calculation
    """
    try:
        with get_connection() as conn:
            df = pd.read_sql_query(
                "SELECT source, COUNT(*) AS cnt "
                "FROM articles WHERE digest_id = ? GROUP BY source",
                conn, params=(digest_id,),
            )
        if df.empty:
            result = "No data"
            insert_metric(digest_id, "source_diversity_index", result)
            return result

        total = df["cnt"].sum()
        probabilities = df["cnt"] / total
        entropy = -sum(p * math.log2(p) for p in probabilities if p > 0)
        max_entropy = math.log2(len(df)) if len(df) > 1 else 1.0
        normalised = round(entropy / max_entropy, 3) if max_entropy > 0 else 0.0

        result = (
            f"Shannon entropy: {round(entropy, 3)} | "
            f"Normalised: {normalised} | "
            f"Sources: {len(df)} | "
            f"{'High' if normalised > 0.7 else 'Medium' if normalised > 0.4 else 'Low'} diversity"
        )
        insert_metric(digest_id, "source_diversity_index", result)
        return result
    except Exception as exc:
        logger.warning("Diversity index failed: %s", exc)
        result = "Insufficient data"
        insert_metric(digest_id, "source_diversity_index", result)
        return result


def anomaly_detection(digest_id: int) -> str:
    """
    Flag runs where article count deviates >2σ from rolling average.

    SQL Concepts: Window functions (AVG OVER, stddev via subquery), LAG
    """
    query = """
    WITH digest_stats AS (
        SELECT
            id,
            run_timestamp,
            total_articles,
            AVG(total_articles) OVER (
                ORDER BY run_timestamp
                ROWS BETWEEN 6 PRECEDING AND CURRENT ROW
            ) AS rolling_avg_7,
            LAG(total_articles, 1) OVER (
                ORDER BY run_timestamp
            ) AS prev_total
        FROM digests
    )
    SELECT
        id, run_timestamp, total_articles,
        ROUND(rolling_avg_7, 1) AS rolling_avg,
        prev_total,
        CASE
            WHEN prev_total IS NOT NULL
            THEN ROUND(
                (CAST(total_articles AS REAL) - prev_total) * 100.0 / NULLIF(prev_total, 0),
                1
            )
            ELSE NULL
        END AS pct_change
    FROM digest_stats
    ORDER BY run_timestamp DESC
    LIMIT 10
    """
    try:
        with get_connection() as conn:
            df = pd.read_sql_query(query, conn)
        if df.empty or len(df) < 2:
            result = "Insufficient runs for anomaly detection"
            insert_metric(digest_id, "anomaly_detection", result)
            return result

        # Calculate standard deviation from rolling data
        std_dev = df["total_articles"].std()
        mean_val = df["total_articles"].mean()
        latest = df.iloc[0]

        anomalies = []
        if std_dev > 0:
            z_score = abs(latest["total_articles"] - mean_val) / std_dev
            if z_score > 2:
                anomalies.append(
                    f"Article count anomaly (z={round(z_score, 2)}): "
                    f"got {latest['total_articles']} vs avg {round(mean_val, 1)}"
                )

        if latest["pct_change"] is not None and abs(latest["pct_change"]) > 50:
            anomalies.append(
                f"Large change from previous run: {latest['pct_change']}%"
            )

        result = "; ".join(anomalies) if anomalies else "No anomalies detected"
        insert_metric(digest_id, "anomaly_detection", result)
        return result
    except Exception as exc:
        logger.warning("Anomaly detection failed: %s", exc)
        result = "Insufficient data"
        insert_metric(digest_id, "anomaly_detection", result)
        return result


def relevance_distribution(digest_id: int) -> str:
    """
    Distribution of relevance scores for current digest.

    SQL Concepts: CASE WHEN, GROUP BY, aggregation
    """
    query = """
    SELECT
        CASE
            WHEN relevance_score >= 8 THEN 'High (8-10)'
            WHEN relevance_score >= 5 THEN 'Medium (5-7)'
            WHEN relevance_score >= 1 THEN 'Low (1-4)'
            ELSE 'Unscored'
        END AS relevance_tier,
        COUNT(*) AS count,
        ROUND(AVG(relevance_score), 1) AS avg_score
    FROM articles
    WHERE digest_id = ?
    GROUP BY relevance_tier
    ORDER BY avg_score DESC
    """
    try:
        with get_connection() as conn:
            df = pd.read_sql_query(query, conn, params=(digest_id,))
        if df.empty:
            result = "No relevance data"
        else:
            parts = [
                f"{row['relevance_tier']}: {row['count']} articles (avg {row['avg_score']})"
                for _, row in df.iterrows()
            ]
            result = "; ".join(parts)
        insert_metric(digest_id, "relevance_distribution", result)
        return result
    except Exception as exc:
        logger.warning("Relevance distribution failed: %s", exc)
        result = "Insufficient data"
        insert_metric(digest_id, "relevance_distribution", result)
        return result


def pipeline_performance_summary(digest_id: int) -> str:
    """
    Aggregate pipeline step performance with bottleneck detection.

    SQL Concepts: Subqueries, aggregation, CASE WHEN
    """
    query = """
    SELECT
        step_name,
        duration_seconds,
        status,
        CASE
            WHEN duration_seconds > 30 THEN '🔴 Slow'
            WHEN duration_seconds > 10 THEN '🟡 Moderate'
            ELSE '🟢 Fast'
        END AS speed_indicator
    FROM step_performance
    WHERE digest_id = ?
    ORDER BY duration_seconds DESC
    """
    try:
        with get_connection() as conn:
            df = pd.read_sql_query(query, conn, params=(digest_id,))
        if df.empty:
            result = "No step performance data"
        else:
            total = df["duration_seconds"].sum()
            bottleneck = df.iloc[0]
            parts = [
                f"Total: {round(total, 1)}s",
                f"Bottleneck: {bottleneck['step_name']} "
                f"({round(bottleneck['duration_seconds'], 1)}s "
                f"{bottleneck['speed_indicator']})",
            ]
            fast = (df["duration_seconds"] <= 10).sum()
            parts.append(f"Fast steps: {fast}/{len(df)}")
            result = "; ".join(parts)
        insert_metric(digest_id, "pipeline_performance", result)
        return result
    except Exception as exc:
        logger.warning("Pipeline performance query failed: %s", exc)
        result = "No performance data"
        insert_metric(digest_id, "pipeline_performance", result)
        return result


def run_advanced_analytics(digest_id: int) -> dict[str, str]:
    """Execute all advanced analytics queries for the given digest."""
    logger.info("Running advanced analytics for digest %d", digest_id)

    return {
        "source_reliability": source_reliability_score(digest_id),
        "sentiment_trend": sentiment_trend_analysis(digest_id),
        "topic_heatmap": topic_heatmap_data(digest_id),
        "freshness_cohorts": freshness_cohort_analysis(digest_id),
        "source_diversity": source_diversity_index(digest_id),
        "anomaly_detection": anomaly_detection(digest_id),
        "relevance_distribution": relevance_distribution(digest_id),
        "pipeline_performance": pipeline_performance_summary(digest_id),
    }
