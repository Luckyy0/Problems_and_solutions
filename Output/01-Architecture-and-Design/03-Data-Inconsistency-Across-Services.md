# 03. Data Inconsistency Across Services

## 1. Problem Context (Bối cảnh Vấn đề)
Trong kiến trúc Microservices, mỗi service thường quản lý một cơ sở dữ liệu (database) riêng biệt và biệt lập. Khi một nghiệp vụ kinh doanh yêu cầu thay đổi trạng thái trên nhiều services, hệ thống phải thực hiện ghi dữ liệu trên nhiều database khác nhau (Distributed Transaction). 

Một trường hợp kinh điển là mô hình "Dual Write", trong đó một service vừa phải cập nhật trạng thái vào cơ sở dữ liệu cục bộ (ví dụ: tạo đơn hàng `Order`), vừa phải phát đi một sự kiện (event) tới Message Broker (ví dụ: Kafka) để thông báo cho các services khác (như `Inventory` hoặc `Payment`). Vấn đề xảy ra khi một trong hai thao tác thành công nhưng thao tác kia lại thất bại (do network partition, timeout, hoặc crash system), dẫn đến dữ liệu giữa cơ sở dữ liệu cục bộ và hệ thống Message Broker (hoặc database của service khác) trở nên bất đồng bộ (Data Inconsistency).

## 2. Problematic Code/Config
Đoạn mã dưới đây minh họa lỗi kinh điển khi thực hiện "Dual Write" trong Spring Boot:

```java
@Service
@RequiredArgsConstructor
public class OrderService {

    private final OrderRepository orderRepository;
    private final KafkaTemplate<String, OrderEvent> kafkaTemplate;

    @Transactional
    public void createOrder(OrderRequest request) {
        // 1. Lưu đơn hàng vào database cục bộ
        Order order = new Order();
        order.setCustomerId(request.getCustomerId());
        order.setStatus(OrderStatus.CREATED);
        orderRepository.save(order);

        // 2. Gửi sự kiện qua Kafka cho Inventory Service
        OrderEvent event = new OrderEvent(order.getId(), order.getCustomerId());
        kafkaTemplate.send("order-created-topic", event);
        
        // Vấn đề: Nếu Kafka không khả dụng ở bước 2, transaction database có thể rollback (nếu config Exception đúng).
        // Tuy nhiên, nếu bước 2 thành công nhưng lúc commit transaction vào database gặp lỗi (như Constraint Violation, DB connection drop), message đã gửi đi không thể bị thu hồi khỏi Kafka.
    }
}
```

## 3. Root Cause Analysis
Phân tích nguyên nhân cốt lõi gây ra lỗi bất đồng bộ:
1. **Thiếu Atomic Operations trong hệ phân tán**: Không có cơ chế đảm bảo tính nguyên tử (Atomicity) giữa hai hệ thống lưu trữ độc lập (PostgreSQL và Kafka). Database transaction chỉ quản lý các thao tác SQL cục bộ, nó không có thẩm quyền kiểm soát quá trình commit/rollback của thao tác I/O mạng sang Kafka.
2. **Thứ tự thực hiện (Execution Order)**: 
   - Nếu gọi Kafka sau khi lưu database nhưng trong cùng vòng đời của `@Transactional`, sự kiện bị đẩy đi trước khi dữ liệu thực sự được commit. Nếu tiến trình commit thất bại, Kafka message vẫn tồn tại.
   - Nếu gửi sự kiện sau khi transaction commit hoàn tất (sử dụng `@TransactionalEventListener(phase = TransactionPhase.AFTER_COMMIT)`), nếu bước gửi Kafka thất bại (mạng đứt gãy), sự kiện bị mất hoàn toàn, các service khác sẽ không nhận được thông báo tạo đơn hàng.

## 4. Proposed Solutions
Để giải quyết bài toán Data Inconsistency trong Microservices, các kiến trúc enterprise thường áp dụng một số mẫu thiết kế (Design Patterns) sau:
1. **Transactional Outbox Pattern**: Lưu trữ cả dữ liệu nghiệp vụ và event vào cùng một database cục bộ trong cùng một transaction. Sau đó, một tiến trình nền (Message Relay hoặc CDC - Change Data Capture) sẽ đọc các events từ bảng Outbox và đẩy sang Message Broker một cách đáng tin cậy.
2. **Saga Pattern (Choreography / Orchestration)**: Sử dụng chuỗi các transaction cục bộ có liên kết. Nếu một bước thất bại, phát đi các sự kiện đền bù (Compensating Transactions) để hoàn tác các thay đổi trước đó.
3. **Two-Phase Commit (2PC / XA Transactions)**: Giao thức đảm bảo ACID trên hệ phân tán, nhưng có hiệu năng cực kỳ kém và không phù hợp với kiến trúc Microservices hiện đại (đặc biệt khi dùng NoSQL hay Message Broker không hỗ trợ XA).

