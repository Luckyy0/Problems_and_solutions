# 01. Circular Dependencies

## 1. Problem Context (Bối cảnh Vấn đề)
Trong các ứng dụng Spring Boot lớn, khi hệ thống phát triển với nhiều module, nghiệp vụ trở nên phức tạp, rất dễ dẫn đến tình trạng hai hoặc nhiều bean phụ thuộc lẫn nhau một cách trực tiếp hoặc gián tiếp. Ví dụ: `ServiceA` cần `ServiceB` để hoàn thành một tác vụ, trong khi `ServiceB` lại cần gọi ngược lại `ServiceA`.
Khi Spring context khởi tạo, nó cố gắng giải quyết các phụ thuộc (dependencies). Nếu phát hiện một vòng lặp phụ thuộc (circular dependency), Spring sẽ thất bại trong việc khởi tạo ứng dụng và ném ra ngoại lệ `BeanCurrentlyInCreationException`. 

## 2. Problematic Code/Config
Đoạn code dưới đây minh họa một phụ thuộc vòng thông qua constructor injection (cách tiêm phụ thuộc được khuyến nghị trong Spring).

```java
import org.springframework.stereotype.Service;

@Service
public class OrderService {
    private final PaymentService paymentService;

    public OrderService(PaymentService paymentService) {
        this.paymentService = paymentService;
    }

    public void createOrder() {
        // Logic tạo đơn hàng
        paymentService.processPayment();
    }
}

@Service
public class PaymentService {
    private final OrderService orderService;

    public PaymentService(OrderService orderService) {
        this.orderService = orderService;
    }

    public void processPayment() {
        // Logic xử lý thanh toán
        // Cần gọi lại OrderService để cập nhật trạng thái
        orderService.updateOrderStatus();
    }
}
```

Khi chạy ứng dụng Spring Boot (từ phiên bản 2.6 trở lên), lỗi sau sẽ xuất hiện:
```
***************************
APPLICATION FAILED TO START
***************************
Description:
The dependencies of some of the beans in the application context form a cycle:
┌─────┐
|  orderService defined in file [...]
↑     ↓
|  paymentService defined in file [...]
└─────┘
```

## 3. Root Cause Analysis
- **Khởi tạo Bean (Bean Instantiation)**: Khi Spring IoC container tạo một bean bằng Constructor Injection, nó phải phân giải (resolve) toàn bộ các đối số (arguments) của constructor trước khi có thể khởi tạo instance.
- **Vòng lặp không lối thoát (Deadlock trong khởi tạo)**: Để tạo `OrderService`, Spring cần một instance của `PaymentService`. Để tạo `PaymentService`, Spring lại cần một instance của `OrderService`. Kết quả là container rơi vào trạng thái bế tắc vì không có bean nào có thể được khởi tạo đầy đủ trước.
- **Thay đổi từ Spring Boot 2.6**: Trước đây, Spring cho phép circular dependencies trong một số trường hợp nhất định (như Field/Setter injection sử dụng proxy), nhưng từ Spring Boot 2.6, tính năng này mặc định bị vô hiệu hóa để ép buộc các kỹ sư thiết kế kiến trúc phần mềm sạch sẽ (clean architecture) và ngăn chặn code rác (spaghetti code).

## 4. Proposed Solutions
1. **Thiết kế lại kiến trúc (Redesign Architecture)**: Tách phần logic chung hoặc trách nhiệm bị chồng chéo ra một Service/Component thứ ba. (Được khuyến nghị nhất).
2. **Sử dụng `@Lazy`**: Trì hoãn việc khởi tạo một trong các bean bằng cách tiêm một đối tượng proxy thay vì khởi tạo bean thực sự.
3. **Sử dụng Field / Setter Injection**: Thay vì Constructor Injection, sử dụng cơ chế tiêm qua setter hoặc thuộc tính kết hợp với `@Autowired`. (Chỉ hoạt động nếu circular dependency mặc định được cho phép hoặc cố tình được bật).
4. **Bật lại cấu hình `allow-circular-references` (Workaround)**: Cho phép Spring giải quyết vòng lặp tự động bằng cách cấu hình file properties (chỉ dùng như một giải pháp tạm thời khi migrate dự án legacy).

## 5. Solution Implementation

### Giải pháp 1: Tách logic chung (Thiết kế lại kiến trúc)
Chuyển phần logic mà `PaymentService` cần gọi từ `OrderService` sang một thành phần mới, ví dụ `OrderStatusService`.

