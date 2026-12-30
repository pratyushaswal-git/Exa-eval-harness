"""Deterministic quality scoring and aggregation utilities (no LLM required)."""

from __future__ import annotations

import math
import statistics
from collections import defaultdict
from urllib.parse import urlparse

from src.models import CategoryModeSummary, ModeSummary, QueryResult


def normalize_host(url_or_domain: str) -> str:
    """Extract lowercase hostname without leading 'www.'."""
    raw = url_or_domain.strip().lower()
    if not raw:
        return ""
    if "://" in raw:
        host = urlparse(raw).hostname or ""
    else:
        host = urlparse(f"https://{raw}").hostname or ""
    if host.startswith("www."):
        host = host[4:]
    return host.rstrip(".")


def domain_matches(url: str, expected_domains: list[str]) -> bool:
    """Return True if URL hostname equals or is a subdomain of any expected domain."""
    host = normalize_host(url)
    if not host:
        return False
    for expected in expected_domains:
        exp_host = normalize_host(expected)
        if not exp_host:
            continue
        if host == exp_host or host.endswith(f".{exp_host}"):
            return True
    return False


def score_domains(
    urls: list[str],
    expected_domains: list[str],
    k: int = 5,
) -> tuple[bool | None, float | None, list[str]]:
    """Compute domain_hit@K, domain_precision@K, and matched hostnames.

    Returns (None, None, []) if expected_domains is empty.
    """
    if not expected_domains:
        return None, None, []
    top_urls = urls[:k]
    if not top_urls:
        return False, 0.0, []

    matched_hosts: list[str] = []
    hits = 0
    for url in top_urls:
        if domain_matches(url, expected_domains):
            hits += 1
            host = normalize_host(url)
            if host and host not in matched_hosts:
                matched_hosts.append(host)

    return hits > 0, round(hits / len(top_urls), 4), matched_hosts


def score_terms(
    content_text: str,
    must_contain_terms: list[str],
) -> tuple[float | None, list[str]]:
    """Compute case-insensitive fraction of must_contain_terms present in content_text.

    Returns (None, []) if must_contain_terms is empty.
    """
    if not must_contain_terms:
        return None, []
    haystack = content_text.lower()
    missing: list[str] = []
    found = 0
    for term in must_contain_terms:
        if term.lower() in haystack:
            found += 1
        else:
            missing.append(term)
    return round(found / len(must_contain_terms), 4), missing


def percentile(values: list[float], pct: float) -> float | None:
    """Compute nearest-rank linear-interpolated percentile for non-empty values."""
    if not values:
        return None
    if len(values) == 1:
        return round(values[0], 2)
    ordered = sorted(values)
    rank = (pct / 100.0) * (len(ordered) - 1)
    low = math.floor(rank)
    high = math.ceil(rank)
    if low == high:
        return round(ordered[low], 2)
    weight = rank - low
    return round(ordered[low] * (1.0 - weight) + ordered[high] * weight, 2)


def _mean_or_none(values: list[float]) -> float | None:
    if not values:
        return None
    return round(statistics.fmean(values), 4)


