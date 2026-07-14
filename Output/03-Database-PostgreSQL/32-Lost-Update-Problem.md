# Chapter 32: Lost Update Problem

## 1. Problem Context (Bối cảnh Vấn đề)
Lost Update (cập nhật bị mất) là một vấn đề kinh điển trong hệ thống phân tán và cơ sở dữ liệu khi có nhiều giao dịch (concurrent transactions) truy cập đồng thời. Vấn đề này xảy ra trong mô hình **Read-Modify-Write**: hai hoặc nhiều transactions cùng đọc một bản ghi, thực hiện thay đổi giá trị dựa trên trạng thái vừa đọc được ở tầng ứng dụng (application layer), và sau đó ghi đè ngược lại cơ sở dữ liệu. 

Transaction nào commit cuối cùng sẽ ghi đè hoàn toàn (overwrite) các thay đổi của transaction commit trước đó, dẫn đến việc cập nhật của transaction trước bị mất đi vĩnh viễn. Một ví dụ điển hình nhất trong các hệ thống thương mại điện tử là bài toán trừ số lượng tồn kho (inventory deduction) khi nhiều người dùng cùng mua một món hàng tại cùng một thời điểm.

## 2. Problematic Code/Config
Dưới đây là một đoạn mã Spring Boot/JPA phổ biến gây ra lỗi Lost Update. Quá trình tính toán diễn ra ở tầng ứng dụng, bỏ qua cơ chế đồng bộ của Database.

```java
@Service
public class ProductService {

    @Autowired
    private ProductRepository productRepository;

    @Transactional
    public void purchaseProduct(Long productId, int quantity) {
        // 1. Read: Lấy thông tin sản phẩm
        Product product = productRepository.findById(productId)
            .orElseThrow(() -> new RuntimeException("Product not found"));

        // 2. Modify: Kiểm tra và tính toán tồn kho tại Application Layer
        if (product.getStock() >= quantity) {
            product.setStock(product.getStock() - quantity);
            
            // 3. Write: Lưu lại giá trị
            productRepository.save(product);
        } else {
            throw new RuntimeException("Not enough stock");
        }
    }
}
```

Trong hệ quản trị PostgreSQL, đoạn code trên sẽ thực thi chuỗi SQL sau:
```sql
-- Transaction A
SELECT stock FROM products WHERE id = 1; -- Trả về 100
-- Transaction B
SELECT stock FROM products WHERE id = 1; -- Trả về 100

-- Transaction A: Tính toán 100 - 1 = 99
UPDATE products SET stock = 99 WHERE id = 1;

-- Transaction B: Tính toán 100 - 1 = 99
UPDATE products SET stock = 99 WHERE id = 1;
```
Kết quả mong muốn sau 2 lần mua 1 sản phẩm là `98`, nhưng dữ liệu trong PostgreSQL lại lưu là `99`. Cập nhật của Transaction A đã bị mất.

## 3. Root Cause Analysis
Nguyên nhân gốc rễ (root cause) nằm ở cơ chế **Isolation Level** của các hệ quản trị cơ sở dữ liệu:
- Mức độ cô lập (Isolation level) mặc định của PostgreSQL là `READ COMMITTED`.
- Ở mức `READ COMMITTED`, các câu lệnh `SELECT` không thiết lập khóa (lock) trên bản ghi được đọc. Do đó, Transaction A và Transaction B hoàn toàn có thể cùng đọc một phiên bản dữ liệu (snapshot) tại cùng một thời điểm mà không bị chặn lẫn nhau.
- Cả hai transaction đều thấy giá trị `stock = 100`. Khi thực hiện `UPDATE`, mặc dù PostgreSQL sẽ tạo `Row-Level Lock` (khóa cấp độ dòng) trong lúc ghi, quá trình ghi của Transaction B chỉ phải chờ Transaction A commit. Sau khi A commit, B vẫn tiếp tục ghi đè giá trị tĩnh `99` (đã được tính toán ở Application Layer) lên dòng đó.
- Vấn đề cốt lõi là quá trình biến đổi state phụ thuộc vào dữ liệu được đọc ở quá khứ mà không có cơ chế đảm bảo dữ liệu đó chưa bị thay đổi bởi luồng khác tại thời điểm ghi.

## 4. Proposed Solutions
Để giải quyết triệt để lỗi Lost Update, có ba phương pháp chính có thể áp dụng tùy theo yêu cầu hệ thống:
1. **Atomic Update (Cập nhật nguyên tử)**: Đẩy phép tính toán (computation) xuống tầng Database để tự động xử lý tuần tự thông qua Row-Level Lock của câu lệnh UPDATE.
2. **Pessimistic Locking (Khóa bi quan)**: Chủ động khóa dòng dữ liệu ngay từ lúc đọc bằng `SELECT ... FOR UPDATE`, bắt buộc các transactions khác phải chờ.
3. **Optimistic Locking (Khóa lạc quan)**: Sử dụng trường phiên bản (`version` column) để phát hiện xung đột dữ liệu lúc cập nhật và thực hiện retry nếu cần.

## 5. Solution Implementation

