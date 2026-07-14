# 18. Choosing Natural Key vs Surrogate Key

## 1. Problem Context (Bối cảnh Vấn đề)
Trong thiết kế cơ sở dữ liệu quan hệ (Relational Database Design), việc lựa chọn Khóa chính (Primary Key - PK) là quyết định quan trọng nhất. Một sai lầm phổ biến là sử dụng Khóa tự nhiên (Natural Key) - một thuộc tính có ý nghĩa nghiệp vụ (ví dụ: `email`, `SSN`, `passport_number`, `username`) làm khóa chính thay vì sử dụng Khóa đại diện (Surrogate Key) - một giá trị nhân tạo không mang ý nghĩa nghiệp vụ (ví dụ: `BIGINT GENERATED ALWAYS AS IDENTITY` hoặc `UUID`).
Vấn đề phát sinh khi yêu cầu nghiệp vụ thay đổi: giá trị của Natural Key cần được cập nhật (ví dụ: người dùng đổi địa chỉ email). Khi đó, cơ sở dữ liệu phải thực hiện quá trình `UPDATE CASCADE` để đồng bộ khóa này trên tất cả các bảng tham chiếu (Child Tables), dẫn đến tình trạng khóa bảng (Table Locking), giảm hiệu suất (Performance Degradation), và trong một số trường hợp gây ra Deadlock.

## 2. Problematic Code/Config
Dưới đây là một thiết kế cơ sở dữ liệu sử dụng Natural Key (`email`) làm khóa chính cho bảng `users`.

```sql
CREATE TABLE users (
    email VARCHAR(255) PRIMARY KEY, -- Sử dụng Natural Key
    full_name VARCHAR(100) NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE orders (
    order_id SERIAL PRIMARY KEY,
    user_email VARCHAR(255) NOT NULL,
    total_amount DECIMAL(15, 2) NOT NULL,
    FOREIGN KEY (user_email) REFERENCES users(email) ON UPDATE CASCADE
);

CREATE TABLE user_preferences (
    pref_id SERIAL PRIMARY KEY,
    user_email VARCHAR(255) NOT NULL,
    theme VARCHAR(50) DEFAULT 'dark',
    FOREIGN KEY (user_email) REFERENCES users(email) ON UPDATE CASCADE
);
```

## 3. Root Cause Analysis
Phân tích nguyên nhân cốt lõi gây ra lỗi hiệu suất và rủi ro tính toàn vẹn dữ liệu:
- **Biến động dữ liệu nghiệp vụ (Business Data Volatility)**: Thuộc tính nghiệp vụ hiếm khi là bất biến (immutable). Người dùng có thể thay đổi email, công ty có thể thay đổi mã số thuế. Việc gán một thuộc tính có thể biến đổi làm định danh duy nhất (identity) của một bản ghi vi phạm nguyên tắc bất biến của khóa chính.
- **Chi phí UPDATE CASCADE (Cascading Update Cost)**: Khi một `email` thay đổi, PostgreSQL phải duyệt qua toàn bộ các bảng con (`orders`, `user_preferences`) để cập nhật `user_email`. Quá trình này đòi hỏi khóa (Lock) dữ liệu diện rộng để đảm bảo tính toàn vẹn (ACID), cản trở các giao dịch đồng thời (Concurrent Transactions).
- **Kích thước Index và chi phí lưu trữ (Index Size & Storage Cost)**: Khóa chính dạng chuỗi (`VARCHAR(255)`) chiếm nhiều không gian lưu trữ hơn so với số nguyên (`BIGINT` 8 bytes). Khóa ngoại trên các bảng con cũng phình to. Điều này làm tăng kích thước của các chỉ mục (B-Tree Index), giảm tỉ lệ cache hit trên RAM, làm chậm quá trình quét chỉ mục (Index Scan).
- **Hiệu năng JOIN (JOIN Performance)**: Khớp dữ liệu trên chuỗi ký tự (String comparison) chậm hơn nhiều so với khớp trên các con số (Integer/BigInt comparison) ở cấp độ CPU.

## 4. Proposed Solutions
Để khắc phục rủi ro của Natural Key, chúng ta có các giải pháp sau:
- **Giải pháp 1**: Sử dụng Surrogate Key dạng `BIGINT GENERATED ALWAYS AS IDENTITY` cho khóa chính và đánh index `UNIQUE` cho Natural Key để đảm bảo tính duy nhất.
- **Giải pháp 2**: Sử dụng `UUID` (ví dụ `UUID v4` hoặc `UUID v7`) làm Surrogate Key cho hệ thống phân tán, đồng thời vẫn giữ ràng buộc duy nhất trên Natural Key.

