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

## 2. Số liệu practice đo được (chưa có Langfuse key)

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

## 4. Kết quả thao tác trên Langfuse

Đã thực hiện đủ vòng. Trạng thái chốt: `baseline` → v1, `candidate` → v2, `production` → v1.

| Bước | Label / version | Trace ID | tokens_in |
|---|---|---|---|
| Chạy với baseline | `baseline` / v1 | `18f5e93ad4f09afc4e0b00f83c1eb8a6` | 35 |
| Chạy với candidate | `candidate` / v2 | `fa183892926792bfdf055e29b1b45d06` | 55 |
| Rollout `production` → v2 | `production` / v2 | `9052d2eb943b65080e1de7b472cde5dd` | 55 |
| Rollback `production` → v1 | `production` / v1 | `3ff0d530672725599cc0167d64a0129b` | 35 |
| Xác nhận trạng thái chốt | `production` / v1 | `bfce421b8e377a7c577430434ef48aa2` | 35 |

Cả năm trace đều có `prompt_source=langfuse`. Tổng 33 trace trong project.

Cùng một input chạy qua cả hai label, nên `tokens_in` đổi 35 ↔ 55 là bằng chứng nội dung prompt
thực sự khác nhau chứ không chỉ nhãn đổi.

### Ba cái bẫy gặp phải

**Cache prompt 60 giây.** `resolve_prompt` đặt `cache_ttl_seconds=60` và đọc label từ biến môi
trường. Sau mỗi lần đổi `.env` hoặc đổi label phải restart process hoặc chờ hơn 60 giây, nếu
không sẽ ghi nhận trace của version cũ. Cách xử lý đã dùng: mỗi bước chạy trong một process riêng
để cache luôn rỗng.

**`create_prompt` không ghi đè.** Gọi `create_prompt` với cùng một tên luôn tạo version **mới**,
và danh sách label truyền vào bị kéo sang version mới đó. Chạy lại script setup lần thứ hai đã âm
thầm tạo v3/v4 trùng nội dung với v1/v2 rồi kéo `baseline`/`production` sang v3 và `candidate`
sang v4. Phát hiện được vì evidence 05 in ra label/version của từng trace và thấy `production/v3`.
Langfuse không cho xoá version qua API, nên v3/v4 được giữ nguyên, không gắn label và không dùng
làm evidence.

**Rate limit của Admin API.** `GET /api/public/traces/{id}` giới hạn 15 request mỗi phút. Đọc
nhiều trace phải đi qua endpoint `observations` có phân trang, không lặp `trace.get` từng cái —
đó là lý do `scripts/check_trace_pii.py` được viết theo hướng phân trang.

### Cách xác nhận một trace là evidence hợp lệ

Mở metadata, `prompt_source` phải bằng `langfuse`. `local` nghĩa là chưa bật key,
`local-fallback` nghĩa là có key nhưng fetch prompt lỗi (sai name/label/host).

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
Đây chính là giá trị được đẩy vào trace metadata trong `_handle_chat`.

Sau khi có Langfuse key, chuỗi này đã được đóng lại bằng dữ liệu thật: trace
`5aaa6a70d40f68161b21156fea394be3` có `metadata.correlation_id = req-19b85ce3` và tag
`cid:req-19b85ce3`, tra đúng ra hai log line của request đó trong `data/logs.jsonl`. Chi tiết ở
`evidence/06-trace-waterfall.txt` và mục 6 của `REPORT.md`.

Trạng thái toàn hệ thống hiện tại:

```text
python -m pytest -q                  -> 31 passed
python scripts/validate_logs.py      -> Estimated Score: 100/100, PII leaks 0
python scripts/validate_dashboard.py -> HỢP LỆ: 6/6 panel
python scripts/check_trace_pii.py    -> SẠCH, 0 rò trên 33 trace
```

## 6. Sự cố rò PII qua đường trace

Đây là phần đáng kể nhất của vai trò này, và là thứ `validate_logs.py` không bao giờ bắt được.

`@observe` của Langfuse **mặc định capture tham số** của hàm được decorate. `LabAgent.run` đã có
sẵn `capture_input=False, capture_output=False` đúng vì lý do này, nhưng mỗi span mới thêm vào
đều phải tự nhớ. Đã mắc lỗi này **hai lần**:

| Span | Commit sửa | Hậu quả |
|---|---|---|
| `rag_retrieval` | `de030b2` | Bắt được trước khi có key nên chưa gửi gì lên Langfuse |
| `chat_request` | `28da0a4` | Đã gửi thật — 9 trace chứa email, số điện thoại, số thẻ |

Nội dung rò thực tế:

```text
chat_request | input = {'args': [{'user_id': 'u01', 'session_id': 's01', 'feature': 'qa',
               'message': 'What is your refund policy? My email is student@vinuni.edu.vn'}, ...
```

Ba việc đã làm để đóng sự cố:

1. **Sửa nguồn rò** — tắt capture trên `chat_request`. Kiểm chứng bằng một request chứa đủ ba
   loại PII: cả ba span đều `input=None`, trong khi log vẫn ghi đủ và đã redact.
2. **Xoá dữ liệu đã nhiễm** — sửa code không làm sạch dữ liệu đã gửi đi. 9 trace nhiễm đã bị xoá
   bằng `client.api.trace.delete_multiple`. Con số là 9 chứ không phải 6 như lần quét đầu: lần đó
   giới hạn `--limit 40` nên bỏ sót 3 trace từ lượt chạy sớm hơn.
3. **Thêm công cụ chặn tái phát** — `scripts/check_trace_pii.py` quét input/output của span trên
   Langfuse, dùng lại đúng `PII_PATTERNS` của app để hai lớp kiểm tra không lệch định nghĩa, exit
   code 1 nếu còn PII. Chạy trước khi nộp.

Bằng chứng đầy đủ ở `evidence/13-trace-pii-scan.txt`.

## 7. Chuẩn bị vấn đáp (rubric B1)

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

**Log đã redact PII rồi thì trace có cần lo không?** Có, và đây là chỗ dễ mất điểm nhất. Redaction
nằm ở processor của structlog nên chỉ bảo vệ `data/logs.jsonl`. Trace đi đường khác: `@observe`
capture thẳng tham số hàm và gửi lên Langfuse, không qua processor nào. Nhóm đã thực sự rò email,
số điện thoại và số thẻ qua đường này trong 9 trace. `validate_logs.py` vẫn báo 100/100 suốt thời
gian đó vì nó chỉ soi file log. Vì vậy phải có kiểm tra riêng cho trace —
`scripts/check_trace_pii.py`.

**Vì sao `@observe` không đặt thẳng lên route FastAPI?** Decorator viết lại signature nên FastAPI
không còn nhận ra `body` là request body và trả `422` cho mọi request. Span gốc vì thế nằm trên
hàm phụ `_handle_chat`, còn route giữ nguyên signature.

**Nếu Langfuse chết giữa lúc đang chạy production thì sao?** App vẫn phục vụ được: `resolve_prompt`
bắt exception và rơi về template local, trace ghi `prompt_source=local-fallback` kèm
`prompt_fetch_error`. Tức là mất khả năng quan sát chứ không mất dịch vụ, và bản thân việc mất
quan sát đó cũng được ghi lại chứ không im lặng.

## 8. Bàn giao cho người chụp ảnh evidence

Toàn bộ dữ liệu đã có ở dạng text trong `submission/evidence/`. Phần còn thiếu là ảnh chụp màn
hình Langfuse UI. Project: `https://us.cloud.langfuse.com/project/cmsog361b001nad0ixiuwxso7`

| Ảnh cần chụp | Mở ở đâu | Trong ảnh phải thấy |
|---|---|---|
| `05-trace-list.png` | Tab **Tracing → Traces** | Danh sách ≥10 trace, cột thời gian |
| `06-trace-waterfall.png` | [trace `5aaa6a70…`](https://us.cloud.langfuse.com/project/cmsog361b001nad0ixiuwxso7/traces/5aaa6a70d40f68161b21156fea394be3) | Waterfall mở rộng, thấy `rag_retrieval` 2501 ms so với tổng 2653 ms |
| `07-prompt-v1-trace.png` | [trace `18f5e93a…`](https://us.cloud.langfuse.com/project/cmsog361b001nad0ixiuwxso7/traces/18f5e93ad4f09afc4e0b00f83c1eb8a6) | Metadata: `prompt_label=baseline`, `prompt_version=1`, `prompt_source=langfuse` |
| `08-prompt-v2-trace.png` | [trace `fa183892…`](https://us.cloud.langfuse.com/project/cmsog361b001nad0ixiuwxso7/traces/fa183892926792bfdf055e29b1b45d06) | Metadata: `prompt_label=candidate`, `prompt_version=2` |
| `09-prompt-rollback.png` | Tab **Prompts → day13-chat** | Danh sách version và label đang gắn: `baseline`+`production` ở v1, `candidate` ở v2 |

Nếu muốn ảnh rollback thuyết phục hơn, chụp thêm hai trace `9052d2eb…` (production/v2, trước
rollback) và `3ff0d530…` (production/v1, sau rollback) đặt cạnh nhau — cùng label, khác version.

Các file `.txt` tương ứng vẫn nên giữ lại: chúng chứa trace ID và metadata dạng chữ, kiểm chứng
được bằng cách tra ngược trên Langfuse, trong khi ảnh thì không copy-paste được.
