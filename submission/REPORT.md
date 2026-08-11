# Báo cáo Day 13 Observability

## 1. Thông tin nhóm

- Tên nhóm: K4 — Day 13 Observability
- Repository URL: `https://github.com/NguyenHoang151216/Day13-K4-Observability-C3-2`
- Nhánh nộp bài: `main`
- Commit hoàn thiện kỹ thuật và evidence: `ccc5009` (tích hợp cuối) và `d1d483d` (rà soát bài nộp)
- Commit SHA cuối nộp lên Codelabs: lấy bằng `git rev-parse main` tại thời điểm nộp — mọi commit tự dẫn chiếu chính nó đều lỗi thời ngay khi có commit tiếp theo
- Thành viên:
  - Hoàng: Dashboard, SLO, Alert, Incident Lead và tích hợp cuối
  - Đức Anh: Logging & PII
  - Tuấn Anh: Tracing & Prompt Version

## 2. Kết quả kỹ thuật

- Test: `32 passed`.
- Log validator: `100/100`; 69 records, 32 correlation IDs, 0 thiếu schema/enrichment, 0 PII leak.
- Langfuse: 61 traces tổng cộng; 28 traces sinh sau privacy fix, 28/28 trace input rỗng và 84/84 observations không capture input/output.
- Prompt: `day13-chat`, baseline v1 và candidate v2; production đã được promote sang v2 rồi rollback về v1.
- Dashboard validator: `HỢP LỆ: 6/6 panel`.
- Dashboard runtime: `evidence/dashboard.html` và `evidence/11-dashboard-6-panels.png`.

## 3. Logging, PII và tracing

- Correlation ID được trả trong response header, lưu trong JSON log và gắn vào trace metadata.
- Log API có `user_id_hash`, `session_id`, `feature`, `model`, `env`.
- Email, số điện thoại Việt Nam, CCCD, số thẻ, passport và địa chỉ được redact trước khi ghi log.
- Root trace, generation và retrieval đều tắt automatic input/output capture; Langfuse user/session identifiers được băm.
- PII có hai đường rò khác nhau: log và trace. `validate_logs.py` chỉ soi `data/logs.jsonl`, không thấy được trace. Nhóm dùng thêm `scripts/check_trace_pii.py` — quét input/output của span trên Langfuse, dùng lại đúng `PII_PATTERNS` của app để hai lớp kiểm tra không lệch định nghĩa, exit code 1 nếu còn PII. Kết quả cuối: **0 rò trên 61 trace**.
- Evidence: `02-log-validator.txt`, `03-correlation-log.txt`, `04-pii-redaction.txt`, `05-trace-list.txt`, `06-trace-waterfall.txt` và `13-trace-pii-scan.txt`.

Span đáng chú ý là `rag_retrieval`: nó tách thời gian vector-store khỏi generation. Trong challenge, span này dài `2501 ms` trên tổng trace `2660 ms`, giúp tránh kết luận nhầm rằng model là nguyên nhân.

## 4. Prompt versioning

- Prompt name: `day13-chat`.
- Baseline: Langfuse v1, labels `baseline`, `production`.
- Candidate: Langfuse v2, label `candidate`.
- Baseline trace: `cd6f5b3ac0efd197c174717a80fe84db`, correlation ID `req-baseline-0811`.
- Candidate trace: `b5e48735478a796e2de2e5a2eda8b5b0`, correlation ID `req-candidate-0811`.
- Hai trace dùng cùng input và đều không capture request/response thô.
- Rollback audit: `09-prompt-rollback.txt`; trạng thái cuối `production → v1`.
- Prompt `day13-chat` hiện có 4 version trên Langfuse. **v3 và v4 là bản trùng nội dung với v1 và v2**, sinh ra do script tạo prompt bị chạy lại lần thứ hai: `create_prompt` với cùng một tên luôn tạo version mới chứ không ghi đè, và kéo theo label truyền vào. Đã trả label về đúng v1/v2; v3 và v4 hiện **không gắn label và không dùng trong bất kỳ evidence nào**. Langfuse không hỗ trợ xoá version qua API nên chúng được giữ nguyên.

## 5. Dashboard, SLO và alerts

- Dashboard có đủ latency, traffic, error, cost, token và quality; time range 60 phút, refresh contract 30 giây và threshold/unit cho từng panel.
- SLO:
  - P95 latency ≤ 3000 ms trong 99.5% cửa sổ.
  - Error rate ≤ 2% trong 99% cửa sổ.
  - Daily cost ≤ 2.5 USD.
  - Quality trung bình ≥ 0.75 trong 95% cửa sổ.
- Ba alert theo triệu chứng: high latency, elevated error rate và degraded quality.
- Runbook tại `docs/alerts.md` dùng luồng Metrics → Traces → Logs.

