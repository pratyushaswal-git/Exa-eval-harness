# Exa Eval Harness

A reproducible Python CLI benchmark — plus a clickable single-file HTML report — comparing Exa API search and content modes (`lite` vs. `auto`, `highlights` vs. full `text`, and optional `/answer`) on **deterministic quality, latency, token count, and cost**.

Built as a practical proof-of-work artifact for evaluating retrieval tradeoffs in agent and RAG pipelines using the official `exa-py` SDK (`2.31.0`).

> **Status:** Verified live run complete (`run_20261230_074159`, 20 queries × 3 modes = 60 calls, **0 errors, 0 empty results**). Every number below comes straight from [`results/run_20261230_074159.json`](results/run_20261230_074159.json).

---

## Why This Exists

When teams adopt a web search API for AI agents or RAG, the real engineering questions are concrete:

1. **Where does `lite` match `auto` quality** (and where does `auto` earn its extra cost/latency)?
2. **How many context tokens do `highlights` actually save** compared to full extracted page `text` — without dropping key factual terms?
3. **What does each mode actually cost at scale** (per 1,000 requests), and how reliable is it across docs, company research, recent news, and academic lookups?

This harness answers those questions reproducibly from saved JSON artifacts (`results/run_<timestamp>.json`) with zero fabricated numbers, full disk caching (`.cache/`), and a zero-build static HTML report (`docs/index.html`) ready for GitHub Pages or Vercel.

---

## Verified Benchmark Results (`run_20261230_074159`)

| Mode | Domain Hit@5 | Domain Prec@5 | Term Coverage | Median ms | p95 ms | Avg Tokens (`cl100k_base`) | Tokens vs `auto_text` | Est. $/1k | API-Reported $/1k | Failed |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `lite_highlights` | 90.0% | 40.0% | 98.3% | 882 | 1,122 | 2,834 | **-92.0%** | \$9.00 | **\$4.00** | 0 |
| `auto_highlights` | 85.0% | 39.0% | 98.3% | 1,008 | 1,438 | 2,932 | **-91.8%** | \$12.00 | **\$7.00** | 0 |
| `auto_text` | 85.0% | 37.0% | 100.0% | 1,070 | 1,788 | 35,544 | baseline | \$12.00 | **\$7.00** | 0 |

**Run Provenance:**
- **Run ID:** `run_20261230_074159` (`2026-12-30T07:41:59.302623+00:00`)
- **Environment:** `exa-py==2.31.0`, Python `3.10.5`, tokenizer `cl100k_base`
- **Workload:** 20 queries (`num_results: 5`) × 3 modes = 60 calls (6 cached from smoke test, 54 live)
- **Spend:** **\$0.3600 API-reported** (sum of `cost_dollars.total`: 3.6% of \$10/mo Starter credit) vs. **\$0.6600 conservative estimate**

**Artifacts:**
- Saved JSON: [`results/run_20261230_074159.json`](results/run_20261230_074159.json)
- Markdown report: [`results/report.md`](results/report.md)
- Interactive single-file HTML report: [`docs/index.html`](docs/index.html) *(zero build step — deployable via GitHub Pages `main / docs` or Vercel)*

---

## Key Findings (Audited From Real Outputs)

1. **`highlights` cut payload tokens by ~92% with near-identical recall.**
   - `lite_highlights` averaged **2,834 tokens** vs. **35,544 tokens** for `auto_text` (**-92.0%**); `auto_highlights` averaged **2,932 tokens** (**-91.8%**).
   - On `tech_lookup`, `auto_text` averaged **85,663 tokens** and peaked at **207,807 tokens** on `tech-prompt-caching-kv` (vs. 3,009–3,244 tokens with `highlights`).
   - The **only** `highlights` vs. `text` term miss was `tech-hallucination-verification` (`66.7%` vs. `100.0%`): all 3 modes returned the exact right FActScore papers (EMNLP Anthology, arXiv, NSF PAR, Meta AI), but the word `"hallucination"` only appeared in full `text` (`61,984` tokens), not inside the compact highlights (`~2.9k` tokens).

