# 04. Thiết kế cơ sở dữ liệu từ yêu cầu hệ thống Chat (Chat System)

## 1. Phân tích yêu cầu nghiệp vụ
Hệ thống chat là một bài toán điển hình với đặc thù cực kỳ khắt khe về hiệu năng và khả năng mở rộng.
- **Tính năng cốt lõi**: Chat 1-1, Chat nhóm (Group Chat), trạng thái trực tuyến (Online/Offline), hiển thị tin nhắn chưa đọc (Unread messages), và tải lịch sử tin nhắn.
- **Đặc thù tải (Workload)**:
  - **Write-Heavy**: Lượng tin nhắn được sinh ra liên tục theo thời gian thực (real-time). Tỉ lệ Write có thể tương đương hoặc cao hơn Read.
  - **Read-Heavy (với độ trễ thấp)**: Khi người dùng mở ứng dụng, cần tải ngay danh sách hội thoại và tin nhắn gần nhất.
  - **Dữ liệu dạng Time-Series**: Tin nhắn không bao giờ bị cập nhật hoặc xóa thường xuyên (trừ tính năng thu hồi), chủ yếu là chèn mới (Append-only) và truy vấn theo dòng thời gian.

## 2. Xác định Entity và Relationship
Các thực thể cốt lõi trong hệ thống chat bao gồm:
1. **User**: Lưu thông tin người dùng.
2. **Conversation (Workspace/Channel)**: Đại diện cho một cuộc hội thoại (1-1 hoặc Group).
3. **Participant**: Thực thể trung gian lưu trữ trạng thái của một `User` trong một `Conversation` (chẳng hạn như `last_read_message_id`, thời gian tham gia).
4. **Message**: Nội dung tin nhắn, liên kết với `Conversation` và `User` (người gửi).

*Relationship*:
- `User` - `Participant` (1-N)
- `Conversation` - `Participant` (1-N)
- `Conversation` - `Message` (1-N)
- `User` - `Message` (1-N)

## 3. Thiết kế ERD

```mermaid
erDiagram
    USER ||--o{ PARTICIPANT : "tham gia"
    USER ||--o{ MESSAGE : "gửi"
    CONVERSATION ||--o{ PARTICIPANT : "bao gồm"
    CONVERSATION ||--o{ MESSAGE : "chứa"

    USER {
        bigint id PK
        varchar username
        timestamp created_at
    }

    CONVERSATION {
        bigint id PK
        varchar title
        varchar type "1-1, GROUP"
        timestamp created_at
    }

    PARTICIPANT {
        bigint conversation_id PK, FK
        bigint user_id PK, FK
        bigint last_read_message_id
        timestamp joined_at
    }

    MESSAGE {
        bigint id PK
        bigint conversation_id FK
        bigint sender_id FK
        text content
        timestamp created_at
    }
```

## 4. Chuẩn hóa (1NF → 3NF/BCNF)
Hệ thống được thiết kế đạt chuẩn 3NF:
- **1NF**: Các cột đều lưu giá trị nguyên thủy (atomic). Nội dung tin nhắn không chứa mảng hay object phức tạp chưa giải quyết.
- **2NF**: Không có phụ thuộc một phần. Bảng `Participant` sử dụng Composite Key (`conversation_id`, `user_id`) và các thuộc tính khác như `joined_at` hay `last_read_message_id` phụ thuộc hoàn toàn vào khóa chính này.
- **3NF**: Không có phụ thuộc bắc cầu. Tất cả thuộc tính non-key đều chỉ phụ thuộc vào khóa chính.
- *Lưu ý phi chuẩn hóa (Denormalization)*: Trong thực tế, bảng `Conversation` có thể lưu thêm `last_message_id` để tăng tốc độ lấy danh sách hội thoại gần nhất mà không cần JOIN với bảng `Message` để dùng hàm `MAX(id)`.

