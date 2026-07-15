# 13. Synchronized Bottlenecks

## 1. Problem Context (Bối cảnh Vấn đề)
Trong các hệ thống enterprise đòi hỏi khả năng xử lý đồng thời cao (high concurrency), việc đảm bảo tính toàn vẹn của dữ liệu chia sẻ (shared state) là bắt buộc. Lập trình viên thường sử dụng từ khóa `synchronized` ở cấp độ phương thức (method-level) để ngăn chặn Race Condition. Tuy nhiên, khi hệ thống chịu tải lớn, khối lượng truy cập đồng thời tăng đột biến, phương pháp này sẽ biến thành nút thắt cổ chai (bottleneck) nghiêm trọng, làm giảm mạnh thông lượng (throughput) và tăng độ trễ (latency).

## 2. Problematic Code/Config
```java
@Service
public class OrderService {
    private final Map<String, Integer> inventory = new HashMap<>();

    // Anti-pattern: Synchronized at method level
    public synchronized void processOrder(String productId, int quantity) {
        // Mô phỏng công việc tốn thời gian không liên quan đến state (I/O, Network)
        performValidation(productId);
        callExternalPaymentGateway();

        // Phần thực sự cần lock (Critical Section)
        Integer currentStock = inventory.getOrDefault(productId, 0);
        if (currentStock >= quantity) {
            inventory.put(productId, currentStock - quantity);
        } else {
            throw new OutOfStockException("Not enough stock");
        }
    }
    
    private void performValidation(String productId) {
        try { Thread.sleep(50); } catch (InterruptedException e) {}
    }
    
    private void callExternalPaymentGateway() {
        try { Thread.sleep(200); } catch (InterruptedException e) {}
    }
}
```

## 3. Root Cause Analysis
Từ khóa `synchronized` trên instance method sẽ chiếm giữ lock của toàn bộ object (monitor lock của `this`). Điều này có nghĩa là tại một thời điểm, chỉ có duy nhất một thread được phép thực thi phương thức `processOrder`. 
- **Phạm vi Lock quá lớn (Lock Granularity):** Các tác vụ I/O tốn kém như `performValidation` và `callExternalPaymentGateway` không làm thay đổi shared state nhưng vẫn nằm trong phạm vi lock, khiến các thread khác phải chờ đợi một cách vô lý.
- **Thread Contention (Xung đột luồng):** Các thread đến sau sẽ bị hệ điều hành đẩy vào trạng thái `BLOCKED`. Việc tranh chấp lock liên tục gây ra hiện tượng Context Switching với chi phí rất cao ở mức OS, tiêu tốn tài nguyên CPU.
- **Amdahl's Law:** Phần code chạy tuần tự (serialized execution) càng lớn thì khả năng mở rộng (scalability) của hệ thống đa luồng càng thấp. Dù bạn có nâng cấp cấp số lượng core CPU, hệ thống vẫn không thể xử lý nhanh hơn.

## 4. Proposed Solutions
- **Giải pháp 1: Thu hẹp phạm vi Lock (Lock Stripping / Block-level Synchronization)**. Chỉ bao bọc từ khóa `synchronized` quanh đúng phần code chia sẻ biến trạng thái (Critical Section).
- **Giải pháp 2: Sử dụng Concurrent Collections**. Thay vì tự quản lý lock với `HashMap`, sử dụng `ConcurrentHashMap` kết hợp với các toán tử tính toán đồng thời nguyên tử (atomic).
- **Giải pháp 3: Sử dụng `ReentrantLock`**. Cung cấp khả năng điều khiển lock linh hoạt hơn, cho phép non-blocking lock (`tryLock`) hoặc cơ chế công bằng (`fairness`).
- **Giải pháp 4: Chuyển sang Non-blocking Algorithm (Atomic Variables)**. Sử dụng `AtomicInteger` hoặc `LongAdder` cho các phép đếm đơn giản mà không dùng lock vật lý.

