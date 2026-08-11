# Evidence điều tra challenge Day 13 K4

## Phạm vi chạy

- Thời điểm kiểm chứng: 2026-08-11
- Challenge ID: `day13-k4-observability-v1`
- Incident: `rag_slow`
- Feature: `monitoring`
- Threshold challenge: `2000 ms`
- Lệnh: `python scripts/load_test.py --challenge --concurrency 5`
- `config/challenge.json` được giữ nguyên; incident đã được tắt sau khi đo.

## 1. Metrics — phát hiện triệu chứng

Baseline 10 request có P95/P99 `960 ms`. Sau challenge, P95/P99 tăng lên `2651 ms`, vượt threshold challenge `2000 ms`. Năm request challenge có latency phía client từ `7970.0 ms` đến `13281.7 ms`; error rate vẫn `0%` và quality trung bình `0.8667`.

Đây là suy giảm latency, không phải incident error hoặc quality. Số liệu chi tiết nằm tại `12a-challenge-metrics.txt` và dashboard tổng hợp tại `dashboard.html`.

## 2. Traces — khoanh vùng span bất thường

Trace được chọn:

- Trace ID: `64cda54853c885a04821c78dc167dfb3`
- Correlation ID: `req-8f7c3f95`
- `chat_request`: `2660 ms`
- `run` generation: `2652 ms`
- `rag_retrieval`: `2501 ms`

`rag_retrieval` chiếm khoảng 94% thời lượng trace. Trace input/output tự động đã bị tắt và user/session identifier trên Langfuse được băm. Xem `12b-challenge-trace.txt`.

## 3. Logs — chứng minh root cause

Correlation ID từ trace xuất hiện trong `data/logs.jsonl`:

- Dòng 56: `request_received`, feature `monitoring`, correlation ID `req-8f7c3f95`.
- Dòng 57: `response_sent`, latency `2650 ms`, quality `0.8`, cùng correlation ID.

Trong `app/mock_rag.py`, khi `rag_slow` bật, `retrieve()` gọi `time.sleep(2.5)`. Đây là blocking call đồng bộ trong request path async. Với concurrency 5, event loop xử lý các request nối tiếp, giải thích latency phía client lên đến khoảng 13.28 giây dù mỗi server trace dài khoảng 2.66 giây. Xem `12c-challenge-log.txt`.

## Root cause

Retrieval đồng bộ dùng `time.sleep(2.5)` khi incident `rag_slow` bật, chặn event loop và làm các request concurrent xếp hàng.

## Fix action

1. Chuyển retrieval sang async/awaitable I/O; nếu dependency chỉ hỗ trợ sync, chạy qua `asyncio.to_thread`.
2. Đặt timeout và fallback cho retrieval.
3. Áp dụng backpressure/concurrency limit cho downstream retrieval.

## Preventive measures

1. Duy trì span riêng cho retrieval và correlation ID xuyên trace/log.
2. Thêm concurrency regression test kiểm tra P95/P99 trước release.
3. Bật alert latency và điều tra theo luồng Metrics → Traces → Logs.
4. Thêm kiểm tra blocking I/O trong async path vào checklist code review.
