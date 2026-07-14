# 08 - Improper Service Boundaries (Phân định Ranh giới Dịch vụ Sai lệch)

## 1. Problem Context (Bối cảnh Vấn đề)
Trong quá trình chuyển đổi từ kiến trúc Monolithic sang Microservices, các kỹ sư thường mắc sai lầm là chia cắt các dịch vụ theo các thực thể dữ liệu (Data Entities - ví dụ: `UserService`, `OrderService`, `ProductService`) hoặc theo chức năng kỹ thuật thay vì dựa trên các luồng nghiệp vụ (Business Bounded Contexts).
Sự chia cắt sai lệch này dẫn đến việc tạo ra một "Distributed Monolith" (Kiến trúc nguyên khối phân tán). Lúc này, để hoàn thành một nghiệp vụ đơn giản, hệ thống phải thực hiện rất nhiều lời gọi mạng (RPC/HTTP calls) đồng bộ qua lại giữa vô số các microservices. Điều này dẫn đến sự gia tăng mạnh mẽ về độ trễ, tỷ lệ lỗi, và phá vỡ tính cô lập của từng dịch vụ.

## 2. Problematic Code/Config
Dưới đây là ví dụ về một luồng xử lý đơn hàng (Order) bị phân rã ranh giới sai cách, dẫn đến việc gọi đồng bộ liên hoàn qua HTTP (Temporal Coupling):

```java
@Service
public class OrderService {
    @Autowired
    private RestTemplate restTemplate;
    @Autowired
    private OrderRepository orderRepository;

    @Transactional
    public Order createOrder(OrderRequest request) {
        // 1. Gọi đồng bộ UserService để lấy thông tin
        UserDTO user = restTemplate.getForObject("http://user-service/users/" + request.getUserId(), UserDTO.class);
        
        // 2. Gọi đồng bộ InventoryService để kiểm tra và trừ tồn kho
        boolean inventoryAvailable = restTemplate.postForObject("http://inventory-service/inventory/deduct", request.getItems(), Boolean.class);
        if (!inventoryAvailable) {
            throw new RuntimeException("Out of stock");
        }

        // 3. Gọi đồng bộ PaymentService để thanh toán
        PaymentResponse payment = restTemplate.postForObject("http://payment-service/payments", request.getPaymentInfo(), PaymentResponse.class);
        if (!payment.isSuccess()) {
            // Lỗi nghiêm trọng: Phải rollback lại Inventory bằng một API call khác (rất dễ sinh ra lỗi dữ liệu bất đồng bộ)
            restTemplate.postForObject("http://inventory-service/inventory/compensate", request.getItems(), Void.class);
            throw new RuntimeException("Payment failed");
        }

        Order order = new Order(request);
        return orderRepository.save(order);
    }
}
```

## 3. Root Cause Analysis
- **Thiếu sự gắn kết nghiệp vụ (Low Cohesion):** Các thành phần cùng phục vụ một mục đích nghiệp vụ lại bị chia cắt ra nhiều dịch vụ độc lập dựa trên cấu trúc bảng dữ liệu (CRUD/Noun-based design).
- **Ghép nối thời gian thực (Temporal Coupling):** Dịch vụ `OrderService` chỉ có thể hoạt động nếu cả `UserService`, `InventoryService` và `PaymentService` đều đang "sống" (Available) và phản hồi nhanh. Nếu một dịch vụ bị chậm, độ trễ sẽ bị cộng dồn theo chuỗi, gây ra hiện tượng sụp đổ dây chuyền (Cascading Failure).
- **Phân tán Transaction (Distributed Transaction Overhead):** Quản lý giao dịch ACID phân tán rất tốn kém và dễ gây ra sai lệch trạng thái (Inconsistent State) khi một trong các chặng gọi HTTP bị lỗi `Timeout` hoặc `500 Internal Server Error`.

## 4. Proposed Solutions
- **Giải pháp 1: Tái cấu trúc theo Domain-Driven Design (DDD):** Sử dụng Bounded Context để gộp những dịch vụ có độ gắn kết cao vào chung một microservice (ví dụ: gộp quy trình kiểm tra tồn kho cục bộ vào thẳng `Order Fulfillment Service` nếu chúng luôn thay đổi cùng nhau).
- **Giải pháp 2: Event-Driven Architecture (Saga Pattern):** Áp dụng kiến trúc điều phối bất đồng bộ. Thay vì gọi HTTP, `OrderService` sẽ phát ra một sự kiện (Event), và các dịch vụ khác sẽ lắng nghe, xử lý rồi phản hồi lại bằng sự kiện, giải quyết vấn đề Temporal Coupling.
- **Giải pháp 3: Data Replication / CQRS:** Replicate (sao chép) trước một phần dữ liệu (ví dụ: `UserDTO`) sang database của `OrderService` thông qua Event Streaming (Kafka) để `OrderService` không phải gọi trực tiếp sang `UserService` lúc xử lý giao dịch.

