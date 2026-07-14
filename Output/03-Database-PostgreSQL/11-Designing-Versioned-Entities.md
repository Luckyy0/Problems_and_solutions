# 11. Designing Versioned Entities

## 1. Problem Context (Bối cảnh Vấn đề)
Trong các hệ thống Enterprise như E-Commerce, ERP, hoặc Hệ thống Tài chính, nhiều thực thể (Entity) yêu cầu phải lưu vết lịch sử thay đổi một cách toàn vẹn. Ví dụ: khi giá của một `Product` thay đổi, các đơn hàng (Orders) đã tạo trong quá khứ không được phép bị ảnh hưởng bởi giá mới. Nếu hệ thống thiết kế theo hướng cập nhật trực tiếp (in-place update) lên bản ghi hiện tại, toàn bộ dữ liệu lịch sử và ngữ cảnh tại thời điểm giao dịch sẽ bị mất vĩnh viễn, dẫn đến sai lệch nghiêm trọng về báo cáo và kiểm toán.

## 2. Problematic Code/Config
Cách tiếp cận sai lầm phổ biến nhất là lưu trữ trạng thái hiện tại duy nhất và ghi đè dữ liệu mỗi khi có thay đổi:

```sql
-- Bảng lưu trữ sản phẩm (Anti-pattern cho Versioning)
CREATE TABLE products (
    id UUID PRIMARY KEY,
    name VARCHAR(255) NOT NULL,
    price DECIMAL(18, 2) NOT NULL,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Cập nhật giá sản phẩm làm mất dữ liệu giá cũ
UPDATE products 
SET price = 150.00, updated_at = NOW() 
WHERE id = 'a1b2c3d4-e5f6-7890-1234-56789abcdef0';
```

## 3. Root Cause Analysis
- **Mất mát dữ liệu (Data Loss)**: Phép toán `UPDATE` mặc định trong RDBMS mang tính chất hủy diệt (destructive). Bản ghi cũ bị ghi đè hoàn toàn trên disk.
- **Vấn đề toàn vẹn tham chiếu (Referential Integrity)**: Khi bảng `orders` tham chiếu đến `product_id`, nếu giá trị `price` trong bảng `products` thay đổi, việc tính toán lại tổng tiền của các `orders` cũ sẽ trả về kết quả sai, trừ khi giá trị `price` được sao chép dư thừa (denormalized) vào bảng `order_items`. Tuy nhiên, việc này không giải quyết được bài toán cần truy xuất lịch sử thay đổi của chính sản phẩm đó.
- **Không đáp ứng Audit và Compliance**: Các quy định tài chính (như SOX, GDPR) yêu cầu phải có khả năng tái tạo trạng thái của dữ liệu tại một thời điểm (Point-in-Time) bất kỳ trong quá khứ.

## 4. Proposed Solutions
1. **Application-level Versioning (Sử dụng bảng History riêng biệt)**: Ứng dụng tự quản lý việc chèn bản ghi mới vào bảng `*_history` trước khi cập nhật bảng chính.
2. **Trigger-based Versioning**: Sử dụng Database Triggers để tự động sao chép bản ghi cũ sang bảng lưu vết mỗi khi có sự kiện `UPDATE` hoặc `DELETE`.
3. **Temporal Tables (System-Versioned Tables)**: Sử dụng các tính năng native của PostgreSQL (thông qua extension) hoặc chuẩn SQL:2011 để tự động duy trì các bản ghi lịch sử với khoảng thời gian (validity period).

## 5. Solution Implementation
Sử dụng **Trigger-based Versioning** là phương pháp tối ưu cho PostgreSQL để đảm bảo tính nhất quán (Consistency) và giảm tải logic cho Application layer.

