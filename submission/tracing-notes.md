# Ghi chú vai trò Tracing & Prompt Version — Phạm Tuấn Anh

File làm việc của riêng vai trò Tracing & Prompt Version. Nội dung ở đây là input để thao tác
trên Langfuse và số liệu đo được ở chế độ practice, không thay thế `REPORT.md`.

## 1. Thay đổi code đã thực hiện

| Commit | Nội dung |
|---|---|
| `f287602` | `_retrieve()` với `@observe(name="rag_retrieval")` trong `app/agent.py`; thêm `correlation_id`, `latency_ms`, `quality_score` vào generation metadata |
| `6b2d50f` | `_handle_chat()` với `@observe(name="chat_request")` trong `app/main.py`; đẩy `correlation_id`, `feature`, `model`, `env` vào trace metadata |
| `9f5d1d1` | `tests/test_request_trace_metadata.py` — 2 test cho trace metadata và retrieval span |

Cấu trúc trace sau thay đổi:

```text
chat_request                     <- span gốc, mang correlation_id / feature / model / env
└── LabAgent.run (generation)    <- prompt_name / label / version, token, cost, latency, quality
    └── rag_retrieval            <- span riêng cho vector store
```

Một quyết định cần giải thích được khi vấn đáp: `@observe` **không** đặt trực tiếp lên path
operation của FastAPI. Decorator viết lại signature nên FastAPI không nhận ra `body` là request
body nữa và mọi request trả `422 Unprocessable Entity`. Vì vậy span gốc nằm trên hàm phụ
`_handle_chat`, còn route giữ nguyên signature.

Quyết định thứ hai: `correlation_id` đặt ở **trace level** (`app/main.py`) chứ không nhét vào
`update_current_trace` trong `agent.py`, vì `tests/test_agent_prompt_trace.py` so sánh dict
metadata đó bằng đẳng thức tuyệt đối — thêm khóa là vỡ public test. Langfuse merge metadata giữa
các lần update trên cùng một trace nên kết quả cuối vẫn đủ trường.

## 2. Số liệu practice và challenge đã kiểm chứng với Langfuse

Chạy `scripts/load_test.py` (10 query) trước và sau `scripts/inject_incident.py --scenario rag_slow`,
đọc từ `/metrics`:

| Chỉ số | Trước incident | Sau incident |
|---|---|---|
| traffic | 10 | 20 (cộng dồn) |
| latency_p50 | 151 ms | 151 ms |
| latency_p95 | 151 ms | **2652 ms** |
| latency mỗi request khi có incident | ~155 ms | ~2655–2669 ms |
| quality_avg | 0.88 | 0.88 |
| error_breakdown | rỗng | rỗng |
| avg_cost_usd | 0.0020 | 0.0022 |

Đọc bảng này theo góc nhìn điều tra: không có error, quality và cost gần như không đổi, chỉ
latency vọt lên. Đó là dấu hiệu của một **span chậm**, không phải lỗi gọi tool hay lỗi model.
Bước tiếp theo đúng quy trình là mở trace và so thời lượng các span — `rag_retrieval` sẽ chiếm
~2.5 s trong khi generation chỉ ~0.15 s (`app/mock_llm.py` sleep 0.15 s, `app/mock_rag.py` sleep
2.5 s khi `rag_slow` bật).

Ngưỡng challenge là `latency_threshold_ms = 2000`, nên mọi request trong giai đoạn incident đều
vượt ngưỡng.

## 3. Nội dung prompt để tạo trên Langfuse

Tạo tại **Prompts → New prompt**, type = **Text**, name = `day13-chat`.
Giữ đúng ba biến `{{feature}}`, `{{docs}}`, `{{message}}` — `resolve_prompt` compile bằng đúng ba
tên này (`app/prompt_management.py`), đổi tên biến sẽ ném exception và app rơi về `local-fallback`.

### Version 1 — labels: `baseline` + `production`

```text
Feature={{feature}}
Docs={{docs}}
Question={{message}}
```

### Version 2 — label: `candidate`

```text
Feature={{feature}}
Docs={{docs}}
Question={{message}}

Answer in at most 3 sentences. Cite the retrieved docs when they are relevant.
```

Thay đổi ở v2 cố ý nhỏ và chỉ về format. Lab không chấm prompt nào hay hơn, chỉ chấm khả năng
truy xuất version, đổi label và rollback.

## 4. Checklist thao tác đã hoàn thành

1. `/health` trả `tracing_enabled: true`.
2. Prompt v1 có labels `baseline`, `production`; v2 có label `candidate`.
3. Trace baseline: `cd6f5b3ac0efd197c174717a80fe84db`.
4. Trace candidate: `b5e48735478a796e2de2e5a2eda8b5b0`.
5. Đã promote `production` sang v2 và rollback về v1.
6. Có 28 traces sạch sinh sau privacy fix, vượt yêu cầu tối thiểu 10.
7. Root span, generation và retrieval đều tắt capture input/output; user/session ID trên trace được băm.
8. Evidence text/API đã cập nhật trong `submission/evidence/05` đến `09`.

Bẫy: `resolve_prompt` cache prompt 60 giây (`cache_ttl_seconds=60`) và đọc label từ biến môi
trường. Sau mỗi lần đổi `.env` hoặc đổi label phải restart uvicorn hoặc chờ hơn 60 giây, nếu
không sẽ chụp nhầm trace của version cũ.

