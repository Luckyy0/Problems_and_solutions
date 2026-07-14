# Chapter 39: Slow Queries and Missing Indexes trong PostgreSQL

## 1. Problem Context (Bối cảnh Vấn đề)
Trong các hệ thống RDBMS lớn như PostgreSQL, hiệu suất truy vấn là yếu tố quyết định tốc độ của toàn bộ ứng dụng. Khi cơ sở dữ liệu phình to lên hàng triệu hoặc hàng tỷ bản ghi (records), các truy vấn trước đây chạy rất nhanh bỗng nhiên trở nên chậm chạp một cách bất thường. Vấn đề thường xảy ra nhất ở các chức năng tìm kiếm, báo cáo (reporting) hoặc lọc dữ liệu dựa trên các điều kiện phức tạp. Hậu quả là thời gian phản hồi (response time) tăng cao, tải CPU và I/O của database server bị đẩy lên mức giới hạn, và đôi khi dẫn đến hiện tượng connection pool exhaustion, làm sập hệ thống (cascading failure).

## 2. Problematic Code/Config
Dưới đây là một truy vấn điển hình gặp vấn đề hiệu suất trên bảng `orders` (bảng này có hơn 50 triệu bản ghi):

```sql
-- Schema
CREATE TABLE orders (
    id SERIAL PRIMARY KEY,
    user_id INT NOT NULL,
    status VARCHAR(50) NOT NULL,
    total_amount DECIMAL(10, 2) NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Truy vấn lấy các đơn hàng đang xử lý của một user cụ thể
SELECT * FROM orders 
WHERE user_id = 12345 
AND status = 'PENDING' 
ORDER BY created_at DESC 
LIMIT 50;
```

Trong hệ thống, truy vấn này phải quét qua toàn bộ bảng (Sequential Scan) vì không có chỉ mục (index) nào hỗ trợ điều kiện lọc và sắp xếp.

## 3. Root Cause Analysis
Phân tích nguyên nhân cốt lõi (Root Cause) bằng công cụ `EXPLAIN ANALYZE`:

```text
EXPLAIN ANALYZE SELECT * FROM orders WHERE user_id = 12345 AND status = 'PENDING' ORDER BY created_at DESC LIMIT 50;
```

**Nguyên nhân cụ thể:**
1. **Missing Indexes (Thiếu chỉ mục):** Khi không có index trên `user_id`, `status`, hoặc `created_at`, PostgreSQL buộc phải thực hiện **Sequential Scan** (quét tuần tự toàn bộ bảng) để tìm các dòng thỏa mãn điều kiện. Việc quét toàn bộ 50 triệu bản ghi tiêu tốn lượng I/O cực kỳ lớn.
2. **In-Memory Sort (Sắp xếp trên bộ nhớ):** PostgreSQL phải lấy dữ liệu thô, sau đó thực hiện thuật toán sắp xếp (sort) trên bộ nhớ (hoặc tồi tệ hơn là trên đĩa nếu vượt quá `work_mem`) vì `ORDER BY created_at DESC` không có index để lấy dữ liệu đã được sắp xếp sẵn.
3. **High CPU & I/O:** Sequential scan và Disk sort là các hoạt động cực kỳ đắt đỏ về tài nguyên. Khi nhiều truy vấn như vậy chạy đồng thời, hệ thống nhanh chóng cạn kiệt CPU và Disk I/O.

## 4. Proposed Solutions
Để tối ưu truy vấn này, chúng ta có các giải pháp sau:
1. **Tạo Single-Column Index:** Tạo index đơn trên `user_id`. Điều này giúp giảm lượng bản ghi phải duyệt.
2. **Tạo Composite Index (Chỉ mục kết hợp):** Tạo index kết hợp cả `user_id`, `status` và `created_at` để tối ưu hóa cả việc lọc dữ liệu (filtering) và sắp xếp (sorting).
3. **Sử dụng Partial Index:** Nếu chúng ta chỉ quan tâm đến các đơn hàng có trạng thái 'PENDING', một partial index sẽ tiết kiệm không gian lưu trữ và cập nhật nhanh hơn.

## 5. Solution Implementation
Giải pháp triệt để nhất cho truy vấn trên là sử dụng **Composite Index** kết hợp với kiến thức về thứ tự các cột trong index (Rule of thumb: *Equality trước, Range và Sort sau*). 

