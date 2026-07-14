# 01. Memory Leaks in Java (Rò rỉ bộ nhớ trong Java)

## 1. Problem Context (Bối cảnh Vấn đề)
Memory leaks in Java occur when objects that are no longer needed by the application are still referenced by the Garbage Collector roots.
Rò rỉ bộ nhớ trong Java xảy ra khi các đối tượng không còn được ứng dụng cần đến nhưng vẫn được tham chiếu bởi các rễ của Trình thu gom rác (Garbage Collector roots).
As a result, the Garbage Collector cannot reclaim their memory, leading to a gradual increase in heap usage.
Hậu quả là Trình thu gom rác không thể thu hồi bộ nhớ của chúng, dẫn đến việc sử dụng heap tăng dần.
In enterprise backend systems running for a long time, this eventually causes an `OutOfMemoryError`, crashing the application.
Trong các hệ thống backend doanh nghiệp chạy trong thời gian dài, điều này cuối cùng gây ra lỗi `OutOfMemoryError`, làm sập ứng dụng.

## 2. Problematic Code/Config (Mã nguồn/Cấu hình gây lỗi)
A common scenario is storing objects in a static collection without ever removing them.
Một kịch bản phổ biến là lưu trữ các đối tượng trong một collection tĩnh mà không bao giờ xóa chúng.

```java
import java.util.ArrayList;
import java.util.List;

public class CacheManager {
    // Static list holding strong references to objects
    // Danh sách tĩnh giữ các tham chiếu mạnh đến các đối tượng
    private static final List<Object> cache = new ArrayList<>();

    public void addToCache(Object data) {
        cache.add(data); // Objects are added but never removed
        // Các đối tượng được thêm vào nhưng không bao giờ bị xóa
    }
}
```

Another classic issue is unclosed resources or ThreadLocal variables not being cleaned up in thread pools.
Một vấn đề kinh điển khác là các tài nguyên không được đóng hoặc các biến ThreadLocal không được dọn dẹp trong các thread pool.

## 3. Root Cause Analysis (Phân tích nguyên nhân gốc rễ)
Java's Garbage Collector (GC) uses a Mark-and-Sweep algorithm starting from GC Roots (such as static variables, active threads, and local variables).
Trình thu gom rác (GC) của Java sử dụng thuật toán Đánh dấu-và-Quét (Mark-and-Sweep) bắt đầu từ các GC Roots (chẳng hạn như biến tĩnh, luồng đang hoạt động và biến cục bộ).
When an object is added to a static collection, the static variable serves as a GC root, maintaining a strong reference to the collection and all its elements.
Khi một đối tượng được thêm vào một collection tĩnh, biến tĩnh đóng vai trò là một GC root, duy trì một tham chiếu mạnh đến collection và tất cả các phần tử của nó.
Unless explicitly removed, the GC will never collect these objects, even if the rest of the application no longer uses them.
Trừ khi được xóa một cách rõ ràng, GC sẽ không bao giờ thu gom các đối tượng này, ngay cả khi phần còn lại của ứng dụng không còn sử dụng chúng nữa.
This breaks the assumption of automatic memory management and leads to heap exhaustion.
Điều này phá vỡ giả định về việc quản lý bộ nhớ tự động và dẫn đến cạn kiệt heap.

## 4. Proposed Solutions (Các giải pháp đề xuất)
1. Use weak references using `WeakHashMap` so the GC can reclaim keys when they are no longer referenced elsewhere.
1. Sử dụng các tham chiếu yếu bằng cách dùng `WeakHashMap` để GC có thể thu hồi các khóa khi chúng không còn được tham chiếu ở nơi nào khác.
2. Implement an Eviction Policy (e.g., LRU - Least Recently Used) or Time-to-Live (TTL) for cached objects.
2. Triển khai Chính sách Trục xuất (ví dụ: LRU - Được sử dụng ít nhất gần đây) hoặc Thời gian Sống (TTL) cho các đối tượng được lưu trữ.
3. Explicitly clear collections or set references to null when objects are no longer needed.
3. Xóa các collection một cách rõ ràng hoặc gán các tham chiếu thành null khi các đối tượng không còn cần thiết.
4. Clean up `ThreadLocal` variables in a `finally` block when using thread pools.
4. Dọn dẹp các biến `ThreadLocal` trong khối `finally` khi sử dụng thread pools.