Cách xác nhận trace là evidence hợp lệ: mở metadata, `prompt_source` phải bằng `langfuse`.
`local` nghĩa là chưa bật key, `local-fallback` nghĩa là có key nhưng fetch prompt lỗi (sai
name/label/host).

## 5. Kiểm tra tích hợp với nhánh Logging & PII

Đã merge `origin/DANH` (Checkpoint 1 của Đức Anh) vào branch tracing và gỡ conflict trên
`app/main.py`: giữ `bind_contextvars` của Đức Anh trong route `chat`, giữ `_handle_chat` mang span
`chat_request`. Bind chạy trước khi vào `_handle_chat` nên mọi log line trong request đều có
context.

Kết quả chạy thật sau merge (một request có PII trong câu hỏi):

```text
response correlation_id = req-72c0cb90
header x-request-id     = req-72c0cb90
header x-response-time  = 154.78 ms
```

```json
{"service": "api", "payload": {"message_preview": "Refund policy? email [REDACTED_EMAIL] phone [REDACTED_PHONE_VN] card [REDACTED_C..."}, "event": "request_received", "user_id_hash": "2055254ee30a", "env": "dev", "correlation_id": "req-72c0cb90", "session_id": "s99", "model": "claude-sonnet-4-5", "feature": "qa", "level": "info", "ts": "2026-08-11T08:36:55.901251Z"}
{"service": "api", "latency_ms": 150, "tokens_in": 42, "tokens_out": 107, "cost_usd": 0.001731, "quality_score": 0.8, "payload": {"answer_preview": "Starter answer..."}, "event": "response_sent", "user_id_hash": "2055254ee30a", "env": "dev", "correlation_id": "req-72c0cb90", "session_id": "s99", "model": "claude-sonnet-4-5", "feature": "qa", "level": "info", "ts": "2026-08-11T08:36:56.053051Z"}
```

Cùng một `correlation_id` xuất hiện ở response body, response header và mọi log line của request.
Trace challenge `64cda54853c885a04821c78dc167dfb3` mang correlation ID
`req-8f7c3f95`, trùng với log dòng 56–57, nên chuỗi Metrics → Traces → Logs đã hoàn tất.

Trạng thái toàn hệ thống sau merge:

```text
python -m pytest -q                  -> 32 passed
python scripts/validate_logs.py      -> Estimated Score: 100/100, PII leaks 0
python scripts/validate_dashboard.py -> HỢP LỆ: 6/6 panel
```

Một lỗi tự tìm ra và đã sửa (commit `de030b2`): `@observe` mặc định capture tham số của hàm được
decorate, nên span `rag_retrieval` ban đầu gửi nguyên văn `message` lên Langfuse — mà
`data/sample_queries.jsonl` có email, số điện thoại và số thẻ thật. `run()` đã tắt capture sẵn vì
lý do này; span mới phải làm giống. Log được scrub nhưng trace thì không, nên PII có thể rò qua
đường trace mà `validate_logs.py` không phát hiện được. Khi có key, mở span `rag_retrieval` trên
Langfuse UI để xác nhận phần Input/Output trống.

Vòng hoàn thiện cuối áp dụng cùng nguyên tắc cho span gốc `chat_request`: đặt
`capture_input=False`, `capture_output=False`, đồng thời băm `session_id` trước khi gửi lên
Langfuse. Kiểm tra API xác nhận 28/28 trace sau bản sửa có automatic input rỗng.

## 6. Chuẩn bị vấn đáp (rubric B1)

**Trace và span khác nhau thế nào?** Trace là toàn bộ một request; span là một công đoạn bên
trong trace. Một trace ở đây có ba tầng: `chat_request` → generation → `rag_retrieval`. Metrics
nói cho biết *có* vấn đề, trace nói *ở đâu*, log nói *tại sao*.

**Vì sao cần correlation ID?** Metrics chỉ là số tổng hợp, không trỏ về request cụ thể. Correlation
ID là khóa chung giữa ba tầng: nó nằm trong trace metadata và trong mọi log line của cùng request,
nên từ một trace chậm có thể tìm ngay log line tương ứng để chứng minh root cause.

**Vì sao dùng label thay vì số version?** Label là con trỏ có thể trỏ lại: đổi `production` từ v1
sang v2 rồi rollback về v1 không cần sửa code hay deploy lại. Hard-code số version nghĩa là mỗi
lần rollback phải sửa code — chậm và rủi ro trong lúc đang có sự cố.

**`prompt_source` để làm gì?** Để trace không nói dối. Nếu Langfuse chết mà app vẫn chạy bằng
template local, trace phải ghi `local-fallback` chứ không được giả vờ đang dùng prompt managed.
Nếu không có trường này, một trace `local-v1` trông y hệt một trace lấy prompt thật.

**Vì sao retrieval phải có span riêng?** Nếu `retrieve()` chạy chung trong span generation thì
2.5 s của vector store bị cộng vào thời gian model. Nhìn waterfall sẽ tưởng model chậm và đi tối
ưu nhầm chỗ. Tách span là điều kiện để kết luận root cause có bằng chứng.

**Quality proxy ở đây là gì?** `_heuristic_quality` trong `app/agent.py` — một điểm 0–1 ước lượng
theo có tài liệu retrieval hay không, độ dài câu trả lời, mức trùng từ khóa với câu hỏi, và trừ
điểm nếu output lộ chuỗi `[REDACTED`. Nó là proxy chứ không phải đánh giá chất lượng thật, dùng
để phát hiện sụt giảm bất thường theo thời gian.
