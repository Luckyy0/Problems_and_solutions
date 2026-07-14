# 04. Designing Order Management Database (Concurrency & Deadlock Problems)

## 1. Problem Context (Bối cảnh Vấn đề)
Trong hệ thống thương mại điện tử (E-Commerce), việc thiết kế cơ sở dữ liệu cho hệ thống quản lý đơn hàng (Order Management System - OMS) thường xuyên gặp phải vấn đề về đồng thời (concurrency). Khi nhiều người dùng cố gắng đặt mua cùng một sản phẩm đang có số lượng tồn kho (inventory) thấp, hoặc khi các hệ thống thanh toán đồng thời cập nhật trạng thái đơn hàng, hệ thống rất dễ rơi vào tình trạng bán vượt mức (overselling) hoặc xảy ra bế tắc (deadlock) trong cơ sở dữ liệu PostgreSQL.

## 2. Problematic Code/Config
Dưới đây là một thiết kế cơ sở dữ liệu và đoạn mã cập nhật đơn hàng cơ bản thiếu kiểm soát đồng thời:

```sql
-- Bảng Inventory
CREATE TABLE inventory (
    product_id BIGINT PRIMARY KEY,
    stock_quantity INT NOT NULL
);

-- Bảng Orders
CREATE TABLE orders (
    order_id BIGSERIAL PRIMARY KEY,
    product_id BIGINT,
    quantity INT,
    status VARCHAR(50)
);
```

```java
@Transactional
public void placeOrder(Long productId, int quantity) {
    // 1. Đọc số lượng tồn kho hiện tại
    Inventory inv = inventoryRepository.findById(productId);
    
    // 2. Kiểm tra tồn kho
    if (inv.getStockQuantity() >= quantity) {
        // 3. Cập nhật tồn kho
        inv.setStockQuantity(inv.getStockQuantity() - quantity);
        inventoryRepository.save(inv);
        
        // 4. Tạo đơn hàng
        Order order = new Order(productId, quantity, "CREATED");
        orderRepository.save(order);
    } else {
        throw new OutOfStockException("Not enough stock");
    }
}
```

## 3. Root Cause Analysis
- **Race Condition (Tình trạng tương tranh)**: Trong mô hình mã hóa trên, thao tác đọc (`findById`) và thao tác ghi (`save`) không được bảo vệ bằng các cơ chế khóa (locking) phù hợp. Hai transaction (T1 và T2) có thể cùng đọc một giá trị `stock_quantity` (ví dụ: 1), sau đó cả hai cùng vượt qua điều kiện kiểm tra và cùng trừ đi số lượng, dẫn đến việc `stock_quantity` bị âm (overselling).
- **Thiếu Transaction Isolation hợp lý**: Mức độ cô lập giao dịch (Transaction Isolation Level) mặc định của PostgreSQL là `Read Committed`, không thể ngăn chặn hiện tượng "Lost Update" hoặc "Non-repeatable read" trong trường hợp này.
- **Deadlock Potential**: Khi luồng thanh toán và luồng hủy đơn hàng cùng truy cập vào bảng `orders` và `inventory` theo các thứ tự khác nhau, hệ thống có nguy cơ rơi vào trạng thái bế tắc (deadlock).

## 4. Proposed Solutions
1. **Optimistic Locking (Khóa Lạc quan)**: Sử dụng cột `version` trong bảng `inventory` để đảm bảo dữ liệu không bị thay đổi bởi transaction khác trước khi cập nhật.
2. **Pessimistic Locking (Khóa Bi quan)**: Sử dụng câu lệnh `SELECT ... FOR UPDATE` ở cấp độ cơ sở dữ liệu để khóa bản ghi `inventory` ngay khi đọc.
3. **Database-level Constraint (Ràng buộc Cơ sở dữ liệu)**: Sử dụng câu lệnh `UPDATE` trực tiếp với điều kiện `WHERE` và thêm ràng buộc `CHECK (stock_quantity >= 0)`.

