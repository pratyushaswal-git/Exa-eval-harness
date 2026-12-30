"""Unit tests for deterministic scoring and aggregation."""

from __future__ import annotations

from src.models import QueryResult
from src.scoring import (
    compute_category_summaries,
    compute_mode_summaries,
    domain_matches,
    normalize_host,
    percentile,
    score_domains,
    score_terms,
)


def test_normalize_host_strips_www_and_scheme() -> None:
    assert normalize_host("https://WWW.Docs.Stripe.com/webhooks?a=1") == "docs.stripe.com"
    assert normalize_host("supabase.com") == "supabase.com"
    assert normalize_host("  ") == ""


def test_domain_matches_exact_and_subdomain() -> None:
    assert domain_matches("https://docs.stripe.com/webhooks", ["stripe.com"]) is True
    assert domain_matches("https://stripe.com/blog", ["stripe.com"]) is True
    assert domain_matches("https://notstripe.com/webhooks", ["stripe.com"]) is False
    assert domain_matches("https://sub.docs.stripe.com/a", ["docs.stripe.com"]) is True


def test_score_domains_edge_cases() -> None:
    hit, prec, matched = score_domains(
        [
            "https://docs.stripe.com/webhooks",
            "https://www.stripe.com/docs",
            "https://example.com/blog",
            "https://arxiv.org/abs/1234",
            "https://github.com/stripe/stripe-node",
        ],
        ["stripe.com"],
        k=5,
    )
    assert hit is True
    assert prec == 0.4
    assert matched == ["docs.stripe.com", "stripe.com"]

    assert score_domains(["https://example.com"], [], k=5) == (None, None, [])
    assert score_domains([], ["stripe.com"], k=5) == (False, 0.0, [])


def test_score_terms_case_insensitive_and_empty() -> None:
    cov, missing = score_terms(
        "Use the Stripe-Signature header and constructEvent helper.",
        ["stripe-signature", "CONSTRUCTEVENT", "webhook"],
    )
    assert cov == round(2 / 3, 4)
    assert missing == ["webhook"]
    assert score_terms("anything", []) == (None, [])


def test_percentile_interpolation() -> None:
    assert percentile([], 50) is None
    assert percentile([120.0], 95) == 120.0
    assert percentile([100.0, 200.0, 300.0, 400.0], 50) == 250.0
    assert percentile([100.0, 200.0, 300.0, 400.0], 95) == 385.0


def test_compute_mode_summaries_keeps_failed_queries_in_quality_rates() -> None:
    results = [
        QueryResult(
            query_id="q1",
            category="dev_docs",
            mode="lite_highlights",
            latency_ms=200.0,
            result_count=5,
            payload_tokens=200,
            domain_hit=True,
            domain_precision=0.6,
            term_coverage=1.0,
            est_cost_usd=0.009,
        ),
        QueryResult(
            query_id="q2",
            category="dev_docs",
            mode="lite_highlights",
            latency_ms=500.0,
            error="TimeoutError: timed out",
            result_count=0,
            payload_tokens=0,
            domain_hit=False,
            domain_precision=0.0,
            term_coverage=0.0,
            est_cost_usd=0.0,
            is_empty=True,
        ),
        QueryResult(
            query_id="q1",
            category="dev_docs",
            mode="auto_text",
            latency_ms=400.0,
            result_count=5,
            payload_tokens=1000,
            domain_hit=True,
            domain_precision=0.8,
            term_coverage=1.0,
            est_cost_usd=0.012,
        ),
        QueryResult(
            query_id="q2",
            category="dev_docs",
            mode="auto_text",
            latency_ms=600.0,
            result_count=5,
            payload_tokens=1000,
            domain_hit=True,
            domain_precision=0.4,
            term_coverage=0.5,
            est_cost_usd=0.012,
        ),
    ]

    summaries = {
        s.mode: s
        for s in compute_mode_summaries(
            results,
            mode_order=["lite_highlights", "auto_text"],
            baseline_mode="auto_text",
        )
    }

    lite = summaries["lite_highlights"]
    assert lite.total_queries == 2
    assert lite.succeeded == 1
    assert lite.failed == 1
    assert lite.domain_hit_rate == 0.5  # error counts as 0, never dropped
    assert lite.avg_term_coverage == 0.5
    assert lite.median_latency_ms == 200.0  # latency computed on succeeded call
    assert lite.avg_payload_tokens == 200.0
    assert lite.tokens_vs_baseline_pct == -80.0
    assert lite.est_cost_per_1k_usd == 4.5

    cat_rows = compute_category_summaries(results, ["lite_highlights", "auto_text"])
    assert len(cat_rows) == 2
    assert cat_rows[0].category == "dev_docs"
    assert cat_rows[0].failed == 1
