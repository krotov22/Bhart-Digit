# 🇮🇳 Bharat Daily Digest

**AI-powered regional news aggregation, intelligence, and automation platform for tier-2/3 India.**

> Built as a portfolio project for the **AI Strategy Intern** role at **Lokal** — demonstrating AI/ML integrations, workflow automation, SQL analytics, feedback loops, experimentation, and data-driven decision making.

---

## 🎯 Skills Demonstrated (mapped to JD)

| JD Requirement | Implementation |
|---|---|
| **AI/ML integrations (OpenAI APIs)** | 4 AI analysis functions: sentiment, topic classification, relevance scoring, entity extraction — all using structured JSON output |
| **Build automations (n8n-like workflows)** | Custom `WorkflowEngine` with configurable steps, JSON config, retries, dependency management |
| **SQL-based analysis & reporting** | 13+ SQL queries using CTEs, window functions (`ROW_NUMBER`, `LAG`, `AVG OVER`), Shannon entropy, anomaly detection |
| **Feedback loops & process improvement** | Quality scoring (Flesch readability), feed health monitoring, auto-tuning recommendations |
| **Run experiments & analyse outcomes** | A/B testing framework for prompts with hash-based variant assignment and statistical significance testing |
| **API integrations** | OpenAI API, Telegram Bot API, RSS feed parsing, structured JSON output |
| **Python proficiency** | Clean architecture, type hints, dataclasses, error handling, logging |
| **Data-first approach** | 8-table SQLite schema, pandas analytics, Plotly visualisations |

---

## ⚡ Quick Start

```bash
cd bharat-digest
pip install -r requirements.txt
copy .env.example .env     # then add your API keys
python main.py             # run full pipeline once
streamlit run dashboard.py # launch analytics dashboard
```

### Environment Variables

```
OPENAI_API_KEY=sk-...
TELEGRAM_BOT_TOKEN=123456:ABC-DEF...
TELEGRAM_CHAT_ID=-100123456789
```

---

## 📁 Project Structure

```
bharat-digest/
├── main.py               # Pipeline orchestrator (WorkflowEngine)
├── workflow_engine.py     # n8n-style automation engine
├── workflow_config.json   # Pipeline step configuration (toggle on/off)
│
├── fetcher.py             # RSS ingestion, deduplication, freshness filter
├── summariser.py          # OpenAI GPT-4o-mini summarisation
├── ai_engine.py           # Sentiment, topics, relevance, entity extraction
│
├── analyser.py            # Core SQL analytics (5 queries)
├── advanced_analytics.py  # Advanced SQL (CTEs, window functions, 8 queries)
│
├── feedback.py            # Quality scoring, feed health, auto-tuning
├── experiments.py         # A/B testing framework
│
├── database.py            # 8-table SQLite schema + CRUD
├── formatter.py           # Telegram HTML message builder
├── sender.py              # Telegram delivery with retry
├── scheduler.py           # APScheduler daily 8:00 AM IST
├── dashboard.py           # 6-page Streamlit analytics dashboard
│
├── config.py              # All configuration constants
├── requirements.txt
├── .env.example
└── README.md
```

---

## 🔄 Pipeline Flow (WorkflowEngine)

```
┌─────────────────────────────────────────────────────────────┐
│                    WORKFLOW ENGINE                            │
│                                                              │
│  1. fetch_articles ──→ 8 RSS feeds, deduplicate, top 10     │
│  2. store_articles ──→ Save to SQLite                        │
│  3. summarise      ──→ GPT-4o-mini 2-sentence summaries     │
│  4. ai_analysis    ──→ Sentiment + Topic + Relevance + NER  │
│  5. quality_score  ──→ Flesch readability + length check     │
│  6. analytics      ──→ 5 core SQL metrics                    │
│  7. adv_analytics  ──→ 8 advanced SQL queries (CTEs/windows)│
│  8. feed_health    ──→ Monitor feed uptime + response time   │
│  9. format_digest  ──→ Build Telegram HTML message           │
│ 10. send_telegram  ──→ Deliver via Bot API                   │
│ 11. finalise       ──→ Auto-tuning recommendations           │
│                                                              │
│  Each step: configurable · retryable · timed · logged        │
└─────────────────────────────────────────────────────────────┘
```

---

## 🤖 AI Engine (ai_engine.py)

Four AI capabilities beyond basic summarisation:

| Function | What it does | Output |
|----------|-------------|--------|
| `analyse_sentiment()` | Classify article mood | `{"label": "positive", "confidence": 0.87}` |
| `classify_topic()` | Categorise into Lokal-relevant topics | `{"primary": "Jobs", "secondary": "Government Schemes"}` |
| `score_relevance()` | Rate tier-2/3 audience relevance (1-10) | `{"score": 8, "reason": "..."}` |
| `extract_entities()` | Pull locations, schemes, amounts, people | `{"locations": ["Delhi"], ...}` |

