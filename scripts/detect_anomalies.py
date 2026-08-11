"""Phát hiện anomaly tự động từ `data/logs.jsonl`.

Dashboard và alert rules là thứ con người phải ngồi nhìn. Script này làm phần ngược lại: đọc
log đã ghi, đối chiếu với `config/slo.yaml` và `PII_PATTERNS` của app, rồi tự nói ra cái gì
đang sai. Chạy được trong CI hoặc như một bước pre-submit.

Bốn nhóm anomaly, mỗi nhóm gắn với một SLI trong `config/slo.yaml`:

  1. PII leak      - bất kỳ trường nào trong log khớp PII_PATTERNS (ngưỡng cứng: 0)
  2. Latency       - P95 của `response_sent.latency_ms` vượt `latency_p95_ms.objective`
  3. Error rate    - tỷ lệ `request_failed` vượt `error_rate_pct.objective`
  4. Cost          - tổng `cost_usd` vượt `daily_cost_usd.objective`
  5. Quality       - trung bình `quality_score` tụt dưới `quality_score_avg.objective`

Ngoài ra cảnh báo các request lẻ vượt ngưỡng latency để trỏ thẳng vào correlation ID cần điều
tra — đó là điểm bắt đầu của luồng Metrics -> Traces -> Logs.

    python scripts/detect_anomalies.py
    python scripts/detect_anomalies.py --logs data/logs.jsonl --slo config/slo.yaml
    python scripts/detect_anomalies.py --json      # xuat JSON cho CI

Exit code 1 nếu có anomaly, 0 nếu sạch.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from app.cli import configure_utf8_stdio  # noqa: E402
from app.metrics import percentile  # noqa: E402
from app.pii import PII_PATTERNS  # noqa: E402


@dataclass
class Anomaly:
    sli: str
    severity: str
    detail: str
    evidence: list[str] = field(default_factory=list)


def load_events(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        raise FileNotFoundError(
            f"{path} chưa tồn tại. Chạy API rồi `python scripts/load_test.py` trước."
        )
    events = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            events.append(json.loads(line))
        except json.JSONDecodeError:
            # Một dòng hỏng không được làm chết cả lần quét; nó tự là một anomaly.
            events.append({"event": "__unparseable__", "_raw": line})
    return events


def load_objectives(path: Path) -> dict[str, float]:
    slo = yaml.safe_load(path.read_text(encoding="utf-8"))
    return {name: float(spec["objective"]) for name, spec in slo.get("slis", {}).items()}


def _walk_strings(value: Any, prefix: str = "") -> list[tuple[str, str]]:
    if isinstance(value, str):
        return [(prefix, value)]
    if isinstance(value, dict):
        found = []
        for key, item in value.items():
            found.extend(_walk_strings(item, f"{prefix}.{key}" if prefix else key))
        return found
    if isinstance(value, list):
        found = []
        for index, item in enumerate(value):
            found.extend(_walk_strings(item, f"{prefix}[{index}]"))
        return found
    return []


def summarize(events: list[dict[str, Any]], objectives: dict[str, float]) -> dict[str, Any]:
    """Giá trị SLI đo được, in ra kể cả khi không có anomaly.

    Một script chỉ nói `SẠCH` thì không cho biết mình vừa đo cái gì và cách ngưỡng bao xa.
    """
    responses = [e for e in events if e.get("event") == "response_sent"]
    failures = [e for e in events if e.get("event") == "request_failed"]
    total = len(responses) + len(failures)

    latencies = [int(e["latency_ms"]) for e in responses if isinstance(e.get("latency_ms"), int)]
    costs = [float(e["cost_usd"]) for e in responses if isinstance(e.get("cost_usd"), (int, float))]
    scores = [
        float(e["quality_score"])
        for e in responses
        if isinstance(e.get("quality_score"), (int, float))
    ]

    return {
        "requests": total,
        "latency_p95_ms": percentile(latencies, 95) if latencies else 0.0,
        "error_rate_pct": (len(failures) / total * 100) if total else 0.0,
        "daily_cost_usd": round(sum(costs), 4),
        "quality_score_avg": round(sum(scores) / len(scores), 4) if scores else 0.0,
        "objectives": objectives,
    }


def detect(events: list[dict[str, Any]], objectives: dict[str, float]) -> list[Anomaly]:
    anomalies: list[Anomaly] = []

    broken = [e for e in events if e.get("event") == "__unparseable__"]
    if broken:
        anomalies.append(
            Anomaly(
                sli="log_integrity",
                severity="warning",
                detail=f"{len(broken)} dòng log không parse được thành JSON",
                evidence=[e["_raw"][:120] for e in broken[:3]],
            )
        )

    # 1. PII - nguong cung 0, khong lay tu slo.yaml vi day khong phai thu duoc phep danh doi.
    leaks: list[str] = []
    for event in events:
        for path, text in _walk_strings(event):
            for name, pattern in PII_PATTERNS.items():
                if re.search(pattern, text):
                    leaks.append(f"{event.get('correlation_id', '?')} {path} -> {name}")
    if leaks:
        anomalies.append(
            Anomaly(
                sli="pii",
                severity="critical",
                detail=f"{len(leaks)} trường log chứa PII nguyên văn (ngưỡng cho phép: 0)",
                evidence=leaks[:5],
            )
        )

    responses = [e for e in events if e.get("event") == "response_sent"]
    failures = [e for e in events if e.get("event") == "request_failed"]
    total = len(responses) + len(failures)

    # 2. Latency P95
    latencies = [int(e["latency_ms"]) for e in responses if isinstance(e.get("latency_ms"), int)]
    threshold = objectives.get("latency_p95_ms")
    if latencies and threshold:
        p95 = percentile(latencies, 95)
        if p95 > threshold:
            slow = [
                f"{e.get('correlation_id')} {e['latency_ms']}ms feature={e.get('feature')}"
                for e in responses
                if isinstance(e.get("latency_ms"), int) and e["latency_ms"] > threshold
            ]
            anomalies.append(
                Anomaly(
                    sli="latency_p95_ms",
                    severity="critical",
                    detail=f"P95 = {p95:.0f} ms, vượt SLO {threshold:.0f} ms",
                    evidence=slow[:5],
                )
            )

    # 3. Error rate
    error_threshold = objectives.get("error_rate_pct")
    if total and error_threshold is not None:
        rate = len(failures) / total * 100
        if rate > error_threshold:
            anomalies.append(
                Anomaly(
                    sli="error_rate_pct",
                    severity="critical",
                    detail=f"Error rate = {rate:.2f}%, vượt SLO {error_threshold:.2f}%",
                    evidence=[
                        f"{e.get('correlation_id')} {e.get('error_type')}" for e in failures[:5]
                    ],
                )
            )

    # 4. Cost
    cost_threshold = objectives.get("daily_cost_usd")
    costs = [float(e["cost_usd"]) for e in responses if isinstance(e.get("cost_usd"), (int, float))]
    if costs and cost_threshold:
        total_cost = sum(costs)
        if total_cost > cost_threshold:
            top = sorted(responses, key=lambda e: e.get("cost_usd") or 0, reverse=True)[:5]
            anomalies.append(
                Anomaly(
                    sli="daily_cost_usd",
                    severity="warning",
                    detail=f"Tổng cost = {total_cost:.4f} USD, vượt SLO {cost_threshold} USD",
                    evidence=[
                        f"{e.get('correlation_id')} {e.get('cost_usd')} USD "
                        f"tokens_out={e.get('tokens_out')}"
                        for e in top
                    ],
                )
            )

    # 5. Quality proxy
    quality_threshold = objectives.get("quality_score_avg")
    scores = [
        float(e["quality_score"])
        for e in responses
        if isinstance(e.get("quality_score"), (int, float))
    ]
    if scores and quality_threshold:
        avg = sum(scores) / len(scores)
        if avg < quality_threshold:
            worst = sorted(responses, key=lambda e: e.get("quality_score") or 0)[:5]
            anomalies.append(
                Anomaly(
                    sli="quality_score_avg",
                    severity="warning",
                    detail=f"Quality trung bình = {avg:.4f}, dưới SLO {quality_threshold}",
                    evidence=[
                        f"{e.get('correlation_id')} score={e.get('quality_score')}" for e in worst
                    ],
                )
            )

    return anomalies


def main() -> int:
    configure_utf8_stdio()
    parser = argparse.ArgumentParser()
    parser.add_argument("--logs", default="data/logs.jsonl")
    parser.add_argument("--slo", default="config/slo.yaml")
    parser.add_argument("--json", action="store_true", help="Xuất JSON thay vì bảng chữ")
    args = parser.parse_args()

    events = load_events(Path(args.logs))
    objectives = load_objectives(Path(args.slo))
    anomalies = detect(events, objectives)
    summary = summarize(events, objectives)

    if args.json:
        print(
            json.dumps(
                {
                    "records": len(events),
                    "summary": summary,
                    "anomalies": [
                        {
                            "sli": a.sli,
                            "severity": a.severity,
                            "detail": a.detail,
                            "evidence": a.evidence,
                        }
                        for a in anomalies
                    ],
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 1 if anomalies else 0

    print(f"Đã đọc {len(events)} log records từ {args.logs} ({summary['requests']} request)")
    print(f"Đối chiếu với SLO trong {args.slo}:")
    print(f"  {'SLI':20s} {'đo được':>12s}   {'SLO':>10s}")
    for name, measured in (
        ("latency_p95_ms", summary["latency_p95_ms"]),
        ("error_rate_pct", summary["error_rate_pct"]),
        ("daily_cost_usd", summary["daily_cost_usd"]),
        ("quality_score_avg", summary["quality_score_avg"]),
    ):
        print(f"  {name:20s} {measured:>12.4f}   {objectives.get(name, 0):>10.4f}")
    print()

    if not anomalies:
        print("SẠCH: không phát hiện anomaly nào.")
        return 0

    print(f"PHÁT HIỆN {len(anomalies)} anomaly:")
    for anomaly in anomalies:
        print(f"\n  [{anomaly.severity.upper()}] {anomaly.sli}")
        print(f"    {anomaly.detail}")
        for line in anomaly.evidence:
            print(f"      - {line}")

    print(
        "\nBước tiếp theo: lấy correlation ID ở trên, mở trace tương ứng trên Langfuse để xem "
        "span nào chậm, rồi đối chiếu lại log cùng correlation ID. Runbook: docs/alerts.md"
    )
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
