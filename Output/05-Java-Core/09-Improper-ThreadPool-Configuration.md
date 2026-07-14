# Chương 9: Cấu hình ThreadPool không hợp lệ (Improper ThreadPool Configuration)

## 1. Problem Context (Bối cảnh Vấn đề)
Trong các hệ thống phân tán và ứng dụng backend tải cao, Java `ThreadPoolExecutor` hoặc các executor mặc định (như `Executors.newCachedThreadPool()`, `Executors.newFixedThreadPool()`) thường được sử dụng để xử lý các tác vụ bất đồng bộ.
Vấn đề xảy ra khi hệ thống gặp phải hiện tượng tăng đột biến lưu lượng (traffic spike) hoặc các dịch vụ phụ thuộc phản hồi chậm. Các thread bị kẹt (block), dẫn đến cạn kiệt tài nguyên bộ nhớ (OOM - OutOfMemoryError) hoặc CPU quá tải do context switching. Hệ thống bị treo hoàn toàn (unresponsive) vì không còn thread nào để phục vụ các request mới.

## 2. Problematic Code/Config
Đoạn mã dưới đây sử dụng `Executors.newFixedThreadPool` hoặc `newCachedThreadPool` một cách ngây thơ trong môi trường Enterprise:

```java
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

public class OrderProcessingService {
    // Lỗi 1: Sử dụng FixedThreadPool với hàng đợi không giới hạn (Unbounded Queue)
    private final ExecutorService fixedThreadPool = Executors.newFixedThreadPool(50);
    
    // Lỗi 2: Sử dụng CachedThreadPool không giới hạn số lượng Thread
    private final ExecutorService cachedThreadPool = Executors.newCachedThreadPool();

    public void processOrder(Order order) {
        fixedThreadPool.submit(() -> {
            // Giả lập gọi API bên ngoài bị timeout hoặc I/O chậm
            externalPaymentGatewayCall(order);
        });
    }
}
```

## 3. Root Cause Analysis
- **Unbounded Queue (Hàng đợi không giới hạn)**: `Executors.newFixedThreadPool(n)` sử dụng `LinkedBlockingQueue` mặc định không giới hạn kích thước (`Integer.MAX_VALUE`). Khi số lượng tác vụ gửi đến (submit) vượt quá tốc độ xử lý của 50 threads, các tác vụ sẽ bị dồn vào hàng đợi. Kết quả là bộ nhớ heap sẽ phình to cho đến khi xảy ra lỗi `java.lang.OutOfMemoryError: GC overhead limit exceeded` hoặc `OOM: Java heap space`.
- **Unbounded Threads (Số lượng thread không giới hạn)**: `Executors.newCachedThreadPool()` sử dụng `SynchronousQueue` và cho phép tạo số lượng thread lên tới `Integer.MAX_VALUE`. Khi có lượng lớn request đồng thời, executor sẽ sinh ra hàng ngàn threads. Mỗi thread trên JVM tiêu tốn khoảng 1MB RAM cho call stack. Hậu quả là JVM bị crash do `java.lang.OutOfMemoryError: unable to create new native thread`, hoặc hệ thống bị thắt cổ chai do chi phí chuyển đổi ngữ cảnh (Context Switching Overhead) của CPU.
- **Thiếu chính sách từ chối (Rejection Policy)**: Các executor mặc định áp dụng chính sách `AbortPolicy`, ném ra `RejectedExecutionException` mà không có cơ chế xử lý dự phòng (fallback) hoặc ghi log phù hợp, dẫn đến mất mát dữ liệu thầm lặng.

## 4. Proposed Solutions
- **Sử dụng Custom ThreadPoolExecutor**: Khởi tạo cấu hình tường minh bao gồm `corePoolSize`, `maximumPoolSize`, `keepAliveTime`, và đặc biệt là hàng đợi có giới hạn (`Bounded Queue`).
- **Cấu hình Rejection Policy (Chính sách từ chối)**: Áp dụng các chính sách như `CallerRunsPolicy` để tạo backpressure, hoặc custom policy để đưa tác vụ vào Kafka/Dead Letter Queue (DLQ).
- **Phân tách Thread Pool (Bulkhead Pattern)**: Tạo các Thread Pool riêng biệt cho từng loại tác vụ (I/O-intensive vs CPU-intensive) để ngăn chặn hiệu ứng domino khi một dịch vụ gặp sự cố.
- **Sử dụng Virtual Threads (Java 21+)**: Tận dụng Project Loom với `Executors.newVirtualThreadPerTaskExecutor()` cho các tác vụ I/O bound để giải quyết chi phí tài nguyên của OS threads.

