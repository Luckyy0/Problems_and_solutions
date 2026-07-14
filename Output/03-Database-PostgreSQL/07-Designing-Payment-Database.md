# 07. Designing Payment Database: Vấn đề Xử lý Thanh toán Kép (Double Charging) và Race Condition

## 1. Problem Context (Bối cảnh Vấn đề)
Trong hệ thống thanh toán (Payment System) và ví điện tử (E-Wallet), một trong những sự cố nghiêm trọng nhất là xử lý thanh toán kép (double charging) hoặc cập nhật sai số dư do điều kiện tranh chấp (Race Condition). Vấn đề thường xảy ra trong các trường hợp sau:
- Người dùng nhấn nút "Thanh toán" nhiều lần liên tiếp (do lỗi UI hoặc mạng chậm).
- Webhook từ cổng thanh toán bên thứ ba (như Stripe, PayPal) gửi nhiều thông báo (retry) cho cùng một giao dịch.
- Các worker xử lý hàng đợi (message queue) tiêu thụ cùng một thông điệp giao dịch đồng thời.

Khi nhiều luồng (threads) hoặc tiến trình (processes) đồng thời thực hiện thao tác kiểm tra trạng thái và cập nhật số dư, hệ thống sẽ gặp lỗi Read-Modify-Write, dẫn đến việc trừ tiền khách hàng nhiều lần cho một đơn hàng hoặc cộng tiền nhiều lần vào ví.

## 2. Problematic Code/Config
Dưới đây là một thiết kế bảng PostgreSQL và mã nguồn Java/Spring Boot lỗi, dễ dẫn đến Race Condition.

**PostgreSQL DDL (Thiết kế lỗi):**
```sql
CREATE TABLE payments (
    id UUID PRIMARY KEY,
    order_id UUID NOT NULL,
    amount FLOAT NOT NULL, -- LỖI 1: Sử dụng FLOAT cho tiền tệ
    status VARCHAR(20) NOT NULL -- 'PENDING', 'SUCCESS', 'FAILED'
);

CREATE TABLE wallets (
    user_id UUID PRIMARY KEY,
    balance FLOAT NOT NULL
);
```

**Java Spring Boot Service (Lỗi Read-Modify-Write):**
```java
@Transactional
public void processPayment(UUID paymentId, UUID userId) {
    // 1. Đọc trạng thái thanh toán
    Payment payment = paymentRepository.findById(paymentId)
        .orElseThrow(() -> new NotFoundException());
        
    // LỖI 2: Không có cơ chế khóa (Locking)
    if ("PENDING".equals(payment.getStatus())) {
        Wallet wallet = walletRepository.findByUserId(userId);
        
        // Trừ tiền trong ví
        wallet.setBalance(wallet.getBalance() - payment.getAmount());
        walletRepository.save(wallet);
        
        // Cập nhật trạng thái thanh toán
        payment.setStatus("SUCCESS");
        paymentRepository.save(payment);
    }
}
```

## 3. Root Cause Analysis
Phân tích nguyên nhân gốc rễ gây ra lỗi trong đoạn mã trên:
1. **Thiếu tính Idempotency (Lũy đẳng)**: Bảng `payments` không có ràng buộc Unique cho khóa lũy đẳng (Idempotency Key). Khi webhook gửi nhiều lần, hệ thống không nhận diện được đó là cùng một yêu cầu vật lý.
2. **Sai lầm kiểu dữ liệu tiền tệ**: Sử dụng `FLOAT` gây ra lỗi mất độ chính xác (precision loss) trong chuẩn IEEE 754, dẫn đến sai lệch số dư ở các phép toán thập phân.
3. **Hiện tượng Race Condition (Read-Modify-Write)**:
   - Cơ sở dữ liệu PostgreSQL mặc định hoạt động ở mức cô lập (Isolation Level) là `READ COMMITTED`.
   - Thread A đọc `status = 'PENDING'` và `balance = 100`.
   - Thread B cũng đọc `status = 'PENDING'` và `balance = 100`.
   - Cả hai thread đều vượt qua điều kiện kiểm tra, lần lượt cập nhật `balance = 100 - 50 = 50` và ghi đè trạng thái thành `SUCCESS`. Kết quả là khách hàng bị trừ 100 (nhưng dữ liệu cuối cùng có thể ghi nhận `balance = 50`), dẫn đến mất tính toàn vẹn dữ liệu.

## 4. Proposed Solutions
Để giải quyết triệt để bài toán này, hệ thống cần áp dụng kết hợp các giải pháp sau:
- **Giải pháp 1: Khóa bi quan (Pessimistic Locking)**: Sử dụng `SELECT ... FOR UPDATE` để ép buộc các giao dịch phải chờ nhau (serialize) khi truy cập cùng một bản ghi.
- **Giải pháp 2: Khóa lạc quan (Optimistic Locking)**: Thêm cột `version` để phát hiện và từ chối các bản ghi đã bị thay đổi bởi một giao dịch khác, thông qua `OptimisticLockException`.
- **Giải pháp 3: Ràng buộc Database (Unique Constraint / Idempotency Key)**: Ngăn chặn truy vấn Insert kép từ phía CSDL bằng cách áp dụng khóa chính kết hợp (Composite Unique Index) hoặc Idempotency Key.
- **Giải pháp 4: Chuyển kiểu dữ liệu sang NUMERIC/DECIMAL**: Sử dụng số nguyên (cents) hoặc `NUMERIC` để bảo toàn độ chính xác tài chính.

## 5. Solution Implementation
Giải pháp được khuyến nghị cho hệ thống thanh toán Enterprise là kết hợp **Pessimistic Locking** và **Idempotency Key**.

