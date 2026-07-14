# Chapter 17: Choosing UUID vs BIGINT in PostgreSQL

## 1. Problem Context (Bối cảnh Vấn đề)
Trong thiết kế cơ sở dữ liệu phân tán (distributed database) hoặc kiến trúc microservices, việc lựa chọn kiểu dữ liệu cho khóa chính (Primary Key) trở thành một quyết định then chốt. Theo truyền thống, các hệ thống monolithic thường sử dụng `BIGINT` (kết hợp với `SERIAL` hoặc `IDENTITY` trong PostgreSQL) nhờ hiệu năng cao và kích thước nhỏ. Tuy nhiên, khi hệ thống mở rộng, yêu cầu sinh khóa phân tán từ nhiều service khác nhau hoặc giấu thông tin số lượng bản ghi thực tế khỏi người dùng cuối khiến `UUID` (Universally Unique Identifier) trở thành một lựa chọn thay thế phổ biến. Vấn đề phát sinh khi các kỹ sư áp dụng `UUID` mặc định (như UUID v4) một cách vô tội vạ mà không đánh giá tác động lên hiệu năng ghi, kích thước chỉ mục (index size) và tính phân mảnh (fragmentation) của B-Tree index trong PostgreSQL.

## 2. Problematic Code/Config
Dưới đây là một ví dụ về việc sử dụng UUID v4 một cách tùy tiện làm khóa chính, một anti-pattern phổ biến gây ra vấn đề hiệu năng nghiêm trọng khi bảng phình to:

```sql
-- Anti-pattern: Sử dụng UUID v4 (random) làm Primary Key
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

CREATE TABLE orders (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    user_id BIGINT NOT NULL,
    total_amount DECIMAL(10, 2) NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_orders_user_id ON orders(user_id);
```

## 3. Root Cause Analysis
Sử dụng `UUID v4` sinh ra một chuỗi ngẫu nhiên 128-bit (16 bytes). So với `BIGINT` (8 bytes), kích thước của UUID gấp đôi. Điều này dẫn đến các vấn đề cốt lõi sau:
- **Index Fragmentation (Phân mảnh Chỉ mục)**: PostgreSQL sử dụng B-Tree cho Primary Key index. B-Tree tối ưu cho việc chèn dữ liệu tuần tự. Do UUID v4 là ngẫu nhiên, các node mới sinh ra nằm rải rác trên toàn bộ không gian index. Điều này gây ra hiện tượng Page Split liên tục trong index, dẫn đến phân mảnh nghiêm trọng.
- **Tăng I/O và Cache Miss (Page Thrashing)**: Với dữ liệu tuần tự (BIGINT), trang (page) mới nhất chứa index thường nằm trong RAM (shared_buffers). Ngược lại, dữ liệu ngẫu nhiên (UUID v4) buộc PostgreSQL phải load nhiều page ngẫu nhiên từ ổ đĩa (disk I/O) vào RAM để cập nhật index, gây ra tỷ lệ Cache Miss cao (tràn RAM).
- **Tăng Write Amplification (Khuếch đại Ghi)**: Bảng lớn kết hợp với WAL (Write-Ahead Logging) sẽ tốn rất nhiều dung lượng ổ cứng để lưu trữ các thay đổi page thường xuyên của index.

## 4. Proposed Solutions
Để giải quyết bài toán giữa yêu cầu sinh khóa phân tán và hiệu năng cơ sở dữ liệu, chúng ta có các giải pháp sau:
1. **Sử dụng BIGINT kết hợp Snowflake ID**: Mặc dù là BIGINT (8 bytes), nhưng giá trị sinh ra dựa trên timestamp, MAC address và sequence, đảm bảo tính phân tán và tuần tự.
2. **Sử dụng UUID v7**: Chuẩn UUID mới (RFC 9562) chèn timestamp vào các bit đầu tiên của UUID, giúp dữ liệu có tính tuần tự (time-ordered) giải quyết vấn đề phân mảnh B-Tree, trong khi vẫn giữ cấu trúc 16 bytes.
3. **Giữ BIGINT cho Internal ID và sinh UUID (bất kỳ version) cho External ID (Public)**: Tối ưu hiệu năng bên trong CSDL, đồng thời che giấu dữ liệu ra bên ngoài.

## 5. Solution Implementation

**Giải pháp 1: Sử dụng UUID v7 (Khuyên dùng nếu bắt buộc dùng UUID)**

Nếu hệ thống PostgreSQL của bạn chưa hỗ trợ native UUID v7, bạn có thể triển khai hàm tạo UUID v7 thông qua PL/pgSQL hoặc gọi trực tiếp từ Application Layer (Java/Spring Boot). Dưới đây là cách định nghĩa UUID v7 trong PostgreSQL:

