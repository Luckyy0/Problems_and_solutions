# 03. Design Database From Booking System Requirements (Thiết kế cơ sở dữ liệu cho Hệ thống Đặt chỗ)

## 1. Phân tích yêu cầu nghiệp vụ
**Bài toán:** Xây dựng một hệ thống đặt chỗ (Booking System) điển hình như đặt phòng khách sạn, vé sự kiện, nơi người dùng có thể tìm kiếm lịch trống, đặt chỗ và thanh toán.

**Đặc thù tải (Workload Characteristics):**
- **Read-heavy:** Số lượng thao tác tìm kiếm chỗ trống, xem chi tiết phòng luôn vượt trội so với thao tác đặt chỗ thực tế (tỷ lệ Read/Write thường là 100:1).
- **Tính toàn vẹn dữ liệu cực cao (High Consistency):** Tránh hiện tượng **Overbooking** (đặt lố) và **Double-booking** (đặt trùng). Không thể cho phép hai người cùng đặt thành công một phòng trong một khoảng thời gian.
- **Write-bursts (Spikes):** Trong các đợt flash sale, kỳ nghỉ, lượng ghi (đặt chỗ) tăng đột biến trong thời gian ngắn.

## 2. Xác định Entity và Relationship
Các thực thể cốt lõi trong hệ thống đặt phòng bao gồm:
- **User:** Lưu trữ thông tin người dùng.
- **Hotel:** Thông tin cơ bản về khách sạn hoặc địa điểm.
- **RoomType:** Hạng phòng (Standard, Suite), giá cơ bản.
- **Room:** Căn phòng thực tế thuộc về một khách sạn và một loại phòng (ví dụ: Phòng 101).
- **Booking:** Lưu thông tin chung của một lần đặt phòng.
- **BookingLineItem:** Chi tiết việc đặt một phòng cụ thể trong một dải thời gian cụ thể (Check-in, Check-out).
- **Payment:** Lịch sử giao dịch thanh toán.

## 3. Thiết kế ERD
```mermaid
erDiagram
    USER ||--o{ BOOKING : places
    HOTEL ||--|{ ROOM_TYPE : "has"
    ROOM_TYPE ||--|{ ROOM : "contains"
    HOTEL ||--|{ ROOM : "owns"
    BOOKING ||--|{ BOOKING_LINE_ITEM : "contains"
    ROOM ||--o{ BOOKING_LINE_ITEM : "booked_in"
    BOOKING ||--o{ PAYMENT : "paid_via"

    USER {
        bigint id PK
        varchar email
    }
    HOTEL {
        bigint id PK
        varchar name
    }
    ROOM_TYPE {
        bigint id PK
        bigint hotel_id FK
        varchar name
        numeric base_price
    }
    ROOM {
        bigint id PK
        bigint room_type_id FK
        bigint hotel_id FK
        varchar room_number
    }
    BOOKING {
        uuid id PK
        bigint user_id FK
        varchar status
        timestamp created_at
    }
    BOOKING_LINE_ITEM {
        uuid id PK
        uuid booking_id FK
        bigint room_id FK
        date check_in
        date check_out
    }
    PAYMENT {
        uuid id PK
        uuid booking_id FK
        varchar status
    }
```

## 4. Chuẩn hóa (1NF → 3NF/BCNF)
- **1NF:** Tách riêng danh sách phòng đặt thành bảng độc lập `BookingLineItem`, không dùng cột dạng mảng trong `Booking`.
- **2NF:** Mọi thuộc tính trong bảng đều phụ thuộc hoàn toàn vào khóa chính, không phụ thuộc một phần.
- **3NF/BCNF:** Không lưu thuộc tính phụ thuộc bắc cầu. Thay vì lưu tên khách sạn trực tiếp vào bảng `Room`, chỉ sử dụng khóa ngoại `hotel_id`.
- **Denormalization hợp lý:** Trong thực tế, giá phòng (price) được lưu tĩnh (snapshot) ở bảng `BookingLineItem` khi đặt xong, vì nếu giá bảng `RoomType` cập nhật trong tương lai thì giá đơn hàng cũ cũng không bị ảnh hưởng.

