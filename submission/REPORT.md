# Báo cáo Day 13 Observability

## 1. Thông tin nhóm

- Tên nhóm: K4 — Day 13 Observability
- Repository URL: `https://github.com/NguyenHoang151216/Day13-K4-Observability-C3-2`
- Nhánh nộp bài: `main`
- Commit hoàn thiện kỹ thuật và evidence: `d059d87`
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
- Evidence: `02-log-validator.txt`, `03-correlation-log.txt`, `04-pii-redaction.txt`, `05-trace-list.txt` và `06-trace-waterfall.txt`.

Span đáng chú ý là `rag_retrieval`: nó tách thời gian vector-store khỏi generation. Trong challenge, span này dài `2501 ms` trên tổng trace `2660 ms`, giúp tránh kết luận nhầm rằng model là nguyên nhân.

## 4. Prompt versioning

- Prompt name: `day13-chat`.
- Baseline: Langfuse v1, labels `baseline`, `production`.
- Candidate: Langfuse v2, label `candidate`.
- Baseline trace: `cd6f5b3ac0efd197c174717a80fe84db`, correlation ID `req-baseline-0811`.
- Candidate trace: `b5e48735478a796e2de2e5a2eda8b5b0`, correlation ID `req-candidate-0811`.
- Hai trace dùng cùng input và đều không capture request/response thô.
- Rollback audit: `09-prompt-rollback.txt`; trạng thái cuối `production → v1`.

## 5. Dashboard, SLO và alerts

- Dashboard có đủ latency, traffic, error, cost, token và quality; time range 60 phút, refresh contract 30 giây và threshold/unit cho từng panel.
- SLO:
  - P95 latency ≤ 3000 ms trong 99.5% cửa sổ.
  - Error rate ≤ 2% trong 99% cửa sổ.
  - Daily cost ≤ 2.5 USD.
  - Quality trung bình ≥ 0.75 trong 95% cửa sổ.
- Ba alert theo triệu chứng: high latency, elevated error rate và degraded quality.
- Runbook tại `docs/alerts.md` dùng luồng Metrics → Traces → Logs.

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
| Hoàng | Dashboard 6 panel, metrics, SLO, alerts, runbook, challenge, report và tích hợp cuối | `44bfa98`, `dbdd4c8`, `d059d87` | Nối SLI/SLO với threshold và dùng Metrics → Traces → Logs để chứng minh root cause |
| Đức Anh | JSON logging, correlation ID, enrichment và PII redaction | `cf192b3` | Thiết kế context log xuyên request và redact trước khi dữ liệu rời ứng dụng |
| Tuấn Anh | Langfuse tracing, prompt versioning, retrieval span và trace metadata | `f287602`, `6b2d50f`, `9f5d1d1`, merge PR `7968561` | Trace phải tách đúng span và liên kết log bằng correlation ID để khoanh vùng chính xác |

Vòng hoàn thiện cuối do Hoàng thực hiện cho toàn bộ phần còn thiếu: privacy hardening, trace sạch, prompt rollback, challenge rerun, evidence và báo cáo.