## 5. Solution Implementation (Triển khai giải pháp)
To fix the static cache issue, we can replace the standard `ArrayList` with a proper caching library like Caffeine, or use a `WeakHashMap`.
Để sửa lỗi cache tĩnh, chúng ta có thể thay thế `ArrayList` tiêu chuẩn bằng một thư viện caching chuyên dụng như Caffeine, hoặc sử dụng `WeakHashMap`.
Here is an implementation using a `WeakHashMap` to allow garbage collection of unused keys.
Dưới đây là một cách triển khai sử dụng `WeakHashMap` để cho phép thu gom rác đối với các khóa không sử dụng.

```java
import java.util.Map;
import java.util.WeakHashMap;

public class CacheManagerFixed {
    // WeakHashMap allows the GC to collect keys if there are no other strong references to them
    // WeakHashMap cho phép GC thu gom các khóa nếu không có các tham chiếu mạnh khác trỏ đến chúng
    private final Map<Object, Object> cache = new WeakHashMap<>();

    public void addToCache(Object key, Object value) {
        cache.put(key, value);
    }
    
    public Object getFromCache(Object key) {
        return cache.get(key);
    }
}
```

For robust enterprise applications, use a dedicated cache like Caffeine:
Đối với các ứng dụng doanh nghiệp mạnh mẽ, hãy sử dụng một bộ đệm chuyên dụng như Caffeine:

```java
import com.github.benmanes.caffeine.cache.Cache;
import com.github.benmanes.caffeine.cache.Caffeine;
import java.util.concurrent.TimeUnit;

public class EnterpriseCacheManager {
    // Cache with maximum size and time-based eviction
    // Bộ đệm với kích thước tối đa và cơ chế trục xuất dựa trên thời gian
    private final Cache<String, Object> cache = Caffeine.newBuilder()
            .maximumSize(10_000)
            .expireAfterWrite(10, TimeUnit.MINUTES)
            .build();

    public void put(String key, Object value) {
        cache.put(key, value);
    }
}
```

## 6. Trade-offs (Ưu/Nhược điểm)
| Solution (Giải pháp) | Pros (Ưu điểm) | Cons (Nhược điểm) |
|---|---|---|
| WeakHashMap | Native Java API, no external dependencies. (API nguyên bản của Java, không có phụ thuộc bên ngoài.) | Behavior is non-deterministic and entirely dependent on GC cycles. (Hành vi không thể đoán trước và hoàn toàn phụ thuộc vào các chu kỳ GC.) |
| Caffeine Cache | Highly performant, explicit eviction policies, deterministic memory usage. (Hiệu suất cao, các chính sách trục xuất rõ ràng, sử dụng bộ nhớ có thể dự đoán.) | Requires adding an external dependency to the project. (Yêu cầu thêm một phụ thuộc bên ngoài vào dự án.) |
| Manual Cleanup (Dọn dẹp thủ công) | Full control over object lifecycle. (Kiểm soát hoàn toàn vòng đời đối tượng.) | Highly error-prone and adds boilerplate code. (Rất dễ gây lỗi và thêm mã rườm rà.) |

## 7. Best Practices (Thực hành chuẩn)
1. Never use unbounded collections (like `ArrayList` or `HashMap`) for caching purposes.
1. Không bao giờ sử dụng các collection không giới hạn (như `ArrayList` hoặc `HashMap`) cho mục đích lưu trữ bộ đệm.
2. Always remove `ThreadLocal` variables by calling `.remove()` in a `finally` block to prevent leaks in thread pools like Tomcat's executor.
2. Luôn xóa các biến `ThreadLocal` bằng cách gọi `.remove()` trong khối `finally` để ngăn chặn rò rỉ trong các thread pool như executor của Tomcat.
3. Monitor application heap usage using tools like Prometheus, Grafana, and JDK Flight Recorder (JFR).
3. Giám sát việc sử dụng heap của ứng dụng bằng các công cụ như Prometheus, Grafana và JDK Flight Recorder (JFR).
4. Analyze heap dumps using Eclipse Memory Analyzer (MAT) when investigating an OutOfMemoryError.
4. Phân tích các bản ghi heap (heap dumps) bằng Eclipse Memory Analyzer (MAT) khi điều tra lỗi OutOfMemoryError.
