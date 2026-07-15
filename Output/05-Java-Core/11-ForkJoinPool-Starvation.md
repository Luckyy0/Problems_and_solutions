# 11: Lỗi Cạn Kiệt Tài Nguyên ForkJoinPool (ForkJoinPool Starvation)

## 1. Problem Context (Bối cảnh Vấn đề)
Trong Java 8+, tính năng Parallel Stream và `CompletableFuture` mặc định sử dụng chung một thread pool là `ForkJoinPool.commonPool()`.
Khi hệ thống xử lý lượng lớn request đồng thời, việc lạm dụng hoặc sử dụng sai các luồng này có thể dẫn đến hiện tượng treo toàn bộ ứng dụng (Thread Starvation). Đặc biệt, khi thực hiện các tác vụ I/O blocking (gọi API HTTP, truy vấn database) trong `commonPool`, toàn bộ pool sẽ bị block.

## 2. Problematic Code/Config
```java
@Service
public class OrderService {
    
    // Tác vụ giả lập I/O block mất 2 giây
    private String processPayment(String orderId) {
        try {
            Thread.sleep(2000); 
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
        }
        return "SUCCESS:" + orderId;
    }

    public List<String> processBatchOrders(List<String> orderIds) {
        // ANTI-PATTERN: Sử dụng parallel stream (dùng chung ForkJoinPool.commonPool)
        // cho tác vụ I/O blocking.
        return orderIds.parallelStream()
                .map(this::processPayment)
                .collect(Collectors.toList());
    }

    public CompletableFuture<String> processOrderAsync(String orderId) {
        // ANTI-PATTERN: supplyAsync mặc định sử dụng ForkJoinPool.commonPool()
        return CompletableFuture.supplyAsync(() -> processPayment(orderId));
    }
}
```

## 3. Root Cause Analysis
- `ForkJoinPool.commonPool()` có kích thước mặc định bằng số lượng CPU cores trừ đi 1 (`Runtime.getRuntime().availableProcessors() - 1`).
- `ForkJoinPool` được thiết kế tối ưu cho các tác vụ tính toán chuyên sâu (CPU-bound) dựa trên thuật toán "Work-Stealing", trong đó các task nhỏ liên tục phân nhánh (fork) và kết hợp (join).
- Khi một thread trong `commonPool` thực hiện I/O blocking (VD: gọi HTTP request tốn 2 giây), thread đó sẽ bị block, không thể thực hiện task khác.
- Nếu số lượng I/O task lớn hơn hoặc bằng kích thước của pool, toàn bộ `commonPool` bị cạn kiệt (Starvation). Các chức năng khác trong hệ thống vô tình chia sẻ pool này (như xử lý event nội bộ, tính toán parallel stream khác) sẽ bị kẹt (hung), gây ra tình trạng giảm hiệu suất nghiêm trọng (Cascading Failure).

## 4. Proposed Solutions
- **Giải pháp 1**: Tạo một `ExecutorService` (VD: `ThreadPoolExecutor`) riêng biệt, có cấu hình kích thước phù hợp (Dựa trên công thức Little's Law) dành riêng cho các tác vụ I/O-bound.
- **Giải pháp 2**: Sử dụng `ManagedBlocker` của `ForkJoinPool` để pool tự động tạo thêm thread bù đắp khi có thread bị block. Tuy nhiên, không khuyến khích cách này cho tác vụ quá nặng I/O.
- **Giải pháp 3**: Thay đổi thiết kế từ Blocking I/O sang Non-blocking I/O (Reactive Programming với Spring WebFlux, Project Reactor).

## 5. Solution Implementation
Giải pháp tiêu chuẩn: Cấu hình Thread Pool chuyên dụng cho I/O tasks (Bulkhead Pattern).

```java
@Configuration
public class ThreadPoolConfig {

    @Bean(name = "ioExecutor")
    public ExecutorService ioExecutor() {
        // Cấu hình custom ThreadPool cho tác vụ I/O bound
        return new ThreadPoolExecutor(
            50, // core pool size
            200, // max pool size
            60L, TimeUnit.SECONDS,
            new ArrayBlockingQueue<>(1000), // Capacity của queue
            new ThreadFactoryBuilder().setNameFormat("io-thread-%d").build(),
            new ThreadPoolExecutor.CallerRunsPolicy() // Tránh mất task khi quá tải
        );
    }
}

@Service
public class OrderService {

    private final ExecutorService ioExecutor;

    public OrderService(@Qualifier("ioExecutor") ExecutorService ioExecutor) {
        this.ioExecutor = ioExecutor;
    }

    private String processPayment(String orderId) {
        try {
            Thread.sleep(2000);
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
        }
        return "SUCCESS:" + orderId;
    }

    // CÁCH ĐÚNG: Sử dụng Custom ExecutorService cho CompletableFuture thay vì commonPool
    public CompletableFuture<String> processOrderAsync(String orderId) {
        return CompletableFuture.supplyAsync(() -> processPayment(orderId), ioExecutor);
    }
    
    // CÁCH ĐÚNG: Gom nhiều task và submit vào ioExecutor
    public List<String> processBatchOrdersSafely(List<String> orderIds) {
        List<CompletableFuture<String>> futures = orderIds.stream()
                .map(id -> CompletableFuture.supplyAsync(() -> processPayment(id), ioExecutor))
                .collect(Collectors.toList());

        return futures.stream()
                .map(CompletableFuture::join)
                .collect(Collectors.toList());
    }
}
```

## 6. Trade-offs (Ưu/Nhược điểm)

| Giải pháp | Ưu điểm | Nhược điểm | Use case |
|-----------|---------|------------|----------|
| Custom Thread Pool (`ExecutorService`) | Cô lập tài nguyên, tránh hiệu ứng Domino, dễ giám sát và tinh chỉnh. | Tiêu tốn thêm bộ nhớ và chi phí context switch nếu số lượng thread quá lớn. | Tác vụ I/O Blocking điển hình (gọi API, DB query). |
| `ForkJoinPool.ManagedBlocker` | Tái sử dụng `commonPool`, cú pháp không cần tạo thêm bean. | Khó kiểm soát tổng số lượng thread, dễ gây OutOfMemory (OOM) nếu block quá nhiều. | Tác vụ block ngắn hạn (short-lived lock, synchronize). |
| Non-blocking I/O (WebFlux) | Hiệu năng cao nhất, ít tiêu tốn tài nguyên thread nhất. | Yêu cầu thay đổi toàn bộ kiến trúc và hệ sinh thái thư viện (R2DBC, WebClient). | Hệ thống microservice I/O heavy (API Gateway, BFF). |

## 7. Best Practices (Thực hành chuẩn)
1. **Bulkhead Pattern**: Tuyệt đối không dùng `ForkJoinPool.commonPool()` hoặc `parallelStream()` cho các tác vụ I/O Blocking. Luôn phân lập thành pool riêng rẽ.
2. **Kích thước Pool cho I/O**: Dùng công thức: Threads = CPU_Cores * (1 + Wait_Time / Compute_Time). Tác vụ I/O thường có thời gian wait lớn nên pool size từ 50-200 là hợp lý.
3. **Giám sát (Monitoring)**: Sử dụng Micrometer kết hợp với Prometheus/Grafana để theo dõi số lượng Active Thread, Queue Size của `ioExecutor`.
4. **Cơ chế Backpressure**: Cấu hình `RejectedExecutionHandler` (VD: `CallerRunsPolicy` hoặc ném `Exception`) hợp lý để kiểm soát tình trạng tràn Queue thay vì lỗi im lặng (Silent failure).
