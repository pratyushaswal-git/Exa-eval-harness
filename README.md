# Exa Eval Harness

[![CI](https://github.com/pratyushaswal-git/Exa-eval-harness/actions/workflows/ci.yml/badge.svg)](https://github.com/pratyushaswal-git/Exa-eval-harness/actions/workflows/ci.yml)
[![Live Report](https://img.shields.io/badge/Live%20Report-4--Mode%20Benchmark-059669)](https://pratyushaswal-git.github.io/Exa-eval-harness/)
[![Latency Variance](https://img.shields.io/badge/Live%20Report-3x%20Latency%20Variance-3b5bdb)](https://pratyushaswal-git.github.io/Exa-eval-harness/variance.html)

**In plain English:** This tool tests different ways of searching the web with the [Exa API](https://exa.ai) so developers can see which option gives the best answers, loads fastest, uses the fewest AI context tokens, and costs the least. It runs the same 20 real-world questions across each mode, saves the raw results, and turns them into clickable web reports — no guesswork and no made-up numbers.

- **Interactive 4-Mode Report (incl. `/answer`):** [pratyushaswal-git.github.io/Exa-eval-harness](https://pratyushaswal-git.github.io/Exa-eval-harness/)
- **Interactive 3× Latency Variance Report:** [pratyushaswal-git.github.io/Exa-eval-harness/variance.html](https://pratyushaswal-git.github.io/Exa-eval-harness/variance.html)

Built as a reproducible Python CLI benchmark using the official `exa-py` SDK (`2.31.0`) to evaluate retrieval tradeoffs in AI agent and RAG pipelines (`lite` vs. `auto`, `highlights` vs. full `text`, and `/answer`).

> **Status:** Verified live runs complete — **0 errors, 0 empty results across 260 live API calls** (~**\$1.54** total API-reported spend, ~15% of the \$10/mo Starter credit). Every metric below comes directly from saved JSON artifacts in [`results/`](results/).

---

## Why This Exists

When teams adopt a web search API for AI agents or RAG, the real engineering questions are concrete:

1. **Where does `lite` match `auto` quality** (and where does `auto` earn its extra cost/latency)?
2. **How many context tokens do `highlights` save** vs. full extracted page `text` — and when is `/answer` worth the synthesis latency?
3. **What is the actual latency variance and cost per 1,000 requests** across developer docs, company research, recent news, and technical paper lookups?

This harness answers those questions reproducibly from immutable JSON artifacts (`results/run_<timestamp>.json`) with zero fabricated numbers, disk caching (`.cache/`), GitHub Actions CI (`pytest` + `--dry-run`, zero secrets), and zero-build single-file HTML reports (`docs/index.html` and `docs/variance.html`) ready for GitHub Pages or Vercel.

---

## 1. Four-Mode Benchmark (`run_20261230_075406` — incl. `/answer`)

20 curated queries (`num_results: 5`) × 4 modes = 80 calls (**60 cached from search run + 20 live `/answer`**), `exa-py==2.31.0`, `cl100k_base` tokenizer proxy:

| Mode | Domain Hit@5 | Domain Prec@5 | Term Coverage | Median ms | p95 ms | Avg Tokens | Tokens vs `auto_text` | Est. \$/1k | API-Reported \$/1k | Failed |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `lite_highlights` | 90.0% | 40.0% | 98.3% | 882 | 1,122 | 2,834 | **-92.0%** | \$9.00 | **\$4.00** | 0 |
| `auto_highlights` | 85.0% | 39.0% | 98.3% | 1,008 | 1,438 | 2,932 | **-91.8%** | \$12.00 | **\$7.00** | 0 |
| `auto_text` | 85.0% | 37.0% | 100.0% | 1,070 | 1,788 | 35,544 | baseline | \$12.00 | **\$7.00** | 0 |
| **`answer`** | **80.0%** | **37.0%** | **92.5%** | **2,529** | **3,601** | **211** | **-99.4%** | **\$5.00** | **\$5.00** | **0** |

- **Spend:** **\$0.4600 API-reported** for all 4 modes combined (`\$0.08` `lite_highlights` + `\$0.14` `auto_highlights` + `\$0.14` `auto_text` + `\$0.10` `answer`) vs. **\$0.7600 conservative estimate**.
- **Artifacts:** [`results/run_20261230_075406.json`](results/run_20261230_075406.json) · [`results/report.md`](results/report.md) · [`docs/index.html`](docs/index.html)

---

## 2. Three-Repeat Live Latency Variance (`run_20261230_075759`)

20 queries × 3 search modes × **3 live repeats** = **180 live calls** (`0` cached; cache automatically bypassed for genuine latency measurement — 60 live samples per mode):

| Mode | Domain Hit@5 | Term Coverage | Min ms | Median ms | p95 ms | Max ms | Avg Tokens | Tokens vs `auto_text` | API-Reported \$/1k | Failed |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `lite_highlights` | 90.0% | 98.3% | **501** | **763** | **1,002** | **1,292** | 2,840 | **-92.0%** | **\$4.00** | 0 |
| `auto_highlights` | 90.0% | 98.3% | 633 | 925 | 1,346 | 1,426 | 2,936 | **-91.8%** | **\$7.00** | 0 |
| `auto_text` | 90.0% | 100.0% | 697 | 1,082 | 1,544 | 1,918 | 35,649 | baseline | **\$7.00** | 0 |

- **Spend:** **\$1.0800 API-reported** (`60×\$0.004 + 60×\$0.007 + 60×\$0.007`) vs. **\$1.9800 conservative estimate**.
- **Artifacts:** [`results/run_20261230_075759.json`](results/run_20261230_075759.json) · [`results/report_variance.md`](results/report_variance.md) · [`docs/variance.html`](docs/variance.html)

---

## Key Findings (Audited From Real Outputs)

1. **`highlights` cut payload tokens by ~92% with near-identical recall.**
   - `lite_highlights` averaged **2,834–2,840 tokens** vs. **35,544–35,649 tokens** for `auto_text` (**-92.0%**).
   - On `tech_lookup`, `auto_text` averaged **85,663 tokens** and peaked at **207,807 tokens** on `tech-prompt-caching-kv` (vs. ~3k tokens with `highlights`).
   - The **only** `highlights` vs. `text` term miss was `tech-hallucination-verification` (`66.7%` vs. `100.0%`): all 3 modes returned the exact right FActScore papers (EMNLP Anthology, arXiv, NSF PAR, Meta AI), but `"hallucination"` appeared only in full `text`, not in the compact highlights.

2. **`lite_highlights` held a consistent latency and cost advantage across 60 live samples/mode.**
   - Median latency: **763 ms** (`lite_highlights`) vs. **925 ms** (`auto_highlights`) vs. **1,082 ms** (`auto_text`).
   - p95 latency: **1,002 ms** vs. **1,346 ms** vs. **1,544 ms**.
   - Repeat testing also caught a real non-determinism shift: `auto_highlights` and `auto_text` moved from **85.0%** (`run_20261230_074159`) to **90.0%** (`run_20261230_075759`), tying `lite_highlights`.

3. **`/answer` trades latency and literal term coverage for extreme token compression.**
   - Averages just **211 tokens (-99.4% vs. `auto_text`)** for **\$5.00/1k** (matching our estimate to the penny).
   - Runs **~2.9× slower** than `lite_highlights` (`2,529 ms` median / `3,601 ms` p95) due to the synthesis step.
   - `term_coverage` dipped to **92.5%** because concise prose omitted literal keywords (`"policy"`, `"pgvector"`, `"AI Act"`, `"hallucination"`) even when citing the exact right Supabase, `pgvector`, European Commission, and arXiv URLs.

4. **API-reported `/search` cost was 45% lower than our conservative published-rate estimate.**
   - Every `/search` call reported `cost_dollars.total` of **\$0.004** (`lite_*`) or **\$0.007** (`auto_*`), without adding a separate `\$0.001/page` contents charge. Every `/answer` call reported **\$0.005**, matching `src/pricing.py` exactly. Both columns are surfaced side by side in the reports.

5. **Manual audit of the original `domain_hit` misses revealed rubric gaps, not poor retrieval** *(original `eval_set.yaml` kept untouched for reproducibility)*:
   - **`biz-serverless-postgres`**: Exa returned `https://neon.com/faqs/...` as **#1 across modes** — our YAML still listed `neon.tech` (pre-migration domain).
   - **`biz-european-launch-vehicles`**: Returned `europeanspaceflight.com`, `arstechnica.com`, `newspaceeconomy.ca`, and `technologyreview.com` with `100%` term coverage, just outside our narrow vendor/ESA allowlist.
   - **`news-ai-agents-mcp`**: `lite_highlights` returned `blog.modelcontextprotocol.io` (hit), while `auto_*` returned `techcommunity.microsoft.com/blog/microsoft-security-blog/...` (authoritative, just not in our allowlist).

---

## Per-Category Summary (`run_20261230_075406`)

| Category | Mode | n | Domain Hit@5 | Term Coverage | Median ms | Avg Tokens | Failed |
|---|---|---:|---:|---:|---:|---:|---:|
| `company_research` | `lite_highlights` | 5 | 60.0% | 100.0% | 752 | 2,827 | 0 |
| `company_research` | `auto_highlights` | 5 | 60.0% | 100.0% | 1,020 | 2,906 | 0 |
| `company_research` | `auto_text` | 5 | 60.0% | 100.0% | 1,069 | 24,147 | 0 |
| `company_research` | `answer` | 5 | 40.0% | 100.0% | 2,587 | 242 | 0 |
| `dev_docs` | `lite_highlights` | 5 | 100.0% | 100.0% | 866 | 2,962 | 0 |
| `dev_docs` | `auto_highlights` | 5 | 100.0% | 100.0% | 881 | 2,953 | 0 |
| `dev_docs` | `auto_text` | 5 | 100.0% | 100.0% | 895 | 17,279 | 0 |
| `dev_docs` | `answer` | 5 | 100.0% | 86.7% | 2,361 | 239 | 0 |
| `recent_news` | `lite_highlights` | 5 | 100.0% | 100.0% | 932 | 2,562 | 0 |
| `recent_news` | `auto_highlights` | 5 | 80.0% | 100.0% | 1,039 | 2,769 | 0 |
| `recent_news` | `auto_text` | 5 | 80.0% | 100.0% | 1,182 | 15,089 | 0 |
| `recent_news` | `answer` | 5 | 80.0% | 90.0% | 2,663 | 185 | 0 |
| `tech_lookup` | `lite_highlights` | 5 | 100.0% | 93.3% | 988 | 2,985 | 0 |
| `tech_lookup` | `auto_highlights` | 5 | 100.0% | 93.3% | 1,036 | 3,101 | 0 |
| `tech_lookup` | `auto_text` | 5 | 100.0% | 100.0% | 1,040 | 85,663 | 0 |
| `tech_lookup` | `answer` | 5 | 100.0% | 93.3% | 2,563 | 176 | 0 |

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

# 3. Run offline unit tests & dry-run (zero API calls, same as GitHub Actions CI)
pytest -v
python -m src.cli run --dry-run

# 4. Smoke-test 2 queries (6 live calls)
python -m src.cli run --limit 2

# 5. Run full 4-mode suite (reuses .cache/ for previously run search calls)
python -m src.cli run --modes lite_highlights,auto_highlights,auto_text,answer

# 6. Run 3x live latency variance check (automatically bypasses cache)
python -m src.cli run --modes lite_highlights,auto_highlights,auto_text --repeats 3

# 7. Generate reports from saved JSON
python -m src.cli report --input results/run_<ts>.json --md results/report.md --html docs/index.html

# 8. Compare two saved runs
python -m src.cli compare --a results/run_a.json --b results/run_b.json
```

---

## Project Structure

```text
exa-eval-harness/
├── .github/workflows/ci.yml  # Zero-secret CI (pytest + --dry-run on push/PR)
├── queries/eval_set.yaml     # 20 curated queries across 4 categories
├── src/
│   ├── cli.py                # argparse entry point (run, report, compare)
│   ├── models.py             # Pydantic v2 schemas (incl. repeats & reported cost)
│   ├── pricing.py            # Dated Exa pricing table & cost estimator
│   ├── runner.py             # exa-py wrapper, SHA-256 disk cache, QPS limit, retries, --repeats
│   ├── scoring.py            # Deterministic scoring, min/med/p95/max & aggregations
│   └── reporter.py           # Markdown, compare diff & standalone HTML generator
├── tests/                    # Offline mocked pytest suite (19 tests)
├── results/                  # Immutable JSON run artifacts & generated Markdown reports
├── docs/                     # Standalone index.html & variance.html (GitHub Pages / Vercel)
└── .cache/                   # Gitignored raw API response cache
```

---

## Honest Limitations

- **Small sample size:** 20 curated queries provide directional engineering evidence, not an exhaustive benchmark.
- **Network sensitivity:** Latency reflects client-to-API conditions during the run window; repeat runs reduce noise but do not establish a formal SLA.
- **Tokenizer proxy:** `cl100k_base` counts differ slightly from other LLM tokenizers.
- **Deterministic checks:** Domain hit rate and keyword coverage catch regressions objectively, but can lag domain migrations (`neon.tech` → `neon.com`) and penalize concise `/answer` prose that omits literal terms while citing the right sources.
- **Pricing estimates vs. reported billing:** Published rates may change over time; compare conservative estimates against `cost_dollars.total` and your Exa dashboard billing.