**Tạo Composite Index:**
```sql
-- Tạo index kết hợp với thứ tự cột phù hợp
CREATE INDEX idx_orders_userid_status_createdat 
ON orders (user_id, status, created_at DESC);
```

**Phân tích hiệu quả:**
- Cột `user_id` và `status` sử dụng phép toán bằng (`=`), do đó chúng được đặt đầu tiên trong index.
- Cột `created_at` được sử dụng để sắp xếp `ORDER BY created_at DESC`, nên việc định nghĩa `DESC` trong index giúp PostgreSQL có thể đọc trực tiếp kết quả theo thứ tự mà không cần bước sort bổ sung.
- PostgreSQL sẽ thực hiện **Index Scan** thay vì **Sequential Scan**, giúp thời gian thực thi giảm từ mức giây (seconds) xuống dưới một phần nghìn giây (milliseconds).

*Tùy chọn bổ sung: Partial Index nếu chỉ cần lọc PENDING*
```sql
CREATE INDEX idx_orders_userid_createdat_pending 
ON orders (user_id, created_at DESC)
WHERE status = 'PENDING';
```

## 6. Trade-offs (Ưu/Nhược điểm)

| Giải pháp | Ưu điểm (Pros) | Nhược điểm (Cons) | Trường hợp sử dụng (Use Cases) |
|-----------|----------------|-------------------|--------------------------------|
| **Single-Column Index** | - Kích thước index nhỏ. <br>- Tốn ít chi phí khi `INSERT`/`UPDATE`. | - Không tối ưu được các điều kiện kết hợp. <br>- Vẫn cần sort dữ liệu. | Dữ liệu được truy vấn đa dạng, không cố định kết hợp. |
| **Composite Index** | - Tối ưu cả filter và sort, `EXPLAIN` trả về Index Scan. Hiệu năng cực cao. | - Kích thước index lớn hơn. <br>- Tốn tài nguyên khi ghi dữ liệu. <br>- Phải đúng thứ tự cột để index có tác dụng. | Truy vấn phổ biến, có tính logic cố định trong ứng dụng. |
| **Partial Index** | - Kích thước index rất nhỏ gọn. <br>- Load vào bộ nhớ RAM (`shared_buffers`) cực nhanh. | - Chỉ phục vụ được một tập con dữ liệu cụ thể (`WHERE status = 'PENDING'`). | Bảng dữ liệu khổng lồ nhưng chỉ có một lượng nhỏ dữ liệu "đang hoạt động" cần truy vấn (ví dụ giỏ hàng chưa thanh toán). |

## 7. Best Practices (Thực hành chuẩn)
1. **Theo dõi `pg_stat_statements`:** Sử dụng extension `pg_stat_statements` trong PostgreSQL để phát hiện các truy vấn chậm nhất, tiêu tốn nhiều thời gian tổng cộng (total_time) nhất hệ thống.
2. **Hiểu quy tắc Left-Prefix cho Composite Index:** Composite Index `(A, B, C)` chỉ hoạt động hiệu quả khi truy vấn có chứa điều kiện `A`, hoặc `A AND B`, hoặc `A AND B AND C`. Việc truy vấn chỉ với `B` hoặc `C` sẽ không tận dụng được index.
3. **Đừng lạm dụng Index (Over-indexing):** Mỗi index mới được thêm vào sẽ làm chậm các thao tác ghi (`INSERT`, `UPDATE`, `DELETE`). Hãy cân bằng giữa Write Performance và Read Performance. Xóa các index không bao giờ được sử dụng (có thể theo dõi qua `pg_stat_user_indexes`).
4. **Luôn sử dụng `EXPLAIN ANALYZE`:** Không đoán mò. Hãy để database engine giải thích cho bạn biết nó đang lập kế hoạch truy vấn (Query Plan) như thế nào trước khi thêm index.
5. **Cấu hình `work_mem` phù hợp:** Với các truy vấn bắt buộc phải sort hoặc hash kết quả lớn, tăng cấp phát bộ nhớ `work_mem` ở cấp độ session có thể ngăn chặn PostgreSQL tràn bộ nhớ tạm ra ổ cứng vật lý.
