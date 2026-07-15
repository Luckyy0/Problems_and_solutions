# 04. Bean Scope Misuse (Sử dụng sai phạm vi Bean)

## 1. Problem Context (Bối cảnh Vấn đề)
Trong hệ thống Spring Boot, các Spring bean theo mặc định có phạm vi là `Singleton`. Vấn đề thường xuyên xảy ra khi các lập trình viên tiêm (inject) một bean có phạm vi ngắn hạn hơn (như `Prototype`, `Request`, hoặc `Session`) vào trong một bean có phạm vi dài hạn hơn (`Singleton`). Một vấn đề phổ biến khác là lưu trữ trạng thái (state) có thể thay đổi (mutable state) bên trong một bean `Singleton`, dẫn đến lỗi sai lệch dữ liệu khi có nhiều thread (luồng) cùng truy cập.

## 2. Problematic Code/Config
Đoạn mã dưới đây minh họa việc tiêm một `Prototype` bean vào một `Singleton` bean và việc duy trì trạng thái trong `Singleton`:

```java
@Component
@Scope("prototype")
public class UserContext {
    private String username;
    
    public void setUsername(String username) {
        this.username = username;
    }
    
    public String getUsername() {
        return username;
    }
}

@Service
public class OrderService {
    // LỖI 1: Tiêm Prototype vào Singleton.
    // userContext này sẽ chỉ được khởi tạo MỘT LẦN duy nhất khi OrderService được tạo.
    @Autowired
    private UserContext userContext;
    
    // LỖI 2: Stateful Singleton.
    // Biến này được chia sẻ giữa tất cả các thread gọi đến processOrder.
    private int orderCount = 0;

    public void processOrder(String currentUser, String orderId) {
        userContext.setUsername(currentUser);
        orderCount++;
        
        // Mô phỏng quá trình xử lý I/O tốn thời gian
        simulateDelay();
        
        System.out.println("Processing order " + orderId + " for " + userContext.getUsername() + ", count: " + orderCount);
    }
    
    private void simulateDelay() {
        try {
            Thread.sleep(100);
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
        }
    }
}
```

## 3. Root Cause Analysis
1. **Singleton Dependency Injection**: Spring Boot container khởi tạo `OrderService` (Singleton bean) một lần duy nhất lúc khởi động (application startup). Khi khởi tạo, nó phân giải (resolve) các dependencies. `UserContext` được yêu cầu là `prototype`, nên Spring tạo một instance của `UserContext` và tiêm vào `OrderService`. Từ thời điểm này, `OrderService` giữ tham chiếu đến instance đó và không bao giờ yêu cầu Spring tạo một `UserContext` mới. Do đó, tất cả các request đến `OrderService` đều dùng chung một instance `UserContext`.
2. **Race Condition trong Stateful Singleton**: Spring Boot Tomcat sử dụng một Thread Pool để xử lý các request HTTP (mỗi request là một luồng riêng biệt). Nếu hai request đến cùng lúc, thread A có thể thiết lập `userContext.setUsername("Alice")` và ngay sau đó thread B thiết lập `userContext.setUsername("Bob")`. Khi thread A tiếp tục xử lý, giá trị `username` đã bị ghi đè thành `"Bob"`. Tương tự, thao tác `orderCount++` không an toàn đối với các luồng (thread-safe), dẫn đến mất dữ liệu (lost update).

## 4. Proposed Solutions
1. **Sử dụng `ObjectProvider` hoặc `@Lookup` (Cho Lỗi 1)**: Thay vì tiêm trực tiếp prototype bean, hãy tiêm một Provider để luôn lấy ra instance mới nhất từ ApplicationContext. Hoặc sử dụng phương thức được đánh dấu `@Lookup`.
2. **Sử dụng Scoped Proxy (Cho Lỗi 1)**: Cấu hình bean prototype thành `proxyMode = ScopedProxyMode.TARGET_CLASS`.
3. **Stateless Singleton và ThreadLocal (Cho Lỗi 2)**: Chuyển các bean `Singleton` về trạng thái không trạng thái (stateless). Nếu bắt buộc phải lưu trữ context của người dùng cho từng request, hãy sử dụng `ThreadLocal` hoặc tiêm bean ở phạm vi `Request`.

## 5. Solution Implementation
Dưới đây là mã đã được sửa theo chuẩn Enterprise:

