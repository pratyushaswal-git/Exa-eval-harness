"""Mocked unit tests for runner, caching, retries, dry-run, CLI, and reporter."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from src.cli import main as cli_main
from src.models import QuerySpec
from src.pricing import get_mode_config
from src.reporter import render_compare_markdown, render_html, render_markdown
from src.runner import (
    build_dry_run_report,
    build_request_params,
    execute_suite,
    load_queries,
    load_run,
    make_cache_key,
    save_run,
)


def _whitespace_tokens(text: str) -> int:
    return len(text.split())


def _fake_search_response(urls: list[str], highlights: list[str] | None = None, text: str | None = None):
    results = [
        SimpleNamespace(
            url=u,
            title=f"Title {i}",
            published_date="2026-06-01",
            highlights=highlights,
            text=text,
        )
        for i, u in enumerate(urls)
    ]
    return SimpleNamespace(
        results=results,
        resolved_search_type="auto",
        search_time=123.4,
        cost_dollars=SimpleNamespace(total=0.012),
    )


def _fake_answer_response(answer: str, urls: list[str]):
    return SimpleNamespace(
        answer=answer,
        citations=[SimpleNamespace(url=u, title="Cite", published_date="2026-06-01", text=None) for u in urls],
        cost_dollars=SimpleNamespace(total=0.005),
    )


class _FakeExaClient:
    def __init__(self, search_fn=None, answer_fn=None) -> None:
        self.search_calls: list[dict] = []
        self.answer_calls: list[dict] = []
        self._search_fn = search_fn
        self._answer_fn = answer_fn

    def search(self, **kwargs):
        self.search_calls.append(kwargs)
        if self._search_fn:
            return self._search_fn(**kwargs)
        if kwargs.get("contents", {}).get("highlights"):
            return _fake_search_response(
                ["https://docs.stripe.com/webhooks"],
                highlights=["Verify stripe-signature using constructEvent on the webhook raw body."],
            )
        return _fake_search_response(
            ["https://docs.stripe.com/webhooks"],
            text=" ".join(["Verify stripe-signature using constructEvent on the webhook raw body."] * 10),
        )

    def answer(self, **kwargs):
        self.answer_calls.append(kwargs)
        if self._answer_fn:
            return self._answer_fn(**kwargs)
        return _fake_answer_response(
            "Verify the stripe-signature header with constructEvent for webhook events.",
            ["https://docs.stripe.com/webhooks"],
        )


def test_eval_set_yaml_has_20_queries_across_4_categories() -> None:
    queries = load_queries("queries/eval_set.yaml")
    assert len(queries) == 20
    counts: dict[str, int] = {}
    for q in queries:
        counts[q.category] = counts.get(q.category, 0) + 1
        assert q.expected_domains
        assert q.must_contain_terms
    assert counts == {
        "dev_docs": 5,
        "company_research": 5,
        "recent_news": 5,
        "tech_lookup": 5,
    }


def test_build_request_params_matches_exa_py_2_31_signatures() -> None:
    q = QuerySpec(
        id="news-1",
        category="recent_news",
        query="MCP updates",
        num_results=5,
        include_domains=["b.com", "a.com"],
        category_filter="news",
        start_published_date="2026-01-01",
    )
    search_params = build_request_params(q, get_mode_config("lite_highlights"))
    assert search_params == {
        "query": "MCP updates",
        "type": "lite",
        "num_results": 5,
        "contents": {"highlights": True},
        "include_domains": ["a.com", "b.com"],
        "category": "news",
        "start_published_date": "2026-01-01",
    }

    text_params = build_request_params(q, get_mode_config("auto_text"))
    assert text_params["type"] == "auto"
    assert text_params["contents"] == {"text": True}

    ans_params = build_request_params(q, get_mode_config("answer"))
    assert ans_params == {"query": "MCP updates", "text": False}


def test_cache_key_is_deterministic_and_sensitive_to_sdk_version() -> None:
    p1 = {"query": "test", "type": "lite", "contents": {"highlights": True}}
    p2 = {"contents": {"highlights": True}, "type": "lite", "query": "test"}
    assert make_cache_key("lite_highlights", p1, "2.31.0") == make_cache_key("lite_highlights", p2, "2.31.0")
    assert make_cache_key("lite_highlights", p1, "2.31.0") != make_cache_key("lite_highlights", p1, "2.32.0")


def test_execute_suite_caches_responses_and_tracks_tokens(tmp_path: Path) -> None:
    queries = [
        QuerySpec(
            id="dev-stripe",
            category="dev_docs",
            query="Stripe webhook verification",
            expected_domains=["stripe.com"],
            must_contain_terms=["stripe-signature", "constructEvent"],
        )
    ]
    client = _FakeExaClient()
    cache_dir = tmp_path / ".cache"

    run1 = execute_suite(
        queries=queries,
        modes=["lite_highlights", "auto_text", "answer"],
        queries_file="mem",
        client=client,
        cache_dir=cache_dir,
        use_cache=True,
        qps_limit=0,
        sdk_version="2.31.0",
        token_counter=_whitespace_tokens,
    )
    assert run1.metadata.live_calls == 3
    assert run1.metadata.cache_hits == 0
    assert len(client.search_calls) == 2
    assert len(client.answer_calls) == 1

    ms_by_mode = {m.mode: m for m in run1.mode_summaries}
    assert ms_by_mode["lite_highlights"].tokens_vs_baseline_pct == -90.0
    assert ms_by_mode["answer"].domain_hit_rate == 1.0

    # Second run must hit cache with zero new API calls
    run2 = execute_suite(
        queries=queries,
        modes=["lite_highlights", "auto_text", "answer"],
        queries_file="mem",
        client=client,
        cache_dir=cache_dir,
        use_cache=True,
        qps_limit=0,
        sdk_version="2.31.0",
        token_counter=_whitespace_tokens,
    )
    assert run2.metadata.live_calls == 0
    assert run2.metadata.cache_hits == 3
    assert len(client.search_calls) == 2
    assert len(client.answer_calls) == 1


def test_execute_suite_retries_transient_429_and_records_permanent_errors(tmp_path: Path) -> None:
    calls = {"count": 0}
    sleeps: list[float] = []

    def flaky_search(**kwargs):
        calls["count"] += 1
        if calls["count"] == 1:
            raise RuntimeError("HTTP 429 rate limit exceeded")
        if "fail" in kwargs["query"]:
            raise RuntimeError("HTTP 400 bad request")
        return _fake_search_response(
            ["https://docs.stripe.com/webhooks"],
            highlights=["stripe-signature"],
        )

    queries = [
        QuerySpec(id="ok-q", category="dev_docs", query="ok", expected_domains=["stripe.com"], must_contain_terms=["stripe-signature"]),
        QuerySpec(id="bad-q", category="dev_docs", query="fail", expected_domains=["stripe.com"], must_contain_terms=["stripe-signature"]),
    ]
    client = _FakeExaClient(search_fn=flaky_search)
    summary = execute_suite(
        queries=queries,
        modes=["lite_highlights"],
        queries_file="mem",
        client=client,
        cache_dir=tmp_path / ".cache",
        use_cache=False,
        qps_limit=0,
        base_backoff_sec=0.5,
        sdk_version="2.31.0",
        token_counter=_whitespace_tokens,
        sleep_fn=sleeps.append,
    )
    assert sleeps == [0.5]  # retried transient 429 once
    ms = summary.mode_summaries[0]
    assert ms.succeeded == 1
    assert ms.failed == 1
    assert ms.domain_hit_rate == 0.5
    assert summary.results[1].error is not None
    assert "400" in summary.results[1].error


def test_dry_run_cli_requires_no_api_key(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    monkeypatch.delenv("EXA_API_KEY", raising=False)
    rc = cli_main(["run", "--dry-run", "--limit", "4"])
    assert rc == 0
    out = capsys.readouterr().out
    assert "Total calls    : 12" in out
    assert "Dry run complete — no API calls were made." in out


def test_reports_roundtrip_html_and_compare(tmp_path: Path) -> None:
    queries = [
        QuerySpec(
            id="xss-check",
            category="dev_docs",
            query="Test </script><img src=x onerror=alert(1)>",
            expected_domains=["stripe.com"],
            must_contain_terms=["stripe-signature"],
        )
    ]
    summary = execute_suite(
        queries=queries,
        modes=["lite_highlights", "auto_text"],
        queries_file="mem",
        client=_FakeExaClient(),
        cache_dir=tmp_path / ".cache",
        use_cache=False,
        qps_limit=0,
        sdk_version="2.31.0",
        token_counter=_whitespace_tokens,
    )

    run_path = save_run(summary, tmp_path / "run_a.json")
    loaded = load_run(run_path)
    assert loaded.metadata.run_id == summary.metadata.run_id

    md = render_markdown(loaded)
    assert "Summary Comparison" in md
    assert "API-Reported $/1k" in md
    assert "Methodology & Honest Limitations" in md
    assert "EXA_API_KEY" not in md

    html_doc = render_html(loaded)
    assert "<!DOCTYPE html>" in html_doc
    assert "</script><img" not in html_doc  # escaped inside JSON script payload
    assert "Interactive Query Explorer" in html_doc
    assert "reported_cost_per_1k_usd" in html_doc
    assert "your_exa_api_key_here" not in html_doc

    diff_md = render_compare_markdown(loaded, loaded)
    assert "Mode Metric Deltas" in diff_md

    plan = build_dry_run_report(queries, ["lite_highlights"], cache_dir=tmp_path / "empty", sdk_version="2.31.0")
    assert plan["uncached_requests"] == 1


def test_execute_suite_repeats_collects_variance_and_bypasses_cache(tmp_path: Path) -> None:
    queries = [
        QuerySpec(
            id="rep-q",
            category="dev_docs",
            query="Stripe webhook verification",
            expected_domains=["stripe.com"],
            must_contain_terms=["stripe-signature"],
        )
    ]
    client = _FakeExaClient()
    cache_dir = tmp_path / ".cache"

    # Seed cache first with a 1x run
    execute_suite(
        queries=queries,
        modes=["lite_highlights"],
        queries_file="mem",
        client=client,
        cache_dir=cache_dir,
        use_cache=True,
        qps_limit=0,
        sdk_version="2.31.0",
        token_counter=_whitespace_tokens,
    )
    assert len(client.search_calls) == 1

    # Dry-run with repeats=3 reports 0 cached and 3x cost
    plan = build_dry_run_report(
        queries,
        ["lite_highlights"],
        cache_dir=cache_dir,
        use_cache=True,
        sdk_version="2.31.0",
        repeats=3,
    )
    assert plan["repeats"] == 3
    assert plan["cached_requests"] == 0
    assert plan["uncached_requests"] == 3
    assert plan["total_est_usd"] == pytest.approx(0.027)

    # Live repeat run executes 3 fresh calls and captures min/median/max
    summary = execute_suite(
        queries=queries,
        modes=["lite_highlights"],
        queries_file="mem",
        client=client,
        cache_dir=cache_dir,
        use_cache=True,
        qps_limit=0,
        repeats=3,
        sdk_version="2.31.0",
        token_counter=_whitespace_tokens,
    )
    assert len(client.search_calls) == 4  # 1 seed + 3 live repeats
    assert summary.metadata.repeats == 3
    assert summary.metadata.cache_hits == 0
    assert summary.metadata.live_calls == 3
    assert len(summary.results[0].latency_samples_ms) == 3

    ms = summary.mode_summaries[0]
    assert ms.repeats == 3
    assert ms.min_latency_ms is not None
    assert ms.max_latency_ms is not None
    assert ms.min_latency_ms <= ms.median_latency_ms <= ms.max_latency_ms
    assert ms.total_reported_cost_usd == pytest.approx(0.036)  # 3 repeats * $0.012
    assert ms.reported_cost_per_1k_usd == pytest.approx(12.0)  # rate per 1k calls unchanged

    md = render_markdown(summary)
    assert "| Min ms | Median ms | p95 ms | Max ms |" in md
    assert "| Repeats per query | 3 |" in md
    assert "$0.0360" in md

    html_doc = render_html(summary)
    assert '"min_latency_ms"' in html_doc
    assert '"max_latency_ms"' in html_doc
    assert '"total_reported_cost_usd": 0.036' in html_doc

