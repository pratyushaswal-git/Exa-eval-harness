# Exa Eval Harness — Benchmark Report (`run_20261230_075759`)

> Generated deterministically from saved JSON. Zero fabricated metrics; all costs are estimates based on published Exa pricing unless explicitly labeled as API-reported.

## Run Metadata

| Field | Value |
|---|---|
| Run timestamp (UTC) | `2026-12-30T07:57:59.407848+00:00` |
| Queries file | `queries/eval_set.yaml` (20 queries) |
| Modes | `lite_highlights`, `auto_highlights`, `auto_text` |
| Token baseline mode | `auto_text` |
| `exa-py` version | `2.31.0` |
| Python version | `3.10.5` |
| Tokenizer proxy | `cl100k_base` |
| Repeats per query | 3 |
| Cache hits / live calls | 0 cached / 180 live |
| Est. total spend (pricing as of 2026-12-30) | $1.9800 |
| Reported API Cost (per-query `cost_dollars.total` × sample count, 180 live calls) | $1.0800 |

## Summary Comparison

| Mode | Domain Hit@K | Domain Prec@K | Term Coverage | Min ms | Median ms | p95 ms | Max ms | Avg Tokens | Tokens vs baseline | Est. $/1k | API-Reported $/1k | Failed | Empty |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `lite_highlights` | 90.0% | 40.0% | 98.3% | 501 | 763 | 1,002 | 1,292 | 2,840 | -92.0% | $9.00 | $4.00 | 0 | 0 |
| `auto_highlights` | 90.0% | 39.0% | 98.3% | 633 | 925 | 1,346 | 1,426 | 2,936 | -91.8% | $12.00 | $7.00 | 0 | 0 |
| `auto_text` | 90.0% | 40.0% | 100.0% | 697 | 1,082 | 1,544 | 1,918 | 35,649 | baseline | $12.00 | $7.00 | 0 | 0 |

## Per-Category Breakdown

| Category | Mode | n | Domain Hit@K | Term Coverage | Median ms | Avg Tokens | Est. Spend | Failed |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| `company_research` | `lite_highlights` | 5 | 60.0% | 100.0% | 759 | 2,856 | $0.0450 | 0 |
| `company_research` | `auto_highlights` | 5 | 80.0% | 100.0% | 896 | 2,928 | $0.0600 | 0 |
| `company_research` | `auto_text` | 5 | 60.0% | 100.0% | 955 | 21,940 | $0.0600 | 0 |
| `dev_docs` | `lite_highlights` | 5 | 100.0% | 100.0% | 870 | 2,951 | $0.0450 | 0 |
| `dev_docs` | `auto_highlights` | 5 | 100.0% | 100.0% | 844 | 2,949 | $0.0600 | 0 |
| `dev_docs` | `auto_text` | 5 | 100.0% | 100.0% | 779 | 17,279 | $0.0600 | 0 |
| `recent_news` | `lite_highlights` | 5 | 100.0% | 100.0% | 783 | 2,567 | $0.0450 | 0 |
| `recent_news` | `auto_highlights` | 5 | 80.0% | 100.0% | 1,019 | 2,816 | $0.0600 | 0 |
| `recent_news` | `auto_text` | 5 | 100.0% | 100.0% | 1,229 | 18,539 | $0.0600 | 0 |
| `tech_lookup` | `lite_highlights` | 5 | 100.0% | 93.3% | 753 | 2,986 | $0.0450 | 0 |
| `tech_lookup` | `auto_highlights` | 5 | 100.0% | 93.3% | 934 | 3,049 | $0.0600 | 0 |
| `tech_lookup` | `auto_text` | 5 | 100.0% | 100.0% | 1,126 | 84,837 | $0.0600 | 0 |

## Disagreements, Misses & Partial Term Coverage

### `biz-european-launch-vehicles` (company_research) — mode disagreement, domain miss
> European small launch vehicle startups Orbex Isar Aerospace Rocket Factory Augsburg

- **`lite_highlights`**: MISS | terms=100.0% (missing: none) | 759 ms | 2,633 tok | $0.0090
- **`auto_highlights`**: HIT | terms=100.0% (missing: none) | 1160 ms | 2,651 tok | $0.0120
- **`auto_text`**: MISS | terms=100.0% (missing: none) | 1010 ms | 21,209 tok | $0.0120

### `biz-serverless-postgres` (company_research) — domain miss
> serverless PostgreSQL branching pricing comparison Neon Supabase Turso

- **`lite_highlights`**: MISS | terms=100.0% (missing: none) | 779 ms | 3,207 tok | $0.0090
- **`auto_highlights`**: MISS | terms=100.0% (missing: none) | 896 ms | 3,354 tok | $0.0120
- **`auto_text`**: MISS | terms=100.0% (missing: none) | 1227 ms | 21,722 tok | $0.0120

### `news-ai-agents-mcp` (recent_news) — mode disagreement, domain miss
> Model Context Protocol MCP enterprise adoption security updates

- **`lite_highlights`**: HIT | terms=100.0% (missing: none) | 797 ms | 2,516 tok | $0.0090
- **`auto_highlights`**: MISS | terms=100.0% (missing: none) | 977 ms | 2,540 tok | $0.0120
- **`auto_text`**: HIT | terms=100.0% (missing: none) | 1430 ms | 9,543 tok | $0.0120

### `tech-hallucination-verification` (tech_lookup) — partial terms
> LLM hallucination detection factual verification FActScore atomic facts paper

- **`lite_highlights`**: HIT | terms=66.7% (missing: hallucination) | 863 ms | 2,941 tok | $0.0090
- **`auto_highlights`**: HIT | terms=66.7% (missing: hallucination) | 1346 ms | 2,982 tok | $0.0120
- **`auto_text`**: HIT | terms=100.0% (missing: none) | 1279 ms | 61,984 tok | $0.0120

## Methodology & Honest Limitations

- **Pricing estimate:** Derived from published Exa rates (https://exa.ai/docs/admin/pricing, verified 2026-12-30); actual dashboard billing can differ.
- **Token proxy:** Token counts use `tiktoken` (`cl100k_base`) on concatenated returned content payloads; other LLM tokenizers will differ slightly.
- **Objective checks vs. semantic quality:** `domain_hit@K` and `term_coverage` measure authoritative domain presence and factual keyword overlap — they do not replace human review or an LLM relevance rubric.
- **Sample size & variance:** 20 curated queries, 3 live repeats per mode (180 live calls, 0 cached). Latency (min / median / p95 / max) reflects network conditions during this run; repeat runs are recommended before making strict SLA claims.
- **Failed queries:** Errors and empty results are never silently dropped from quality rates (`domain_hit_rate` and `avg_term_coverage` count errors as `0` when checks apply).
