"""Deterministic Markdown and single-file interactive HTML report generators."""

from __future__ import annotations

import html
import json
from collections import defaultdict
from pathlib import Path

from src.models import ModeSummary, QueryResult, RunSummary
from src.pricing import PRICING_SOURCE


def _fmt_pct(val: float | None, decimals: int = 1) -> str:
    if val is None:
        return "—"
    return f"{val * 100:.{decimals}f}%"


def _fmt_delta_pct(val: float | None) -> str:
    if val is None:
        return "—"
    if abs(val) < 0.05:
        return "baseline"
    sign = "+" if val > 0 else ""
    return f"{sign}{val:.1f}%"


def _fmt_num(val: float | None, decimals: int = 1, suffix: str = "") -> str:
    if val is None:
        return "—"
    return f"{val:,.{decimals}f}{suffix}"


def _fmt_usd(val: float | None, decimals: int = 4) -> str:
    if val is None:
        return "—"
    return f"${val:.{decimals}f}"


def _find_disagreements_and_misses(summary: RunSummary) -> list[dict[str, object]]:
    by_query: dict[str, list[QueryResult]] = defaultdict(list)
    for r in summary.results:
        by_query[r.query_id].append(r)

    flagged: list[dict[str, object]] = []
    for q in summary.queries:
        rows = by_query.get(q.id, [])
        if not rows:
            continue
        hits = {r.domain_hit for r in rows if r.domain_hit is not None}
        has_error = any(r.error is not None for r in rows)
        has_miss = any(r.domain_hit is False for r in rows)
        has_partial_terms = any(
            r.term_coverage is not None and r.term_coverage < 1.0 for r in rows
        )
        if len(hits) > 1 or has_error or has_miss or has_partial_terms:
            flagged.append(
                {
                    "query": q,
                    "rows": rows,
                    "disagreement": len(hits) > 1,
                    "has_error": has_error,
                    "has_miss": has_miss,
                }
            )
    return flagged


def _compute_reported_cost_by_mode(summary: RunSummary) -> dict[str, tuple[float | None, float | None]]:
    """Return {mode: (total_reported_usd, reported_per_1k_usd)} scaled by call count."""
    sum_by_mode: dict[str, float] = defaultdict(float)
    calls_by_mode: dict[str, int] = defaultdict(int)
    for r in summary.results:
        if r.reported_cost_usd is not None:
            call_count = len(r.latency_samples_ms) if r.latency_samples_ms else 1
            sum_by_mode[r.mode] += r.reported_cost_usd * call_count
            calls_by_mode[r.mode] += call_count
    out: dict[str, tuple[float | None, float | None]] = {}
    for ms in summary.mode_summaries:
        if calls_by_mode.get(ms.mode):
            total = round(sum_by_mode[ms.mode], 6)
            per_1k = round((total / calls_by_mode[ms.mode]) * 1000.0, 4)
            out[ms.mode] = (total, per_1k)
        elif ms.total_reported_cost_usd is not None and ms.reported_cost_per_1k_usd is not None:
            out[ms.mode] = (ms.total_reported_cost_usd, ms.reported_cost_per_1k_usd)
        else:
            out[ms.mode] = (None, None)
    return out