```sql
-- 1. Bảng chính lưu trữ trạng thái hiện tại (Current State)
CREATE TABLE products (
    id UUID PRIMARY KEY,
    name VARCHAR(255) NOT NULL,
    price DECIMAL(18, 2) NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- 2. Bảng lưu trữ lịch sử (History Table)
CREATE TABLE products_history (
    history_id BIGSERIAL PRIMARY KEY,
    product_id UUID NOT NULL,
    name VARCHAR(255) NOT NULL,
    price DECIMAL(18, 2) NOT NULL,
    valid_from TIMESTAMP WITH TIME ZONE NOT NULL,
    valid_to TIMESTAMP WITH TIME ZONE NOT NULL
);

-- Index để tối ưu truy vấn theo thời gian
CREATE INDEX idx_products_history_product_id ON products_history(product_id);
CREATE INDEX idx_products_history_validity ON products_history(valid_from, valid_to);

-- 3. Tạo hàm Trigger để tự động lưu vết
CREATE OR REPLACE FUNCTION versioning_trigger_func()
RETURNS TRIGGER AS $$
BEGIN
    IF (TG_OP = 'UPDATE') THEN
        INSERT INTO products_history (product_id, name, price, valid_from, valid_to)
        VALUES (OLD.id, OLD.name, OLD.price, OLD.updated_at, CURRENT_TIMESTAMP);
        NEW.updated_at = CURRENT_TIMESTAMP;
        RETURN NEW;
    ELSIF (TG_OP = 'DELETE') THEN
        INSERT INTO products_history (product_id, name, price, valid_from, valid_to)
        VALUES (OLD.id, OLD.name, OLD.price, OLD.updated_at, CURRENT_TIMESTAMP);
        RETURN OLD;
    END IF;
    RETURN NULL;
END;
$$ LANGUAGE plpgsql;

-- 4. Gắn Trigger vào bảng chính
CREATE TRIGGER products_versioning_trigger
BEFORE UPDATE OR DELETE ON products
FOR EACH ROW EXECUTE FUNCTION versioning_trigger_func();
```

## 6. Trade-offs (Ưu/Nhược điểm)

| Giải pháp | Ưu điểm (Pros) | Nhược điểm (Cons) |
|-----------|----------------|-------------------|
| **Application-level Versioning** | Dễ debug và kiểm soát hoàn toàn bởi code Backend. Dễ dàng chuyển đổi sang DB khác. | Dễ xảy ra Race Condition nếu không quản lý Transaction tốt. Developer có thể quên gọi logic lưu vết. |
| **Trigger-based Versioning** | Đảm bảo 100% dữ liệu được lưu vết ở cấp độ Database, không bị phụ thuộc vào ứng dụng. Hiệu năng cao. | Khó bảo trì/debug logic phức tạp trong PL/pgSQL. Khó thực hiện Schema Migration nếu có thay đổi cột. |
| **Event Sourcing** | Audit log hoàn hảo. Trạng thái có thể được tái tạo (Replay) từ đầu. | Kiến trúc cực kỳ phức tạp (Complexity). Cần hệ thống Kafka/Event Store. Eventual Consistency. |

## 7. Best Practices (Thực hành chuẩn)
- **Tách biệt Current Table và History Table**: Giữ bảng chính nhỏ gọn để tối ưu hóa hiệu năng cho các truy vấn đọc/ghi trạng thái hiện tại (hoạt động chiếm 90% tải). Đẩy dữ liệu lịch sử sang một bảng riêng.
- **Sử dụng `valid_from` và `valid_to` (SCD Type 2)**: Cấu trúc Slowly Changing Dimension (SCD) Type 2 giúp dễ dàng truy vấn trạng thái bản ghi tại một thời điểm cụ thể trong quá khứ (`WHERE valid_from <= target_time AND valid_to > target_time`).
- **Archive Data**: Bảng History sẽ phình to rất nhanh. Cần thiết lập cơ chế **Table Partitioning** theo thời gian (ví dụ: chia Partition theo tháng/năm) cho bảng History, kết hợp với các chính sách Data Retention để chuyển dữ liệu cũ sang Cold Storage.
