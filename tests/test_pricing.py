"""Unit tests for published Exa pricing table and cost estimation math."""

from __future__ import annotations

import pytest

from src.pricing import estimate_batch_cost, estimate_query_cost


def test_estimate_query_cost_standard_5_results() -> None:
    lite_hl = estimate_query_cost("lite_highlights", num_results=5)
    assert lite_hl.base_request_usd == pytest.approx(0.004)
    assert lite_hl.extra_results_usd == 0.0
    assert lite_hl.contents_usd == pytest.approx(0.005)
    assert lite_hl.total_usd == pytest.approx(0.009)

    auto_hl = estimate_query_cost("auto_highlights", num_results=5)
    assert auto_hl.base_request_usd == pytest.approx(0.007)
    assert auto_hl.contents_usd == pytest.approx(0.005)
    assert auto_hl.total_usd == pytest.approx(0.012)

    auto_text = estimate_query_cost("auto_text", num_results=5)
    assert auto_text.total_usd == pytest.approx(0.012)

    answer = estimate_query_cost("answer", num_results=5)
    assert answer.base_request_usd == pytest.approx(0.005)
    assert answer.contents_usd == 0.0
    assert answer.total_usd == pytest.approx(0.005)


def test_estimate_query_cost_extra_results_above_10() -> None:
    bd = estimate_query_cost("auto_highlights", num_results=15)
    assert bd.base_request_usd == pytest.approx(0.007)
    assert bd.extra_results_usd == pytest.approx(0.005)  # 5 results above 10
    assert bd.contents_usd == pytest.approx(0.015)
    assert bd.total_usd == pytest.approx(0.027)


def test_estimate_query_cost_uses_returned_pages_for_contents() -> None:
    bd = estimate_query_cost("lite_highlights", num_results=5, returned_pages=2)
    assert bd.base_request_usd == pytest.approx(0.004)
    assert bd.contents_usd == pytest.approx(0.002)
    assert bd.total_usd == pytest.approx(0.006)


def test_estimate_batch_cost_20_queries_3_modes_fits_budget() -> None:
    batch = estimate_batch_cost(
        ["lite_highlights", "auto_highlights", "auto_text"],
        [5] * 20,
    )
    assert batch["lite_highlights"] == pytest.approx(0.18)
    assert batch["auto_highlights"] == pytest.approx(0.24)
    assert batch["auto_text"] == pytest.approx(0.24)
    assert batch["_total"] == pytest.approx(0.66)


def test_unknown_mode_raises() -> None:
    with pytest.raises(ValueError, match="Unknown mode"):
        estimate_query_cost("nonexistent_mode", num_results=5)
