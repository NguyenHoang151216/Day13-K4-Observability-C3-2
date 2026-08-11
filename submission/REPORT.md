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

- Điểm `validate_logs.py`: **100/100** sau khi Langfuse được cấu hình và chạy lại (79 log records, 36 correlation ID, 0 PII leak). Con số 30/100 trước đó là do chạy trên log sinh ra trước khi merge phần Logging & PII.
- Tổng số traces: **33** trên Langfuse (`us.cloud.langfuse.com`), vượt mức tối thiểu 10. `/health` báo `tracing_enabled: true`.
- Số PII leak còn lại: **0** ở cả hai đường rò — log (`validate_logs.py`) và trace (`scripts/check_trace_pii.py`, quét 64 trường input/output trên 33 trace). 9 trace nhiễm PII sinh ra trước khi sửa đã được xoá khỏi Langfuse. Xem `evidence/13-trace-pii-scan.txt`.
- Link/đường dẫn dashboard: `evidence/dashboard.html`; cần chụp thêm `evidence/11-dashboard-6-panels.png` trước khi nộp.

## 3. Logging và tracing

- Evidence correlation ID: Chưa có evidence runtime sau merge; cần chạy lại load test và lưu log có correlation ID.
- Evidence PII redaction: Validator hiện không phát hiện PII leak; cần bổ sung log redaction cụ thể sau khi chạy lại.
- Evidence trace waterfall: `evidence/06-trace-waterfall.txt` — trace `5aaa6a70d40f68161b21156fea394be3`. Span breakdown: `chat_request` 2653 ms → `run` (generation) 2652 ms → `rag_retrieval` **2501 ms**, tức retrieval chiếm 94% thời gian request.
- Giải thích một span đáng chú ý: `rag_retrieval`. Span này bọc lời gọi vector store và được tách
  riêng khỏi span generation (`app/agent.py`, commit `f287602`). Ở chế độ practice với incident
  `rag_slow`, retrieval chiếm ~2.5 s trong khi generation chỉ ~0.15 s, nên waterfall chỉ thẳng vào
  retrieval là nơi gây chậm. Nếu không tách span, 2.5 s đó bị cộng vào thời gian model và kết luận
  root cause sẽ sai chỗ.

## 4. Prompt versioning

- Prompt name: `day13-chat` (đọc từ `LANGFUSE_PROMPT_NAME`, mặc định trong `app/prompt_management.py`)
- Version/label baseline: **version 1**, labels `baseline` + `production`. Nội dung là contract 3 biến `{{feature}}` / `{{docs}}` / `{{message}}`.
- Version/label candidate: **version 2**, label `candidate`. Thêm một dòng ràng buộc format: *Answer in at most 3 sentences. Cite the retrieved docs when they are relevant.*
- Trace ID của mỗi version (cùng một input `Explain why metrics traces and logs work together.`):
  - v1 / `baseline`: `18f5e93ad4f09afc4e0b00f83c1eb8a6` — `evidence/07-prompt-v1-trace.txt`, `tokens_in=35`
  - v2 / `candidate`: `fa183892926792bfdf055e29b1b45d06` — `evidence/08-prompt-v2-trace.txt`, `tokens_in=55`
  - Cả hai đều có `prompt_source=langfuse`, tức prompt được lấy thật từ Langfuse chứ không phải fallback local.
- Bằng chứng đổi label hoặc rollback: `evidence/09-prompt-rollback.txt`
  - Rollout `production` → v2: trace `9052d2eb943b65080e1de7b472cde5dd` (`prompt_label=production`, `prompt_version=2`)
  - Rollback `production` → v1: trace `3ff0d530672725599cc0167d64a0129b` (`prompt_label=production`, `prompt_version=1`)
  - Cùng một label nhưng version đổi 2 → 1 mà không sửa code hay deploy lại; `tokens_in` đổi 55 → 35 xác nhận nội dung prompt thực sự khác nhau.
- Trạng thái chốt trên Langfuse: `baseline` → v1, `candidate` → v2, `production` → v1. Request xác nhận cuối: trace `bfce421b8e377a7c577430434ef48aa2` (`production` / v1 / `langfuse`).
- Prompt `day13-chat` có 4 version. **v3 và v4 là bản trùng nội dung với v1 và v2**, sinh ra do script setup prompt bị chạy lại lần thứ hai — `create_prompt` với cùng tên luôn tạo version mới chứ không ghi đè, và label truyền vào bị kéo sang version mới. Langfuse không cho xoá version qua API nên chúng được giữ nguyên, **không gắn label và không dùng trong bất kỳ evidence nào**. Chi tiết ở `evidence/09-prompt-rollback.txt`.

