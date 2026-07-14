# Chapter 10: CompletableFuture Common Mistakes

## 1. Problem Context (Bối cảnh Vấn đề)
When building asynchronous and non-blocking Java applications, developers often use `CompletableFuture` to execute concurrent tasks.
(Khi xây dựng các ứng dụng Java bất đồng bộ và không chặn, các lập trình viên thường sử dụng `CompletableFuture` để thực thi các tác vụ đồng thời.)
However, without a deep understanding of its threading model, the application can suffer from severe performance degradation, thread starvation, and unhandled exceptions.
(Tuy nhiên, nếu không có hiểu biết sâu sắc về mô hình luồng của nó, ứng dụng có thể gặp phải tình trạng suy giảm hiệu năng nghiêm trọng, cạn kiệt luồng và các ngoại lệ không được xử lý.)
In a high-load enterprise backend, improper usage of `CompletableFuture` leads to increased latency and eventual system unresponsiveness.
(Trong một hệ thống backend doanh nghiệp có tải cao, việc sử dụng `CompletableFuture` không đúng cách dẫn đến độ trễ tăng cao và cuối cùng là hệ thống không phản hồi.)

## 2. Problematic Code/Config
Here is a typical example of problematic code using `CompletableFuture` for asynchronous execution.
(Dưới đây là một ví dụ điển hình về mã lỗi khi sử dụng `CompletableFuture` cho việc thực thi bất đồng bộ.)

```java
public class OrderService {
    public void processOrders(List<String> orderIds) {
        List<CompletableFuture<Void>> futures = orderIds.stream()
            .map(id -> CompletableFuture.runAsync(() -> {
                // Simulating a blocking I/O operation (e.g., database call or REST API)
                String data = fetchOrderDataFromDb(id);
                // Potential unhandled exception here
                if (data == null) throw new RuntimeException("Data not found");
                processData(data);
            }))
            .collect(Collectors.toList());

        // Blocking the main thread, and potentially thread pool threads if joined inside another task
        futures.forEach(CompletableFuture::join);
    }
    
    private String fetchOrderDataFromDb(String id) {
        try { Thread.sleep(1000); } catch (InterruptedException e) {} // Blocking I/O
        return id.equals("error") ? null : "Data for " + id;
    }
    
    private void processData(String data) {
        // CPU bound processing
    }
}
```

## 3. Root Cause Analysis
There are three critical flaws in the code above.
(Có ba lỗ hổng nghiêm trọng trong đoạn mã trên.)

First, `CompletableFuture.runAsync()` without an explicit executor uses the `ForkJoinPool.commonPool()`.
(Đầu tiên, `CompletableFuture.runAsync()` mà không có một executor được chỉ định rõ ràng sẽ sử dụng `ForkJoinPool.commonPool()`.)
This pool is designed for CPU-bound tasks and its size is limited to the number of available CPU cores minus one.
(Pool này được thiết kế cho các tác vụ tốn CPU và kích thước của nó được giới hạn ở số lượng lõi CPU khả dụng trừ đi một.)
Executing blocking I/O operations (like database queries) on this pool quickly exhausts all threads, causing thread starvation for the entire JVM.
(Việc thực thi các thao tác I/O bị chặn (như truy vấn cơ sở dữ liệu) trên pool này sẽ nhanh chóng làm cạn kiệt tất cả các luồng, gây ra tình trạng cạn kiệt luồng cho toàn bộ máy ảo Java - JVM.)

Second, exceptions thrown inside the asynchronous block are silently swallowed if not explicitly handled or extracted.
(Thứ hai, các ngoại lệ được ném ra bên trong khối bất đồng bộ sẽ bị nuốt một cách âm thầm nếu không được xử lý hoặc trích xuất một cách rõ ràng.)
When `.join()` is called, it wraps the internal exception into a `CompletionException`, which disrupts the control flow unexpectedly without proper logging.
(Khi `.join()` được gọi, nó bao bọc ngoại lệ bên trong thành một `CompletionException`, điều này làm gián đoạn luồng kiểm soát một cách bất ngờ mà không có bộ log phù hợp.)