## 5b. Bonus — Custom automation

Ba script tự kiểm tra, không chồng nhau về phạm vi:

| Script | Kiểm tra gì | Nguồn ngưỡng |
|---|---|---|
| `scripts/validate_logs.py` | Schema, correlation ID, enrichment và PII trong `data/logs.jsonl` | `config/logging_schema.json` |
| `scripts/check_trace_pii.py` | PII trong input/output của span trên Langfuse — đường rò mà log validator mù hoàn toàn | `app/pii.PII_PATTERNS` |
| `scripts/detect_anomalies.py` | Đối chiếu log với SLO: latency P95, error rate, cost, quality, PII và dòng log hỏng | `config/slo.yaml` + `app/pii.PII_PATTERNS` |

`detect_anomalies.py` là phần trả lời cho mục *Custom Automation*: đọc `data/logs.jsonl`, tự phát hiện anomaly và **trỏ ra correlation ID cụ thể** để mở trace — tức là tự động hoá đúng bước đầu của luồng Metrics → Traces → Logs. Không hard-code ngưỡng: mọi objective đọc từ `config/slo.yaml`, cùng nguồn với dashboard và alert rules nên ba nơi không bao giờ lệch định nghĩa. Exit code 1 khi có anomaly nên chạy được trong CI hoặc như bước pre-submit; có `--json` cho máy đọc.

Kết quả hai trạng thái, chi tiết ở `evidence/14-anomaly-detection.txt`:

- Bình thường: `SẠCH`, exit 0 — kèm bảng số đo được so với SLO (P95 `2651 ms` so với SLO `3000 ms`, tức chỉ còn cách 349 ms).
- Có sự cố (`inject_incident.py --scenario tool_fail`): bắt `error_rate_pct = 100.00%` vượt SLO `2%`, liệt kê 5 correlation ID kèm `error_type`, exit 1.

Kiểm thử: `tests/test_detect_anomalies.py`, 8 test.

## 6. Điều tra challenge

- Challenge: `day13-k4-observability-v1`, incident `rag_slow`, feature `monitoring`.
- Metrics: baseline P95/P99 `960 ms`; challenge P95/P99 `2651 ms`, vượt threshold challenge `2000 ms`; client latency `7970.0–13281.7 ms`.
- Trace ID: `64cda54853c885a04821c78dc167dfb3`.
- Correlation ID/log: `req-8f7c3f95`, `data/logs.jsonl` dòng 56–57.
- Root cause: `time.sleep(2.5)` trong synchronous retrieval path chặn async event loop, khiến request concurrency 5 xếp hàng.
- Fix: async retrieval hoặc `asyncio.to_thread`, timeout/fallback và backpressure.
- Prevention: retrieval span, concurrency regression test, latency alert/runbook và blocking-I/O review checklist.
- Evidence chi tiết: `evidence/12-challenge-investigation.md`, `12a-challenge-metrics.txt`, `12b-challenge-trace.txt`, `12c-challenge-log.txt`.

## 7. Đóng góp cá nhân

| Thành viên | Phần việc | Commit/PR | Điều đã học |
|---|---|---|---|
| Hoàng | Dashboard 6 panel, metrics, SLO, alerts, runbook, challenge, report và tích hợp cuối | `44bfa98`, `dbdd4c8`, `ccc5009`, `891ed67` | Nối SLI/SLO với threshold và dùng Metrics → Traces → Logs để chứng minh root cause |
| Đức Anh | JSON logging, correlation ID, enrichment và PII redaction | `cf192b3` | Thiết kế context log xuyên request và redact trước khi dữ liệu rời ứng dụng |
| Tuấn Anh | Langfuse tracing, prompt versioning, retrieval span và trace metadata; phát hiện và sửa rò PII qua đường trace; `scripts/check_trace_pii.py` và `scripts/detect_anomalies.py` | `f287602`, `6b2d50f`, `9f5d1d1`, `de030b2`, `182cfa3`, `f9d9213`, `d1d483d`, merge PR `7968561` | Trace phải tách đúng span và liên kết log bằng correlation ID để khoanh vùng chính xác. PII có hai đường rò — `validate_logs.py` chỉ soi log nên rò qua trace phải có công cụ kiểm tra riêng |

Vòng hoàn thiện cuối do Hoàng thực hiện: trace sạch, challenge rerun, evidence, ảnh chụp và tổng hợp báo cáo.

Riêng hướng privacy cho trace do Tuấn Anh khởi xướng: `de030b2` tắt automatic capture trên span `rag_retrieval`, sau đó phát hiện span gốc `chat_request` cũng đang gửi nguyên văn request body lên Langfuse và viết `scripts/check_trace_pii.py` để quét. Hoàng áp dụng bản sửa cho `chat_request` ở `ccc5009` và bổ sung việc băm `session_id`.
