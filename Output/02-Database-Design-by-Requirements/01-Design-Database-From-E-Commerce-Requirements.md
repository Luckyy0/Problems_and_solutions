# 01 - Design Database From E-Commerce Requirements

## 1. Phân tích yêu cầu nghiệp vụ
Một hệ thống E-Commerce (Thương mại điện tử) cơ bản cần đáp ứng các nghiệp vụ lõi sau:
- **Quản lý Sản phẩm (Catalog):** Hiển thị sản phẩm, danh mục, giá cả và số lượng tồn kho.
- **Quản lý Giỏ hàng (Cart):** Người dùng có thể thêm/bớt sản phẩm trước khi thanh toán.
- **Quản lý Đơn hàng (Order):** Lưu trữ thông tin mua hàng, địa chỉ giao hàng, và tổng tiền. Mọi thay đổi về giá của sản phẩm trong tương lai không được làm thay đổi lịch sử giá trong đơn hàng đã tạo.
- **Thanh toán (Payment):** Theo dõi trạng thái thanh toán của đơn hàng.

Đặc thù tải (Load profile): Đọc rất nhiều (Read-heavy) cho phần Catalog. Ghi (Write) tập trung vào Order và Inventory trong các đợt flash sale.

## 2. Xác định Entity và Relationship
Dựa vào yêu cầu, ta có các thực thể chính:
- **User:** Người dùng hệ thống.
- **Category & Product:** Danh mục và Sản phẩm (1 Category có nhiều Products - 1:N).
- **Cart & Cart_Item:** Giỏ hàng tạm thời (1 Cart có nhiều Cart_Items).
- **Order & Order_Item:** Đơn hàng và chi tiết đơn hàng (1 Order có nhiều Order_Items). Cần lưu lại `price` tại thời điểm mua.
- **Payment:** Giao dịch thanh toán (1 Order có 1 hoặc nhiều Payments nếu thanh toán thất bại/thử lại).

## 3. Thiết kế ERD (Sơ đồ thực thể liên kết)
```mermaid
erDiagram
    USERS ||--o{ ORDERS : places
    USERS ||--o| CARTS : owns
    CATEGORIES ||--o{ PRODUCTS : contains
    PRODUCTS ||--o{ ORDER_ITEMS : includes
    PRODUCTS ||--o{ CART_ITEMS : includes
    ORDERS ||--o{ ORDER_ITEMS : contains
    ORDERS ||--o{ PAYMENTS : has
    CARTS ||--o{ CART_ITEMS : contains
```

## 4. Chuẩn hóa (1NF → 3NF)
- **1NF:** Mọi cột đều chứa giá trị nguyên tử. Bảng `Order` không lưu list sản phẩm dưới dạng JSON/Array mà tách ra bảng `Order_Item`.
- **2NF:** Không có phụ thuộc một phần. Khóa chính của `Order_Item` là composite key `(order_id, product_id)`, các trường như `quantity`, `price` phụ thuộc vào cả 2.
- **3NF:** Không có phụ thuộc bắc cầu. Địa chỉ giao hàng (Shipping Address) có thể được lưu dưới dạng JSONB trong bảng `Order` thay vì tách bảng riêng biệt nếu nó không bị chia sẻ/cập nhật lại bởi User sau khi order đã chốt (Immutability).

## 5. Xác định khóa chính, khóa ngoại
- **Primary Keys:** Nên sử dụng **BIGINT (Snowflake ID) hoặc UUIDv7** thay vì UUIDv4 để tránh phân mảnh Index do B-Tree fragment. Ở đây chọn `BIGINT` (Identity/Sequence) cho đơn giản và hiệu năng cao.
- **Foreign Keys:**
  - `product_id` trong `order_items` tham chiếu tới `products(id)`.
  - `user_id` trong `orders` tham chiếu tới `users(id)`.

## 6. Thiết kế index
- **B-Tree Index** cho các Foreign Keys: `idx_orders_user_id`, `idx_order_items_order_id` (để tối ưu join khi lấy chi tiết đơn hàng).
- **Partial/Filtered Index:** Giả sử ta muốn tìm các đơn hàng chưa thanh toán nhanh chóng: `CREATE INDEX idx_orders_status ON orders(status) WHERE status = 'PENDING';`

## 7. Thiết kế transaction
Quá trình tạo đơn hàng yêu cầu transaction ACID nghiêm ngặt:
1. `BEGIN`
2. Insert vào bảng `orders`.
3. Insert danh sách vào `order_items` (Batch Insert).
4. Giảm số lượng tồn kho (Inventory) trong bảng `products`. Tránh Lost Update bằng cách: `UPDATE products SET stock = stock - ? WHERE id = ? AND stock >= ?`
5. Xóa các item tương ứng trong `cart_items`.
6. `COMMIT`.

