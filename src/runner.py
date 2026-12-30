"""Exa API runner with disk caching, conservative rate limiting, retries, and scoring."""

from __future__ import annotations

import hashlib
import importlib.metadata
import json
import os
import platform
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

import yaml

from src.models import QueryResult, QuerySpec, RunMetadata, RunSummary
from src.pricing import (
    DEFAULT_MODES,
    PRICING_AS_OF,
    ModeConfig,
    estimate_batch_cost,
    estimate_query_cost,
    get_mode_config,
)
from src.scoring import (
    compute_category_summaries,
    compute_mode_summaries,
    score_domains,
    score_terms,
)

DEFAULT_CACHE_DIR = Path(".cache")
DEFAULT_RESULTS_DIR = Path("results")
DEFAULT_TOKENIZER = "cl100k_base"
MAX_SNIPPET_CHARS = 280
MAX_SNIPPETS_PER_QUERY = 3

TokenCounter = Callable[[str], int]

_cached_encoder: Any = None


def get_exa_py_version() -> str:
    """Return installed exa-py package version."""
    try:
        return importlib.metadata.version("exa-py")
    except importlib.metadata.PackageNotFoundError:
        return "not-installed"


def default_token_counter(text: str) -> int:
    """Count tokens using tiktoken cl100k_base (cached encoder)."""
    global _cached_encoder
    if not text:
        return 0
    if _cached_encoder is None:
        import tiktoken

        _cached_encoder = tiktoken.get_encoding(DEFAULT_TOKENIZER)
    return len(_cached_encoder.encode(text))


def load_queries(path: str | Path, limit: int | None = None) -> list[QuerySpec]:
    """Load and validate QuerySpec entries from a YAML file."""
    yaml_path = Path(path)
    if not yaml_path.exists():
        raise FileNotFoundError(f"Queries file not found: {yaml_path}")

    raw = yaml.safe_load(yaml_path.read_text(encoding="utf-8"))
    if not isinstance(raw, list) or not raw:
        raise ValueError(f"Expected non-empty YAML list of queries in {yaml_path}")

    queries: list[QuerySpec] = []
    seen_ids: set[str] = set()
    for idx, entry in enumerate(raw):
        spec = QuerySpec.model_validate(entry)
        if spec.id in seen_ids:
            raise ValueError(f"Duplicate query id '{spec.id}' at index {idx}")
        seen_ids.add(spec.id)
        queries.append(spec)

    if limit is not None:
        if limit < 1:
            raise ValueError("--limit must be >= 1")
        queries = queries[:limit]
    return queries


def parse_modes(modes_str: str | None) -> list[str]:
    """Parse comma-separated mode IDs and validate each against MODE_REGISTRY."""
    if not modes_str:
        return list(DEFAULT_MODES)
    modes = [m.strip() for m in modes_str.split(",") if m.strip()]
    if not modes:
        raise ValueError("At least one mode must be specified")
    seen: set[str] = set()
    unique: list[str] = []
    for mode in modes:
        get_mode_config(mode)
        if mode not in seen:
            seen.add(mode)
            unique.append(mode)
    return unique


def build_request_params(query: QuerySpec, cfg: ModeConfig) -> dict[str, Any]:
    """Build exact keyword arguments for exa-py 2.31.x Exa.search / Exa.answer."""
    if cfg.endpoint == "answer":
        return {
            "query": query.query,
            "text": False,
        }

    contents: dict[str, Any] = {}
    for ctype in cfg.content_types:
        contents[ctype] = True

    params: dict[str, Any] = {
        "query": query.query,
        "type": cfg.search_type,
        "num_results": query.num_results,
        "contents": contents,
    }
    if query.include_domains:
        params["include_domains"] = sorted(query.include_domains)
    if query.category_filter:
        params["category"] = query.category_filter
    if query.start_published_date:
        params["start_published_date"] = query.start_published_date
    return params


