# 36-Optimistic-vs-Pessimistic-Locking

## 1. Problem Context (Bối cảnh Vấn đề)
In high-concurrency enterprise applications, multiple transactions often attempt to read and update the same database record simultaneously. (Trong các ứng dụng doanh nghiệp có độ đồng thời cao, nhiều giao dịch thường xuyên cố gắng đọc và cập nhật cùng một bản ghi cơ sở dữ liệu đồng thời.)
Without proper concurrency control mechanisms, this leads to lost updates, inconsistent data, and race conditions. (Nếu không có các cơ chế kiểm soát đồng thời thích hợp, điều này dẫn đến việc mất các bản cập nhật, dữ liệu không nhất quán và các tình trạng chạy đua.)
For instance, in an e-commerce platform, two users trying to purchase the last available item might both see the inventory as 1 and place the order. (Ví dụ, trên một nền tảng thương mại điện tử, hai người dùng cố gắng mua mặt hàng có sẵn cuối cùng có thể đều thấy hàng tồn kho là 1 và đặt hàng.)
The database must guarantee that only one transaction successfully modifies the inventory. (Cơ sở dữ liệu phải đảm bảo rằng chỉ có một giao dịch sửa đổi hàng tồn kho thành công.)

## 2. Problematic Code/Config
Here is a typical naive approach using Spring Boot and JPA without locking. (Dưới đây là một cách tiếp cận ngây thơ điển hình sử dụng Spring Boot và JPA mà không có khóa.)

```java
@Service
public class InventoryService {
    @Autowired
    private ProductRepository productRepository;

    @Transactional
    public void purchaseProduct(Long productId, int quantity) {
        Product product = productRepository.findById(productId)
            .orElseThrow(() -> new RuntimeException("Product not found"));
        
        if (product.getStock() >= quantity) {
            product.setStock(product.getStock() - quantity);
            productRepository.save(product);
        } else {
            throw new RuntimeException("Insufficient stock");
        }
    }
}
```

## 3. Root Cause Analysis
The above code introduces a classic Read-Modify-Write race condition. (Đoạn mã trên gây ra tình trạng chạy đua Đọc-Sửa-Ghi cổ điển.)
When two concurrent threads execute `productRepository.findById`, they both read the identical stock value (e.g., 100). (Khi hai luồng đồng thời thực thi `productRepository.findById`, cả hai đều đọc được cùng một giá trị tồn kho (ví dụ: 100).)
Both threads calculate the new stock value independently and issue an `UPDATE` statement. (Cả hai luồng tính toán giá trị tồn kho mới một cách độc lập và phát ra lệnh `UPDATE`.)
The database processes these updates sequentially, but the second update overwrites the first one. (Cơ sở dữ liệu xử lý các bản cập nhật này một cách tuần tự, nhưng bản cập nhật thứ hai ghi đè lên bản cập nhật thứ nhất.)
This phenomenon is known as the "Lost Update" anomaly. (Hiện tượng này được gọi là dị thường "Mất Cập Nhật".)
The default transaction isolation level (Read Committed) does not prevent this issue. (Mức độ cô lập giao dịch mặc định (Đọc Đã Cam Kết) không ngăn ngừa được vấn đề này.)

## 4. Proposed Solutions
There are two primary concurrency control patterns to solve this: (Có hai mẫu kiểm soát đồng thời chính để giải quyết vấn đề này:)
- **Optimistic Locking**: Assume conflicts are rare. Use a version column to detect concurrent modifications before committing. (Khóa Lạc Quan: Giả định các xung đột là hiếm khi xảy ra. Sử dụng một cột phiên bản để phát hiện các sửa đổi đồng thời trước khi cam kết.)
- **Pessimistic Locking**: Assume conflicts are highly likely. Lock the database row upon reading so other transactions must wait until the lock is released. (Khóa Bi Quan: Giả định các xung đột rất dễ xảy ra. Khóa hàng cơ sở dữ liệu ngay khi đọc để các giao dịch khác phải đợi cho đến khi khóa được giải phóng.)

## 5. Solution Implementation

**Optimistic Locking Implementation:** (Triển khai Khóa Lạc Quan:)
Optimistic locking is ideal for read-heavy systems. (Khóa lạc quan là lý tưởng cho các hệ thống đọc nhiều.)
First, add an `@Version` annotation to the entity. (Đầu tiên, thêm một annotation `@Version` vào thực thể.)

```java
@Entity
public class Product {
    @Id
    @GeneratedValue
    private Long id;
    
    private Integer stock;
    
    @Version
    private Integer version; // Hibernate automatically manages this (Hibernate tự động quản lý cái này)
    
    // Getters and Setters
}
```

When an `ObjectOptimisticLockingFailureException` occurs, we can retry the transaction. (Khi xảy ra ngoại lệ `ObjectOptimisticLockingFailureException`, chúng ta có thể thử lại giao dịch.)

