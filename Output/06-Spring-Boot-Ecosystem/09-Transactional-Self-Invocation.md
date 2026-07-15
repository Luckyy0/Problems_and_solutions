# 09. Vấn đề Tự gọi hàm trong Spring Transaction (Transactional Self-Invocation)

## 1. Bối cảnh Vấn đề (Problem Context)
Trong quá trình phát triển ứng dụng Spring Boot, annotation `@Transactional` được sử dụng rộng rãi để quản lý các giao dịch cơ sở dữ liệu (database transactions). Một kịch bản phổ biến là khi một method không có transaction gọi một method khác có transaction bên trong cùng một class, nhằm mục đích giới hạn phạm vi transaction. Tuy nhiên, lập trình viên thường nhận thấy rằng transaction không hề được khởi tạo, dẫn đến dữ liệu không được rollback khi có lỗi xảy ra. Vấn đề này thường gặp ở các hệ thống xử lý nghiệp vụ phức tạp, nơi các logic được gom nhóm trong cùng một service class.

## 2. Đoạn Code Gây Lỗi (Problematic Code/Config)
Dưới đây là một ví dụ điển hình gây ra lỗi tự gọi hàm:

```java
@Service
public class OrderService {

    @Autowired
    private OrderRepository orderRepository;

    public void processOrder(OrderRequest request) {
        // Một số logic không cần transaction (ví dụ: validate request, gọi API ngoài)
        validateRequest(request);
        
        // Gọi hàm có @Transactional trong cùng class
        saveOrderData(request);
    }

    @Transactional
    public void saveOrderData(OrderRequest request) {
        Order order = new Order(request);
        orderRepository.save(order);
        
        // Nếu có Exception xảy ra ở đây, transaction SẼ KHÔNG được rollback
        if (request.isFraud()) {
            throw new RuntimeException("Phát hiện gian lận!");
        }
    }
}
```

## 3. Phân Tích Nguyên Nhân Gốc Rễ (Root Cause Analysis)
Nguyên nhân gốc rễ (Root Cause) nằm ở cơ chế hoạt động của Spring AOP (Aspect-Oriented Programming).
Spring quản lý `@Transactional` thông qua các Proxy object. Khi một class (ví dụ `OrderService`) được khởi tạo trong Spring Context, Spring sẽ bọc nó lại bằng một Proxy. 
- Khi một class bên ngoài gọi hàm `saveOrderData`, lời gọi sẽ đi qua Proxy. Proxy sẽ chặn (intercept) lời gọi, bắt đầu một transaction, gọi hàm thực tế, và cuối cùng commit hoặc rollback transaction.
- Tuy nhiên, khi hàm `processOrder` (gọi từ bên ngoài) đang thực thi, nó đang chạy trên object thực tế (target object), không phải Proxy. Từ bên trong `processOrder`, khi gọi `saveOrderData()`, đây là một lời gọi phương thức nội bộ bằng từ khóa ngầm định `this.saveOrderData()`.
- Lời gọi nội bộ này hoàn toàn **bỏ qua Proxy**. Do đó, interceptor của Spring Transaction không được kích hoạt, không có transaction nào được tạo ra, và mọi cấu hình trên `@Transactional` của `saveOrderData` bị vô hiệu hóa.

## 4. Danh Sách Giải Pháp Khắc Phục (Proposed Solutions)
Để giải quyết vấn đề này, có các giải pháp sau:
1. **Refactoring - Tách Class (Tách Service)**: Di chuyển phương thức `@Transactional` sang một class khác (ví dụ: `OrderTransactionService`).
2. **Sử dụng Tự Tiêm (Self-Injection)**: Tự tiêm (Autowire) chính class đó vào trong chính nó để gọi qua Proxy.
3. **Sử dụng `AopContext.currentProxy()`**: Lấy proxy hiện tại từ AOP Context để gọi hàm.
4. **Chuyển sang AspectJ Weaving thay vì Spring AOP Proxy**: Sử dụng AspectJ để weave code tại thời điểm compile (Compile-time weaving) hoặc load (Load-time weaving).

