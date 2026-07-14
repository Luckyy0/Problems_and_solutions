# 01 - Monolith to Microservices Migration Issues

## 1. Problem Context (Bối cảnh Vấn đề)
Quá trình chuyển đổi từ hệ thống Monolith (đơn khối) sang kiến trúc Microservices (vi dịch vụ) là một trong những quyết định kiến trúc lớn nhất mà các hệ thống Enterprise thường gặp. Quá trình này không chỉ thay đổi cách code được viết, mà còn thay đổi hoàn toàn cách các hệ thống giao tiếp, quản lý dữ liệu, và vận hành. 

Vấn đề cốt lõi thường xảy ra khi các đội ngũ kỹ sư tiếp cận việc chuyển đổi giống như "chia nhỏ code" thay vì "chia nhỏ context nghiệp vụ" (Bounded Contexts), dẫn đến việc tạo ra một **"Distributed Monolith"** (Monolith phân tán) – một hệ thống mang tất cả nhược điểm của cả Monolith lẫn Microservices.

## 2. Problematic Architecture / Config (Kiến trúc gây ra vấn đề)
Dưới đây là một ví dụ về thiết kế sai lầm khi chia nhỏ Monolith.

Trong Monolith cũ, chúng ta có một method xử lý đặt hàng:

```java
// Trong hệ thống Monolith cũ
@Transactional
public void placeOrder(OrderRequest request) {
    // 1. Lưu Order
    orderRepository.save(request.getOrder());
    // 2. Trừ Inventory
    inventoryService.deduct(request.getItems());
    // 3. Xử lý Payment
    paymentService.charge(request.getPaymentDetails());
}
```

Khi chuyển sang "Microservices" sai cách (Distributed Monolith), hệ thống được tách thành 3 services gọi nhau tuần tự qua REST/HTTP:

```java
// Trong Order Service (Microservices)
@RestController
public class OrderController {

    @PostMapping("/api/orders")
    public ResponseEntity<String> placeOrder(@RequestBody OrderRequest request) {
        // 1. Lưu Order cục bộ
        orderRepository.save(request.getOrder());
        
        // 2. Gọi HTTP đồng bộ sang Inventory Service
        restTemplate.postForEntity("http://inventory-service/api/inventory/deduct", request.getItems(), Void.class);
        
        // 3. Gọi HTTP đồng bộ sang Payment Service
        restTemplate.postForEntity("http://payment-service/api/payments/charge", request.getPaymentDetails(), Void.class);
        
        return ResponseEntity.ok("Order placed successfully");
    }
}
```

## 3. Root Cause Analysis (Phân tích nguyên nhân)
Thiết kế trên gặp hàng loạt vấn đề nghiêm trọng:

- **Mất tính toàn vẹn Transaction (Lack of Distributed Transactions):** Trong Monolith, phương thức `@Transactional` đảm bảo nếu `paymentService` thất bại, toàn bộ tiến trình (bao gồm lưu order và trừ inventory) sẽ bị rollback. Trong đoạn code REST ở trên, nếu việc gọi `payment-service` thất bại (HTTP 500 hoặc timeout), Order đã được lưu và Inventory đã bị trừ, dẫn đến dữ liệu rác và không nhất quán.
- **Tính sẵn sàng bị giảm (Tight Coupling & Cascading Failures):** Uptime của quá trình `placeOrder` bây giờ phụ thuộc vào Uptime của cả 3 services kết hợp. Nếu một trong hai service kia chậm hoặc sập, Order Service cũng sẽ chậm hoặc sập (Timeouts & Thread Pool Exhaustion).
- **Network Latency:** Giao tiếp qua mạng tốn kém thời gian hơn rất nhiều so với gọi method trong bộ nhớ (in-memory method call).

## 4. Proposed Solutions (Đề xuất giải pháp)

Để giải quyết vấn đề này trong Microservices, chúng ta có hai cách tiếp cận phổ biến:

1. **Sử dụng Saga Pattern (Choreography hoặc Orchestration) qua Message Broker:** Thay vì gọi HTTP đồng bộ, các services phát ra các sự kiện (Events) và phản ứng lại các sự kiện đó. Nếu có lỗi xảy ra ở một bước, một chuỗi các sự kiện bù đắp (Compensating Transactions) sẽ được kích hoạt để rollback.
2. **Outbox Pattern kết hợp với Kafka/RabbitMQ:** Đảm bảo việc lưu vào database nội bộ và việc gửi event ra ngoài được thực hiện chung trong một ACID transaction.

