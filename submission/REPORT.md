# Báo cáo Day 13 Observability

## 1. Thông tin nhóm

- Tên nhóm:
- Repository URL:
- Commit SHA cuối:
- Thành viên và vai trò:

## 2. Kết quả kỹ thuật

- Điểm `validate_logs.py`:
- Tổng số traces:
- Số PII leak còn lại:
- Link/đường dẫn dashboard:

## 3. Logging và tracing

- Evidence correlation ID:
- Evidence PII redaction:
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

- Kết quả `validate_dashboard.py`:
- Evidence dashboard:
- SLO đã chọn và lý do:
- Alert rules và runbook:

## 6. Điều tra challenge

- Challenge ID:
- Triệu chứng từ metrics:
- Trace ID liên quan:
- Log line/correlation ID liên quan:
- Root cause:
- Fix action:
- Preventive measure:

## 7. Đóng góp cá nhân

Với mỗi thành viên, ghi rõ nhiệm vụ và link commit/PR tương ứng.

| Thành viên | Phần việc | Commit/PR | Điều đã học |
|---|---|---|---|
| Phạm Tuấn Anh | Tracing & Prompt Version: span `rag_retrieval`, span gốc `chat_request`, đưa `correlation_id`/`feature`/`model`/`env` vào trace metadata, đưa `latency_ms`/`quality_score` vào generation metadata, test cho trace metadata | `f287602`, `6b2d50f`, `9f5d1d1` (branch `feature/tuan-anh-tracing-prompts`) | Metrics chỉ nói *có* vấn đề, trace nói *ở đâu*, log nói *tại sao* — và ba tầng chỉ nối được với nhau nhờ correlation ID. Một span đặt sai chỗ đủ để kết luận sai root cause: nếu retrieval không có span riêng thì 2.5 s của vector store bị tính vào thời gian model. |
| | | | |