Third, using a loop to call `.join()` on a list of futures blocks the calling thread sequentially, defeating the purpose of asynchronous composition.
(Thứ ba, việc sử dụng vòng lặp để gọi `.join()` trên một danh sách các future sẽ chặn luồng gọi một cách tuần tự, làm mất đi mục đích của việc kết hợp bất đồng bộ.)

## 4. Proposed Solutions
To resolve these issues, we must implement the following solutions.
(Để giải quyết những vấn đề này, chúng ta phải triển khai các giải pháp sau.)

1. **Provide a Custom Thread Pool**: Always supply a dedicated `ThreadPoolExecutor` for blocking I/O operations to isolate them from the `commonPool`.
(1. **Cung cấp một Thread Pool Tùy chỉnh**: Luôn cung cấp một `ThreadPoolExecutor` dành riêng cho các thao tác I/O bị chặn để cách ly chúng khỏi `commonPool`.)
2. **Proper Exception Handling**: Use `.exceptionally()`, `.handle()`, or `.whenComplete()` to catch and log errors within the async pipeline.
(2. **Xử lý Ngoại lệ Phù hợp**: Sử dụng `.exceptionally()`, `.handle()`, hoặc `.whenComplete()` để bắt và ghi log các lỗi bên trong luồng xử lý bất đồng bộ.)
3. **Use `CompletableFuture.allOf()`**: Combine all futures into a single future to wait for all parallel tasks to complete simultaneously instead of sequentially blocking.
(3. **Sử dụng `CompletableFuture.allOf()`**: Kết hợp tất cả các futures thành một future duy nhất để chờ tất cả các tác vụ song song hoàn thành cùng một lúc thay vì chặn tuần tự.)

## 5. Solution Implementation
Here is the enterprise-grade implementation resolving the aforementioned flaws.
(Dưới đây là cách triển khai cấp độ doanh nghiệp giải quyết các lỗ hổng đã đề cập ở trên.)

```java
import java.util.List;
import java.util.concurrent.*;
import java.util.stream.Collectors;

public class OrderService {
    
    // Dedicated executor for blocking I/O tasks
    private final ExecutorService ioExecutor = new ThreadPoolExecutor(
        10, 50, 60L, TimeUnit.SECONDS,
        new LinkedBlockingQueue<>(1000),
        new ThreadFactory() {
            private int counter = 0;
            @Override
            public Thread newThread(Runnable r) {
                return new Thread(r, "io-executor-thread-" + counter++);
            }
        },
        new ThreadPoolExecutor.CallerRunsPolicy()
    );

    public void processOrders(List<String> orderIds) {
        List<CompletableFuture<Void>> futures = orderIds.stream()
            .map(id -> CompletableFuture.supplyAsync(() -> fetchOrderDataFromDb(id), ioExecutor)
                .thenAcceptAsync(this::processData, ioExecutor) // Optional: change executor if CPU bound
                .exceptionally(ex -> {
                    // Proper exception logging and handling
                    System.err.println("Failed to process order " + id + ": " + ex.getMessage());
                    return null; // Recover or return default value
                })
            )
            .collect(Collectors.toList());

        // Wait for all futures to complete concurrently without blocking sequentially
        CompletableFuture<Void> allOf = CompletableFuture.allOf(
            futures.toArray(new CompletableFuture[0])
        );

        try {
            // Join once with a timeout to prevent infinite blocking
            allOf.get(5, TimeUnit.SECONDS);
        } catch (TimeoutException | InterruptedException | ExecutionException e) {
            System.err.println("Task execution failed or timed out: " + e.getMessage());
            // Depending on business logic, you might want to cancel pending futures here
        }
    }
    
    private String fetchOrderDataFromDb(String id) {
        try { Thread.sleep(1000); } catch (InterruptedException e) { Thread.currentThread().interrupt(); }
        if (id.equals("error")) throw new RuntimeException("Data not found");
        return "Data for " + id;
    }
    
    private void processData(String data) {
        // CPU bound processing
        System.out.println("Processing: " + data);
    }
}
```

