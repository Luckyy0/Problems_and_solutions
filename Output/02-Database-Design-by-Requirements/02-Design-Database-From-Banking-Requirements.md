# Chapter 02: Thiết kế Cơ sở Dữ liệu từ Yêu cầu Nghiệp vụ Ngân hàng

## 1. Phân tích yêu cầu nghiệp vụ
Hệ thống ngân hàng cốt lõi (Core Banking) hoặc ví điện tử phải xử lý một lượng lớn các giao dịch tài chính với độ chính xác tuyệt đối.
- **Đặc thù tải**: Hệ thống chịu tải cả Read (truy vấn số dư, lịch sử giao dịch) và Write (chuyển tiền, nạp/rút tiền). Tuy nhiên, Write mang tính chất quan trọng sống còn, yêu cầu tính nhất quán (Consistency) 100%. Tỷ lệ Read/Write thường là 10:1 hoặc 5:1.
- **Yêu cầu quan trọng**:
  - Không bao giờ được phép mất tiền hoặc tạo ra tiền từ hư vô.
  - Phải ghi nhận lịch sử thay đổi số dư chi tiết.
  - Xử lý đồng thời (Concurrency) cao khi nhiều giao dịch cùng tác động vào một tài khoản.

## 2. Xác định Entity và Relationship
Các thực thể (Entity) cốt lõi trong hệ thống:
- **Customer**: Lưu trữ thông tin định danh của khách hàng (KYC).
- **Account**: Thông tin tài khoản ngân hàng của khách hàng (số dư hiện tại, trạng thái, loại tiền tệ). Một Customer có thể có nhiều Account (1-N).
- **Transaction**: Thông tin chi tiết của một giao dịch tài chính (chuyển tiền từ tài khoản nguồn sang tài khoản đích, số tiền, thời gian, trạng thái).
- **Account_Ledger (Sổ cái)**: Lưu trữ lịch sử biến động số dư cho từng tài khoản. Mỗi Transaction sẽ sinh ra ít nhất hai bản ghi Ledger (một cho tài khoản nguồn, một cho tài khoản đích).

## 3. Thiết kế ERD
Sử dụng biểu đồ ERD để mô hình hóa cấu trúc dữ liệu.

```mermaid
erDiagram
    CUSTOMER {
        bigint id PK
        string full_name
        string identity_number
        string status
        timestamp created_at
    }
    ACCOUNT {
        bigint id PK
        bigint customer_id FK
        string account_number
        decimal balance
        string currency
        string status
        int version
    }
    TRANSACTION {
        uuid id PK
        bigint from_account_id FK
        bigint to_account_id FK
        decimal amount
        string currency
        string status
        timestamp created_at
    }
    ACCOUNT_LEDGER {
        bigint id PK
        bigint account_id FK
        uuid transaction_id FK
        decimal amount_change
        decimal balance_after
        timestamp created_at
    }

    CUSTOMER ||--o{ ACCOUNT : "has"
    ACCOUNT ||--o{ TRANSACTION : "sends/receives"
    ACCOUNT ||--o{ ACCOUNT_LEDGER : "has history"
    TRANSACTION ||--o{ ACCOUNT_LEDGER : "generates"
```

## 4. Chuẩn hóa (1NF → 3NF/BCNF)
Thiết kế dữ liệu ngân hàng đòi hỏi tính toàn vẹn cao nên việc chuẩn hóa lên 3NF là bắt buộc:
- **1NF**: Các cột mang giá trị nguyên tử (không lưu mảng hay JSON cho số dư hay trạng thái).
- **2NF**: Không có phụ thuộc một phần vào khóa chính. Bảng `ACCOUNT_LEDGER` dựa trên `id` đơn lập, các thuộc tính phụ thuộc hoàn toàn vào `id`.
- **3NF**: Không có thuộc tính không khóa nào phụ thuộc vào thuộc tính không khóa khác. Tên khách hàng nằm ở bảng `CUSTOMER`, `ACCOUNT` chỉ giữ `customer_id`.
- **Denormalization (Phi chuẩn hóa)**: Cột `balance` trong bảng `ACCOUNT` thực tế là kết quả cộng dồn của `ACCOUNT_LEDGER`. Mặc dù vi phạm chuẩn hóa (do có thể tính toán được), nhưng trong thực tế, phi chuẩn hóa cột `balance` là bắt buộc để truy vấn số dư O(1) thay vì O(N).