**Pessimistic Locking Implementation:** (Triển khai Khóa Bi Quan:)
Pessimistic locking is suitable for write-heavy hotspots where collisions are guaranteed. (Khóa bi quan phù hợp cho các điểm nóng ghi nhiều nơi các va chạm là điều chắc chắn xảy ra.)
It leverages database-level locks, such as `SELECT ... FOR UPDATE` in PostgreSQL. (Nó tận dụng các khóa ở cấp cơ sở dữ liệu, chẳng hạn như `SELECT ... FOR UPDATE` trong PostgreSQL.)

```java
public interface ProductRepository extends JpaRepository<Product, Long> {
    @Lock(LockModeType.PESSIMISTIC_WRITE)
    @Query("SELECT p FROM Product p WHERE p.id = :id")
    Optional<Product> findByIdWithPessimisticLock(@Param("id") Long id);
}
```

```java
@Service
public class InventoryService {
    @Autowired
    private ProductRepository productRepository;

    @Transactional
    public void purchaseProduct(Long productId, int quantity) {
        // Blocks other transactions trying to read this row with PESSIMISTIC_WRITE
        // (Chặn các giao dịch khác cố gắng đọc hàng này bằng PESSIMISTIC_WRITE)
        Product product = productRepository.findByIdWithPessimisticLock(productId)
            .orElseThrow(() -> new RuntimeException("Product not found"));
        
        if (product.getStock() >= quantity) {
            product.setStock(product.getStock() - quantity);
            productRepository.save(product);
        } else {
            throw new RuntimeException("Insufficient stock");
        }
    }
}
```

## 6. Trade-offs (Ưu/Nhược điểm)

| Characteristic (Đặc điểm) | Optimistic Locking (Khóa Lạc Quan) | Pessimistic Locking (Khóa Bi Quan) |
| --- | --- | --- |
| **Performance (Hiệu suất)** | High for read-heavy workloads (Cao đối với tải trọng đọc nhiều) | Lower due to lock contention (Thấp hơn do tranh chấp khóa) |
| **Database Overhead (Chi phí CSDL)** | Low, lock is logical via application (Thấp, khóa mang tính logic qua ứng dụng) | High, utilizes native DB row locks (Cao, sử dụng khóa hàng CSDL bản địa) |
| **Conflict Resolution (Giải quyết xung đột)** | Application must handle exceptions/retries (Ứng dụng phải xử lý ngoại lệ/thử lại) | Handled by DB queueing/blocking (Được xử lý bằng cơ chế đợi/chặn của CSDL) |
| **Deadlock Risk (Nguy cơ Deadlock)** | None, transactions fail fast (Không có, giao dịch thất bại nhanh chóng) | Moderate, requires proper query ordering (Vừa phải, yêu cầu thứ tự truy vấn hợp lý) |
| **Use Case (Trường hợp sử dụng)** | Content Management, User Profiles (Quản lý nội dung, Hồ sơ người dùng) | Inventory, Financial ledgers, Ticketing (Hàng tồn kho, Sổ cái tài chính, Bán vé) |

## 7. Best Practices (Thực hành chuẩn)
- **Prefer Optimistic Locking by Default**: Start with optimistic locking to maximize system throughput unless profiling dictates otherwise. (Ưu tiên Khóa Lạc Quan theo mặc định: Bắt đầu với khóa lạc quan để tối đa hóa thông lượng hệ thống trừ khi quá trình phân tích chỉ ra điều ngược lại.)
- **Set Timeout for Pessimistic Locks**: When using pessimistic locks in PostgreSQL, always combine with a timeout (e.g., `SET lock_timeout`) to prevent thread starvation. (Đặt Thời gian chờ cho Khóa Bi Quan: Khi sử dụng khóa bi quan trong PostgreSQL, luôn kết hợp với một thời gian chờ (ví dụ: `SET lock_timeout`) để ngăn chặn sự cạn kiệt luồng.)
- **Use Deadlock Retries**: Implement an interceptor at the database connection pool layer to automatically retry deadlocked transactions. (Sử dụng Thử lại khi Deadlock: Triển khai một bộ đánh chặn tại lớp nhóm kết nối cơ sở dữ liệu để tự động thử lại các giao dịch bị deadlock.)
- **Keep Transactions Short**: Acquire pessimistic locks as late as possible and release them quickly to reduce lock duration. (Giữ Giao dịch Ngắn: Chiếm dụng các khóa bi quan càng muộn càng tốt và giải phóng chúng nhanh chóng để giảm thiểu thời lượng khóa.)
- **Handle Concurrency Transparently**: Hide the locking details and retry mechanisms behind cleanly defined service layer boundaries using patterns like Aspect-Oriented Programming. (Xử lý Đồng thời Minh bạch: Ẩn các chi tiết khóa và cơ chế thử lại sau các ranh giới lớp dịch vụ được định nghĩa sạch sẽ bằng cách sử dụng các mẫu như Lập trình Hướng Khía cạnh.)
