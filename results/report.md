# Exa Eval Harness — Benchmark Report (`run_20261230_074159`)

> Generated deterministically from saved JSON. Zero fabricated metrics; all costs are estimates based on published Exa pricing unless explicitly labeled as API-reported.

## Run Metadata

| Field | Value |
|---|---|
| Run timestamp (UTC) | `2026-12-30T07:41:59.302623+00:00` |
| Queries file | `queries/eval_set.yaml` (20 queries) |
| Modes | `lite_highlights`, `auto_highlights`, `auto_text` |
| Token baseline mode | `auto_text` |
| `exa-py` version | `2.31.0` |
| Python version | `3.10.5` |
| Tokenizer proxy | `cl100k_base` |
| Cache hits / live calls | 6 cached / 54 live |
| Est. total spend (pricing as of 2026-12-30) | $0.6600 |
| Reported API Cost (sum of `cost_dollars.total`) | $0.3600 |

## Summary Comparison

| Mode | Domain Hit@K | Domain Prec@K | Term Coverage | Median ms | p95 ms | Avg Tokens | Tokens vs baseline | Est. $/1k | API-Reported $/1k | Failed | Empty |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `lite_highlights` | 90.0% | 40.0% | 98.3% | 882 | 1,122 | 2,834 | -92.0% | $9.00 | $4.00 | 0 | 0 |
| `auto_highlights` | 85.0% | 39.0% | 98.3% | 1,008 | 1,438 | 2,932 | -91.8% | $12.00 | $7.00 | 0 | 0 |
| `auto_text` | 85.0% | 37.0% | 100.0% | 1,070 | 1,788 | 35,544 | baseline | $12.00 | $7.00 | 0 | 0 |

## Per-Category Breakdown

| Category | Mode | n | Domain Hit@K | Term Coverage | Median ms | Avg Tokens | Est. Spend | Failed |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| `company_research` | `lite_highlights` | 5 | 60.0% | 100.0% | 752 | 2,827 | $0.0450 | 0 |
| `company_research` | `auto_highlights` | 5 | 60.0% | 100.0% | 1,020 | 2,906 | $0.0600 | 0 |
| `company_research` | `auto_text` | 5 | 60.0% | 100.0% | 1,069 | 24,147 | $0.0600 | 0 |
| `dev_docs` | `lite_highlights` | 5 | 100.0% | 100.0% | 866 | 2,962 | $0.0450 | 0 |
| `dev_docs` | `auto_highlights` | 5 | 100.0% | 100.0% | 881 | 2,953 | $0.0600 | 0 |
| `dev_docs` | `auto_text` | 5 | 100.0% | 100.0% | 895 | 17,279 | $0.0600 | 0 |
| `recent_news` | `lite_highlights` | 5 | 100.0% | 100.0% | 932 | 2,562 | $0.0450 | 0 |
| `recent_news` | `auto_highlights` | 5 | 80.0% | 100.0% | 1,039 | 2,769 | $0.0600 | 0 |
| `recent_news` | `auto_text` | 5 | 80.0% | 100.0% | 1,182 | 15,089 | $0.0600 | 0 |
| `tech_lookup` | `lite_highlights` | 5 | 100.0% | 93.3% | 988 | 2,985 | $0.0450 | 0 |
| `tech_lookup` | `auto_highlights` | 5 | 100.0% | 93.3% | 1,036 | 3,101 | $0.0600 | 0 |
| `tech_lookup` | `auto_text` | 5 | 100.0% | 100.0% | 1,040 | 85,663 | $0.0600 | 0 |

## Disagreements, Misses & Partial Term Coverage

### `biz-european-launch-vehicles` (company_research) — domain miss
> European small launch vehicle startups Orbex Isar Aerospace Rocket Factory Augsburg

- **`lite_highlights`**: MISS | terms=100.0% (missing: none) | 793 ms | 2,633 tok | $0.0090
- **`auto_highlights`**: MISS | terms=100.0% (missing: none) | 997 ms | 2,624 tok | $0.0120
- **`auto_text`**: MISS | terms=100.0% (missing: none) | 1205 ms | 30,977 tok | $0.0120

### `biz-serverless-postgres` (company_research) — domain miss
> serverless PostgreSQL branching pricing comparison Neon Supabase Turso

- **`lite_highlights`**: MISS | terms=100.0% (missing: none) | 752 ms | 3,125 tok | $0.0090
- **`auto_highlights`**: MISS | terms=100.0% (missing: none) | 1427 ms | 3,268 tok | $0.0120
- **`auto_text`**: MISS | terms=100.0% (missing: none) | 885 ms | 23,711 tok | $0.0120

### `news-ai-agents-mcp` (recent_news) — mode disagreement, domain miss
> Model Context Protocol MCP enterprise adoption security updates

- **`lite_highlights`**: HIT | terms=100.0% (missing: none) | 894 ms | 2,516 tok | $0.0090
- **`auto_highlights`**: MISS | terms=100.0% (missing: none) | 1121 ms | 2,540 tok | $0.0120
- **`auto_text`**: MISS | terms=100.0% (missing: none) | 1182 ms | 14,395 tok | $0.0120

### `tech-hallucination-verification` (tech_lookup) — partial terms
> LLM hallucination detection factual verification FActScore atomic facts paper

- **`lite_highlights`**: HIT | terms=66.7% (missing: hallucination) | 864 ms | 2,941 tok | $0.0090
- **`auto_highlights`**: HIT | terms=66.7% (missing: hallucination) | 828 ms | 2,982 tok | $0.0120
- **`auto_text`**: HIT | terms=100.0% (missing: none) | 1040 ms | 61,984 tok | $0.0120

## Methodology & Honest Limitations

- **Pricing estimate:** Derived from published Exa rates (https://exa.ai/docs/admin/pricing, verified 2026-12-30); actual dashboard billing can differ.
- **Token proxy:** Token counts use `tiktoken` (`cl100k_base`) on concatenated returned content payloads; other LLM tokenizers will differ slightly.
- **Objective checks vs. semantic quality:** `domain_hit@K` and `term_coverage` measure authoritative domain presence and factual keyword overlap — they do not replace human review or an LLM relevance rubric.
- **Sample size & variance:** 20 curated queries, single run per mode. Latency (median / p95) reflects network conditions during this run; repeat runs are recommended before making strict SLA claims.
- **Failed queries:** Errors and empty results are never silently dropped from quality rates (`domain_hit_rate` and `avg_term_coverage` count errors as `0` when checks apply).
