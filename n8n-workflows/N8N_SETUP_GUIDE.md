# 🔧 n8n Automation Setup Guide

## Overview

This project includes **4 production-ready n8n workflows** that automate the Bharat Daily Digest pipeline using visual workflow automation, plus a **FastAPI webhook server** for n8n ↔ Python integration.

---

## Architecture

```
┌──────────────────────────────────────────────────┐
│                   n8n Server                      │
│                                                   │
│  ┌─────────────────────┐  ┌────────────────────┐ │
│  │ Daily News Digest   │  │ Feed Health Monitor│ │
│  │ (Cron: 8AM daily)   │  │ (Cron: 7:30AM)     │ │
│  └────────┬────────────┘  └────────┬───────────┘ │
│           │                        │              │
│  ┌────────┴────────────┐  ┌───────┴────────────┐ │
│  │ Content Quality     │  │ Weekly Analytics   │ │
│  │ (Webhook trigger)   │  │ (Cron: Mon 9AM)    │ │
│  └────────┬────────────┘  └───────┬────────────┘ │
│           │                        │              │
└───────────┼────────────────────────┼──────────────┘
            │     REST API calls     │
            ▼                        ▼
┌──────────────────────────────────────────────────┐
│           FastAPI Webhook Server                  │
│           (webhook_server.py)                     │
│                                                   │
│  POST /api/log-run          — Log pipeline runs  │
│  POST /api/feed-health      — Store health data  │
│  GET  /api/weekly-stats     — Weekly analytics   │
│  POST /api/trigger-pipeline — Run Python pipeline│
│  GET  /api/recent-digests   — Recent runs        │
└──────────────────────────────────────────────────┘
```

---

## Prerequisites

1. **n8n** installed locally or via Docker
2. **Python 3.11+** with project dependencies
3. **OpenAI API key**
4. **Telegram Bot** token and chat ID

---

## Step 1: Install n8n

### Option A: Docker (recommended)
```bash
docker run -it --rm \
  --name n8n \
  -p 5678:5678 \
  -v n8n_data:/home/node/.n8n \
  docker.n8n.io/n8nio/n8n
```

### Option B: npm
```bash
npm install n8n -g
n8n start
```

Then open **http://localhost:5678** in your browser.

---

## Step 2: Start the Webhook Server

```bash
cd bharat-digest
pip install fastapi uvicorn
uvicorn webhook_server:app --host 0.0.0.0 --port 8000
```

The API is now running at **http://localhost:8000**.

Verify: Visit http://localhost:8000/docs for the interactive API documentation.

---

## Step 3: Configure n8n Credentials

In n8n, set up these credentials:

### OpenAI API
1. Go to **Settings → Credentials → Add Credential**
2. Search for **OpenAI**
3. Paste your API key

### Telegram Bot
1. Go to **Settings → Credentials → Add Credential**
2. Search for **Telegram**
3. Paste your bot token

### Environment Variables
In n8n, set these environment variables:
```
TELEGRAM_CHAT_ID=your_chat_id_here
WEBHOOK_API_URL=http://localhost:8000
```

---

## Step 4: Import Workflows

1. In n8n, click **"Add workflow"** → **"Import from file"**
2. Import each JSON file from `n8n-workflows/`:

| File | What it does | Schedule |
|------|-------------|----------|
| `daily_news_digest.json` | Fetches RSS → AI summarise → Telegram | Daily 8:00 AM |
| `feed_health_monitor.json` | Checks all 8 feeds → alerts on failure | Daily 7:30 AM |
| `content_quality_analyzer.json` | Webhook: analyses summary quality | On-demand |
| `weekly_analytics_report.json` | AI-generated weekly performance report | Monday 9:00 AM |

3. After importing, **reconnect credentials** (OpenAI, Telegram) in each workflow
4. **Activate** each workflow using the toggle in the top-right

---

## Workflow Details

### 1. Daily News Digest (`daily_news_digest.json`)

**Flow:** Schedule → 4 RSS feeds (parallel) → Deduplicate & Top 10 → Loop through articles → AI Summarise + Sentiment + Topic → Format Message → Telegram + API log

**Nodes:**
- `Daily 8AM Trigger` — Cron schedule
- `Fetch NDTV/TOI/Hindu/IndiaTV RSS` — RSS feed readers (parallel)
- `Deduplicate & Top 10` — JS code: merge, deduplicate by URL, sort by date
- `Process Each Article` — Split in batches for sequential AI processing
- `AI Summarise & Analyse` — OpenAI GPT-4o-mini with structured JSON output
- `Parse AI Response` — Extract summary, sentiment, topic, relevance
- `Format Digest Message` — Build Telegram HTML with analytics footer
- `Send to Telegram` — Deliver via Bot API
- `Log Run to API` — POST to webhook server

---

### 2. Feed Health Monitor (`feed_health_monitor.json`)

**Flow:** Schedule → List all feeds → Check each feed → Evaluate health → Generate report → Alert if issues

**Key Logic:**
- HTTP request with 10s timeout per feed
- Health evaluation: reachable, slow (>5s), empty, unreachable
- Alert levels: none, warning, critical
- Only sends Telegram alert if warnings/critical issues found
- Always logs results to webhook API

---

### 3. Content Quality Analyzer (`content_quality_analyzer.json`)

**Flow:** Webhook (POST) → AI quality analysis → Score parsing → Alert if low quality → Respond with scores

**How to use:**
```bash
curl -X POST http://localhost:5678/webhook/analyse-content \
  -H "Content-Type: application/json" \
  -d '{"title": "PM launches new scheme", "summary": "The government started a new programme."}'
```

**Quality metrics scored:** readability, accuracy, brevity, jargon-free, actionable

---

### 4. Weekly Analytics Report (`weekly_analytics_report.json`)

**Flow:** Weekly schedule → Fetch stats from API → AI executive summary → Format report → Telegram

**Report includes:**
- Health score (1-10) with visual bar
- Key metrics (digests, articles, quality, uptime)
- AI-generated insight and recommendation

---

## API Endpoints Reference

| Method | Endpoint | Called By | Purpose |
|--------|----------|-----------|---------|
| `GET` | `/` | Any | Health check |
| `POST` | `/api/log-run` | Daily Digest | Log pipeline run |
| `POST` | `/api/feed-health` | Health Monitor | Store health data |
| `GET` | `/api/weekly-stats` | Weekly Report | Aggregated weekly stats |
| `POST` | `/api/trigger-pipeline` | Any | Trigger Python pipeline |
| `GET` | `/api/recent-digests` | Any | Last 10 digest runs |
| `GET` | `/api/feed-health-history` | Any | Feed health records |

---

## Testing

### Test the webhook server
```bash
# Health check
curl http://localhost:8000/

# Weekly stats
curl http://localhost:8000/api/weekly-stats

# Trigger pipeline
curl -X POST http://localhost:8000/api/trigger-pipeline
```

### Test n8n workflows
1. Open each workflow in n8n
2. Click **"Execute Workflow"** to run manually
3. Check the execution log for each node's output
