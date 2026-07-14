# 40 - Deadlocks in Transactions

## 1. Problem Context (Bối cảnh Vấn đề)
Trong các hệ thống phân tán và ứng dụng có độ tương tác đồng thời cao (high concurrency), deadlock là một hiện tượng nguy hiểm và khó lường. Khi hai hoặc nhiều transaction (giao dịch) yêu cầu quyền khóa (lock) trên các tài nguyên dữ liệu theo những thứ tự chéo nhau, chúng sẽ rơi vào trạng thái chờ đợi lẫn nhau vô thời hạn. Trong PostgreSQL, trình phát hiện deadlock (deadlock detector) sẽ định kỳ kiểm tra chu trình chờ khóa, và nếu phát hiện, nó sẽ tự động abort một trong các transaction tham gia, gây ra lỗi `40P01: deadlock detected`. Việc này dẫn đến việc ứng dụng bị lỗi xử lý, ảnh hưởng nghiêm trọng đến tính khả dụng của hệ thống, đặc biệt là trong các nghiệp vụ chuyển tiền, đặt vé, hoặc cập nhật số dư.

## 2. Problematic Code/Config
Xét bài toán chuyển tiền giữa hai tài khoản. 
Transaction 1 (Tx1) chuyển từ `Account A` (id=1) sang `Account B` (id=2).
Transaction 2 (Tx2) chuyển từ `Account B` (id=2) sang `Account A` (id=1) trong cùng một thời điểm.

**Transaction 1 (Java/Spring Boot - Thread 1):**
```java
@Transactional
public void transfer(Long fromId, Long toId, BigDecimal amount) {
    // 1. Khóa tài khoản nguồn
    Account fromAccount = accountRepository.findByIdForUpdate(fromId);
    fromAccount.subtract(amount);
    accountRepository.save(fromAccount);

    // 2. Tạm dừng một chút để giả lập delay mạng hoặc logic phức tạp
    Thread.sleep(100); 

    // 3. Khóa tài khoản đích
    Account toAccount = accountRepository.findByIdForUpdate(toId);
    toAccount.add(amount);
    accountRepository.save(toAccount);
}
```

**Thứ tự khóa trong PostgreSQL:**
Tx1: `SELECT * FROM accounts WHERE id = 1 FOR UPDATE;` -> Khóa dòng id=1.
Tx2: `SELECT * FROM accounts WHERE id = 2 FOR UPDATE;` -> Khóa dòng id=2.
Tx1: `SELECT * FROM accounts WHERE id = 2 FOR UPDATE;` -> Bị block, chờ Tx2 nhả khóa.
Tx2: `SELECT * FROM accounts WHERE id = 1 FOR UPDATE;` -> Bị block, chờ Tx1 nhả khóa.
Hệ quả: Deadlock.

## 3. Root Cause Analysis
Deadlock xảy ra khi tồn tại đồng thời 4 điều kiện cốt lõi (Coffman conditions):
1. **Mutual exclusion**: Chỉ một transaction được phép giữ một khóa độc quyền (Exclusive Lock) trên dòng dữ liệu vào một thời điểm.
2. **Hold and wait**: Các transaction đang giữ khóa hợp lệ và tiếp tục yêu cầu thêm các khóa khác.
3. **No preemption**: Hệ thống không thể tự động thu hồi khóa từ một transaction đang chạy trừ khi transaction đó kết thúc (Commit/Rollback).
4. **Circular wait**: Tồn tại một chu trình vòng tròn các transaction chờ đợi lẫn nhau (Tx1 chờ Tx2, Tx2 chờ Tx1).

Trong PostgreSQL, việc sử dụng `SELECT ... FOR UPDATE` kích hoạt Row-Level Locks (khóa cấp dòng). Khi thiết kế ứng dụng không áp dụng một quy tắc về "Lock Ordering" (thứ tự khóa) thống nhất, các luồng độc lập có thể tiếp cận tài nguyên từ các hướng khác nhau, trực tiếp hình thành chu trình "Circular wait", từ đó dẫn đến Deadlock.

## 4. Proposed Solutions
Để khắc phục vấn đề, chúng ta có thể áp dụng các chiến lược sau, sắp xếp từ cấp độ dữ liệu đến kiến trúc:
1. **Strict Lock Ordering**: Luôn sắp xếp thứ tự các khóa theo một chiều duy nhất (ví dụ: theo ID tăng dần) bất kể nghiệp vụ là gì.
2. **Lock Timeout/Wait Timeout**: Định cấu hình thời gian chờ khóa tối đa ở cấp database hoặc connection để chủ động ngắt sớm các block thay vì chờ Deadlock Detector.
3. **Pessimistic Locking với NOWAIT/SKIP LOCKED**: Tránh chờ đợi vô thời hạn nếu khóa đã bị giữ bởi một transaction khác.
4. **Optimistic Locking**: Thay vì khóa dòng, sử dụng cơ chế kiểm tra version (`@Version` trong JPA) để phát hiện xung đột lúc cập nhật.

