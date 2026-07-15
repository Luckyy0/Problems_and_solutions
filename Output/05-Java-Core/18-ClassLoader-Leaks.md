# 18. ClassLoader Leaks

## 1. Problem Context (Bối cảnh Vấn đề)
ClassLoader leaks occur in Java applications when a classloader cannot be garbage collected because references to its loaded classes or the classloader itself remain in the application. (Rò rỉ ClassLoader xảy ra trong các ứng dụng Java khi một classloader không thể bị thu gom rác do các tham chiếu đến các lớp mà nó tải hoặc chính classloader đó vẫn tồn tại trong ứng dụng.)
This is especially common in application servers like Tomcat or when reloading plugins, leading to `java.lang.OutOfMemoryError: Metaspace` or `PermGen`. (Điều này đặc biệt phổ biến trong các máy chủ ứng dụng như Tomcat hoặc khi tải lại các plugin, dẫn đến lỗi `java.lang.OutOfMemoryError: Metaspace` hoặc `PermGen`.)
Each redeployment creates a new classloader, but the old ones are kept alive by strong references from long-lived threads or system classes. (Mỗi lần triển khai lại sẽ tạo ra một classloader mới, nhưng các classloader cũ vẫn được giữ bằng các tham chiếu mạnh từ các luồng tồn tại lâu hoặc các lớp hệ thống.)

## 2. Problematic Code/Config
A common source of leaks is using `ThreadLocal` variables in a web application without clearing them upon application shutdown. (Một nguồn rò rỉ phổ biến là sử dụng các biến `ThreadLocal` trong một ứng dụng web mà không dọn dẹp chúng khi tắt ứng dụng.)

```java
public class LeakyContext {
    // A ThreadLocal holding an object loaded by the application classloader
    // Một ThreadLocal chứa một đối tượng được tải bởi classloader của ứng dụng
    private static final ThreadLocal<SessionInfo> sessionContext = new ThreadLocal<>();

    public static void setSession(SessionInfo info) {
        sessionContext.set(info);
    }
    
    public static SessionInfo getSession() {
        return sessionContext.get();
    }
}

class SessionInfo {
    // Contains large data or just keeps the class definition in memory
    // Chứa dữ liệu lớn hoặc chỉ giữ định nghĩa lớp trong bộ nhớ
    private byte[] data = new byte[1024 * 1024]; 
}
```