## 5. Solution Implementation
Giải pháp tối ưu và triệt để nhất cho hệ thống Enterprise là kết hợp `Pessimistic Locking` (hoặc Database-level Constraint) và Ràng buộc Dữ liệu (Check Constraint) trực tiếp trên PostgreSQL để ngăn chặn hoàn toàn việc bán quá mức.

**Cập nhật cấu trúc PostgreSQL:**
```sql
-- Thêm Check Constraint để đảm bảo stock không bao giờ âm
ALTER TABLE inventory ADD CONSTRAINT check_stock_positive CHECK (stock_quantity >= 0);
```

**Implementation bằng Spring Data JPA (Pessimistic Locking):**
```java
public interface InventoryRepository extends JpaRepository<Inventory, Long> {
    
    // Sử dụng Pessimistic Write Lock (tương đương SELECT ... FOR UPDATE)
    @Lock(LockModeType.PESSIMISTIC_WRITE)
    @Query("SELECT i FROM Inventory i WHERE i.productId = :productId")
    Optional<Inventory> findByIdForUpdate(@Param("productId") Long productId);
    
    // Cách 2: Native Update Query (Hiệu suất cao hơn)
    @Modifying
    @Query("UPDATE Inventory i SET i.stockQuantity = i.stockQuantity - :quantity WHERE i.productId = :productId AND i.stockQuantity >= :quantity")
    int decrementStock(@Param("productId") Long productId, @Param("quantity") int quantity);
}
```

**Logic xử lý an toàn (sử dụng Native Update Query):**
```java
@Transactional
public void placeOrderSafe(Long productId, int quantity) {
    // 1. Cập nhật tồn kho trực tiếp qua SQL (Atomic Update)
    int updatedRows = inventoryRepository.decrementStock(productId, quantity);
    
    if (updatedRows == 0) {
        // Không tìm thấy sản phẩm hoặc không đủ tồn kho (stockQuantity < quantity)
        throw new OutOfStockException("Not enough stock for product " + productId);
    }
    
    // 2. Tạo đơn hàng an toàn
    Order order = new Order(productId, quantity, "CREATED");
    orderRepository.save(order);
}
```

## 6. Trade-offs (Ưu/Nhược điểm)

| Giải pháp | Ưu điểm | Nhược điểm |
|-----------|---------|------------|
| **Optimistic Locking** | Hiệu suất cao khi ít xung đột (low contention). Không giữ database locks. | Thường xuyên ném ra ngoại lệ (`OptimisticLockException`) dưới tải cao, đòi hỏi ứng dụng phải tự retry logic. |
| **Pessimistic Locking** (`SELECT FOR UPDATE`) | Đảm bảo tính nhất quán tuyệt đối. Dễ lập trình và kiểm soát. | Gây ra lock contention, giảm throughput của hệ thống nếu thời gian xử lý transaction dài. |
| **Atomic Update (Native Query)** | Hiệu suất cực kỳ cao, tránh việc lock toàn bộ hàng lâu dài. Atomic operation an toàn. | Ít linh hoạt nếu logic nghiệp vụ kiểm tra trước khi trừ đi quá phức tạp. |

## 7. Best Practices (Thực hành chuẩn)
- **Sử dụng Database Constraint**: Luôn cấu hình `CHECK (stock_quantity >= 0)` trong PostgreSQL. Nó là chốt chặn cuối cùng ngăn chặn lỗi dữ liệu kể cả khi ứng dụng có lỗi (bug).
- **Atomic Database Operations**: Ưu tiên cập nhật trạng thái trực tiếp bằng SQL Update Query (`UPDATE ... SET stock = stock - N WHERE stock >= N`) thay vì kéo dữ liệu về application layer rồi mới sửa và lưu lại.
- **Thiết kế Idempotent**: Đảm bảo các hệ thống thanh toán hoặc cập nhật trạng thái đơn hàng có tính chất `Idempotency` để có thể an toàn retry khi xảy ra lỗi lock timeout.
- **Tránh Deadlocks**: Luôn sắp xếp thứ tự các bảng khi thực hiện locks (ví dụ: luôn khóa `orders` rồi mới đến `inventory` trên toàn bộ hệ thống).
