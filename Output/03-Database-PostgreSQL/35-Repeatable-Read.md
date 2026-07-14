# Chapter 35: Repeatable Read và Lỗi "could not serialize access due to concurrent update"

## 1. Problem Context (Bối cảnh Vấn đề)
Trong các hệ thống tài chính hoặc thanh toán, để đảm bảo tính nhất quán của dữ liệu khi đọc nhiều lần trong cùng một transaction, các kỹ sư thường sử dụng mức cô lập (isolation level) `REPEATABLE READ`. Tuy nhiên, khi hệ thống có tải ghi (write-heavy) cao, các giao dịch (transactions) thường xuyên gặp phải lỗi `ERROR: could not serialize access due to concurrent update`. 
Ứng dụng bị sập hoặc trả về lỗi 500 cho người dùng thay vì thực hiện thành công giao dịch.

## 2. Problematic Code/Config
Cấu hình giao dịch trong Spring Boot sử dụng `@Transactional`:

```java
@Service
public class AccountService {

    @Autowired
    private AccountRepository accountRepository;

    // Sử dụng Repeatable Read để đảm bảo số dư không bị thay đổi trong quá trình tính toán
    @Transactional(isolation = Isolation.REPEATABLE_READ)
    public void deductBalance(Long accountId, BigDecimal amount) {
        Account account = accountRepository.findById(accountId)
            .orElseThrow(() -> new RuntimeException("Account not found"));
        
        // Thực hiện các logic nghiệp vụ phức tạp
        simulateBusinessLogic();

        if (account.getBalance().compareTo(amount) >= 0) {
            account.setBalance(account.getBalance().subtract(amount));
            accountRepository.save(account);
        } else {
            throw new InsufficientBalanceException("Not enough balance");
        }
    }
}
```

Khi hai luồng (threads) cùng gọi hàm `deductBalance` cho cùng một `accountId` gần như đồng thời, một luồng sẽ thành công và luồng kia sẽ bị PostgreSQL bắn ra lỗi phân phối (serialization failure).

## 3. Root Cause Analysis
Trong PostgreSQL, cơ chế MVCC (Multi-Version Concurrency Control) xử lý `REPEATABLE READ` bằng cách cung cấp cho transaction một "snapshot" của dữ liệu tại thời điểm transaction bắt đầu.
- **Write-Write Conflict**: Khi transaction A và transaction B cùng đọc một phiên bản của dòng dữ liệu và cùng cố gắng cập nhật nó, PostgreSQL sẽ chặn transaction đến sau (ví dụ B) cho đến khi transaction A commit hoặc rollback.
- Nếu A commit thành công, dòng dữ liệu đã bị thay đổi kể từ snapshot ban đầu của B. Khác với mức `READ COMMITTED` (sẽ đánh giá lại điều kiện cập nhật trên dữ liệu mới nhất), `REPEATABLE READ` trong PostgreSQL chọn cách an toàn tuyệt đối là **hủy (abort) transaction B** và văng ra lỗi `could not serialize access due to concurrent update`.
- Spring Boot mặc định không tự động retry lại các transaction bị abort do lỗi này, dẫn đến ngoại lệ bị ném lên tận Controller và trả về lỗi cho người dùng.

## 4. Proposed Solutions
- **Giải pháp 1: Cơ chế Retry ở tầng Application**: Bắt lỗi `SerializationFailureException` (hoặc các lỗi tương tự của PostgreSQL) và tự động thực hiện lại (retry) giao dịch.
- **Giải pháp 2: Sử dụng Pessimistic Locking (`SELECT FOR UPDATE`)**: Khóa dòng dữ liệu ngay từ lúc đọc, ngăn chặn các transaction khác đọc và cập nhật đồng thời, có thể kết hợp với `READ COMMITTED`.
- **Giải pháp 3: Optimistic Locking với cột Version**: Sử dụng `@Version` trong JPA để kiểm soát đồng thời mà không phụ thuộc hoàn toàn vào mức cô lập của Database.

## 5. Solution Implementation
Dưới đây là cách triển khai **Giải pháp 1 (Retry Mechanism)** kết hợp với **Giải pháp 2 (Pessimistic Locking)** để tối ưu hiệu suất và tránh lỗi tự hủy transaction.

