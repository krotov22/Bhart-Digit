"""
config.py — RSS feed URLs, constants, and application configuration.

Central configuration module for Bharat Daily Digest. All tuneable
parameters live here so the rest of the codebase stays clean.
"""

from pathlib import Path

# ---------------------------------------------------------------------------
# RSS Feed Sources
# ---------------------------------------------------------------------------
RSS_FEEDS: dict[str, str] = {
    "NDTV India": "https://feeds.feedburner.com/ndtvnews-india-news",
    "BBC Hindi": "https://feeds.bbci.co.uk/hindi/rss.xml",
    "Amar Ujala": "https://www.amarujala.com/rss/india-news.xml",
    "Times of India": "https://timesofindia.indiatimes.com/rssfeedstopstories.cms",
    "The Hindu": "https://www.thehindu.com/news/national/?service=rss",
    "Jagran": "https://www.jagran.com/rss/news-national.xml",
    "Navbharat Times": "https://navbharattimes.indiatimes.com/rssfeedstopstories.cms",
    "India TV": "https://www.indiatvnews.com/rssnews/india.xml",
}

# ---------------------------------------------------------------------------
# Pipeline Settings
# ---------------------------------------------------------------------------
TOP_N_ARTICLES: int = 10               # articles to include in digest
FEED_TIMEOUT_SECONDS: int = 15         # per-feed HTTP timeout
MAX_RETRIES: int = 3                   # retry attempts for API calls
RETRY_BACKOFF_BASE: float = 2.0        # exponential backoff base (seconds)

# ---------------------------------------------------------------------------
# Gemini AI Settings (replaces OpenAI — free tier available)
# ---------------------------------------------------------------------------
GEMINI_MODEL: str = "gemini-2.0-flash"
GEMINI_MAX_TOKENS: int = 150
GEMINI_TEMPERATURE: float = 0.3

# ---------------------------------------------------------------------------
# AI Engine Settings (sentiment, topics, relevance, entities)
# ---------------------------------------------------------------------------
AI_ANALYSIS_MODEL: str = "gemini-2.0-flash"
AI_ANALYSIS_MAX_TOKENS: int = 300
AI_ANALYSIS_TEMPERATURE: float = 0.1   # low temp for structured output

# Lokal-relevant topic categories for classification
TOPIC_CATEGORIES: list[str] = [
    "Jobs & Employment",
    "Agriculture & Farming",
    "Education & Skills",
    "Government Schemes",
    "Health & Wellness",
    "Technology & Digital",
    "Local News & Events",
    "Business & Finance",
    "Infrastructure & Development",
    "Weather & Environment",
]

# Relevance scoring: minimum score to include in digest
RELEVANCE_MIN_SCORE: int = 3

# ---------------------------------------------------------------------------
# Workflow Engine
# ---------------------------------------------------------------------------
WORKFLOW_CONFIG_PATH: Path = Path(__file__).resolve().parent / "workflow_config.json"

# ---------------------------------------------------------------------------
# Feedback & Quality
# ---------------------------------------------------------------------------
QUALITY_READABILITY_TARGET: float = 60.0  # Flesch reading ease target
QUALITY_SUMMARY_MIN_WORDS: int = 15
QUALITY_SUMMARY_MAX_WORDS: int = 60
FEED_HEALTH_FAILURE_THRESHOLD: float = 0.4  # auto-flag if >40% failures

# ---------------------------------------------------------------------------
# Experiments
# ---------------------------------------------------------------------------
EXPERIMENT_DEFAULT_ALLOCATION: float = 0.5  # 50/50 split by default

# ---------------------------------------------------------------------------
# Scheduler
# ---------------------------------------------------------------------------
SCHEDULE_HOUR: int = 8                 # daily run at 08:00
SCHEDULE_MINUTE: int = 0
TIMEZONE: str = "Asia/Kolkata"

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
PROJECT_DIR: Path = Path(__file__).resolve().parent
DB_PATH: Path = PROJECT_DIR / "bharat_digest.db"
LOG_PATH: Path = PROJECT_DIR / "digest.log"
ENV_PATH: Path = PROJECT_DIR / ".env"
