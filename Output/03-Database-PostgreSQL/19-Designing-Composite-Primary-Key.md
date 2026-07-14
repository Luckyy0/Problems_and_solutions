# 19. Designing Composite Primary Key (Thiết kế Khóa chính Phức hợp)

## 1. Problem Context (Bối cảnh Vấn đề)
Khi thiết kế cơ sở dữ liệu cho các hệ thống phân tán, đa khách hàng (SaaS multi-tenant) hoặc các bảng trung gian thể hiện quan hệ nhiều-nhiều (many-to-many) như `user_roles`, `order_items`, lập trình viên thường có xu hướng tạo Khóa chính Phức hợp (Composite Primary Key) từ các cột nghiệp vụ. Tuy nhiên, việc thiếu hiểu biết về cấu trúc B-Tree Index bên dưới PostgreSQL khi đặt thứ tự các cột, hoặc lạm dụng các kiểu dữ liệu lớn (`VARCHAR`) làm khóa chính, dẫn đến hiệu năng truy vấn suy giảm nghiêm trọng (Seq Scan), phình to index (Index Bloat) và gây khó khăn khi JOIN hoặc tích hợp ORM.

## 2. Problematic Code/Config
Dưới đây là thiết kế bảng `order_items` sử dụng Composite Primary Key với thứ tự cột không tối ưu:

```sql
CREATE TABLE order_items (
    product_id BIGINT,
    order_id BIGINT,
    quantity INT,
    price DECIMAL(10, 2),
    PRIMARY KEY (product_id, order_id)
);

-- Khóa ngoại từ bảng khác tham chiếu tới khóa chính phức hợp
CREATE TABLE order_item_notes (
    note_id BIGSERIAL PRIMARY KEY,
    product_id BIGINT,
    order_id BIGINT,
    note_text TEXT,
    FOREIGN KEY (product_id, order_id) REFERENCES order_items(product_id, order_id)
);
```

Truy vấn thường xuyên nhất của hệ thống là lấy tất cả sản phẩm của một đơn hàng:
```sql
EXPLAIN ANALYZE 
SELECT * FROM order_items WHERE order_id = 10001;
```
Kết quả thực thi sẽ là **Sequential Scan** (hoặc Index Full Scan), PostgreSQL không thể sử dụng index của Primary Key một cách hiệu quả.

## 3. Root Cause Analysis
- **Left-most Prefix Rule (Quy tắc Tiền tố Trái)**: PostgreSQL tự động tạo một B-Tree index hỗ trợ Composite Primary Key. Với `PRIMARY KEY (product_id, order_id)`, cấu trúc cây B-Tree được sắp xếp phân cấp: phân nhánh theo `product_id` trước, sau đó mới đến `order_id`. Khi thực thi câu truy vấn có điều kiện `WHERE order_id = ?`, database engine không thể duyệt cây B-Tree từ gốc (do thiếu `product_id`), buộc phải quét tuần tự toàn bộ bảng hoặc quét toàn bộ lá của index, làm chi phí I/O tăng vọt (O(N)).
- **Foreign Key Overhead**: Bảng tham chiếu (`order_item_notes`) bắt buộc phải lưu cả hai cột `product_id` và `order_id`. Điều này gây phình to dung lượng bộ nhớ (Disk/RAM) và làm cho các phép toán `JOIN` chậm hơn do phải so sánh nhiều cọc dữ liệu.
- **ORM Complexity**: Khi mapping bằng Java Hibernate/Spring Boot, việc sử dụng Composite Key bắt buộc phải cấu hình `@IdClass` hoặc `@EmbeddedId`, gây tăng độ phức tạp của code và khó khăn trong việc serialize/deserialize object.

## 4. Proposed Solutions
1. **Thay đổi thứ tự cột trong Composite Primary Key**: Đặt cột thường xuyên được truy vấn độc lập lên làm tiền tố (bên trái). Giải pháp này phù hợp với bảng mapping thuần túy, không bị tham chiếu.
2. **Sử dụng Surrogate Key kết hợp Unique Constraint (Khuyến nghị)**: Thêm một cột định danh nhân tạo (như `id BIGINT GENERATED ALWAYS AS IDENTITY` hoặc `UUID v7`) làm Primary Key. Đồng thời, thiết lập `UNIQUE INDEX` cho các cột nghiệp vụ để bảo toàn tính toàn vẹn dữ liệu.

