# 19. ThreadLocal Memory Leak

## 1. Problem Context (Bối cảnh Vấn đề)
In Java enterprise applications, `ThreadLocal` is frequently used to store contextual information (like user sessions, transaction IDs, or security contexts) without explicitly passing it through method parameters. (Trong các ứng dụng doanh nghiệp Java, `ThreadLocal` thường xuyên được sử dụng để lưu trữ thông tin ngữ cảnh (như phiên người dùng, ID giao dịch, hoặc ngữ cảnh bảo mật) mà không cần truyền nó một cách tường minh qua các tham số phương thức.) 
However, when `ThreadLocal` is used in application servers (like Tomcat or WildFly) that utilize thread pools, it can lead to severe memory leaks. (Tuy nhiên, khi `ThreadLocal` được sử dụng trong các máy chủ ứng dụng (như Tomcat hoặc WildFly) có sử dụng nhóm luồng, nó có thể dẫn đến rò rỉ bộ nhớ nghiêm trọng.) 
This happens because application threads are reused across multiple requests, and if the `ThreadLocal` variables are not properly cleared, the objects remain referenced in the thread's memory space indefinitely. (Điều này xảy ra vì các luồng ứng dụng được tái sử dụng qua nhiều yêu cầu, và nếu các biến `ThreadLocal` không được dọn dẹp đúng cách, các đối tượng vẫn được tham chiếu trong không gian bộ nhớ của luồng vô thời hạn.)

## 2. Problematic Code/Config
The following code demonstrates a common anti-pattern where a `ThreadLocal` is used in a REST controller without being cleared. (Đoạn mã sau minh họa một anti-pattern phổ biến khi một `ThreadLocal` được sử dụng trong một REST controller mà không được dọn dẹp.)

```java
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RestController;

@RestController
public class UserContextController {

    // A ThreadLocal storing user details. (Một ThreadLocal lưu trữ chi tiết người dùng.)
    private static final ThreadLocal<byte[]> userContext = new ThreadLocal<>();

    @GetMapping("/process")
    public String processRequest() {
        // Simulating loading a large object (e.g., 10MB of user data). (Mô phỏng tải một đối tượng lớn (ví dụ: 10MB dữ liệu người dùng).)
        userContext.set(new byte[10 * 1024 * 1024]);
        
        // Processing logic here. (Logic xử lý ở đây.)
        
        // Missing userContext.remove() call! (Thiếu lời gọi userContext.remove()!)
        return "Processed";
    }
}
```

## 3. Root Cause Analysis
Every Java `Thread` maintains a `ThreadLocalMap` which holds the `ThreadLocal` variables as keys and their corresponding values. (Mỗi `Thread` trong Java duy trì một `ThreadLocalMap` chứa các biến `ThreadLocal` dưới dạng khóa và các giá trị tương ứng của chúng.)
The keys in this map are `WeakReference` objects, meaning they can be garbage collected if no other strong references exist. (Các khóa trong bản đồ này là các đối tượng `WeakReference`, nghĩa là chúng có thể bị bộ thu gom rác thu hồi nếu không có tham chiếu mạnh nào khác tồn tại.)
However, the values are held by strong references within the map's entry. (Tuy nhiên, các giá trị được giữ bởi các tham chiếu mạnh bên trong entry của bản đồ.)
In a thread pool environment, the thread itself is never destroyed, so the strong reference to the value persists even after the request completes. (Trong môi trường nhóm luồng, bản thân luồng không bao giờ bị hủy bỏ, do đó tham chiếu mạnh đến giá trị vẫn tồn tại ngay cả sau khi yêu cầu hoàn thành.)
Because the application does not explicitly call `remove()`, the large objects accumulate, eventually causing an `OutOfMemoryError` (OOM). (Vì ứng dụng không gọi hàm `remove()` một cách rõ ràng, các đối tượng lớn tích tụ lại, cuối cùng gây ra lỗi `OutOfMemoryError` (OOM).)
Additionally, in application servers, this can cause a `ClassLoader` leak upon redeployment, as the thread pool belongs to the container but the value object's class is loaded by the application's `ClassLoader`. (Hơn nữa, trong các máy chủ ứng dụng, điều này có thể gây ra rò rỉ `ClassLoader` khi triển khai lại, vì nhóm luồng thuộc về container nhưng lớp của đối tượng giá trị được tải bởi `ClassLoader` của ứng dụng.)

