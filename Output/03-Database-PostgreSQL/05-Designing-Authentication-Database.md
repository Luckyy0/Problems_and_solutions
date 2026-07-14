# 05 - Designing Authentication Database

## 1. Problem Context (Bối cảnh Vấn đề)
Khi xây dựng hệ thống xác thực (Authentication), một trong những sai lầm nghiêm trọng nhất là thiết kế cơ sở dữ liệu không an toàn hoặc không tối ưu. Hệ thống thường bắt đầu đơn giản bằng cách lưu trữ mật khẩu bằng mã hóa hai chiều hoặc băm không an toàn (MD5, SHA1). Khi hệ thống mở rộng và bị tấn công, hoặc khi số lượng phiên đăng nhập (sessions) tăng đột biến, thiết kế ban đầu gây ra rò rỉ dữ liệu hoặc trở thành nút thắt cổ chai về hiệu suất do truy vấn kiểm tra token quá nhiều trên cơ sở dữ liệu quan hệ (PostgreSQL) mà không có index hay cơ chế dọn dẹp phù hợp.

## 2. Problematic Code/Config
Đoạn mã cấu hình SQL tạo bảng `users` và `sessions` thường mắc các lỗi cơ bản sau:
```sql
CREATE TABLE users (
    id SERIAL PRIMARY KEY,
    username VARCHAR(50) UNIQUE NOT NULL,
    password VARCHAR(255) NOT NULL, -- Lưu trữ MD5 hoặc Plaintext
    email VARCHAR(100) UNIQUE NOT NULL
);

CREATE TABLE sessions (
    id SERIAL PRIMARY KEY,
    user_id INT NOT NULL,
    token TEXT NOT NULL, -- Không có index trên token
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    -- Không có cơ chế thu hồi hay hết hạn (expiry mechanism)
);
```

## 3. Root Cause Analysis
- **Thiếu Salt & Hash an toàn**: Trường `password` lưu bằng MD5 hoặc SHA1 rất dễ bị tấn công bằng Rainbow Tables hoặc Brute-force do tốc độ tính toán quá nhanh. Không sử dụng Salt ngẫu nhiên trên mỗi người dùng làm cho hai mật khẩu giống nhau sẽ có mã băm giống nhau.
- **Thiếu Index cho Cột Tìm Kiếm Tần Suất Cao**: Cột `token` trong bảng `sessions` được dùng để xác thực trong mọi API request (Read-heavy), nhưng không được lập chỉ mục (index), dẫn đến việc phải quét toàn bộ bảng (Full Table Scan) mỗi khi xác minh một session.
- **Không có Cơ chế Hết hạn (Session Expiry)**: Việc không có cột `expires_at` khiến bảng `sessions` phình to không kiểm soát, dẫn đến giảm hiệu năng cơ sở dữ liệu qua thời gian và rủi ro bị chiếm quyền kiểm soát vô thời hạn (Session Hijacking).
- **Vấn đề ID tuyến tính**: Sử dụng `SERIAL` làm khóa chính (PK) cho phép hacker dự đoán số lượng người dùng và thực hiện IDOR (Insecure Direct Object Reference).

## 4. Proposed Solutions
1. **Sử dụng bcrypt hoặc Argon2** cho mật khẩu: Các thuật toán này có tính toán chậm một cách có chủ đích (work factor) và tự động tạo/lưu trữ Salt.
2. **Thiết kế lại bảng Sessions**:
   - Thêm trường `expires_at` để tự động hoặc xóa thủ công token quá hạn.
   - Sử dụng `UUID v4` thay vì `SERIAL` để tránh việc dự đoán ID.
   - Thêm `INDEX` trên cột `token` với kiểu HASH hoặc B-Tree để tốc độ truy vấn là O(1) hoặc O(log N).
3. **Thêm các trường bảo mật nâng cao**: Theo dõi thiết bị, địa chỉ IP và trạng thái (active/revoked) để cho phép đăng xuất từ xa hoặc hủy phiên.
4. **Sử dụng Redis cho Session Management**: Thay vì chỉ dùng PostgreSQL, đẩy dữ liệu session qua Redis (với TTL/LRU) để giảm tải cho RDBMS trong các thao tác Read liên tục.

## 5. Solution Implementation
Dưới đây là DDL thiết kế lại tối ưu và an toàn trên PostgreSQL:

```sql
CREATE EXTENSION IF NOT EXISTS "pgcrypto";
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- Bảng người dùng
CREATE TABLE users (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    email VARCHAR(255) UNIQUE NOT NULL,
    password_hash VARCHAR(255) NOT NULL, -- Chứa bcrypt/argon2 hash kèm salt
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- Index cho email để đăng nhập nhanh
CREATE UNIQUE INDEX idx_users_email ON users(email);

-- Bảng phiên đăng nhập (Sessions)
CREATE TABLE user_sessions (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    session_token VARCHAR(255) UNIQUE NOT NULL,
    ip_address INET,
    user_agent TEXT,
    expires_at TIMESTAMPTZ NOT NULL,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- HASH index cực kỳ tối ưu cho truy vấn =, phù hợp với Token
CREATE INDEX idx_sessions_token ON user_sessions USING HASH (session_token);

-- Index để tìm/xóa các session của một user cụ thể
CREATE INDEX idx_sessions_user_id ON user_sessions (user_id);
```

**Mã Java (Spring Boot) sử dụng BCrypt**:
```java
import org.springframework.security.crypto.bcrypt.BCryptPasswordEncoder;

public class PasswordService {
    // Work factor là 12 để làm chậm brute-force
    private final BCryptPasswordEncoder encoder = new BCryptPasswordEncoder(12);

    public String hashPassword(String rawPassword) {
        return encoder.encode(rawPassword);
    }

    public boolean verifyPassword(String rawPassword, String encodedPassword) {
        return encoder.matches(rawPassword, encodedPassword);
    }
}
```

## 6. Trade-offs (Ưu/Nhược điểm)

| Giải Pháp | Ưu điểm | Nhược điểm |
| --- | --- | --- |
| **Bcrypt/Argon2 Hash** | Chống lại tấn công Brute-force & Rainbow table rất tốt. | Tiêu tốn tài nguyên CPU (có thể gây CPU Spike nếu lượt đăng nhập quá lớn). |
| **UUID v4 cho ID** | Không thể đoán trước, bảo mật tốt (tránh IDOR), an toàn khi phân tán (Sharding). | Kích thước lớn hơn INT (16 bytes so với 4 bytes), Index dễ bị phân mảnh (B-Tree fragmentation). |
| **Lưu Session ở PostgreSQL** | Dễ triển khai, đảm bảo tính nhất quán (ACID), truy vấn quan hệ dễ dàng (VD: Lịch sử đăng nhập). | Hiệu năng Read bị giới hạn khi số concurrent user quá lớn, tăng cường I/O đĩa. |
| **Hash Index cho Token** | Tốc độ tìm kiếm bằng (`=`) cực nhanh, kích thước Index nhỏ hơn B-Tree. | Không hỗ trợ các phép toán dải (`>`, `<`) hoặc sắp xếp (`ORDER BY`), quá trình phục hồi (WAL) lâu hơn trong một số bản PG cũ. |

## 7. Best Practices (Thực hành chuẩn)
1. **Không bao giờ tự tạo thuật toán mã hóa**: Hãy luôn sử dụng `bcrypt`, `scrypt`, hoặc `Argon2`. Đối với hệ thống Enterprise, ưu tiên `Argon2id` nếu có thể.
2. **Chuyển Session sang Cache (Redis)**: PostgreSQL phù hợp để lưu cấu hình user, nhưng session token nên được lưu vào Redis (với thời gian TTL tự động). PostgreSQL chỉ nên dùng để đồng bộ "Session vĩnh viễn" (Refresh Tokens) nếu thực sự cần thiết.
3. **Phân biệt Access Token và Refresh Token**: 
   - *Access Token* (như JWT): Không cần lưu vào DB, ký bằng RSA (asymmetric) hoặc HMAC, thời hạn sống ngắn (15-30 phút).
   - *Refresh Token*: Cần lưu lại trong Database hoặc Redis, được băm như một mật khẩu (hoặc băm SHA256), dùng để cấp phát lại Access Token, thời hạn dài (7-30 ngày) và có thể thực hiện thao tác "Revoke" (thu hồi).
4. **Sử dụng Kiểu Dữ Liệu `TIMESTAMPTZ`**: Mọi thời gian liên quan đến Auth (`created_at`, `expires_at`) bắt buộc phải sử dụng `Timestamp with Timezone` (TIMESTAMPTZ) để tránh các lỗi lệch múi giờ (timezone issues) trên server.