## 5. Solution Implementation
Dưới đây là mã nguồn kết hợp Giải pháp 1 và 2 (Sử dụng `ConcurrentHashMap` cho tính an toàn bộ nhớ và thu hẹp critical section).

```java
@Service
public class OrderService {
    private final ConcurrentHashMap<String, AtomicInteger> inventory = new ConcurrentHashMap<>();

    public void processOrder(String productId, int quantity) {
        // Các thao tác tốn thời gian được thực thi song song cho nhiều thread (không bị block)
        performValidation(productId);
        callExternalPaymentGateway();

        // Xử lý an toàn với Thread-safe data structure và lock-free mindset
        inventory.compute(productId, (key, currentStock) -> {
            if (currentStock == null || currentStock.get() < quantity) {
                throw new OutOfStockException("Not enough stock");
            }
            // Trừ số lượng an toàn
            currentStock.addAndGet(-quantity);
            return currentStock;
        });
    }

    private void performValidation(String productId) {
        try { Thread.sleep(50); } catch (InterruptedException e) {}
    }

    private void callExternalPaymentGateway() {
        try { Thread.sleep(200); } catch (InterruptedException e) {}
    }
}
```
*Lưu ý: Phương thức `compute` của `ConcurrentHashMap` đảm bảo tính nguyên tử (atomicity) cho thao tác đọc-sửa-ghi dựa trên một key hiện hành. Sự kết hợp với `AtomicInteger` giúp loại bỏ hoàn toàn Explicit Lock ra khỏi logic nghiệp vụ.*

## 6. Trade-offs (Ưu/Nhược điểm)

| Giải pháp | Ưu điểm | Nhược điểm | Use Case |
|-----------|---------|------------|----------|
| **Method-level Synchronized** (Anti-pattern) | Code đơn giản, dễ đọc. | Hiệu năng cực kém khi high load, gây thắt cổ chai lớn. | Chạy script nhỏ lẻ nội bộ, môi trường low concurrency. |
| **Block-level Synchronized** | Tăng đáng kể thông lượng, giảm thời gian block. | Cần lập trình viên phân tích kỹ để xác định đúng ranh giới của critical section. | Xử lý logic phức tạp cần bảo vệ nhiều biến cùng lúc. |
| **Concurrent Collections & Atomics** | Non-blocking/Lock-free phần lớn, hiệu năng tối đa. | Cú pháp có thể phức tạp với các thao tác kép, khó debug hơn. | Hệ thống High-Throughput (E-commerce, Trading). |
| **ReentrantLock** | Hỗ trợ tryLock, timeout, interruptible và fair lock. | Dễ bị memory leak hoặc deadlock nếu quên unlock trong khối `finally`. | Khi cần cơ chế điều khiển lock nâng cao thay vì intrinsic lock. |

## 7. Best Practices (Thực hành chuẩn)
- **Giảm thiểu phạm vi khóa (Minimize Lock Scope):** Tuyệt đối không bao giờ đặt các tác vụ I/O chậm chạp (gọi API bên thứ 3, thao tác ổ đĩa, truy vấn database nặng) vào bên trong một khối `synchronized`. Khóa càng ít lệnh càng tốt.
- **Tránh khóa trên các đối tượng dễ thay đổi (Mutable Objects):** Chỉ lock trên một đối tượng `final` độc lập để bảo đảm an toàn. (VD: `private final Object lock = new Object();`).
- **Ưu tiên gói `java.util.concurrent`:** Hãy luôn luôn sử dụng các API như `ConcurrentHashMap`, `CopyOnWriteArrayList`, hoặc các lớp khóa nâng cao thay vì tự viết mã bằng lệnh `synchronized` cơ bản.
- **Áp dụng Optimistic Locking:** Trong môi trường Read-heavy ít xung đột, sử dụng cơ chế CAS (Compare-And-Swap) với `Atomic` hoặc `StampedLock` để tăng hiệu năng tối đa thay vì sử dụng khóa bi quan (Pessimistic Locking).