## 5. Xác định khóa chính, khóa ngoại
- **Customer / Account / Account_Ledger**: Dùng `BigInt` (sequence/identity) làm khóa chính vì tốc độ insert nhanh, index gọn nhẹ, thích hợp với các bảng tăng trưởng đều và truy vấn phân trang.
- **Transaction**: Dùng `UUID` (ưu tiên UUIDv7 để sắp xếp được theo thời gian) làm khóa chính nhằm tránh lộ số lượng giao dịch, đồng thời cho phép tạo ID ngay từ phía ứng dụng (Client-side ID generation) giúp đảm bảo tính Idempotency khi mạng chập chờn.
- Khóa ngoại (Foreign Key) là bắt buộc để đảm bảo tính toàn vẹn tham chiếu.

## 6. Thiết kế index
- Bảng `ACCOUNT`: B-Tree index trên `account_number` (Unique) và `customer_id`.
- Bảng `TRANSACTION`: B-Tree index trên `from_account_id`, `to_account_id` để tối ưu truy vấn lịch sử giao dịch. Partial index trên `status` (ví dụ: `WHERE status = 'PENDING'`) cho background worker xử lý giao dịch treo.
- Bảng `ACCOUNT_LEDGER`: B-Tree index trên `(account_id, created_at DESC)` để lấy sao kê tài khoản nhanh chóng.

## 7. Thiết kế transaction
Hệ thống tài chính phải tuân thủ nghiêm ngặt tính chất ACID:
- **Isolation Level**: Dùng `READ COMMITTED` (mặc định của PostgreSQL) kết hợp với **Optimistic Locking** (cột `version` trên bảng `ACCOUNT`) để kiểm soát đồng thời (Concurrency Control). Nếu hai giao dịch cùng trừ tiền một lúc, giao dịch commit sau sẽ bị lỗi do `version` thay đổi, cần phải retry.
- Hoặc sử dụng **Pessimistic Locking** (`SELECT ... FOR UPDATE`) để khóa hàng dữ liệu của `ACCOUNT` khi thực hiện giao dịch. Điều này tránh hiện tượng `Lost Update` nhưng làm giảm Throughput. Cần sắp xếp khóa theo thứ tự `account_id` để tránh `Deadlock`.

## 8. Thiết kế cache
- Thông tin tĩnh như profile khách hàng (`CUSTOMER`) có thể được lưu trữ trên Redis với cấu trúc Hash hoặc String, TTL vài giờ.
- Không bao giờ lưu `balance` trên cache làm nguồn chân lý (Source of Truth). Cache chỉ dùng để hiển thị nhanh số dư tạm thời (nếu có yêu cầu từ UX). Mọi giao dịch sửa đổi số dư phải tương tác trực tiếp với Database.

## 9. Thiết kế phân vùng / Sharding
Khi bảng `TRANSACTION` và `ACCOUNT_LEDGER` phình to lên hàng tỷ bản ghi:
- **Table Partitioning**: Phân vùng bảng theo thời gian (ví dụ: mỗi tháng một partition theo cột `created_at`). Giúp drop dữ liệu cũ nhanh và quét dữ liệu trong một tháng hiệu quả.
- **Sharding**: Phân tán dữ liệu `ACCOUNT` và `LEDGER` trên nhiều server vật lý dựa trên Hash của `account_id`. Khi thực hiện giao dịch chéo shard, cần cân nhắc sử dụng giao dịch phân tán (Distributed Transaction) thông qua Two-Phase Commit (2PC) hoặc Saga Pattern.

## 10. Các lỗi thiết kế thường gặp
- **Tính toán số dư bằng UPDATE thay vì LEDGER**: Việc chỉ dùng `UPDATE accounts SET balance = balance - 100` dễ mất dấu vết giao dịch, không đối soát (Reconciliation) được. Cần kết hợp Event Sourcing bằng `ACCOUNT_LEDGER`.
- **Deadlock do khóa chéo**: Giao dịch A chuyển tiền từ TK 1 sang TK 2, Giao dịch B chuyển tiền từ TK 2 sang TK 1 cùng lúc. Cả hai đều khóa `account_id` đầu tiên của mình và chờ tài khoản kia. Giải pháp: Luôn luôn khóa account có ID nhỏ hơn trước (`ORDER BY id`).
- **Lưu trữ tiền tệ bằng FLOAT/DOUBLE**: Gây sai số dấu phẩy động. Giải pháp: Luôn dùng kiểu `DECIMAL/NUMERIC`.

