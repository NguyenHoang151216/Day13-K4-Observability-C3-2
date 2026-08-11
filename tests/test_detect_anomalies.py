from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts.detect_anomalies import detect, load_events, load_objectives

OBJECTIVES = {
    "latency_p95_ms": 3000.0,
    "error_rate_pct": 2.0,
    "daily_cost_usd": 2.5,
    "quality_score_avg": 0.75,
}


def response(**overrides) -> dict:
    event = {
        "event": "response_sent",
        "correlation_id": "req-00000001",
        "latency_ms": 150,
        "cost_usd": 0.002,
        "quality_score": 0.9,
        "feature": "qa",
        "payload": {"answer_preview": "Starter answer."},
    }
    event.update(overrides)
    return event


def test_clean_logs_produce_no_anomalies() -> None:
    assert detect([response() for _ in range(10)], OBJECTIVES) == []


def test_latency_breach_reports_the_offending_correlation_ids() -> None:
    events = [response() for _ in range(9)]
    events += [response(correlation_id="req-slow0001", latency_ms=13282) for _ in range(9)]

    anomalies = detect(events, OBJECTIVES)

    latency = next(a for a in anomalies if a.sli == "latency_p95_ms")
    assert latency.severity == "critical"
    # Điều tra bắt đầu từ correlation ID, nên nó phải có mặt trong evidence.
    assert any("req-slow0001" in line for line in latency.evidence)


def test_pii_in_any_field_is_critical_even_when_nested() -> None:
    events = [
        response(
            payload={"answer_preview": "Liên hệ student@vinuni.edu.vn để biết thêm"},
        )
    ]

    anomalies = detect(events, OBJECTIVES)

    pii = next(a for a in anomalies if a.sli == "pii")
    assert pii.severity == "critical"
    assert any("email" in line for line in pii.evidence)


def test_error_rate_uses_failures_over_total_requests() -> None:
    events = [response() for _ in range(90)]
    events += [
        {"event": "request_failed", "correlation_id": f"req-fail{i:04d}", "error_type": "Timeout"}
        for i in range(10)
    ]

    anomalies = detect(events, OBJECTIVES)

    error = next(a for a in anomalies if a.sli == "error_rate_pct")
    assert "10.00%" in error.detail


def test_quality_drop_is_flagged_even_when_nothing_else_breaks() -> None:
    events = [response(quality_score=0.5) for _ in range(10)]

    anomalies = detect(events, OBJECTIVES)

    assert [a.sli for a in anomalies] == ["quality_score_avg"]


def test_unparseable_line_is_reported_instead_of_crashing(tmp_path: Path) -> None:
    log_path = tmp_path / "logs.jsonl"
    log_path.write_text(
        json.dumps(response()) + "\nthis is not json\n",
        encoding="utf-8",
    )

    anomalies = detect(load_events(log_path), OBJECTIVES)

    assert any(a.sli == "log_integrity" for a in anomalies)


def test_objectives_are_read_from_the_shared_slo_file() -> None:
    objectives = load_objectives(Path("config/slo.yaml"))

    # Script phải dùng chung nguồn ngưỡng với dashboard và alert rules.
    assert objectives["latency_p95_ms"] == 3000
    assert objectives["quality_score_avg"] == 0.75


def test_missing_log_file_explains_how_to_create_it(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError, match="load_test"):
        load_events(tmp_path / "khong-ton-tai.jsonl")