### Giải pháp 1: Atomic Update (Database-level Computation)
Bỏ qua bước đọc lên ứng dụng nếu chỉ cần thực hiện tính toán đơn giản (như cộng trừ).
```java
@Repository
public interface ProductRepository extends JpaRepository<Product, Long> {
    
    @Modifying
    @Query("UPDATE Product p SET p.stock = p.stock - :quantity WHERE p.id = :id AND p.stock >= :quantity")
    int decrementStock(@Param("id") Long id, @Param("quantity") int quantity);
}
```
**SQL sinh ra:**
```sql
UPDATE products SET stock = stock - 1 WHERE id = 1 AND stock >= 1;
```
*Giải thích*: PostgreSQL xử lý câu lệnh `UPDATE` bằng cách tự động lấy exclusive lock trên record. Phép trừ `stock - 1` sử dụng dữ liệu mới nhất (latest state) của bản ghi vào thời điểm thực thi.

### Giải pháp 2: Pessimistic Locking (Khóa bi quan)
Sử dụng khóa ở tầng database ngay khi `SELECT` dữ liệu.
```java
@Repository
public interface ProductRepository extends JpaRepository<Product, Long> {

    @Lock(LockModeType.PESSIMISTIC_WRITE)
    @Query("SELECT p FROM Product p WHERE p.id = :id")
    Optional<Product> findByIdForUpdate(@Param("id") Long id);
}
```
**SQL sinh ra:**
```sql
SELECT * FROM products WHERE id = 1 FOR UPDATE;
```
*Giải thích*: `FOR UPDATE` lấy một exclusive lock trên dòng được query. Bất kỳ transaction nào chạy vào sau cũng sẽ bị `block` lại ở câu lệnh `SELECT` cho tới khi transaction đầu tiên nhả khóa (thực hiện commit hoặc rollback).

### Giải pháp 3: Optimistic Locking (Khóa lạc quan)
Quản lý xung đột (collision) tại tầng Application kết hợp cột `version`.
```java
@Entity
public class Product {
    @Id
    private Long id;
    private int stock;
    
    @Version
    private Long version; // Cột tự động tăng khi có thay đổi
}

@Service
public class ProductService {
    @Transactional
    public void purchaseProduct(Long productId, int quantity) {
        Product product = productRepository.findById(productId).orElseThrow();
        // ... business logic
        product.setStock(product.getStock() - quantity);
        productRepository.save(product); // Ném ra OptimisticLockException nếu version không khớp
    }
}
```
**SQL sinh ra:**
```sql
UPDATE products SET stock = 99, version = 2 WHERE id = 1 AND version = 1;
```
*Giải thích*: Nếu Transaction B ghi sau, điều kiện `WHERE version = 1` sẽ thất bại do Transaction A đã nâng version lên 2. Lúc này hibernate ném ngoại lệ `OptimisticLockException` và ứng dụng có thể catch lỗi để cho người dùng thử lại (retry).

## 6. Trade-offs (Ưu/Nhược điểm)

| Giải pháp | Ưu điểm | Nhược điểm | Use case phù hợp |
| :--- | :--- | :--- | :--- |
| **Atomic Update** | Hiệu năng cực cao (fastest), code ngắn gọn, không lo deadlock ở application. | Không phù hợp nếu logic business phức tạp cần data để check chéo trước khi tính toán. | Các thao tác số học đơn giản như tăng/giảm balance, counter, views. |
| **Pessimistic Locking** | An toàn, giải quyết dễ dàng các logic kinh doanh cực kỳ phức tạp. | Dễ gây ra hiện tượng thắt cổ chai (bottleneck) và `Deadlock` nếu thiết kế transaction kéo dài quá lâu. Giảm tính concurrent. | Xử lý giao dịch tài chính, hệ thống ngân hàng, đặt vé có tính contention cao. |
| **Optimistic Locking** | Tối đa hóa throughput, không bị lock database dài hạn. | Phải tốn chi phí implement cơ chế retry phía ứng dụng. Hiệu suất tụt dốc khi có quá nhiều conflict. | Hệ thống Read-heavy, số lượng xung đột dữ liệu thấp (low contention). |

## 7. Best Practices (Thực hành chuẩn)

Trong môi trường Enterprise để đối mặt với "Lost Update", nên áp dụng các nguyên tắc sau:
1. **Ưu tiên Atomic Update**: Bất cứ khi nào logic nghiệp vụ cho phép (chủ yếu là xử lý increment/decrement), hãy dùng câu lệnh `UPDATE ... SET col = col +/- x` thay vì Read-Modify-Write tại application.
2. **Sử dụng Optimistic Locking làm Default**: Cấu hình `@Version` cho hầu hết các entity có rủi ro bị ghi đè, nhất là trong các CRUD application thông thường để tránh Silent Data Corruption.
3. **Pessimistic Locking cực kỳ cẩn thận**: Hạn chế sử dụng `PESSIMISTIC_WRITE` trừ khi cần bắt buộc đảm bảo tính đồng nhất mạnh (Strong Consistency). Khi sử dụng, phải set timeout cho lock (ví dụ `SET lock_timeout = '2s'`) để tránh lock vĩnh viễn gây kẹt hệ thống.
4. **Idempotency trong quá trình Retry**: Khi sử dụng Optimistic Lock và bắt ngoại lệ `OptimisticLockException`, luồng retry cần được thiết kế idempotency nhằm không tính toán hoặc thực thi lại các side-effect (ví dụ gọi API bên thứ 3) gây sai lệch dữ liệu.
