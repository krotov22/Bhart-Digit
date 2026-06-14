"""
formatter.py — Builds the final digest message for Telegram delivery.

Formats articles + metrics into a clean, readable Telegram-compatible
message using HTML parse mode.
"""

import logging
from datetime import datetime, timezone

logger = logging.getLogger(__name__)


def format_digest(
    articles: list[dict],
    metrics: dict[str, str],
    run_timestamp: str,
) -> str:
    """
    Build a structured HTML digest message for Telegram.

    Args:
        articles: List of article dicts with title, url, source, summary.
        metrics: Dict of metric_name → metric_value from analyser.
        run_timestamp: ISO timestamp of this run.

    Returns:
        Formatted HTML string ready for Telegram's parse_mode="HTML".
    """
    lines: list[str] = []

    # Header
    lines.append("🇮🇳 <b>BHARAT DAILY DIGEST</b>")
    lines.append(f"📅 {run_timestamp[:10]}")
    lines.append("")

    # Articles
    for i, article in enumerate(articles, 1):
        title = article.get("title", "Untitled")
        url = article.get("url", "")
        source = article.get("source", "Unknown")
        summary = article.get("summary", "")

        lines.append(f"<b>{i}. {_escape_html(title)}</b>")
        lines.append(f"📰 {_escape_html(source)}")
        if summary:
            lines.append(f"{_escape_html(summary)}")
        if url:
            lines.append(f'<a href="{url}">Read full article →</a>')
        lines.append("")

    # Metrics footer
    lines.append("━━━━━━━━━━━━━━━━━━━━")
    lines.append("📊 <b>Run Metrics</b>")
    for name, value in metrics.items():
        display_name = name.replace("_", " ").title()
        lines.append(f"• {display_name}: {_escape_html(str(value))}")

    lines.append("")
    lines.append("🤖 <i>Powered by Bharat Daily Digest</i>")

    return "\n".join(lines)


def _escape_html(text: str) -> str:
    """Escape characters that conflict with Telegram HTML parse mode."""
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )
