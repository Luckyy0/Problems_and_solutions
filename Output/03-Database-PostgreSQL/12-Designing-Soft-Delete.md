# 12. Designing Soft Delete

## 1. Problem Context (Bối cảnh Vấn đề)
Soft delete (xóa mềm) là một yêu cầu phổ biến trong các ứng dụng doanh nghiệp nhằm ngăn ngừa mất mát dữ liệu do vô tình xóa và duy trì dấu vết kiểm toán (audit trails). Thay vì xóa vật lý các bản ghi khỏi cơ sở dữ liệu bằng lệnh `DELETE`, một cờ (ví dụ: `is_deleted` hoặc `deleted_at`) sẽ được cập nhật. Tuy nhiên, việc triển khai soft delete có thể dẫn đến các vấn đề nghiêm trọng về hiệu suất, truy vấn phức tạp và toàn vẹn dữ liệu nếu không được thiết kế chính xác trong PostgreSQL. Khi các bảng trở nên lớn, các truy vấn lọc ra các bản ghi đã xóa trở nên chậm chạp.

## 2. Problematic Code/Config
Cách tiếp cận ngây thơ phổ biến là thêm một cột boolean `is_deleted` với giá trị mặc định là `false`.

```sql
CREATE TABLE users (
    id BIGSERIAL PRIMARY KEY,
    username VARCHAR(50) UNIQUE NOT NULL,
    email VARCHAR(255) UNIQUE NOT NULL,
    is_deleted BOOLEAN DEFAULT false,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Truy vấn lấy user đang hoạt động
SELECT * FROM users WHERE is_deleted = false;

-- Xóa mềm một user
UPDATE users SET is_deleted = true WHERE id = 123;
```

## 3. Root Cause Analysis
- **Index Inefficiency (Chỉ mục kém hiệu quả)**: B-tree index trên cột `is_deleted` cực kỳ kém hiệu quả do độ phân tán dữ liệu (cardinality) thấp. Database có thể sẽ bỏ qua index và thực hiện quét toàn bảng (sequential scan), quét qua hàng triệu bản ghi chỉ để loại bỏ một tỷ lệ phần trăm nhỏ các bản ghi đã xóa.
- **Unique Constraint Violation (Vi phạm ràng buộc duy nhất)**: Các bản ghi bị xóa mềm vẫn tham gia vào các ràng buộc duy nhất (unique constraints). Nếu user `john_doe` bị xóa mềm, một user mới không thể đăng ký với username `john_doe` vì ràng buộc unique trên `username` sẽ báo lỗi vi phạm.
- **Query Complexity (Độ phức tạp truy vấn)**: Mọi truy vấn `SELECT` trên toàn bộ ứng dụng đều phải kèm theo `WHERE is_deleted = false`, làm tăng nguy cơ lập trình viên quên mệnh đề này và vô tình trả về dữ liệu đã xóa.
- **Storage Overhead (Phình to lưu trữ)**: Các hàng bị xóa mềm vẫn nằm trong bảng chính, làm phình to kích thước bảng, gây ảnh hưởng đến tỷ lệ cache hit và hiệu suất của các sequential scan.

## 4. Proposed Solutions
1. **Partial Indexes & `deleted_at`**: Sử dụng timestamp `deleted_at` thay vì boolean. Tạo partial indexes (chỉ mục một phần) để loại trừ các bản ghi đã xóa khỏi các unique constraints và tăng tốc truy vấn.
2. **PostgreSQL Views & Rules**: Tạo một View cho các bản ghi đang hoạt động và sử dụng `INSTEAD OF` triggers để xử lý các lệnh `DELETE` một cách trong suốt.
3. **History/Archive Tables**: Chuyển vật lý các bản ghi đã xóa sang một bảng riêng biệt (ví dụ: `users_archive`). Cách này giữ cho bảng chính luôn nhỏ gọn và tốc độ cao.

## 5. Solution Implementation
Dưới đây là cách triển khai tối ưu nhất bằng **Partial Indexes & `deleted_at`**.

```sql
-- 1. Thiết kế bảng sử dụng deleted_at
CREATE TABLE users (
    id BIGSERIAL PRIMARY KEY,
    username VARCHAR(50) NOT NULL,
    email VARCHAR(255) NOT NULL,
    deleted_at TIMESTAMP WITH TIME ZONE DEFAULT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- 2. Partial Unique Indexes
-- Cho phép nhiều user đã xóa (soft-deleted) trùng username/email, 
-- nhưng chỉ có tối đa một user active có thể dùng username/email đó.
CREATE UNIQUE INDEX idx_users_username_active 
ON users (username) 
WHERE deleted_at IS NULL;

CREATE UNIQUE INDEX idx_users_email_active 
ON users (email) 
WHERE deleted_at IS NULL;

-- 3. Partial Index để truy vấn các bản ghi active siêu tốc
CREATE INDEX idx_users_active_lookup 
ON users (id) 
WHERE deleted_at IS NULL;

-- Truy vấn các user đang hoạt động
SELECT * FROM users WHERE deleted_at IS NULL;

-- Xóa mềm một user
UPDATE users SET deleted_at = CURRENT_TIMESTAMP WHERE id = 123;
```

## 6. Trade-offs (Ưu/Nhược điểm)

| Giải pháp (Solution) | Ưu điểm (Pros) | Nhược điểm (Cons) |
| :--- | :--- | :--- |
| Boolean `is_deleted` | Dễ hiểu, dễ cài đặt ban đầu. | Hiệu suất kém, lỗi Unique Constraint, phình to bảng chính. |
| Timestamp `deleted_at` + Partial Index | Giải quyết Unique Constraint, index nhỏ gọn & nhanh, lưu được thời gian xóa. | Application code vẫn phải luôn thêm `WHERE deleted_at IS NULL`. |
| Active View + `INSTEAD OF` Trigger | Trong suốt với Application, tránh lỗi quên filter dữ liệu. | Khó bảo trì hơn, trigger có thể làm chậm quá trình insert/update. |
| Archive Table | Bảng chính siêu tốc, kích thước gọn. Unique constraint mặc định hoạt động. | Khó khôi phục dữ liệu (undelete), phức tạp khi cần join chung. |

## 7. Best Practices (Thực hành chuẩn)
1. **Sử dụng `deleted_at` thay cho `is_deleted`**: Luôn ưu tiên dùng Timestamp (`deleted_at`) để lưu thời điểm xóa, hỗ trợ đắc lực cho auditing và dọn dẹp dữ liệu (cleanup) sau này.
2. **Áp dụng Partial Index**: Bắt buộc cài đặt `WHERE deleted_at IS NULL` cho các Unique Constraints để tránh xung đột dữ liệu với các bản ghi đã xóa mềm.
3. **Cách ly ở tầng ORM**: Nếu sử dụng Hibernate (Java Spring Boot), hãy dùng `@SQLDelete` và `@Where` (hoặc `@SQLRestriction` trong Hibernate 6) để tự động hóa việc thêm điều kiện `deleted_at IS NULL`, giảm rủi ro quên ở tầng code.
4. **Data Retention Policy**: Thiết lập background job (ví dụ: `pg_cron`) để thực hiện dọn dẹp (hard delete) các bản ghi soft-deleted quá hạn (ví dụ: sau 90 ngày) nhằm giải phóng không gian và tối ưu hiệu suất cơ sở dữ liệu.
5. **Cẩn thận với GDPR/Privacy**: Không lạm dụng soft delete cho mọi bảng. Khi người dùng yêu cầu xóa tài khoản (Right to be Forgotten), bạn PHẢI tiến hành Hard Delete hoặc Anonymization (ẩn danh hóa) thay vì xóa mềm.
