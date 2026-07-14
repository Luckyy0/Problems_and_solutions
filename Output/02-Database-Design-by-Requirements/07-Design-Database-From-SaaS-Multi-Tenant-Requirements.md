# Chương 7: Thiết kế cơ sở dữ liệu cho hệ thống SaaS Multi-Tenant

## 1. Phân tích yêu cầu nghiệp vụ
Hệ thống phần mềm dịch vụ (SaaS - Software as a Service) Multi-Tenant (đa khách thuê) yêu cầu một cơ sở dữ liệu có khả năng lưu trữ dữ liệu của nhiều tổ chức/khách hàng (tenant) trong cùng một cơ sở hạ tầng duy nhất.
**Bài toán cốt lõi**: Đảm bảo tính cách ly dữ liệu (Data Isolation) tuyệt đối giữa các tenant, khả năng mở rộng quy mô (Scalability) linh hoạt theo sự gia tăng của khách hàng, và duy trì hiệu năng truy vấn ổn định để tránh hiện tượng "hàng xóm ồn ào" (Noisy Neighbor).
**Đặc thù tải**:
- **Read-heavy**: Các truy vấn xem báo cáo, dashboard tổng hợp, và danh sách dữ liệu được thực hiện liên tục với cường độ lớn.
- **Write**: Dữ liệu giao dịch được ghi theo từng tenant hoàn toàn độc lập với nhau, đòi hỏi tính nhất quán nội bộ tenant.
- **Tính tùy biến**: Các tenant khác nhau có thể yêu cầu khả năng cấu hình và mở rộng cấu trúc dữ liệu (Custom Fields) riêng biệt.

## 2. Xác định Entity và Relationship
Các thực thể cốt lõi hình thành nên kiến trúc SaaS:
- `Tenant`: Đại diện cho một tổ chức doanh nghiệp hoặc khách hàng cá nhân sử dụng dịch vụ.
- `User`: Người dùng cụ thể trực thuộc một `Tenant` nhất định.
- `Role` & `Permission`: Hệ thống phân quyền chức năng và dữ liệu trong phạm vi của một tenant.
- `Subscription`: Quản lý thông tin gói dịch vụ, chu kỳ thanh toán mà `Tenant` đang đăng ký sử dụng.
- `Tenant_Config`: Lưu trữ các tùy chọn cấu hình hệ thống (Settings) dành riêng cho từng `Tenant`.
- `Business_Data` (Ví dụ: `Invoice`, `Order`): Dữ liệu giao dịch nghiệp vụ cốt lõi gắn liền và thuộc sở hữu của một `Tenant`.

## 3. Thiết kế ERD
```mermaid
erDiagram
    TENANT ||--o{ USER : "has"
    TENANT ||--o{ ROLE : "defines"
    TENANT ||--o{ SUBSCRIPTION : "subscribes"
    TENANT ||--|| TENANT_CONFIG : "configures"
    TENANT ||--o{ INVOICE : "owns"
    
    USER }|--|| ROLE : "assigned"
    USER ||--o{ INVOICE : "creates"
    
    TENANT {
        uuid id PK
        string name
        string domain
        string status
        timestamp created_at
    }
    
    TENANT_CONFIG {
        uuid tenant_id PK, FK
        jsonb settings
    }
    
    USER {
        uuid id PK
        uuid tenant_id FK
        string email
        string password_hash
        uuid role_id FK
    }
    
    ROLE {
        uuid id PK
        uuid tenant_id FK
        string name
        jsonb permissions
    }
    
    SUBSCRIPTION {
        uuid id PK
        uuid tenant_id FK
        string plan_name
        date start_date
        date end_date
    }
    
    INVOICE {
        uuid id PK
        uuid tenant_id FK
        uuid created_by FK
        decimal amount
        string status
    }
```

## 4. Chuẩn hóa (1NF → 3NF/BCNF)
- **1NF (Đảm bảo tính nguyên tử)**: Đối với trường hợp cấu hình hệ thống hoặc quyền hạn (permissions) không có cấu trúc cố định, dữ liệu không lưu trữ bằng chuỗi phân tách bởi dấu phẩy mà tận dụng chuẩn `JSONB` trong PostgreSQL, bảo toàn tính nguyên tử trên tầng ứng dụng.
- **2NF (Loại bỏ phụ thuộc từng phần)**: Tất cả bảng nghiệp vụ đều đảm bảo các thuộc tính không khóa phải phụ thuộc hoàn toàn vào khóa chính (`id`).
- **3NF (Loại bỏ phụ thuộc bắc cầu)**: Thiết kế tách biệt thông tin chi tiết gói cước ra khỏi bảng `TENANT`. Bảng `SUBSCRIPTION` chỉ tham chiếu `plan_name` (hoặc `plan_id` thuộc một bảng hệ thống độc lập), giúp bảo đảm tính không dư thừa của thông tin gói cước.

