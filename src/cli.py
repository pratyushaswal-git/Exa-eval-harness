"""argparse CLI entry point for exa-eval-harness (run, report, compare)."""

from __future__ import annotations

import argparse
import sys
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv

from src.pricing import DEFAULT_MODES, MODE_REGISTRY
from src.reporter import render_compare_markdown, write_reports
from src.runner import (
    DEFAULT_CACHE_DIR,
    DEFAULT_RESULTS_DIR,
    build_dry_run_report,
    create_exa_client,
    execute_suite,
    load_queries,
    load_run,
    parse_modes,
    save_run,
)


def _cmd_run(args: argparse.Namespace) -> int:
    queries = load_queries(args.queries, limit=args.limit)
    modes = parse_modes(args.modes)
    cache_dir = Path(args.cache_dir)

    plan = build_dry_run_report(
        queries=queries,
        modes=modes,
        cache_dir=cache_dir,
        use_cache=not args.no_cache,
        repeats=args.repeats,
    )

    print(f"Exa Eval Harness — Plan ({args.queries})")
    print(f"  exa-py version : {plan['exa_py_version']}")
    print(f"  Queries        : {plan['query_count']} {plan['categories']}")
    print(f"  Modes          : {', '.join(modes)}")
    if plan["repeats"] > 1:
        print(f"  Repeats        : {plan['repeats']}x live per query (cache bypassed for latency variance)")
    print(f"  Total calls    : {plan['total_requests']} ({plan['cached_requests']} cached, {plan['uncached_requests']} live)")
    print(f"  Est. cost (pricing as of {plan['pricing_as_of']}):")
    for mode_id in modes:
        print(f"    - {mode_id:<16} ${plan['per_mode_est_usd'][mode_id]:.4f}")
    print(
        f"  Total est. USD : ${plan['total_est_usd']:.4f} "
        f"({plan['pct_of_starter_monthly_credit']:.2f}% of $10/mo Starter credit)"
    )

    if args.dry_run:
        print("\nDry run complete — no API calls were made.")
        return 0

    load_dotenv()
    client = create_exa_client()
    summary = execute_suite(
        queries=queries,
        modes=modes,
        queries_file=args.queries,
        client=client,
        cache_dir=cache_dir,
        use_cache=not args.no_cache,
        qps_limit=args.qps,
        baseline_mode=args.baseline_mode,
        repeats=args.repeats,
        progress_fn=lambda msg: print(msg),
    )

    out_path = (
        Path(args.out)
        if args.out
        else DEFAULT_RESULTS_DIR / f"run_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}.json"
    )
    saved = save_run(summary, out_path)
    print(f"\nSaved run JSON: {saved}")
    print(
        f"Cache hits: {summary.metadata.cache_hits} | Live calls: {summary.metadata.live_calls} | "
        f"Est. spend: ${summary.metadata.total_est_cost_usd:.4f}"
    )
    print(f"Next step: python -m src.cli report --input {saved} --md results/report.md --html docs/index.html")
    return 0


def _cmd_report(args: argparse.Namespace) -> int:
    summary = load_run(args.input)
    md_path = args.md if args.md else None
    html_path = args.html if args.html else None
    if not md_path and not html_path:
        md_path = "results/report.md"
        html_path = "docs/index.html"
    written = write_reports(summary, md_path=md_path, html_path=html_path)
    for path in written:
        print(f"Wrote report: {path}")
    return 0


def _cmd_compare(args: argparse.Namespace) -> int:
    run_a = load_run(args.a)
    run_b = load_run(args.b)
    diff_md = render_compare_markdown(run_a, run_b)
    if args.out:
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(diff_md, encoding="utf-8")
        print(f"Wrote comparison: {out_path}")
    else:
        print(diff_md)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="exa-eval",
        description="Benchmark Exa API search & content modes on quality, latency, token count, and cost.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    run_p = sub.add_parser("run", help="Validate queries, estimate cost, and optionally execute benchmark.")
    run_p.add_argument("--queries", default="queries/eval_set.yaml", help="Path to YAML query suite.")
    run_p.add_argument(
        "--modes",
        default=",".join(DEFAULT_MODES),
        help=f"Comma-separated mode IDs. Available: {', '.join(sorted(MODE_REGISTRY))}",
    )
    run_p.add_argument("--limit", type=int, default=None, help="Run only the first N queries.")
    run_p.add_argument("--dry-run", action="store_true", help="Estimate requests & cost without calling Exa.")
    run_p.add_argument("--no-cache", action="store_true", help="Bypass .cache/ disk cache.")
    run_p.add_argument("--cache-dir", default=str(DEFAULT_CACHE_DIR), help="Directory for cached API responses.")
    run_p.add_argument("--qps", type=float, default=1.0, help="Max live requests per second (default: 1.0).")
    run_p.add_argument(
        "--repeats",
        type=int,
        default=1,
        help="Live repeats per (query, mode) for min/median/max latency variance (bypasses cache when > 1).",
    )
    run_p.add_argument(
        "--baseline-mode",
        default="auto_text",
        help="Mode used as baseline for token-reduction percentage (default: auto_text).",
    )
    run_p.add_argument("--out", default=None, help="Output JSON path (default: results/run_<timestamp>.json).")
    run_p.set_defaults(func=_cmd_run)

    rep_p = sub.add_parser("report", help="Generate Markdown and standalone HTML reports from a saved run JSON.")
    rep_p.add_argument("--input", required=True, help="Path to saved run JSON in results/.")
    rep_p.add_argument("--md", default=None, help="Output Markdown path (e.g., results/report.md).")
    rep_p.add_argument("--html", default=None, help="Output single-file HTML path (e.g., docs/index.html).")
    rep_p.set_defaults(func=_cmd_report)

    cmp_p = sub.add_parser("compare", help="Compare two saved benchmark run JSON files.")
    cmp_p.add_argument("--a", required=True, help="Baseline run JSON path.")
    cmp_p.add_argument("--b", required=True, help="Candidate run JSON path.")
    cmp_p.add_argument("--out", default=None, help="Optional output Markdown path (prints to stdout if omitted).")
    cmp_p.set_defaults(func=_cmd_compare)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
