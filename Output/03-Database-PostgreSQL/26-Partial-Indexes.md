# Chapter 26: Partial Indexes in PostgreSQL

## 1. Problem Context (Bối cảnh Vấn đề)
Trong các hệ thống Enterprise, các bảng dữ liệu thường phình to rất nhanh (đạt hàng triệu đến hàng tỷ bản ghi). Một trường hợp phổ biến là bảng `orders` dùng để lưu trữ lịch sử đơn hàng. Tuy nhiên, các truy vấn quan trọng của hệ thống thường xuyên chỉ tìm kiếm các đơn hàng ở một trạng thái cụ thể, ví dụ `status = 'PENDING'` (chờ xử lý), hoặc tìm kiếm người dùng trong bảng `users` với điều kiện `is_active = true` hoặc `is_deleted = false`.

Việc tạo một chỉ mục (index) B-Tree thông thường (Full Index) trên cột `status` hoặc `is_deleted` sẽ lập chỉ mục cho toàn bộ hàng tỷ bản ghi, bao gồm cả những bản ghi ở trạng thái 'COMPLETED' (hoàn thành) hoặc 'CANCELED' (đã hủy) vốn có thể chiếm tới 99% tổng số dữ liệu và rất hiếm khi được truy vấn theo điều kiện này. Điều này dẫn đến sự lãng phí tài nguyên hệ thống một cách nghiêm trọng.

## 2. Problematic Code/Config
```sql
-- Bảng orders lưu trữ lịch sử với quy mô 100 triệu bản ghi
CREATE TABLE orders (
    id BIGSERIAL PRIMARY KEY,
    user_id BIGINT NOT NULL,
    total_amount DECIMAL(15, 2) NOT NULL,
    status VARCHAR(20) NOT NULL, -- 'PENDING', 'PROCESSING', 'COMPLETED', 'CANCELED'
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Full B-Tree Index trên cột status, bắt buộc lập chỉ mục cho tất cả 100 triệu bản ghi
CREATE INDEX idx_orders_status ON orders(status);
```

## 3. Root Cause Analysis
- **Wasted Disk Space (Lãng phí không gian đĩa)**: Chỉ mục tiêu chuẩn (Standard Index) phải tạo các entry tương ứng cho mọi bản ghi tồn tại trong bảng. Nếu 99% đơn hàng đã chuyển sang 'COMPLETED', chỉ mục vẫn phải tốn không gian đĩa để lưu trữ 99% dữ liệu không thực sự hữu ích cho các nghiệp vụ real-time. Kích thước vật lý của index sẽ trở nên rất lớn.
- **Buffer Cache Pollution (Ô nhiễm bộ nhớ đệm)**: PostgreSQL sử dụng RAM (thông số cấu hình `shared_buffers`) để thực hiện cache cho cả dữ liệu bảng và các chỉ mục. Một chỉ mục khổng lồ chứa phần lớn là dữ liệu ít truy cập (cold data) sẽ cạnh tranh bộ nhớ và đẩy các dữ liệu hữu ích khác (hot data) ra khỏi RAM, làm suy giảm hiệu năng tổng thể của cả hệ cơ sở dữ liệu.
- **Write Amplification (Khuếch đại tác vụ ghi)**: Mỗi một lệnh `INSERT`, `UPDATE` hoặc `DELETE` xảy ra trên bảng đều đòi hỏi engine của database phải cập nhật lại cấu trúc cây của chỉ mục. Việc liên tục duy trì một chỉ mục khổng lồ làm suy giảm đáng kể thông lượng các tác vụ ghi (DML), đặc biệt nghiêm trọng trong các hệ thống có tải ghi lớn (Write-Heavy).

## 4. Proposed Solutions
- **Giải pháp 1: Sử dụng Partial Index (Chỉ mục một phần)**: Chỉ tạo index áp dụng cho một tập hợp các bản ghi thỏa mãn một điều kiện cụ thể (ví dụ: `status = 'PENDING'`). PostgreSQL hỗ trợ tính năng mạnh mẽ này bằng cách cho phép thêm mệnh đề `WHERE` vào câu lệnh `CREATE INDEX`.
- **Giải pháp 2: Sử dụng Table Partitioning (Phân vùng bảng)**: Thực hiện phân vùng bảng theo dạng danh sách (List Partitioning) dựa trên cột `status`. Cô lập các bản ghi 'PENDING' vào một phân vùng vật lý riêng rẽ. Giải pháp này phù hợp khi tổng lượng dữ liệu là cực kỳ lớn và kiến trúc sư hệ thống có nhu cầu chia tách logic quản lý dữ liệu lưu trữ vật lý.

## 5. Solution Implementation
Triển khai giải pháp **Partial Index** trong PostgreSQL:

