# Kế hoạch hoàn thành Day 13 Lab — Nhóm Hoàng, Đức Anh và Tuấn Anh

Kế hoạch này được xây dựng dựa trên `README.md`, `CHECKPOINTS.md`, `RUBRIC.md`, `RULES.md` và `SUBMISSION.md`.

## 1. Phân công chính

| Thành viên | Vai trò | Phạm vi phụ trách | Bằng chứng bắt buộc |
|---|---|---|---|
| **Đức Anh** | Logging & PII | Correlation ID, request metadata, JSON logging và PII redaction | Log có correlation ID; log che email, điện thoại, số thẻ; validator đạt tối thiểu 80/100 |
| **Tuấn Anh** | Tracing & Prompt Version | Langfuse tracing, trace metadata, prompt v1/v2, label và rollback | Tối thiểu 10 traces; hai trace gắn đúng prompt; ảnh đổi label hoặc rollback |
| **Hoàng** | Dashboard, SLO, Alert và Incident Lead | Dashboard 6 panel, SLO, alert rules, runbook, điều tra challenge, tổng hợp báo cáo và demo | Validator 6/6; ảnh dashboard; bằng chứng Metrics → Traces → Logs; report hoàn chỉnh |

Nhóm có ba người nhưng bài lab có bốn vai trò chính. Hoàng giữ hai vai trò Dashboard và Incident Lead, đồng thời điều phối việc tích hợp cuối.

## 2. Kế hoạch thực hiện trong 4 giờ

### 0:00–0:30 — Setup và lấy baseline

Cả nhóm cùng thực hiện:

1. Cấu hình `.env` theo `SETUP.md`, tuyệt đối không commit file này.
2. Khởi động API:

   ```bash
   uvicorn app.main:app --reload --env-file .env
   ```

3. Chạy load test và các kiểm tra baseline:

   ```bash
   python scripts/load_test.py
   python scripts/validate_logs.py
   python scripts/validate_dashboard.py
   python -m pytest -q
   ```

4. Xác nhận các điều kiện ban đầu:

   - `/health` trả về `ok: true`.
   - `data/logs.jsonl` đã được tạo.
   - Langfuse nhận được trace nếu đã cấu hình key.
   - Kết quả baseline được lưu vào `submission/evidence/`.

5. Hoàng ghi lại các lỗi ban đầu và tạo đầu việc/commit riêng cho từng thành viên.

### 0:30–1:30 — Thực hiện song song ba luồng

#### Đức Anh — Logging và PII

Các file chính:

- `app/middleware.py`
- `app/logging_config.py`
- `app/main.py`
- `app/pii.py`
- Các test logging và PII trong `tests/`

Nhiệm vụ:

- Xóa `contextvars` ở đầu mỗi request để tránh rò dữ liệu giữa các request.
- Lấy `x-request-id` từ request header hoặc tự sinh correlation ID.
- Bind correlation ID vào structured log.
- Trả correlation ID và processing time trong response header.
- Bổ sung request metadata:
  - `user_id_hash`
  - `session_id`
  - `feature`
  - `model`
  - `env`
- Đăng ký PII scrubbing processor trong cấu hình logging.
- Bổ sung redaction cho email, số điện thoại, số thẻ, passport và địa chỉ Việt Nam.
- Chạy kiểm tra:

  ```bash
  python scripts/load_test.py
  python scripts/validate_logs.py
  python -m pytest -q tests/test_pii.py tests/test_validate_logs.py tests/test_chat_observability.py
  ```

Tiêu chí hoàn thành:

- `validate_logs.py` đạt tối thiểu 80/100.
- Không còn PII nguyên văn trong log.
- Có evidence cho một log đầy đủ correlation ID/metadata và một log đã redact PII.

#### Tuấn Anh — Tracing và Prompt Versioning

Các file chính:

- `app/tracing.py`
- `app/prompt_management.py`
- `app/agent.py`
- Các test tracing và prompt trong `tests/`
- Langfuse UI