## 6. Trade-offs (Ưu/Nhược điểm)
Let us evaluate the trade-offs of using a custom thread pool and `allOf()`.
(Hãy cùng đánh giá ưu nhược điểm của việc sử dụng thread pool tùy chỉnh và `allOf()`.)

| Approach (Cách tiếp cận) | Pros (Ưu điểm) | Cons (Nhược điểm) |
|---|---|---|
| **ForkJoinPool.commonPool** | Zero configuration; fast for CPU-heavy streams. (Không cần cấu hình; nhanh cho các luồng xử lý nặng về CPU.) | Blocks all async tasks system-wide if used for I/O. (Chặn tất cả các tác vụ bất đồng bộ trên toàn hệ thống nếu được dùng cho I/O.) |
| **Custom I/O Executor** | Isolates I/O delays; prevents starvation of CPU-bound tasks. (Cách ly các độ trễ I/O; ngăn chặn cạn kiệt tài nguyên của các tác vụ tải CPU.) | Requires manual tuning of thread pool parameters (core size, queue limit). (Yêu cầu tinh chỉnh thủ công các tham số của thread pool (kích thước lõi, giới hạn hàng đợi).) |
| **CompletableFuture.allOf()** | Optimizes wait time to the longest individual task. (Tối ưu hóa thời gian chờ bằng đúng tác vụ cá nhân dài nhất.) | Harder to extract individual results if returning data instead of `Void`. (Khó trích xuất kết quả cá nhân hơn nếu trả về dữ liệu thay vì `Void`.) |

## 7. Best Practices (Thực hành chuẩn)
Follow these enterprise best practices when utilizing `CompletableFuture`.
(Hãy tuân thủ các thực hành chuẩn dành cho doanh nghiệp này khi sử dụng `CompletableFuture`.)

1. **Always use overloaded methods taking an `Executor`** when performing any I/O or long-running tasks.
(1. **Luôn sử dụng các phương thức nạp chồng nhận vào một `Executor`** khi thực hiện bất kỳ tác vụ I/O hoặc tác vụ chạy lâu nào.)
2. **Handle exceptions per future** using `.exceptionally()` or `.handle()` before aggregating them with `allOf()`.
(2. **Xử lý ngoại lệ trên từng future** bằng cách sử dụng `.exceptionally()` hoặc `.handle()` trước khi tổng hợp chúng bằng `allOf()`.)
3. **Never block infinitely**. Use `.get(long timeout, TimeUnit unit)` or `.orTimeout()` (Java 9+) instead of `.join()` to ensure system resilience.
(3. **Không bao giờ chặn vô hạn**. Sử dụng `.get(long timeout, TimeUnit unit)` hoặc `.orTimeout()` (Java 9+) thay vì `.join()` để đảm bảo khả năng phục hồi của hệ thống.)
4. **Use ThreadPool Bulkheads**: Separate thread pools for database reads, external API calls, and message queuing to contain failures.
(4. **Sử dụng Vách ngăn ThreadPool**: Tách biệt các thread pool cho việc đọc cơ sở dữ liệu, gọi API bên ngoài và hàng đợi tin nhắn để khoanh vùng các lỗi.)
5. **Beware of ThreadLocal**: Variables like Request Context or Security Context are not automatically propagated to async threads without custom wrappers.
(5. **Cẩn thận với ThreadLocal**: Các biến như Ngữ cảnh Yêu cầu (Request Context) hoặc Ngữ cảnh Bảo mật (Security Context) không tự động truyền sang các luồng bất đồng bộ nếu không có các bộ bao bọc (wrappers) tùy chỉnh.)
