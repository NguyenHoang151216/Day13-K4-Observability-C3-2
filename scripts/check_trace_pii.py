"""Quét PII trong trace trên Langfuse.

`validate_logs.py` chỉ soi `data/logs.jsonl`. Trace là một đường rò riêng: `@observe` mặc định
capture tham số của hàm được decorate, nên chỉ cần quên một cờ `capture_input=False` là câu hỏi
nguyên văn của người dùng bị gửi thẳng lên Langfuse mà log validator không hề thấy.

Script dùng lại đúng `PII_PATTERNS` của app nên hai lớp kiểm tra không bị lệch định nghĩa.

    python scripts/check_trace_pii.py            # quét 50 trace gần nhất
    python scripts/check_trace_pii.py --limit 200

Exit code 1 nếu còn PII, để dùng được trong CI hoặc pre-submit check.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from app.cli import configure_utf8_stdio  # noqa: E402
from app.pii import PII_PATTERNS  # noqa: E402


def find_pii(text: str) -> list[str]:
    hits: list[str] = []
    for name, pattern in PII_PATTERNS.items():
        if re.search(pattern, text):
            hits.append(name)
    return hits


def main() -> int:
    configure_utf8_stdio()
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=50, help="Số trace gần nhất cần quét")
    args = parser.parse_args()

    try:
        from dotenv import load_dotenv

        load_dotenv(".env")
        from langfuse import get_client
    except ImportError:
        print("Chưa cài langfuse/python-dotenv. Chạy: pip install -r requirements.txt")
        return 1

    client = get_client()
    if not client.auth_check():
        print("Langfuse chưa được cấu hình. Kiểm tra LANGFUSE_* trong .env.")
        return 1

    # Đọc qua endpoint observations chứ không phải GET /traces/{id} từng cái: endpoint đó bị
    # rate limit 15 request mỗi phút và sẽ vỡ ngay khi project có vài chục trace.
    leaks: list[tuple[str, str, str]] = []
    scanned_fields = 0
    seen_traces: set[str] = set()
    page = 1

    while scanned_fields >= 0:
        batch = client.api.observations.get_many(page=page, limit=50)
        if not batch.data:
            break
        for obs in batch.data:
            seen_traces.add(obs.trace_id)
            for field, value in (("input", obs.input), ("output", obs.output)):
                if value is None:
                    continue
                scanned_fields += 1
                for kind in find_pii(str(value)):
                    leaks.append((obs.trace_id, f"{obs.name}.{field}", kind))
        if len(seen_traces) >= args.limit or page >= 20:
            break
        page += 1

    print(f"Đã quét {scanned_fields} trường input/output trên {len(seen_traces)} trace.")

    if not leaks:
        print("\nSẠCH: không tìm thấy PII nguyên văn trong trace.")
        return 0

    print(f"\nPHÁT HIỆN {len(leaks)} rò PII:")
    for trace_id, field, kind in leaks:
        print(f"  {trace_id}  {field:28s}  {kind}")
    print(
        "\nCách xử lý: tắt capture_input/capture_output trên @observe của span tương ứng, "
        "xoá trace đã nhiễm, rồi chạy lại."
    )
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