## 5. Xác định khóa chính, khóa ngoại
- **Khóa chính bảng User và Conversation**: Sử dụng `BigInt` (sequence) hoặc `UUIDv7` (để hỗ trợ sắp xếp theo thời gian và tránh đụng độ trong hệ thống phân tán).
- **Khóa chính bảng Message**: Tuyệt đối KHÔNG DÙNG Auto-increment (Serial) mặc định của cơ sở dữ liệu nếu hệ thống lớn. Giải pháp tốt nhất là **Snowflake ID** hoặc **TSID (Time-Sorted Unique Identifier)**.
  - *Lý do*: Snowflake ID có chứa timestamp, giúp sắp xếp tin nhắn theo thời gian trực tiếp bằng `id` mà không cần phụ thuộc vào cột `created_at`. Nó cũng hỗ trợ Distributed ID generation, dễ dàng Sharding.
- **Khóa ngoại**: Có thể bỏ qua `FOREIGN KEY` constraint ở bảng `Message` trong hệ thống tải cao (High-load system) để giảm chi phí kiểm tra toàn vẹn dữ liệu (Integrity Check) mỗi khi insert, chuyển trách nhiệm này sang Application Level.

## 6. Thiết kế index
- **Bảng Message**:
  - `Index (conversation_id, id DESC)`: Để lấy danh sách tin nhắn mới nhất của một hội thoại bằng **Cursor-based Pagination**. Đây là index quan trọng nhất.
- **Bảng Participant**:
  - `Index (user_id)`: Để nhanh chóng lấy danh sách các hội thoại mà một người dùng đang tham gia.
- **Bảng Conversation**:
  - Partial Index cho các nhóm công khai hoặc index trên `last_message_time` (nếu dùng phi chuẩn hóa) để sắp xếp hộp thư.

## 7. Thiết kế transaction
- Việc gửi tin nhắn chủ yếu là `INSERT` nên ít gây ra xung đột (Lock contention).
- Khi đánh dấu "đã đọc" tin nhắn (cập nhật `last_read_message_id` trong `Participant`), cần cẩn trọng vì nếu người dùng lướt nhanh có thể sinh ra nhiều `UPDATE` liên tục.
- **Concurrency Control**: Sử dụng *Eventual Consistency* (Nhất quán cuối) kết hợp với Message Queue (như Kafka) để batch cập nhật trạng thái "đã đọc" thay vì mở Transaction cập nhật trực tiếp đồng bộ (Synchronous).

## 8. Thiết kế cache
Hệ thống Chat phụ thuộc lớn vào Cache (chẳng hạn Redis):
- **User Session & Online Status**: Dùng Redis Key-Value (`user:status:{id}`) với TTL hoặc Websocket Session tracking.
- **Recent Messages**: Cache lại 50 tin nhắn gần nhất của những hội thoại đang active bằng cấu trúc dữ liệu `Redis List` hoặc `Sorted Set`. Khi người dùng mở app, lấy từ Redis trước.
- **Conversation List**: Cache lại danh sách Channel/Hội thoại của User.

## 9. Thiết kế phân vùng / Sharding
Dữ liệu của hệ thống Chat phình to rất nhanh (hàng tỷ bản ghi mỗi tháng).
- **Table Partitioning (PostgreSQL)**: Partition bảng `Message` theo thời gian (ví dụ: chia theo mỗi tháng `RANGE (created_at)`). Điều này giúp `DROP` hoặc Archive dữ liệu cũ cực kỳ nhanh.
- **Database Sharding**: Phân mảnh cơ sở dữ liệu. Có thể shard theo `conversation_id` (tất cả tin nhắn của 1 hội thoại nằm trên 1 shard). Điều này tối ưu cho việc đọc lịch sử tin nhắn.
  - *Vấn đề*: Nếu một hội thoại quá lớn (Super Group), có thể bị Hotspot. Lúc này cần chiến lược Sharding kết hợp (ví dụ: `hash(conversation_id) + month`).

## 10. Các lỗi thiết kế thường gặp
- **Sử dụng Offset-based Pagination**: Dùng `LIMIT` và `OFFSET` để tải tin nhắn cũ. Khi `OFFSET` lớn, DB phải quét qua nhiều bản ghi gây chậm. *Khắc phục*: Dùng Cursor-based Pagination (`WHERE id < last_id ORDER BY id DESC LIMIT 50`).
- **Poll Database liên tục**: Client gọi API liên tục mỗi giây để xem có tin nhắn mới không. *Khắc phục*: Dùng WebSocket hoặc Server-Sent Events (SSE) để push.
- **Cập nhật Unread Count bằng `COUNT()` realtime**: Hàm `COUNT(*)` rất đắt đỏ. *Khắc phục*: Dùng counter duy trì riêng (Redis hoặc cột đếm trong DB).

