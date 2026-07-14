# 19. Consistency vs Availability

## 1. Problem Context (Bối cảnh Vấn đề)
Trong các hệ thống phân tán (distributed systems), khi phát triển các dịch vụ như ví điện tử hoặc quản lý kho (inventory), các kỹ sư thường cố gắng đạt được đồng thời tính nhất quán tuyệt đối (Strong Consistency) và tính sẵn sàng cao (High Availability). Ví dụ, khi một giao dịch được thực hiện, hệ thống ngay lập tức gọi API đồng bộ (synchronous REST API) đến các dịch vụ khác để cập nhật dữ liệu. Khi có sự cố chia cắt mạng (Network Partition), hệ thống sẽ gặp tình trạng treo (hang), lỗi timeout lan truyền (cascading failures), hoặc gián đoạn toàn bộ dịch vụ do cố gắng bảo đảm tính nhất quán.

## 2. Problematic Code/Config
Đoạn code dưới đây thể hiện một dịch vụ gọi API đồng bộ bằng `RestTemplate` để trừ tiền và cập nhật kho, yêu cầu tất cả phải thành công ngay lập tức (cố gắng đạt CP nhưng làm chết Availability).

```java
@Service
public class OrderService {
    @Autowired
    private RestTemplate restTemplate;
    
    @Transactional
    public void placeOrder(OrderRequest request) {
        // 1. Lưu order vào database cục bộ
        orderRepository.save(new Order(request));
        
        // 2. Gọi đồng bộ tới Inventory Service (Rủi ro cao khi Network Partition)
        ResponseEntity<String> inventoryResponse = restTemplate.postForEntity(
            "http://inventory-service/api/deduct", request, String.class);
            
        if (!inventoryResponse.getStatusCode().is2xxSuccessful()) {
            throw new RuntimeException("Inventory deduction failed");
        }
        
        // 3. Gọi đồng bộ tới Payment Service
        ResponseEntity<String> paymentResponse = restTemplate.postForEntity(
            "http://payment-service/api/charge", request, String.class);
            
        if (!paymentResponse.getStatusCode().is2xxSuccessful()) {
            throw new RuntimeException("Payment failed");
        }
    }
}
```

## 3. Root Cause Analysis
Theo định lý **CAP (CAP Theorem)**, một hệ thống phân tán chỉ có thể đảm bảo tối đa 2 trong 3 yếu tố: **C**onsistency (Nhất quán), **A**vailability (Sẵn sàng), và **P**artition Tolerance (Chịu đựng chia cắt mạng).
- Do môi trường mạng thực tế luôn có rủi ro rớt gói tin hoặc đứt kết nối, **P** là yếu tố bắt buộc phải xảy ra.
- Do đó, hệ thống buộc phải đánh đổi giữa **CP** (chọn Nhất quán, hy sinh Sẵn sàng - từ chối phục vụ khi mạng đứt) và **AP** (chọn Sẵn sàng, hy sinh Nhất quán - chấp nhận dữ liệu cũ/sai lệch tạm thời, **Eventual Consistency**).
- Việc sử dụng `@Transactional` kết hợp với gọi HTTP đồng bộ (như ví dụ trên) kéo dài thời gian giữ connection của database. Khi network partition xảy ra giữa `OrderService` và `InventoryService`, HTTP request bị timeout, dẫn đến việc cạn kiệt connection pool (Connection Pool Exhaustion) và sập toàn bộ dịch vụ `OrderService`.

## 4. Proposed Solutions
1. **Thiết kế AP (Sẵn sàng cao) với Eventual Consistency**: Sử dụng Message Broker (Kafka/RabbitMQ) kết hợp với **Outbox Pattern** để đảm bảo dữ liệu sẽ được đồng bộ cuối cùng, hệ thống không bị block.
2. **Thiết kế CP (Nhất quán cao) với 2PC hoặc Saga Pattern có bồi hoàn**: Nếu yêu cầu nghiệp vụ khắt khe (ví dụ: giao dịch tài chính), sử dụng Distributed Transaction hoặc Saga Pattern nhưng phải cấu hình Circuit Breaker để cô lập lỗi.
3. **Graceful Degradation (Giảm cấp độ dịch vụ)**: Dùng Circuit Breaker để fallback về một trạng thái an toàn (trả về dữ liệu trong cache) để bảo đảm Availability khi hệ thống đang ở chế độ CP bị lỗi.