## 5. Xác định khóa chính, khóa ngoại
- **Sử dụng UUID (v4 hoặc v7)**: Bắt buộc dùng làm Khóa chính (Primary Key). Trong hệ thống SaaS, ID tự tăng dạng `BigInt` sẽ dẫn đến lộ lọt thông tin quy mô hệ thống (khách hàng biết được họ là khách thứ mấy). Dùng UUID đảm bảo an toàn tuyệt đối, tránh xung đột ID khi phân tán dữ liệu.
- **Composite Key & Tenant-Id in Every Table**: Thiết kế chủ đích đưa trường `tenant_id` vào mọi bảng nghiệp vụ. Mô hình này (Tenant-Id in Every Table) giúp tạo Index bao trùm trên `(tenant_id, id)`, hỗ trợ chia tách dữ liệu theo Shard hoặc sử dụng Row-Level Security (RLS) hiệu quả nhất.

## 6. Thiết kế index
- **B-Tree Index cơ bản**: Luôn tạo index trên trường `tenant_id` của tất cả các bảng. Truy vấn SaaS luôn đi kèm mệnh đề `WHERE tenant_id = ?`. Áp dụng Composite Index `(tenant_id, created_at)` cho các màn hình truy xuất danh sách mới nhất.
- **Unique Partial Index**: Thay vì giới hạn ràng buộc duy nhất trên toàn bảng, ta mở rộng Unique Constraint dựa trên Tenant. Ví dụ: Email người dùng chỉ cần duy nhất trong một tenant: `CREATE UNIQUE INDEX idx_user_email_tenant ON users (tenant_id, email);`.
- **GIN Index**: Triển khai trên trường `settings` (`JSONB`) của bảng `TENANT_CONFIG` để tối ưu hóa truy vấn cấu hình động theo dạng object key-value ở tốc độ cao.

## 7. Thiết kế transaction
- **Mức độ cô lập (Isolation Level)**: Sử dụng **Read Committed** làm mặc định để đảm bảo hiệu suất. Đối với những luồng nghiệp vụ cốt lõi nhạy cảm như gia hạn `Subscription`, trừ tiền hóa đơn, áp dụng **Repeatable Read** hoặc cấp khóa bi quan (Pessimistic Locking) với mệnh đề `SELECT ... FOR UPDATE` nhằm ngăn chặn Deadlock và Race Condition khi nhiều tiến trình từ cùng một Tenant tương tác đồng thời.

## 8. Thiết kế cache
- Thông tin định danh của Tenant và cấu hình `Tenant_Config` hiếm khi thay đổi nhưng lại được yêu cầu liên tục trong mọi request từ hệ thống phân quyền (Middleware).
- Thiết lập Redis Cluster làm bộ nhớ đệm: Cache dữ liệu bằng chuẩn định dạng `tenant:{tenant_id}:config`.
- **Cache Invalidation**: Triển khai cơ chế Pub/Sub qua Redis, khi admin thực hiện cập nhật cấu hình cho Tenant, hệ thống ngay lập tức phát đi tín hiệu xóa (evict) key hiện tại hoặc cập nhật đè (upsert) nhằm duy trì tính nhất quán mà không phải truy vấn lại DB.

## 9. Thiết kế phân vùng / Sharding
Kiến trúc Multi-Tenant Database tiến hóa theo ba cấp độ (Isolation Models):
- **Shared Database, Shared Schema (Khuyên dùng ban đầu)**: Mọi tenant chung một bảng, nhận diện qua `tenant_id`. Chiến lược tối ưu chi phí hạ tầng, dễ dàng cập nhật schema.
- **Shared Database, Separate Schema**: Mỗi tenant sở hữu một Schema độc lập trên PostgreSQL. Tăng độ cách ly nhưng gây quá tải metadata nếu hệ thống vượt ngưỡng hàng nghìn tenants.
- **Separate Database**: Cơ sở dữ liệu vật lý riêng biệt cho từng Tenant, thường dành cho khách hàng Enterprise với yêu cầu Compliance nghiêm ngặt.
**Sharding Strategy**: Ở kiến trúc Shared Schema khi dữ liệu tiến sát ngưỡng Terabytes, thực hiện phân vùng ngang (Horizontal Sharding) thông qua các công cụ như Citus Data, định tuyến (Routing) dữ liệu dựa trên partition key là `tenant_id`.