Nhiệm vụ:

- Kiểm tra trace bao phủ request, retrieval và LLM generation.
- Gắn các metadata cần thiết:
  - `correlation_id`
  - `feature`
  - `model`
  - `prompt_name`
  - `prompt_label`
  - `prompt_version`
  - token, cost, latency và quality proxy
- Tạo prompt v1 và v2 theo `docs/PROMPT_VERSIONING.md`.
- Gán label và chạy cùng một input qua hai phiên bản prompt.
- Thực hiện một lần đổi label hoặc rollback.
- Sinh tối thiểu 10 traces có metadata.
- Chạy kiểm tra:

  ```bash
  python -m pytest -q tests/test_tracing_adapter.py tests/test_prompt_management.py tests/test_agent_prompt_trace.py
  python scripts/load_test.py
  ```

Tiêu chí hoàn thành:

- Langfuse có ít nhất 10 traces.
- Có hai trace ID chứng minh đúng prompt version và label.
- Có ảnh trace waterfall.
- Có ảnh thao tác đổi label hoặc rollback.

#### Hoàng — Dashboard, SLO và Alert

Các file chính:

- `app/metrics.py`
- `config/dashboard.yaml`
- `config/slo.yaml`
- `config/alert_rules.yaml`
- `docs/alerts.md`
- `submission/REPORT.md`

Nhiệm vụ:

- Đối chiếu dữ liệu trong `data/logs.jsonl` với dashboard contract.
- Hoàn thiện sáu nhóm panel:
  - latency
  - traffic
  - errors
  - token
  - cost
  - quality
- Thêm time range, đơn vị, threshold và SLO line phù hợp.
- Hoàn thiện ba alert còn `TODO`, bảo đảm mỗi alert có:
  - tên
  - severity
  - condition
  - owner
  - hành động hoặc runbook phù hợp
- Chạy kiểm tra:

  ```bash
  python scripts/validate_dashboard.py
  python -m pytest -q tests/test_metrics.py tests/test_dashboard_validator.py
  ```

Tiêu chí hoàn thành:

- Validator báo `HỢP LỆ: 6/6 panel`.
- Có ảnh dashboard runtime, không chỉ ảnh validator.
- SLO, alert và runbook nhất quán với các panel.

### 1:30–2:30 — Tích hợp và kiểm tra chéo

Thứ tự tích hợp đề xuất:

1. Merge phần Logging & PII.
2. Merge phần Tracing & Prompt Versioning.
3. Merge phần Dashboard, SLO và Alert.
4. Chạy lại toàn bộ hệ thống:

   ```bash
   python -m pytest -q
   python scripts/load_test.py
   python scripts/validate_logs.py
   python scripts/validate_dashboard.py
   ```

Kiểm tra chéo:

- Đức Anh kiểm tra trace không chứa PII.
- Tuấn Anh kiểm tra correlation ID có thể nối trace với log.
- Hoàng kiểm tra dashboard đọc đúng log mới và có đủ metadata.
- Mỗi thành viên bổ sung phần việc và commit SHA của mình vào report.

Lưu ý: `app/main.py` có thể được cả Đức Anh và Tuấn Anh cần chỉnh sửa. Đức Anh sở hữu file này trong giai đoạn Logging; Tuấn Anh đưa thay đổi tích hợp trace qua commit riêng để giảm conflict.

### 2:30–3:30 — Điều tra challenge chính thức

Chỉ thực hiện khi Lab Coach xác nhận đã release challenge. Không tự tạo, thay thế hoặc chỉnh sửa `config/challenge.json`, kể cả khi file đã xuất hiện trong repository.

Chạy challenge chính thức:

```bash
python scripts/inject_incident.py
python scripts/load_test.py --challenge --concurrency 5
```

Phân công điều tra:

1. **Hoàng:** phát hiện triệu chứng trên metrics/dashboard và ghi lại metric bất thường.
2. **Tuấn Anh:** mở trace liên quan và xác định span gây lỗi hoặc chậm.
3. **Đức Anh:** tìm log bằng correlation ID và trích log line chứng minh root cause.
4. **Hoàng:** tổng hợp kết luận gồm:
   - triệu chứng
   - root cause
   - metric cụ thể
   - trace ID
   - log line
   - fix action
   - preventive measure

Nếu challenge chưa được release, nhóm luyện luồng điều tra bằng:

```bash
python scripts/inject_incident.py --scenario rag_slow
```

### 3:30–4:00 — Báo cáo, evidence và demo

Hoàng tổng hợp `submission/REPORT.md`; từng thành viên tự viết phần đóng góp và kiến thức của mình để bảo đảm nội dung khớp với Git history.

Cấu trúc evidence đề xuất:

```text
submission/evidence/
├── 01-health.png
├── 02-log-validator.txt
├── 03-correlation-log.txt
├── 04-pii-redaction.txt
├── 05-trace-list.png
├── 06-trace-waterfall.png
├── 07-prompt-v1-trace.png
├── 08-prompt-v2-trace.png
├── 09-prompt-rollback.png
├── 10-dashboard-validator.txt
├── 11-dashboard-6-panels.png
└── 12-challenge-investigation.md
```

Luồng demo cuối:

```text
Dashboard metric bất thường
        ↓
Trace ID và span bất thường
        ↓
Correlation ID trong log
        ↓
Root cause
        ↓
Fix và preventive measure
```

## 3. Quy tắc Git đề xuất

Mỗi thành viên sử dụng branch và commit riêng:

- `feature/duc-anh-logging-pii`
- `feature/tuan-anh-tracing-prompts`
- `feature/hoang-dashboard-incident`

Ví dụ commit:

```text
feat(logging): add correlation id and request metadata
feat(pii): redact Vietnamese phone and passport data
feat(tracing): attach prompt version metadata to traces
feat(prompts): add v1 v2 labels and rollback evidence
feat(dashboard): complete six observability panels
feat(alerts): define slo-based alert rules and runbook
docs(report): document incident investigation evidence
```

Mỗi commit cần phản ánh đúng phần việc thực tế của người thực hiện. Không làm giả hoặc sửa commit history để tạo bằng chứng đóng góp.

## 4. Checklist trước khi nộp

- [ ] `/health` hoạt động và trả về `ok: true`.
- [ ] Toàn bộ test chạy thành công với `python -m pytest -q`.
- [ ] Log validator đạt tối thiểu 80/100.
- [ ] Dashboard validator đạt 6/6 panel.
- [ ] Có tối thiểu 10 traces có metadata.
- [ ] Có prompt v1/v2 và bằng chứng label hoặc rollback.
- [ ] Dashboard runtime đủ sáu nhóm chỉ số.
- [ ] Challenge có metric, trace ID và log line cụ thể làm bằng chứng.
- [ ] Có fix action và preventive measure phù hợp.
- [ ] `submission/REPORT.md` đã được điền đầy đủ.
- [ ] Mỗi thành viên có commit hoặc PR kiểm chứng được.
- [ ] Evidence đã được lưu trong `submission/evidence/`.
- [ ] Không commit `.env`, API key, secret, `.venv/`, cache hoặc PII.
- [ ] Không tự ý sửa `config/challenge.json`.
- [ ] Đã kiểm tra `git status --short` trước khi nộp.
- [ ] Nộp đúng repository URL và commit SHA cuối.

## 5. Tiêu chí hoàn thành chung

Bài lab được xem là sẵn sàng nộp khi:

1. Hệ thống chạy được trong buổi demo.
2. Các validator và test đều đạt yêu cầu.
3. Mọi kết luận incident đều có metric, trace ID hoặc log line làm bằng chứng.
4. Nội dung report khớp với evidence và Git history.
5. Cả ba thành viên đều giải thích được phần mình triển khai và cách phần đó kết nối trong luồng Metrics → Traces → Logs → Root cause.
