"""Pydantic v2 schemas for benchmark queries, results, and saved run summaries."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class QuerySpec(BaseModel):
    """Single benchmark query definition loaded from YAML."""

    id: str = Field(..., min_length=1)
    category: str = Field(..., min_length=1)
    query: str = Field(..., min_length=1)
    num_results: int = Field(default=5, ge=1, le=100)
    include_domains: list[str] | None = None
    category_filter: str | None = None
    start_published_date: str | None = None
    expected_domains: list[str] = Field(default_factory=list)
    must_contain_terms: list[str] = Field(default_factory=list)


class CostBreakdown(BaseModel):
    """Estimated USD cost breakdown derived from published pricing table."""

    base_request_usd: float = 0.0
    extra_results_usd: float = 0.0
    contents_usd: float = 0.0
    total_usd: float = 0.0


class QueryResult(BaseModel):
    """Scored outcome of executing one query in one benchmark mode."""

    query_id: str
    category: str
    query: str = ""
    mode: str
    latency_ms: float
    latency_samples_ms: list[float] = Field(default_factory=list)
    error: str | None = None
    result_count: int = 0
    urls: list[str] = Field(default_factory=list)
    titles: list[str] = Field(default_factory=list)
    published_dates: list[str | None] = Field(default_factory=list)
    snippet_preview: list[str] = Field(default_factory=list)
    answer_text: str | None = None
    payload_tokens: int = 0
    domain_hit: bool | None = None
    domain_precision: float | None = None
    matched_domains: list[str] = Field(default_factory=list)
    term_coverage: float | None = None
    missing_terms: list[str] = Field(default_factory=list)
    est_cost_usd: float = 0.0
    reported_cost_usd: float | None = None
    resolved_search_type: str | None = None
    server_search_time_ms: float | None = None
    cost_breakdown: CostBreakdown = Field(default_factory=CostBreakdown)
    from_cache: bool = False
    is_empty: bool = False


class ModeSummary(BaseModel):
    """Aggregate metrics for a single benchmark mode across the full query set."""

    mode: str
    total_queries: int
    succeeded: int
    failed: int
    empty_results: int
    cache_hits: int
    domain_hit_rate: float | None = None
    avg_domain_precision: float | None = None
    avg_term_coverage: float | None = None
    min_latency_ms: float | None = None
    median_latency_ms: float | None = None
    p95_latency_ms: float | None = None
    max_latency_ms: float | None = None
    repeats: int = 1
    avg_payload_tokens: float | None = None
    tokens_vs_baseline_pct: float | None = None
    total_est_cost_usd: float = 0.0
    est_cost_per_1k_usd: float = 0.0
    total_reported_cost_usd: float | None = None
    reported_cost_per_1k_usd: float | None = None


class CategoryModeSummary(BaseModel):
    """Aggregate metrics for one (category, mode) slice."""

    category: str
    mode: str
    total_queries: int
    succeeded: int
    failed: int
    domain_hit_rate: float | None = None
    avg_domain_precision: float | None = None
    avg_term_coverage: float | None = None
    median_latency_ms: float | None = None
    avg_payload_tokens: float | None = None
    total_est_cost_usd: float = 0.0


class RunMetadata(BaseModel):
    """Provenance metadata stamped onto every saved run JSON."""

    run_id: str
    timestamp_utc: str
    queries_file: str
    query_count: int
    modes: list[str]
    baseline_mode: str | None = None
    exa_py_version: str
    python_version: str
    tokenizer_encoding: str = "cl100k_base"
    pricing_as_of: str
    qps_limit: float
    repeats: int = 1
    cache_hits: int = 0
    live_calls: int = 0
    total_est_cost_usd: float = 0.0
    extra: dict[str, Any] = Field(default_factory=dict)


class RunSummary(BaseModel):
    """Top-level artifact serialized to results/run_<timestamp>.json."""

    metadata: RunMetadata
    queries: list[QuerySpec] = Field(default_factory=list)
    mode_summaries: list[ModeSummary] = Field(default_factory=list)
    category_summaries: list[CategoryModeSummary] = Field(default_factory=list)
    results: list[QueryResult] = Field(default_factory=list)