## 5. Solution Implementation (Cài đặt giải pháp)

Dưới đây là mô hình giải quyết theo **Orchestration Saga Pattern** sử dụng **Spring Boot và Kafka**.

**Bước 1:** Order Service chỉ lưu trạng thái PENDING và gửi Event.

```java
@Service
public class OrderService {
    @Transactional
    public Order createPendingOrder(OrderRequest request) {
        // Lưu order với trạng thái PENDING
        Order order = new Order(request);
        order.setStatus("PENDING");
        orderRepository.save(order);
        
        // Gửi event qua Kafka để các service khác xử lý bất đồng bộ
        OrderCreatedEvent event = new OrderCreatedEvent(order.getId(), request.getItems());
        kafkaTemplate.send("order-created-topic", event);
        
        return order;
    }
}
```

**Bước 2:** Inventory Service lắng nghe Event và xử lý.

```java
@Service
public class InventoryService {
    @KafkaListener(topics = "order-created-topic")
    @Transactional
    public void handleOrderCreated(OrderCreatedEvent event) {
        try {
            inventoryRepository.deduct(event.getItems());
            // Trừ thành công, gửi event cho Payment
            kafkaTemplate.send("inventory-deducted-topic", new InventoryDeductedEvent(event.getOrderId()));
        } catch (Exception e) {
            // Hết hàng, gửi event thất bại để Order Service rollback
            kafkaTemplate.send("inventory-failed-topic", new InventoryFailedEvent(event.getOrderId()));
        }
    }
}
```

**Bước 3:** Bù đắp dữ liệu (Compensating) khi có lỗi.

```java
@Service
public class OrderSagaOrchestrator {
    @KafkaListener(topics = "inventory-failed-topic")
    @Transactional
    public void handleInventoryFailure(InventoryFailedEvent event) {
        // Rollback trạng thái Order
        Order order = orderRepository.findById(event.getOrderId()).orElseThrow();
        order.setStatus("CANCELLED");
        order.setCancelReason("INVENTORY_UNAVAILABLE");
        orderRepository.save(order);
    }
}
```

## 6. Trade-offs (Ưu/Nhược điểm)

| Giải pháp | Ưu điểm | Nhược điểm |
| :--- | :--- | :--- |
| **Saga Orchestration** | Tránh Cascading Failures, chịu tải tốt, tách biệt logic rõ ràng (Loose Coupling). | Độ phức tạp hệ thống tăng cao. Đòi hỏi Message Broker (Kafka/RabbitMQ) vận hành ổn định. Khó debug và tracing. |
| **Saga Choreography** | Dễ bắt đầu, không có điểm nghẽn tập trung (Orchestrator). | Rất khó quản lý khi flow có nhiều hơn 4 steps (Spaghetti events). |
| **REST Calls** | Code ngắn, dễ theo dõi flow. | Dễ dính Distributed Monolith, không có transaction toàn vẹn, hiệu năng kém. |

## 7. Best Practices (Thực hành chuẩn)

1. **Đừng vội chia Microservices:** Nếu đội ngũ (Team size) quá nhỏ và domain chưa phức tạp, hãy bắt đầu với **Modular Monolith** (sử dụng Spring Modulith).
2. **Giao tiếp bất đồng bộ (Asynchronous):** Tránh thiết kế chuỗi gọi REST dài (chain of HTTP calls). Sử dụng Message Brokers (Kafka, RabbitMQ) cho các thao tác thay đổi trạng thái hệ thống.
3. **Idempotency (Tính lũy đẳng):** Trong môi trường phân tán, các sự kiện (events) có thể bị gửi lại nhiều lần (At-least-once delivery). Bất cứ endpoint hoặc event listener nào cũng phải được thiết kế Idempotent (nhận một message n lần nhưng chỉ xử lý 1 lần).
4. **Sử dụng Outbox Pattern:** Khi cần lưu trạng thái vào Database và gửi Kafka event, hãy luôn dùng Outbox Pattern để tránh tình trạng "Lưu DB thành công nhưng Kafka bị sập, mất event".
