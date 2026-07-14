# 03 - Choosing Normalization vs Denormalization

## 1. Problem Context (Bối cảnh Vấn đề)
Khi thiết kế cơ sở dữ liệu PostgreSQL cho các hệ thống phần mềm, một quyết định cốt lõi là lựa chọn giữa chuẩn hóa dữ liệu (Normalization) và phi chuẩn hóa dữ liệu (Denormalization). Nếu áp dụng chuẩn hóa quá mức (như thiết kế đạt đến 3NF hoặc BCNF) trong một hệ thống yêu cầu đọc dữ liệu nặng (Read-heavy) và phức tạp, hiệu năng truy vấn sẽ giảm sút nghiêm trọng do phải thực hiện quá nhiều phép `JOIN`. Ngược lại, nếu lạm dụng phi chuẩn hóa trong hệ thống ghi dữ liệu liên tục (Write-heavy), nó sẽ dẫn đến sự dư thừa dữ liệu (Data Redundancy) và dị thường dữ liệu (Data Anomalies), làm mất tính nhất quán (Consistency).

## 2. Problematic Code/Config
Sự cố phổ biến xảy ra khi hệ thống thiết kế hoàn toàn chuẩn hóa nhưng lại phục vụ API phân tích hoặc Dashboard, dẫn đến truy vấn chậm chạp.

```sql
-- Lạm dụng chuẩn hóa: Tách dữ liệu ra quá nhiều bảng
CREATE TABLE users (
    id SERIAL PRIMARY KEY,
    name VARCHAR(100)
);

CREATE TABLE orders (
    id SERIAL PRIMARY KEY,
    user_id INT REFERENCES users(id),
    order_date TIMESTAMP,
    total_amount DECIMAL
);

CREATE TABLE order_items (
    id SERIAL PRIMARY KEY,
    order_id INT REFERENCES orders(id),
    product_id INT,
    quantity INT,
    price DECIMAL
);

-- Truy vấn tốn kém để lấy tổng quan đơn hàng của một người dùng
SELECT u.name, o.order_date, SUM(oi.quantity * oi.price) AS total
FROM users u
JOIN orders o ON u.id = o.user_id
JOIN order_items oi ON o.id = oi.order_id
GROUP BY u.name, o.order_date;
```

## 3. Root Cause Analysis
- **Cổ chai `JOIN` (JOIN Bottleneck)**: Trong PostgreSQL, phép `JOIN` trên nhiều bảng (đặc biệt khi thiếu chỉ mục - Index) yêu cầu quét và nối lượng lớn dữ liệu thông qua Hash Join hoặc Nested Loop Join, tiêu thụ CPU và Memory đáng kể.
- **Dị thường cập nhật (Update Anomalies)**: Ở chiều ngược lại, nếu phi chuẩn hóa bằng cách sao chép trường `user_name` vào bảng `orders`, một truy vấn cập nhật tên người dùng sẽ phải quét và thay đổi hàng triệu bản ghi trong bảng `orders`, làm tăng chi phí IOPS và nguy cơ Deadlock.
- **Khóa (Locking)**: Việc ghi vào một bảng có cấu trúc phi chuẩn hóa lớn có thể gây khóa hàng (Row Lock) hoặc khóa trang (Page Lock), gây cản trở tính đồng thời (Concurrency) của hệ thống.

## 4. Proposed Solutions
1. **Chuẩn hóa cho Write-heavy, Phi chuẩn hóa cho Read-heavy**: Tách biệt luồng xử lý OLTP và OLAP. Dùng chuẩn hóa cho hệ thống xử lý giao dịch.
2. **Sử dụng Materialized Views trong PostgreSQL**: Đây là một kỹ thuật phi chuẩn hóa an toàn, cho phép lưu trữ trước kết quả của truy vấn `JOIN` phức tạp.
3. **Cột JSONB (JSON Binary)**: Lưu các thuộc tính ít thay đổi và không cần tìm kiếm trực tiếp dưới dạng một document JSONB bên trong một bảng để giảm `JOIN`.
4. **CQRS (Command Query Responsibility Segregation)**: Phân tách hoàn toàn cơ sở dữ liệu Write (chuẩn hóa 3NF) và Read (phi chuẩn hóa vào Elasticsearch hoặc bảng tổng hợp riêng).

