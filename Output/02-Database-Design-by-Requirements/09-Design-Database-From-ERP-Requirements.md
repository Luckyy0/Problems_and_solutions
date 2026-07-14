# Chương 09: Thiết kế cơ sở dữ liệu cho hệ thống ERP

## 1. Phân tích yêu cầu nghiệp vụ
Hệ thống ERP quản lý toàn bộ các nguồn lực cốt lõi của doanh nghiệp như nhân sự, bán hàng, tồn kho, và kế toán tài chính.
- Bài toán: Tạo ra một nguồn sự thật duy nhất (Single Source of Truth) để tránh việc phân mảnh dữ liệu giữa các phòng ban.
- Đặc thù tải: Write-Heavy trong hoạt động giao dịch nghiệp vụ hàng ngày (nhập/xuất kho, tạo đơn hàng, hạch toán kế toán) nhưng lại Read-Heavy vào cuối kỳ khi truy xuất báo cáo, với tỷ lệ Read/Write có thể ở mức 60/40. Hệ thống đòi hỏi mức độ nhất quán dữ liệu mạnh (Strong Consistency), không được phép xảy ra Eventual Consistency trong phân hệ lõi như tài chính.

## 2. Xác định Entity và Relationship
Các thực thể cốt lõi cho một phiên bản ERP cơ bản bao gồm:
- **Party**: Thực thể đại diện cho người dùng, khách hàng, và nhà cung cấp (`Company`, `Employee`, `Partner`).
- **Product & Inventory**: Thực thể định nghĩa hàng hóa và tồn kho (`Product`, `Warehouse`, `Inventory_Ledger`).
- **Sales & Purchase**: Thực thể lưu trữ giao dịch thương mại (`Sales_Order`, `Order_Line`).
- **Accounting**: Thực thể ghi sổ kế toán kép (`Chart_of_Account`, `Journal_Entry`, `Journal_Line`).

## 3. Thiết kế ERD
```mermaid
erDiagram
    COMPANY ||--o{ EMPLOYEE : employs
    COMPANY ||--o{ WAREHOUSE : owns
    COMPANY ||--o{ JOURNAL_ENTRY : records
    
    PRODUCT ||--o{ INVENTORY_LEDGER : tracks
    WAREHOUSE ||--o{ INVENTORY_LEDGER : contains
    
    PARTNER ||--o{ SALES_ORDER : places
    
    SALES_ORDER ||--|{ ORDER_LINE : contains
    PRODUCT ||--o{ ORDER_LINE : includes
    
    JOURNAL_ENTRY ||--|{ JOURNAL_LINE : contains
    CHART_OF_ACCOUNT ||--o{ JOURNAL_LINE : uses
    
    PARTNER {
        uuid id PK
        string name
        string type
    }
    PRODUCT {
        uuid id PK
        string sku
        decimal price
    }
    SALES_ORDER {
        uuid id PK
        uuid partner_id FK
        string status
    }
    ORDER_LINE {
        uuid id PK
        uuid order_id FK
        uuid product_id FK
        int quantity
        decimal unit_price
    }
    JOURNAL_ENTRY {
        uuid id PK
        uuid company_id FK
        date posting_date
        string status
    }
    JOURNAL_LINE {
        uuid id PK
        uuid entry_id FK
        uuid account_id FK
        decimal debit
        decimal credit
    }
```

## 4. Chuẩn hóa (1NF → 3NF/BCNF)
Quá trình chuẩn hóa rất quan trọng nhằm đảm bảo tính toàn vẹn của dữ liệu kế toán:
- **1NF**: Mọi thuộc tính của các bảng `Order_Line`, `Journal_Line` là nguyên tử, không chứa mảng hay cấu trúc dữ liệu phức tạp.
- **2NF**: Các thuộc tính không khóa đều phụ thuộc hoàn toàn vào khóa chính của từng bảng. Giá trị `unit_price` được lưu độc lập tại bảng `Order_Line` để ghi lại giá tại thời điểm giao dịch.
- **3NF**: Các thuộc tính không khóa không phụ thuộc bắc cầu vào nhau. Chẳng hạn, địa chỉ khách hàng chỉ tồn tại trong `Partner`, không xuất hiện lặp lại ở `Sales_Order`.