## 5. Cài Đặt Giải Pháp (Solution Implementation)
Giải pháp tốt nhất và theo chuẩn kiến trúc (Clean Code) là **Refactoring - Tách Class**. Tuy nhiên, nếu bắt buộc phải giữ chung class, **Self-Injection** là cách phổ biến trong Spring Boot. Dưới đây là code minh họa cho cả hai.

**Cách 1: Tách Class (Khuyến nghị)**
```java
@Service
@RequiredArgsConstructor
public class OrderProcessService {
    
    private final OrderTransactionService orderTransactionService;

    public void processOrder(OrderRequest request) {
        validateRequest(request);
        // Gọi thông qua bean của class khác, lời gọi sẽ qua Proxy
        orderTransactionService.saveOrderData(request);
    }
}

@Service
@RequiredArgsConstructor
public class OrderTransactionService {
    
    private final OrderRepository orderRepository;

    @Transactional
    public void saveOrderData(OrderRequest request) {
        Order order = new Order(request);
        orderRepository.save(order);
        if (request.isFraud()) throw new RuntimeException("Fraud!");
    }
}
```

**Cách 2: Tự Tiêm (Self-Injection) bằng @Lazy**
```java
@Service
public class OrderService {

    private final OrderRepository orderRepository;
    private final OrderService selfProxy;

    // Sử dụng @Lazy để tránh lỗi Circular Dependency
    @Autowired
    public OrderService(OrderRepository orderRepository, @Lazy OrderService selfProxy) {
        this.orderRepository = orderRepository;
        this.selfProxy = selfProxy;
    }

    public void processOrder(OrderRequest request) {
        validateRequest(request);
        // Gọi thông qua Proxy
        selfProxy.saveOrderData(request);
    }

    @Transactional
    public void saveOrderData(OrderRequest request) {
        Order order = new Order(request);
        orderRepository.save(order);
        if (request.isFraud()) throw new RuntimeException("Fraud!");
    }
}
```

## 6. Đánh Giá Ưu/Nhược Điểm (Trade-offs)

| Giải Pháp | Ưu Điểm (Pros) | Nhược Điểm (Cons) |
| --- | --- | --- |
| **Refactoring (Tách Class)** | Tuân thủ Single Responsibility Principle. Cấu trúc rõ ràng, dễ test. | Tăng số lượng class trong hệ thống. |
| **Self-Injection (@Lazy)** | Nhanh chóng, giữ code ở chung một nơi. | Dễ gây rối code, có thể gặp lỗi Circular Dependency ở các version Spring cũ. Khó viết Unit Test hơn. |
| **AopContext.currentProxy()** | Không cần inject thêm bean, cấu hình đơn giản (`@EnableAspectJAutoProxy(exposeProxy = true)`). | Xâm lấn framework vào logic nghiệp vụ. Throw exception nếu gọi ngoài ngữ cảnh Spring. |
| **AspectJ Weaving** | Giải quyết triệt để mọi loại lời gọi nội bộ. Hiệu năng cao hơn Proxy do không có overhead lúc runtime. | Phức tạp trong cấu hình build (Maven/Gradle) và quá trình khởi động. Khó debug. |

## 7. Thực Hành Chuẩn (Best Practices)
- **Luôn ưu tiên thiết kế hướng Component (Component-Oriented Design):** Thay vì viết các "God Class" chứa mọi logic, hãy tách bạch các luồng xử lý Transaction ra các class độc lập chuyên biệt (như `XXXTransactionService` hoặc `XXXCommandService`). Điều này giúp tuân thủ chặt chẽ các nguyên lý SOLID.
- **Sử dụng cảnh báo từ IDE:** Các IDE như IntelliJ IDEA Ultimate có khả năng phân tích Spring Context và sẽ tự động highlight vàng cảnh báo nếu bạn gọi một method `@Transactional` nội bộ. Tuyệt đối không bỏ qua các cảnh báo này.
- **Viết Integration Test (Kiểm thử Tích hợp):** Transaction boundaries không thể kiểm tra chính xác bằng Unit Test với mock (như Mockito). Bắt buộc phải có Integration Test (sử dụng `@SpringBootTest` kết hợp với Testcontainers hoặc H2) để xác minh dữ liệu thực sự đã được rollback khi có Exception.
