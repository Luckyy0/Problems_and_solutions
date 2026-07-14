# 24. Designing Efficient Indexes

## 1. Problem Context (Bối cảnh Vấn đề)
Trong các hệ thống Enterprise có lượng dữ liệu lớn, việc thiết kế chỉ mục (index) kém hiệu quả (thiếu index cho các truy vấn thường xuyên, tạo quá nhiều index không cần thiết, hoặc dùng sai loại index) dẫn đến hiệu suất cơ sở dữ liệu suy giảm nghiêm trọng. Vấn đề này thường xảy ra khi hệ thống ngày càng phát triển, dữ liệu tăng nhanh, và các lập trình viên thêm index vô tội vạ để giải quyết các vấn đề hiệu suất cục bộ mà không xem xét tổng thể, gây ra hiện tượng phình to kích thước cơ sở dữ liệu và làm chậm các thao tác Write (INSERT, UPDATE, DELETE).

## 2. Problematic Code/Config
```sql
-- Bảng lưu trữ giao dịch hàng triệu bản ghi mỗi ngày
CREATE TABLE transactions (
    id UUID PRIMARY KEY,
    user_id BIGINT,
    status VARCHAR(50), -- 'PENDING', 'SUCCESS', 'FAILED'
    amount DECIMAL(15,2),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Anti-pattern 1: Index trên cột có độ phân tán thấp (low cardinality) mà không dùng partial index
CREATE INDEX idx_transactions_status ON transactions(status);

-- Anti-pattern 2: Tạo index đơn lẻ cho từng cột thay vì composite index cho query đa điều kiện
CREATE INDEX idx_transactions_user_id ON transactions(user_id);
CREATE INDEX idx_transactions_created_at ON transactions(created_at);

-- Query thường xuyên được gọi:
SELECT * FROM transactions 
WHERE user_id = 12345 AND status = 'SUCCESS' 
ORDER BY created_at DESC LIMIT 10;
```

## 3. Root Cause Analysis
- **Low Cardinality Indexing**: Cột `status` chỉ có 3 giá trị cố định, B-Tree index trên cột này không hiệu quả vì độ chọn lọc (selectivity) rất thấp. Trình tối ưu hóa (query optimizer) của PostgreSQL thường sẽ bỏ qua index này và thực hiện tuần tự (Sequential Scan) nếu số bản ghi trả về chiếm một phần lớn trong bảng.
- **Independent Single-Column Indexes**: Truy vấn cần lọc theo `user_id`, `status` và sắp xếp theo `created_at`. Việc có các index đơn lẻ buộc PostgreSQL phải dùng BitmapAnd (kết hợp các index scan) hoặc chỉ dùng một index và lọc các điều kiện còn lại trong bộ nhớ, gây lãng phí bộ nhớ và CPU.
- **Write Amplification**: Mỗi index tạo thêm một overhead đáng kể cho các lệnh `INSERT`, `UPDATE`, `DELETE`. Việc tạo nhiều index đơn lẻ không cần thiết sẽ làm tăng chi phí bảo trì index của PostgreSQL và làm chậm Write-throughput.

## 4. Proposed Solutions
- **Giải pháp 1: Sử dụng Composite Index (Chỉ mục kết hợp)**. Tạo một index bao phủ các cột thường xuyên được truy vấn cùng nhau (`user_id`, `status`, `created_at`).
- **Giải pháp 2: Sử dụng Partial Index (Chỉ mục một phần)**. Nếu chỉ quan tâm đến các bản ghi có trạng thái cụ thể (ví dụ 'PENDING' để xử lý batch), tạo index chỉ chứa các bản ghi thỏa mãn điều kiện đó.
- **Giải pháp 3: Xóa các index thừa, không sử dụng (Unused Indexes)**. Định kỳ kiểm tra `pg_stat_user_indexes` để phát hiện và xóa đi các index không bao giờ được dùng để tối ưu write speed.

## 5. Solution Implementation
```sql
-- Xóa các index kém hiệu quả cũ
DROP INDEX idx_transactions_status;
DROP INDEX idx_transactions_user_id;
DROP INDEX idx_transactions_created_at;

-- Giải pháp 1: Tạo Composite Index hỗ trợ lọc và sắp xếp (ORDER BY)
-- Lưu ý thứ tự cột: Cột lọc bằng '=' (Equality) đứng trước, cột Range/Sort đứng sau.
CREATE INDEX idx_transactions_user_status_created 
ON transactions(user_id, status, created_at DESC);

-- Giải pháp 2: Tạo Partial Index cho tiến trình xử lý ngầm (Worker/Batch)
-- Chỉ lưu index cho các giao dịch 'PENDING', giúp index cực kỳ nhỏ gọn và cực nhanh
CREATE INDEX idx_transactions_pending_only 
ON transactions(created_at) 
WHERE status = 'PENDING';

-- Query đã được tối ưu sẽ sử dụng idx_transactions_user_status_created một cách mượt mà:
EXPLAIN ANALYZE 
SELECT * FROM transactions 
WHERE user_id = 12345 AND status = 'SUCCESS' 
ORDER BY created_at DESC LIMIT 10;
```

## 6. Trade-offs (Ưu/Nhược điểm)
| Giải pháp | Ưu điểm (Pros) | Nhược điểm (Cons) |
| --- | --- | --- |
| **Composite Index** | Tốc độ Query cực nhanh khi các điều kiện thỏa mãn quy tắc Left-most prefix. | Kích thước index lớn. Tốn chi phí cập nhật khi bất kỳ cột nào trong index thay đổi. |
| **Partial Index** | Kích thước cực nhỏ, lưu trong RAM dễ dàng, Update/Insert overhead thấp nhất. | Chỉ dùng được cho các Query chứa mệnh đề WHERE trùng khớp chính xác điều kiện của index. |
| **Single Indexes** | Đơn giản, linh hoạt cho nhiều truy vấn đơn giản khác nhau. | Kém hiệu quả cho Query đa điều kiện, hao tốn dung lượng ổ cứng lớn, Write cực chậm. |

## 7. Best Practices (Thực hành chuẩn)
- **Quy tắc Left-Most Prefix**: Khi thiết kế Composite Index, cột có toán tử `=` (Equality) và độ chọn lọc cao (High Selectivity) phải đứng trước, sau đó là các cột Range (`>`, `<`, `BETWEEN`) hoặc `ORDER BY`.
- **Tránh Index trên Low Cardinality Columns**: Tránh đánh index độc lập trên các cột như `status`, `gender`, `is_active`. Hãy sử dụng Partial Index thay thế.
- **Sử dụng INCLUDE trong Index (Covering Index)**: Nếu Query chỉ SELECT một vài cột nhỏ bé, hãy thêm mệnh đề `INCLUDE` để tránh việc PostgreSQL phải truy cập lại (fetch) dữ liệu từ heap data table.
- **Định kỳ rà soát Index**: Sử dụng view hệ thống `pg_stat_user_indexes` (đặc biệt là cột `idx_scan`) để tìm và `DROP` các index không được sử dụng để tiết kiệm tài nguyên hệ thống.