## 5. Solution Implementation
Dưới đây là cấu hình hoàn chỉnh cho một ThreadPool Enterprise, khắc phục triệt để các lỗi trên:

```java
import java.util.concurrent.*;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

public class ResilientThreadPoolConfig {
    private static final Logger log = LoggerFactory.getLogger(ResilientThreadPoolConfig.class);

    public static ExecutorService createEnterpriseThreadPool() {
        int corePoolSize = Runtime.getRuntime().availableProcessors();
        int maxPoolSize = corePoolSize * 4; // Tùy thuộc vào tác vụ I/O bound
        long keepAliveTime = 60L;
        int queueCapacity = 1000;

        // Sử dụng Bounded Queue (Hàng đợi có giới hạn)
        BlockingQueue<Runnable> boundedQueue = new ArrayBlockingQueue<>(queueCapacity);

        // Đặt tên cho Thread để dễ dàng debug và profiling
        ThreadFactory threadFactory = new ThreadFactory() {
            private int counter = 1;
            @Override
            public Thread newThread(Runnable r) {
                Thread t = new Thread(r, "OrderProcessor-Thread-" + counter++);
                t.setUncaughtExceptionHandler((thread, exception) -> 
                    log.error("Uncaught exception in thread {}: {}", thread.getName(), exception.getMessage())
                );
                return t;
            }
        };

        // Khởi tạo ThreadPoolExecutor với Custom Rejection Policy
        return new ThreadPoolExecutor(
            corePoolSize,
            maxPoolSize,
            keepAliveTime,
            TimeUnit.SECONDS,
            boundedQueue,
            threadFactory,
            new ThreadPoolExecutor.CallerRunsPolicy() // Backpressure: Caller tự thực thi tác vụ nếu Pool đầy
        );
    }
}
```

## 6. Trade-offs (Ưu/Nhược điểm)

| Giải pháp | Ưu điểm (Pros) | Nhược điểm (Cons) | Use Case |
|---|---|---|---|
| Bounded Queue + CallerRunsPolicy | Tránh OOM, cung cấp cơ chế backpressure tự nhiên lên hệ thống gọi (caller). | Caller thread có thể bị block, làm chậm toàn bộ flow của request gửi tới. | Hệ thống chịu tải cao, ưu tiên tính ổn định hơn độ trễ (latency). |
| Bounded Queue + Custom DLQ Policy | Không chặn (block) caller thread, đảm bảo không mất dữ liệu bằng cách lưu vào DLQ. | Phức tạp trong việc cấu hình và quản lý DLQ (ví dụ: RabbitMQ/Kafka). | Hệ thống yêu cầu không bao giờ được mất message. |
| Virtual Threads (Java 21) | Cực kỳ nhẹ, tạo được hàng triệu threads, code dễ đọc (imperative style). | Không phù hợp cho các tác vụ CPU-intensive, có thể gặp hiện tượng `Pinning` khi dùng `synchronized`. | Ứng dụng I/O-intensive, thực hiện nhiều block calls (HTTP/DB). |

## 7. Best Practices (Thực hành chuẩn)
- **Monitoring & Alerting (Giám sát và cảnh báo)**: Luôn thu thập số liệu (metrics) của ThreadPool thông qua Micrometer hoặc JMX (ví dụ: `activeThreads`, `queueSize`, `taskCount`). Cài đặt cảnh báo khi `queueSize` đạt trên 80% sức chứa.
- **Tuning dựa trên thực tế**: Sử dụng công thức định cỡ (sizing): `Threads = Number of CPUs * Target CPU utilization * (1 + Wait time / Compute time)`. Liên tục load test và điều chỉnh.
- **Tránh chia sẻ Thread Pool**: Áp dụng Bulkhead Pattern. Không bao giờ dùng chung Thread Pool giữa các tác vụ quan trọng (như xử lý đơn hàng) và tác vụ chạy nền (như gửi email), tránh cạn kiệt tài nguyên cục bộ.
- **Graceful Shutdown**: Luôn gọi `shutdown()` và `awaitTermination()` khi ứng dụng tắt, để đảm bảo các tác vụ đang thực thi được xử lý xong, tránh mất dữ liệu.
