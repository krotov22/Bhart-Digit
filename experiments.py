"""
experiments.py — A/B testing framework for prompts and pipeline strategies.

Demonstrates experimentation-driven thinking: test different prompts,
feed strategies, and pipeline configurations, then analyse results
with statistical significance testing.
"""

import hashlib
import json
import logging
import math
from datetime import datetime, timezone
from typing import Optional

from database import (
    get_connection, create_experiment, insert_experiment_result,
    end_experiment, fetch_active_experiments, fetch_experiment_results,
)
from config import EXPERIMENT_DEFAULT_ALLOCATION

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Experiment definitions
# ---------------------------------------------------------------------------
PROMPT_EXPERIMENTS = {
    "summary_style_v1": {
        "description": "Test concise vs detailed summarisation prompts",
        "variants": ["concise", "detailed"],
        "prompts": {
            "concise": (
                "Summarise in exactly 2 sentences. Be extremely brief and direct. "
                "Use simple words a Class 8 student would understand."
            ),
            "detailed": (
                "Summarise in 2-3 sentences. Include key facts, numbers, and "
                "who is affected. Write for someone in a small Indian town."
            ),
        },
    },
    "tone_experiment": {
        "description": "Test neutral vs empathetic tone in summaries",
        "variants": ["neutral", "empathetic"],
        "prompts": {
            "neutral": "Write in a neutral, factual news tone.",
            "empathetic": (
                "Write with warmth and empathy. Help the reader understand "
                "how this news might affect their family and community."
            ),
        },
    },
}

FEED_STRATEGY_EXPERIMENTS = {
    "selection_strategy": {
        "description": "Test freshness-first vs diversity-first article selection",
        "variants": ["freshness_first", "diversity_first"],
    },
}


class ExperimentRunner:
    """
    Manages A/B experiments for the pipeline.

    Assigns articles to experiment variants deterministically
    (hash-based) so results are reproducible.
    """

    def __init__(self):
        self._active: list[dict] = []
        self._refresh_active()

    def _refresh_active(self) -> None:
        """Load active experiments from database."""
        try:
            self._active = fetch_active_experiments()
        except Exception:
            self._active = []

    def ensure_experiments_exist(self) -> None:
        """Create default experiments if they don't exist yet."""
        existing_names = {e["name"] for e in self._active}

        for name, config in PROMPT_EXPERIMENTS.items():
            if name not in existing_names:
                try:
                    create_experiment(
                        name=name,
                        description=config["description"],
                        variants=config["variants"],
                    )
                    logger.info("Created experiment: %s", name)
                except Exception as exc:
                    logger.warning("Failed to create experiment %s: %s", name, exc)

        for name, config in FEED_STRATEGY_EXPERIMENTS.items():
            if name not in existing_names:
                try:
                    create_experiment(
                        name=name,
                        description=config["description"],
                        variants=config["variants"],
                    )
                    logger.info("Created experiment: %s", name)
                except Exception as exc:
                    logger.warning("Failed to create experiment %s: %s", name, exc)

        self._refresh_active()

    def assign_variant(
        self, experiment_name: str, article_id: int
    ) -> Optional[str]:
        """
        Deterministically assign an article to an experiment variant.

        Uses hash-based assignment for reproducibility.
        """
        experiment = None
        for exp in self._active:
            if exp["name"] == experiment_name:
                experiment = exp
                break

        if not experiment:
            return None

        variants = json.loads(experiment["variants_json"])
        if not variants:
            return None

        # Hash-based deterministic assignment
        hash_input = f"{experiment_name}:{article_id}"
        hash_val = int(hashlib.md5(hash_input.encode()).hexdigest(), 16)
        variant_idx = hash_val % len(variants)

        return variants[variant_idx]

    def record_result(
        self,
        experiment_name: str,
        variant: str,
        metric_name: str,
        metric_value: float,
        article_id: Optional[int] = None,
    ) -> None:
        """Record a metric result for an experiment variant."""
        experiment = None
        for exp in self._active:
            if exp["name"] == experiment_name:
                experiment = exp
                break

        if not experiment:
            logger.warning("Experiment '%s' not found", experiment_name)
            return

        try:
            insert_experiment_result(
                experiment_id=experiment["id"],
                variant=variant,
                metric_name=metric_name,
                metric_value=metric_value,
                article_id=article_id,
            )
        except Exception as exc:
            logger.warning("Failed to record experiment result: %s", exc)

    def get_prompt_for_variant(
        self, experiment_name: str, variant: str
    ) -> Optional[str]:
        """Get the prompt text for a specific experiment variant."""
        config = PROMPT_EXPERIMENTS.get(experiment_name)
        if config and "prompts" in config:
            return config["prompts"].get(variant)
        return None


def analyse_experiment(experiment_id: int) -> dict:
    """
    Analyse experiment results with basic statistical comparison.

    Returns per-variant stats and a simple significance indicator.
    """
    results = fetch_experiment_results(experiment_id)
    if not results:
        return {"status": "no_data", "variants": {}}

    # Group by variant
    variant_data: dict[str, list[float]] = {}
    for r in results:
        v = r["variant"]
        if v not in variant_data:
            variant_data[v] = []
        variant_data[v].append(r["metric_value"])

    # Compute stats per variant
    variant_stats = {}
    for variant, values in variant_data.items():
        n = len(values)
        mean = sum(values) / n if n > 0 else 0
        variance = sum((x - mean) ** 2 for x in values) / n if n > 1 else 0
        std_dev = math.sqrt(variance)
        variant_stats[variant] = {
            "count": n,
            "mean": round(mean, 3),
            "std_dev": round(std_dev, 3),
            "min": round(min(values), 3) if values else 0,
            "max": round(max(values), 3) if values else 0,
        }

    # Simple significance test (for two variants)
    variants = list(variant_stats.keys())
    significance = "not_enough_data"
    if len(variants) == 2:
        a, b = variants
        sa, sb = variant_stats[a], variant_stats[b]
        if sa["count"] >= 5 and sb["count"] >= 5:
            # Simplified t-test approximation
            pooled_se = math.sqrt(
                (sa["std_dev"] ** 2 / sa["count"])
                + (sb["std_dev"] ** 2 / sb["count"])
            )
            if pooled_se > 0:
                t_stat = abs(sa["mean"] - sb["mean"]) / pooled_se
                significance = (
                    "significant" if t_stat > 1.96 else "not_significant"
                )
            else:
                significance = "identical"

    return {
        "status": "analysed",
        "variants": variant_stats,
        "significance": significance,
        "winner": max(variant_stats, key=lambda v: variant_stats[v]["mean"])
        if variant_stats else None,
    }
