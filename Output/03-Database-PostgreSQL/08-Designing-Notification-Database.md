# Chương 08: Thiết kế Cơ sở dữ liệu cho Hệ thống Notification (Designing Notification Database)

## 1. Problem Context (Bối cảnh Vấn đề)
Trong các hệ thống Enterprise hoặc Mạng xã hội, tính năng thông báo (Notification) tạo ra một lượng tải (load) khổng lồ. Vấn đề phát sinh khi thiết kế một bảng `notifications` đơn giản để lưu trữ cả thông báo cá nhân (1-to-1) và thông báo hệ thống/broadcast (1-to-N). Khi hệ thống có hàng triệu người dùng, việc gửi một thông báo broadcast (ví dụ: "Bảo trì hệ thống") đòi hỏi hàng triệu lệnh `INSERT`. Hơn nữa, việc truy vấn các thông báo chưa đọc (`is_read = false`) trở nên cực kỳ chậm do bảng phình to nhanh chóng (Table Bloat) và phân mảnh chỉ mục.

## 2. Problematic Code/Config
```sql
-- Thiết kế Anti-pattern phổ biến
CREATE TABLE notifications (
    id BIGSERIAL PRIMARY KEY,
    user_id BIGINT NOT NULL,
    message TEXT NOT NULL,
    is_read BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_notifications_user_id ON notifications(user_id);

-- Gây ra Write Amplification khi gửi Broadcast notification
-- (Phải thực hiện 1 triệu bản ghi INSERT cho 1 triệu User)
INSERT INTO notifications (user_id, message) 
SELECT id, 'Hệ thống sẽ bảo trì vào 12h đêm nay' FROM users;
```

## 3. Root Cause Analysis
* **Write Amplification (Khuếch đại Ghi)**: Mô hình "Push" thuần túy yêu cầu O(N) thao tác ghi cho một thông báo gửi tới N người dùng, gây thắt cổ chai I/O trên đĩa cứng và cạn kiệt kết nối database.
* **Data Redundancy (Dư thừa dữ liệu)**: Nội dung chuỗi văn bản của thông báo (cột `message`) được lặp lại hàng triệu lần, làm tăng vọt dung lượng lưu trữ (Storage) và giảm hiệu quả của Buffer Cache trong RAM.
* **Index Bloat & Inefficient Queries**: Truy vấn đếm số lượng thông báo chưa đọc `SELECT count(*) FROM notifications WHERE user_id = ? AND is_read = false` yêu cầu quét qua một lượng lớn dữ liệu lịch sử đã đọc nếu Index không được tối ưu, dẫn đến suy giảm hiệu năng (Performance degradation).
* **Lack of Data Lifecycle Management (Thiếu quản lý vòng đời dữ liệu)**: Bảng không được thiết kế Partitioning, dẫn đến việc xóa (DELETE) các thông báo cũ gây ra hiện tượng phân mảnh (Vacuum overhead/Dead tuples).

## 4. Proposed Solutions
* **Tách biệt Template và Inbox (Push/Pull Hybrid)**: Lưu trữ nội dung thông báo vào bảng `notification_templates` (Push 1 lần) và chỉ lưu liên kết hoặc trạng thái đọc trong bảng `user_notifications`.
* **Sử dụng Partial Index**: Chỉ đánh chỉ mục cho những thông báo chưa đọc để giảm kích thước Index, tối ưu RAM và tăng tốc độ quét Index.
* **Table Partitioning (Phân vùng bảng)**: Áp dụng Range Partitioning theo thời gian (ví dụ theo tháng) để dễ dàng dọn dẹp dữ liệu cũ (Data Retention) thông qua thao tác `DROP TABLE` thay vì `DELETE` tốn kém.
* **Cơ chế Pull cho Broadcast**: Các thông báo toàn hệ thống không cần tạo bản ghi cho từng user, mà chỉ cần lưu thời điểm user đọc thông báo Broadcast cuối cùng.