Giải pháp ưu việt và thực tế nhất cho mô hình Message-driven là **Transactional Outbox Pattern** kết hợp với **Change Data Capture (CDC)** (ví dụ: Debezium).

## 5. Solution Implementation
Dưới đây là phương pháp triển khai **Transactional Outbox Pattern** sử dụng Spring Boot.

**Bước 1: Thiết kế bảng Outbox trong cơ sở dữ liệu**
Lưu trữ thông tin event cùng với database của Order Service.

```sql
CREATE TABLE orders (
    id UUID PRIMARY KEY,
    customer_id UUID NOT NULL,
    status VARCHAR(50) NOT NULL
);

CREATE TABLE outbox_events (
    id UUID PRIMARY KEY,
    aggregate_type VARCHAR(100) NOT NULL,
    aggregate_id VARCHAR(100) NOT NULL,
    payload JSONB NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT NOW()
);
```

**Bước 2: Sửa đổi logic lưu đồng thời trong cùng Transaction**

```java
@Service
@RequiredArgsConstructor
public class OrderService {

    private final OrderRepository orderRepository;
    private final OutboxEventRepository outboxEventRepository;
    private final ObjectMapper objectMapper;

    @Transactional
    public void createOrder(OrderRequest request) throws JsonProcessingException {
        // 1. Lưu đơn hàng
        Order order = new Order();
        order.setCustomerId(request.getCustomerId());
        order.setStatus(OrderStatus.CREATED);
        orderRepository.save(order);

        // 2. Lưu event vào bảng Outbox
        OrderEvent event = new OrderEvent(order.getId(), order.getCustomerId());
        
        OutboxEvent outboxEvent = new OutboxEvent();
        outboxEvent.setAggregateType("Order");
        outboxEvent.setAggregateId(order.getId().toString());
        outboxEvent.setPayload(objectMapper.writeValueAsString(event));
        
        outboxEventRepository.save(outboxEvent);
        // Vì cả hai thao tác này cùng cập nhật lên cùng 1 DB,
        // Transaction đảm bảo tính Atomicity tuyệt đối: hoặc là lưu cả hai, hoặc không lưu gì.
    }
}
```

**Bước 3: Sử dụng Message Relay (Debezium / Kafka Connect) để đọc bảng Outbox**
Sử dụng công cụ CDC (như Debezium) đọc log của database (Write-Ahead Log trong PostgreSQL hoặc Binlog trong MySQL). Bất cứ khi nào có bản ghi mới chèn vào `outbox_events`, Debezium sẽ tự động bắt lấy và xuất sự kiện đó sang Kafka. Điều này đảm bảo At-Least-Once Delivery.

## 6. Trade-offs (Ưu/Nhược điểm)

| Giải pháp | Ưu điểm | Nhược điểm |
| :--- | :--- | :--- |
| **Outbox Pattern + CDC** | Đảm bảo tính nguyên tử (Atomicity). Không làm chậm transaction của ứng dụng (chỉ ghi database). Rất mạnh mẽ. | Kiến trúc phức tạp. Cần triển khai và bảo trì hệ thống CDC (Debezium/Kafka Connect). Độ trễ (Latency) nhẹ trước khi message vào Kafka. |
| **Saga Pattern** | Linh hoạt, phù hợp quy trình nghiệp vụ dài, nhiều bước. | Phức tạp trong việc code logic rollback (Compensating Transactions). Gỡ lỗi khó khăn. |
| **Polling Outbox Table** | Dễ triển khai, không cần hạ tầng CDC phức tạp (chỉ cần background job). | Hiệu năng kém (quét table liên tục). Rủi ro duplicate message nếu job sập giữa chừng. Không phù hợp scale lớn. |

## 7. Best Practices (Thực hành chuẩn)
1. **Idempotency (Tính luỹ đẳng)**: Bất kỳ khi nào áp dụng hệ thống nhắn tin phân tán, Consumer phải được thiết kế để xử lý luỹ đẳng (Idempotent). Với Outbox Pattern/CDC có khả năng xảy ra trường hợp *At-Least-Once delivery* (gửi trùng lặp message). Consumer cần lưu trạng thái hoặc sử dụng Unique Key của Event ID để bỏ qua các message đã xử lý.
2. **Dọn dẹp bảng Outbox**: Thiết kế tiến trình định kỳ xóa (hoặc chuyển sang dạng Archive) các bản ghi cũ trong bảng Outbox để tránh làm phình to database ảnh hưởng hiệu năng hệ thống. Có thể sử dụng Partitioning trên bảng Outbox dựa vào `created_at`.
3. **Log-based CDC thay vì Polling**: Khuyến nghị áp dụng log-based CDC (như Debezium) thay cho việc dùng Scheduled Worker quét liên tục (polling) trên bảng Outbox để giảm tải cho Database (tránh Disk I/O nặng nề và tránh Table Lock).
