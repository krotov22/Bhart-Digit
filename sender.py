"""
sender.py — Telegram Bot API delivery.

Sends the formatted digest to the configured Telegram chat with
retry logic and message-splitting for long digests.
"""

import logging
import os
import time

import requests
from dotenv import load_dotenv

from config import MAX_RETRIES, RETRY_BACKOFF_BASE, ENV_PATH

load_dotenv(ENV_PATH)
logger = logging.getLogger(__name__)

TELEGRAM_MAX_LENGTH = 4096  # Telegram's per-message character limit


def _get_credentials() -> tuple[str, str]:
    """Load and validate Telegram credentials from environment."""
    token = os.getenv("TELEGRAM_BOT_TOKEN", "")
    chat_id = os.getenv("TELEGRAM_CHAT_ID", "")
    if not token or not chat_id:
        raise EnvironmentError(
            "TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID must be set in .env"
        )
    return token, chat_id


def _split_message(text: str, max_len: int = TELEGRAM_MAX_LENGTH) -> list[str]:
    """Split a long message into chunks that fit Telegram's limit."""
    if len(text) <= max_len:
        return [text]
    chunks: list[str] = []
    while text:
        if len(text) <= max_len:
            chunks.append(text)
            break
        # Find a newline to split on
        split_at = text.rfind("\n", 0, max_len)
        if split_at == -1:
            split_at = max_len
        chunks.append(text[:split_at])
        text = text[split_at:].lstrip("\n")
    return chunks


def send_telegram_message(message: str) -> bool:
    """
    Send a message via Telegram Bot API.

    Splits long messages and retries on failure with exponential backoff.
    Returns True if all chunks were sent successfully.
    """
    try:
        token, chat_id = _get_credentials()
    except EnvironmentError as exc:
        logger.error("Telegram credentials error: %s", exc)
        return False

    url = f"https://api.telegram.org/bot{token}/sendMessage"
    chunks = _split_message(message)
    all_ok = True

    for idx, chunk in enumerate(chunks):
        success = False
        for attempt in range(1, MAX_RETRIES + 1):
            try:
                logger.info(
                    "Sending Telegram chunk %d/%d (attempt %d)",
                    idx + 1, len(chunks), attempt,
                )
                resp = requests.post(
                    url,
                    json={
                        "chat_id": chat_id,
                        "text": chunk,
                        "parse_mode": "HTML",
                        "disable_web_page_preview": True,
                    },
                    timeout=15,
                )
                resp.raise_for_status()
                data = resp.json()
                if data.get("ok"):
                    logger.info("Chunk %d sent successfully", idx + 1)
                    success = True
                    break
                else:
                    raise RuntimeError(f"Telegram API error: {data}")
            except Exception as exc:
                wait = RETRY_BACKOFF_BASE ** attempt
                logger.warning(
                    "Telegram send failed (attempt %d): %s — retry in %.1fs",
                    attempt, exc, wait,
                )
                if attempt < MAX_RETRIES:
                    time.sleep(wait)

        if not success:
            logger.error("Failed to send chunk %d after %d attempts", idx + 1, MAX_RETRIES)
            all_ok = False

    return all_ok