## 3. Root Cause Analysis
ThreadLocal values are stored inside the `Thread` object's internal map. (Giá trị của ThreadLocal được lưu trữ bên trong map nội bộ của đối tượng `Thread`.)
In a servlet container, the worker threads (e.g., Tomcat's thread pool) are long-lived and belong to the container, not the web application. (Trong một servlet container, các luồng làm việc (ví dụ: thread pool của Tomcat) tồn tại lâu và thuộc về container, chứ không phải ứng dụng web.)
When the web application is undeployed, the Thread instances continue to live and maintain strong references to the `SessionInfo` objects. (Khi ứng dụng web bị gỡ cài đặt, các thể hiện Thread vẫn tiếp tục sống và duy trì các tham chiếu mạnh đến các đối tượng `SessionInfo`.)
Because `SessionInfo` was loaded by the web application's classloader, the classloader itself cannot be garbage collected. (Bởi vì `SessionInfo` được tải bởi classloader của ứng dụng web, nên bản thân classloader đó không thể bị thu gom rác.)
This causes the metadata of all classes loaded by this classloader to remain in Metaspace, eventually exhausting memory across multiple hot-redeployments. (Điều này khiến siêu dữ liệu của tất cả các lớp do classloader này tải vẫn còn trong Metaspace, cuối cùng làm cạn kiệt bộ nhớ qua nhiều lần triển khai lại nóng.)

## 4. Proposed Solutions
1. **Clear ThreadLocal Variables**: Explicitly call `ThreadLocal.remove()` using a Servlet `Filter` or `ServletContextListener`. (Dọn dẹp các biến ThreadLocal: Gọi rõ ràng `ThreadLocal.remove()` bằng cách sử dụng `Filter` hoặc `ServletContextListener` của Servlet.)
2. **Proper Lifecycle Management of Threads**: Stop all custom threads created by the application during undeployment. (Quản lý Vòng đời Luồng Hợp lý: Dừng tất cả các luồng tùy chỉnh do ứng dụng tạo ra trong quá trình gỡ cài đặt.)
3. **Avoid Storing Application Classes in Container Contexts**: Do not register application-level objects in system-level registries (e.g., `java.sql.DriverManager` or JMX) without deregistering them. (Tránh Lưu trữ Các Lớp Ứng dụng trong Ngữ cảnh Container: Không đăng ký các đối tượng cấp ứng dụng trong các sổ đăng ký cấp hệ thống (ví dụ: `java.sql.DriverManager` hoặc JMX) mà không hủy đăng ký chúng.)

## 5. Solution Implementation
Implement a `Filter` to clean up the `ThreadLocal` safely after every request. (Triển khai một `Filter` để dọn dẹp an toàn `ThreadLocal` sau mỗi yêu cầu.)
And implement a `ServletContextListener` for global resource cleanup. (Và triển khai một `ServletContextListener` để dọn dẹp tài nguyên toàn cục.)

```java
import javax.servlet.*;
import javax.servlet.annotation.WebFilter;
import java.io.IOException;

@WebFilter("/*")
public class ThreadLocalCleanupFilter implements Filter {

    @Override
    public void doFilter(ServletRequest request, ServletResponse response, FilterChain chain) 
            throws IOException, ServletException {
        try {
            chain.doFilter(request, response);
        } finally {
            // Clean up to prevent ClassLoader leaks
            // Dọn dẹp để ngăn rò rỉ ClassLoader
            LeakyContext.clear();
        }
    }
}

public class LeakyContext {
    private static final ThreadLocal<SessionInfo> sessionContext = new ThreadLocal<>();

    public static void setSession(SessionInfo info) {
        sessionContext.set(info);
    }
    
    public static SessionInfo getSession() {
        return sessionContext.get();
    }

    public static void clear() {
        // Removes the value from the current thread's map
        // Xóa giá trị khỏi map của luồng hiện tại
        sessionContext.remove();
    }
}
```

## 6. Trade-offs (Ưu/Nhược điểm)

| Solution (Giải pháp) | Pros (Ưu điểm) | Cons (Nhược điểm) |
| --- | --- | --- |
| `ThreadLocal.remove()` in Filter (Xóa trong Filter) | Highly effective and prevents long-lived thread contamination. (Hiệu quả cao và ngăn ngừa sự ô nhiễm của luồng tồn tại lâu.) | Requires strict developer discipline to apply across all ThreadLocals. (Yêu cầu kỷ luật nghiêm ngặt của nhà phát triển để áp dụng trên tất cả các ThreadLocal.) |
| Unregistering JDBC drivers (Hủy đăng ký driver JDBC) | Frees memory locked by static DriverManager lists. (Giải phóng bộ nhớ bị khóa bởi danh sách tĩnh của DriverManager.) | Additional boilerplate code in `ServletContextListener`. (Thêm code mẫu tẻ nhạt trong `ServletContextListener`.) |
| Disable hot-redeployment (Tắt triển khai lại nóng) | Completely eliminates classloader leaks. (Loại bỏ hoàn toàn rò rỉ classloader.) | Increases operational overhead and downtime during deployments. (Tăng chi phí vận hành và thời gian ngừng hoạt động trong quá trình triển khai.) |

## 7. Best Practices (Thực hành chuẩn)
Always clear `ThreadLocal` instances in a `finally` block or via container filters. (Luôn dọn dẹp các thể hiện `ThreadLocal` trong khối `finally` hoặc thông qua các bộ lọc container.)
Use tools like Eclipse Memory Analyzer (MAT) or `jmap` to inspect the heap and Metaspace for uncollected ClassLoaders. (Sử dụng các công cụ như Eclipse Memory Analyzer (MAT) hoặc `jmap` để kiểm tra heap và Metaspace xem có các ClassLoader chưa được thu gom không.)
For modern microservices architectures (e.g., Spring Boot with embedded containers), hot-redeployment is rare, mitigating this issue. (Đối với các kiến trúc microservices hiện đại (ví dụ: Spring Boot với container nhúng), việc triển khai lại nóng rất hiếm, làm giảm thiểu vấn đề này.)
However, always ensure proper resource de-allocation to maintain memory hygiene. (Tuy nhiên, luôn đảm bảo phân bổ lại tài nguyên hợp lý để duy trì sự sạch sẽ của bộ nhớ.)
