# 20. Architecture Decision Records (ADR)

## 1. Problem Context (Bối cảnh Vấn đề)
Trong các dự án phần mềm doanh nghiệp (enterprise software) có tuổi đời kéo dài nhiều năm, kiến trúc hệ thống liên tục tiến hóa và thay đổi. Tuy nhiên, sau 6 tháng hoặc 1 năm, các kỹ sư phần mềm thường không thể nhớ lý do tại sao một quyết định kỹ thuật được đưa ra (ví dụ: tại sao chọn Kafka thay vì RabbitMQ, tại sao sử dụng PostgreSQL thay vì MongoDB). Sự thiếu hụt tài liệu dẫn đến hiện tượng "Tribal Knowledge" (kiến thức truyền miệng), làm tăng thời gian onboarding nhân sự mới và dẫn đến những cuộc tranh luận lặp đi lặp lại về các thiết kế cũ.

## 2. Problematic Code/Config
Sự cố không nằm ở một đoạn mã cụ thể, mà ở cách đội ngũ lưu trữ quyết định kiến trúc:
```text
- Các quyết định kiến trúc nằm rải rác trong các tin nhắn Slack, email, hoặc Google Docs.
- Wiki (Confluence/Notion) không đồng bộ với source code hiện tại.
- Lịch sử commit Git chứa thông báo lỗi thay vì bối cảnh của quyết định (e.g., "Add Kafka config").
```

## 3. Root Cause Analysis
- **Thiếu cấu trúc lưu trữ chuẩn hóa (Lack of standardized documentation structure):** Không có quy định bắt buộc về việc ghi nhận bối cảnh (context), các lựa chọn thay thế (alternatives) và hậu quả (consequences) của một quyết định kỹ thuật.
- **Tài liệu tách rời khỏi mã nguồn (Separation of code and documentation):** Khi tài liệu nằm ở các hệ thống Wiki bên ngoài, các kỹ sư thường quên cập nhật chúng khi thay đổi mã nguồn.
- **Tính có thể thay đổi của Wiki (Mutability of Wiki):** Các trang Wiki thường bị ghi đè theo thời gian, làm mất đi tính lịch sử và không thể phản ánh chính xác lý do tại thời điểm quyết định được đưa ra.

## 4. Proposed Solutions
1. **Sử dụng Architecture Decision Records (ADRs):** Lưu trữ các quyết định thiết kế quan trọng dưới dạng các tệp văn bản nhẹ (thường là Markdown) đặt cùng kho lưu trữ mã nguồn (source code repository).
2. **Sử dụng công cụ quản lý ADR:** Sử dụng các CLI tools (như `adr-tools`) để tự động hóa việc tạo và đánh chỉ mục các bản ghi ADR.

## 5. Solution Implementation
**Bước 1: Khởi tạo thư mục ADR trong Project Repository**
Chạy lệnh sử dụng công cụ `adr-tools`:
```bash
adr init docs/architecture/decisions
```

**Bước 2: Viết một Architecture Decision Record (ADR) mẫu (Chuẩn Michael Nygard)**
Tạo tệp `docs/architecture/decisions/0001-use-kafka-for-event-streaming.md`:

```markdown
# 1. Sử dụng Kafka cho Hệ thống Event Streaming

Date: 2023-10-15

## Status (Trạng thái)
Accepted (Đã được chấp thuận)

## Context (Bối cảnh)
Hệ thống microservices hiện tại sử dụng HTTP/REST đồng bộ để giao tiếp, gây ra tình trạng thắt cổ chai (bottleneck) và lỗi dây chuyền (cascading failures) khi hệ thống chịu tải cao. Chúng ta cần một giải pháp giao tiếp bất đồng bộ thông qua một Message Broker mạnh mẽ.

## Decision (Quyết định)
Chúng ta sẽ sử dụng Apache Kafka làm xương sống cho nền tảng giao tiếp bằng sự kiện (Event-driven communication).
Các lựa chọn đã xem xét:
- **RabbitMQ**: Không đủ khả năng lưu trữ sự kiện dài hạn (event retention) để hỗ trợ Event Sourcing.
- **AWS SQS**: Gắn chặt vào hệ sinh thái AWS (Vendor lock-in), khó triển khai on-premise cho khách hàng đặc thù.

## Consequences (Hậu quả)
- **Tích cực (Positive):** Khả năng mở rộng tốt, thông lượng cao, hỗ trợ Event Sourcing và Replay Message.
- **Tiêu cực (Negative):** Tăng độ phức tạp của hệ thống (operational complexity). Đội ngũ DevOps cần học cách vận hành ZooKeeper/KRaft và Kafka Cluster.
```

## 6. Trade-offs (Ưu/Nhược điểm)

| Tiêu chí (Criteria) | Lợi ích (Pros) | Hạn chế (Cons) |
| --- | --- | --- |
| **Bảo trì (Maintainability)** | Tài liệu đi liền với source code, luôn được version-control qua Git. | Tốn thời gian viết và review ban đầu. |
| **Tính bất biến (Immutability)** | Quyết định đã duyệt sẽ không thay đổi (Chỉ thêm ADR mới để thay thế). | Đôi khi tạo ra quá nhiều tệp tin nếu lạm dụng để ghi mọi quyết định nhỏ. |
| **Onboarding** | Nhân sự mới dễ dàng đọc lịch sử thay đổi kiến trúc và hiểu lý do. | Yêu cầu kỷ luật cao từ cả đội ngũ để duy trì việc viết ADR. |
| **Review Process** | Được review chặt chẽ cùng với Pull Request (PR). | - |

## 7. Best Practices (Thực hành chuẩn)
1. **Lưu trữ cùng Source Code (Proximity):** Đặt thư mục `docs/adr` trực tiếp bên trong Git repository để ADR và mã nguồn phát triển đồng thời.
2. **Đừng thay đổi ADR đã cũ (Immutability):** Khi cần thay đổi thiết kế, không sửa ADR cũ. Hãy tạo một ADR mới (ví dụ: `0005-replace-kafka-with-pulsar.md`) và cập nhật trạng thái của ADR cũ thành "Superseded" (Bị thay thế).
3. **Đánh số thứ tự liên tiếp (Sequential Numbering):** Đặt tên tệp theo định dạng số liên tiếp (`0001-...`, `0002-...`) để tạo một cuốn nhật ký lịch sử kiến trúc.
4. **Viết ngắn gọn, tập trung vào "Tại sao" (Focus on "Why"):** Đừng biến ADR thành tài liệu hướng dẫn kỹ thuật chi tiết. Hãy giải thích tại sao quyết định được đưa ra, các lựa chọn thay thế là gì và lý do chúng bị loại bỏ.
5. **Gắn với Pull Request:** Bất kỳ thay đổi hệ thống lớn nào cũng phải đi kèm một ADR trong PR để thảo luận trước khi bắt tay vào code.