def make_cache_key(mode_id: str, params: dict[str, Any], sdk_version: str) -> str:
    """Compute deterministic SHA-256 cache key for (mode_id, params, sdk_version)."""
    payload = {
        "mode_id": mode_id,
        "params": params,
        "sdk_version": sdk_version,
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _cache_path(cache_dir: Path, key: str) -> Path:
    return cache_dir / f"{key}.json"


def read_cache(cache_dir: Path, key: str) -> dict[str, Any] | None:
    """Load cached raw API payload dict if present and readable."""
    path = _cache_path(cache_dir, key)
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            return data
    except (OSError, json.JSONDecodeError):
        return None
    return None


def write_cache(cache_dir: Path, key: str, payload: dict[str, Any]) -> None:
    """Persist raw API payload dict to .cache/<sha256>.json."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    path = _cache_path(cache_dir, key)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")


def _extract_attr(obj: Any, name: str, default: Any = None) -> Any:
    if isinstance(obj, dict):
        return obj.get(name, default)
    return getattr(obj, name, default)


def _extract_cost_total(resp: Any) -> float | None:
    cost_obj = _extract_attr(resp, "cost_dollars")
    if cost_obj is None:
        return None
    total = _extract_attr(cost_obj, "total")
    if isinstance(total, (int, float)):
        return round(float(total), 8)
    return None


def serialize_response(resp: Any, cfg: ModeConfig) -> dict[str, Any]:
    """Normalize exa-py SearchResponse / AnswerResponse into a JSON-serializable dict."""
    reported_cost = _extract_cost_total(resp)

    if cfg.endpoint == "answer":
        raw_answer = _extract_attr(resp, "answer", "")
        if isinstance(raw_answer, (dict, list)):
            answer_str = json.dumps(raw_answer, ensure_ascii=False)
        else:
            answer_str = str(raw_answer or "")

        citations_raw = _extract_attr(resp, "citations", []) or []
        citations: list[dict[str, Any]] = []
        for c in citations_raw:
            citations.append(
                {
                    "url": str(_extract_attr(c, "url", "") or ""),
                    "title": _extract_attr(c, "title"),
                    "published_date": _extract_attr(c, "published_date"),
                    "text": _extract_attr(c, "text"),
                }
            )
        return {
            "endpoint": "answer",
            "answer": answer_str,
            "citations": citations,
            "reported_cost_usd": reported_cost,
        }

    results_raw = _extract_attr(resp, "results", []) or []
    serialized_results: list[dict[str, Any]] = []
    for item in results_raw:
        highlights = _extract_attr(item, "highlights")
        if highlights is not None:
            highlights = [str(h) for h in highlights if h is not None]
        serialized_results.append(
            {
                "url": str(_extract_attr(item, "url", "") or ""),
                "title": _extract_attr(item, "title"),
                "published_date": _extract_attr(item, "published_date"),
                "text": _extract_attr(item, "text"),
                "highlights": highlights,
            }
        )

    search_time = _extract_attr(resp, "search_time")
    return {
        "endpoint": "search",
        "results": serialized_results,
        "resolved_search_type": _extract_attr(resp, "resolved_search_type"),
        "server_search_time_ms": float(search_time) if isinstance(search_time, (int, float)) else None,
        "reported_cost_usd": reported_cost,
    }


def _truncate_snippet(text: str, limit: int = MAX_SNIPPET_CHARS) -> str:
    cleaned = " ".join(text.split())
    if len(cleaned) <= limit:
        return cleaned
    return cleaned[: limit - 1].rstrip() + "…"


def _extract_content_text_and_snippets(
    payload: dict[str, Any],
    cfg: ModeConfig,
) -> tuple[str, list[str]]:
    """Extract concatenated content payload (for tokens & term checks) and short previews."""
    if cfg.endpoint == "answer":
        answer = str(payload.get("answer") or "")
        snippets = [_truncate_snippet(answer)] if answer else []
        return answer, snippets

    chunks: list[str] = []
    snippets: list[str] = []
    for item in payload.get("results", []):
        item_parts: list[str] = []
        if "highlights" in cfg.content_types and item.get("highlights"):
            item_parts.extend(str(h) for h in item["highlights"] if h)
        if "text" in cfg.content_types and item.get("text"):
            item_parts.append(str(item["text"]))
        # Fallback if a mock/response supplied only the other field
        if not item_parts:
            if item.get("highlights"):
                item_parts.extend(str(h) for h in item["highlights"] if h)
            elif item.get("text"):
                item_parts.append(str(item["text"]))

        joined_item = "\n".join(item_parts).strip()
        if joined_item:
            chunks.append(joined_item)
            if len(snippets) < MAX_SNIPPETS_PER_QUERY:
                snippets.append(_truncate_snippet(joined_item))

    return "\n\n".join(chunks), snippets


def _is_retryable_error(exc: Exception) -> bool:
    """Detect transient 429/5xx/timeout/connection failures for bounded backoff."""
    msg = str(exc).lower()
    if any(token in msg for token in ("429", "rate limit", "timeout", "timed out", "502", "503", "504", "500")):
        return True
    status_code = getattr(exc, "status_code", None)
    if status_code is None and hasattr(exc, "response"):
        status_code = getattr(exc.response, "status_code", None)
    if isinstance(status_code, int) and (status_code == 429 or 500 <= status_code < 600):
        return True
    return False


def _score_payload(
    query: QuerySpec,
    mode_id: str,
    cfg: ModeConfig,
    payload: dict[str, Any],
    latency_ms: float,
    from_cache: bool,
    token_counter: TokenCounter,
) -> QueryResult:
    if cfg.endpoint == "answer":
        items = payload.get("citations", [])
        urls = [str(i.get("url") or "") for i in items if i.get("url")]
        titles = [str(i.get("title") or "") for i in items if i.get("url")]
        pub_dates = [i.get("published_date") for i in items if i.get("url")]
        content_text, snippets = _extract_content_text_and_snippets(payload, cfg)
        answer_text = str(payload.get("answer") or "")
        is_empty = not answer_text.strip()
        cost_bd = estimate_query_cost(mode_id, num_results=query.num_results, returned_pages=len(urls))
    else:
        items = payload.get("results", [])
        urls = [str(i.get("url") or "") for i in items if i.get("url")]
        titles = [str(i.get("title") or "") for i in items if i.get("url")]
        pub_dates = [i.get("published_date") for i in items if i.get("url")]
        content_text, snippets = _extract_content_text_and_snippets(payload, cfg)
        answer_text = None
        is_empty = len(urls) == 0
        cost_bd = estimate_query_cost(mode_id, num_results=query.num_results, returned_pages=len(urls))

    payload_tokens = token_counter(content_text)
    k = query.num_results
    domain_hit, domain_precision, matched_domains = score_domains(urls, query.expected_domains, k=k)
    term_coverage, missing_terms = score_terms(content_text, query.must_contain_terms)

    return QueryResult(
        query_id=query.id,
        category=query.category,
        query=query.query,
        mode=mode_id,
        latency_ms=round(latency_ms, 2),
        error=None,
        result_count=len(urls),
        urls=urls,
        titles=titles,
        published_dates=pub_dates,
        snippet_preview=snippets,
        answer_text=answer_text,
        payload_tokens=payload_tokens,
        domain_hit=domain_hit,
        domain_precision=domain_precision,
        matched_domains=matched_domains,
        term_coverage=term_coverage,
        missing_terms=missing_terms,
        est_cost_usd=cost_bd.total_usd,
        reported_cost_usd=payload.get("reported_cost_usd"),
        resolved_search_type=payload.get("resolved_search_type"),
        server_search_time_ms=payload.get("server_search_time_ms"),
        cost_breakdown=cost_bd,
        from_cache=from_cache,
        is_empty=is_empty,
    )


def _error_result(
    query: QuerySpec,
    mode_id: str,
    error_message: str,
    latency_ms: float,
) -> QueryResult:
    """Build a scored failure result so failed queries stay visible in aggregates."""
    return QueryResult(
        query_id=query.id,
        category=query.category,
        query=query.query,
        mode=mode_id,
        latency_ms=round(latency_ms, 2),
        error=error_message,
        result_count=0,
        urls=[],
        titles=[],
        published_dates=[],
        snippet_preview=[],
        payload_tokens=0,
        domain_hit=False if query.expected_domains else None,
        domain_precision=0.0 if query.expected_domains else None,
        matched_domains=[],
        term_coverage=0.0 if query.must_contain_terms else None,
        missing_terms=list(query.must_contain_terms),
        est_cost_usd=0.0,
        from_cache=False,
        is_empty=True,
    )


def build_dry_run_report(
    queries: list[QuerySpec],
    modes: list[str],
    cache_dir: Path = DEFAULT_CACHE_DIR,
    use_cache: bool = True,
    sdk_version: str | None = None,
    repeats: int = 1,
) -> dict[str, Any]:
    """Compute request count, cache-hit forecast, and estimated USD cost without API calls."""
    if repeats < 1:
        raise ValueError("--repeats must be >= 1")
    ver = sdk_version or get_exa_py_version()
    num_results_list = [q.num_results for q in queries]
    costs = estimate_batch_cost(modes, num_results_list)
    effective_cache = use_cache and repeats == 1

    cached_count = 0
    uncached_count = 0
    for mode_id in modes:
        cfg = get_mode_config(mode_id)
        for q in queries:
            params = build_request_params(q, cfg)
            key = make_cache_key(mode_id, params, ver)
            if effective_cache and _cache_path(cache_dir, key).exists():
                cached_count += 1
            else:
                uncached_count += repeats

    categories: dict[str, int] = {}
    for q in queries:
        categories[q.category] = categories.get(q.category, 0) + 1

    per_mode_scaled = {m: round(costs[m] * repeats, 6) for m in modes}
    total_est = round(costs["_total"] * repeats, 6)
    return {
        "query_count": len(queries),
        "categories": categories,
        "modes": modes,
        "repeats": repeats,
        "total_requests": len(queries) * len(modes) * repeats,
        "cached_requests": cached_count,
        "uncached_requests": uncached_count,
        "per_mode_est_usd": per_mode_scaled,
        "total_est_usd": total_est,
        "pct_of_starter_monthly_credit": round((total_est / 10.0) * 100.0, 2),
        "pricing_as_of": PRICING_AS_OF,
        "exa_py_version": ver,
    }


def create_exa_client(api_key: str | None = None) -> Any:
    """Instantiate official Exa SDK client using EXA_API_KEY."""
    resolved_key = api_key or os.environ.get("EXA_API_KEY")
    if not resolved_key or resolved_key == "your_exa_api_key_here":
        raise RuntimeError(
            "EXA_API_KEY is missing or still set to the placeholder value. "
            "Copy .env.example to .env and add your key from https://dashboard.exa.ai."
        )
    from exa_py import Exa

    return Exa(api_key=resolved_key)


def _call_with_retries(
    client: Any,
    cfg: ModeConfig,
    params: dict[str, Any],
    max_retries: int = 2,
    base_backoff_sec: float = 1.0,
    sleep_fn: Callable[[float], None] = time.sleep,
) -> tuple[dict[str, Any], float]:
    """Execute one Exa SDK call with bounded exponential backoff on transient errors."""
    last_exc: Exception | None = None
    start = time.perf_counter()
    for attempt in range(max_retries + 1):
        try:
            call_start = time.perf_counter()
            if cfg.endpoint == "answer":
                resp = client.answer(**params)
            else:
                resp = client.search(**params)
            latency_ms = (time.perf_counter() - call_start) * 1000.0
            return serialize_response(resp, cfg), latency_ms
        except Exception as exc:
            last_exc = exc
            if attempt < max_retries and _is_retryable_error(exc):
                sleep_fn(base_backoff_sec * (2**attempt))
                continue
            break
    elapsed_ms = (time.perf_counter() - start) * 1000.0
    assert last_exc is not None
    raise _RetryExhaustedError(str(last_exc), elapsed_ms) from last_exc


class _RetryExhaustedError(RuntimeError):
    def __init__(self, message: str, elapsed_ms: float) -> None:
        super().__init__(message)
        self.elapsed_ms = elapsed_ms


def execute_suite(
    queries: list[QuerySpec],
    modes: list[str],
    queries_file: str,
    client: Any,
    *,
    cache_dir: Path = DEFAULT_CACHE_DIR,
    use_cache: bool = True,
    qps_limit: float = 1.0,
    max_retries: int = 2,
    base_backoff_sec: float = 1.0,
    baseline_mode: str | None = "auto_text",
    repeats: int = 1,
    sdk_version: str | None = None,
    token_counter: TokenCounter | None = None,
    sleep_fn: Callable[[float], None] = time.sleep,
    clock_fn: Callable[[], float] = time.monotonic,
    progress_fn: Callable[[str], None] | None = None,
) -> RunSummary:
    """Execute all (query, mode) combinations and return a complete RunSummary.

    When repeats > 1, cache is bypassed so every repeat measures live API latency
    variance; latency_samples_ms stores all succeeded samples per query while
    per-query est_cost_usd remains the single-call rate (total_est_cost_usd on
    metadata reflects all executed calls).
    """
    if repeats < 1:
        raise ValueError("repeats must be >= 1")
    ver = sdk_version or get_exa_py_version()
    counter = token_counter or default_token_counter
    min_interval = (1.0 / qps_limit) if qps_limit and qps_limit > 0 else 0.0
    last_live_call_at: float | None = None
    effective_cache = use_cache and repeats == 1

    effective_baseline = baseline_mode if baseline_mode in modes else None
    results: list[QueryResult] = []
    cache_hits = 0
    live_calls = 0
    total_run_est_cost = 0.0

    for mode_id in modes:
        cfg = get_mode_config(mode_id)
        for idx, query in enumerate(queries, start=1):
            params = build_request_params(query, cfg)
            key = make_cache_key(mode_id, params, ver)

            if effective_cache:
                cached = read_cache(cache_dir, key)
                if cached is not None:
                    cache_hits += 1
                    cached_latency = float(cached.get("_latency_ms", 0.0))
                    qr = _score_payload(
                        query=query,
                        mode_id=mode_id,
                        cfg=cfg,
                        payload=cached["response"],
                        latency_ms=cached_latency,
                        from_cache=True,
                        token_counter=counter,
                    )
                    qr.latency_samples_ms = [round(cached_latency, 2)]
                    results.append(qr)
                    total_run_est_cost += qr.est_cost_usd
                    if progress_fn:
                        progress_fn(
                            f"[{mode_id} {idx}/{len(queries)}] {query.id}: CACHE hit "
                            f"(hit={qr.domain_hit}, terms={qr.term_coverage}, tok={qr.payload_tokens})"
                        )
                    continue

            samples_ms: list[float] = []
            scored_ok: QueryResult | None = None
            last_error: tuple[str, float] | None = None

            for rep in range(1, repeats + 1):
                if min_interval > 0 and last_live_call_at is not None:
                    elapsed = clock_fn() - last_live_call_at
                    if elapsed < min_interval:
                        sleep_fn(min_interval - elapsed)

                last_live_call_at = clock_fn()
                live_calls += 1
                try:
                    payload, latency_ms = _call_with_retries(
                        client=client,
                        cfg=cfg,
                        params=params,
                        max_retries=max_retries,
                        base_backoff_sec=base_backoff_sec,
                        sleep_fn=sleep_fn,
                    )
                    if use_cache and rep == 1:
                        write_cache(
                            cache_dir,
                            key,
                            {
                                "mode_id": mode_id,
                                "query_id": query.id,
                                "sdk_version": ver,
                                "cached_at_utc": datetime.now(timezone.utc).isoformat(),
                                "_latency_ms": round(latency_ms, 2),
                                "response": payload,
                            },
                        )
                    current = _score_payload(
                        query=query,
                        mode_id=mode_id,
                        cfg=cfg,
                        payload=payload,
                        latency_ms=latency_ms,
                        from_cache=False,
                        token_counter=counter,
                    )
                    samples_ms.append(round(latency_ms, 2))
                    total_run_est_cost += current.est_cost_usd
                    if scored_ok is None:
                        scored_ok = current
                except _RetryExhaustedError as exc:
                    last_error = (
                        f"{type(exc.__cause__).__name__ if exc.__cause__ else 'Error'}: {exc}",
                        exc.elapsed_ms,
                    )

            if scored_ok is not None:
                from src.scoring import percentile as _pct

                scored_ok.latency_samples_ms = samples_ms
                med = _pct(samples_ms, 50)
                if med is not None:
                    scored_ok.latency_ms = med
                qr = scored_ok
            else:
                assert last_error is not None
                qr = _error_result(
                    query=query,
                    mode_id=mode_id,
                    error_message=last_error[0],
                    latency_ms=last_error[1],
                )

            results.append(qr)
            if progress_fn:
                if qr.error:
                    status = f"ERR ({qr.error})"
                elif repeats > 1:
                    status = (
                        f"min={min(samples_ms):.0f}ms med={qr.latency_ms:.0f}ms "
                        f"max={max(samples_ms):.0f}ms ({len(samples_ms)}/{repeats} ok) tok={qr.payload_tokens}"
                    )
                else:
                    status = f"{qr.latency_ms:.0f}ms tok={qr.payload_tokens}"
                progress_fn(f"[{mode_id} {idx}/{len(queries)}] {query.id}: {status}")

    now = datetime.now(timezone.utc)
    run_id = f"run_{now.strftime('%Y%m%d_%H%M%S')}"
    mode_summaries = compute_mode_summaries(results, modes, baseline_mode=effective_baseline)
    category_summaries = compute_category_summaries(results, modes)
    total_cost = round(total_run_est_cost, 6)

    metadata = RunMetadata(
        run_id=run_id,
        timestamp_utc=now.isoformat(),
        queries_file=queries_file,
        query_count=len(queries),
        modes=modes,
        baseline_mode=effective_baseline,
        exa_py_version=ver,
        python_version=platform.python_version(),
        tokenizer_encoding=DEFAULT_TOKENIZER,
        pricing_as_of=PRICING_AS_OF,
        qps_limit=qps_limit,
        repeats=repeats,
        cache_hits=cache_hits,
        live_calls=live_calls,
        total_est_cost_usd=total_cost,
    )
    return RunSummary(
        metadata=metadata,
        queries=queries,
        mode_summaries=mode_summaries,
        category_summaries=category_summaries,
        results=results,
    )


def save_run(summary: RunSummary, out_path: str | Path) -> Path:
    """Serialize RunSummary JSON to disk."""
    path = Path(out_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(summary.model_dump_json(indent=2), encoding="utf-8")
    return path


def load_run(path: str | Path) -> RunSummary:
    """Load and validate a saved RunSummary JSON artifact."""
    json_path = Path(path)
    if not json_path.exists():
        raise FileNotFoundError(f"Run JSON not found: {json_path}")
    return RunSummary.model_validate_json(json_path.read_text(encoding="utf-8"))