## 4. Proposed Solutions
1. **Explicit Cleanup in `finally` Block**: Ensure `ThreadLocal.remove()` is always executed at the end of the request lifecycle. (Dọn dẹp tường minh trong khối `finally`: Đảm bảo `ThreadLocal.remove()` luôn được thực thi vào cuối vòng đời của yêu cầu.)
2. **Use Servlet Filters or Interceptors**: Centralize the cleanup logic to avoid repetitive code and ensure it is executed globally. (Sử dụng Servlet Filter hoặc Interceptor: Tập trung hóa logic dọn dẹp để tránh mã lặp lại và đảm bảo nó được thực thi toàn cục.)
3. **Use Scoped Beans**: In frameworks like Spring, use `@RequestScope` instead of raw `ThreadLocal`. (Sử dụng Scoped Bean: Trong các framework như Spring, sử dụng `@RequestScope` thay vì `ThreadLocal` thô.)

## 5. Solution Implementation
The most robust enterprise solution is to use a `HandlerInterceptor` or a `Filter` to guarantee cleanup. (Giải pháp doanh nghiệp mạnh mẽ nhất là sử dụng một `HandlerInterceptor` hoặc một `Filter` để đảm bảo việc dọn dẹp.)

```java
import org.springframework.stereotype.Component;
import org.springframework.web.servlet.HandlerInterceptor;
import org.springframework.web.servlet.ModelAndView;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;

public class UserContextHolder {
    private static final ThreadLocal<byte[]> userContext = new ThreadLocal<>();

    public static void setContext(byte[] context) {
        userContext.set(context);
    }

    public static byte[] getContext() {
        return userContext.get();
    }

    public static void clear() {
        userContext.remove();
    }
}

@Component
public class ContextCleanupInterceptor implements HandlerInterceptor {
    
    @Override
    public void afterCompletion(HttpServletRequest request, HttpServletResponse response, Object handler, Exception ex) {
        // Guaranteed cleanup regardless of success or exception. (Đảm bảo dọn dẹp bất kể thành công hay có ngoại lệ.)
        UserContextHolder.clear();
    }
}

// Configuration to register the interceptor. (Cấu hình để đăng ký interceptor.)
import org.springframework.context.annotation.Configuration;
import org.springframework.web.servlet.config.annotation.InterceptorRegistry;
import org.springframework.web.servlet.config.annotation.WebMvcConfigurer;

@Configuration
public class WebConfig implements WebMvcConfigurer {

    private final ContextCleanupInterceptor contextCleanupInterceptor;

    public WebConfig(ContextCleanupInterceptor contextCleanupInterceptor) {
        this.contextCleanupInterceptor = contextCleanupInterceptor;
    }

    @Override
    public void addInterceptors(InterceptorRegistry registry) {
        registry.addInterceptor(contextCleanupInterceptor);
    }
}
```

## 6. Trade-offs (Ưu/Nhược điểm)

| Solution (Giải pháp) | Pros (Ưu điểm) | Cons (Nhược điểm) |
|---|---|---|
| Explicit `finally` block (Khối `finally` tường minh) | No framework dependency. (Không phụ thuộc framework.) | High risk of developer forgetting to add it. (Rủi ro cao việc lập trình viên quên thêm vào.) |
| Interceptors / Filters (Interceptor / Filter) | Centralized, failsafe cleanup. (Dọn dẹp tập trung, an toàn.) | Tied to the web request lifecycle. (Gắn liền với vòng đời yêu cầu web.) |
| `@RequestScope` bean (Bean `@RequestScope`) | Clean architecture, managed by Spring. (Kiến trúc sạch, được quản lý bởi Spring.) | Slight performance overhead compared to raw `ThreadLocal`. (Tốn kém hiệu năng một chút so với `ThreadLocal` thô.) |

## 7. Best Practices (Thực hành chuẩn)
- Always pair a `ThreadLocal.set()` with a `ThreadLocal.remove()` in a `finally` block. (Luôn luôn ghép cặp một `ThreadLocal.set()` với một `ThreadLocal.remove()` trong một khối `finally`.)
- Prefer high-level abstractions like Spring's `@RequestScope` or `SecurityContextHolder` over direct `ThreadLocal` manipulation. (Ưu tiên các trừu tượng cấp cao như `@RequestScope` hoặc `SecurityContextHolder` của Spring thay vì thao tác `ThreadLocal` trực tiếp.)
- If using asynchronous processing (`@Async`, `CompletableFuture`), ensure that the context is propagated and explicitly cleaned up in the child thread. (Nếu sử dụng xử lý bất đồng bộ (`@Async`, `CompletableFuture`), hãy đảm bảo rằng ngữ cảnh được truyền đi và dọn dẹp tường minh trong luồng con.)
- Monitor JVM memory and thread state using tools like VisualVM or JProfiler to detect memory leaks early. (Giám sát bộ nhớ JVM và trạng thái luồng bằng các công cụ như VisualVM hoặc JProfiler để phát hiện rò rỉ bộ nhớ sớm.)
