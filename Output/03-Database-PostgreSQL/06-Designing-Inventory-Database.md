# Chapter 06: Designing Inventory Database - Solving Overselling
# Chương 06: Thiết kế Cơ sở dữ liệu Kho hàng - Giải quyết vấn đề Bán Vượt

## 1. Problem Context (Bối cảnh Vấn đề)
In high-traffic e-commerce systems, multiple users may attempt to purchase the limited stock of the same product simultaneously. Trong các hệ thống thương mại điện tử lưu lượng cao, nhiều người dùng có thể cố gắng mua số lượng tồn kho giới hạn của cùng một sản phẩm một cách đồng thời.
If the inventory check and the inventory deduction are separated into two non-atomic operations, the system can suffer from overselling. Nếu việc kiểm tra tồn kho và trừ tồn kho được tách thành hai thao tác không nguyên tử, hệ thống có thể bị bán vượt mức.
This issue frequently occurs during flash sales when concurrent requests hit the database at the exact same millisecond. Vấn đề này thường xuyên xảy ra trong các đợt giảm giá chớp nhoáng khi các yêu cầu đồng thời truy cập vào cơ sở dữ liệu vào đúng cùng một mili-giây.

## 2. Problematic Code/Config
The following naive implementation relies on application-level logic to verify inventory. Cách triển khai ngây thơ sau đây dựa vào logic cấp ứng dụng để xác minh tồn kho.
It fetches the current stock, checks if it is sufficient, and then issues an update command. Nó lấy số lượng tồn kho hiện tại, kiểm tra xem có đủ không, và sau đó đưa ra lệnh cập nhật.

```java
@Transactional
public void purchaseItemNaive(Long productId, int quantity) {
    // Fetch the current product inventory. Lấy thông tin tồn kho sản phẩm hiện tại.
    Product product = productRepository.findById(productId);
    
    // Check if enough stock exists. Kiểm tra xem có đủ hàng tồn kho không.
    if (product.getStock() >= quantity) {
        // Deduct stock and save. Trừ tồn kho và lưu lại.
        product.setStock(product.getStock() - quantity);
        productRepository.save(product);
    } else {
        throw new OutOfStockException("Not enough inventory");
    }
}
```

## 3. Root Cause Analysis
The root cause is a classic race condition known as Time-Of-Check to Time-Of-Use (TOCTOU). Nguyên nhân gốc rễ là một tình trạng tương tranh kinh điển được gọi là Thời điểm kiểm tra đến Thời điểm sử dụng (TOCTOU).
When Thread A and Thread B read the same product simultaneously, both retrieve the same stock value. Khi Luồng A và Luồng B đọc cùng một sản phẩm đồng thời, cả hai đều lấy ra cùng một giá trị tồn kho.
Both threads pass the application-level validation and overwrite the database with the deducted value, resulting in lost updates and negative actual stock. Cả hai luồng đều vượt qua sự xác minh ở cấp ứng dụng và ghi đè lên cơ sở dữ liệu với giá trị đã trừ, dẫn đến việc mất cập nhật và số lượng tồn kho thực tế bị âm.
The database isolation level (usually Read Committed) does not prevent concurrent modifications unless explicitly locked. Mức độ cô lập của cơ sở dữ liệu (thường là Read Committed) không ngăn chặn các sửa đổi đồng thời trừ khi bị khóa một cách rõ ràng.

## 4. Proposed Solutions
There are several strategies to resolve this race condition. Có một vài chiến lược để giải quyết tình trạng tương tranh này.

1. **Atomic Update with Database Constraints**: Perform the check and deduction in a single SQL statement using a `CHECK` constraint. **Cập nhật Nguyên tử với Ràng buộc Cơ sở dữ liệu**: Thực hiện việc kiểm tra và trừ trong một câu lệnh SQL duy nhất sử dụng ràng buộc `CHECK`.
2. **Pessimistic Locking**: Use `SELECT ... FOR UPDATE` to lock the database row until the transaction commits. **Khóa Bi quan**: Sử dụng `SELECT ... FOR UPDATE` để khóa hàng trong cơ sở dữ liệu cho đến khi giao dịch được xác nhận.
3. **Optimistic Locking**: Introduce a `@Version` field to prevent lost updates via version checking. **Khóa Lạc quan**: Giới thiệu một trường `@Version` để ngăn chặn cập nhật bị mất thông qua việc kiểm tra phiên bản.
4. **Distributed Lock (Redis)**: Use Redis to acquire a lock before executing the database transaction. **Khóa Phân tán (Redis)**: Sử dụng Redis để lấy khóa trước khi thực thi giao dịch cơ sở dữ liệu.