```sql
-- Tạo hàm sinh UUID v7 trong PostgreSQL
CREATE OR REPLACE FUNCTION uuid_generate_v7()
RETURNS uuid
AS $$
DECLARE
    unix_ts_ms bytea;
    uuid_bytes bytea;
BEGIN
    unix_ts_ms = substring(int8send(floor(extract(epoch from clock_timestamp()) * 1000)::bigint) from 3);
    -- Sinh 10 byte ngẫu nhiên
    uuid_bytes = gen_random_bytes(10);
    -- Ghép timestamp (6 byte) và random bytes (10 byte)
    uuid_bytes = unix_ts_ms || uuid_bytes;
    -- Thiết lập version (7) và variant (10)
    uuid_bytes = set_byte(uuid_bytes, 6, (b'0111' || get_byte(uuid_bytes, 6)::bit(4))::integer);
    uuid_bytes = set_byte(uuid_bytes, 8, (b'10' || get_byte(uuid_bytes, 8)::bit(6))::integer);
    RETURN encode(uuid_bytes, 'hex')::uuid;
END
$$ LANGUAGE plpgsql VOLATILE;

-- Áp dụng cho bảng dữ liệu
CREATE TABLE orders_v7 (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v7(),
    user_id BIGINT NOT NULL,
    total_amount DECIMAL(10, 2) NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);
```

**Giải pháp 2: Sử dụng BIGINT với Snowflake ID (Application-Side)**

Trong Spring Boot (Java), cấu hình Snowflake ID generator thay vì UUID, và lưu dưới dạng `BIGINT` trong CSDL.

```java
// Java: Sử dụng thư viện ngoài hoặc tự build Snowflake (vd: Twitter Snowflake, TSID, Sonyflake)
@Entity
@Table(name = "orders_snowflake")
public class Order {
    @Id
    // Giả sử có một Custom Generator sử dụng Snowflake
    @GeneratedValue(generator = "snowflake-id-generator") 
    @GenericGenerator(name = "snowflake-id-generator", strategy = "com.example.SnowflakeIdGenerator")
    private Long id; // BIGINT (8 bytes)

    @Column(name = "user_id", nullable = false)
    private Long userId;

    // ... các trường khác
}
```

## 6. Trade-offs (Ưu/Nhược điểm)

| Tiêu chí | `UUID v4` (Ngẫu nhiên) | `UUID v7` (Time-ordered) | `BIGINT` (Sequence/Identity) | `BIGINT` (Snowflake ID) |
| :--- | :--- | :--- | :--- | :--- |
| **Kích thước lưu trữ** | 16 bytes | 16 bytes | 8 bytes | 8 bytes |
| **Tính tuần tự (Index/B-Tree)**| Rất kém (Page split nhiều)| Tốt (Giảm phân mảnh) | Hoàn hảo | Tốt (Giống UUID v7) |
| **Khả năng đoán trước** | Không thể đoán | Có thể đoán timestamp | Rất dễ đoán | Rất khó đoán |
| **Độc lập phân tán** | Có (Client-side gen) | Có (Client-side gen) | Không (DB gen) | Có (Client/Worker gen) |
| **Hiệu năng I/O** | Rất thấp (Cache miss cao)| Cao | Rất cao | Rất cao |

## 7. Best Practices (Thực hành chuẩn)
- **Tuyệt đối tránh UUID v4 cho Primary Key** trên các bảng có số lượng ghi (INSERT) lớn. Nếu đã dùng, hãy cân nhắc chiến lược migration sang UUID v7 hoặc cấu trúc khác.
- **Ưu tiên sử dụng Snowflake ID (BIGINT)** cho hệ thống Microservices quy mô lớn nếu hiệu suất và không gian lưu trữ là tối quan trọng, vì kích thước khóa bằng phân nửa UUID và hiệu suất sinh B-Tree index vượt trội.
- **Sử dụng UUID v7** nếu ứng dụng bắt buộc phải dùng chuẩn UUID để tích hợp với các hệ thống bên ngoài hoặc tuân thủ quy tắc kiến trúc chung, đảm bảo vừa phân tán vừa giảm thiểu phân mảnh B-Tree.
- **Mô hình Hybrid**: Đối với các hệ thống cần bảo mật ID ra ngoài nhưng vẫn cần hiệu năng cao nội bộ, hãy sử dụng `BIGINT` `IDENTITY` làm Primary Key (chỉ dùng nội bộ) và sinh thêm một cột `public_id UUID v4` với một `UNIQUE INDEX` (sử dụng khi trả ID ra API cho Frontend/Bên thứ ba).