## 5. Solution Implementation
Giải pháp tối ưu và phổ biến nhất là **Giải pháp 1**, sử dụng Surrogate Key (`BIGINT`) làm khóa chính.

```sql
-- Thiết kế lại bảng users sử dụng Surrogate Key (id)
CREATE TABLE users (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY, -- Surrogate Key
    email VARCHAR(255) NOT NULL, -- Natural Key
    full_name VARCHAR(100) NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uk_users_email UNIQUE (email) -- Đảm bảo tính duy nhất
);

-- Bảng orders tham chiếu bằng khóa Surrogate Key
CREATE TABLE orders (
    order_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id BIGINT NOT NULL,
    total_amount DECIMAL(15, 2) NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users(id) ON UPDATE RESTRICT -- Không cần CASCADE
);

-- Bảng user_preferences tham chiếu bằng khóa Surrogate Key
CREATE TABLE user_preferences (
    pref_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id BIGINT NOT NULL,
    theme VARCHAR(50) DEFAULT 'dark',
    FOREIGN KEY (user_id) REFERENCES users(id) ON UPDATE RESTRICT -- Không cần CASCADE
);

-- Index phụ trợ (Optional: Unique constraint uk_users_email đã tự tạo B-Tree index)
```
Khi người dùng thay đổi email:
```sql
UPDATE users SET email = 'new.email@example.com' WHERE id = 12345;
-- Không có bất kỳ UPDATE CASCADE nào bị kích hoạt trên bảng orders hay user_preferences.
```

## 6. Trade-offs (Ưu/Nhược điểm)

| Tiêu chí | Natural Key (Primary) | Surrogate Key (BIGINT) | Surrogate Key (UUID v7) |
| :--- | :--- | :--- | :--- |
| **Tính bất biến (Immutability)** | Rất thấp (Dễ bị thay đổi theo nghiệp vụ) | Rất cao (Không bao giờ thay đổi) | Rất cao (Không bao giờ thay đổi) |
| **Hiệu suất JOIN** | Kém (So sánh chuỗi dài) | Tốt nhất (So sánh số nguyên 8-byte) | Tốt (So sánh 16-byte) |
| **Không gian lưu trữ Index** | Lớn (Vài chục đến vài trăm bytes mỗi dòng) | Nhỏ (8 bytes) | Trung bình (16 bytes) |
| **Mức độ phức tạp code** | Thấp (Có sẵn data nghiệp vụ khi query child table) | Cao hơn (Cần thêm JOIN nếu cần lấy thông tin email) | Cao hơn (Cần thêm JOIN) |
| **Hệ thống phân tán (Sharding)** | Khó kiểm soát | Cần cơ chế cấp phát ID riêng (Snowflake) | Hoàn hảo (Không phụ thuộc DB node) |

## 7. Best Practices (Thực hành chuẩn)
1. **Luôn dùng Surrogate Key làm Khóa chính**: Dù là hệ thống nhỏ hay lớn, ưu tiên sử dụng `BIGINT GENERATED ALWAYS AS IDENTITY` (hoặc `UUID` nếu hệ thống phân tán mạnh) làm PK.
2. **Sử dụng UNIQUE Constraint cho Natural Key**: Để đảm bảo tính toàn vẹn của dữ liệu nghiệp vụ (không thể có hai user trùng email), hãy thêm ràng buộc `UNIQUE` cho cột `email`, `username`, hay `SSN`.
3. **Cẩn trọng với thông tin cá nhân (PII)**: Việc sử dụng thông tin cá nhân (PII) như email, sđt làm PK khiến thông tin này bị rải khắp cơ sở dữ liệu trên các bảng con, vi phạm các nguyên tắc bảo mật GDPR hoặc HIPAA khi cần xóa hoặc ẩn thông tin người dùng (Right to be forgotten). Surrogate Key giúp cô lập PII tại đúng một bảng.
4. **Không để rò rỉ ID nội bộ (Prevent ID Enumeration)**: Mặc dù Surrogate Key `BIGINT` rất tốt trong DB, khi trả về API, có thể cân nhắc che giấu chúng bằng cách mã hóa (như Hashids) hoặc kết hợp cung cấp một `public_id` (ví dụ `UUID`) cho client, nhằm tránh các cuộc tấn công IDOR (Insecure Direct Object Reference) hay phân tích tăng trưởng hệ thống từ bên ngoài.
