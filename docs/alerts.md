# Alert và Runbook

Mỗi alert phải dựa trên triệu chứng người dùng hoặc SLO, không dựa trực tiếp vào tên implementation nội bộ.

## Alert 1

- Tên: High user-facing latency
- Severity: Critical
- SLI/SLO liên quan: `latency_p95_ms`; P95 không vượt quá 3000 ms trong 99.5% cửa sổ đo.
- Điều kiện và thời gian duy trì: `latency_p95_ms > 3000` liên tục trong 5 phút.
- Ảnh hưởng tới người dùng: Phần lớn request chậm rõ rệt; người dùng có thể chờ lâu hoặc gửi lại request.
- Ba bước kiểm tra đầu tiên:
  1. Xác nhận time range và so sánh P50/P95/P99 với traffic, error rate trên dashboard để loại trừ spike đơn lẻ.
  2. Mở các trace chậm nhất trong cùng khoảng thời gian, xác định span retrieval hay generation chiếm phần lớn latency.
  3. Dùng correlation ID của trace để tìm log `request_received`/`response_sent` hoặc `request_failed`, rồi kiểm tra feature, model và error type liên quan.
- Mitigation tạm thời: Giảm concurrency hoặc traffic vào feature bị ảnh hưởng; dùng fallback/cached response nếu có; rollback prompt label hoặc thay đổi gần nhất khi evidence chỉ ra liên quan.
- Điều kiện đóng alert: P95 trở lại không quá 3000 ms trong ít nhất 10 phút và không làm tăng error rate.
- Owner: Hoàng — Incident Lead

## Alert 2

- Tên: Elevated request error rate
- Severity: Critical
- SLI/SLO liên quan: `error_rate_pct`; error rate không vượt quá 2% trong 99% cửa sổ đo.
- Điều kiện và thời gian duy trì: `error_rate_pct > 2` liên tục trong 5 phút.
- Ảnh hưởng tới người dùng: Request không nhận được câu trả lời hợp lệ hoặc phải thử lại.
- Ba bước kiểm tra đầu tiên:
  1. Xác nhận mẫu số là số `request_received`, kiểm tra tổng request và breakdown `error_type` trên dashboard.
  2. Chọn error type tăng mạnh, mở trace thất bại tương ứng và xác định span cuối cùng trước lỗi.
  3. Tra correlation ID trong JSON log để lấy exception, feature, model và thời điểm cụ thể làm bằng chứng.
- Mitigation tạm thời: Rollback thay đổi gần nhất; cô lập dependency lỗi; chuyển sang fallback hoặc tạm tắt feature bị ảnh hưởng trong khi giữ health endpoint hoạt động.
- Điều kiện đóng alert: Error rate không vượt quá 2% trong ít nhất 10 phút với traffic thực tế.
- Owner: Hoàng — Incident Lead

## Alert 3

- Tên: Degraded answer quality
- Severity: Warning
- SLI/SLO liên quan: `quality_score_avg`; quality proxy trung bình phải từ 0.75 trong 95% cửa sổ đo.
- Điều kiện và thời gian duy trì: `quality_score_avg < 0.75` liên tục trong 15 phút.
- Ảnh hưởng tới người dùng: API vẫn trả lời nhưng câu trả lời có khả năng thiếu căn cứ hoặc ít liên quan.
- Ba bước kiểm tra đầu tiên:
  1. Xác nhận số lượng mẫu đủ lớn và kiểm tra quality theo feature để tránh kết luận từ một request đơn lẻ.
  2. So sánh trace theo `prompt_name`, `prompt_label`, `prompt_version` và model để xác định thay đổi trùng thời điểm suy giảm.
  3. Mở retrieval/generation span và log cùng correlation ID để kiểm tra tài liệu đầu vào, token và latency bất thường.
- Mitigation tạm thời: Rollback prompt label về baseline đã xác minh; chuyển sang model/fallback ổn định; giới hạn feature có quality thấp nếu cần.
- Điều kiện đóng alert: Quality trung bình đạt ít nhất 0.75 trong 30 phút và được xác nhận bằng tập query baseline.
- Owner: Hoàng — Incident Lead