Nội dung prompt v1/v2 và checklist thao tác nằm trong [tracing-notes.md](tracing-notes.md).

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
- Trace ID liên quan: `5aaa6a70d40f68161b21156fea394be3` (correlation_id `req-19b85ce3`) và `3d1d77f3d53b04e29f3f6d656c15b015` (`req-f94547d8`). Waterfall của trace đầu: `chat_request` 2653 ms → `run` 2652 ms → **`rag_retrieval` 2501 ms**. Span retrieval chiếm 94% thời gian, generation chỉ ~150 ms — đây là bằng chứng khoanh vùng bottleneck. Chi tiết tại `evidence/06-trace-waterfall.txt`.
- Log line/correlation ID liên quan: `req-19b85ce3` trong `data/logs.jsonl`, cùng giá trị với `metadata.correlation_id` của trace ở trên và với tag `cid:req-19b85ce3`:

  ```json
  {"service": "api", "latency_ms": 2650, "tokens_in": 36, "tokens_out": 151, "cost_usd": 0.002373, "quality_score": 0.9, "event": "response_sent", "env": "dev", "model": "claude-sonnet-4-5", "feature": "monitoring", "session_id": "k4-challenge-s04", "correlation_id": "req-19b85ce3", "user_id_hash": "6b83e74c0874", "level": "info", "ts": "2026-08-11T09:32:50.267140Z"}
  ```

  Chuỗi Metrics → Traces → Logs vì thế khép kín: metric `latency_p95=2651 ms` vượt ngưỡng 2000 ms → mở trace `5aaa6a70...` thấy `rag_retrieval` 2501 ms → tra `req-19b85ce3` trong log ra đúng request đó với `latency_ms=2650`, `error` rỗng và `quality_score=0.9`.
- Root cause: `rag_slow` gọi `time.sleep(2.5)` trong synchronous retrieval path, chặn async event loop và làm các request concurrency 5 xếp hàng. Evidence chi tiết tại `evidence/12-challenge-investigation.md`.
- Fix action: Dùng async retrieval/awaitable I/O hoặc `asyncio.to_thread`, đặt retrieval timeout và fallback, bổ sung backpressure.
- Preventive measure: Retrieval span riêng, concurrency regression test cho P95/P99, latency alert/runbook và checklist phát hiện blocking I/O trong async path.

## 7. Đóng góp cá nhân

Với mỗi thành viên, ghi rõ nhiệm vụ và link commit/PR tương ứng.

| Thành viên | Phần việc | Commit/PR | Điều đã học |
|---|---|---|---|
| Hoàng | Dashboard contract 6 panel, metrics snapshot, SLO, alert rules, runbook và điều phối incident | Điền SHA sau khi merge commit hoàn tất | Cách nối SLI/SLO với threshold và dùng Metrics → Traces → Logs để chứng minh nguyên nhân |
| Đức Anh | Logging, correlation ID và PII redaction | Chờ thành viên cập nhật commit/PR | Chờ thành viên cập nhật |
| Phạm Tuấn Anh | Tracing & Prompt Version: span `rag_retrieval` và span gốc `chat_request`; đưa `correlation_id`/`feature`/`model`/`env` vào trace metadata và `latency_ms`/`quality_score` vào generation metadata; tạo prompt `day13-chat` v1/v2, gắn label và thực hiện rollout + rollback; chạy challenge với tracing bật để lấy trace ID; sửa hai lỗi rò PII qua đường trace và viết `scripts/check_trace_pii.py` | PR [#1](https://github.com/NguyenHoang151216/Day13-K4-Observability-C3-2/pull/1) — `f287602`, `6b2d50f`, `9f5d1d1`, `de030b2`, `182cfa3`, `f9d9213`<br>PR [#2](https://github.com/NguyenHoang151216/Day13-K4-Observability-C3-2/pull/2) — `28da0a4` | Metrics chỉ nói *có* vấn đề, trace nói *ở đâu*, log nói *tại sao* — ba tầng chỉ nối được với nhau nhờ correlation ID. Hai bài học đắt hơn: một span đặt sai chỗ đủ để kết luận sai root cause (retrieval không tách span thì 2.5 s vector store bị tính vào thời gian model); và PII có hai đường rò, `validate_logs.py` chỉ soi log nên rò qua trace phải có công cụ kiểm tra riêng. |