def render_markdown(summary: RunSummary) -> str:
    """Render deterministic Markdown report from a saved RunSummary JSON."""
    meta = summary.metadata
    baseline = meta.baseline_mode or "none"
    reported_by_mode = _compute_reported_cost_by_mode(summary)
    reported_totals = [tot for tot, _ in reported_by_mode.values() if tot is not None]
    has_reported = bool(reported_totals)
    reported_sum = round(sum(reported_totals), 6) if has_reported else 0.0
    reported_label = (
        f"Reported API Cost (per-query `cost_dollars.total` × sample count, {meta.live_calls} live calls)"
        if meta.repeats > 1
        else "Reported API Cost (sum of `cost_dollars.total`)"
    )
    reported_total_line = (
        f"| {reported_label} | {_fmt_usd(reported_sum, 4)} |"
        if has_reported
        else "| Reported API Cost | Not returned by SDK/mock in this run |"
    )

    lines: list[str] = [
        f"# Exa Eval Harness — Benchmark Report (`{meta.run_id}`)",
        "",
        "> Generated deterministically from saved JSON. Zero fabricated metrics; all costs are estimates based on published Exa pricing unless explicitly labeled as API-reported.",
        "",
        "## Run Metadata",
        "",
        "| Field | Value |",
        "|---|---|",
        f"| Run timestamp (UTC) | `{meta.timestamp_utc}` |",
        f"| Queries file | `{meta.queries_file}` ({meta.query_count} queries) |",
        f"| Modes | {', '.join(f'`{m}`' for m in meta.modes)} |",
        f"| Token baseline mode | `{baseline}` |",
        f"| `exa-py` version | `{meta.exa_py_version}` |",
        f"| Python version | `{meta.python_version}` |",
        f"| Tokenizer proxy | `{meta.tokenizer_encoding}` |",
        f"| Repeats per query | {meta.repeats} |",
        f"| Cache hits / live calls | {meta.cache_hits} cached / {meta.live_calls} live |",
        f"| Est. total spend (pricing as of {meta.pricing_as_of}) | {_fmt_usd(meta.total_est_cost_usd, 4)} |",
        reported_total_line,
        "",
    ]
    show_variance = meta.repeats > 1
    if show_variance:
        lines.extend(
            [
                "## Summary Comparison",
                "",
                "| Mode | Domain Hit@K | Domain Prec@K | Term Coverage | Min ms | Median ms | p95 ms | Max ms | Avg Tokens | Tokens vs baseline | Est. $/1k | API-Reported $/1k | Failed | Empty |",
                "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
            ]
        )
        for ms in summary.mode_summaries:
            _, rep_per_1k = reported_by_mode.get(ms.mode, (None, None))
            lines.append(
                f"| `{ms.mode}` | {_fmt_pct(ms.domain_hit_rate)} | {_fmt_pct(ms.avg_domain_precision)} | "
                f"{_fmt_pct(ms.avg_term_coverage)} | {_fmt_num(ms.min_latency_ms, 0)} | "
                f"{_fmt_num(ms.median_latency_ms, 0)} | {_fmt_num(ms.p95_latency_ms, 0)} | "
                f"{_fmt_num(ms.max_latency_ms, 0)} | {_fmt_num(ms.avg_payload_tokens, 0)} | "
                f"{_fmt_delta_pct(ms.tokens_vs_baseline_pct)} | {_fmt_usd(ms.est_cost_per_1k_usd, 2)} | "
                f"{_fmt_usd(rep_per_1k, 2)} | {ms.failed} | {ms.empty_results} |"
            )
    else:
        lines.extend(
            [
                "## Summary Comparison",
                "",
                "| Mode | Domain Hit@K | Domain Prec@K | Term Coverage | Median ms | p95 ms | Avg Tokens | Tokens vs baseline | Est. $/1k | API-Reported $/1k | Failed | Empty |",
                "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
            ]
        )
        for ms in summary.mode_summaries:
            _, rep_per_1k = reported_by_mode.get(ms.mode, (None, None))
            lines.append(
                f"| `{ms.mode}` | {_fmt_pct(ms.domain_hit_rate)} | {_fmt_pct(ms.avg_domain_precision)} | "
                f"{_fmt_pct(ms.avg_term_coverage)} | {_fmt_num(ms.median_latency_ms, 0)} | "
                f"{_fmt_num(ms.p95_latency_ms, 0)} | {_fmt_num(ms.avg_payload_tokens, 0)} | "
                f"{_fmt_delta_pct(ms.tokens_vs_baseline_pct)} | {_fmt_usd(ms.est_cost_per_1k_usd, 2)} | "
                f"{_fmt_usd(rep_per_1k, 2)} | {ms.failed} | {ms.empty_results} |"
            )

    lines.extend(
        [
            "",
            "## Per-Category Breakdown",
            "",
            "| Category | Mode | n | Domain Hit@K | Term Coverage | Median ms | Avg Tokens | Est. Spend | Failed |",
            "|---|---|---:|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for cs in summary.category_summaries:
        lines.append(
            f"| `{cs.category}` | `{cs.mode}` | {cs.total_queries} | {_fmt_pct(cs.domain_hit_rate)} | "
            f"{_fmt_pct(cs.avg_term_coverage)} | {_fmt_num(cs.median_latency_ms, 0)} | "
            f"{_fmt_num(cs.avg_payload_tokens, 0)} | {_fmt_usd(cs.total_est_cost_usd, 4)} | {cs.failed} |"
        )

    flagged = _find_disagreements_and_misses(summary)
    lines.extend(["", "## Disagreements, Misses & Partial Term Coverage", ""])
    if not flagged:
        lines.append("No disagreements, domain misses, partial term matches, or errors recorded in this run.")
    else:
        for entry in flagged:
            q = entry["query"]
            rows = entry["rows"]
            tags: list[str] = []
            if entry["disagreement"]:
                tags.append("mode disagreement")
            if entry["has_error"]:
                tags.append("error")
            if entry["has_miss"]:
                tags.append("domain miss")
            if not tags:
                tags.append("partial terms")
            lines.append(f"### `{q.id}` ({q.category}) — {', '.join(tags)}")
            lines.append(f"> {q.query}")
            lines.append("")
            for r in rows:
                if r.error:
                    lines.append(f"- **`{r.mode}`**: ERROR — `{r.error}`")
                else:
                    hit_label = "HIT" if r.domain_hit else ("MISS" if r.domain_hit is False else "n/a")
                    missing_str = ", ".join(r.missing_terms) if r.missing_terms else "none"
                    lines.append(
                        f"- **`{r.mode}`**: {hit_label} | terms={_fmt_pct(r.term_coverage)} "
                        f"(missing: {missing_str}) | {r.latency_ms:.0f} ms | {r.payload_tokens:,} tok | "
                        f"{_fmt_usd(r.est_cost_usd, 4)}"
                    )
            lines.append("")

    lines.extend(
        [
            "## Methodology & Honest Limitations",
            "",
            f"- **Pricing estimate:** Derived from published Exa rates ({PRICING_SOURCE}, verified {meta.pricing_as_of}); actual dashboard billing can differ.",
            f"- **Token proxy:** Token counts use `tiktoken` (`{meta.tokenizer_encoding}`) on concatenated returned content payloads; other LLM tokenizers will differ slightly.",
            "- **Objective checks vs. semantic quality:** `domain_hit@K` and `term_coverage` measure authoritative domain presence and factual keyword overlap — they do not replace human review or an LLM relevance rubric.",
            f"- **Sample size & variance:** {meta.query_count} curated queries, "
            f"{'single run per mode' if meta.repeats == 1 else f'{meta.repeats} live repeats per mode ({meta.live_calls} live calls, {meta.cache_hits} cached)'}. "
            "Latency (min / median / p95 / max) reflects network conditions during this run; repeat runs are recommended before making strict SLA claims.",
            "- **Failed queries:** Errors and empty results are never silently dropped from quality rates (`domain_hit_rate` and `avg_term_coverage` count errors as `0` when checks apply).",
            "",
        ]
    )
    return "\n".join(lines)


def render_compare_markdown(run_a: RunSummary, run_b: RunSummary) -> str:
    """Render side-by-side delta comparison between two saved RunSummary JSON files."""
    ma = run_a.metadata
    mb = run_b.metadata
    modes_a = {m.mode: m for m in run_a.mode_summaries}
    modes_b = {m.mode: m for m in run_b.mode_summaries}
    shared_modes = [m for m in ma.modes if m in modes_b]
    only_a = [m for m in ma.modes if m not in modes_b]
    only_b = [m for m in mb.modes if m not in modes_a]

    def _diff_pct(a: float | None, b: float | None) -> str:
        if a is None or b is None:
            return "—"
        diff = (b - a) * 100.0
        sign = "+" if diff > 0 else ""
        return f"{sign}{diff:.1f} pp"

    def _diff_num(a: float | None, b: float | None, decimals: int = 0) -> str:
        if a is None or b is None:
            return "—"
        diff = b - a
        sign = "+" if diff > 0 else ""
        return f"{sign}{diff:,.{decimals}f}"

    lines = [
        f"# Run Comparison: `{ma.run_id}` → `{mb.run_id}`",
        "",
        "| Attribute | Run A | Run B |",
        "|---|---|---|",
        f"| Run ID | `{ma.run_id}` | `{mb.run_id}` |",
        f"| Timestamp (UTC) | `{ma.timestamp_utc}` | `{mb.timestamp_utc}` |",
        f"| Queries | {ma.query_count} (`{ma.queries_file}`) | {mb.query_count} (`{mb.queries_file}`) |",
        f"| `exa-py` | `{ma.exa_py_version}` | `{mb.exa_py_version}` |",
        f"| Est. Cost | {_fmt_usd(ma.total_est_cost_usd, 4)} | {_fmt_usd(mb.total_est_cost_usd, 4)} |",
        "",
        "## Mode Metric Deltas (B − A)",
        "",
        "| Mode | Hit@K (A → B) | Δ Hit | Terms (A → B) | Δ Terms | Median ms (A → B) | Δ ms | Avg Tokens (A → B) | Δ Tokens |",
        "|---|---|---:|---|---:|---|---:|---|---:|",
    ]
    for mode in shared_modes:
        sa: ModeSummary = modes_a[mode]
        sb: ModeSummary = modes_b[mode]
        lines.append(
            f"| `{mode}` | {_fmt_pct(sa.domain_hit_rate)} → {_fmt_pct(sb.domain_hit_rate)} | "
            f"{_diff_pct(sa.domain_hit_rate, sb.domain_hit_rate)} | "
            f"{_fmt_pct(sa.avg_term_coverage)} → {_fmt_pct(sb.avg_term_coverage)} | "
            f"{_diff_pct(sa.avg_term_coverage, sb.avg_term_coverage)} | "
            f"{_fmt_num(sa.median_latency_ms, 0)} → {_fmt_num(sb.median_latency_ms, 0)} | "
            f"{_diff_num(sa.median_latency_ms, sb.median_latency_ms, 0)} | "
            f"{_fmt_num(sa.avg_payload_tokens, 0)} → {_fmt_num(sb.avg_payload_tokens, 0)} | "
            f"{_diff_num(sa.avg_payload_tokens, sb.avg_payload_tokens, 0)} |"
        )

    if only_a or only_b:
        lines.extend(["", f"- Modes only in A: {', '.join(f'`{m}`' for m in only_a) or 'none'}"])
        lines.append(f"- Modes only in B: {', '.join(f'`{m}`' for m in only_b) or 'none'}")

    # Query-level hit flips on shared (query_id, mode)
    idx_a = {(r.query_id, r.mode): r for r in run_a.results}
    flips: list[str] = []
    for rb in run_b.results:
        ra = idx_a.get((rb.query_id, rb.mode))
        if ra and ra.domain_hit is not None and rb.domain_hit is not None and ra.domain_hit != rb.domain_hit:
            arrow = "MISS → HIT" if rb.domain_hit else "HIT → MISS"
            flips.append(f"- `{rb.query_id}` (`{rb.mode}`): **{arrow}**")

    lines.extend(["", "## Domain Hit Flips (Shared Queries & Modes)", ""])
    if flips:
        lines.extend(flips)
    else:
        lines.append("No `domain_hit` flips detected between Run A and Run B.")
    lines.append("")
    return "\n".join(lines)


def _safe_json_for_script(obj: object) -> str:
    """Serialize JSON safely for inline <script> tag embedding."""
    return json.dumps(obj, ensure_ascii=False).replace("</", "<\\/")


def render_html(summary: RunSummary) -> str:
    """Render standalone single-file interactive HTML report (zero build step)."""
    payload_dict = summary.model_dump(mode="json")
    reported_by_mode = _compute_reported_cost_by_mode(summary)
    for ms_dict in payload_dict.get("mode_summaries", []):
        tot_rep, rep_1k = reported_by_mode.get(ms_dict["mode"], (None, None))
        ms_dict["total_reported_cost_usd"] = tot_rep
        ms_dict["reported_cost_per_1k_usd"] = rep_1k
    data_json = _safe_json_for_script(payload_dict)
    run_id_esc = html.escape(summary.metadata.run_id)
    pricing_url_esc = html.escape(PRICING_SOURCE)
    pricing_date_esc = html.escape(summary.metadata.pricing_as_of)

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Exa Eval Harness — {run_id_esc}</title>
  <style>
    :root {{
      --bg: #f6f7f9;
      --surface: #ffffff;
      --surface-alt: #f0f2f6;
      --border: #dfe3eb;
      --text: #141923;
      --muted: #5b6577;
      --accent-lite: #059669;
      --accent-auto: #3b5bdb;
      --accent-text: #475569;
      --accent-answer: #b45309;
      --accent-alt: #7c3aed;
      --ok-bg: #e6f6ef;
      --ok-fg: #046c4e;
      --miss-bg: #fdecec;
      --miss-fg: #9b1c1c;
      --warn-bg: #fef6e4;
      --warn-fg: #92400e;
      --mono: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
      --sans: -apple-system, BlinkMacSystemFont, "Segoe UI", Inter, Roboto, Helvetica, Arial, sans-serif;
    }}
    * {{ box-sizing: border-box; }}
    html, body {{
      margin: 0;
      padding: 0;
      background: var(--bg);
      color: var(--text);
      font-family: var(--sans);
      font-size: 14px;
      line-height: 1.5;
      -webkit-font-smoothing: antialiased;
    }}
    a {{ color: var(--accent-auto); text-decoration: none; }}
    a:hover {{ text-decoration: underline; }}
    .wrap {{
      max-width: 1180px;
      margin: 0 auto;
      padding: 28px 20px 64px;
    }}
    header.hero {{
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      align-items: flex-end;
      gap: 16px;
      padding-bottom: 18px;
      border-bottom: 1px solid var(--border);
      margin-bottom: 22px;
    }}
    .eyebrow {{
      font-family: var(--mono);
      font-size: 11px;
      letter-spacing: 0.08em;
      text-transform: uppercase;
      color: var(--muted);
      margin-bottom: 4px;
    }}
    h1 {{
      margin: 0;
      font-size: 26px;
      font-weight: 700;
      letter-spacing: -0.02em;
    }}
    .subtitle {{
      margin: 6px 0 0;
      color: var(--muted);
      max-width: 680px;
    }}
    .meta-strip {{
      display: flex;
      flex-wrap: wrap;
      gap: 8px;
      font-family: var(--mono);
      font-size: 11px;
    }}
    .meta-chip {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 999px;
      padding: 4px 10px;
      color: var(--muted);
    }}
    .meta-chip strong {{ color: var(--text); font-weight: 600; }}
    .kpi-grid {{
      display: grid;
      grid-template-columns: repeat(4, minmax(0, 1fr));
      gap: 14px;
      margin-bottom: 24px;
    }}
    @media (max-width: 860px) {{
      .kpi-grid {{ grid-template-columns: repeat(2, minmax(0, 1fr)); }}
    }}
    @media (max-width: 520px) {{
      .kpi-grid {{ grid-template-columns: 1fr; }}
    }}
    .kpi {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 14px 16px;
    }}
    .kpi-label {{
      font-size: 11px;
      font-family: var(--mono);
      text-transform: uppercase;
      letter-spacing: 0.05em;
      color: var(--muted);
    }}
    .kpi-value {{
      margin-top: 6px;
      font-size: 24px;
      font-weight: 700;
      font-family: var(--mono);
      letter-spacing: -0.02em;
    }}
    .kpi-sub {{
      margin-top: 3px;
      font-size: 12px;
      color: var(--muted);
    }}
    section {{
      margin-top: 26px;
    }}
    .section-head {{
      display: flex;
      justify-content: space-between;
      align-items: baseline;
      margin-bottom: 12px;
      gap: 12px;
      flex-wrap: wrap;
    }}
    h2 {{
      margin: 0;
      font-size: 16px;
      font-weight: 700;
      letter-spacing: -0.01em;
    }}
    .section-note {{
      font-size: 12px;
      color: var(--muted);
    }}
    .chart-grid {{
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 14px;
    }}
    @media (max-width: 860px) {{
      .chart-grid {{ grid-template-columns: 1fr; }}
    }}
    .card {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 16px;
    }}
    .card-title {{
      font-size: 13px;
      font-weight: 600;
      margin: 0 0 10px;
      display: flex;
      justify-content: space-between;
      align-items: center;
    }}
    .card-title span.unit {{
      font-family: var(--mono);
      font-size: 11px;
      font-weight: 400;
      color: var(--muted);
    }}
    .table-wrap {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 10px;
      overflow-x: auto;
    }}
    table {{
      width: 100%;
      border-collapse: collapse;
      font-size: 13px;
    }}
    th, td {{
      padding: 10px 12px;
      border-bottom: 1px solid var(--border);
      text-align: left;
      white-space: nowrap;
    }}
    th {{
      font-family: var(--mono);
      font-size: 11px;
      font-weight: 600;
      text-transform: uppercase;
      letter-spacing: 0.04em;
      color: var(--muted);
      background: var(--surface-alt);
    }}
    td.num, th.num {{ text-align: right; font-family: var(--mono); }}
    tbody tr:last-child td {{ border-bottom: none; }}
    .mode-dot {{
      display: inline-block;
      width: 8px;
      height: 8px;
      border-radius: 999px;
      margin-right: 6px;
      vertical-align: middle;
    }}
    .controls {{
      display: flex;
      flex-wrap: wrap;
      gap: 10px;
      align-items: center;
      margin-bottom: 12px;
    }}
    .pill-group {{
      display: flex;
      flex-wrap: wrap;
      gap: 6px;
    }}
    button.pill {{
      border: 1px solid var(--border);
      background: var(--surface);
      color: var(--muted);
      border-radius: 999px;
      padding: 5px 12px;
      font-size: 12px;
      font-family: var(--sans);
      cursor: pointer;
    }}
    button.pill:hover {{ border-color: #b7c0d0; color: var(--text); }}
    button.pill.active {{
      background: var(--text);
      border-color: var(--text);
      color: #fff;
    }}
    .search-input {{
      flex: 1 1 220px;
      min-width: 180px;
      padding: 6px 11px;
      border: 1px solid var(--border);
      border-radius: 8px;
      background: var(--surface);
      font-size: 13px;
      color: var(--text);
    }}
    label.toggle {{
      display: inline-flex;
      align-items: center;
      gap: 6px;
      font-size: 12px;
      color: var(--muted);
      cursor: pointer;
      user-select: none;
    }}
    .query-list {{
      display: flex;
      flex-direction: column;
      gap: 8px;
    }}
    .query-row {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 10px;
      overflow: hidden;
    }}
    .query-summary {{
      width: 100%;
      border: none;
      background: transparent;
      padding: 12px 14px;
      text-align: left;
      display: grid;
      grid-template-columns: minmax(220px, 1.8fr) auto auto;
      gap: 12px;
      align-items: center;
      cursor: pointer;
      color: var(--text);
      font-family: var(--sans);
    }}
    .query-summary:hover {{ background: #fafbfc; }}
    @media (max-width: 720px) {{
      .query-summary {{ grid-template-columns: 1fr; gap: 8px; }}
    }}
    .q-id {{
      font-family: var(--mono);
      font-size: 12px;
      font-weight: 600;
    }}
    .q-cat {{
      font-family: var(--mono);
      font-size: 10px;
      color: var(--muted);
      background: var(--surface-alt);
      padding: 2px 6px;
      border-radius: 4px;
      margin-left: 6px;
    }}
    .q-text {{
      display: block;
      margin-top: 2px;
      font-size: 13px;
      color: var(--muted);
    }}
    .badge-strip {{
      display: flex;
      flex-wrap: wrap;
      gap: 5px;
    }}
    .badge {{
      display: inline-flex;
      align-items: center;
      gap: 4px;
      font-family: var(--mono);
      font-size: 11px;
      padding: 2px 7px;
      border-radius: 5px;
      border: 1px solid transparent;
    }}
    .badge.ok {{ background: var(--ok-bg); color: var(--ok-fg); }}
    .badge.miss {{ background: var(--miss-bg); color: var(--miss-fg); }}
    .badge.warn {{ background: var(--warn-bg); color: var(--warn-fg); }}
    .badge.na {{ background: var(--surface-alt); color: var(--muted); }}
    .chevron {{
      font-family: var(--mono);
      font-size: 12px;
      color: var(--muted);
    }}
    .query-detail {{
      display: none;
      border-top: 1px solid var(--border);
      background: #fafbfd;
      padding: 14px;
    }}
    .query-row.open .query-detail {{ display: block; }}
    .expected-bar {{
      font-size: 12px;
      color: var(--muted);
      margin-bottom: 12px;
      font-family: var(--mono);
    }}
    .mode-grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(260px, 1fr));
      gap: 12px;
    }}
    .mode-panel {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 12px;
      display: flex;
      flex-direction: column;
      gap: 8px;
    }}
    .mode-panel-head {{
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 8px;
      font-family: var(--mono);
      font-size: 12px;
      font-weight: 600;
    }}
    .mode-stats {{
      display: flex;
      flex-wrap: wrap;
      gap: 8px;
      font-family: var(--mono);
      font-size: 11px;
      color: var(--muted);
      padding-bottom: 6px;
      border-bottom: 1px dashed var(--border);
    }}
    .url-list {{
      margin: 0;
      padding-left: 16px;
      font-size: 12px;
      display: flex;
      flex-direction: column;
      gap: 4px;
    }}
    .url-list li {{
      overflow: hidden;
      text-overflow: ellipsis;
      white-space: nowrap;
    }}
    .snippet {{
      font-size: 12px;
      color: var(--muted);
      background: var(--surface-alt);
      border-radius: 6px;
      padding: 7px 9px;
      word-break: break-word;
    }}
    footer.limitations {{
      margin-top: 34px;
      padding-top: 18px;
      border-top: 1px solid var(--border);
      color: var(--muted);
      font-size: 12px;
    }}
    footer.limitations h3 {{
      margin: 0 0 8px;
      font-size: 13px;
      color: var(--text);
    }}
    footer.limitations ul {{
      margin: 0;
      padding-left: 18px;
    }}
    .empty-state {{
      padding: 28px;
      text-align: center;
      color: var(--muted);
      background: var(--surface);
      border: 1px dashed var(--border);
      border-radius: 10px;
    }}
  </style>
