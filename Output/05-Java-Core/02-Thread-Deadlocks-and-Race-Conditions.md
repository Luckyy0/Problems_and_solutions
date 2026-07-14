# 02. Thread Deadlocks and Race Conditions

## 1. Problem Context (Bối cảnh Vấn đề)
Trong các hệ thống phân tán và ứng dụng enterprise có độ trễ thấp, việc sử dụng đa luồng (multi-threading) là bắt buộc để tối ưu hóa tài nguyên CPU và tăng thông lượng (throughput). Tuy nhiên, khi nhiều luồng cùng truy cập và thay đổi một trạng thái dùng chung (shared state) mà không có cơ chế đồng bộ hóa (synchronization) hợp lý, hai vấn đề nghiêm trọng thường xảy ra: **Race Condition** và **Deadlock**.
- **Race Condition** xảy ra khi kết quả của một quá trình phụ thuộc vào thứ tự thực thi không xác định của các luồng, dẫn đến dữ liệu bị sai lệch.
- **Deadlock** xảy ra khi hai hoặc nhiều luồng tự khóa lẫn nhau vĩnh viễn, do mỗi luồng đều đang giữ một tài nguyên và chờ đợi tài nguyên mà luồng kia đang giữ.

## 2. Problematic Code/Config

Dưới đây là một ví dụ điển hình về Race Condition khi thực hiện chuyển tiền (transfer) giữa hai tài khoản và Deadlock khi cố gắng đồng bộ hóa.

```java
public class Account {
    private String id;
    private double balance;

    public Account(String id, double balance) {
        this.id = id;
        this.balance = balance;
    }

    public void withdraw(double amount) {
        this.balance -= amount;
    }

    public void deposit(double amount) {
        this.balance += amount;
    }
    
    // ... getters
}

public class TransferService {
    // Problem 1: Race Condition (nếu không có synchronized)
    // Problem 2: Deadlock (khi thêm synchronized không cẩn thận như dưới đây)
    public void transfer(Account fromAccount, Account toAccount, double amount) {
        synchronized (fromAccount) {
            // Giả lập processing delay
            try { Thread.sleep(50); } catch (InterruptedException e) {}
            
            synchronized (toAccount) {
                if (fromAccount.getBalance() >= amount) {
                    fromAccount.withdraw(amount);
                    toAccount.deposit(amount);
                }
            }
        }
    }
}
```

Khi luồng 1 gọi `transfer(accountA, accountB, 100)` và luồng 2 gọi `transfer(accountB, accountA, 50)` cùng lúc:
- Luồng 1 giữ lock trên `accountA` và chờ lock trên `accountB`.
- Luồng 2 giữ lock trên `accountB` và chờ lock trên `accountA`.
Kết quả: Hệ thống bị treo vĩnh viễn (Deadlock).

## 3. Root Cause Analysis

1. **Race Condition**: 
   - Bản chất của các phép toán như `balance -= amount` không phải là **atomic** (nguyên tử). Nó bao gồm 3 bước ở mức CPU/Memory: Read (đọc giá trị), Modify (trừ), Write (ghi lại). Khi các luồng đan xen (interleave) các bước này, hiện tượng **Lost Update** sẽ xảy ra.
2. **Deadlock**: 
   - Theo lý thuyết của Coffman, Deadlock xảy ra khi thỏa mãn 4 điều kiện đồng thời: 
     - **Mutual Exclusion** (Loại trừ tương hỗ): Tài nguyên chỉ được dùng bởi một luồng tại một thời điểm.
     - **Hold and Wait** (Giữ và Chờ): Luồng đang giữ tài nguyên nhưng lại yêu cầu thêm tài nguyên khác.
     - **No Preemption** (Không thể tước đoạt): Tài nguyên không thể bị ép buộc giải phóng từ bên ngoài.
     - **Circular Wait** (Chờ vòng tròn): Có một chu trình các luồng chờ đợi tài nguyên của nhau.
   - Trong mã nguồn trên, do thứ tự lấy lock (từ `fromAccount` rồi đến `toAccount`) không nhất quán giữa các luồng, điều kiện Circular Wait đã hình thành.

## 4. Proposed Solutions

Để khắc phục cả hai vấn đề, ta có thể áp dụng các giải pháp sau:
1. **Lock Ordering (Sắp xếp thứ tự Lock)**: Đảm bảo tất cả các luồng luôn yêu cầu các lock theo một thứ tự cố định (ví dụ: theo ID của tài khoản). Điều này phá vỡ điều kiện Circular Wait.
2. **Sử dụng `java.util.concurrent.locks.ReentrantLock` với `tryLock()`**: Thay vì sử dụng intrinsic lock (`synchronized`) có thể block vĩnh viễn, sử dụng timeout để phá vỡ điều kiện Hold and Wait.
3. **Sử dụng Immutable Objects và Thread-safe Data Structures**: Ví dụ như `AtomicReference` hoặc cấu trúc dữ liệu không trạng thái (stateless) kết hợp với các cơ chế lưu trữ có hỗ trợ transaction/ACID (như database locking).
4. **Actor Model / Message Passing**: Đưa các tác vụ xử lý đồng thời vào một queue để xử lý tuần tự bởi một worker duy nhất (giải quyết triệt để Race Condition).