2. **`lite_highlights` matched or beat `auto` on latency, hit rate, and cost in this run.**
   - Median / p95 latency: **882 / 1,122 ms** (`lite_highlights`) vs. **1,008 / 1,438 ms** (`auto_highlights`) vs. **1,070 / 1,788 ms** (`auto_text`).
   - Note that this is a single 20-query run — repeat runs are needed before generalizing latency or ranking advantages broadly.

3. **API-reported cost was 45% lower than our conservative published-rate estimate (\$0.36 vs. \$0.66).**
   - Every response returned `cost_dollars.total`: **\$0.004/req** (`lite_highlights`, \$0.08 total), **\$0.007/req** (`auto_highlights`, \$0.14 total), and **\$0.007/req** (`auto_text`, \$0.14 total).
   - Our conservative estimator in [`src/pricing.py`](src/pricing.py) added a separate `\$0.001/page` contents charge on top of `/search`, which Exa did not bill separately in `cost_dollars.total` for these calls. Both columns are surfaced side by side in the reports for transparency.

4. **Manual audit of the 3 `domain_hit` misses revealed rubric gaps, not poor retrieval** *(original `eval_set.yaml` kept untouched so `run_20261230_074159` remains reproducible)*:
   - **`biz-serverless-postgres`**: Exa returned `https://neon.com/faqs/...` as **#1 in all 3 modes** — our YAML listed `neon.tech` instead of `neon.com` (domain migration).
   - **`biz-european-launch-vehicles`**: All 3 modes returned `europeanspaceflight.com`, `arstechnica.com`, `newspaceeconomy.ca`, and `technologyreview.com` with `100%` term coverage, just outside our narrow vendor/ESA allowlist.
   - **`news-ai-agents-mcp`**: The only mode disagreement — `lite_highlights` returned `blog.modelcontextprotocol.io` at #4 (hit), while `auto_*` returned `techcommunity.microsoft.com/blog/microsoft-security-blog/...` at #4 (still authoritative enterprise security coverage, just not listed in `expected_domains`).

---

## Per-Category Summary (`run_20261230_074159`)

| Category | Mode | n | Domain Hit@5 | Term Coverage | Median ms | Avg Tokens | Failed |
|---|---|---:|---:|---:|---:|---:|---:|
| `company_research` | `lite_highlights` | 5 | 60.0% | 100.0% | 752 | 2,827 | 0 |
| `company_research` | `auto_highlights` | 5 | 60.0% | 100.0% | 1,020 | 2,906 | 0 |
| `company_research` | `auto_text` | 5 | 60.0% | 100.0% | 1,069 | 24,147 | 0 |
| `dev_docs` | `lite_highlights` | 5 | 100.0% | 100.0% | 866 | 2,962 | 0 |
| `dev_docs` | `auto_highlights` | 5 | 100.0% | 100.0% | 881 | 2,953 | 0 |
| `dev_docs` | `auto_text` | 5 | 100.0% | 100.0% | 895 | 17,279 | 0 |
| `recent_news` | `lite_highlights` | 5 | 100.0% | 100.0% | 932 | 2,562 | 0 |
| `recent_news` | `auto_highlights` | 5 | 80.0% | 100.0% | 1,039 | 2,769 | 0 |
| `recent_news` | `auto_text` | 5 | 80.0% | 100.0% | 1,182 | 15,089 | 0 |
| `tech_lookup` | `lite_highlights` | 5 | 100.0% | 93.3% | 988 | 2,985 | 0 |
| `tech_lookup` | `auto_highlights` | 5 | 100.0% | 93.3% | 1,036 | 3,101 | 0 |
| `tech_lookup` | `auto_text` | 5 | 100.0% | 100.0% | 1,040 | 85,663 | 0 |

---

## Methodology

### Curated Query Suite (`queries/eval_set.yaml`)
20 real-world queries across 4 categories (5 each), `num_results: 5`:
- **`dev_docs`** — API and framework docs (Stripe webhooks, Supabase RLS/pgTAP, FastAPI async testing, Next.js service workers, pgvector HNSW)
- **`company_research`** — Vendor & ecosystem lookups (European launch vehicles, voice/TTS APIs, agent eval frameworks, serverless Postgres, code sandbox APIs)
- **`recent_news`** — Time-filtered news queries using `category_filter: news` and `start_published_date: "2026-01-01"`
- **`tech_lookup`** — Papers and retrieval benchmarks (FActScore, RAGAS/ALCE, hybrid BM25+dense/RRF, SimpleQA/BrowseComp, PagedAttention/KV caching)

