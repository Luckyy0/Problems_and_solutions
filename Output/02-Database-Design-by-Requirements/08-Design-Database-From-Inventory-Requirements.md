# 08 - Thiết kế Cơ sở Dữ liệu từ Yêu cầu Hệ thống Quản lý Tồn kho (Inventory)

## 1. Phân tích yêu cầu nghiệp vụ
Hệ thống quản lý tồn kho (Inventory Management System) đóng vai trò cốt lõi trong các nền tảng E-commerce, ERP và chuỗi cung ứng.
- **Bài toán**: Theo dõi số lượng tồn kho khả dụng (available) và tồn kho thực tế (on-hand) của sản phẩm trong các kho hàng. Ghi nhận chi tiết mọi giao dịch làm thay đổi số lượng tồn (nhập, xuất, hủy, đặt hàng giữ chỗ). Đảm bảo không xảy ra tình trạng bán vượt quá số lượng (overselling) khi có nhiều yêu cầu đặt mua cùng một lúc.
- **Đặc thù tải**:
  - **Read Heavy**: Kiểm tra số lượng tồn kho trước khi người dùng thanh toán hoặc hiển thị trên trang sản phẩm.
  - **Write Heavy & High Concurrency**: Cập nhật số lượng tồn kho khi có Flash Sale hoặc đợt xả hàng, yêu cầu xử lý hàng ngàn giao dịch cập nhật tồn kho đồng thời. Đòi hỏi tính nhất quán (Consistency) tuyệt đối.

## 2. Xác định Entity và Relationship
Các thực thể cốt lõi trong hệ thống quản lý tồn kho bao gồm:
- **Product (Sản phẩm)**: Lưu thông tin chung của sản phẩm.
- **Warehouse (Kho hàng)**: Thông tin vật lý của điểm lưu trữ.
- **Inventory (Tồn kho)**: Mối quan hệ N-N giữa Product và Warehouse, lưu số lượng tồn kho hiện tại của một sản phẩm tại một kho hàng cụ thể. Bao gồm các chỉ số: `available_qty` (khả dụng để bán), `reserved_qty` (đã đặt trước/giữ chỗ), `on_hand_qty` (thực tế trong kho).
- **Inventory_Transaction (Giao dịch Tồn kho)**: Ghi lại từng thay đổi (Log) đối với bảng Inventory (VD: In, Out, Reserve, Unreserve).

## 3. Thiết kế ERD
```mermaid
erDiagram
    PRODUCT ||--o{ INVENTORY : has
    WAREHOUSE ||--o{ INVENTORY : contains
    INVENTORY ||--o{ INVENTORY_TRANSACTION : records
    
    PRODUCT {
        bigint id PK
        string sku
        string name
    }
    
    WAREHOUSE {
        bigint id PK
        string code
        string location
    }
    
    INVENTORY {
        bigint id PK
        bigint product_id FK
        bigint warehouse_id FK
        int on_hand_qty
        int available_qty
        int reserved_qty
        int version
    }
    
    INVENTORY_TRANSACTION {
        bigint id PK
        bigint inventory_id FK
        string transaction_type
        int quantity
        string reference_id
        timestamp created_at
    }
```

## 4. Chuẩn hóa (1NF → 3NF/BCNF)
- **1NF**: Các cột đều chứa giá trị nguyên tố, không có cột đa trị (ví dụ: chia giao dịch thành từng dòng `Inventory_Transaction` riêng biệt thay vì lưu mảng các thay đổi).
- **2NF**: Không có phụ thuộc từng phần vào khóa chính. Bảng `Inventory` có khóa chính là `id` độc lập (surrogate key) thay vì composite key `(product_id, warehouse_id)`.
- **3NF**: Không có phụ thuộc bắc cầu. Các thông tin về chi tiết kho hàng không lưu trong bảng `Inventory` hay `Inventory_Transaction` mà chỉ lưu ID tham chiếu tới `Warehouse`. 
Hệ thống đạt chuẩn 3NF giúp đảm bảo tính toàn vẹn dữ liệu, tránh dị thường cập nhật khi đổi tên sản phẩm hoặc kho hàng.

