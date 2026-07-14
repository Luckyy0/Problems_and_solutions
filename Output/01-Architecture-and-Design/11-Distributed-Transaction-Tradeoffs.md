# 11 - Distributed Transaction Tradeoffs

## 1. Problem Context (Bối cảnh Vấn đề)
Trong kiến trúc Microservices, một quy trình nghiệp vụ (business process) thường yêu cầu cập nhật dữ liệu trên nhiều service độc lập, mỗi service sở hữu một cơ sở dữ liệu (database) riêng. Ví dụ, trong một hệ thống E-commerce, hành động đặt hàng (place order) đòi hỏi việc trừ tồn kho (Inventory Service), trừ tiền trong ví (Payment Service) và tạo đơn hàng (Order Service). Việc đảm bảo tính chất ACID (Atomicity, Consistency, Isolation, Durability) xuyên suốt các cơ sở dữ liệu phân tán này là cực kỳ khó khăn và dẫn đến bài toán Distributed Transaction (Giao dịch phân tán). 

## 2. Problematic Code/Config
Đoạn code dưới đây thể hiện một anti-pattern phổ biến: thực hiện các lời gọi HTTP đồng bộ (synchronous) đến các service khác bên trong một database transaction.

```java
@Service
public class OrderService {

    @Autowired
    private OrderRepository orderRepository;
    @Autowired
    private PaymentClient paymentClient;
    @Autowired
    private InventoryClient inventoryClient;

    @Transactional
    public void placeOrder(OrderRequest request) {
        // 1. Lưu order vào database nội bộ
        Order order = new Order(request);
        orderRepository.save(order);

        // 2. Gọi API đồng bộ để trừ tiền (Remote call)
        paymentClient.charge(request.getPaymentDetails());

        // 3. Gọi API đồng bộ để trừ tồn kho (Remote call)
        inventoryClient.deduct(request.getItems());
        
        // NGUY HIỂM: Nếu inventoryClient bị timeout, transaction nội bộ sẽ rollback.
        // Tuy nhiên, paymentClient ĐÃ trừ tiền thành công trên hệ thống khác.
        // Dẫn đến Inconsistent Data (Dữ liệu không nhất quán).
    }
}
```

## 3. Root Cause Analysis
- **Partial Failures (Lỗi một phần):** Các lời gọi mạng (network calls) có thể bị timeout hoặc rớt mạng. Service gọi không thể biết chắc chắn service được gọi đã thực thi thành công hay chưa trước khi mất kết nối.
- **Dual-Write Problem:** Việc vừa ghi vào database vừa gọi một hệ thống bên ngoài (như REST API hoặc Message Broker) không thể gộp chung vào một atomic transaction. Nếu một trong hai hành động thất bại, dữ liệu sẽ lệch pha.
- **Connection/Resource Exhaustion:** Annotation `@Transactional` giữ kết nối với database trong suốt thời gian thực thi method. Việc gọi network IO chậm (như HTTP call) trong block này sẽ giữ kết nối DB quá lâu, gây cạn kiệt connection pool (Connection Leak) dưới tải cao.
- **CAP Theorem:** Hệ thống phân hệ không thể đạt được cả Consistency (Nhất quán) và Availability (Sẵn sàng) cùng lúc khi có Network Partition. Bám víu vào Strong Consistency (2PC) sẽ làm giảm Availability trầm trọng.

## 4. Proposed Solutions
- **Two-Phase Commit (2PC) / XA Transactions:** Sử dụng Transaction Coordinator để đồng bộ commit trên nhiều resource. Đảm bảo Strong Consistency nhưng hiệu năng rất thấp và block tài nguyên.
- **Saga Pattern (Choreography):** Phân tán luồng điều khiển. Mỗi service sau khi hoàn thành local transaction sẽ phát ra một sự kiện (Event), service tiếp theo lắng nghe và thực hiện bước tiếp theo. Nếu có lỗi, phát ra Compensating Event (Sự kiện bù trừ) để rollback.
- **Saga Pattern (Orchestration):** Tập trung luồng điều khiển vào một Orchestrator. Orchestrator gửi lệnh (Command) đến các service tham gia và xử lý trạng thái luồng (Thành công hoặc Gọi Compensation).
- **Transactional Outbox Pattern:** Giải quyết triệt để lỗi Dual-Write bằng cách lưu Event vào một bảng `outbox` trong cùng local transaction với logic nghiệp vụ, sau đó dùng Change Data Capture (Debezium) đẩy lên Kafka.

## 5. Solution Implementation
Giải pháp chuẩn Enterprise: Kết hợp **Saga Orchestration** và **Transactional Outbox Pattern** với Spring Boot.