```java
import org.springframework.stereotype.Service;

@Service
public class OrderStatusService {
    public void updateOrderStatus() {
        // Logic cập nhật trạng thái đơn hàng độc lập
    }
}

@Service
public class OrderService {
    private final PaymentService paymentService;

    public OrderService(PaymentService paymentService) {
        this.paymentService = paymentService;
    }

    public void createOrder() {
        paymentService.processPayment();
    }
}

@Service
public class PaymentService {
    private final OrderStatusService orderStatusService;

    public PaymentService(OrderStatusService orderStatusService) {
        this.orderStatusService = orderStatusService;
    }

    public void processPayment() {
        // Sử dụng OrderStatusService thay vì gọi ngược lại OrderService
        orderStatusService.updateOrderStatus();
    }
}
```

### Giải pháp 2: Sử dụng annotation `@Lazy`
Nếu không thể tái cấu trúc ngay lập tức, sử dụng `@Lazy` tại vị trí tiêm phụ thuộc. Spring sẽ tạo một proxy cho `OrderService` và chỉ thực sự khởi tạo đối tượng khi proxy này được gọi lần đầu tiên, giúp phá vỡ vòng lặp tại thời điểm khởi tạo ứng dụng.

```java
import org.springframework.context.annotation.Lazy;
import org.springframework.stereotype.Service;

@Service
public class OrderService {
    private final PaymentService paymentService;

    public OrderService(PaymentService paymentService) {
        this.paymentService = paymentService;
    }
}

@Service
public class PaymentService {
    private final OrderService orderService;

    // Sử dụng @Lazy để phá vỡ vòng lặp
    public PaymentService(@Lazy OrderService orderService) {
        this.orderService = orderService;
    }
}
```

### Giải pháp 3: Bật cấu hình Circular References (Tạm thời)
Thêm cấu hình vào `application.yml`:
```yaml
spring:
  main:
    allow-circular-references: true
```
*Lưu ý*: Phải kết hợp với Field injection (hoặc Setter injection), vì Constructor injection hoàn toàn không thể giải quyết phụ thuộc vòng ngay cả khi bật cờ này.

## 6. Trade-offs (Ưu/Nhược điểm)

| Giải pháp | Ưu điểm | Nhược điểm | Use Case Phù hợp |
|-----------|---------|------------|------------------|
| **Thiết kế lại (Redesign)** | Kiến trúc sạch, tuân thủ SRP (Single Responsibility Principle), không có cyclic dependencies, dễ unit test. | Tốn thời gian refactor, có thể sinh ra thêm nhiều file và class nhỏ. | Phát triển hệ thống mới (Greenfield), hệ thống Enterprise yêu cầu bảo trì dài hạn. |
| **Sử dụng `@Lazy`** | Fix nhanh gọn, không cần tái cấu trúc (refactor) hệ thống hiện tại, giữ nguyên Constructor Injection. | Che giấu đi vấn đề thiết kế kém (bad design), có overhead nhỏ do sử dụng proxy, khó gỡ lỗi luồng khởi tạo. | Sửa lỗi khẩn cấp, dự án Legacy lớn không thể đập đi làm lại. |
| **Bật `allow-circular-references`** | Đưa ứng dụng quay lại hoạt động cực nhanh, không cần sửa đổi bất kỳ dòng code Java nào. | Phá vỡ nguyên tắc an toàn của Spring Boot, duy trì tech debt, dễ gây lỗi bảo trì không lường trước sau này. | Migrate ứng dụng cũ từ Spring Boot < 2.5 lên phiên bản mới hơn. |

## 7. Best Practices (Thực hành chuẩn)
1. **Ưu tiên Constructor Injection**: Luôn sử dụng Constructor Injection thay vì Field Injection (`@Autowired`) để phát hiện sớm các Circular Dependency ngay từ giai đoạn khởi động ứng dụng (Fail-fast strategy).
2. **Tuân thủ SRP**: Khi hai service phụ thuộc vòng lẫn nhau, điều đó thường ám chỉ thiết kế domain logic đang gặp vấn đề (Tight coupling). Cần đánh giá lại và trích xuất các trách nhiệm trùng lặp ra các class/component mới độc lập.
3. **Áp dụng Event-Driven Architecture (EDA)**: Sử dụng `ApplicationEventPublisher` của Spring (Spring Events) để giảm thiểu sự phụ thuộc trực tiếp. Ví dụ: Thay vì `PaymentService` gọi trực tiếp `OrderService.updateStatus()`, nó có thể phát ra một `PaymentCompletedEvent`. `OrderService` sẽ đóng vai trò là listener (`@EventListener`) và tự động xử lý. Cách này giúp hoàn toàn loại bỏ circular dependency.
4. **Cấm sử dụng `allow-circular-references` trên Production**: Không bao giờ set cờ này thành `true` đối với bất kỳ dự án mới nào. Tính năng này chỉ tồn tại vì mục đích tương thích ngược (backward compatibility).
