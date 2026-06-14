"""
scheduler.py — APScheduler daily automation setup.

Usage:
    python scheduler.py
    → Starts a blocking scheduler that runs the pipeline daily at 8:00 AM IST.
"""

import logging
import sys

from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.cron import CronTrigger

from config import SCHEDULE_HOUR, SCHEDULE_MINUTE, TIMEZONE, LOG_PATH
from main import run_pipeline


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


def main() -> None:
    """Start the daily digest scheduler."""
    _setup_logging()

    scheduler = BlockingScheduler()
    trigger = CronTrigger(
        hour=SCHEDULE_HOUR,
        minute=SCHEDULE_MINUTE,
        timezone=TIMEZONE,
    )

    scheduler.add_job(
        run_pipeline,
        trigger=trigger,
        id="bharat_daily_digest",
        name="Bharat Daily Digest",
        replace_existing=True,
    )

    logger.info(
        "Scheduler started — pipeline will run daily at %02d:%02d %s",
        SCHEDULE_HOUR, SCHEDULE_MINUTE, TIMEZONE,
    )
    logger.info("Press Ctrl+C to stop.")

    try:
        scheduler.start()
    except (KeyboardInterrupt, SystemExit):
        logger.info("Scheduler stopped.")


if __name__ == "__main__":
    main()
