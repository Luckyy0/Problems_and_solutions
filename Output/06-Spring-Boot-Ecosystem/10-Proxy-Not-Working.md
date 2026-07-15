# Chapter 10: Proxy Not Working (Lỗi Proxy Không Hoạt Động)

## 1. Problem Context (Bối cảnh Vấn đề)
In the Spring Boot ecosystem, developers frequently encounter issues where annotations like `@Transactional`, `@Async`, or `@Cacheable` fail to work as expected.
(Trong hệ sinh thái Spring Boot, các nhà phát triển thường xuyên gặp phải vấn đề khi các chú thích (annotations) như `@Transactional`, `@Async`, hoặc `@Cacheable` không hoạt động như mong đợi.)
This usually happens when a method annotated with one of these is called from another method within the same class.
(Điều này thường xảy ra khi một phương thức được đánh dấu bằng một trong những chú thích này được gọi từ một phương thức khác bên trong cùng một lớp.)
Since Spring uses proxy-based Aspect-Oriented Programming (AOP), self-invocation bypasses the proxy, rendering the annotations ineffective.
(Vì Spring sử dụng Lập trình Hướng khía cạnh (AOP) dựa trên proxy, việc tự gọi (self-invocation) sẽ bỏ qua proxy, làm cho các chú thích trở nên vô hiệu.)

## 2. Problematic Code/Config (Mã nguồn/Cấu hình lỗi)
Consider the following service class where a non-transactional method calls a transactional method directly.
(Hãy xem xét lớp dịch vụ sau đây, trong đó một phương thức không có giao dịch gọi trực tiếp một phương thức có giao dịch.)

```java
@Service
public class OrderService {

    // A method without @Transactional
    // (Một phương thức không có @Transactional)
    public void processOrder(Order order) {
        // Some preprocessing logic
        // (Một số logic tiền xử lý)
        System.out.println("Processing order...");
        
        // Calling a transactional method from within the same class
        // (Gọi một phương thức có giao dịch từ bên trong cùng một lớp)
        saveOrder(order); 
    }

    @Transactional
    public void saveOrder(Order order) {
        // Database operations that require a transaction
        // (Các thao tác cơ sở dữ liệu yêu cầu một giao dịch)
        orderRepository.save(order);
        paymentRepository.process(order.getPayment());
    }
}
```

When an external client calls `processOrder()`, the `@Transactional` annotation on `saveOrder()` is ignored, and if an exception occurs, the database changes will not roll back.
(Khi một client bên ngoài gọi `processOrder()`, chú thích `@Transactional` trên `saveOrder()` sẽ bị bỏ qua, và nếu có lỗi xảy ra, các thay đổi trong cơ sở dữ liệu sẽ không được hoàn tác.)

## 3. Root Cause Analysis (Phân tích Nguyên nhân Cốt lõi)
Spring Framework implements AOP by generating proxies around the beans managed by the Spring container.
(Spring Framework triển khai AOP bằng cách tạo ra các proxy bao quanh các bean được quản lý bởi Spring container.)
When a bean is injected into another class, Spring provides the proxy object instead of the actual bean instance.
(Khi một bean được tiêm vào một lớp khác, Spring cung cấp đối tượng proxy thay vì thể hiện thực sự của bean.)
The proxy intercepts the method calls to apply behaviors like transaction management before delegating the call to the actual object.
(Proxy chặn các lời gọi phương thức để áp dụng các hành vi như quản lý giao dịch trước khi chuyển tiếp lời gọi đến đối tượng thực tế.)
However, when a method calls another method within the same object (`this.saveOrder()`), the call happens on the target object itself, completely bypassing the Spring proxy.
(Tuy nhiên, khi một phương thức gọi một phương thức khác bên trong cùng một đối tượng (`this.saveOrder()`), lời gọi diễn ra trên chính đối tượng đích, hoàn toàn bỏ qua Spring proxy.)
As a result, the AOP interceptor never triggers, and the transactional context is not established.
(Kết quả là, bộ chặn AOP không bao giờ được kích hoạt, và ngữ cảnh giao dịch không được thiết lập.)

## 4. Proposed Solutions (Giải pháp Đề xuất)
There are several ways to resolve this self-invocation proxy bypass issue.
(Có một vài cách để giải quyết vấn đề bỏ qua proxy khi tự gọi này.)
1. **Self-Injection**: Inject the proxy of the same class into itself. 
(Tiêm chính nó: Tiêm proxy của cùng một lớp vào chính nó.)
2. **Refactoring into separate classes**: Move the transactional method to a different service class. 
(Tái cấu trúc thành các lớp riêng biệt: Chuyển phương thức có giao dịch sang một lớp dịch vụ khác.)
3. **Using AspectJ Weaving**: Switch from proxy-based AOP to compile-time or load-time weaving with AspectJ. 
(Sử dụng AspectJ Weaving: Chuyển từ AOP dựa trên proxy sang dệt (weaving) lúc biên dịch hoặc lúc tải với AspectJ.)
4. **Using ApplicationContext or AopContext**: Programmatically fetch the proxy from the context. 
(Sử dụng ApplicationContext hoặc AopContext: Lấy proxy từ ngữ cảnh bằng mã lệnh.)