**Bước 1: Áp dụng Outbox Pattern tại Order Service**
```java
@Service
public class OrderService {

    @Autowired
    private OrderRepository orderRepository;
    @Autowired
    private OutboxRepository outboxRepository;
    @Autowired
    private ObjectMapper objectMapper;

    @Transactional
    public void createPendingOrder(OrderRequest request) throws JsonProcessingException {
        // 1. Lưu trạng thái PENDING
        Order order = new Order(request);
        order.setStatus(OrderStatus.PENDING);
        orderRepository.save(order);

        // 2. Lưu Event vào bảng Outbox trong CÙNG 1 transaction
        OutboxEvent event = new OutboxEvent();
        event.setAggregateId(order.getId().toString());
        event.setAggregateType("ORDER");
        event.setEventType("ORDER_CREATED");
        event.setPayload(objectMapper.writeValueAsString(order));
        
        outboxRepository.save(event);
    }
}
```

**Bước 2: Sử dụng Debezium (CDC) đọc bảng Outbox và đẩy lên Kafka.**
(Cấu hình Kafka Connect Debezium PostgreSQL Connector không được hiển thị để ngắn gọn, nhưng nó sẽ tự động scan bảng `outbox` và stream thành message lên Kafka).

**Bước 3: Saga Orchestrator quản lý quy trình**
```java
@Service
public class OrderSagaOrchestrator {

    @KafkaListener(topics = "order.events")
    public void handleOrderCreated(String payload) {
        // Orchestrator nhận event ORDER_CREATED
        // Gửi Command đến Payment Service
        kafkaTemplate.send("payment.commands", createPaymentCommand(payload));
    }

    @KafkaListener(topics = "payment.replies")
    public void handlePaymentReply(PaymentReply reply) {
        if (reply.isSuccess()) {
            // Thanh toán thành công, gửi Command trừ tồn kho
            kafkaTemplate.send("inventory.commands", createInventoryCommand(reply));
        } else {
            // Thanh toán thất bại, gửi Command hủy đơn hàng (Compensation)
            kafkaTemplate.send("order.commands", createCancelOrderCommand(reply.getOrderId()));
        }
    }
}
```

## 6. Trade-offs (Ưu/Nhược điểm)

| Pattern | Ưu điểm (Pros) | Nhược điểm (Cons) | Enterprise Use Case |
|---------|----------------|-------------------|---------------------|
| **2PC / XA** | Dữ liệu nhất quán ngay lập tức (Strong consistency), tuân thủ nghiêm ngặt ACID. | Hiệu năng kém do lock tài nguyên chéo, rủi ro single point of failure tại Coordinator. | Hệ thống nội bộ Monolith hoặc CSDL quan hệ cũ, lượng request thấp. |
| **Saga Choreography** | Dễ mở rộng, không có điểm nghẽn cổ chai tập trung. Độ trễ thấp. | Khó theo dõi quy trình tổng thể (Spaghetti events), debug khó khăn khi có lỗi chéo. | Giao dịch đơn giản, ít service tham gia (2-3 services). |
| **Saga Orchestration** | Dễ dàng quản lý luồng phức tạp, xử lý rollback (compensation) tập trung tại Orchestrator. | Phải quản lý thêm Orchestrator component, có nguy cơ trở thành monolith thứ hai. | Quy trình nghiệp vụ phức tạp, nhiều bước, cần theo dõi trạng thái rõ ràng. |
| **Transactional Outbox** | Giải quyết hoàn toàn lỗi Dual-write. Đảm bảo ít nhất một lần gửi (At-least-once delivery). | Yêu cầu setup hạ tầng phức tạp (CDC, Kafka, ZooKeeper/KRaft). Cần polling hoặc quét log DB. | Bắt buộc đối với các event-driven microservices có yêu cầu dữ liệu chính xác cao. |

## 7. Best Practices (Thực hành chuẩn)
1. **Thiết kế tính Lũy đẳng (Idempotency):** Vì Outbox/Kafka đảm bảo *At-least-once delivery*, các Consumer có thể nhận lại một message nhiều lần. Các API và Consumer phải xử lý lũy đẳng (kiểm tra `eventId` hoặc `transactionId` đã xử lý chưa trước khi cập nhật dữ liệu).
2. **Chấp nhận Eventual Consistency:** Thiết kế UI/UX theo hướng bất đồng bộ (Ví dụ: "Đơn hàng của bạn đang được xử lý, chúng tôi sẽ thông báo kết quả sau") thay vì cố gắng chờ kết quả ngay lập tức bằng Strong Consistency.
3. **Luôn cung cấp Compensating Transactions:** Trong Saga, mọi bước thay đổi trạng thái hệ thống đều phải có một API đảo ngược (Undo/Compensate) tương ứng (ví dụ: `charge` -> `refund`, `deduct_inventory` -> `restore_inventory`).
4. **Không bao giờ dùng `@Transactional` bọc lấy HTTP/RPC calls:** Tránh Connection Leak và Resource Lock. Giữ các local transaction ngắn và gọn nhất có thể.
