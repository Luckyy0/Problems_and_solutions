# Chapter 29: Execution Plan Analysis (Phân Tích Kế Hoạch Thực Thi Query)

## 1. Problem Context (Bối cảnh Vấn đề)
Trong hệ thống cơ sở dữ liệu PostgreSQL, lập trình viên thường xuyên gặp tình trạng một truy vấn (query) hoạt động tốt trên môi trường Development/Staging nhưng lại trở nên cực kỳ chậm chạp trên môi trường Production khi lượng dữ liệu tăng lên (data volume growth). Ngay cả khi các cột liên quan đã được đánh chỉ mục (index), database engine vẫn chọn chiến lược quét toàn bộ bảng (Sequential Scan) hoặc kết nối vòng lặp lồng (Nested Loop Join) kém hiệu quả thay vì sử dụng Hash Join hay Index Scan. Vấn đề này xuất phát từ việc Kế hoạch thực thi (Execution Plan) được bộ tối ưu hóa truy vấn (Query Optimizer) xây dựng dựa trên các ước tính sai lệch về phân phối dữ liệu.

## 2. Problematic Code/Config
Giả sử có một bảng `orders` chứa hàng triệu bản ghi và cần lấy ra 50 đơn hàng gần nhất có trạng thái `'PENDING'`.

```sql
-- Cấu trúc bảng và index ban đầu
CREATE TABLE orders (
    id SERIAL PRIMARY KEY,
    customer_id INT,
    status VARCHAR(20),
    total_amount DECIMAL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_orders_status ON orders(status);
CREATE INDEX idx_orders_created_at ON orders(created_at);

-- Truy vấn gây nghẽn cổ chai (Bottleneck)
EXPLAIN ANALYZE
SELECT id, customer_id, total_amount, created_at 
FROM orders 
WHERE status = 'PENDING' 
ORDER BY created_at DESC 
LIMIT 50;
```

Kết quả của `EXPLAIN ANALYZE` cho thấy một Kế hoạch thực thi tồi tệ:

```text
Limit  (cost=0.43..125.43 rows=50 width=28) (actual time=145.210..2900.540 rows=50 loops=1)
  ->  Index Scan Backward using idx_orders_created_at on orders  (cost=0.43..250000.43 rows=100000 width=28) (actual time=145.208..2900.530 rows=50 loops=1)
        Filter: ((status)::text = 'PENDING'::text)
        Rows Removed by Filter: 999500
Planning Time: 0.150 ms
Execution Time: 2900.600 ms
```

## 3. Root Cause Analysis
Phân tích nguyên nhân cốt lõi thông qua kết quả `EXPLAIN ANALYZE`:
1. **Misestimation of Cardinality**: Query Planner giả định việc duyệt ngược index `idx_orders_created_at` sẽ sớm tìm đủ 50 bản ghi thỏa mãn điều kiện `status = 'PENDING'`. Tuy nhiên, trên thực tế, trạng thái `'PENDING'` chiếm tỷ lệ rất nhỏ hoặc phân bố thưa thớt ở phần đuôi của dữ liệu mới nhất.
2. **High Filter Discard Rate**: Dòng `Rows Removed by Filter: 999500` chứng tỏ database engine đã phải đọc gần một triệu bản ghi từ index của `created_at`, lấy dữ liệu từ Heap (Table), kiểm tra điều kiện `status`, và vứt bỏ chúng đi do không khớp. Đây là một sự lãng phí tài nguyên Disk I/O và CPU khổng lồ.
3. **Outdated Statistics**: Postgres Planner phụ thuộc vào bảng `pg_statistic` để đưa ra quyết định. Nếu Autovacuum daemon không chạy kịp thời phân tích thống kê (`ANALYZE`), các ước lượng `rows=100000` (dự đoán) so với `actual rows` có thể chênh lệch hàng ngàn lần, dẫn đến việc chọn sai thuật toán.

## 4. Proposed Solutions
1. **Tạo Composite Index (Chỉ mục kết hợp)**: Tạo index bao trùm cả điều kiện lọc và điều kiện sắp xếp.
2. **Cập nhật Database Statistics**: Chạy lệnh `ANALYZE` thủ công hoặc điều chỉnh lại cấu hình Autovacuum.
3. **Sử dụng Extended Statistics (Thống kê mở rộng)**: Khai báo mối tương quan giữa các cột để Planner tính toán tốt hơn.
4. **Viết lại Query với CTE (Common Table Expressions)**: Buộc PostgreSQL phải thực hiện theo từng bước nếu Optimizer tiếp tục nhầm lẫn.

## 5. Solution Implementation
Giải pháp hiệu quả và trực tiếp nhất là tối ưu hóa Index strategy kết hợp với việc phân tích lại thống kê dữ liệu.