## 5. Solution Implementation
Dưới đây là cách tái cấu trúc sử dụng kiến trúc Event-Driven với **Saga Choreography Pattern** qua Kafka, giúp các ranh giới dịch vụ hoạt động độc lập (Loose Coupling):

```java
// 1. Order Service: Tạo đơn hàng ở trạng thái PENDING và xuất sự kiện
@Service
public class OrderDomainService {
    private final OrderRepository orderRepository;
    private final KafkaTemplate<String, DomainEvent> kafkaTemplate;

    @Transactional
    public Order createOrder(OrderRequest request) {
        // Lưu dữ liệu vào DB nội bộ cực nhanh
        Order order = new Order(request);
        order.setStatus(OrderStatus.PENDING);
        orderRepository.save(order);

        // Xuất sự kiện (Thực tế nên sử dụng Transactional Outbox Pattern)
        OrderCreatedEvent event = new OrderCreatedEvent(order.getId(), request.getItems(), request.getPaymentInfo());
        kafkaTemplate.send("order-events", event);

        return order;
    }
}

// 2. Inventory Service: Lắng nghe và xử lý tồn kho một cách độc lập
@Service
public class InventoryEventHandler {
    @KafkaListener(topics = "order-events", groupId = "inventory-group")
    public void handleOrderCreated(OrderCreatedEvent event) {
        try {
            inventoryService.deductStock(event.getItems());
            // Phát sự kiện thành công
            kafkaTemplate.send("inventory-events", new InventoryReservedEvent(event.getOrderId()));
        } catch (OutOfStockException e) {
            // Phát sự kiện thất bại để OrderService thực hiện bù trừ (Compensate)
            kafkaTemplate.send("inventory-events", new InventoryFailedEvent(event.getOrderId(), "Out of Stock"));
        }
    }
}

// 3. Order Service: Lắng nghe sự kiện để cập nhật trạng thái đơn hàng
@Service
public class OrderEventHandler {
    @KafkaListener(topics = "inventory-events", groupId = "order-group")
    public void handleInventoryResponse(InventoryEvent event) {
        Order order = orderRepository.findById(event.getOrderId()).orElseThrow();
        if (event instanceof InventoryReservedEvent) {
            order.setStatus(OrderStatus.INVENTORY_ALLOCATED);
        } else if (event instanceof InventoryFailedEvent) {
            order.setStatus(OrderStatus.CANCELLED);
        }
        orderRepository.save(order);
    }
}
```

## 6. Trade-offs (Ưu/Nhược điểm)
| Kiến trúc ranh giới | Ưu điểm (Pros) | Nhược điểm (Cons) |
| --- | --- | --- |
| **Thiết kế Noun-based (CRUD)** | Dễ hiểu với tư duy database truyền thống, tạo API nhanh chóng. | Tính gắn kết nội bộ thấp, độ trễ liên kết cao, Cascading Failures. |
| **Gộp chung Bounded Context (Coarse-grained)** | Loại bỏ gọi mạng RPC, hiệu năng cao, cho phép dùng ACID transaction cục bộ. | Phân quyền code khó nếu đội ngũ quá đông, vi phạm Single Responsibility nếu gộp quá to. |
| **Event-Driven / Saga Pattern** | Các dịch vụ độc lập cao (Loose Coupling), chịu lỗi xuất sắc, mở rộng (Scale) độc lập. | Quản lý độ phức tạp cao, phải đối phó với Eventual Consistency và việc debug phân tán khó khăn. |

## 7. Best Practices (Thực hành chuẩn)
- **Sử dụng Event Storming:** Luôn tổ chức các buổi Event Storming với chuyên gia nghiệp vụ (Domain Experts) để phân tách các ranh giới dịch vụ (Bounded Contexts) dựa trên hành vi, không dựa trên dữ liệu.
- **Tránh việc gọi đồng bộ chuỗi:** Tuyệt đối hạn chế các cuộc gọi HTTP/gRPC sâu hơn 2 cấp độ liên tiếp trong cùng một luồng giao dịch đồng bộ.
- **Tích hợp Transactional Outbox:** Khi làm việc với Event-Driven, luôn sử dụng Outbox Pattern kết hợp với Debezium hoặc công cụ tương tự để đảm bảo tính nhất quán giữa việc ghi DB và phát sự kiện ra Message Broker.
- **Bảo vệ bằng Circuit Breaker:** Nếu không thể tránh khỏi các giao tiếp đồng bộ RPC, luôn bọc chúng lại bằng Circuit Breaker (ví dụ: Resilience4j) và cung cấp cơ chế Fallback rõ ràng.
