"""Published Exa API pricing table and cost estimator.

Source: https://exa.ai/docs/admin/pricing (verified 2026-12-30 per project spec).
All costs returned by this module are estimates based on published rates and
do not replace actual dashboard billing figures.
"""

from __future__ import annotations

from dataclasses import dataclass

from src.models import CostBreakdown

PRICING_AS_OF = "2026-12-30"
PRICING_SOURCE = "https://exa.ai/docs/admin/pricing"

# Rates expressed in USD per 1,000 requests or pages
SEARCH_BASE_PER_1K_USD: dict[str, float] = {
    "lite": 4.00,
    "auto": 7.00,
    "deep-lite": 12.00,
    "deep": 12.00,
}
SEARCH_INCLUDED_RESULTS = 10
SEARCH_EXTRA_RESULT_PER_1K_USD = 1.00
CONTENTS_PER_1K_PAGES_PER_TYPE_USD = 1.00
ANSWER_PER_1K_USD = 5.00


@dataclass(frozen=True)
class ModeConfig:
    """Definition of a benchmarked Exa mode."""

    mode_id: str
    endpoint: str  # "search" or "answer"
    search_type: str | None = None
    content_types: tuple[str, ...] = ()
    description: str = ""


MODE_REGISTRY: dict[str, ModeConfig] = {
    "lite_highlights": ModeConfig(
        mode_id="lite_highlights",
        endpoint="search",
        search_type="lite",
        content_types=("highlights",),
        description="Lowest-cost / lowest-latency search with compact highlights",
    ),
    "auto_highlights": ModeConfig(
        mode_id="auto_highlights",
        endpoint="search",
        search_type="auto",
        content_types=("highlights",),
        description="Default auto search with compact highlights",
    ),
    "auto_text": ModeConfig(
        mode_id="auto_text",
        endpoint="search",
        search_type="auto",
        content_types=("text",),
        description="Default auto search with full extracted page text (baseline)",
    ),
    "lite_text": ModeConfig(
        mode_id="lite_text",
        endpoint="search",
        search_type="lite",
        content_types=("text",),
        description="Lite search with full extracted page text",
    ),
    "answer": ModeConfig(
        mode_id="answer",
        endpoint="answer",
        search_type=None,
        content_types=(),
        description="Grounded synthesized answer with citations via /answer",
    ),
}

DEFAULT_MODES: tuple[str, ...] = ("lite_highlights", "auto_highlights", "auto_text")


def get_mode_config(mode_id: str) -> ModeConfig:
    """Return ModeConfig for a known mode ID or raise ValueError."""
    if mode_id not in MODE_REGISTRY:
        valid = ", ".join(sorted(MODE_REGISTRY))
        raise ValueError(f"Unknown mode '{mode_id}'. Valid modes: {valid}")
    return MODE_REGISTRY[mode_id]


def estimate_query_cost(
    mode_id: str,
    num_results: int = 5,
    returned_pages: int | None = None,
) -> CostBreakdown:
    """Estimate USD cost for a single query execution in the given mode.

    Args:
        mode_id: Identifier from MODE_REGISTRY.
        num_results: Requested number of results (used for dry-run and extra-result tiering).
        returned_pages: Actual number of pages returned (if known). Defaults to num_results
            for dry-run estimation.
    """
    cfg = get_mode_config(mode_id)

    if cfg.endpoint == "answer":
        base = ANSWER_PER_1K_USD / 1000.0
        return CostBreakdown(
            base_request_usd=round(base, 8),
            extra_results_usd=0.0,
            contents_usd=0.0,
            total_usd=round(base, 8),
        )

    assert cfg.search_type is not None
    if cfg.search_type not in SEARCH_BASE_PER_1K_USD:
        raise ValueError(f"No pricing rate defined for search type '{cfg.search_type}'")

    base = SEARCH_BASE_PER_1K_USD[cfg.search_type] / 1000.0

    effective_pages = num_results if returned_pages is None else max(0, returned_pages)
    extra_count = max(0, max(num_results, effective_pages) - SEARCH_INCLUDED_RESULTS)
    extra = extra_count * (SEARCH_EXTRA_RESULT_PER_1K_USD / 1000.0)

    # Note: text and highlights are billed separately per page per content type
    contents = (
        effective_pages
        * len(cfg.content_types)
        * (CONTENTS_PER_1K_PAGES_PER_TYPE_USD / 1000.0)
    )

    total = base + extra + contents
    return CostBreakdown(
        base_request_usd=round(base, 8),
        extra_results_usd=round(extra, 8),
        contents_usd=round(contents, 8),
        total_usd=round(total, 8),
    )


def estimate_batch_cost(
    modes: list[str],
    num_results_list: list[int],
) -> dict[str, float]:
    """Estimate total USD cost per mode and overall for a dry-run plan."""
    per_mode: dict[str, float] = {}
    total = 0.0
    for mode_id in modes:
        mode_total = sum(estimate_query_cost(mode_id, n).total_usd for n in num_results_list)
        per_mode[mode_id] = round(mode_total, 6)
        total += mode_total
    return {
        **per_mode,
        "_total": round(total, 6),
    }