**Bước 1: Tạo Composite Index đúng thứ tự (Equality -> Range/Sort)**
```sql
-- Xóa các index đơn lẻ kém hiệu quả nếu không còn use-case khác
DROP INDEX idx_orders_status;
DROP INDEX idx_orders_created_at;

-- Tạo Composite Index: Cột dùng toán tử '=' đứng trước, cột dùng cho sắp xếp đứng sau
CREATE INDEX idx_orders_status_created_at ON orders (status, created_at DESC);
```

**Bước 2: Cập nhật thống kê (Statistics Update)**
```sql
-- Ép PostgreSQL cập nhật lại độ phân tán dữ liệu
ANALYZE orders;
```

**Kiểm tra lại bằng Kế hoạch thực thi mới (`EXPLAIN ANALYZE`)**
```sql
EXPLAIN (ANALYZE, BUFFERS)
SELECT id, customer_id, total_amount, created_at 
FROM orders 
WHERE status = 'PENDING' 
ORDER BY created_at DESC 
LIMIT 50;
```

**Kết quả sau khi tối ưu:**
```text
Limit  (cost=0.43..4.50 rows=50 width=28) (actual time=0.030..0.055 rows=50 loops=1)
  Buffers: shared hit=4
  ->  Index Scan using idx_orders_status_created_at on orders  (cost=0.43..80.50 rows=1000 width=28) (actual time=0.029..0.045 rows=50 loops=1)
        Index Cond: ((status)::text = 'PENDING'::text)
Planning Time: 0.120 ms
Execution Time: 0.080 ms
```
*(Query thực thi hoàn thành trong vòng chưa tới 1 mili-giây, không còn bước Filter loại bỏ hàng trăm nghìn bản ghi dư thừa, số lượng block bộ nhớ được truy cập `shared hit=4` là vô cùng nhỏ).*

## 6. Trade-offs (Ưu/Nhược điểm)

| Solution | Ưu điểm (Pros) | Nhược điểm (Cons) | Use-case |
| :--- | :--- | :--- | :--- |
| **Composite Index** | Khắc phục hoàn toàn tình trạng quét dư thừa. Index phục vụ trực tiếp cho thao tác lọc và sắp xếp. | Làm tăng kích thước lưu trữ của Index. Ảnh hưởng nhỏ đến hiệu năng thao tác `INSERT`/`UPDATE` vì phải duy trì thêm Index. | Thường xuyên truy vấn có `WHERE` kết hợp `ORDER BY` cố định. |
| **Manual `ANALYZE`** | Nhanh chóng cập nhật thông tin dữ liệu để Query Planner đưa ra quyết định đúng với các Index hiện có. | Là giải pháp tạm thời, tính trạng sai lệch thống kê có thể tái diễn nếu cấu hình Autovacuum không được cải thiện. | Khắc phục sự cố khẩn cấp, sau các đợt Migration hoặc Bulk Insert. |
| **Extended Statistics** | Giúp Planner dự đoán tốt hơn số dòng trả về khi hai cột có tương quan logic mạnh (VD: `city_id` và `zip_code`). | Cú pháp thiết lập phức tạp. Phải tính toán thống kê chi tiết hơn, tốn thời gian `ANALYZE`. | Các truy vấn có nhiều điều kiện độc lập nhưng dữ liệu có mối tương quan chéo. |

## 7. Best Practices (Thực hành chuẩn)
- **Always rely on `EXPLAIN (ANALYZE, BUFFERS)`**: Không bao giờ tối ưu truy vấn dựa trên cảm tính. Tham số `BUFFERS` bắt buộc phải có để kiểm tra số trang bộ nhớ (memory pages) thực tế mà query đã quét. Một query tốt là query chạm vào ít Buffers nhất.
- **Index Column Order**: Tuân thủ quy tắc đánh Composite Index: `Equality` (Toán tử bằng) -> `Range` (Khoảng giá trị như >, <, BETWEEN) -> `Sort` (Sắp xếp).
- **Beware of `LIMIT` with `ORDER BY`**: PostgreSQL rất "tham lam" và dễ mắc bẫy khi dùng `LIMIT` kèm `ORDER BY`. Nó thường kỳ vọng rằng một Index Scan sẽ tìm thấy dữ liệu rất nhanh chóng mà không cần scan toàn bảng lọc, dẫn tới những Plan tai hại khi tỷ lệ Hit thực tế thấp.
- **Tune Autovacuum/Autoanalyze**: Cấu hình các tham số `autovacuum_analyze_scale_factor` và `autovacuum_analyze_threshold` cho các bảng biến động lớn (High-Churn Tables) xuống mức thấp hơn để hệ thống phân tích thống kê thường xuyên hơn.
- **Avoid Over-Indexing**: Chỉ tạo index khi được chứng minh bằng `EXPLAIN` trên Production. Mỗi index là một khoản nợ kỹ thuật (Technical Debt) gây suy giảm tốc độ ghi. Tích cực tìm và dọn dẹp các Index không còn được truy cập bằng bảng hệ thống `pg_stat_user_indexes`.