## 5. Solution Implementation
```sql
-- 1. Bảng lưu trữ nội dung thông báo (Template) - Tránh dư thừa dữ liệu
CREATE TABLE notification_templates (
    id BIGSERIAL PRIMARY KEY,
    type VARCHAR(50) NOT NULL, -- VD: 'SYSTEM', 'PROMOTION', 'PERSONAL'
    content JSONB NOT NULL,    -- Hỗ trợ đa ngôn ngữ và data phong phú
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- 2. Bảng Inbox của người dùng với Range Partitioning theo thời gian
CREATE TABLE user_notifications (
    id BIGSERIAL,
    user_id BIGINT NOT NULL,
    template_id BIGINT NOT NULL,
    is_read BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    -- Ràng buộc khóa chính phải bao gồm cột partition key
    PRIMARY KEY (id, created_at),
    CONSTRAINT fk_template FOREIGN KEY (template_id) REFERENCES notification_templates(id)
) PARTITION BY RANGE (created_at);

-- Tạo Partition cho tháng hiện tại và các tháng tiếp theo
CREATE TABLE user_notifications_y2023m10 PARTITION OF user_notifications
    FOR VALUES FROM ('2023-10-01') TO ('2023-11-01');
CREATE TABLE user_notifications_y2023m11 PARTITION OF user_notifications
    FOR VALUES FROM ('2023-11-01') TO ('2023-12-01');

-- 3. Partial Index: Chỉ lập chỉ mục các thông báo CHƯA ĐỌC
-- Giảm kích thước B-Tree index xuống 90-95%, query tốc độ cực cao
CREATE INDEX idx_user_notif_unread 
ON user_notifications (user_id) 
WHERE is_read = FALSE;

-- 4. Bảng lưu trạng thái đọc Broadcast của User (Mô hình Pull)
CREATE TABLE user_broadcast_reads (
    user_id BIGINT PRIMARY KEY,
    last_read_template_id BIGINT NOT NULL
);
```

## 6. Trade-offs (Ưu/Nhược điểm)
| Giải pháp | Ưu điểm | Nhược điểm |
| --- | --- | --- |
| **Partial Index** | Kích thước Index siêu nhỏ (chỉ chứa record `is_read=false`), query badge counter cực nhanh. | Không hỗ trợ tối ưu query tìm kiếm lịch sử thông báo "đã đọc". |
| **Table Partitioning** | Quản lý vòng đời dữ liệu (Retention) O(1) qua lệnh `DROP PARTITION`, không sinh rác (dead tuples). | Tăng độ phức tạp quản trị (phải có process tự động tạo partition mới hàng tháng). |
| **Tách bảng Template** | Giảm thiểu I/O write, tiết kiệm storage, dễ dàng cache template qua Redis. | Truy vấn yêu cầu phép `JOIN` giữa 2 bảng, tăng CPU overhead nhẹ khi đọc. |
| **Pull Model (Broadcast)** | Giải quyết triệt để O(N) writes. Chỉ cần 1 bản ghi INSERT cho 1 triệu người dùng. | Logic trên Application (Backend) phức tạp hơn khi kết hợp hiển thị thông báo Pull và Push. |

## 7. Best Practices (Thực hành chuẩn)
* **Event-Driven Architecture**: Đẩy các tác vụ tạo thông báo vào Message Broker (như Kafka hoặc RabbitMQ) để xử lý bất đồng bộ (Asynchronous processing) thay vì ghi trực tiếp vào Database trên luồng API request chính.
* **Notification Aggregation**: Nhóm các thông báo tương tự (ví dụ: "A, B và 3 người khác đã thích bài viết của bạn") trong một khoảng thời gian (Time window) trước khi flush xuống DB để giảm số lượng record.
* **Data Retention Policy**: Mặc định chỉ giữ thông báo cá nhân trong khoảng 30-90 ngày. Thiết lập Cronjob định kỳ (hoặc `pg_cron`) để tự động `DROP` các partition đã hết hạn.
* **Caching Badge Counter**: Lưu trữ "Unread count" trong Redis (sử dụng `HINCRBY`) để cung cấp dữ liệu tức thì cho Frontend thay vì liên tục chạy truy vấn `COUNT(*)` trực tiếp vào PostgreSQL.