## 5. Xác định khóa chính, khóa ngoại
- **Khóa chính**: 
  - Ưu tiên sử dụng `BigInt` kèm chuỗi tự tăng (Identity/Sequence) cho các bảng `Product`, `Warehouse`, `Inventory` để tối ưu hóa indexing và join.
  - Riêng bảng `Inventory_Transaction` do đặc thù insert tốc độ cao và phân tán, có thể cân nhắc dùng `Snowflake ID` (dạng BigInt nhưng sinh phân tán được) hoặc UUID (chỉ dùng phiên bản UUID v7 có tính tuần tự) để tránh phân mảnh B-Tree index.
- **Khóa ngoại**: Có sử dụng khóa ngoại từ `Inventory` trỏ về `Product` và `Warehouse` để toàn vẹn dữ liệu, nhưng có thể bỏ `CONSTRAINT` tham chiếu cứng trong Database đối với hệ thống siêu lớn để tránh contention lock, thay vào đó kiểm soát cấp Application.

## 6. Thiết kế index
- Bảng `Inventory`:
  - `UNIQUE INDEX(product_id, warehouse_id)`: Đảm bảo một sản phẩm tại một kho chỉ có một record duy nhất.
- Bảng `Inventory_Transaction`:
  - `INDEX(inventory_id, created_at)`: Tối ưu cho việc query lịch sử ra vào kho của một SKU nhất định theo thời gian.
  - `UNIQUE INDEX(reference_id, transaction_type)`: Idempotency key. Tránh trường hợp một order (reference) trừ tồn kho 2 lần do retry từ network.

## 7. Thiết kế transaction
Quản lý đồng thời (Concurrency Control) là cốt lõi để tránh Overselling.
- **Pessimistic Locking**: Dùng `SELECT ... FOR UPDATE` khi khách hàng checkout để khóa row trong `Inventory` trước khi tính toán trừ. Đảm bảo an toàn 100% nhưng làm giảm throughtput do lock DB.
- **Optimistic Locking**: Thêm trường `version` vào `Inventory`. Khi cập nhật: `UPDATE inventory SET available_qty = available_qty - X, version = version + 1 WHERE id = Y AND version = Z`. Phù hợp cho đa số trường hợp, nếu update thất bại thì app tự retry.
- Giao dịch trừ tồn kho và ghi log `Inventory_Transaction` phải nằm trong cùng một ACID transaction để đảm bảo dữ liệu luôn có thể truy vết được.

## 8. Thiết kế cache
- Để giảm tải việc đọc số lượng tồn kho mỗi khi load trang E-commerce, hệ thống sử dụng **Redis** để cache lại `available_qty` của các SKU "Hot".
- Khi user đặt hàng, sử dụng **Redis Lua Script** để thực hiện kiểm tra và trừ tồn (`DECRBY`) trên cache nguyên tử (Atomicity), sau đó đẩy một Message qua Kafka để worker xử lý cập nhật xuống PostgreSQL bất đồng bộ. Điều này giúp hệ thống chống chọi với Flash Sales.

## 9. Thiết kế phân vùng / Sharding
- Bảng `Inventory_Transaction` sẽ phình to rất nhanh chóng do mỗi sự kiện nhập, xuất, giữ hàng đều ghi thêm dòng mới.
- Giải pháp là **Table Partitioning (Phân mảnh bảng)** theo Time-based (theo tháng) dựa trên cột `created_at`. Dữ liệu giao dịch kho của những tháng cũ có thể dễ dàng chuyển sang Archive (Cold storage) để giảm kích thước bảng chính, tăng tốc độ query.

## 10. Các lỗi thiết kế thường gặp
- **Chỉ lưu Balance (Số dư)**: Không thiết kế bảng Transaction/Log mà chỉ `UPDATE` đè số lượng trong bảng `Inventory`. Khi xảy ra sai lệch số liệu kho thực tế và trên hệ thống, sẽ không có manh mối để trace/audit xem tại sao mất hàng.
- **Overselling do thiếu Lock**: Đọc tồn kho lên application, kiểm tra nếu > 0 thì trừ, sau đó UPDATE xuống DB mà không có cơ chế `FOR UPDATE` hoặc `version`, dẫn đến Race Condition và cho phép khách mua hàng âm (negative stock).
- **Hard Delete**: Sử dụng lệnh `DELETE` khi hủy một mặt hàng. Trong hệ thống tài chính/kho, mọi thứ đều phải là Log, chỉ được Insert giao dịch ngược lại (Reversal/Compensating Transaction).