## 8. Thiết kế cache
- **Sản phẩm & Danh mục:** Rất ít khi thay đổi nhưng được đọc liên tục. Cache bằng Redis dưới dạng `String` (JSON) hoặc `Hash` với TTL là 1-2 tiếng.
- **Giỏ hàng:** Dữ liệu thay đổi nhanh, cấu trúc Redis `Hash` `cart:{user_id}` với key là `product_id` và value là `quantity` cực kỳ phù hợp, tránh dội tải xuống DB.

## 9. Thiết kế phân vùng hoặc sharding (nếu cần)
Bảng `orders` và `order_items` sẽ phình to rất nhanh.
- **Giải pháp:** Sử dụng **Table Partitioning** theo thời gian (RANGE partitioning by `created_at` - mỗi tháng 1 partition).
- Dữ liệu cũ hơn 1 năm có thể được nén lại hoặc đưa ra Cold Storage.

## 10. Các lỗi thiết kế thường gặp
- **Không lưu `price` trong `order_items`:** Nếu chỉ lưu `product_id`, khi admin đổi giá sản phẩm trên DB, lịch sử mua hàng của khách trong quá khứ bị đổi theo.
- **Lưu Giỏ hàng bằng Table truyền thống cho hệ thống siêu lớn:** Giỏ hàng update cực nhiều (tăng giảm số lượng), ghi trực tiếp vào DB RDBMS sẽ gây nghẽn I/O. (Nên dùng Redis).
- **Dùng Float/Double cho tiền tệ:** Sẽ dẫn đến sai số thập phân. Phải dùng `DECIMAL/NUMERIC` hoặc lưu tiền dưới dạng `BIGINT` (nhân với 100).

## 11. Các phương án thay thế và trade-off
- **Tách riêng Database Inventory:** Thay vì trừ stock chung DB, tách Inventory ra service riêng. *Trade-off:* Mất ACID transaction nội bộ, phải dùng Saga Pattern hoặc 2PC, tăng độ phức tạp hệ thống lên rất nhiều.
- **NoSQL cho Order (MongoDB):** Lưu nguyên order và list items vào 1 document. *Ưu điểm:* Read cực nhanh. *Nhược điểm:* Khó thống kê bán chéo (Cross-sell analysis) bằng SQL truyền thống.

## 12. Triển khai bằng PostgreSQL (DDL + dữ liệu mẫu)

```sql
-- DDL
CREATE TABLE users (
    id BIGSERIAL PRIMARY KEY,
    email VARCHAR(255) UNIQUE NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE products (
    id BIGSERIAL PRIMARY KEY,
    name VARCHAR(255) NOT NULL,
    price NUMERIC(15, 2) NOT NULL, -- Dùng NUMERIC cho tiền tệ
    stock INT NOT NULL CHECK (stock >= 0),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE orders (
    id BIGSERIAL PRIMARY KEY,
    user_id BIGINT NOT NULL REFERENCES users(id),
    total_amount NUMERIC(15, 2) NOT NULL,
    status VARCHAR(50) DEFAULT 'PENDING',
    shipping_address JSONB, -- Lưu cục bộ địa chỉ không đổi
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE order_items (
    order_id BIGINT NOT NULL REFERENCES orders(id),
    product_id BIGINT NOT NULL REFERENCES products(id),
    quantity INT NOT NULL CHECK (quantity > 0),
    unit_price NUMERIC(15, 2) NOT NULL, -- Giá cố định tại thời điểm mua
    PRIMARY KEY (order_id, product_id)
);

-- Index tối ưu join
CREATE INDEX idx_order_items_order_id ON order_items(order_id);
CREATE INDEX idx_orders_user_id ON orders(user_id);

-- Dữ liệu mẫu
INSERT INTO users (email) VALUES ('john@example.com');
INSERT INTO products (name, price, stock) VALUES ('Laptop XPS', 1500.00, 50);

-- Transaction tạo đơn hàng
BEGIN;
    INSERT INTO orders (id, user_id, total_amount, shipping_address) 
    VALUES (1, 1, 1500.00, '{"city": "HCM", "street": "123 Le Loi"}');
    
    INSERT INTO order_items (order_id, product_id, quantity, unit_price) 
    VALUES (1, 1, 1, 1500.00);
    
    UPDATE products SET stock = stock - 1 WHERE id = 1 AND stock >= 1;
COMMIT;
```
