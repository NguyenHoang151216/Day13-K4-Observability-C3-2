# Báo cáo Day 13 Observability

## 1. Thông tin nhóm

- Tên nhóm: K4 — Day 13 Observability
- Repository URL:
- Commit SHA cuối:
- Thành viên và vai trò:
  - Hoàng: Dashboard, SLO, Alert và Incident Lead
  - Đức Anh: Logging & PII
  - Tuấn Anh: Tracing & Prompt Version

## 2. Kết quả kỹ thuật

- Điểm `validate_logs.py`: 30/100 tại lần chạy challenge; còn thiếu correlation ID và enrichment thuộc phần Logging/PII.
- Tổng số traces: 0 trong lần chạy hiện tại vì `/health` báo `tracing_enabled: false`; cần cấu hình Langfuse và chạy lại.
- Số PII leak còn lại: 0 theo validator hiện tại.
- Link/đường dẫn dashboard: `evidence/dashboard.html`; cần chụp thêm `evidence/11-dashboard-6-panels.png` trước khi nộp.

## 3. Logging và tracing

- Evidence correlation ID: Chưa có evidence runtime sau merge; cần chạy lại load test và lưu log có correlation ID.
- Evidence PII redaction: Validator hiện không phát hiện PII leak; cần bổ sung log redaction cụ thể sau khi chạy lại.
- Evidence trace waterfall: *(chờ Langfuse key — sẽ là `evidence/06-trace-waterfall.png`)*
- Giải thích một span đáng chú ý: `rag_retrieval`. Span này bọc lời gọi vector store và được tách
  riêng khỏi span generation (`app/agent.py`, commit `f287602`). Ở chế độ practice với incident
  `rag_slow`, retrieval chiếm ~2.5 s trong khi generation chỉ ~0.15 s, nên waterfall chỉ thẳng vào
  retrieval là nơi gây chậm. Nếu không tách span, 2.5 s đó bị cộng vào thời gian model và kết luận
  root cause sẽ sai chỗ.

## 4. Prompt versioning

- Prompt name: `day13-chat` (đọc từ `LANGFUSE_PROMPT_NAME`, mặc định trong `app/prompt_management.py`)
- Version/label baseline: *(chờ Langfuse key — v1, labels `baseline` + `production`)*
- Version/label candidate: *(chờ Langfuse key — v2, label `candidate`)*
- Trace ID của mỗi version: *(chờ Langfuse key)*
- Bằng chứng đổi label hoặc rollback: *(chờ Langfuse key — `evidence/09-prompt-rollback.png`)*

Nội dung prompt v1/v2 và checklist thao tác đã soạn sẵn trong [tracing-notes.md](tracing-notes.md).

## 5. Dashboard, SLO và alerts

- Kết quả `validate_dashboard.py`: `HỢP LỆ: 6/6 panel`; evidence tại `evidence/10-dashboard-validator.txt`.
- Evidence dashboard: Dashboard runtime đã sinh tại `evidence/dashboard.html` từ 33 log records; cần mở và chụp `evidence/11-dashboard-6-panels.png` trước khi nộp.
- SLO đã chọn và lý do:
  - Latency P95 ≤ 3000 ms trong 99.5% cửa sổ đo để kiểm soát tail latency mà người dùng cảm nhận.
  - Error rate ≤ 2% trong 99% cửa sổ đo để bảo vệ tính sẵn sàng của API.
  - Chi phí hằng ngày ≤ 2.5 USD để phát hiện tăng token/cost ngoài dự kiến.
  - Quality proxy trung bình ≥ 0.75 trong 95% cửa sổ đo để phát hiện câu trả lời kém dù API vẫn thành công.
- Alert rules và runbook: Ba alert theo triệu chứng gồm high latency, elevated error rate và degraded quality nằm tại `config/alert_rules.yaml`; quy trình Metrics → Traces → Logs, mitigation và điều kiện đóng alert nằm tại `docs/alerts.md`.

## 6. Điều tra challenge

- Challenge ID: `day13-k4-observability-v1` (`rag_slow`, feature `monitoring`).
- Triệu chứng từ metrics: Baseline khoảng 310–1154 ms; challenge khoảng 10623–13278 ms ở client. Log aggregate có P95/P99 2651 ms, vượt challenge threshold 2000 ms; error rate 0% và quality 0.8667.
- Trace ID liên quan: Chưa có do Langfuse chưa được cấu hình; phải chạy lại challenge sau khi tracing được bật.
- Log line/correlation ID liên quan: Chưa có do phần correlation ID chưa hoàn thiện; không tạo evidence giả.
- Root cause: `rag_slow` gọi `time.sleep(2.5)` trong synchronous retrieval path, chặn async event loop và làm các request concurrency 5 xếp hàng. Evidence chi tiết tại `evidence/12-challenge-investigation.md`.
- Fix action: Dùng async retrieval/awaitable I/O hoặc `asyncio.to_thread`, đặt retrieval timeout và fallback, bổ sung backpressure.
- Preventive measure: Retrieval span riêng, concurrency regression test cho P95/P99, latency alert/runbook và checklist phát hiện blocking I/O trong async path.

## 7. Đóng góp cá nhân

Với mỗi thành viên, ghi rõ nhiệm vụ và link commit/PR tương ứng.

| Thành viên | Phần việc | Commit/PR | Điều đã học |
|---|---|---|---|
| Hoàng | Dashboard contract 6 panel, metrics snapshot, SLO, alert rules, runbook và điều phối incident | Điền SHA sau khi merge commit hoàn tất | Cách nối SLI/SLO với threshold và dùng Metrics → Traces → Logs để chứng minh nguyên nhân |
| Đức Anh | Logging, correlation ID và PII redaction | Chờ thành viên cập nhật commit/PR | Chờ thành viên cập nhật |
| Phạm Tuấn Anh | Tracing & Prompt Version: span `rag_retrieval`, span gốc `chat_request`, đưa `correlation_id`/`feature`/`model`/`env` vào trace metadata, đưa `latency_ms`/`quality_score` vào generation metadata, test cho trace metadata | `f287602`, `6b2d50f`, `9f5d1d1` (branch `feature/tuan-anh-tracing-prompts`) | Metrics chỉ nói *có* vấn đề, trace nói *ở đâu*, log nói *tại sao* — và ba tầng chỉ nối được với nhau nhờ correlation ID. Một span đặt sai chỗ đủ để kết luận sai root cause: nếu retrieval không có span riêng thì 2.5 s của vector store bị tính vào thời gian model. |