## 5. Solution Implementation
Giải quyết thông qua việc ứng dụng `MATERIALIZED VIEW` kết hợp cập nhật bất đồng bộ, để giữ chuẩn hóa ở các bảng chính nhưng vẫn tối ưu thời gian đọc.

```sql
-- Giữ nguyên cấu trúc bảng đã chuẩn hóa (3NF) ở trên cho các tác vụ Write (INSERT/UPDATE).

-- Sử dụng Materialized View để phục vụ tác vụ Read (Dashboard/Analytics)
CREATE MATERIALIZED VIEW mv_user_order_summary AS
SELECT 
    u.id AS user_id,
    u.name,
    o.id AS order_id,
    o.order_date,
    SUM(oi.quantity * oi.price) AS total_amount
FROM users u
JOIN orders o ON u.id = o.user_id
JOIN order_items oi ON o.id = oi.order_id
GROUP BY u.id, u.name, o.id, o.order_date;

-- Tạo index trên Materialized View để tăng tốc độ truy xuất
CREATE UNIQUE INDEX idx_mv_user_order_summary_order_id ON mv_user_order_summary(order_id);
CREATE INDEX idx_mv_user_order_summary_user_id ON mv_user_order_summary(user_id);

-- Cập nhật Materialized View bất đồng bộ (Concurrent Refresh) khi cần thiết
-- Lưu ý: REFRESH MATERIALIZED VIEW CONCURRENTLY yêu cầu phải có UNIQUE INDEX
REFRESH MATERIALIZED VIEW CONCURRENTLY mv_user_order_summary;
```

## 6. Trade-offs (Ưu/Nhược điểm)

| Giải pháp | Ưu điểm (Pros) | Nhược điểm (Cons) | Trường hợp sử dụng (Use Cases) |
|---|---|---|---|
| Chuẩn hóa hoàn toàn (3NF) | Bảo toàn tính toàn vẹn dữ liệu, không có dư thừa, tốc độ `UPDATE`/`INSERT` nhanh. | Hiệu năng `SELECT` chậm khi cần `JOIN` dữ liệu từ nhiều bảng lớn. | Hệ thống OLTP, các module tài chính cần ACID tuyệt đối. |
| Phi chuẩn hóa (Denormalization) | `SELECT` cực nhanh do không cần `JOIN`. | Tốn dung lượng lưu trữ, nguy cơ bất nhất quán dữ liệu, `UPDATE` tốn kém. | Bảng xếp hạng, lưu trữ lịch sử tĩnh, Dashboard tổng hợp. |
| Materialized Views | Kết hợp được ưu điểm của cả hai: bảng gốc vẫn chuẩn hóa, đọc vẫn nhanh. | Dữ liệu không hoàn toàn real-time (Eventual Consistency), cần cơ chế `REFRESH`. | Báo cáo, hệ thống Analytics, dữ liệu ít thay đổi trong ngày. |
| Sử dụng `JSONB` | Giảm số lượng bảng, linh hoạt khi schema thay đổi. | Khó tối ưu Index cho các trường sâu bên trong JSON, tăng kích thước dữ liệu. | Dữ liệu e-commerce product attributes, user settings. |

## 7. Best Practices (Thực hành chuẩn)
- Bắt đầu với thiết kế cơ sở dữ liệu được chuẩn hóa ở mức 3NF. Không nên phi chuẩn hóa từ đầu (Premature Optimization).
- Khi phát hiện cổ chai hiệu năng `JOIN` (dựa trên `EXPLAIN ANALYZE`), cân nhắc tạo các bảng tổng hợp (Aggregation Tables) hoặc sử dụng `MATERIALIZED VIEW`.
- Nếu bắt buộc phải phi chuẩn hóa bằng cách thêm cột, hãy đảm bảo cột đó là dữ liệu hiếm khi cập nhật (ví dụ: `historical_price` trong bảng `order_items`) hoặc được duy trì tính nhất quán thông qua các `TRIGGER` hoặc Event-Driven Architecture (Kafka).
- Giám sát kích thước của bảng và chỉ mục. Trong môi trường Enterprise, PostgreSQL có thể phục vụ hàng trăm triệu bản ghi với cấu trúc chuẩn hóa nếu thiết lập Index đúng cách kết hợp Table Partitioning thay vì vội vàng phi chuẩn hóa.