## 5. Xác định khóa chính, khóa ngoại
- Khóa chính (Primary Key): Sử dụng UUID (phiên bản 7) cho các thực thể để phân tán rủi ro xung đột ID trên nhiều hệ thống phân tán và bảo toàn được thứ tự thời gian, giảm thiểu hiện tượng Index Fragmentation.
- Khóa ngoại (Foreign Key): Được quy định chặt chẽ với ràng buộc `ON DELETE RESTRICT` để tránh những thay đổi nguy hiểm theo chuỗi, như xóa `Chart_of_Account` sẽ làm hỏng dữ liệu kế toán trước đó.

## 6. Thiết kế index
- B-Tree Index: Sử dụng đối với các trường khóa ngoại như `partner_id`, `account_id` và trường hay tìm kiếm như `posting_date` để tăng tốc độ nối bảng.
- Composite Index: Tạo các index kết hợp, ví dụ trên bảng `journal_lines(account_id, posting_date)` nhằm tối ưu tốc độ kết xuất báo cáo sổ cái tài khoản.
- Partial Index: Dành cho các đơn hàng chưa xử lý, `CREATE INDEX idx_pending_orders ON sales_order(status) WHERE status = 'PENDING'`.

## 7. Thiết kế transaction
- Tính ACID là bắt buộc. Đặc biệt ở hệ thống kế toán kép, bất kỳ một transaction (Journal Entry) nào cũng phải bảo đảm tổng số nợ (Debit) bằng tổng số có (Credit).
- Concurrency Control: Cần triển khai các cấu hình Optimistic Locking bằng việc thêm một cột `version` cho các bảng tài nguyên giới hạn (ví dụ hàng tồn kho) để ngăn hiện tượng Lost Update. Báo cáo kế toán cuối kỳ yêu cầu mức cô lập `REPEATABLE READ`.

## 8. Thiết kế cache
- Cache dữ liệu danh mục: Sử dụng Redis để lưu trữ `Chart_of_Account`, thông tin đối tác, danh mục sản phẩm vì chúng có tần suất Read cực lớn nhưng hiếm khi thay đổi.
- Không cache dữ liệu giao dịch tĩnh: Những thay đổi trạng thái tồn kho hay số dư kế toán phải được thao tác trực tiếp và đồng bộ với cơ sở dữ liệu chính, Redis không đóng vai trò Database trong trường hợp này nhằm tránh rủi ro mất mát dữ liệu do sự cố (Cache eviction/Crash).

## 9. Thiết kế phân vùng / Sharding
- Table Partitioning (Phân vùng bảng): Rất thiết yếu để cô lập các bản ghi theo thời gian, đặc biệt là bảng `Journal_Line` và `Inventory_Ledger`. Phân vùng thường được cấu hình theo từng năm hoặc từng tháng để giảm thiểu thời gian quét bảng toàn diện.
- Sharding không phải lựa chọn ưu tiên cho các nền tảng ERP chuẩn vì khó đảm bảo tính nhất quán (Referential Integrity), thay vào đó tiếp cận bằng Replication hoặc scale up phần cứng.

## 10. Các lỗi thiết kế thường gặp
- Tồn kho dạng số nguyên tĩnh: Thường xuyên bắt gặp lỗi lưu trường `stock_quantity` tĩnh trực tiếp trên bảng `Product`. Khi lượng tải truy cập đồng thời lớn, dữ liệu sẽ sai lệch và không thể kiểm chứng.
- Xóa mềm (Soft Delete) dữ liệu tài chính: Việc tạo chức năng xóa mềm trực tiếp vào bảng kế toán là không được phép. Trong ERP, các nghiệp vụ cần điều chỉnh đều phải thông qua quy trình tạo các bút toán đảo (Reversal Entry) để lưu vết lịch sử.
- Thiếu hệ thống dấu vết kiểm toán (Audit Trail): Không có bảng `Audit_Log` ghi lại sự thay đổi trạng thái và người thao tác lên đơn hàng và bút toán.