</head>
<body>
  <div class="wrap">
    <header class="hero">
      <div>
        <div class="eyebrow">Exa Eval Harness · Saved Run Report</div>
        <h1>Search &amp; Content Mode Benchmark</h1>
        <p class="subtitle">Comparing Exa API modes on deterministic domain hit rate, term coverage, wall-clock latency, <code>cl100k_base</code> token count, and estimated cost per 1,000 queries.</p>
      </div>
      <div class="meta-strip" id="meta-strip"></div>
    </header>

    <div class="kpi-grid" id="kpi-grid"></div>

    <section>
      <div class="section-head">
        <h2>Mode Comparison Charts</h2>
        <span class="section-note">All values computed directly from the saved run JSON</span>
      </div>
      <div class="chart-grid" id="chart-grid"></div>
    </section>

    <section>
      <div class="section-head">
        <h2>Summary Metrics Table</h2>
        <span class="section-note" id="pricing-note"></span>
      </div>
      <div class="table-wrap">
        <table id="summary-table"></table>
      </div>
    </section>

    <section>
      <div class="section-head">
        <h2>Per-Category Breakdown</h2>
        <span class="section-note">Shows where <code>lite</code> matches <code>auto</code> and where <code>auto</code> wins</span>
      </div>
      <div class="table-wrap">
        <table id="category-table"></table>
      </div>
    </section>

    <section>
      <div class="section-head">
        <h2>Interactive Query Explorer</h2>
        <span class="section-note" id="explorer-count"></span>
      </div>
      <div class="controls">
        <div class="pill-group" id="cat-pills"></div>
        <input class="search-input" id="search-input" type="search" placeholder="Filter by query id, text, URL, or missing term…" />
        <label class="toggle">
          <input type="checkbox" id="issues-only" />
          Disagreements / misses only
        </label>
      </div>
      <div class="query-list" id="query-list"></div>
    </section>

    <footer class="limitations">
      <h3>Methodology &amp; Honest Limitations</h3>
      <ul>
        <li><strong>Pricing estimate:</strong> USD costs are estimated from published Exa rates (<a href="{pricing_url_esc}" target="_blank" rel="noopener noreferrer">{pricing_url_esc}</a>, verified {pricing_date_esc}) unless explicitly marked as API-reported <code>cost_dollars.total</code>.</li>
        <li><strong>Token count proxy:</strong> Payload token counts use <code>tiktoken</code> (<code>cl100k_base</code>) over concatenated returned text/highlights. Actual token counts vary across LLM tokenizers.</li>
        <li><strong>Objective metrics vs. semantic quality:</strong> <code>domain_hit@K</code> and <code>term_coverage</code> are reproducible proxies, not substitutes for human relevance review or a calibrated LLM judge.</li>
        <li><strong>Sample size &amp; variance:</strong> {'Single run' if summary.metadata.repeats == 1 else f'{summary.metadata.repeats}× live repeats ({summary.metadata.live_calls} live calls)'} over a curated query suite. Latency figures depend on network conditions at run time; repeat runs are needed for tight SLA estimates.</li>
        <li><strong>Data safety:</strong> This standalone report contains zero API keys, request headers, or environment secrets.</li>
      </ul>
    </footer>
  </div>

  <script id="eval-data" type="application/json">{data_json}</script>
  <script>
    (() => {{
      const DATA = JSON.parse(document.getElementById("eval-data").textContent);
      const MODE_COLORS = {{
        lite_highlights: "#059669",
        auto_highlights: "#3b5bdb",
        auto_text: "#475569",
        lite_text: "#0d9488",
        answer: "#b45309",
      }};
      const fallbackColors = ["#7c3aed", "#db2777", "#0284c7", "#65a30d"];
      const modeColor = (m, idx = 0) => MODE_COLORS[m] || fallbackColors[idx % fallbackColors.length];

      const esc = (s) => String(s ?? "")
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;")
        .replace(/'/g, "&#39;");

      const fmtPct = (v, d = 1) => (v == null ? "—" : (v * 100).toFixed(d) + "%");
      const fmtNum = (v, d = 0) => (v == null ? "—" : Number(v).toLocaleString(undefined, {{ maximumFractionDigits: d, minimumFractionDigits: d }}));
      const fmtUsd = (v, d = 4) => (v == null ? "—" : "$" + Number(v).toFixed(d));
      const fmtDeltaPct = (v) => {{
        if (v == null) return "—";
        if (Math.abs(v) < 0.05) return "baseline";
        return (v > 0 ? "+" : "") + v.toFixed(1) + "%";
      }};

      const meta = DATA.metadata;
      const summaries = DATA.mode_summaries || [];
      const hasReportedCost = summaries.some((m) => m.reported_cost_per_1k_usd != null);
      const totalReportedCost = hasReportedCost
        ? summaries.reduce((acc, m) => acc + (m.total_reported_cost_usd || 0), 0)
        : null;

      // Metadata chips
      document.getElementById("meta-strip").innerHTML = [
        `<span class="meta-chip">run <strong>${{esc(meta.run_id)}}</strong></span>`,
        `<span class="meta-chip">exa-py <strong>${{esc(meta.exa_py_version)}}</strong></span>`,
        `<span class="meta-chip">queries <strong>${{esc(meta.query_count)}}</strong></span>`,
        `<span class="meta-chip">cache/live <strong>${{esc(meta.cache_hits)}} / ${{esc(meta.live_calls)}}</strong></span>`,
        totalReportedCost != null
          ? `<span class="meta-chip">api spend <strong>${{fmtUsd(totalReportedCost, 4)}}</strong> (est ${{fmtUsd(meta.total_est_cost_usd, 4)}})</span>`
          : `<span class="meta-chip">est. spend <strong>${{fmtUsd(meta.total_est_cost_usd, 4)}}</strong></span>`,
      ].join("");

      document.getElementById("pricing-note").textContent =
        `Pricing table as of ${{meta.pricing_as_of}} · tokenizer: ${{meta.tokenizer_encoding}}${{totalReportedCost != null ? " · API-reported cost from cost_dollars.total" : ""}}`;

      // KPI cards
      const bestHit = summaries.reduce((best, m) => (m.domain_hit_rate != null && (!best || m.domain_hit_rate > best.domain_hit_rate) ? m : best), null);
      const fastest = summaries.reduce((best, m) => (m.median_latency_ms != null && (!best || m.median_latency_ms < best.median_latency_ms) ? m : best), null);
      const costKey = hasReportedCost ? "reported_cost_per_1k_usd" : "est_cost_per_1k_usd";
      const cheapest = summaries.reduce((best, m) => (m[costKey] != null && (!best || m[costKey] < best[costKey]) ? m : best), null);
      const highlightModes = summaries.filter((m) => m.mode.includes("highlights") && m.tokens_vs_baseline_pct != null);
      const bestReduction = highlightModes.reduce((best, m) => (!best || m.tokens_vs_baseline_pct < best.tokens_vs_baseline_pct ? m : best), null);

      const kpis = [
        {{
          label: "Best Domain Hit@K",
          value: bestHit ? fmtPct(bestHit.domain_hit_rate) : "—",
          sub: bestHit ? `${{bestHit.mode}}` : "no data",
        }},
        {{
          label: "Fastest Median Latency",
          value: fastest ? `${{fmtNum(fastest.median_latency_ms, 0)}} ms` : "—",
          sub: fastest
            ? (meta.repeats > 1 && fastest.min_latency_ms != null && fastest.max_latency_ms != null
              ? `${{fastest.mode}} (min ${{fmtNum(fastest.min_latency_ms, 0)}} · max ${{fmtNum(fastest.max_latency_ms, 0)}} ms, ${{meta.repeats}}x)`
              : `${{fastest.mode}} (p95 ${{fmtNum(fastest.p95_latency_ms, 0)}} ms)`)
            : "no data",
        }},
        {{
          label: "Token Change vs Baseline",
          value: bestReduction ? fmtDeltaPct(bestReduction.tokens_vs_baseline_pct) : "—",
          sub: bestReduction && meta.baseline_mode ? `${{bestReduction.mode}} vs ${{meta.baseline_mode}}` : "baseline unavailable",
        }},
        {{
          label: hasReportedCost ? "Lowest API Cost / 1k" : "Lowest Est. Cost / 1k",
          value: cheapest ? fmtUsd(cheapest[costKey], 2) : "—",
          sub: cheapest
            ? (hasReportedCost
              ? `${{cheapest.mode}} · api ${{fmtUsd(totalReportedCost, 4)}} (est ${{fmtUsd(meta.total_est_cost_usd, 4)}})`
              : `${{cheapest.mode}} · run est ${{fmtUsd(meta.total_est_cost_usd, 4)}}`)
            : "no data",
        }},
      ];
      document.getElementById("kpi-grid").innerHTML = kpis.map((k) => `
        <div class="kpi">
          <div class="kpi-label">${{esc(k.label)}}</div>
          <div class="kpi-value">${{esc(k.value)}}</div>
          <div class="kpi-sub">${{esc(k.sub)}}</div>
        </div>
      `).join("");

      // SVG Horizontal Bar Chart builder
      function renderBarChart({{ title, unit, items, maxVal, formatVal, secondary }}) {{
        const rowH = secondary ? 38 : 30;
        const labelW = 148;
        const valW = 86;
        const barMaxW = 280;
        const totalW = labelW + barMaxW + valW;
        const totalH = Math.max(40, items.length * rowH + 10);
        const safeMax = maxVal > 0 ? maxVal : 1;

        const rowsSvg = items.map((it, idx) => {{
          const y = idx * rowH + 8;
          const w = Math.max(2, (Math.max(0, it.value || 0) / safeMax) * barMaxW);
          const color = modeColor(it.mode, idx);
          const secBar = secondary && it.secondary != null ? `
            <rect x="${{labelW}}" y="${{y + 16}}" width="${{Math.max(2, (it.secondary / safeMax) * barMaxW)}}" height="6" rx="3" fill="${{color}}" opacity="0.32"></rect>
          ` : "";
          const labelY = y + (secondary ? 13 : 14);
          const valText = secondary && it.secondary != null
            ? `${{formatVal(it.value)}} / ${{formatVal(it.secondary)}}`
            : formatVal(it.value);
          return `
            <g>
              <text x="0" y="${{labelY}}" font-size="11.5" font-family="ui-monospace, SFMono-Regular, Menlo, monospace" fill="#141923">${{esc(it.mode)}}</text>
              <rect x="${{labelW}}" y="${{y + 2}}" width="${{barMaxW}}" height="${{secondary ? 11 : 14}}" rx="3" fill="#eef1f6"></rect>
              <rect x="${{labelW}}" y="${{y + 2}}" width="${{w.toFixed(1)}}" height="${{secondary ? 11 : 14}}" rx="3" fill="${{color}}"></rect>
              ${{secBar}}
              <text x="${{labelW + barMaxW + 8}}" y="${{labelY}}" font-size="11" font-family="ui-monospace, SFMono-Regular, Menlo, monospace" fill="#5b6577">${{esc(valText)}}</text>
            </g>
          `;
        }}).join("");

        return `
          <div class="card">
            <div class="card-title"><span>${{esc(title)}}</span><span class="unit">${{esc(unit)}}</span></div>
            <svg viewBox="0 0 ${{totalW}} ${{totalH}}" width="100%" role="img" aria-label="${{esc(title)}}">
              ${{rowsSvg}}
            </svg>
          </div>
        `;
      }}

      const maxLat = Math.max(1, ...summaries.map((m) => Math.max(m.median_latency_ms || 0, m.p95_latency_ms || 0, m.max_latency_ms || 0)));
      const maxTok = Math.max(1, ...summaries.map((m) => m.avg_payload_tokens || 0));
      const maxCost = Math.max(0.01, ...summaries.map((m) => m.est_cost_per_1k_usd || 0));

      document.getElementById("chart-grid").innerHTML = [
        renderBarChart({{
          title: "Domain Hit@K",
          unit: "higher is better",
          items: summaries.map((m) => ({{ mode: m.mode, value: (m.domain_hit_rate || 0) * 100 }})),
          maxVal: 100,
          formatVal: (v) => v.toFixed(1) + "%",
        }}),
        renderBarChart({{
          title: "Avg Term Coverage",
          unit: "higher is better",
          items: summaries.map((m) => ({{ mode: m.mode, value: (m.avg_term_coverage || 0) * 100 }})),
          maxVal: 100,
          formatVal: (v) => v.toFixed(1) + "%",
        }}),
        renderBarChart({{
          title: "Latency (Median / p95)",
          unit: "ms · lower is better",
          items: summaries.map((m) => ({{ mode: m.mode, value: m.median_latency_ms || 0, secondary: m.p95_latency_ms || 0 }})),
          maxVal: maxLat,
          formatVal: (v) => Math.round(v),
          secondary: true,
        }}),
        renderBarChart({{
          title: "Avg Payload Tokens",
          unit: `${{meta.tokenizer_encoding}} · lower is leaner`,
          items: summaries.map((m) => ({{ mode: m.mode, value: m.avg_payload_tokens || 0 }})),
          maxVal: maxTok,
          formatVal: (v) => Math.round(v).toLocaleString(),
        }}),
        renderBarChart({{
          title: hasReportedCost ? "API-Reported vs Est. Cost / 1k" : "Estimated Cost per 1,000 Queries",
          unit: hasReportedCost ? "USD · API solid / est faded" : "USD · published rates",
          items: summaries.map((m) => ({{
            mode: m.mode,
            value: hasReportedCost ? (m.reported_cost_per_1k_usd || 0) : (m.est_cost_per_1k_usd || 0),
            secondary: hasReportedCost ? (m.est_cost_per_1k_usd || 0) : null,
          }})),
          maxVal: maxCost,
          formatVal: (v) => "$" + v.toFixed(2),
          secondary: hasReportedCost,
        }}),
      ].join("");

      // Summary table
      document.getElementById("summary-table").innerHTML = `
        <thead>
          <tr>
            <th>Mode</th>
            <th class="num">Domain Hit@K</th>
            <th class="num">Prec@K</th>
            <th class="num">Term Cov</th>
            ${{meta.repeats > 1 ? `<th class="num">Min ms</th>` : ""}}
            <th class="num">Median ms</th>
            <th class="num">p95 ms</th>
            ${{meta.repeats > 1 ? `<th class="num">Max ms</th>` : ""}}
            <th class="num">Avg Tokens</th>
            <th class="num">vs Baseline</th>
            <th class="num">Est. $/1k</th>
            <th class="num">API $/1k</th>
            <th class="num">Err / Empty</th>
          </tr>
        </thead>
        <tbody>
          ${{summaries.map((m, idx) => `
            <tr>
              <td><span class="mode-dot" style="background:${{modeColor(m.mode, idx)}}"></span><code>${{esc(m.mode)}}</code></td>
              <td class="num">${{fmtPct(m.domain_hit_rate)}}</td>
              <td class="num">${{fmtPct(m.avg_domain_precision)}}</td>
              <td class="num">${{fmtPct(m.avg_term_coverage)}}</td>
              ${{meta.repeats > 1 ? `<td class="num">${{fmtNum(m.min_latency_ms, 0)}}</td>` : ""}}
              <td class="num">${{fmtNum(m.median_latency_ms, 0)}}</td>
              <td class="num">${{fmtNum(m.p95_latency_ms, 0)}}</td>
              ${{meta.repeats > 1 ? `<td class="num">${{fmtNum(m.max_latency_ms, 0)}}</td>` : ""}}
              <td class="num">${{fmtNum(m.avg_payload_tokens, 0)}}</td>
              <td class="num">${{fmtDeltaPct(m.tokens_vs_baseline_pct)}}</td>
              <td class="num">${{fmtUsd(m.est_cost_per_1k_usd, 2)}}</td>
              <td class="num">${{fmtUsd(m.reported_cost_per_1k_usd, 2)}}</td>
              <td class="num">${{m.failed}} / ${{m.empty_results}}</td>
            </tr>
          `).join("")}}
        </tbody>
      `;

      // Category breakdown table
      const catRows = DATA.category_summaries || [];
      document.getElementById("category-table").innerHTML = `
        <thead>
          <tr>
            <th>Category</th>
            <th>Mode</th>
            <th class="num">n</th>
            <th class="num">Domain Hit@K</th>
            <th class="num">Term Cov</th>
            <th class="num">Median ms</th>
            <th class="num">Avg Tokens</th>
            <th class="num">Est. Spend</th>
            <th class="num">Failed</th>
          </tr>
        </thead>
        <tbody>
          ${{catRows.map((c) => `
            <tr>
              <td><code>${{esc(c.category)}}</code></td>
              <td><span class="mode-dot" style="background:${{modeColor(c.mode)}}"></span><code>${{esc(c.mode)}}</code></td>
              <td class="num">${{c.total_queries}}</td>
              <td class="num">${{fmtPct(c.domain_hit_rate)}}</td>
              <td class="num">${{fmtPct(c.avg_term_coverage)}}</td>
              <td class="num">${{fmtNum(c.median_latency_ms, 0)}}</td>
              <td class="num">${{fmtNum(c.avg_payload_tokens, 0)}}</td>
              <td class="num">${{fmtUsd(c.total_est_cost_usd, 4)}}</td>
              <td class="num">${{c.failed}}</td>
            </tr>
          `).join("")}}
        </tbody>
      `;

      // Query Explorer
      const resultsByQuery = {{}};
      for (const r of (DATA.results || [])) {{
        (resultsByQuery[r.query_id] ||= []).push(r);
      }}
      const modeOrder = meta.modes || [];
      const categories = ["all", ...Array.from(new Set((DATA.queries || []).map((q) => q.category)))];

      let activeCategory = "all";
      let issuesOnly = false;
      let searchTerm = "";

      const pillsEl = document.getElementById("cat-pills");
      pillsEl.innerHTML = categories.map((c) =>
        `<button class="pill${{c === "all" ? " active" : ""}}" data-cat="${{esc(c)}}">${{esc(c === "all" ? "All categories" : c)}}</button>`
      ).join("");

      pillsEl.addEventListener("click", (e) => {{
        const btn = e.target.closest("button.pill");
        if (!btn) return;
        activeCategory = btn.dataset.cat;
        pillsEl.querySelectorAll("button.pill").forEach((b) => b.classList.toggle("active", b === btn));
        renderExplorer();
      }});

      document.getElementById("issues-only").addEventListener("change", (e) => {{
        issuesOnly = e.target.checked;
        renderExplorer();
      }});

      document.getElementById("search-input").addEventListener("input", (e) => {{
        searchTerm = e.target.value.trim().toLowerCase();
        renderExplorer();
      }});

      function hasIssue(rows) {{
        const hitSet = new Set(rows.filter((r) => r.domain_hit != null).map((r) => r.domain_hit));
        return hitSet.size > 1 || rows.some((r) => r.error != null || r.domain_hit === false || (r.term_coverage != null && r.term_coverage < 1.0));
      }}

      function renderBadge(r) {{
        const short = r.mode.replace("_highlights", "_hl").replace("_text", "_txt");
        if (r.error) return `<span class="badge miss">${{esc(short)}}: ERR</span>`;
        if (r.domain_hit === true) return `<span class="badge ok">${{esc(short)}}: HIT</span>`;
        if (r.domain_hit === false) return `<span class="badge miss">${{esc(short)}}: MISS</span>`;
        return `<span class="badge na">${{esc(short)}}: n/a</span>`;
      }}

      function renderExplorer() {{
        const listEl = document.getElementById("query-list");
        const filtered = (DATA.queries || []).filter((q) => {{
          if (activeCategory !== "all" && q.category !== activeCategory) return false;
          const rows = resultsByQuery[q.id] || [];
          if (issuesOnly && !hasIssue(rows)) return false;
          if (searchTerm) {{
            const hay = [
              q.id,
              q.category,
              q.query,
              ...(q.expected_domains || []),
              ...(q.must_contain_terms || []),
              ...rows.flatMap((r) => [...(r.urls || []), ...(r.missing_terms || []), r.error || ""]),
            ].join(" ").toLowerCase();
            if (!hay.includes(searchTerm)) return false;
          }}
          return true;
        }});

        document.getElementById("explorer-count").textContent =
          `Showing ${{filtered.length}} of ${{(DATA.queries || []).length}} queries · click any row to expand`;

        if (!filtered.length) {{
          listEl.innerHTML = `<div class="empty-state">No queries match the current filters.</div>`;
          return;
        }}

        listEl.innerHTML = filtered.map((q) => {{
          const rows = (resultsByQuery[q.id] || []).slice().sort(
            (a, b) => modeOrder.indexOf(a.mode) - modeOrder.indexOf(b.mode)
          );
          const expectedHtml = [
            (q.expected_domains || []).length ? `expected_domains: ${{esc(q.expected_domains.join(", "))}}` : "",
            (q.must_contain_terms || []).length ? `must_contain_terms: ${{esc(q.must_contain_terms.join(", "))}}` : "",
            q.start_published_date ? `start_published_date: ${{esc(q.start_published_date)}}` : "",
            q.category_filter ? `category: ${{esc(q.category_filter)}}` : "",
          ].filter(Boolean).join(" · ");

          const panelsHtml = rows.map((r, idx) => {{
            const hitBadge = r.error
              ? `<span class="badge miss">ERROR</span>`
              : (r.domain_hit === true ? `<span class="badge ok">HIT</span>` : (r.domain_hit === false ? `<span class="badge miss">MISS</span>` : `<span class="badge na">n/a</span>`));
            const urlsHtml = (r.urls || []).map((u, ui) => {{
              const label = (r.titles && r.titles[ui]) ? `${{r.titles[ui]}} — ${{u}}` : u;
              return `<li><a href="${{esc(u)}}" target="_blank" rel="noopener noreferrer" title="${{esc(label)}}">${{esc(u)}}</a></li>`;
            }}).join("");
            const missingHtml = (r.missing_terms || []).length
              ? `<div class="badge warn">missing: ${{esc(r.missing_terms.join(", "))}}</div>`
              : "";
            const errHtml = r.error ? `<div class="snippet" style="color:#9b1c1c;background:#fdecec">${{esc(r.error)}}</div>` : "";
            const snipHtml = (r.snippet_preview || []).length
              ? `<div class="snippet">${{esc(r.snippet_preview[0])}}</div>`
              : "";
            const costStr = r.reported_cost_usd != null
              ? `${{fmtUsd(r.est_cost_usd, 4)}} est / ${{fmtUsd(r.reported_cost_usd, 4)}} api`
              : `${{fmtUsd(r.est_cost_usd, 4)}} est`;

            return `
              <div class="mode-panel">
                <div class="mode-panel-head">
                  <span><span class="mode-dot" style="background:${{modeColor(r.mode, idx)}}"></span>${{esc(r.mode)}}</span>
                  ${{hitBadge}}
                </div>
                <div class="mode-stats">
                  <span>${{Math.round(r.latency_ms)}} ms</span>
                  <span>${{Number(r.payload_tokens || 0).toLocaleString()}} tok</span>
                  <span>terms ${{fmtPct(r.term_coverage, 0)}}</span>
                  <span>${{esc(costStr)}}</span>
                  ${{r.from_cache ? "<span>cached</span>" : ""}}
                </div>
                ${{errHtml}}
                ${{missingHtml}}
                ${{urlsHtml ? `<ol class="url-list">${{urlsHtml}}</ol>` : `<div class="snippet">No URLs returned.</div>`}}
                ${{snipHtml}}
              </div>
            `;
          }}).join("");

          return `
            <div class="query-row" data-qid="${{esc(q.id)}}">
              <button class="query-summary" type="button">
                <div>
                  <span class="q-id">${{esc(q.id)}}</span><span class="q-cat">${{esc(q.category)}}</span>
                  <span class="q-text">${{esc(q.query)}}</span>
                </div>
                <div class="badge-strip">${{rows.map(renderBadge).join("")}}</div>
                <span class="chevron">▸</span>
              </button>
              <div class="query-detail">
                <div class="expected-bar">${{expectedHtml}}</div>
                <div class="mode-grid">${{panelsHtml}}</div>
              </div>
            </div>
          `;
        }}).join("");

        listEl.querySelectorAll(".query-summary").forEach((btn) => {{
          btn.addEventListener("click", () => {{
            const row = btn.closest(".query-row");
            const isOpen = row.classList.toggle("open");
            btn.querySelector(".chevron").textContent = isOpen ? "▾" : "▸";
          }});
        }});
      }}

      renderExplorer();
    }})();
  </script>
</body>
</html>
"""


def write_reports(
    summary: RunSummary,
    *,
    md_path: str | Path | None = None,
    html_path: str | Path | None = None,
) -> list[Path]:
    """Generate and write Markdown and/or HTML report files from a RunSummary."""
    written: list[Path] = []
    if md_path is not None:
        mp = Path(md_path)
        mp.parent.mkdir(parents=True, exist_ok=True)
        mp.write_text(render_markdown(summary), encoding="utf-8")
        written.append(mp)
    if html_path is not None:
        hp = Path(html_path)
        hp.parent.mkdir(parents=True, exist_ok=True)
        hp.write_text(render_html(summary), encoding="utf-8")
        written.append(hp)
    return written
