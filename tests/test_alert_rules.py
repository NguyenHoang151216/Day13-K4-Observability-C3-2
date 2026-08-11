from __future__ import annotations

from pathlib import Path

import yaml


REPO_ROOT = Path(__file__).resolve().parents[1]


def test_alert_rules_are_complete_and_link_to_runbook() -> None:
    payload = yaml.safe_load(
        (REPO_ROOT / "config" / "alert_rules.yaml").read_text(encoding="utf-8")
    )
    alerts = payload["alerts"]

    assert len(alerts) == 3
    assert {alert["severity"] for alert in alerts} <= {"warning", "critical"}
    assert all(alert["type"] == "symptom-based" for alert in alerts)
    assert all(alert["condition"] and "TODO" not in alert["condition"] for alert in alerts)
    assert all(alert["owner"] == "Hoàng — Incident Lead" for alert in alerts)
    assert [alert["runbook"] for alert in alerts] == [
        "docs/alerts.md#alert-1",
        "docs/alerts.md#alert-2",
        "docs/alerts.md#alert-3",
    ]


def test_alert_thresholds_match_slo_objectives() -> None:
    alerts = yaml.safe_load(
        (REPO_ROOT / "config" / "alert_rules.yaml").read_text(encoding="utf-8")
    )["alerts"]
    slis = yaml.safe_load(
        (REPO_ROOT / "config" / "slo.yaml").read_text(encoding="utf-8")
    )["slis"]

    assert str(slis["latency_p95_ms"]["objective"]) in alerts[0]["condition"]
    assert str(slis["error_rate_pct"]["objective"]) in alerts[1]["condition"]
    assert str(slis["quality_score_avg"]["objective"]) in alerts[2]["condition"]
