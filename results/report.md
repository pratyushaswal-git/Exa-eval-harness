# Exa Eval Harness — Benchmark Report (`run_20261230_075406`)

> Generated deterministically from saved JSON. Zero fabricated metrics; all costs are estimates based on published Exa pricing unless explicitly labeled as API-reported.

## Run Metadata

| Field | Value |
|---|---|
| Run timestamp (UTC) | `2026-12-30T07:54:06.454284+00:00` |
| Queries file | `queries/eval_set.yaml` (20 queries) |
| Modes | `lite_highlights`, `auto_highlights`, `auto_text`, `answer` |
| Token baseline mode | `auto_text` |
| `exa-py` version | `2.31.0` |
| Python version | `3.10.5` |
| Tokenizer proxy | `cl100k_base` |
| Repeats per query | 1 |
| Cache hits / live calls | 60 cached / 20 live |
| Est. total spend (pricing as of 2026-12-30) | $0.7600 |
| Reported API Cost (sum of `cost_dollars.total`) | $0.4600 |

## Summary Comparison

| Mode | Domain Hit@K | Domain Prec@K | Term Coverage | Median ms | p95 ms | Avg Tokens | Tokens vs baseline | Est. $/1k | API-Reported $/1k | Failed | Empty |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `lite_highlights` | 90.0% | 40.0% | 98.3% | 882 | 1,122 | 2,834 | -92.0% | $9.00 | $4.00 | 0 | 0 |
| `auto_highlights` | 85.0% | 39.0% | 98.3% | 1,008 | 1,438 | 2,932 | -91.8% | $12.00 | $7.00 | 0 | 0 |
| `auto_text` | 85.0% | 37.0% | 100.0% | 1,070 | 1,788 | 35,544 | baseline | $12.00 | $7.00 | 0 | 0 |
| `answer` | 80.0% | 37.0% | 92.5% | 2,529 | 3,601 | 211 | -99.4% | $5.00 | $5.00 | 0 | 0 |

## Per-Category Breakdown

| Category | Mode | n | Domain Hit@K | Term Coverage | Median ms | Avg Tokens | Est. Spend | Failed |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| `company_research` | `lite_highlights` | 5 | 60.0% | 100.0% | 752 | 2,827 | $0.0450 | 0 |
| `company_research` | `auto_highlights` | 5 | 60.0% | 100.0% | 1,020 | 2,906 | $0.0600 | 0 |
| `company_research` | `auto_text` | 5 | 60.0% | 100.0% | 1,069 | 24,147 | $0.0600 | 0 |
| `company_research` | `answer` | 5 | 40.0% | 100.0% | 2,587 | 242 | $0.0250 | 0 |
| `dev_docs` | `lite_highlights` | 5 | 100.0% | 100.0% | 866 | 2,962 | $0.0450 | 0 |
| `dev_docs` | `auto_highlights` | 5 | 100.0% | 100.0% | 881 | 2,953 | $0.0600 | 0 |
| `dev_docs` | `auto_text` | 5 | 100.0% | 100.0% | 895 | 17,279 | $0.0600 | 0 |
| `dev_docs` | `answer` | 5 | 100.0% | 86.7% | 2,361 | 239 | $0.0250 | 0 |
| `recent_news` | `lite_highlights` | 5 | 100.0% | 100.0% | 932 | 2,562 | $0.0450 | 0 |
| `recent_news` | `auto_highlights` | 5 | 80.0% | 100.0% | 1,039 | 2,769 | $0.0600 | 0 |
| `recent_news` | `auto_text` | 5 | 80.0% | 100.0% | 1,182 | 15,089 | $0.0600 | 0 |
| `recent_news` | `answer` | 5 | 80.0% | 90.0% | 2,663 | 185 | $0.0250 | 0 |
| `tech_lookup` | `lite_highlights` | 5 | 100.0% | 93.3% | 988 | 2,985 | $0.0450 | 0 |
| `tech_lookup` | `auto_highlights` | 5 | 100.0% | 93.3% | 1,036 | 3,101 | $0.0600 | 0 |
| `tech_lookup` | `auto_text` | 5 | 100.0% | 100.0% | 1,040 | 85,663 | $0.0600 | 0 |
| `tech_lookup` | `answer` | 5 | 100.0% | 93.3% | 2,563 | 176 | $0.0250 | 0 |

## Disagreements, Misses & Partial Term Coverage

### `dev-supabase-rls-pgtap` (dev_docs) — partial terms
> Supabase Row Level Security RLS policies testing with pgTAP

- **`lite_highlights`**: HIT | terms=100.0% (missing: none) | 734 ms | 3,061 tok | $0.0090
- **`auto_highlights`**: HIT | terms=100.0% (missing: none) | 972 ms | 3,101 tok | $0.0120
- **`auto_text`**: HIT | terms=100.0% (missing: none) | 708 ms | 20,882 tok | $0.0120
- **`answer`**: HIT | terms=66.7% (missing: policy) | 2478 ms | 314 tok | $0.0050

### `dev-postgres-hnsw-pgvector` (dev_docs) — partial terms
> pgvector HNSW index creation parameters m ef_construction PostgreSQL

- **`lite_highlights`**: HIT | terms=100.0% (missing: none) | 677 ms | 3,262 tok | $0.0090
- **`auto_highlights`**: HIT | terms=100.0% (missing: none) | 881 ms | 3,272 tok | $0.0120
- **`auto_text`**: HIT | terms=100.0% (missing: none) | 1071 ms | 23,801 tok | $0.0120
- **`answer`**: HIT | terms=66.7% (missing: pgvector) | 2097 ms | 219 tok | $0.0050

