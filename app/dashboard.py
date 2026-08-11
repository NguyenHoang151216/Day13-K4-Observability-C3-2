from __future__ import annotations

import html
import json
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from statistics import mean
from typing import Any

from .metrics import percentile


def _parse_timestamp(value: object) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def load_events(path: Path, time_range_minutes: int = 60) -> list[dict[str, Any]]:
    """Load valid JSON log events from the configured rolling time window.

    The window ends at the newest event in the file. This keeps an exported
    dashboard reproducible while matching a live 60-minute view when the load
    test has just run.
    """

    events: list[tuple[datetime, dict[str, Any]]] = []
    with path.open("r", encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            if not line.strip():
                continue
            try:
                payload = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"JSON log không hợp lệ tại dòng {line_number}: {exc}") from exc
            if not isinstance(payload, dict):
                continue
            timestamp = _parse_timestamp(payload.get("ts"))
            if timestamp is not None:
                events.append((timestamp, payload))

    if not events:
        return []

    window_end = max(timestamp for timestamp, _ in events)
    window_start = window_end - timedelta(minutes=time_range_minutes)
    return [payload for timestamp, payload in events if timestamp >= window_start]


def summarize_events(events: list[dict[str, Any]]) -> dict[str, Any]:
    responses = [event for event in events if event.get("event") == "response_sent"]
    requests = [event for event in events if event.get("event") == "request_received"]
    failures = [event for event in events if event.get("event") == "request_failed"]

    latencies = [
        int(event["latency_ms"])
        for event in responses
        if isinstance(event.get("latency_ms"), (int, float))
    ]
    costs = [
        float(event["cost_usd"])
        for event in responses
        if isinstance(event.get("cost_usd"), (int, float))
    ]
    quality_scores = [
        float(event["quality_score"])
        for event in responses
        if isinstance(event.get("quality_score"), (int, float))
    ]
    tokens_in = sum(
        int(event["tokens_in"])
        for event in responses
        if isinstance(event.get("tokens_in"), (int, float))
    )
    tokens_out = sum(
        int(event["tokens_out"])
        for event in responses
        if isinstance(event.get("tokens_out"), (int, float))
    )

    cost_by_minute: defaultdict[str, float] = defaultdict(float)
    request_minutes: Counter[str] = Counter()
    for event in responses:
        timestamp = _parse_timestamp(event.get("ts"))
        if timestamp and isinstance(event.get("cost_usd"), (int, float)):
            cost_by_minute[timestamp.strftime("%H:%M")] += float(event["cost_usd"])
    for event in requests:
        timestamp = _parse_timestamp(event.get("ts"))
        if timestamp:
            request_minutes[timestamp.strftime("%H:%M")] += 1

    error_breakdown = Counter(
        str(event.get("error_type") or "unknown") for event in failures
    )
    error_rate = (len(failures) / len(requests) * 100) if requests else 0.0
    observed_minutes = max(1, len(request_minutes))

    return {
        "latency": {
            "p50": percentile(latencies, 50),
            "p95": percentile(latencies, 95),
            "p99": percentile(latencies, 99),
        },
        "traffic": {
            "count": len(requests),
            "rate_per_minute": round(len(requests) / observed_minutes, 2),
        },
        "errors": {
            "rate_pct": round(error_rate, 2),
            "count": len(failures),
            "breakdown": dict(error_breakdown),
        },
        "cost": {
            "total": round(sum(costs), 6),
            "by_minute": dict(sorted(cost_by_minute.items())),
        },
        "tokens": {"in": tokens_in, "out": tokens_out},
        "quality": {"mean": round(mean(quality_scores), 4) if quality_scores else 0.0},
    }


def _threshold_text(panel: dict[str, Any]) -> str:
    threshold = panel["threshold"]
    operator = "≤" if threshold["operator"] == "lte" else "≥"
    return f"{threshold['aggregation']} {operator} {threshold['value']} {panel['unit']}"


def _metric_row(label: str, value: str, ratio: float) -> str:
    width = max(0.0, min(100.0, ratio * 100))
    return (
        '<div class="metric-row">'
        f'<span>{html.escape(label)}</span><strong>{html.escape(value)}</strong>'
        f'<div class="bar"><i style="width:{width:.1f}%"></i></div>'
        "</div>"
    )