## 5. Solution Implementation
Áp dụng mô hình **AP** bằng **Transactional Outbox Pattern** và Kafka để loại bỏ phụ thuộc đồng bộ, ưu tiên Availability và đạt được Eventual Consistency.

```java
@Entity
@Table(name = "outbox_events")
public class OutboxEvent {
    @Id
    private UUID id;
    private String aggregateId;
    private String aggregateType;
    private String payload;
    private boolean processed;
}

@Service
public class OrderService {
    @Autowired
    private OrderRepository orderRepository;
    @Autowired
    private OutboxRepository outboxRepository;
    @Autowired
    private ObjectMapper objectMapper;

    @Transactional
    public void placeOrder(OrderRequest request) throws Exception {
        // 1. Lưu Order (Cục bộ)
        Order order = new Order(request);
        orderRepository.save(order);
        
        // 2. Lưu Event vào Outbox table trong cùng một Local Transaction
        OrderCreatedEvent event = new OrderCreatedEvent(order.getId(), request.getItems());
        OutboxEvent outbox = new OutboxEvent(
            UUID.randomUUID(),
            order.getId().toString(),
            "ORDER_CREATED",
            objectMapper.writeValueAsString(event),
            false
        );
        outboxRepository.save(outbox);
    }
}

// Background Job / Debezium (CDC) sẽ đọc bảng outbox_events và đẩy vào Kafka
@Component
public class OutboxRelayWorker {
    @Autowired
    private OutboxRepository outboxRepository;
    @Autowired
    private KafkaTemplate<String, String> kafkaTemplate;

    @Scheduled(fixedDelay = 1000)
    @Transactional
    public void relayEvents() {
        List<OutboxEvent> events = outboxRepository.findByProcessedFalse();
        for (OutboxEvent event : events) {
            // Đẩy message sang Kafka (Asynchronous)
            kafkaTemplate.send("order-events-topic", event.getAggregateId(), event.getPayload());
            event.setProcessed(true);
            outboxRepository.save(event);
        }
    }
}
```

## 6. Trade-offs (Ưu/Nhược điểm)

| Tiêu chí | Mô hình gọi API đồng bộ (CP cố ép) | Mô hình Outbox + Kafka (AP / Eventual Consistency) |
| :--- | :--- | :--- |
| **Tính Sẵn sàng (Availability)** | Thấp - Dễ sập toàn hệ thống khi 1 service lỗi | Rất cao - OrderService hoạt động độc lập với Inventory |
| **Tính Nhất quán (Consistency)** | Cao (nếu không có lỗi) nhưng dễ bị dirty data do partial failure | Nhất quán cuối cùng (Eventual Consistency), có độ trễ |
| **Độ trễ (Latency)** | Cao - Tổng thời gian bằng tất cả các service cộng lại | Thấp - Chỉ ghi vào Local Database rồi phản hồi ngay |
| **Độ phức tạp kiến trúc** | Thấp - Dễ lập trình và debug | Cao - Cần quản lý Message Broker, xử lý trùng lặp (Idempotency) |

## 7. Best Practices (Thực hành chuẩn)
- Luôn ưu tiên kiến trúc **Eventual Consistency (AP)** cho các hệ thống vi dịch vụ (Microservices) quy mô lớn. Người dùng có thể chờ 1-2 giây để trạng thái đơn hàng cập nhật, nhưng không thể chấp nhận việc không thể đặt hàng.
- Sử dụng **Idempotency Key** ở phía consumer (Inventory/Payment) để ngăn chặn việc xử lý thông điệp nhiều lần (At-least-once delivery semantics).
- Phải có cơ chế theo dõi (Monitoring) độ trễ của queue. Nếu độ trễ quá cao, Eventual Consistency sẽ trở thành Inconsistency đối với trải nghiệm người dùng.
- Đối với các dịch vụ lõi (Core Banking, Ví), kết hợp **Saga Pattern** thay vì phân tán dữ liệu mù quáng, để có thể bồi hoàn (Compensation) trong trường hợp hệ thống hạ nguồn thất bại.
