"""
dashboard.py — Premium multi-page Streamlit dashboard.

Six pages: Live Digest, Analytics Command Center, Experiment Lab,
System Health, Feedback & Tuning, SQL Playground.

Usage:
    streamlit run dashboard.py
"""

import json
import sqlite3

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from database import (
    init_db, get_connection, fetch_all_digests, fetch_articles_for_digest,
    fetch_latest_digest, fetch_all_metrics, fetch_step_performance,
    fetch_feed_health_history, fetch_quality_scores, fetch_all_experiments,
    fetch_experiment_results,
)
from experiments import analyse_experiment

# ---------------------------------------------------------------------------
# Page config & theme
# ---------------------------------------------------------------------------
st.set_page_config(
    page_title="Bharat Daily Digest — AI Command Center",
    page_icon="🇮🇳",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Custom CSS for premium look
st.markdown("""
<style>
    .stApp { background-color: #0e1117; }
    .metric-card {
        background: linear-gradient(135deg, #1a1a2e 0%, #16213e 100%);
        border-radius: 12px; padding: 20px; margin: 8px 0;
        border: 1px solid #2d3748;
    }
    .metric-value { font-size: 2rem; font-weight: 700; color: #f97316; }
    .metric-label { font-size: 0.85rem; color: #94a3b8; text-transform: uppercase; }
    .sentiment-positive { color: #22c55e; font-weight: 600; }
    .sentiment-negative { color: #ef4444; font-weight: 600; }
    .sentiment-neutral { color: #eab308; font-weight: 600; }
    .topic-badge {
        display: inline-block; padding: 3px 10px; border-radius: 12px;
        font-size: 0.8rem; margin: 2px; background: #1e293b; color: #e2e8f0;
        border: 1px solid #334155;
    }
    div[data-testid="stSidebar"] { background: linear-gradient(180deg, #0f172a 0%, #1e1b4b 100%); }
    h1 { color: #f97316 !important; }
    h2 { color: #e2e8f0 !important; }
    h3 { color: #cbd5e1 !important; }
</style>
""", unsafe_allow_html=True)

init_db()

# ---------------------------------------------------------------------------
# Sidebar navigation
# ---------------------------------------------------------------------------
st.sidebar.markdown("## 🇮🇳 Bharat Digest")
st.sidebar.markdown("*AI-Powered News Intelligence*")
st.sidebar.divider()

page = st.sidebar.radio(
    "Navigation",
    [
        "📰 Live Digest",
        "📊 Analytics Center",
        "🔬 Experiment Lab",
        "🏥 System Health",
        "🔄 Feedback & Tuning",
        "📋 SQL Playground",
    ],
    label_visibility="collapsed",
)

st.sidebar.divider()
st.sidebar.caption("Built for Lokal · AI Strategy Intern Project")


# ---------------------------------------------------------------------------
# Helper functions
# ---------------------------------------------------------------------------
def _sentiment_badge(sentiment: str) -> str:
    """Return an HTML badge for sentiment."""
    colors = {"positive": "#22c55e", "negative": "#ef4444", "neutral": "#eab308"}
    icons = {"positive": "😊", "negative": "😟", "neutral": "😐"}
    color = colors.get(sentiment, "#94a3b8")
    icon = icons.get(sentiment, "❓")
    return (
        f'<span style="color:{color};font-weight:600;">'
        f'{icon} {sentiment.title()}</span>'
    )


def _relevance_bar(score: int) -> str:
    """Return an HTML progress bar for relevance score."""
    if score is None:
        return "N/A"
    color = "#22c55e" if score >= 7 else "#eab308" if score >= 4 else "#ef4444"
    width = score * 10
    return (
        f'<div style="background:#1e293b;border-radius:6px;height:12px;width:100px;display:inline-block;">'
        f'<div style="background:{color};border-radius:6px;height:12px;width:{width}px;"></div>'
        f'</div> <span style="color:{color};font-weight:600;">{score}/10</span>'
    )


# =====================================================================
# PAGE 1: LIVE DIGEST
# =====================================================================
if page == "📰 Live Digest":
    st.title("📰 Live Digest")
    st.markdown("Latest AI-analysed news digest for tier-2/3 Bharat")
    st.divider()

    latest = fetch_latest_digest()
    if not latest:
        st.info("No digests found yet. Run `python main.py` to generate one.")
    else:
        # KPI row
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("📅 Run Time", latest["run_timestamp"][:16])
        c2.metric("📄 Articles", latest["total_articles"])
        c3.metric("📤 Sent", latest["articles_sent"])
        c4.metric("🔄 Status", latest["status"].upper())

        st.divider()
        articles = fetch_articles_for_digest(latest["id"])

        if not articles:
            st.warning("No articles in this digest.")
        else:
            for i, art in enumerate(articles, 1):
                with st.expander(f"**{i}. {art['title']}**", expanded=(i <= 3)):
                    cols = st.columns([2, 1, 1, 1])
                    cols[0].markdown(f"📰 **{art['source']}**  ·  🕐 {art.get('published_at', 'N/A')}")
                    if art.get("sentiment"):
                        cols[1].markdown(_sentiment_badge(art["sentiment"]), unsafe_allow_html=True)
                    if art.get("topic_primary"):
                        cols[2].markdown(f'<span class="topic-badge">{art["topic_primary"]}</span>',
                                         unsafe_allow_html=True)
                    if art.get("relevance_score"):
                        cols[3].markdown(_relevance_bar(art["relevance_score"]), unsafe_allow_html=True)

                    if art.get("summary"):
                        st.write(art["summary"])

                    # Show entities if available
                    if art.get("entities_json"):
                        try:
                            entities = json.loads(art["entities_json"])
                            tags = []
                            for key in ("locations", "schemes", "people"):
                                for val in entities.get(key, []):
                                    tags.append(f"`{val}`")
                            if tags:
                                st.markdown("**Entities:** " + " ".join(tags[:8]))
                        except Exception:
                            pass

                    if art.get("url"):
                        st.markdown(f"[Read full article →]({art['url']})")


# =====================================================================
# PAGE 2: ANALYTICS COMMAND CENTER
# =====================================================================
elif page == "📊 Analytics Center":
    st.title("📊 Analytics Command Center")
    st.markdown("SQL-driven insights across all pipeline runs")
    st.divider()

    # Source distribution chart
    col1, col2 = st.columns(2)

    with col1:
        st.subheader("Articles per Source")
        with get_connection() as conn:
            df_src = pd.read_sql_query(
                "SELECT source, COUNT(*) AS count FROM articles "
                "GROUP BY source ORDER BY count DESC", conn
            )
        if not df_src.empty:
            fig = px.bar(df_src, x="source", y="count",
                         color="count", color_continuous_scale="Oranges",
                         labels={"source": "Source", "count": "Articles"})
            fig.update_layout(paper_bgcolor="rgba(0,0,0,0)",
                              plot_bgcolor="rgba(0,0,0,0)",
                              font_color="#e2e8f0", showlegend=False)
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.info("No data yet.")

    with col2:
        st.subheader("Sentiment Distribution")
        with get_connection() as conn:
            df_sent = pd.read_sql_query(
                "SELECT sentiment, COUNT(*) AS count FROM articles "
                "WHERE sentiment IS NOT NULL GROUP BY sentiment", conn
            )
        if not df_sent.empty:
            colors = {"positive": "#22c55e", "negative": "#ef4444", "neutral": "#eab308"}
            fig = px.pie(df_sent, values="count", names="sentiment",
                         color="sentiment",
                         color_discrete_map=colors)
            fig.update_layout(paper_bgcolor="rgba(0,0,0,0)",
                              font_color="#e2e8f0")
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.info("No sentiment data yet.")

    st.divider()

    # Topic and trend charts
    col3, col4 = st.columns(2)

    with col3:
        st.subheader("Topic Categories")
        with get_connection() as conn:
            df_topic = pd.read_sql_query(
                "SELECT topic_primary AS topic, COUNT(*) AS count FROM articles "
                "WHERE topic_primary IS NOT NULL GROUP BY topic_primary "
                "ORDER BY count DESC", conn
            )
        if not df_topic.empty:
            fig = px.treemap(df_topic, path=["topic"], values="count",
                             color="count", color_continuous_scale="Purples")
            fig.update_layout(paper_bgcolor="rgba(0,0,0,0)",
                              font_color="#e2e8f0")
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.info("No topic data yet.")

    with col4:
        st.subheader("Articles Over Time")
        with get_connection() as conn:
            df_trend = pd.read_sql_query(
                "SELECT run_timestamp, total_articles FROM digests "
                "ORDER BY run_timestamp", conn
            )
        if not df_trend.empty:
            df_trend["run_timestamp"] = pd.to_datetime(df_trend["run_timestamp"])
            fig = px.line(df_trend, x="run_timestamp", y="total_articles",
                          markers=True, color_discrete_sequence=["#f97316"])
            fig.update_layout(paper_bgcolor="rgba(0,0,0,0)",
                              plot_bgcolor="rgba(0,0,0,0)",
                              font_color="#e2e8f0")
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.info("No trend data yet.")

    st.divider()
    st.subheader("📋 All Run Metrics")
    metrics = fetch_all_metrics()
    if metrics:
        df_m = pd.DataFrame(metrics)
        display_cols = [c for c in ["run_timestamp", "metric_name", "metric_value"] if c in df_m.columns]
        st.dataframe(df_m[display_cols], use_container_width=True)
    else:
        st.info("No metrics yet.")


# =====================================================================
# PAGE 3: EXPERIMENT LAB
# =====================================================================
elif page == "🔬 Experiment Lab":
    st.title("🔬 Experiment Lab")
    st.markdown("A/B testing for prompts, strategies, and pipeline configurations")
    st.divider()

    experiments = fetch_all_experiments()
    if not experiments:
        st.info("No experiments created yet. Run `python main.py` to initialise default experiments.")
    else:
        for exp in experiments:
            with st.expander(f"**{exp['name']}** — {exp['status'].upper()}", expanded=True):
                st.markdown(f"*{exp.get('description', 'No description')}*")
                variants = json.loads(exp["variants_json"])
                st.markdown(f"**Variants:** {', '.join(variants)}")
                st.markdown(f"**Created:** {exp['created_at'][:16]}")

                # Analyse results
                analysis = analyse_experiment(exp["id"])
                if analysis["status"] == "no_data":
                    st.warning("No results recorded yet for this experiment.")
                else:
                    # Show variant comparison
                    cols = st.columns(len(analysis["variants"]))
                    for idx, (variant, stats) in enumerate(analysis["variants"].items()):
                        with cols[idx]:
                            is_winner = variant == analysis.get("winner")
                            label = f"{'🏆 ' if is_winner else ''}{variant}"
                            st.metric(label, f"{stats['mean']:.3f}",
                                      f"n={stats['count']}")
                            st.caption(f"σ = {stats['std_dev']:.3f}")

                    sig = analysis.get("significance", "unknown")
                    if sig == "significant":
                        st.success(f"✅ Statistically significant! Winner: **{analysis['winner']}**")
                    elif sig == "not_significant":
                        st.warning("⚠️ Not yet statistically significant. Need more data.")
                    else:
                        st.info(f"ℹ️ Status: {sig}")


# =====================================================================
# PAGE 4: SYSTEM HEALTH
# =====================================================================
elif page == "🏥 System Health":
    st.title("🏥 System Health Monitor")
    st.markdown("Feed health, pipeline performance, and API monitoring")
    st.divider()

    # Feed health table
    st.subheader("📡 Feed Health History")
    health_data = fetch_feed_health_history(50)
    if health_data:
        df_health = pd.DataFrame(health_data)
        # Color-code reachability
        st.dataframe(
            df_health[["source_name", "checked_at", "is_reachable",
                        "articles_found", "avg_article_age_minutes", "response_time_ms"]],
            use_container_width=True,
        )

        # Response time chart
        st.subheader("⏱️ Feed Response Times")
        fig = px.bar(df_health, x="source_name", y="response_time_ms",
                     color="is_reachable",
                     color_discrete_map={1: "#22c55e", 0: "#ef4444"},
                     labels={"response_time_ms": "Response Time (ms)"})
        fig.update_layout(paper_bgcolor="rgba(0,0,0,0)",
                          plot_bgcolor="rgba(0,0,0,0)",
                          font_color="#e2e8f0")
        st.plotly_chart(fig, use_container_width=True)
    else:
        st.info("No feed health data yet. Run `python main.py` first.")

    st.divider()

    # Pipeline step performance
    st.subheader("⚡ Pipeline Step Performance")
    perf_data = fetch_step_performance()
    if perf_data:
        df_perf = pd.DataFrame(perf_data)
        fig = px.bar(df_perf, x="step_name", y="duration_seconds",
                     color="status",
                     color_discrete_map={"success": "#22c55e",
                                         "failed": "#ef4444",
                                         "skipped": "#94a3b8"},
                     labels={"duration_seconds": "Duration (s)"})
        fig.update_layout(paper_bgcolor="rgba(0,0,0,0)",
                          plot_bgcolor="rgba(0,0,0,0)",
                          font_color="#e2e8f0")
        st.plotly_chart(fig, use_container_width=True)

        st.dataframe(
            df_perf[["step_name", "duration_seconds", "status", "run_timestamp"]],
            use_container_width=True,
        )
    else:
        st.info("No step performance data yet.")


# =====================================================================
# PAGE 5: FEEDBACK & TUNING
# =====================================================================
elif page == "🔄 Feedback & Tuning":
    st.title("🔄 Feedback & Tuning")
    st.markdown("Quality scores, prompt effectiveness, and auto-tuning recommendations")
    st.divider()

    # Quality scores
    st.subheader("📝 Summary Quality Scores")
    quality_data = fetch_quality_scores(50)
    if quality_data:
        df_q = pd.DataFrame(quality_data)

        # KPI cards
        c1, c2, c3 = st.columns(3)
        c1.metric("Avg Readability", f"{df_q['readability_score'].mean():.1f}")
        c2.metric("Avg Length Compliance", f"{df_q['length_compliance'].mean():.2f}")
        c3.metric("Avg Overall Quality", f"{df_q['overall_quality'].mean():.2f}")

        # Quality over time
        fig = px.scatter(df_q, x="scored_at", y="overall_quality",
                         color="source", size="readability_score",
                         hover_data=["title"],
                         color_discrete_sequence=px.colors.qualitative.Set2)
        fig.update_layout(paper_bgcolor="rgba(0,0,0,0)",
                          plot_bgcolor="rgba(0,0,0,0)",
                          font_color="#e2e8f0",
                          title="Quality Scores Over Time")
        st.plotly_chart(fig, use_container_width=True)

        st.dataframe(
            df_q[["title", "source", "readability_score",
                   "length_compliance", "overall_quality"]],
            use_container_width=True,
        )
    else:
        st.info("No quality data yet.")

    st.divider()

    # Auto recommendations
    st.subheader("💡 Auto-Tuning Recommendations")
    with get_connection() as conn:
        recs = conn.execute(
            "SELECT metric_value FROM run_metrics "
            "WHERE metric_name = 'auto_recommendations' "
            "ORDER BY id DESC LIMIT 1"
        ).fetchone()
    if recs:
        for r in dict(recs)["metric_value"].split(" | "):
            st.markdown(f"- {r}")
    else:
        st.info("No recommendations yet. Run the pipeline to generate insights.")


# =====================================================================
# PAGE 6: SQL PLAYGROUND
# =====================================================================
elif page == "📋 SQL Playground":
    st.title("📋 SQL Playground")
    st.markdown("Run custom queries against the Bharat Digest database")
    st.divider()

    # Pre-built queries
    sample_queries = {
        "Select a query...": "",
        "Top sources by article count": (
            "SELECT source, COUNT(*) AS articles, "
            "ROUND(AVG(relevance_score), 1) AS avg_relevance "
            "FROM articles GROUP BY source ORDER BY articles DESC"
        ),
        "Sentiment by topic": (
            "SELECT topic_primary, sentiment, COUNT(*) AS count "
            "FROM articles WHERE sentiment IS NOT NULL AND topic_primary IS NOT NULL "
            "GROUP BY topic_primary, sentiment ORDER BY count DESC"
        ),
        "Pipeline step timing": (
            "SELECT step_name, ROUND(AVG(duration_seconds), 2) AS avg_duration, "
            "COUNT(*) AS runs, "
            "ROUND(MIN(duration_seconds), 2) AS min_s, "
            "ROUND(MAX(duration_seconds), 2) AS max_s "
            "FROM step_performance GROUP BY step_name ORDER BY avg_duration DESC"
        ),
        "Feed reliability": (
            "SELECT source_name, COUNT(*) AS checks, "
            "SUM(is_reachable) AS successes, "
            "ROUND(AVG(response_time_ms), 0) AS avg_ms, "
            "ROUND(AVG(is_reachable) * 100, 1) AS uptime_pct "
            "FROM feed_health GROUP BY source_name ORDER BY uptime_pct"
        ),
        "Quality trend (last 20)": (
            "SELECT a.title, a.source, qs.readability_score, "
            "qs.length_compliance, qs.overall_quality, qs.scored_at "
            "FROM quality_scores qs JOIN articles a ON qs.article_id = a.id "
            "ORDER BY qs.scored_at DESC LIMIT 20"
        ),
        "Experiment results summary": (
            "SELECT e.name AS experiment, er.variant, "
            "COUNT(*) AS samples, ROUND(AVG(er.metric_value), 3) AS avg_value, "
            "ROUND(MIN(er.metric_value), 3) AS min_val, "
            "ROUND(MAX(er.metric_value), 3) AS max_val "
            "FROM experiment_results er JOIN experiments e ON er.experiment_id = e.id "
            "GROUP BY e.name, er.variant"
        ),
    }

    selected = st.selectbox("📚 Sample Queries", list(sample_queries.keys()))
    query = st.text_area(
        "SQL Query",
        value=sample_queries.get(selected, ""),
        height=120,
        placeholder="SELECT * FROM articles LIMIT 10",
    )

    if st.button("▶️ Run Query", type="primary"):
        if query.strip():
            try:
                with get_connection() as conn:
                    df_result = pd.read_sql_query(query, conn)
                st.success(f"✅ {len(df_result)} rows returned")
                st.dataframe(df_result, use_container_width=True)
            except Exception as exc:
                st.error(f"❌ Query error: {exc}")
        else:
            st.warning("Please enter a SQL query.")

    st.divider()
    st.subheader("📐 Database Schema")
    st.code("""
Tables:
  digests          — Pipeline run records
  articles         — Individual articles with AI fields
  run_metrics      — Per-run analytics metrics
  step_performance — Pipeline step timing data
  quality_scores   — Summary quality assessments
  feed_health      — Feed monitoring history
  experiments      — A/B test definitions
  experiment_results — Experiment metric data
    """, language="text")
