from __future__ import annotations

from collections import Counter
from math import ceil
from statistics import mean
from threading import Lock

REQUEST_LATENCIES: list[int] = []
REQUEST_COSTS: list[float] = []
REQUEST_TOKENS_IN: list[int] = []
REQUEST_TOKENS_OUT: list[int] = []
ERRORS: Counter[str] = Counter()
TRAFFIC: int = 0
QUALITY_SCORES: list[float] = []
_METRICS_LOCK = Lock()


def record_request(latency_ms: int, cost_usd: float, tokens_in: int, tokens_out: int, quality_score: float) -> None:
    global TRAFFIC
    with _METRICS_LOCK:
        TRAFFIC += 1
        REQUEST_LATENCIES.append(latency_ms)
        REQUEST_COSTS.append(cost_usd)
        REQUEST_TOKENS_IN.append(tokens_in)
        REQUEST_TOKENS_OUT.append(tokens_out)
        QUALITY_SCORES.append(quality_score)



def record_error(error_type: str) -> None:
    global TRAFFIC
    with _METRICS_LOCK:
        # A failed request is still traffic and must be part of the error-rate
        # denominator exposed by the metrics endpoint.
        TRAFFIC += 1
        ERRORS[error_type] += 1



def percentile(values: list[int], p: int) -> float:
    if not values:
        return 0.0
    items = sorted(values)
    # Nearest-rank percentile. Clamp p so the helper remains safe for callers
    # that pass a boundary value outside the usual 0..100 range.
    rank = ceil((max(0, min(100, p)) / 100) * len(items))
    idx = max(0, min(len(items) - 1, rank - 1))
    return float(items[idx])



def snapshot() -> dict:
    with _METRICS_LOCK:
        error_count = sum(ERRORS.values())
        error_rate_pct = (error_count / TRAFFIC * 100) if TRAFFIC else 0.0
        return {
            "traffic": TRAFFIC,
            "latency_p50": percentile(REQUEST_LATENCIES, 50),
            "latency_p95": percentile(REQUEST_LATENCIES, 95),
            "latency_p99": percentile(REQUEST_LATENCIES, 99),
            "avg_cost_usd": round(mean(REQUEST_COSTS), 4) if REQUEST_COSTS else 0.0,
            "total_cost_usd": round(sum(REQUEST_COSTS), 4),
            "tokens_in_total": sum(REQUEST_TOKENS_IN),
            "tokens_out_total": sum(REQUEST_TOKENS_OUT),
            "error_count": error_count,
            "error_rate_pct": round(error_rate_pct, 4),
            "error_breakdown": dict(ERRORS),
            "quality_avg": round(mean(QUALITY_SCORES), 4) if QUALITY_SCORES else 0.0,
        }