**Topic Categories** (aligned with Lokal's verticals):
Jobs & Employment · Agriculture & Farming · Education & Skills · Government Schemes · Health & Wellness · Technology & Digital · Local News & Events · Business & Finance · Infrastructure · Weather

---

## 📊 SQL Analytics

### Core Analytics (analyser.py)
1. Articles per Source — distribution across feeds
2. Top 5 Keywords — frequent meaningful words in titles
3. Avg Publish-to-Digest Lag — freshness in minutes
4. Processed vs Sent — delivery success rate
5. Weekly Trend — runs per day of week

### Advanced Analytics (advanced_analytics.py)
6. **Source Reliability** — Rolling 7-run uptime using `AVG() OVER (ROWS BETWEEN)`
7. **Sentiment Trends** — CTE-based sentiment distribution
8. **Topic Heatmap** — Topic × Day-of-week pattern via `strftime`
9. **Freshness Cohorts** — `CASE WHEN` bucketing (< 1hr, 1-4hr, etc.)
10. **Source Diversity** — Shannon entropy calculation
11. **Anomaly Detection** — `LAG()` + z-score deviation flagging
12. **Relevance Distribution** — Tier bucketing with aggregation
13. **Pipeline Performance** — Step bottleneck analysis

---

## 🔬 Experiment Framework (experiments.py)

Built-in A/B experiments:

| Experiment | Variants | What it tests |
|-----------|----------|---------------|
| `summary_style_v1` | concise / detailed | Prompt brevity vs detail |
| `tone_experiment` | neutral / empathetic | Tone impact on quality |
| `selection_strategy` | freshness / diversity | Article selection logic |

**Features:**
- Hash-based deterministic variant assignment
- Statistical significance testing (t-test approximation)
- Per-variant metrics (mean, std, min, max)
- Winner detection with confidence

---

## 🔄 Feedback Loop (feedback.py)

| Component | What it does |
|-----------|-------------|
| **Quality Scoring** | Flesch readability + length compliance → 0-1 score per summary |
| **Feed Health Monitor** | Tracks uptime, response time, article freshness per source |
| **Auto-Tuning** | Generates actionable recommendations from data patterns |

Example recommendations:
- *"⚠️ BBC Hindi has 60% failure rate. Consider disabling."*
- *"📝 Low summary quality (0.38). Revise prompt."*
- *"🎯 Avg relevance 3.2/10. Filter low-scoring articles."*

---

## 🖥️ Dashboard (6 Pages)

Run `streamlit run dashboard.py`:

| Page | What it shows |
|------|---------------|
| 📰 **Live Digest** | Articles with sentiment badges, topic tags, relevance bars, entity chips |
| 📊 **Analytics Center** | Source bar chart, sentiment pie, topic treemap, trend line (Plotly) |
| 🔬 **Experiment Lab** | Active A/B tests, variant comparison, significance indicators |
| 🏥 **System Health** | Feed health table, response time chart, pipeline step timing |
| 🔄 **Feedback & Tuning** | Quality score scatter plot, auto-tuning recommendations |
| 📋 **SQL Playground** | Run custom SQL with 6 pre-built sample queries |

---

## 🗃️ Database Schema (8 tables)

| Table | Purpose |
|-------|---------|
| `digests` | Pipeline run records |
| `articles` | Articles with AI fields (sentiment, topic, relevance, entities) |
| `run_metrics` | Per-run analytics metrics |
| `step_performance` | Pipeline step timing and status |
| `quality_scores` | Summary quality assessments |
| `feed_health` | Feed monitoring history |
| `experiments` | A/B test definitions |
| `experiment_results` | Experiment metric data |

---

## 🔧 n8n Workflow Automations

4 production-ready n8n workflows + a FastAPI webhook server:

| Workflow | Trigger | What it does |
|----------|---------|-------------|
| `daily_news_digest.json` | Daily 8 AM | RSS → AI summarise + sentiment → Telegram |
| `feed_health_monitor.json` | Daily 7:30 AM | Check all 8 feeds → alert on failures |
| `content_quality_analyzer.json` | Webhook (POST) | AI quality scoring → low-quality alerts |
| `weekly_analytics_report.json` | Monday 9 AM | AI executive summary → weekly Telegram report |

**Webhook Server** (`webhook_server.py`):
```bash
uvicorn webhook_server:app --host 0.0.0.0 --port 8000
```
Endpoints: `/api/log-run`, `/api/feed-health`, `/api/weekly-stats`, `/api/trigger-pipeline`

📖 **Full setup guide:** See `n8n-workflows/N8N_SETUP_GUIDE.md`

---

## 📋 Tech Stack

| Component | Technology |
|-----------|------------|
| AI/ML | OpenAI GPT-4o-mini (structured JSON output) |
| Automation (Python) | Custom WorkflowEngine (n8n-inspired) |
| Automation (n8n) | 4 importable n8n workflow JSONs |
| Webhook API | FastAPI + Uvicorn |
| Data Storage | SQLite + pandas |
| Analytics | SQL (CTEs, window functions, subqueries) |
| Delivery | Telegram Bot API |
| Dashboard | Streamlit + Plotly |
| Scheduling | APScheduler |
| Config | python-dotenv + JSON workflow config |

---

## 📄 License

MIT