## 11. Trade-offs
- **PostgreSQL vs NoSQL (MongoDB/Cassandra)**: Dữ liệu tồn kho yêu cầu tính ACID rất mạnh (giao dịch tiền bạc/hàng hóa), Do đó RDBMS như PostgreSQL là lựa chọn tối ưu nhất. NoSQL cung cấp Eventual Consistency sẽ rất nguy hiểm và phức tạp khi xử lý vấn đề overselling, dù tốc độ write tốt hơn.
- **Strong Consistency vs Eventual Consistency**: Cập nhật tồn kho ngay trong synchronous request đảm bảo không lỗi, nhưng chịu tải kém. Thiết kế theo Eventual Consistency (Trừ Redis trước -> Kafka -> DB sau) giúp chịu tải cực cao, nhưng có rủi ro bị mất đồng bộ giữa Redis và DB, đòi hỏi có tiến trình Reconciliation (đối soát) chạy ngầm liên tục.

## 12. Triển khai PostgreSQL
Dưới đây là DDL scripts cho PostgreSQL:

```sql
-- Tạo bảng Product
CREATE TABLE products (
    id BIGSERIAL PRIMARY KEY,
    sku VARCHAR(50) NOT NULL UNIQUE,
    name VARCHAR(255) NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Tạo bảng Warehouse
CREATE TABLE warehouses (
    id BIGSERIAL PRIMARY KEY,
    code VARCHAR(50) NOT NULL UNIQUE,
    location VARCHAR(255),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Tạo bảng Inventory
CREATE TABLE inventory (
    id BIGSERIAL PRIMARY KEY,
    product_id BIGINT NOT NULL REFERENCES products(id),
    warehouse_id BIGINT NOT NULL REFERENCES warehouses(id),
    on_hand_qty INT NOT NULL DEFAULT 0,
    available_qty INT NOT NULL DEFAULT 0,
    reserved_qty INT NOT NULL DEFAULT 0,
    version INT NOT NULL DEFAULT 0,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(product_id, warehouse_id)
);

-- Tạo bảng Inventory Transaction
CREATE TABLE inventory_transactions (
    id BIGSERIAL PRIMARY KEY,
    inventory_id BIGINT NOT NULL REFERENCES inventory(id),
    transaction_type VARCHAR(50) NOT NULL, -- IN, OUT, RESERVE, UNRESERVE
    quantity INT NOT NULL,
    reference_id VARCHAR(100) NOT NULL, -- ID của Order hoặc Shipment
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Index tối ưu truy vấn lịch sử và idempotency
CREATE INDEX idx_inventory_transactions_inv_id_created ON inventory_transactions(inventory_id, created_at);
CREATE UNIQUE INDEX idx_inventory_transactions_idempotency ON inventory_transactions(reference_id, transaction_type);

-- Dữ liệu mẫu thực tế
INSERT INTO products (sku, name) VALUES ('IPHONE15-128-BLK', 'iPhone 15 128GB Black');
INSERT INTO warehouses (code, location) VALUES ('WH-HCM-01', 'Ho Chi Minh City'), ('WH-HN-01', 'Ha Noi');

-- Khởi tạo tồn kho
INSERT INTO inventory (product_id, warehouse_id, on_hand_qty, available_qty, reserved_qty, version) 
VALUES (1, 1, 100, 100, 0, 1);

-- Khách hàng đặt mua 2 chiếc iPhone, thực hiện giao dịch RESERVE
BEGIN;

UPDATE inventory 
SET available_qty = available_qty - 2, 
    reserved_qty = reserved_qty + 2, 
    version = version + 1 
WHERE id = 1 AND available_qty >= 2 AND version = 1;

INSERT INTO inventory_transactions (inventory_id, transaction_type, quantity, reference_id)
VALUES (1, 'RESERVE', 2, 'ORDER-20260714-001');

COMMIT;
```