## 5. Solution Implementation
Áp dụng giải pháp **Surrogate Key + Unique Constraint**, được thiết kế chuẩn Enterprise để giải quyết bài toán hiệu năng và tính linh hoạt:

```sql
-- Thiết kế bảng tối ưu với Surrogate Key
CREATE TABLE order_items (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    order_id BIGINT NOT NULL,
    product_id BIGINT NOT NULL,
    quantity INT NOT NULL,
    price DECIMAL(10, 2) NOT NULL,
    -- Đảm bảo tính duy nhất nghiệp vụ, ưu tiên order_id làm tiền tố do hay được truy vấn
    CONSTRAINT uq_order_product UNIQUE (order_id, product_id)
);

-- B-Tree index ngầm định uq_order_product đã hỗ trợ cực tốt cho truy vấn WHERE order_id = ?
-- Cần tạo thêm Index cho product_id nếu nghiệp vụ yêu cầu truy vấn "Sản phẩm này nằm trong các đơn hàng nào?"
CREATE INDEX idx_order_items_product_id ON order_items (product_id);

-- Bảng tham chiếu lúc này chỉ cần lưu trữ một khóa ngoại duy nhất
CREATE TABLE order_item_notes (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    order_item_id BIGINT NOT NULL,
    note_text TEXT,
    FOREIGN KEY (order_item_id) REFERENCES order_items(id)
);
```

**Cấu hình Hibernate (Spring Boot) tối ưu:**
```java
@Entity
@Table(name = "order_items", uniqueConstraints = {
    @UniqueConstraint(columnNames = {"order_id", "product_id"})
})
public class OrderItem {
    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @Column(name = "order_id", nullable = false)
    private Long orderId;

    @Column(name = "product_id", nullable = false)
    private Long productId;
    
    // getters/setters
}
```

## 6. Trade-offs (Ưu/Nhược điểm)

| Tiêu chí | Composite Primary Key | Surrogate Key + Unique Index |
| :--- | :--- | :--- |
| **Kích thước Index & Storage** | Nhỏ gọn hơn (nếu bảng không bị tham chiếu) | Tốn thêm khoảng 8 bytes (BIGINT) cho mỗi row |
| **Hiệu năng JOIN** | Chậm hơn (CPU phải so sánh multi-column) | Tốc độ cao (chỉ so sánh 1 cột Integer) |
| **ORM / Framework Integration** | Phức tạp (`@EmbeddedId`, Serializable) | Tối giản, tương thích mọi Framework |
| **Mở rộng Schema (Schema Evolution)** | Gần như không thể thay đổi sau khi có dữ liệu | Rất linh hoạt, có thể thay đổi UNIQUE constraint mà không ảnh hưởng Foreign Key |
| **Tính toàn vẹn nghiệp vụ (Data Integrity)** | Đảm bảo tuyệt đối (Built-in) | Đảm bảo tuyệt đối (thông qua UNIQUE constraint) |

## 7. Best Practices (Thực hành chuẩn)
1. **Hạn chế dùng Composite Primary Key cho bảng "Master" hoặc "Entity"**: Bất kỳ thực thể nào có khả năng bị tham chiếu bởi khóa ngoại (Foreign Key) thì bắt buộc dùng Surrogate Key (`BIGINT` hoặc `UUID`).
2. **Tuân thủ Left-most Prefix**: Nếu bắt buộc sử dụng Composite Key trong các bảng mapping (many-to-many thuần túy, không có ID phụ), **cột nào có tần suất xuất hiện trong điều kiện `WHERE` độc lập cao nhất phải đặt ở vị trí đầu tiên (bên trái)** của định nghĩa khóa.
3. **Tuyệt đối tránh Text/Varchar trong Composite Key**: Việc băm và so sánh chuỗi trong B-Tree sẽ tốn nhiều chu kỳ CPU, gây chậm truy vấn và làm tăng Index Bloat trầm trọng. Ưu tiên convert sang dạng chuỗi hash hoặc reference ID dạng Integer/BigInt trước khi đánh Composite Key.