Đầu tiên, thay đổi Repository để sử dụng khóa bi quan (Pessimistic Write):
```java
public interface AccountRepository extends JpaRepository<Account, Long> {
    @Lock(LockModeType.PESSIMISTIC_WRITE)
    @Query("SELECT a FROM Account a WHERE a.id = :id")
    Optional<Account> findByIdForUpdate(@Param("id") Long id);
}
```

Cập nhật lại Service. Ở đây ta có thể hạ xuống mức `READ COMMITTED` (mặc định) vì `FOR UPDATE` đã đảm bảo tính toàn vẹn của dữ liệu cập nhật:
```java
@Service
public class AccountService {

    @Autowired
    private AccountRepository accountRepository;

    @Transactional
    public void deductBalance(Long accountId, BigDecimal amount) {
        // SELECT FOR UPDATE sẽ khóa dòng này, các transaction khác phải chờ
        Account account = accountRepository.findByIdForUpdate(accountId)
            .orElseThrow(() -> new RuntimeException("Account not found"));
        
        simulateBusinessLogic();

        if (account.getBalance().compareTo(amount) >= 0) {
            account.setBalance(account.getBalance().subtract(amount));
            // JPA tự động flush khi transaction kết thúc
        } else {
            throw new InsufficientBalanceException("Not enough balance");
        }
    }
}
```

Nếu bắt buộc phải dùng `REPEATABLE READ`, bạn **phải** triển khai cơ chế Retry bằng `@Retryable` của Spring:
```java
@Configuration
@EnableRetry
public class RetryConfig {}

@Service
public class AccountService {

    @Retryable(
        value = { CannotAcquireLockException.class, ObjectOptimisticLockingFailureException.class },
        maxAttempts = 3,
        backoff = @Backoff(delay = 100)
    )
    @Transactional(isolation = Isolation.REPEATABLE_READ)
    public void deductBalanceRepeatable(Long accountId, BigDecimal amount) {
        // ... (Giữ nguyên logic cũ)
    }
}
```

## 6. Trade-offs (Ưu/Nhược điểm)
| Giải pháp | Ưu điểm | Nhược điểm |
| --- | --- | --- |
| **Retry tại Application** | Giữ nguyên mức cô lập cao, dễ cài đặt bằng annotation. | Tốn tài nguyên CPU nếu xung đột xảy ra liên tục (high contention). Tăng độ trễ (latency). |
| **Pessimistic Locking (FOR UPDATE)** | Ngăn chặn lỗi triệt để, không cần retry. Phù hợp với tỷ lệ xung đột cao. | Giảm concurrency, có rủi ro gây ra Deadlock nếu không khóa các bảng theo đúng thứ tự. |
| **Optimistic Locking (@Version)** | Không khóa database, hiệu suất cực cao cho hệ thống read-heavy. | Vẫn phải tự xử lý logic retry khi bắt được `OptimisticLockException`. |

## 7. Best Practices (Thực hành chuẩn)
1. **Tránh `REPEATABLE READ` nếu không cần thiết**: Trong 90% trường hợp, mức `READ COMMITTED` kết hợp với `SELECT FOR UPDATE` hoặc `Optimistic Locking` là đủ để xử lý bài toán đồng thời (concurrency) trong Enterprise Apps.
2. **Luôn bắt và xử lý lỗi Transaction Abort**: Nếu hệ thống của bạn chọn `REPEATABLE READ` hoặc `SERIALIZABLE`, việc transaction bị hủy là **chuyện bình thường được thiết kế như vậy (by design)**. Tầng Application bắt buộc phải có cơ chế retry tự động để user không cảm nhận được lỗi.
3. **Quản lý thứ tự khóa (Lock Ordering)**: Khi dùng `SELECT FOR UPDATE`, luôn luôn truy cập các thực thể theo một thứ tự duy nhất được sắp xếp (ví dụ: sắp xếp danh sách `accountId` tăng dần trước khi trừ tiền) để phòng tránh Deadlock ở mức Database.