## 5. Solution Implementation
The most robust and straightforward approach is to combine pessimistic locking with an atomic SQL update. Cách tiếp cận mạnh mẽ và đơn giản nhất là kết hợp khóa bi quan với một bản cập nhật SQL nguyên tử.

First, define the PostgreSQL table with an unsigned check constraint to mathematically prevent negative stock. Đầu tiên, định nghĩa bảng PostgreSQL với một ràng buộc kiểm tra không dấu để ngăn chặn số lượng tồn kho âm về mặt toán học.

```sql
CREATE TABLE inventory (
    product_id BIGINT PRIMARY KEY,
    stock INT NOT NULL,
    CONSTRAINT check_stock_positive CHECK (stock >= 0)
);
```

Next, implement the pessimistic lock in the Spring Data JPA repository. Tiếp theo, triển khai khóa bi quan trong kho lưu trữ Spring Data JPA.

```java
public interface InventoryRepository extends JpaRepository<Inventory, Long> {
    
    // Acquire an exclusive lock on the row. Lấy một khóa độc quyền trên hàng.
    @Lock(LockModeType.PESSIMISTIC_WRITE)
    @Query("SELECT i FROM Inventory i WHERE i.productId = :productId")
    Optional<Inventory> findByIdForUpdate(@Param("productId") Long productId);
}
```

Finally, implement the transaction logic. Cuối cùng, triển khai logic giao dịch.

```java
@Transactional
public void purchaseItemSecure(Long productId, int quantity) {
    // Fetch and lock the row concurrently. Lấy và khóa hàng đồng thời.
    Inventory inventory = inventoryRepository.findByIdForUpdate(productId)
        .orElseThrow(() -> new NotFoundException("Product not found"));
        
    // Validation is now safe from race conditions. Việc xác minh giờ đây đã an toàn khỏi các tình trạng tương tranh.
    if (inventory.getStock() >= quantity) {
        inventory.setStock(inventory.getStock() - quantity);
        inventoryRepository.save(inventory);
    } else {
        throw new OutOfStockException("Not enough inventory");
    }
}
```

## 6. Trade-offs (Ưu/Nhược điểm)

| Solution Strategy (Chiến lược Giải pháp) | Pros (Ưu điểm) | Cons (Nhược điểm) |
| --- | --- | --- |
| Pessimistic Locking (Khóa bi quan) | Prevents race conditions at the database level. Ngăn chặn tình trạng tương tranh ở cấp cơ sở dữ liệu. | Can cause deadlocks and reduce throughput. Có thể gây ra bế tắc và giảm thông lượng. |
| Optimistic Locking (Khóa lạc quan) | Higher read throughput, no row blocking. Thông lượng đọc cao hơn, không chặn hàng. | High retry rate during flash sales. Tỷ lệ thử lại cao trong các đợt giảm giá chớp nhoáng. |
| Atomic SQL Update (Cập nhật SQL Nguyên tử) | Extremely fast and zero application logic. Cực kỳ nhanh và không cần logic ứng dụng. | Less flexibility for complex business rules. Ít linh hoạt hơn cho các quy tắc nghiệp vụ phức tạp. |
| Redis Distributed Lock (Khóa phân tán Redis) | Offloads database locking overhead. Giảm tải chi phí khóa cơ sở dữ liệu. | Introduces a new point of failure. Giới thiệu một điểm lỗi mới. |

## 7. Best Practices (Thực hành chuẩn)
Always use a `CHECK (stock >= 0)` constraint in your database schema as the last line of defense. Luôn sử dụng một ràng buộc `CHECK (stock >= 0)` trong lược đồ cơ sở dữ liệu của bạn như là phòng tuyến cuối cùng.
Prefer atomic SQL updates or pessimistic locking for strictly critical operations like inventory deduction. Ưu tiên các cập nhật SQL nguyên tử hoặc khóa bi quan cho các thao tác cực kỳ quan trọng như trừ kho.
Do not rely exclusively on application-level locks (e.g., `synchronized` in Java) because they do not work across multiple server instances. Không hoàn toàn dựa vào các khóa cấp ứng dụng (ví dụ: `synchronized` trong Java) vì chúng không hoạt động trên nhiều phiên bản máy chủ.
Isolate inventory logic into dedicated microservices to scale database connections efficiently. Cô lập logic tồn kho thành các microservice chuyên dụng để mở rộng các kết nối cơ sở dữ liệu một cách hiệu quả.