## 11. Trade-offs
- RDBMS so với NoSQL: PostgreSQL là bắt buộc nhờ đáp ứng khả năng join phức tạp và transaction mạnh mẽ. Hệ NoSQL như MongoDB không phù hợp do sự hạn chế về ACID nguyên bản và cấu trúc document dễ dẫn đến dư thừa phi cấu trúc trong nghiệp vụ tài chính.
- Modular Monolith so với Microservices: Microservice làm gia tăng tính phức tạp cho các giao dịch phân tán (Distributed Transactions). ERP truyền thống thường thành công hơn với kiến trúc Monolithic được chia module rõ ràng trong cùng một database, ví dụ như Odoo.

## 12. Triển khai PostgreSQL
Dưới đây là mã SQL DDL cấu trúc cốt lõi của phần kế toán và dữ liệu mẫu:

```sql
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

CREATE TABLE chart_of_accounts (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    code VARCHAR(20) UNIQUE NOT NULL,
    name VARCHAR(255) NOT NULL,
    account_type VARCHAR(50) NOT NULL CHECK (account_type IN ('ASSET', 'LIABILITY', 'EQUITY', 'REVENUE', 'EXPENSE')),
    is_active BOOLEAN DEFAULT TRUE
);

CREATE TABLE journal_entries (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    company_id UUID NOT NULL,
    posting_date DATE NOT NULL,
    status VARCHAR(50) DEFAULT 'DRAFT' CHECK (status IN ('DRAFT', 'POSTED', 'CANCELLED')),
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE journal_lines (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    entry_id UUID NOT NULL REFERENCES journal_entries(id) ON DELETE CASCADE,
    account_id UUID NOT NULL REFERENCES chart_of_accounts(id) ON DELETE RESTRICT,
    debit_amount DECIMAL(18, 4) DEFAULT 0 CHECK (debit_amount >= 0),
    credit_amount DECIMAL(18, 4) DEFAULT 0 CHECK (credit_amount >= 0),
    CONSTRAINT debit_or_credit CHECK (
        (debit_amount > 0 AND credit_amount = 0) OR 
        (debit_amount = 0 AND credit_amount > 0)
    )
);

CREATE INDEX idx_journal_lines_account_date ON journal_lines(account_id);
CREATE INDEX idx_journal_entries_date ON journal_entries(posting_date);

CREATE OR REPLACE FUNCTION check_journal_balance()
RETURNS TRIGGER AS $$
DECLARE
    total_debit DECIMAL(18,4);
    total_credit DECIMAL(18,4);
BEGIN
    IF NEW.status = 'POSTED' THEN
        SELECT COALESCE(SUM(debit_amount), 0), COALESCE(SUM(credit_amount), 0)
        INTO total_debit, total_credit
        FROM journal_lines
        WHERE entry_id = NEW.id;

        IF total_debit <> total_credit THEN
            RAISE EXCEPTION 'Balance mismatch: Debit %, Credit %', total_debit, total_credit;
        END IF;
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_check_journal_balance
BEFORE UPDATE OF status ON journal_entries
FOR EACH ROW EXECUTE FUNCTION check_journal_balance();

INSERT INTO chart_of_accounts (id, code, name, account_type) 
VALUES ('11111111-1111-1111-1111-111111111111', '111', 'Cash', 'ASSET'),
       ('22222222-2222-2222-2222-222222222222', '511', 'Revenue', 'REVENUE');

INSERT INTO journal_entries (id, company_id, posting_date, status) 
VALUES ('33333333-3333-3333-3333-333333333333', uuid_generate_v4(), CURRENT_DATE, 'DRAFT');

INSERT INTO journal_lines (entry_id, account_id, debit_amount, credit_amount) 
VALUES ('33333333-3333-3333-3333-333333333333', '11111111-1111-1111-1111-111111111111', 500.00, 0),
       ('33333333-3333-3333-3333-333333333333', '22222222-2222-2222-2222-222222222222', 0, 500.00);

UPDATE journal_entries SET status = 'POSTED' WHERE id = '33333333-3333-3333-3333-333333333333';
```