### Modes Benchmarked
| Mode ID | `exa-py` Call | Parameters |
|---|---|---|
| `lite_highlights` | `Exa.search(...)` | `type="lite"`, `contents={"highlights": True}` |
| `auto_highlights` | `Exa.search(...)` | `type="auto"`, `contents={"highlights": True}` |
| `auto_text` | `Exa.search(...)` | `type="auto"`, `contents={"text": True}` |
| `lite_text` *(optional)* | `Exa.search(...)` | `type="lite"`, `contents={"text": True}` |
| `answer` *(optional)* | `Exa.answer(...)` | `text=False` |

### Objective Metrics (No LLM Judge Required)
- **`domain_hit@K`**: `1` if ≥1 URL in the top-K matches an authoritative `expected_domains` entry (exact host or subdomain); `0` otherwise.
- **`domain_precision@K`**: fraction of returned top-K URLs matching `expected_domains`.
- **`term_coverage`**: case-insensitive fraction of `must_contain_terms` appearing in concatenated returned highlights/text.
- **Latency (`ms`)**: wall-clock per request (median p50 and p95 per mode over succeeded calls).
- **Payload tokens**: `tiktoken` (`cl100k_base`) token count over concatenated returned content payload (tokenizer proxy).
- **Cost (USD)**: conservative estimate from published Exa rates in [`src/pricing.py`](src/pricing.py) (verified 2026-12-30) **plus** API-reported `cost_dollars.total`.
- **Error retention**: failed and empty calls are never silently dropped from quality rates (`domain_hit_rate` and `avg_term_coverage` count errors as `0` when checks apply).

---

## Quickstart & Reproduction

```bash
# 1. Setup environment
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# 2. Configure API key (never commit .env)
cp .env.example .env
# Edit .env and paste your EXA_API_KEY from https://dashboard.exa.ai

# 3. Run offline unit tests (no API calls)
pytest

# 4. Preview request count & estimated USD cost (no API calls)
python -m src.cli run --dry-run

# 5. Smoke-test on 2 queries first (6 live requests)
python -m src.cli run --limit 2

# 6. Run the full 20-query × 3-mode benchmark (cached locally in .cache/)
python -m src.cli run

# 7. Generate both Markdown and single-file interactive HTML reports
python -m src.cli report --input results/run_20261230_074159.json --md results/report.md --html docs/index.html

# 8. Compare two saved runs (e.g., before/after prompt or domain filter changes)
python -m src.cli compare --a results/run_a.json --b results/run_b.json
```

---

## Project Structure

```text
exa-eval-harness/
├── queries/eval_set.yaml   # 20 curated queries across 4 categories
├── src/
│   ├── cli.py              # argparse entry point (run, report, compare)
│   ├── models.py           # Pydantic v2 schemas for queries, results, summaries
│   ├── pricing.py          # Dated Exa pricing table & cost estimator
│   ├── runner.py           # exa-py wrapper, SHA-256 disk cache, QPS limit, retries
│   ├── scoring.py          # Deterministic domain/term scoring & aggregates
│   └── reporter.py         # Markdown, compare diff & standalone HTML generator
├── tests/                  # Offline mocked pytest suite (scoring, pricing, runner)
├── results/                # Saved JSON run artifacts & generated report.md
├── docs/                   # Generated standalone index.html (GitHub Pages / Vercel)
└── .cache/                 # Gitignored raw API response cache
```

---

## Honest Limitations

- **Small sample size:** 20 curated queries provide directional engineering evidence, not a statistically exhaustive benchmark.
- **Single-run latency:** Network jitter affects single-run p50/p95 latencies; repeat runs are needed before making strict latency claims.
- **Tokenizer proxy:** `cl100k_base` counts will differ slightly from other LLM tokenizers.
- **Deterministic checks:** Domain hit rate and keyword coverage catch retrieval regressions objectively (and can lag domain migrations like `neon.tech` → `neon.com`), so they do not replace human reading or a calibrated LLM relevance rubric.
- **Pricing estimates vs. reported billing:** Published rates may change over time; compare conservative estimates against `cost_dollars.total` and your Exa dashboard billing.