## 5. Solution Implementation
Giải pháp triệt để và an toàn nhất cho bài toán chuyển khoản là **Strict Lock Ordering**, kết hợp với cấu hình timeout.

**Mã nguồn chuẩn sử dụng Strict Lock Ordering:**
```java
@Transactional
public void transfer(Long accountId1, Long accountId2, BigDecimal amount) {
    // Luôn khóa ID nhỏ trước, ID lớn sau để tránh Circular Wait
    Long firstId = Math.min(accountId1, accountId2);
    Long secondId = Math.max(accountId1, accountId2);

    Account firstAccount = accountRepository.findByIdForUpdate(firstId);
    Account secondAccount = accountRepository.findByIdForUpdate(secondId);

    // Gán đúng biến cho người gửi (from) và người nhận (to)
    Account fromAccount = accountId1.equals(firstId) ? firstAccount : secondAccount;
    Account toAccount = accountId1.equals(firstId) ? secondAccount : firstAccount;

    // Thực hiện nghiệp vụ
    fromAccount.subtract(amount);
    toAccount.add(amount);

    accountRepository.save(fromAccount);
    accountRepository.save(toAccount);
}
```

**Cấu hình PostgreSQL (postgresql.conf) cho dự án Enterprise:**
```ini
# Giảm thiểu tác động của deadlock resolution đến CPU
# Mặc định là 1s, đối với hệ thống tốc độ cao có thể hạ xuống để phát hiện sớm hơn, nhưng sẽ tốn CPU.
deadlock_timeout = 1s

# Cấu hình timeout cho bất kỳ lock nào, để chủ động phá vỡ chuỗi lock thay vì báo deadlock
lock_timeout = '3s'
```

## 6. Trade-offs (Ưu/Nhược điểm)

| Giải pháp | Ưu điểm (Pros) | Nhược điểm (Cons) | Trường hợp sử dụng |
| --- | --- | --- | --- |
| **Strict Lock Ordering** | Giải quyết triệt để Deadlock. Hiệu năng cao do không sinh ra lỗi ở tầng DB. | Đòi hỏi lập trình viên phải ghi nhớ và tuân thủ chặt chẽ. Khó áp dụng nếu lượng ID liên quan là động hoặc phức tạp. | Các giao dịch nhiều tài nguyên xác định rõ ràng (Chuyển khoản). |
| **Optimistic Locking** | Không sử dụng lock ở DB, độ trễ thấp, concurrency rất cao nếu ít conflict. | Nếu xung đột cao, lượng rollback và retry lớn sẽ làm nghẽn ứng dụng và lãng phí resource. | Hệ thống Read-heavy, ít Write đồng thời trên cùng bản ghi. |
| **Pessimistic Lock (NOWAIT)** | Không bị kẹt (block) lâu, phát hiện xung đột tức thì. | Ứng dụng phải xử lý ngoại lệ (Exception) và tự động thực hiện cơ chế Retry phức tạp. | Hệ thống batch job, hoặc worker queue xử lý tin nhắn. |

## 7. Best Practices (Thực hành chuẩn)
1. **Always Sort IDs Before Locking**: Luôn đảm bảo thứ tự khóa dựa trên Primary Key hoặc một thuộc tính bất biến (Immutable Attribute) khi truy cập nhiều dòng trong cùng một Transaction.
2. **Keep Transactions Short**: Transaction càng giữ khóa lâu, nguy cơ đụng độ càng lớn. Di chuyển các lời gọi I/O chậm (HTTP calls, thao tác file) ra khỏi Transaction Block. Chỉ mở Transaction sát lúc cần thao tác với Database.
3. **Retry Mechanism**: Trong kiến trúc Microservices và phân trang, deadlock hoặc lock timeout vẫn có xác suất nhỏ xảy ra. Cần cấu hình cơ chế tự động thử lại (Retry) tại tầng Application (ví dụ: sử dụng Spring Retry với Exponential Backoff).
4. **Monitor Deadlocks**: Bật logging cho deadlock trong PostgreSQL (`log_lock_waits = on`) để hệ thống theo dõi có thể trigger cảnh báo về các thiết kế kém hiệu quả.
