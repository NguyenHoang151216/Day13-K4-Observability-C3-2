# Evidence điều tra challenge Day 13 K4

## Phạm vi chạy

- Challenge ID: `day13-k4-observability-v1`
- Incident chính thức: `rag_slow`
- Feature bị ảnh hưởng: `monitoring`
- Challenge latency threshold: `2000 ms`
- Lệnh tải: `python scripts/load_test.py --challenge --concurrency 5`

File `config/challenge.json` được giữ nguyên. Incident đã được tắt sau khi thu thập dữ liệu.

## Triệu chứng từ metrics

Kết quả quan sát từ client:

- Baseline: khoảng `310–1154 ms/request`.
- Challenge: khoảng `10623–13278 ms/request` với cả năm request `monitoring`.

Tổng hợp từ 15 request trong `data/logs.jsonl`:

- Latency P50: `150 ms`.
- Latency P95/P99: `2651 ms`, vượt challenge threshold `2000 ms`.
- Error rate: `0%`.
- Quality proxy trung bình: `0.8667`.
- Tổng cost: `0.02976 USD`.
- Token input/output: `505/1883`.

Các signal cho thấy đây là suy giảm latency, không phải incident về error hoặc quality. Dashboard tổng hợp có thể mở tại `dashboard.html`.

## Khoanh vùng nguyên nhân

Challenge bật state `rag_slow`. Trong `app/mock_rag.py`, hàm retrieval thực hiện `time.sleep(2.5)` khi state này bật. Đây là blocking call đồng bộ trong luồng xử lý async; với concurrency 5, event loop bị giữ và các request phải chờ nối tiếp. Điều này giải thích vì sao latency client tăng lên khoảng 10–13 giây dù latency công việc của từng request nằm quanh 2.65 giây.

Root cause này hiện được chứng minh bằng challenge config, thay đổi metric và implementation path. Bằng chứng Trace ID → correlation ID → log line chưa thể hoàn tất vì:

- `/health` báo `tracing_enabled: false` do `.env` chưa có Langfuse public/secret key.
- Log validator chỉ đạt `30/100` và tìm thấy `0` correlation ID do phần Logging/PII chưa được hoàn thiện.

Không tạo trace ID hoặc log line giả. Sau khi Tuấn Anh và Đức Anh hoàn thành phần việc, cần chạy lại đúng challenge để bổ sung hai bằng chứng này.

## Fix action đề xuất

1. Chuyển retrieval thành async và thay blocking sleep/I/O bằng awaitable I/O; với thư viện chỉ hỗ trợ sync, chạy retrieval qua thread pool bằng `asyncio.to_thread`.
2. Đặt timeout và fallback cho retrieval để một dependency chậm không giữ toàn bộ request quá lâu.
3. Giới hạn concurrency/backpressure tại retrieval nếu downstream có giới hạn tài nguyên.

## Preventive measure

1. Thêm span riêng cho retrieval với latency, result count và timeout status.
2. Chạy concurrency regression test và kiểm tra P95/P99 trước khi release.
3. Bật alert `High user-facing latency` theo `config/alert_rules.yaml` và điều tra theo runbook Metrics → Traces → Logs.
4. Theo dõi event-loop blocking hoặc tách sync I/O khỏi async request path trong code review checklist.
