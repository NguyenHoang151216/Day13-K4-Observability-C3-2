from __future__ import annotations

import json
from pathlib import Path

import yaml

from app.dashboard import load_events, render_dashboard, summarize_events


REPO_ROOT = Path(__file__).resolve().parents[1]


def test_dashboard_summary_uses_contract_events() -> None:
    events = [
        {"event": "request_received", "ts": "2026-08-11T10:00:00Z"},
        {
            "event": "response_sent",
            "ts": "2026-08-11T10:00:01Z",
            "latency_ms": 1200,
            "cost_usd": 0.01,
            "tokens_in": 100,
            "tokens_out": 50,
            "quality_score": 0.9,
        },
        {"event": "request_received", "ts": "2026-08-11T10:01:00Z"},
        {
            "event": "request_failed",
            "ts": "2026-08-11T10:01:01Z",
            "error_type": "TimeoutError",
        },
    ]

    summary = summarize_events(events)

    assert summary["traffic"]["count"] == 2
    assert summary["latency"]["p95"] == 1200
    assert summary["errors"]["rate_pct"] == 50.0
    assert summary["cost"]["total"] == 0.01
    assert summary["tokens"] == {"in": 100, "out": 50}
    assert summary["quality"]["mean"] == 0.9


def test_dashboard_export_contains_six_contract_panels(tmp_path: Path) -> None:
    config = yaml.safe_load(
        (REPO_ROOT / "config" / "dashboard.yaml").read_text(encoding="utf-8")
    )
    html = render_dashboard(
        summarize_events(
            [
                {"event": "request_received", "ts": "2026-08-11T10:00:00Z"},
                {
                    "event": "response_sent",
                    "ts": "2026-08-11T10:00:01Z",
                    "latency_ms": 100,
                    "cost_usd": 0.001,
                    "tokens_in": 10,
                    "tokens_out": 5,
                    "quality_score": 0.8,
                },
            ]
        ),
        config,
    )

    for panel in config["dashboard"]["panels"]:
        assert panel["title"] in html
    assert "request payloads and user identifiers are not embedded" in html


def test_load_events_keeps_only_latest_time_window(tmp_path: Path) -> None:
    log_path = tmp_path / "logs.jsonl"
    events = [
        {"event": "request_received", "ts": "2026-08-11T08:00:00Z"},
        {"event": "request_received", "ts": "2026-08-11T10:00:00Z"},
    ]
    log_path.write_text(
        "".join(json.dumps(event) + "\n" for event in events), encoding="utf-8"
    )

    loaded = load_events(log_path, time_range_minutes=60)

    assert len(loaded) == 1
    assert loaded[0]["ts"] == "2026-08-11T10:00:00Z"
