# 03 - Fat Controllers and Services

## 1. Problem Context (Bối cảnh Vấn đề)
Trong hệ sinh thái Spring Boot, một trong những anti-pattern phổ biến nhất ở kiến trúc monolith là "Fat Controllers" (Controller béo) hoặc "Fat Services" (Service béo). Khi ứng dụng phát triển và yêu cầu nghiệp vụ ngày càng phức tạp, các lập trình viên có xu hướng nhồi nhét toàn bộ logic xác thực (validation), logic nghiệp vụ cốt lõi, gọi API bên ngoài (HTTP clients), và thao tác cơ sở dữ liệu vào một file `Controller` hoặc một file `Service` duy nhất (ví dụ: `OrderService.java` dài hơn 2000 dòng code).

Vấn đề này thường xảy ra khi nhóm phát triển thiếu các chuẩn mực về thiết kế kiến trúc hoặc áp dụng mô hình Layered Architecture (Controller -> Service -> Repository) một cách cứng nhắc mà không chia nhỏ domain. Hậu quả là mã nguồn trở nên khó bảo trì, khả năng mở rộng kém và vi phạm nghiêm trọng nguyên lý Single Responsibility Principle (SRP).

## 2. Problematic Code/Config
Dưới đây là một ví dụ điển hình về Fat Service trong Spring Boot, nơi `OrderService` xử lý quá nhiều trách nhiệm trong một hàm duy nhất.

```java
@Service
@RequiredArgsConstructor
public class OrderService {
    private final OrderRepository orderRepository;
    private final UserRepository userRepository;
    private final ProductRepository productRepository;
    private final PaymentGatewayClient paymentClient;
    private final EmailServiceClient emailService;

    @Transactional
    public OrderResponse createOrder(OrderRequest request) {
        // 1. Validation logic
        User user = userRepository.findById(request.getUserId())
            .orElseThrow(() -> new UserNotFoundException());
        if (!user.isActive()) {
            throw new InvalidUserException("User is not active");
        }

        // 2. Business logic & Data access
        Product product = productRepository.findById(request.getProductId())
            .orElseThrow(() -> new ProductNotFoundException());
        if (product.getStock() < request.getQuantity()) {
            throw new OutOfStockException("Not enough stock");
        }

        // 3. Database mutation
        product.setStock(product.getStock() - request.getQuantity());
        productRepository.save(product);

        Order order = new Order();
        order.setUser(user);
        order.setProduct(product);
        order.setQuantity(request.getQuantity());
        order.setTotalPrice(product.getPrice().multiply(BigDecimal.valueOf(request.getQuantity())));
        order.setStatus(OrderStatus.PENDING);
        orderRepository.save(order);

        // 4. External API integration
        PaymentResponse paymentResponse = paymentClient.charge(user.getCreditCard(), order.getTotalPrice());
        if (paymentResponse.isSuccess()) {
            order.setStatus(OrderStatus.COMPLETED);
        } else {
            order.setStatus(OrderStatus.FAILED);
            throw new PaymentFailedException("Payment failed");
        }
        orderRepository.save(order);

        // 5. Side-effect / Notification logic
        emailService.sendOrderConfirmation(user.getEmail(), order);

        return new OrderResponse(order.getId(), order.getStatus());
    }
}
```

## 3. Root Cause Analysis
Phân tích nguyên nhân cốt lõi khiến hệ thống gặp trục trặc khi duy trì Fat Service:
- **Vi phạm SRP (Single Responsibility Principle)**: `OrderService` phải đảm nhiệm việc kiểm tra dữ liệu, quản lý tồn kho, giao tiếp với cổng thanh toán ngoài, và gửi email. Khi bất kỳ phần nào thay đổi (ví dụ đổi nhà cung cấp email), file này đều bị tác động.
- **Transaction Boundaries (Ranh giới giao dịch) quá rộng**: Annotation `@Transactional` bao trọn cả HTTP call tới `PaymentGatewayClient` và `EmailServiceClient`. Việc giữ kết nối cơ sở dữ liệu (Database Connection) mở trong khi chờ phản hồi từ mạng bên ngoài có thể gây ra hiện tượng cạn kiệt Connection Pool (Connection Pool Exhaustion) khi hệ thống chịu tải cao.
- **Độ phức tạp Cyclomatic (Cyclomatic Complexity) cao**: Số lượng các nhánh điều kiện (if/else) tăng lên, khiến luồng thực thi khó kiểm soát.
- **Khó khăn trong Unit Test**: Để viết test cho phương thức `createOrder`, lập trình viên phải mock quá nhiều dependency (`UserRepository`, `ProductRepository`, `PaymentGatewayClient`, `EmailServiceClient`), dẫn đến chi phí bảo trì test case cực kỳ lớn.