### `biz-european-launch-vehicles` (company_research) — domain miss
> European small launch vehicle startups Orbex Isar Aerospace Rocket Factory Augsburg

- **`lite_highlights`**: MISS | terms=100.0% (missing: none) | 793 ms | 2,633 tok | $0.0090
- **`auto_highlights`**: MISS | terms=100.0% (missing: none) | 997 ms | 2,624 tok | $0.0120
- **`auto_text`**: MISS | terms=100.0% (missing: none) | 1205 ms | 30,977 tok | $0.0120
- **`answer`**: MISS | terms=100.0% (missing: none) | 2425 ms | 255 tok | $0.0050

### `biz-agent-eval-frameworks` (company_research) — mode disagreement, domain miss
> LLM agent evaluation observability frameworks Braintrust LangSmith Arize Phoenix

- **`lite_highlights`**: HIT | terms=100.0% (missing: none) | 733 ms | 2,404 tok | $0.0090
- **`auto_highlights`**: HIT | terms=100.0% (missing: none) | 1020 ms | 2,404 tok | $0.0120
- **`auto_text`**: HIT | terms=100.0% (missing: none) | 802 ms | 21,913 tok | $0.0120
- **`answer`**: MISS | terms=100.0% (missing: none) | 2625 ms | 224 tok | $0.0050

### `biz-serverless-postgres` (company_research) — domain miss
> serverless PostgreSQL branching pricing comparison Neon Supabase Turso

- **`lite_highlights`**: MISS | terms=100.0% (missing: none) | 752 ms | 3,125 tok | $0.0090
- **`auto_highlights`**: MISS | terms=100.0% (missing: none) | 1427 ms | 3,268 tok | $0.0120
- **`auto_text`**: MISS | terms=100.0% (missing: none) | 885 ms | 23,711 tok | $0.0120
- **`answer`**: MISS | terms=100.0% (missing: none) | 2496 ms | 192 tok | $0.0050

### `news-ai-agents-mcp` (recent_news) — mode disagreement, domain miss
> Model Context Protocol MCP enterprise adoption security updates

- **`lite_highlights`**: HIT | terms=100.0% (missing: none) | 894 ms | 2,516 tok | $0.0090
- **`auto_highlights`**: MISS | terms=100.0% (missing: none) | 1121 ms | 2,540 tok | $0.0120
- **`auto_text`**: MISS | terms=100.0% (missing: none) | 1182 ms | 14,395 tok | $0.0120
- **`answer`**: HIT | terms=100.0% (missing: none) | 4190 ms | 267 tok | $0.0050

### `news-eu-ai-act` (recent_news) — partial terms
> EU AI Act compliance enforcement GPAI rules 2026

- **`lite_highlights`**: HIT | terms=100.0% (missing: none) | 695 ms | 2,481 tok | $0.0090
- **`auto_highlights`**: HIT | terms=100.0% (missing: none) | 918 ms | 2,486 tok | $0.0120
- **`auto_text`**: HIT | terms=100.0% (missing: none) | 1024 ms | 13,791 tok | $0.0120
- **`answer`**: HIT | terms=50.0% (missing: AI Act) | 3376 ms | 151 tok | $0.0050

### `news-open-weight-llms` (recent_news) — mode disagreement, domain miss
> open weight LLM release benchmark announcement 2026

- **`lite_highlights`**: HIT | terms=100.0% (missing: none) | 951 ms | 3,146 tok | $0.0090
- **`auto_highlights`**: HIT | terms=100.0% (missing: none) | 921 ms | 3,135 tok | $0.0120
- **`auto_text`**: HIT | terms=100.0% (missing: none) | 1474 ms | 35,260 tok | $0.0120
- **`answer`**: MISS | terms=100.0% (missing: none) | 1857 ms | 174 tok | $0.0050

### `tech-hallucination-verification` (tech_lookup) — partial terms
> LLM hallucination detection factual verification FActScore atomic facts paper

- **`lite_highlights`**: HIT | terms=66.7% (missing: hallucination) | 864 ms | 2,941 tok | $0.0090
- **`auto_highlights`**: HIT | terms=66.7% (missing: hallucination) | 828 ms | 2,982 tok | $0.0120
- **`auto_text`**: HIT | terms=100.0% (missing: none) | 1040 ms | 61,984 tok | $0.0120
- **`answer`**: HIT | terms=66.7% (missing: hallucination) | 2953 ms | 192 tok | $0.0050

## Methodology & Honest Limitations

- **Pricing estimate:** Derived from published Exa rates (https://exa.ai/docs/admin/pricing, verified 2026-12-30); actual dashboard billing can differ.
- **Token proxy:** Token counts use `tiktoken` (`cl100k_base`) on concatenated returned content payloads; other LLM tokenizers will differ slightly.
- **Objective checks vs. semantic quality:** `domain_hit@K` and `term_coverage` measure authoritative domain presence and factual keyword overlap — they do not replace human review or an LLM relevance rubric.
- **Sample size & variance:** 20 curated queries, single run per mode. Latency (min / median / p95 / max) reflects network conditions during this run; repeat runs are recommended before making strict SLA claims.
- **Failed queries:** Errors and empty results are never silently dropped from quality rates (`domain_hit_rate` and `avg_term_coverage` count errors as `0` when checks apply).