## 11. Trade-offs
- So với các CSDL NoSQL (như MongoDB hay Cassandra): CSDL quan hệ như PostgreSQL chậm hơn trong việc ghi (do cơ chế WAL, Index maintenance, ACID) nhưng nó là bắt buộc với ngân hàng nhờ vào khả năng kiểm soát Transaction mạnh mẽ. NoSQL có thể được sử dụng làm cơ sở dữ liệu Event Store (lưu raw log) nhưng không phù hợp cho bảng Account chính yếu.
- **Pessimistic vs Optimistic Locking**: Pessimistic an toàn tuyệt đối nhưng dễ nghẽn cổ chai (bottleneck) nếu một tài khoản merchant nhận hàng nghìn lượt thanh toán cùng giây. Optimistic Locking có throughput cao hơn trong môi trường ít xung đột nhưng phải handle vòng lặp retry trong Application code.

## 12. Triển khai PostgreSQL
Script SQL DDL để khởi tạo cấu trúc cho bài toán ngân hàng.

```sql
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

CREATE TABLE customers (
    id BIGSERIAL PRIMARY KEY,
    full_name VARCHAR(255) NOT NULL,
    identity_number VARCHAR(50) UNIQUE NOT NULL,
    status VARCHAR(20) DEFAULT 'ACTIVE',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE accounts (
    id BIGSERIAL PRIMARY KEY,
    customer_id BIGINT NOT NULL REFERENCES customers(id),
    account_number VARCHAR(50) UNIQUE NOT NULL,
    balance NUMERIC(19, 4) DEFAULT 0.0000 CHECK (balance >= 0),
    currency VARCHAR(3) DEFAULT 'VND',
    status VARCHAR(20) DEFAULT 'ACTIVE',
    version INT DEFAULT 1, -- Optimistic locking
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_accounts_customer_id ON accounts(customer_id);

CREATE TABLE transactions (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    from_account_id BIGINT REFERENCES accounts(id),
    to_account_id BIGINT REFERENCES accounts(id),
    amount NUMERIC(19, 4) NOT NULL CHECK (amount > 0),
    currency VARCHAR(3) DEFAULT 'VND',
    status VARCHAR(20) DEFAULT 'PENDING',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_transactions_from_to ON transactions(from_account_id, to_account_id);
CREATE INDEX idx_transactions_status ON transactions(status) WHERE status = 'PENDING';

CREATE TABLE account_ledger (
    id BIGSERIAL PRIMARY KEY,
    account_id BIGINT NOT NULL REFERENCES accounts(id),
    transaction_id UUID NOT NULL REFERENCES transactions(id),
    amount_change NUMERIC(19, 4) NOT NULL,
    balance_after NUMERIC(19, 4) NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_ledger_account_time ON account_ledger(account_id, created_at DESC);

-- Sample Data
INSERT INTO customers (full_name, identity_number) 
VALUES ('Nguyen Van A', '001090000001'), ('Tran Thi B', '001090000002');

INSERT INTO accounts (customer_id, account_number, balance) 
VALUES (1, '1000001', 5000000.0000), (2, '1000002', 1000000.0000);

-- Transaction Process (Pessimistic Locking + Version)
BEGIN;

-- Lock accounts consistently (order by ID) to prevent deadlock
SELECT * FROM accounts WHERE id IN (1, 2) ORDER BY id FOR UPDATE;

-- Deduct from account 1
UPDATE accounts 
SET balance = balance - 1000000.0000, version = version + 1 
WHERE id = 1 AND balance >= 1000000.0000;

-- Add to account 2
UPDATE accounts 
SET balance = balance + 1000000.0000, version = version + 1 
WHERE id = 2;

-- Record transaction
INSERT INTO transactions (id, from_account_id, to_account_id, amount, status)
VALUES ('a0eebc99-9c0b-4ef8-bb6d-6bb9bd380a11', 1, 2, 1000000.0000, 'COMPLETED');

-- Ledger for account 1
INSERT INTO account_ledger (account_id, transaction_id, amount_change, balance_after)
VALUES (1, 'a0eebc99-9c0b-4ef8-bb6d-6bb9bd380a11', -1000000.0000, 4000000.0000);

-- Ledger for account 2
INSERT INTO account_ledger (account_id, transaction_id, amount_change, balance_after)
VALUES (2, 'a0eebc99-9c0b-4ef8-bb6d-6bb9bd380a11', 1000000.0000, 2000000.0000);

COMMIT;
```