## 4. Proposed Solutions
Để giải quyết triệt để tình trạng Fat Controllers và Services, có thể áp dụng các giải pháp sau:
- **Sử dụng CQRS (Command Query Responsibility Segregation)**: Tách biệt hoàn toàn luồng ghi (Command) và luồng đọc (Query).
- **Phân tách theo Use Case (Clean Architecture)**: Mỗi class chỉ đảm nhận một Use Case duy nhất (ví dụ: `CreateOrderUseCase`, `CancelOrderUseCase`).
- **Sử dụng Event-Driven Architecture (Spring Application Events)**: Tách rời các side-effects (như gửi email, cập nhật cache, push notification) ra khỏi luồng chính bằng cách phát ra các Domain Event.
- **Áp dụng Facade Pattern**: Service đóng vai trò là một người điều phối (Orchestrator) gọi các Domain Service nhỏ hơn, thay vì chứa toàn bộ logic.

## 5. Solution Implementation
Giải pháp thực tế kết hợp **Use Case Pattern** và **Spring Application Events** để chia nhỏ logic và thu hẹp Transaction Boundary.

**Bước 1: Tách luồng chính thành một Use Case độc lập**
```java
@Service
@RequiredArgsConstructor
public class CreateOrderUseCase {
    private final OrderRepository orderRepository;
    private final ProductDomainService productDomainService;
    private final PaymentProcessor paymentProcessor;
    private final ApplicationEventPublisher eventPublisher;

    @Transactional
    public OrderResponse execute(OrderRequest request) {
        // Domain Service xử lý logic tồn kho (được encapsulate)
        Product product = productDomainService.reserveProduct(request.getProductId(), request.getQuantity());

        // Tạo order
        Order order = new Order();
        // ... (khởi tạo order)
        order.setStatus(OrderStatus.PENDING);
        orderRepository.save(order);

        // Gọi thanh toán bên ngoài luồng DB nếu có thể, hoặc tách Transactional
        // Ở đây giả định PaymentProcessor tự quản lý trạng thái
        boolean isPaid = paymentProcessor.process(request.getUserId(), order.getTotalPrice());
        
        if (isPaid) {
            order.setStatus(OrderStatus.COMPLETED);
        } else {
            order.setStatus(OrderStatus.FAILED);
            // Có thể rollback bằng throw exception, tuy nhiên cần cẩn trọng nếu đã giữ payment
        }

        // Phát ra event để các thành phần khác (Email, Analytics) tự xử lý (side-effects)
        eventPublisher.publishEvent(new OrderCreatedEvent(order.getId(), request.getUserId()));

        return new OrderResponse(order.getId(), order.getStatus());
    }
}
```

**Bước 2: Xử lý Side-effects thông qua Event Listener**
Sử dụng `@Async` và `@TransactionalEventListener` để đảm bảo email chỉ được gửi sau khi Transaction lưu Order đã commit thành công.

```java
@Component
@RequiredArgsConstructor
public class OrderNotificationListener {
    private final EmailServiceClient emailService;
    private final UserRepository userRepository;

    @Async
    @TransactionalEventListener(phase = TransactionPhase.AFTER_COMMIT)
    public void handleOrderCreatedEvent(OrderCreatedEvent event) {
        // Logic gửi email được tách biệt hoàn toàn
        userRepository.findById(event.getUserId()).ifPresent(user -> {
            emailService.sendOrderConfirmation(user.getEmail(), event.getOrderId());
        });
    }
}
```

## 6. Trade-offs (Ưu/Nhược điểm)

| Yếu tố | Fat Controllers / Services | Kiến trúc phân mảnh (Use Case + Events) |
| :--- | :--- | :--- |
| **Tính gắn kết (Coupling)** | Rất cao, các tính năng bị khóa chặt vào một file | Thấp (Loose coupling), các module tương tác qua Interface hoặc Event |
| **Khả năng mở rộng (Scalability)** | Khó khăn, nguy cơ conflict code khi nhiều người cùng sửa | Cao, mỗi người làm việc trên một Use Case độc lập |
| **Unit Test** | Rất khó, cần mock hàng tá Dependencies | Dễ dàng, chỉ cần mock 2-3 Dependencies cụ thể |
| **Độ phức tạp hệ thống** | Ban đầu thấp, dễ viết (nhưng tăng nhanh theo thời gian) | Ban đầu cao hơn (cần tạo nhiều class, interface, event) |
| **Quản lý Transaction** | Nguy hiểm (Long-running transaction do call API/Email) | An toàn (Transaction thu hẹp, side-effects tách ra ngoài) |

## 7. Best Practices (Thực hành chuẩn)
- **Quy định số dòng code (LOC)**: Áp dụng các công cụ tĩnh như SonarQube hoặc Checkstyle để cảnh báo khi một Controller hoặc Service vượt quá 300 - 500 dòng code.
- **Skinny Controllers**: Controller chỉ nên thực hiện 3 việc: Định tuyến request HTTP, gọi Use Case/Service, và trả về HTTP status/response. Không chứa logic nghiệp vụ.
- **Tách riêng Read/Write (CQS/CQRS)**: Các tác vụ tìm kiếm, phân trang phức tạp (Read) nên được tách thành các lớp Query riêng biệt và truy vấn trực tiếp bằng JDBC/jOOQ để tối ưu hóa thay vì lạm dụng Hibernate/JPA trong Service.
- **Không bao bọc I/O Blocking bằng `@Transactional`**: Bất kỳ tương tác nào qua HTTP, gRPC, hoặc thao tác tốn thời gian không được đặt trong hàm `@Transactional` để tránh nghẽn Connection Pool của cơ sở dữ liệu.
