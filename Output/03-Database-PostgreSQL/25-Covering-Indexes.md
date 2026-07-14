# 25. Covering Indexes trong PostgreSQL

## 1. Problem Context (Bối cảnh Vấn đề)
Trong các hệ thống Enterprise có lưu lượng đọc (read-heavy) cao, việc sử dụng Index là điều hiển nhiên để tăng tốc truy vấn. Tuy nhiên, một số truy vấn có bộ lọc tốt (sử dụng Index) nhưng vẫn có thời gian phản hồi chậm do cần phải đọc thêm dữ liệu từ Heap (Table) để lấy các cột không nằm trong Index.
Ví dụ: Hệ thống quản lý đơn hàng thường xuyên truy vấn trạng thái đơn hàng và tổng tiền dựa trên `user_id`. Mặc dù đã đánh index trên `user_id`, truy vấn vẫn phải quét qua các trang dữ liệu thực tế (Heap Blocks) để lấy cột `status` và `total_amount`, dẫn đến I/O tăng cao và giảm throughput.

## 2. Problematic Code/Config
```sql
-- Bảng orders có hàng triệu bản ghi
CREATE TABLE orders (
    id BIGSERIAL PRIMARY KEY,
    user_id BIGINT NOT NULL,
    status VARCHAR(20) NOT NULL,
    total_amount DECIMAL(10, 2) NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Chỉ đánh index cơ bản trên điều kiện WHERE
CREATE INDEX idx_orders_user_id ON orders(user_id);

-- Truy vấn lấy thông tin trạng thái và tổng tiền của một user
EXPLAIN ANALYZE
SELECT id, user_id, status, total_amount
FROM orders
WHERE user_id = 12345;
```

Kết quả `EXPLAIN ANALYZE` thường cho thấy **Index Scan** thay vì **Index Only Scan**, nghĩa là PostgreSQL phải thực hiện tra cứu Heap:
```
Index Scan using idx_orders_user_id on orders  (cost=0.43..8.45 rows=1 width=40) (actual time=0.035..0.040 rows=5 loops=1)
  Index Cond: (user_id = 12345)
```

## 3. Root Cause Analysis
- **Cơ chế B-Tree Index**: Trong PostgreSQL, một index thông thường chỉ chứa các cột được định nghĩa trong khóa index và con trỏ (TID - Tuple Identifier) trỏ đến dòng dữ liệu tương ứng trong Heap.
- **Heap Fetch**: Khi truy vấn yêu cầu các cột `status` và `total_amount` không có trong `idx_orders_user_id`, sau khi duyệt qua cây B-Tree để tìm TID, PostgreSQL buộc phải thực hiện thêm một thao tác I/O để đọc các block dữ liệu thực tế từ Table (Heap) thông qua TID này.
- **Random I/O**: Quá trình đọc Heap thường là Random I/O, rất tốn kém tài nguyên nếu dữ liệu lớn và không nằm trong bộ nhớ cache (shared_buffers), gây thắt nút cổ chai (bottleneck).

## 4. Proposed Solutions
1. **Sử dụng Composite Index**: Đưa tất cả các cột cần thiết vào Index key (`user_id, status, total_amount`).
2. **Sử dụng Covering Index (INCLUDE clause)**: Giữ `user_id` làm khóa tìm kiếm chính, nhưng đính kèm thêm `status` và `total_amount` ở mức lá (leaf node) của Index thông qua mệnh đề `INCLUDE`.

## 5. Solution Implementation
Giải pháp tối ưu nhất cho PostgreSQL 11+ là sử dụng **Covering Index** với từ khóa `INCLUDE`:

```sql
-- Xóa index cũ
DROP INDEX idx_orders_user_id;

-- Tạo Covering Index
CREATE INDEX idx_orders_user_id_covering 
ON orders(user_id) 
INCLUDE (status, total_amount);

-- Thực thi lại truy vấn
EXPLAIN ANALYZE
SELECT id, user_id, status, total_amount
FROM orders
WHERE user_id = 12345;
```

Kết quả `EXPLAIN ANALYZE` sau khi áp dụng Covering Index sẽ chuyển thành **Index Only Scan**:
```
Index Only Scan using idx_orders_user_id_covering on orders  (cost=0.43..4.45 rows=1 width=40) (actual time=0.015..0.018 rows=5 loops=1)
  Index Cond: (user_id = 12345)
  Heap Fetches: 0
```
*Lưu ý: `Heap Fetches: 0` chứng tỏ truy vấn được giải quyết hoàn toàn thông qua dữ liệu nằm trên Index mà không cần chạm tới Heap (phụ thuộc vào Visibility Map).*

## 6. Trade-offs (Ưu/Nhược điểm)

| Tiêu chí | Composite Index (`a, b, c`) | Covering Index (`a INCLUDE (b, c)`) |
| :--- | :--- | :--- |
| **Kích thước Index** | Rất lớn (do toàn bộ khóa tham gia vào cấu trúc B-Tree) | Nhỏ hơn (các cột INCLUDE chỉ nằm ở node lá) |
| **Cập nhật (Write Penalty)** | Cao (chỉnh sửa bất kỳ cột nào cũng cấu trúc lại nhánh B-Tree) | Thấp hơn (chỉnh sửa cột INCLUDE không thay đổi cấu trúc nhánh B-Tree) |
| **Sử dụng cho điều kiện WHERE** | Có thể dùng `b, c` cho bộ lọc (nếu kết hợp với `a`) | Không thể sử dụng các cột `b, c` làm điều kiện tìm kiếm cây |
| **Bảo trì Index** | Tốn kém | Hiệu quả hơn đối với các cột chỉ cần đọc |

## 7. Best Practices (Thực hành chuẩn)
- **Chỉ INCLUDE các cột cần thiết**: Không nên lạm dụng đưa toàn bộ cột của bảng vào `INCLUDE`, vì nó làm phình to dung lượng Index trên disk và RAM. Thường dùng cho các truy vấn có tính chất "hot path" (được gọi với tần suất cực cao).
- **Vacuum thường xuyên**: Để `Index Only Scan` đạt hiệu quả tối đa, PostgreSQL phải kiểm tra `Visibility Map` xem dữ liệu có cần kiểm tra tính hiện hành (MVCC) hay không. Cần cấu hình Autovacuum hiệu quả để cập nhật Visibility Map liên tục.
- **Tách biệt điều kiện tìm kiếm và trả về**: Sử dụng khóa index `(a, b)` cho các cột xuất hiện trong mệnh đề `WHERE`, `JOIN`, `ORDER BY`. Sử dụng `INCLUDE (c, d)` cho các cột chỉ xuất hiện trong mệnh đề `SELECT`.