```java
// Giải pháp 1: Sử dụng proxyMode để đảm bảo mỗi lần gọi đến bean này sẽ là một instance mới
// (hoặc trỏ tới đúng request scope context). 
// Ở đây dùng Request Scope phổ biến hơn cho User Context.
@Component
@Scope(value = WebApplicationContext.SCOPE_REQUEST, proxyMode = ScopedProxyMode.TARGET_CLASS)
public class UserContext {
    private String username;
    
    public void setUsername(String username) {
        this.username = username;
    }
    
    public String getUsername() {
        return username;
    }
}

@Service
public class OrderService {
    // Spring sẽ tiêm một CGLIB proxy của UserContext. 
    // Mỗi khi gọi phương thức trên userContext, proxy sẽ truy xuất instance thật tương ứng với luồng/request hiện tại.
    private final UserContext userContext;
    
    // Sử dụng Thread-safe types (như AtomicInteger) hoặc bỏ hẳn state nếu không cần thiết.
    private final AtomicInteger orderCount = new AtomicInteger(0);

    // Constructor Injection là Best Practice
    public OrderService(UserContext userContext) {
        this.userContext = userContext;
    }

    public void processOrder(String currentUser, String orderId) {
        // userContext hiện tại an toàn để sử dụng vì đang dùng Scoped Proxy
        userContext.setUsername(currentUser);
        int currentCount = orderCount.incrementAndGet();
        
        simulateDelay();
        
        System.out.println("Processing order " + orderId + " for " + userContext.getUsername() + ", count: " + currentCount);
    }
    
    private void simulateDelay() {
        try {
            Thread.sleep(100);
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
        }
    }
}
```

*Một giải pháp thay thế với `@Lookup` (nếu bắt buộc dùng prototype):*
```java
@Service
public abstract class OrderServiceLookup {
    
    // Spring sẽ override phương thức này thông qua CGLIB proxy để trả về instance mới.
    @Lookup
    protected abstract UserContext getPrototypeUserContext();
    
    public void processOrder(String currentUser, String orderId) {
        UserContext context = getPrototypeUserContext();
        context.setUsername(currentUser);
        // ...
    }
}
```

## 6. Trade-offs (Ưu/Nhược điểm)

| Giải pháp | Ưu điểm | Nhược điểm | Use Case |
|-----------|---------|------------|----------|
| **Scoped Proxy (`proxyMode`)** | Dễ dàng cấu hình, code gọn gàng, tự động phân giải bean đúng phạm vi. | Giảm nhẹ hiệu suất do overhead của lớp proxy CGLIB trên mỗi lần gọi hàm. | Thường được dùng cho `Request` hoặc `Session` scoped beans như thông tin user/cart. |
| **`ObjectProvider<T>`** | Rõ ràng về mặt ngữ nghĩa (explicit lazy resolution), không yêu cầu CGLIB proxy. | Phải gọi `.getObject()` ở mọi nơi, làm thay đổi cấu trúc code hiện hành. | Khi cần lấy bean có điều kiện (optional) hoặc khởi tạo lười (lazy init) an toàn. |
| **`@Lookup` Method Injection** | Không phụ thuộc vào class API của Spring (`ObjectProvider`), chuẩn dependency inversion. | Class phải được đánh dấu abstract (hoặc method abstract), khó viết Unit Test (cần mock method abstract). | Tiêm `Prototype` vào `Singleton` một cách chặt chẽ. |

## 7. Best Practices (Thực hành chuẩn)
1. **Luôn giữ Singleton Stateless**: Không lưu trữ các biến trạng thái như `List`, `Map`, chuỗi kết nối bị thay đổi, hay biến đếm không đồng bộ (non-thread-safe) trong các `@Service`, `@Component`, `@Controller`.
2. **Ưu tiên Constructor Injection**: Giúp phát hiện sớm circular dependency (vòng lặp phụ thuộc) và đảm bảo tính bất biến (immutability) bằng từ khóa `final`.
3. **Cẩn thận với `@Scope("prototype")`**: Việc lạm dụng Prototype có thể tạo ra vô số objects gây áp lực lên Garbage Collector. Chỉ dùng khi thực sự cần instance riêng biệt và tránh tiêm thẳng vào Singleton.
4. **Sử dụng `ThreadLocal` hợp lý**: Đối với user context, thay vì cấu hình bean quá phức tạp, có thể dùng `Filter`/`Interceptor` để ghi thông tin vào `ThreadLocal` lúc bắt đầu request và xóa (clean up) trong khối `finally` ở cuối request. Điều này giúp tối ưu hiệu năng hơn so với Scoped Proxy.