## 5. Xác định khóa chính, khóa ngoại
- **UUIDv7 cho Booking và Giao dịch:** Sử dụng UUIDv7 thay vì UUIDv4 cho `Booking`, `BookingLineItem`, và `Payment` để đảm bảo định danh toàn cục trên máy chủ phân tán. UUIDv7 duy trì được thứ tự dựa trên thời gian, hạn chế việc phân mảnh index trên cây B-Tree.
- **BigInt cho Dữ liệu cấu hình:** Sử dụng BigInt tự tăng (Identity) cho các bảng cấu hình tĩnh như `Hotel`, `Room`, `RoomType`. Số lượng phòng và khách sạn tăng trưởng chậm, dùng BigInt giúp tiết kiệm bộ nhớ và JOIN nhanh.

## 6. Thiết kế index
- **B-Tree Index:** Chỉ mục B-Tree chuẩn được đánh trên các khóa ngoại `(hotel_id, room_type_id)` để cải thiện thời gian JOIN.
- **Partial Index:** Phục vụ các job xóa dữ liệu đặt chỗ rác (hết thời gian thanh toán) bằng cách quét nhanh qua trạng thái: `CREATE INDEX idx_pending_bookings ON bookings(created_at) WHERE status = 'PENDING';`
- **GiST Index:** Dành cho truy vấn kiểm tra thời gian trùng lắp (overlap query). Dùng chỉ mục GiST trên PostgreSQL kết hợp với cấu trúc dữ liệu mảng hoặc khoảng (`daterange`) để tìm các đơn đặt bị chồng lấn theo thời gian hiệu quả hơn các toán tử logic bình thường.

## 7. Thiết kế transaction
Vấn đề cốt lõi của concurrency ở đây là ngăn Double Booking.
- **Pessimistic Locking:** Sử dụng `SELECT FOR UPDATE` trên một bản ghi cụ thể trước khi thực hiện insert đơn đặt chỗ. Tuy nhiên, nó làm chậm hệ thống khi phải block quá nhiều row.
- **Exclusion Constraints (PostgreSQL):** Một giải pháp tối ưu cho Booking System là thiết lập **Exclusion Constraint** sử dụng toán tử `&&` (overlap) cho dải ngày, cho phép database engine từ chối thẳng các transaction chèn phòng bị trùng thời gian một cách nguyên tử mà không cần lock toàn bộ table. (Ví dụ: `EXCLUDE USING gist (room_id WITH =, daterange(check_in, check_out) WITH &&)`).
- **Isolation Level:** Sử dụng `REPEATABLE READ` hoặc cao hơn nếu tính toán thủ công lượng phòng tồn.

## 8. Thiết kế cache
Tải chủ yếu là đọc trạng thái phòng trống nên cần dùng **Redis** để giảm tải database.
- Cấu trúc: Lưu số lượng phòng (Inventory) còn lại bằng Redis Hash Key, ví dụ: `hotel:1:roomtype:2:availability` với mapping field là ngày `2026-08-01`, value là số phòng còn.
- Khi một user đang checkout hoặc đặt chỗ, gọi lệnh `HINCRBY` (trừ đi 1) trực tiếp trong Redis. Nếu Redis trả về số dương thì tiếp tục lưu database.
- Cần triển khai TTL (Time-To-Live) kết hợp phân tán (Redis Cluster) hoặc cache warmup trước mùa cao điểm.

## 9. Thiết kế phân vùng / Sharding
- **Table Partitioning (Phân mảnh bảng):** Bảng `Booking` và `Payment` phình to nhanh chóng, nên áp dụng `Partition By Range` dựa trên `created_at` (chia theo tháng hoặc năm). Bằng cách này, truy vấn lịch sử booking gần đây sẽ chỉ quét các partition mới. Dọn rác (archive) dễ dàng bằng cách rớt partition thay vì lệnh DELETE.
- **Database Sharding:** Ở quy mô ứng dụng toàn cầu như OTA, có thể shard dữ liệu chia ra nhiều node database sử dụng sharding key như `region_id` (vị trí địa lý).