## 5. Solution Implementation (Triển khai Giải pháp)
The most robust and enterprise-friendly approach is refactoring into separate classes.
(Cách tiếp cận mạnh mẽ và phù hợp với doanh nghiệp nhất là tái cấu trúc thành các lớp riêng biệt.)
However, if that is not feasible, self-injection is the simplest fix in modern Spring Boot applications.
(Tuy nhiên, nếu điều đó không khả thi, việc tự tiêm là cách sửa lỗi đơn giản nhất trong các ứng dụng Spring Boot hiện đại.)

### Solution A: Refactoring (Recommended)
(Giải pháp A: Tái cấu trúc (Được khuyến nghị))

```java
@Service
public class OrderProcessor {

    private final OrderDatabaseService orderDatabaseService;

    public OrderProcessor(OrderDatabaseService orderDatabaseService) {
        this.orderDatabaseService = orderDatabaseService;
    }

    public void processOrder(Order order) {
        System.out.println("Processing order...");
        // Calling via proxy
        // (Gọi thông qua proxy)
        orderDatabaseService.saveOrder(order); 
    }
}

@Service
public class OrderDatabaseService {

    @Transactional
    public void saveOrder(Order order) {
        orderRepository.save(order);
        paymentRepository.process(order.getPayment());
    }
}
```

### Solution B: Self-Injection
(Giải pháp B: Tự tiêm)

```java
@Service
public class OrderService {

    private OrderService self;

    @Autowired
    public void setSelf(@Lazy OrderService self) {
        this.self = self;
    }

    public void processOrder(Order order) {
        System.out.println("Processing order...");
        // Calling through the injected proxy
        // (Gọi thông qua proxy đã được tiêm)
        self.saveOrder(order); 
    }

    @Transactional
    public void saveOrder(Order order) {
        orderRepository.save(order);
        paymentRepository.process(order.getPayment());
    }
}
```
*Note: Using `@Lazy` is required to prevent circular dependency errors during bean initialization.*
*(Lưu ý: Việc sử dụng `@Lazy` là bắt buộc để ngăn chặn lỗi phụ thuộc vòng trong quá trình khởi tạo bean.)*

## 6. Trade-offs (Ưu/Nhược điểm)

| Solution (Giải pháp) | Pros (Ưu điểm) | Cons (Nhược điểm) |
| --- | --- | --- |
| Refactoring (Tái cấu trúc) | Clean architecture, adheres to Single Responsibility Principle. (Kiến trúc sạch, tuân thủ Nguyên tắc Đơn trách nhiệm.) | Requires modifying existing code structure. (Yêu cầu sửa đổi cấu trúc mã hiện tại.) |
| Self-Injection (Tự tiêm) | Easy to implement without creating new classes. (Dễ triển khai mà không cần tạo lớp mới.) | Introduces circular dependencies, feels like a hack. (Tạo ra các phụ thuộc vòng, có cảm giác như một thủ thuật chắp vá.) |
| AspectJ Weaving (Dệt AspectJ) | Solves the problem fundamentally at the bytecode level. (Giải quyết vấn đề một cách căn bản ở mức mã byte.) | Complex setup, requires modifying build pipeline. (Cài đặt phức tạp, yêu cầu sửa đổi quy trình biên dịch.) |
| AopContext.currentProxy() | No additional fields or classes required. (Không yêu cầu thêm các trường hoặc lớp.) | Requires `@EnableAspectJAutoProxy(exposeProxy = true)` and ties logic to Spring API. (Yêu cầu `@EnableAspectJAutoProxy(exposeProxy = true)` và gắn chặt logic vào API của Spring.) |

## 7. Best Practices (Thực hành chuẩn)
- Always favor refactoring over workarounds like self-injection.
  (Luôn ưu tiên tái cấu trúc thay vì các cách giải quyết tạm thời như tự tiêm.)
- Group database-modifying logic in dedicated, cohesive transaction services.
  (Nhóm các logic sửa đổi cơ sở dữ liệu vào các dịch vụ giao dịch chuyên dụng và gắn kết.)
- Remember that proxy issues apply to all Spring AOP annotations, including `@Async`, `@Cacheable`, and `@Retryable`.
  (Hãy nhớ rằng vấn đề về proxy áp dụng cho tất cả các chú thích AOP của Spring, bao gồm `@Async`, `@Cacheable`, và `@Retryable`.)
- Write integration tests to explicitly verify that transactions roll back correctly on failure.
  (Viết các bài kiểm thử tích hợp để xác minh rõ ràng rằng các giao dịch được hoàn tác chính xác khi có lỗi.)
