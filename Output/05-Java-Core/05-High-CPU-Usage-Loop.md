# 05 - High CPU Usage Due to Infinite/Tight Loops

## 1. Problem Context (Bối cảnh Vấn đề)
Một trong những nguyên nhân phổ biến nhất gây ra tình trạng CPU Spike (CPU đạt 100%) trong các ứng dụng Java Enterprise là việc sử dụng các vòng lặp vô hạn (infinite loops) hoặc các vòng lặp quá dày đặc (tight loops) mà không có cơ chế giải phóng tài nguyên. Vấn đề này thường xuất hiện khi xử lý polling, chờ đợi một trạng thái thay đổi từ một luồng (thread) khác, hoặc duyệt qua một cấu trúc dữ liệu lớn không tối ưu. Hậu quả là CPU liên tục thực thi các chỉ thị mà không có thời gian nghỉ, làm giảm hiệu suất của toàn bộ hệ thống và có thể dẫn đến việc ứng dụng bị crash hoặc không phản hồi (unresponsive).

## 2. Problematic Code/Config
Đoạn code dưới đây minh họa một lỗi phổ biến khi sử dụng vòng lặp `while` để chờ một cờ (flag) thay đổi trạng thái mà không có độ trễ (delay) hoặc cơ chế đồng bộ hóa phù hợp:

```java
public class HighCpuTask implements Runnable {
    private boolean isDataReady = false;

    public void setDataReady(boolean ready) {
        this.isDataReady = ready;
    }

    @Override
    public void run() {
        // Tight loop: Liên tục kiểm tra trạng thái mà không có Thread.sleep() hoặc cơ chế wait/notify
        while (!isDataReady) {
            // Do nothing, just wait for the flag to change
        }
        
        System.out.println("Data is ready, processing...");
        // Process data
    }
}
```

## 3. Root Cause Analysis
- **Thiếu cơ chế nhường CPU (Yielding/Sleeping):** Vòng lặp `while (!isDataReady)` thực thi hàng triệu lần mỗi giây. Do không có bất kỳ lệnh I/O nào hoặc thời gian chờ (`sleep`), luồng (thread) này độc chiếm CPU core, khiến CPU usage tăng vọt lên 100% cho core đó.
- **Vấn đề về Visibility của bộ nhớ (Memory Visibility):** Trong Java, nếu biến `isDataReady` không được khai báo với từ khóa `volatile`, luồng đang thực thi vòng lặp có thể cache giá trị của biến này vào thanh ghi nội bộ (CPU register hoặc L1 cache). Ngay cả khi một luồng khác thay đổi giá trị của `isDataReady` thành `true`, luồng hiện tại có thể không bao giờ nhìn thấy sự thay đổi này, dẫn đến một vòng lặp vô hạn thực sự (infinite loop).

## 4. Proposed Solutions
- **Giải pháp 1: Sử dụng `Thread.sleep()` hoặc `Thread.yield()`:** Thêm một khoảng thời gian nghỉ nhỏ trong vòng lặp để nhường CPU cho các tác vụ khác.
- **Giải pháp 2: Sử dụng biến `volatile`:** Đảm bảo tính khả kiến (visibility) của bộ nhớ giữa các luồng.
- **Giải pháp 3: Cơ chế Wait/Notify hoặc `CountDownLatch` (Khuyến nghị):** Chuyển từ cơ chế Polling sang cơ chế Event-driven. Luồng sẽ ngủ hoàn toàn (blocked state) cho đến khi được đánh thức bởi luồng khác.
- **Giải pháp 4: Sử dụng `CompletableFuture` hoặc Reactive Programming:** Xử lý luồng dữ liệu một cách bất đồng bộ mà không cần block luồng hiện tại.

## 5. Solution Implementation
Dưới đây là cách triển khai giải pháp tối ưu nhất sử dụng `CountDownLatch` (hoặc Wait/Notify) kết hợp với cơ chế concurrency hiện đại của Java để giải quyết triệt để lỗi thiết kế trên:

```java
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;

public class OptimizedTask implements Runnable {
    // Sử dụng CountDownLatch để luồng có thể block chờ thay vì polling
    private final CountDownLatch latch = new CountDownLatch(1);

    public void setDataReady() {
        // Giảm biến đếm về 0, đánh thức tất cả các luồng đang chờ
        latch.countDown();
    }

    @Override
    public void run() {
        try {
            System.out.println("Thread is waiting for data...");
            // Luồng sẽ ngủ (block) hoàn toàn, không tiêu thụ CPU
            // Sử dụng timeout để tránh deadlock nếu tín hiệu không bao giờ đến
            boolean isReady = latch.await(10, TimeUnit.SECONDS);
            
            if (isReady) {
                System.out.println("Data is ready, processing...");
                // Process data
            } else {
                System.out.println("Timeout waiting for data.");
            }
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
            System.err.println("Thread was interrupted.");
        }
    }
}
```

## 6. Trade-offs (Ưu/Nhược điểm)

| Giải pháp | Ưu điểm | Nhược điểm |
| --- | --- | --- |
| **Thêm `Thread.sleep(ms)`** | Dễ dàng triển khai, sửa lỗi nhanh chóng cho các codebase cũ. | Phản hồi chậm (độ trễ bằng với thời gian sleep). Vẫn tốn một phần nhỏ CPU để thức dậy kiểm tra. |
| **Sử dụng `volatile`** | Đảm bảo luồng nhìn thấy sự thay đổi biến. | Không giải quyết được vấn đề hao tốn CPU nếu vẫn giữ tight loop. |
| **`Wait/Notify` / `CountDownLatch`** | Hiệu suất tối ưu nhất, CPU usage gần như bằng 0 trong lúc chờ. Phản hồi tức thì khi có tín hiệu. | Phức tạp hơn trong việc thiết kế, cần hiểu rõ về luồng (Thread) và cơ chế khóa (Lock/Monitor) trong Java. |
| **`CompletableFuture`** | Tận dụng tốt mô hình bất đồng bộ (asynchronous), dễ dàng kết hợp (chain) các tác vụ. | Đòi hỏi thay đổi luồng xử lý của ứng dụng sang mô hình bất đồng bộ (callback/reactive). |

## 7. Best Practices (Thực hành chuẩn)
- **Tuyệt đối tránh Tight Loops:** Không bao giờ sử dụng vòng lặp `while` trống hoặc chỉ kiểm tra điều kiện mà không có cơ chế block/sleep trong môi trường production.
- **Ưu tiên Event-Driven thay vì Polling:** Khi cần giao tiếp giữa các luồng, hãy sử dụng các cơ chế hướng sự kiện như `CountDownLatch`, `CyclicBarrier`, `Semaphore`, hoặc cấu trúc dữ liệu BlockingQueue thay vì polling trạng thái liên tục.
- **Sử dụng Timeout:** Khi áp dụng các cơ chế chờ (await/wait), luôn luôn thiết lập một khoảng thời gian `timeout` hợp lý để ngăn chặn tình trạng Deadlock hoặc Resource Exhaustion (cạn kiệt tài nguyên) trong trường hợp luồng phát tín hiệu bị lỗi.
- **Giám sát (Monitoring):** Sử dụng các công cụ như JProfiler, VisualVM, hoặc APM (Application Performance Monitoring) như Datadog, New Relic để phát hiện sớm các thread tiêu tốn nhiều CPU một cách bất thường (Thread Profiling / CPU Sampling).