## 5. Solution Implementation

Dưới đây là giải pháp Enterprise kết hợp **Lock Ordering** để chống Deadlock và đảm bảo tính nguyên tử chống Race Condition.

```java
import java.util.concurrent.locks.Lock;
import java.util.concurrent.locks.ReentrantLock;

public class Account {
    private final String id;
    private double balance;
    private final Lock lock = new ReentrantLock();

    public Account(String id, double balance) {
        this.id = id;
        this.balance = balance;
    }

    public String getId() { return id; }
    public double getBalance() { return balance; }
    public Lock getLock() { return lock; }

    public void withdraw(double amount) {
        this.balance -= amount;
    }

    public void deposit(double amount) {
        this.balance += amount;
    }
}

public class TransferService {
    
    public void transfer(Account fromAccount, Account toAccount, double amount) {
        // Khắc phục Deadlock bằng Global Lock Ordering
        Account firstLock, secondLock;
        if (fromAccount.getId().compareTo(toAccount.getId()) < 0) {
            firstLock = fromAccount;
            secondLock = toAccount;
        } else if (fromAccount.getId().compareTo(toAccount.getId()) > 0) {
            firstLock = toAccount;
            secondLock = fromAccount;
        } else {
            throw new IllegalArgumentException("Cannot transfer to the same account");
        }

        firstLock.getLock().lock();
        try {
            secondLock.getLock().lock();
            try {
                // Khắc phục Race Condition: Các thao tác được thực hiện trong Critical Section an toàn
                if (fromAccount.getBalance() >= amount) {
                    fromAccount.withdraw(amount);
                    toAccount.deposit(amount);
                } else {
                    throw new IllegalStateException("Insufficient funds");
                }
            } finally {
                secondLock.getLock().unlock();
            }
        } finally {
            firstLock.getLock().unlock();
        }
    }
}
```

## 6. Trade-offs (Ưu/Nhược điểm)

| Giải pháp | Ưu điểm | Nhược điểm |
| :--- | :--- | :--- |
| **Lock Ordering (như trên)** | Ngăn chặn hoàn toàn Deadlock; đảm bảo tính toàn vẹn (Consistency) cao. | Code phức tạp hơn, khó bảo trì; hiệu năng bị chai (bottleneck) ở các tài khoản nóng (hot accounts). |
| **ReentrantLock `tryLock()`** | Không bao giờ bị treo vĩnh viễn; phục hồi nhanh khỏi contention. | Có thể gây ra **Livelock** nếu nhiều luồng liên tục bị từ chối lock và thử lại. |
| **Pessimistic Locking (DB)** | Dễ thực hiện (vd: `SELECT ... FOR UPDATE`), đồng bộ được qua nhiều instance của service. | Chậm, tăng tải cho database, dễ gây Deadlock ở mức CSDL nếu không sắp xếp thứ tự truy vấn. |
| **Optimistic Locking (CAS/Version)** | Hiệu năng rất tốt dưới tải contention thấp; không chặn (non-blocking). | Khi contention cao (nhiều luồng tranh chấp cập nhật một record), tỷ lệ retry cao dẫn đến tốn CPU. |

## 7. Best Practices (Thực hành chuẩn)

1. **Hạn chế dùng Lock ở lớp Application (Stateless)**: Trong kiến trúc microservices thực tế, ứng dụng Java (Spring Boot) nên hoàn toàn **stateless**. Mọi thao tác thay đổi trạng thái đồng thời nên đẩy xuống Database (dùng Optimistic Locking `@Version` hoặc Pessimistic Locking với Lock Ordering).
2. **Luôn sử dụng Timeout**: Nếu buộc phải dùng Lock cấp ứng dụng, ưu tiên `ReentrantLock.tryLock(time, unit)` thay vì `synchronized` block vô thời hạn. Điều này giúp hệ thống fail-fast thay vì treo cứng.
3. **Giảm thiểu độ lớn của Critical Section**: Chỉ lock những đoạn code thao tác trực tiếp lên state. Không bao giờ thực hiện các lệnh gọi I/O (call API bên ngoài, write file) trong khi đang giữ lock.
4. **Sử dụng Concurrent Collections**: Khi xử lý danh sách thay vì các đối tượng đơn lẻ, ưu tiên các thư viện được thiết kế sẵn như `ConcurrentHashMap`, `CopyOnWriteArrayList` thay vì tự quản lý khóa.