def compute_mode_summaries(
    results: list[QueryResult],
    mode_order: list[str],
    baseline_mode: str | None = "auto_text",
) -> list[ModeSummary]:
    """Aggregate per-query results into ModeSummary rows preserving mode_order.

    Failed queries are never silently dropped: domain_hit_rate and avg_term_coverage
    treat failed/empty results as 0 when those checks are defined on the query,
    while latency and payload token averages are computed over non-errored calls.
    """
    by_mode: dict[str, list[QueryResult]] = defaultdict(list)
    for r in results:
        by_mode[r.mode].append(r)

    avg_tokens_by_mode: dict[str, float] = {}
    for m in mode_order:
        ok_tokens = [float(r.payload_tokens) for r in by_mode.get(m, []) if r.error is None]
        if ok_tokens:
            avg_tokens_by_mode[m] = statistics.fmean(ok_tokens)

    baseline_tokens = avg_tokens_by_mode.get(baseline_mode) if baseline_mode else None

    summaries: list[ModeSummary] = []
    for mode in mode_order:
        items = by_mode.get(mode, [])
        total = len(items)
        failed = sum(1 for r in items if r.error is not None)
        succeeded = total - failed
        empty_results = sum(1 for r in items if r.error is None and r.is_empty)
        cache_hits = sum(1 for r in items if r.from_cache)

        hit_vals = [1.0 if r.domain_hit else 0.0 for r in items if r.domain_hit is not None]
        prec_vals = [r.domain_precision for r in items if r.domain_precision is not None]
        term_vals = [r.term_coverage for r in items if r.term_coverage is not None]

        ok_latencies: list[float] = []
        max_samples = 1
        for r in items:
            if r.error is None:
                if r.latency_samples_ms:
                    ok_latencies.extend(r.latency_samples_ms)
                    max_samples = max(max_samples, len(r.latency_samples_ms))
                else:
                    ok_latencies.append(r.latency_ms)
        ok_tokens = [float(r.payload_tokens) for r in items if r.error is None]
        avg_tokens = round(statistics.fmean(ok_tokens), 1) if ok_tokens else None

        tokens_vs_baseline_pct: float | None = None
        if baseline_tokens and baseline_tokens > 0 and avg_tokens is not None:
            tokens_vs_baseline_pct = round(
                ((avg_tokens - baseline_tokens) / baseline_tokens) * 100.0, 1
            )

        total_cost = round(sum(r.est_cost_usd for r in items), 6)
        cost_per_1k = round((total_cost / total) * 1000.0, 4) if total > 0 else 0.0
        total_reported_sum = 0.0
        total_reported_calls = 0
        for r in items:
            if r.reported_cost_usd is not None:
                call_count = len(r.latency_samples_ms) if r.latency_samples_ms else 1
                total_reported_sum += r.reported_cost_usd * call_count
                total_reported_calls += call_count
        total_reported = round(total_reported_sum, 6) if total_reported_calls > 0 else None
        reported_per_1k = (
            round((total_reported / total_reported_calls) * 1000.0, 4)
            if total_reported_calls > 0 and total_reported is not None
            else None
        )

        summaries.append(
            ModeSummary(
                mode=mode,
                total_queries=total,
                succeeded=succeeded,
                failed=failed,
                empty_results=empty_results,
                cache_hits=cache_hits,
                domain_hit_rate=_mean_or_none(hit_vals),
                avg_domain_precision=_mean_or_none(prec_vals),
                avg_term_coverage=_mean_or_none(term_vals),
                min_latency_ms=round(min(ok_latencies), 2) if ok_latencies else None,
                median_latency_ms=percentile(ok_latencies, 50),
                p95_latency_ms=percentile(ok_latencies, 95),
                max_latency_ms=round(max(ok_latencies), 2) if ok_latencies else None,
                repeats=max_samples,
                avg_payload_tokens=avg_tokens,
                tokens_vs_baseline_pct=tokens_vs_baseline_pct,
                total_est_cost_usd=total_cost,
                est_cost_per_1k_usd=cost_per_1k,
                total_reported_cost_usd=total_reported,
                reported_cost_per_1k_usd=reported_per_1k,
            )
        )
    return summaries


def compute_category_summaries(
    results: list[QueryResult],
    mode_order: list[str],
) -> list[CategoryModeSummary]:
    """Aggregate per-query results into (category, mode) summary slices."""
    categories = sorted({r.category for r in results})
    by_key: dict[tuple[str, str], list[QueryResult]] = defaultdict(list)
    for r in results:
        by_key[(r.category, r.mode)].append(r)

    rows: list[CategoryModeSummary] = []
    for cat in categories:
        for mode in mode_order:
            items = by_key.get((cat, mode), [])
            if not items:
                continue
            failed = sum(1 for r in items if r.error is not None)
            succeeded = len(items) - failed
            hit_vals = [1.0 if r.domain_hit else 0.0 for r in items if r.domain_hit is not None]
            prec_vals = [r.domain_precision for r in items if r.domain_precision is not None]
            term_vals = [r.term_coverage for r in items if r.term_coverage is not None]
            ok_latencies = [r.latency_ms for r in items if r.error is None]
            ok_tokens = [float(r.payload_tokens) for r in items if r.error is None]

            rows.append(
                CategoryModeSummary(
                    category=cat,
                    mode=mode,
                    total_queries=len(items),
                    succeeded=succeeded,
                    failed=failed,
                    domain_hit_rate=_mean_or_none(hit_vals),
                    avg_domain_precision=_mean_or_none(prec_vals),
                    avg_term_coverage=_mean_or_none(term_vals),
                    median_latency_ms=percentile(ok_latencies, 50),
                    avg_payload_tokens=round(statistics.fmean(ok_tokens), 1) if ok_tokens else None,
                    total_est_cost_usd=round(sum(r.est_cost_usd for r in items), 6),
                )
            )
    return rows