**Thiết kế lại Database (PostgreSQL):**
```sql
CREATE TABLE payments (
    id UUID PRIMARY KEY,
    order_id UUID NOT NULL,
    idempotency_key VARCHAR(100) UNIQUE NOT NULL, -- Ngăn chặn gọi lặp lại webhook
    amount NUMERIC(19, 4) NOT NULL, -- Khắc phục lỗi làm tròn số
    status VARCHAR(20) NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE wallets (
    user_id UUID PRIMARY KEY,
    balance NUMERIC(19, 4) NOT NULL CHECK (balance >= 0) -- Ràng buộc không cho số dư âm
);
```

**Triển khai Repository với Pessimistic Locking:**
```java
public interface PaymentRepository extends JpaRepository<Payment, UUID> {
    @Lock(LockModeType.PESSIMISTIC_WRITE)
    @QueryHints({@QueryHint(name = "javax.persistence.lock.timeout", value = "3000")})
    @Query("SELECT p FROM Payment p WHERE p.id = :id")
    Optional<Payment> findByIdForUpdate(@Param("id") UUID id);
}

public interface WalletRepository extends JpaRepository<Wallet, UUID> {
    @Lock(LockModeType.PESSIMISTIC_WRITE)
    @Query("SELECT w FROM Wallet w WHERE w.userId = :userId")
    Optional<Wallet> findByUserIdForUpdate(@Param("userId") UUID userId);
}
```

**Triển khai Service chuẩn:**
```java
@Transactional
public void processPayment(UUID paymentId, UUID userId, String idempotencyKey) {
    // 1. Khóa row thanh toán bằng SELECT FOR UPDATE
    Payment payment = paymentRepository.findByIdForUpdate(paymentId)
        .orElseThrow(() -> new NotFoundException("Payment not found"));

    // 2. Kiểm tra tính hợp lệ và chống xử lý kép
    if (!"PENDING".equals(payment.getStatus())) {
        log.warn("Payment {} is already processed. Idempotency Key: {}", paymentId, idempotencyKey);
        return; 
    }

    // 3. Khóa row ví người dùng
    Wallet wallet = walletRepository.findByUserIdForUpdate(userId)
        .orElseThrow(() -> new NotFoundException("Wallet not found"));

    // 4. Trừ tiền an toàn, CSDL đã chặn số dư âm bằng CHECK constraint
    wallet.setBalance(wallet.getBalance().subtract(payment.getAmount()));
    walletRepository.save(wallet);

    // 5. Cập nhật trạng thái
    payment.setStatus("SUCCESS");
    paymentRepository.save(payment);
}
```

## 6. Trade-offs (Ưu/Nhược điểm)

| Tiêu chí | Pessimistic Locking (`FOR UPDATE`) | Optimistic Locking (`version`) | Ràng buộc Idempotency / CHECK |
|----------|------------------------------------|--------------------------------|-------------------------------|
| **Cơ chế** | Khóa dòng dữ liệu ngay từ lệnh `SELECT`. | Dùng cột `version` để kiểm tra thay đổi lúc `UPDATE`. | Dùng `UNIQUE` index và `CHECK` table. |
| **Ưu điểm** | An toàn tuyệt đối, tránh được conflict từ sớm. Thích hợp cho Financial System. | Hiệu năng cao (Read throughput), không gây block CSDL. | Hoạt động độc lập, phòng ngừa lỗi logic ở tầng code. |
| **Nhược điểm** | Gây khóa dữ liệu (Blocking), tăng nguy cơ Deadlock, giảm Read throughput. | Phải tự xử lý Retry logic khi có `OptimisticLockException`. | Không chặn được read-modify-write, chỉ chặn update cuối cùng. |
| **Ứng dụng** | Thanh toán (Payment), Ví (Wallet), Trừ tồn kho. | CMS, User Profile Update. | Mọi hệ thống Transactional. |

## 7. Best Practices (Thực hành chuẩn)
1. **Thiết kế Audit/Ledger Table (Sổ cái Append-Only)**: Thay vì chỉ `UPDATE` bảng `wallets`, hãy `INSERT` vào một bảng `wallet_transactions` (Lịch sử giao dịch) dưới dạng Append-Only. Tổng số dư cuối cùng (Balance) là `SUM(amount)` của các giao dịch. Việc này loại bỏ hoàn toàn Read-Modify-Write, cho phép tốc độ ghi (Write throughput) cực lớn.
2. **Chính sách Timeout**: Khi dùng `SELECT FOR UPDATE`, luôn sử dụng lệnh `NOWAIT` hoặc thiết lập lock timeout hợp lý để CSDL không bị treo nếu giao dịch giữ khóa quá lâu (`SET lock_timeout = '3s'`).
3. **Kiểu dữ liệu tiền tệ**: Tuyệt đối không dùng `FLOAT` hoặc `REAL` do chuẩn IEEE 754. Hãy dùng `NUMERIC(19, 4)` trên PostgreSQL, hoặc lưu trữ giá trị tiền tệ bằng số nguyên tương ứng với đơn vị nhỏ nhất (VD: cent cho USD, đồng cho VND) kết hợp với kiểu `BIGINT`.
4. **Xử lý Deadlock**: Khi lấy khóa (Pessimistic Locking) trên nhiều bảng (ví dụ: lấy khóa bảng `Payment` sau đó lấy bảng `Wallet`), phải đảm bảo thống nhất thứ tự lấy khóa ở tất cả các luồng trong hệ thống nhằm ngăn ngừa hiện tượng **Deadlock**.
