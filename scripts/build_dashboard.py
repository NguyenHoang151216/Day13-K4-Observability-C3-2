from __future__ import annotations

import argparse
import sys
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from app.cli import configure_utf8_stdio
from app.dashboard import load_events, render_dashboard, summarize_events
from scripts.validate_dashboard import DashboardConfigError, load_dashboard_config


def main() -> int:
    configure_utf8_stdio()
    parser = argparse.ArgumentParser(
        description="Sinh dashboard HTML 6 panel từ JSON logs đã redact."
    )
    parser.add_argument("--logs", type=Path, default=REPO_ROOT / "data" / "logs.jsonl")
    parser.add_argument(
        "--config", type=Path, default=REPO_ROOT / "config" / "dashboard.yaml"
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=REPO_ROOT / "submission" / "evidence" / "dashboard.html",
    )
    args = parser.parse_args()

    try:
        config = load_dashboard_config(args.config)
        events = load_events(
            args.logs, time_range_minutes=config["dashboard"]["time_range_minutes"]
        )
    except (DashboardConfigError, FileNotFoundError, ValueError, yaml.YAMLError) as exc:
        print(f"KHÔNG THỂ TẠO DASHBOARD: {exc}")
        return 1

    if not events:
        print("KHÔNG THỂ TẠO DASHBOARD: không có log hợp lệ trong time range.")
        return 1

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        render_dashboard(summarize_events(events), config), encoding="utf-8"
    )
    print(f"ĐÃ TẠO DASHBOARD: {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