## 10. Các lỗi thiết kế thường gặp
- **Dùng cột Status Boolean cho Availability:** Thay vì lưu check-in và check-out, thiết kế bảng `Room` có cột `is_available` chỉ cho biết phòng hiện tại. Điều này khiến hệ thống không thể hỗ trợ đặt phòng trong tương lai.
- **Quên thiết kế cơ chế nhả phòng (Release Inventory):** Khi user vào tạo đơn nhưng bỏ ngang không thanh toán, lượng booking vẫn chiếm slot database dẫn đến hết phòng thật nhưng doanh thu bằng không. Yêu cầu một hệ thống message queue (Kafka/RabbitMQ) chạy Job hủy đơn đặt sau 15 phút timeout.

## 11. Trade-offs
| Tiêu chí | RDBMS (PostgreSQL) Inventory | In-Memory (Redis) Inventory |
| --- | --- | --- |
| **Tính toàn vẹn (Consistency)** | Strong Consistency (ACID 100%). Không xảy ra overbooking. | Eventual Consistency. Dễ xảy ra sai số lượng nếu Cache sập. |
| **Hiệu suất (Performance)** | Thấp hơn, dễ dính lock timeout khi có hàng ngàn user bấm đặt. | Cực cao. Ghi và Đọc đều ở mức Microsecond. |
| **Mức độ phức tạp** | Rất thấp. | Cần cơ chế đồng bộ nền (Sync worker) hoặc CDC (Debezium). |

## 12. Triển khai PostgreSQL
Dưới đây là Script DDL ứng dụng `Exclusion Constraints` với `GiST` trong Postgres.

```sql
-- Kích hoạt extension cần thiết
CREATE EXTENSION IF NOT EXISTS btree_gist;

CREATE TABLE hotels (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name VARCHAR(255) NOT NULL
);

CREATE TABLE room_types (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    hotel_id BIGINT NOT NULL REFERENCES hotels(id),
    name VARCHAR(100) NOT NULL,
    base_price NUMERIC(10, 2) NOT NULL
);

CREATE TABLE rooms (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    hotel_id BIGINT NOT NULL REFERENCES hotels(id),
    room_type_id BIGINT NOT NULL REFERENCES room_types(id),
    room_number VARCHAR(50) NOT NULL
);

CREATE TABLE bookings (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id BIGINT NOT NULL,
    status VARCHAR(50) DEFAULT 'PENDING',
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE booking_line_items (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    booking_id UUID NOT NULL REFERENCES bookings(id),
    room_id BIGINT NOT NULL REFERENCES rooms(id),
    check_in DATE NOT NULL,
    check_out DATE NOT NULL,
    price_at_booking NUMERIC(10, 2) NOT NULL,
    
    -- Constraint tối thượng chống Overbooking
    CONSTRAINT prevent_double_booking EXCLUDE USING gist (
        room_id WITH =, 
        daterange(check_in, check_out, '[)') WITH &&
    )
);

-- Dữ liệu mẫu
INSERT INTO hotels(name) VALUES ('Seaside Resort');
INSERT INTO room_types(hotel_id, name, base_price) VALUES (1, 'Ocean View', 150.00);
INSERT INTO rooms(hotel_id, room_type_id, room_number) VALUES (1, 1, '101A');

INSERT INTO bookings(id, user_id, status) VALUES ('a0eebc99-9c0b-4ef8-bb6d-6bb9bd380a11', 1, 'CONFIRMED');
INSERT INTO booking_line_items(booking_id, room_id, check_in, check_out, price_at_booking) 
VALUES ('a0eebc99-9c0b-4ef8-bb6d-6bb9bd380a11', 1, '2026-08-10', '2026-08-15', 150.00);

-- Query sau sẽ bị báo lỗi do && daterange trùng khớp với đơn trên
-- INSERT INTO booking_line_items(booking_id, room_id, check_in, check_out, price_at_booking) 
-- VALUES ('a0eebc99-9c0b-4ef8-bb6d-6bb9bd380a11', 1, '2026-08-12', '2026-08-14', 150.00);
```