def render_dashboard(
    summary: dict[str, Any], dashboard_config: dict[str, Any], generated_at: datetime | None = None
) -> str:
    dashboard = dashboard_config["dashboard"]
    panels = {panel["id"]: panel for panel in dashboard["panels"]}
    generated_at = generated_at or datetime.now(timezone.utc)

    latency_limit = float(panels["latency"]["threshold"]["value"])
    latency_rows = "".join(
        _metric_row(
            key.upper(),
            f"{summary['latency'][key]:.0f} ms",
            summary["latency"][key] / latency_limit if latency_limit else 0,
        )
        for key in ("p50", "p95", "p99")
    )

    errors = summary["errors"]["breakdown"]
    error_rows = "".join(
        f"<li><span>{html.escape(name)}</span><strong>{count}</strong></li>"
        for name, count in sorted(errors.items())
    ) or "<li><span>No errors</span><strong>0</strong></li>"

    cost_points = summary["cost"]["by_minute"]
    max_cost = max(cost_points.values(), default=0.0)
    cost_rows = "".join(
        _metric_row(label, f"${value:.4f}", value / max_cost if max_cost else 0)
        for label, value in cost_points.items()
    ) or '<p class="empty">No response cost in this window.</p>'

    token_max = max(summary["tokens"]["in"], summary["tokens"]["out"], 1)
    token_rows = _metric_row(
        "Input", f"{summary['tokens']['in']:,}", summary["tokens"]["in"] / token_max
    ) + _metric_row(
        "Output", f"{summary['tokens']['out']:,}", summary["tokens"]["out"] / token_max
    )

    quality = float(summary["quality"]["mean"])
    error_limit = float(panels["errors"]["threshold"]["value"])
    quality_target = float(panels["quality"]["threshold"]["value"])

    return f"""<!doctype html>
<html lang="vi">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{html.escape(str(dashboard['title']))}</title>
  <style>
    :root {{ color-scheme: dark; font-family: Inter, Segoe UI, sans-serif; background:#0b1220; color:#e5eefc; }}
    body {{ margin:0; padding:28px; background:linear-gradient(145deg,#0b1220,#101b31); }}
    header {{ display:flex; justify-content:space-between; gap:20px; align-items:end; margin-bottom:22px; }}
    h1 {{ margin:0; font-size:26px; font-weight:600; }}
    .meta {{ color:#9db0cf; text-align:right; font-size:13px; }}
    main {{ display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:16px; }}
    section {{ background:#131f35; border:1px solid #263956; border-radius:14px; padding:18px; min-height:178px; }}
    h2 {{ margin:0 0 4px; font-size:16px; font-weight:600; }}
    .threshold {{ color:#86a0c8; font-size:12px; margin-bottom:18px; }}
    .primary {{ font-size:30px; font-weight:650; margin:12px 0 4px; }}
    .sub {{ color:#9db0cf; font-size:13px; }}
    .metric-row {{ display:grid; grid-template-columns:60px 1fr; gap:5px 12px; margin:10px 0; align-items:center; }}
    .metric-row strong {{ text-align:right; }}
    .bar {{ grid-column:1 / -1; height:7px; border-radius:8px; background:#223451; overflow:hidden; }}
    .bar i {{ display:block; height:100%; background:#62a8ff; border-radius:8px; }}
    ul {{ list-style:none; padding:0; margin:12px 0 0; }}
    li {{ display:flex; justify-content:space-between; border-top:1px solid #263956; padding:8px 0; }}
    .ok {{ color:#74d7a4; }} .warn {{ color:#ffca70; }}
    .empty {{ color:#9db0cf; font-size:13px; }}
    footer {{ margin-top:16px; color:#7187aa; font-size:12px; }}
    @media (max-width:900px) {{ main {{ grid-template-columns:repeat(2,minmax(0,1fr)); }} }}
    @media (max-width:600px) {{ body {{ padding:16px; }} header {{ display:block; }} .meta {{ text-align:left; margin-top:8px; }} main {{ grid-template-columns:1fr; }} }}
  </style>
</head>
<body>
  <header>
    <div><h1>{html.escape(str(dashboard['title']))}</h1><div class="sub">Operational view from data/logs.jsonl</div></div>
    <div class="meta">Time range: last {dashboard['time_range_minutes']} minutes<br>Refresh contract: {dashboard['refresh_seconds']} seconds<br>Generated: {generated_at.strftime('%Y-%m-%d %H:%M UTC')}</div>
  </header>
  <main>
    <section><h2>{html.escape(panels['latency']['title'])}</h2><div class="threshold">Threshold: {_threshold_text(panels['latency'])}</div>{latency_rows}</section>
    <section><h2>{html.escape(panels['traffic']['title'])}</h2><div class="threshold">Threshold: {_threshold_text(panels['traffic'])}</div><div class="primary">{summary['traffic']['rate_per_minute']:.2f}</div><div class="sub">requests/minute · {summary['traffic']['count']} total requests</div></section>
    <section><h2>{html.escape(panels['errors']['title'])}</h2><div class="threshold">Threshold: {_threshold_text(panels['errors'])}</div><div class="primary {'ok' if summary['errors']['rate_pct'] <= error_limit else 'warn'}">{summary['errors']['rate_pct']:.2f}%</div><div class="sub">{summary['errors']['count']} failed requests</div><ul>{error_rows}</ul></section>
    <section><h2>{html.escape(panels['cost']['title'])}</h2><div class="threshold">Threshold: {_threshold_text(panels['cost'])}</div><div class="primary">${summary['cost']['total']:.4f}</div><div class="sub">total USD in selected window</div>{cost_rows}</section>
    <section><h2>{html.escape(panels['tokens']['title'])}</h2><div class="threshold">Threshold: {_threshold_text(panels['tokens'])}</div>{token_rows}</section>
    <section><h2>{html.escape(panels['quality']['title'])}</h2><div class="threshold">Threshold: {_threshold_text(panels['quality'])}</div><div class="primary {'ok' if quality >= quality_target else 'warn'}">{quality:.3f}</div><div class="sub">mean quality score (0–1)</div>{_metric_row('Quality', f'{quality:.3f}', quality)}</section>
  </main>
  <footer>Contains aggregate observability signals only; request payloads and user identifiers are not embedded.</footer>
</body>
</html>
"""