```sql
-- Bước 1: Xóa Full Index cũ đang gây lãng phí tài nguyên
DROP INDEX idx_orders_status;

-- Bước 2: Tạo Partial Index chỉ cho các đơn hàng đang chờ xử lý (PENDING)
-- Index này sẽ có kích thước vô cùng nhỏ vì thực tế chỉ lập chỉ mục cho ~1% lượng dữ liệu
CREATE INDEX idx_orders_status_pending 
ON orders(status) 
WHERE status = 'PENDING';

-- Các truy vấn sau sẽ sử dụng idx_orders_status_pending một cách cực kỳ hiệu quả:
SELECT * FROM orders WHERE status = 'PENDING' ORDER BY created_at ASC LIMIT 100;
```

*Lưu ý cốt lõi:* Để trình tối ưu hóa truy vấn (Query Optimizer/Planner) của PostgreSQL nhận diện và sử dụng được Partial Index, câu lệnh truy vấn (ở mệnh đề `WHERE`) phải chứa một cách chặt chẽ điều kiện đã được định nghĩa trong index.

Trường hợp lập chỉ mục cho một cột chức năng khác nhưng được giới hạn không gian bởi Partial Index:
```sql
-- Tạo index trên cột user_id nhưng chỉ giới hạn cho nhóm các đơn hàng chưa hoàn thành
CREATE INDEX idx_orders_user_pending 
ON orders(user_id) 
WHERE status NOT IN ('COMPLETED', 'CANCELED');
```

## 6. Trade-offs (Ưu/Nhược điểm)

| Tiêu chí | Full B-Tree Index | Partial Index |
| :--- | :--- | :--- |
| **Kích thước Index** | Rất lớn (Lập chỉ mục 100% dữ liệu của bảng) | Rất nhỏ (Chỉ lập chỉ mục phần dữ liệu cần thiết) |
| **Tốc độ đọc (Read Performance)** | Trung bình (Do cây B-Tree có độ sâu lớn và có thể tràn khỏi RAM) | Rất nhanh (Cây B-Tree nhỏ gọn, thường nằm trọn vẹn trên RAM) |
| **Tốc độ ghi (Write Performance)** | Chậm (Mọi thao tác thay đổi dữ liệu đều phải cập nhật lại Index) | Nhanh hơn đáng kể (Chỉ tác vụ ghi trên các bản ghi thỏa mãn điều kiện WHERE mới làm thay đổi Index) |
| **Tính linh hoạt của truy vấn** | Rất cao (Hỗ trợ truy vấn trên mọi trạng thái của `status`) | Thấp (Chỉ hỗ trợ truy vấn khi điều kiện nằm hoàn toàn trong mệnh đề `WHERE` của index) |
| **Sử dụng Cache (Memory Efficiency)** | Kém, gây lãng phí nghiêm trọng tài nguyên RAM quý giá | Rất tối ưu, giữ cho Buffer Cache luôn sạch |

## 7. Best Practices (Thực hành chuẩn)
- **Xác định Use Case hợp lý**: Partial Index phát huy sức mạnh tối đa đối với các trường dữ liệu mang tính đánh dấu như cờ boolean (`is_deleted = false`, `is_active = true`), hoặc các cột quy định vòng đời trạng thái (`status = 'PENDING'`, `status = 'FAILED'`), ở các bài toán mà tỷ lệ dữ liệu cần được lập chỉ mục để tìm kiếm là rất nhỏ (thường < 5% hoặc < 10% tổng số bản ghi của bảng).
- **Tránh việc tạo quá nhiều Partial Indexes**: Không nên lạm dụng để tạo hàng loạt Partial Index cho từng trường hợp trạng thái riêng biệt lẻ tẻ nếu hệ thống không thực sự có pattern truy vấn tương ứng, điều này sẽ làm tăng độ phức tạp trong bảo trì và quản trị database.
- **Kết hợp (Combine) khéo léo để đảm bảo tính toàn vẹn (Data Integrity)**: Sử dụng Partial Index như một công cụ để thực thi Unique Constraint (ràng buộc duy nhất). Ví dụ kiến trúc: Bạn yêu cầu hệ thống chỉ cho phép mỗi user có duy nhất một đơn hàng đang ở trạng thái xử lý tại một thời điểm (nhưng họ có quyền sở hữu nhiều đơn hàng đã hoàn thành).
  ```sql
  -- Giới hạn unique constraint chỉ trên nhóm các đơn hàng PENDING
  CREATE UNIQUE INDEX idx_unique_pending_order_per_user 
  ON orders(user_id) 
  WHERE status = 'PENDING';
  ```
- **Monitoring (Giám sát hệ thống)**: Chủ động sử dụng system view `pg_stat_user_indexes` và `pg_indexes` để giám sát đo lường lượng dung lượng lưu trữ vật lý đĩa được tiết kiệm (size) và tần suất index thực tế được sử dụng bởi Optimizer (index scans/hits) trong production.