## 11. Trade-offs
- **Relational DB (PostgreSQL) vs NoSQL (Cassandra / ScyllaDB / DynamoDB)**:
  - *PostgreSQL*: Tốt cho giai đoạn đầu, dễ maintain, Transaction ACID hỗ trợ tính chính xác của thanh toán hoặc billing trong chat. Yếu điểm: Scale-out khó.
  - *Cassandra / ScyllaDB*: (Kiến trúc mà Discord, WhatsApp sử dụng) Cực kỳ mạnh trong việc ghi luồng dữ liệu Time-series lớn. *Trade-off*: Tính nhất quán lỏng lẻo hơn (Eventual Consistency), khó query các nghiệp vụ phức tạp (như JOIN).

## 12. Triển khai PostgreSQL
Dưới đây là Script DDL và dữ liệu mẫu, áp dụng Partitioning cơ bản trên bảng `Message`.

```sql
-- Kích hoạt extension nếu dùng UUID
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- Bảng User
CREATE TABLE users (
    id BIGINT PRIMARY KEY,
    username VARCHAR(50) NOT NULL UNIQUE,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- Bảng Conversation
CREATE TABLE conversations (
    id BIGINT PRIMARY KEY,
    title VARCHAR(100),
    type VARCHAR(20) NOT NULL CHECK (type IN ('DIRECT', 'GROUP')),
    last_message_id BIGINT,
    updated_at TIMESTAMPTZ DEFAULT NOW(),
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- Bảng Participant (N-N)
CREATE TABLE participants (
    conversation_id BIGINT NOT NULL,
    user_id BIGINT NOT NULL,
    last_read_message_id BIGINT DEFAULT 0,
    joined_at TIMESTAMPTZ DEFAULT NOW(),
    PRIMARY KEY (conversation_id, user_id),
    CONSTRAINT fk_participant_conversation FOREIGN KEY (conversation_id) REFERENCES conversations(id),
    CONSTRAINT fk_participant_user FOREIGN KEY (user_id) REFERENCES users(id)
);
CREATE INDEX idx_participants_user_id ON participants(user_id);

-- Bảng Message (Sử dụng Table Partitioning theo Range thời gian)
CREATE TABLE messages (
    id BIGINT NOT NULL, -- Sinh ra từ Snowflake (Application Layer)
    conversation_id BIGINT NOT NULL,
    sender_id BIGINT NOT NULL,
    content TEXT NOT NULL,
    created_at TIMESTAMPTZ DEFAULT NOW()
) PARTITION BY RANGE (created_at);

-- Tạo Partition cho tháng 07/2026
CREATE TABLE messages_y2026m07 PARTITION OF messages
    FOR VALUES FROM ('2026-07-01') TO ('2026-08-01');

-- Tạo Partition cho tháng 08/2026
CREATE TABLE messages_y2026m08 PARTITION OF messages
    FOR VALUES FROM ('2026-08-01') TO ('2026-09-01');

-- Index quan trọng nhất để tối ưu Cursor-based Pagination
CREATE INDEX idx_messages_conv_id ON messages(conversation_id, id DESC);

-- Dữ liệu mẫu (Snowflake ID mô phỏng)
INSERT INTO users (id, username) VALUES 
(1, 'alice'), (2, 'bob'), (3, 'charlie');

INSERT INTO conversations (id, title, type) VALUES 
(1001, 'Alice and Bob', 'DIRECT'),
(1002, 'Engineering Team', 'GROUP');

INSERT INTO participants (conversation_id, user_id) VALUES 
(1001, 1), (1001, 2),
(1002, 1), (1002, 2), (1002, 3);

INSERT INTO messages (id, conversation_id, sender_id, content, created_at) VALUES 
(1651829381923, 1001, 1, 'Hello Bob!', '2026-07-14 10:00:00'),
(1651829381955, 1001, 2, 'Hi Alice, how are you?', '2026-07-14 10:01:00');
```