## 10. Các lỗi thiết kế thường gặp
- **Cross-Tenant Data Leak**: Lỗi nghiêm trọng nhất, do lập trình viên sơ ý quên truyền biến `tenant_id` trong câu lệnh SQL khiến khách hàng A nhìn thấy dữ liệu của khách hàng B.
- **Noisy Neighbor Problem**: Không cô lập tài nguyên phần cứng, khiến một tenant thực hiện câu query phức tạp rút cạn IOPS và RAM, gây treo toàn bộ dịch vụ cho các tenant khác.
- **Triển khai Auto-Increment chung**: Lộ bí mật thương mại về số lượng bản ghi hoặc khách hàng.

## 11. Trade-offs
| Tiêu chí | Shared Schema (PostgreSQL) | Separate Database (PostgreSQL) | Schemaless NoSQL (MongoDB) |
| --- | --- | --- | --- |
| **Bảo mật / Cách ly** | Thấp (Yêu cầu RLS chặn lỗi ở tầng app) | Cực cao (Cách ly vật lý) | Thấp (Mọi dữ liệu dạng Collection) |
| **Chi phí hạ tầng** | Rất thấp (Tối ưu resource pool) | Cực cao (Overhead connection lớn) | Trung bình |
| **Linh hoạt dữ liệu** | Hạn chế (Fixed Schema + JSONB) | Cứng nhắc (Schema per DB) | Cực kỳ linh hoạt (Schema-less) |
| **Scale / Maintenance**| Phức tạp khi scale lớn (Cần Sharding)| Khó cập nhật DDL cho hàng nghìn DB| Dễ dàng scale ngang (Horizontal) |

## 12. Triển khai PostgreSQL
Dưới đây là DDL thiết lập cơ sở dữ liệu Multi-Tenant sử dụng Row-Level Security (RLS) để cách ly dữ liệu tự động ở cấp độ Database (thay vì phụ thuộc tầng Code).

```sql
-- Kích hoạt extension hỗ trợ sinh UUID tự động
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- 1. Bảng cấu trúc tổ chức (Tenants)
CREATE TABLE tenants (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    name VARCHAR(255) NOT NULL,
    domain VARCHAR(255) UNIQUE NOT NULL,
    status VARCHAR(50) DEFAULT 'ACTIVE',
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- 2. Bảng Người dùng thuộc Tenant
CREATE TABLE users (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    tenant_id UUID NOT NULL REFERENCES tenants(id),
    email VARCHAR(255) NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    -- Email chỉ cần duy nhất trên quy mô 1 tenant
    CONSTRAINT uq_users_tenant_email UNIQUE (tenant_id, email)
);

-- 3. Bảng dữ liệu giao dịch hóa đơn
CREATE TABLE invoices (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    tenant_id UUID NOT NULL REFERENCES tenants(id),
    amount DECIMAL(15, 2) NOT NULL,
    status VARCHAR(50) DEFAULT 'PENDING',
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- 4. Kích hoạt tính năng bảo mật hàng (Row-Level Security)
ALTER TABLE users ENABLE ROW LEVEL SECURITY;
ALTER TABLE invoices ENABLE ROW LEVEL SECURITY;

-- 5. Thiết lập Policy bắt buộc cách ly dữ liệu
-- Middleware tại ứng dụng cần chạy lệnh SET app.current_tenant_id = '...' trước mỗi query
CREATE POLICY tenant_isolation_users ON users 
    USING (tenant_id = current_setting('app.current_tenant_id')::UUID);

CREATE POLICY tenant_isolation_invoices ON invoices 
    USING (tenant_id = current_setting('app.current_tenant_id')::UUID);

-- 6. Tối ưu hóa hiệu năng truy vấn thông qua Index
CREATE INDEX idx_users_tenant_id ON users(tenant_id);
CREATE INDEX idx_invoices_tenant_id ON invoices(tenant_id);

-- 7. Seed dữ liệu mẫu (Mock Data)
INSERT INTO tenants (id, name, domain) VALUES 
('11111111-1111-1111-1111-111111111111', 'Acme Corp', 'acme.com'),
('22222222-2222-2222-2222-222222222222', 'Tech Solutions', 'techsolutions.io');

INSERT INTO users (tenant_id, email, password_hash) VALUES 
('11111111-1111-1111-1111-111111111111', 'admin@acme.com', 'hashed_1'),
('22222222-2222-2222-2222-222222222222', 'admin@techsolutions.io', 'hashed_2');
```
