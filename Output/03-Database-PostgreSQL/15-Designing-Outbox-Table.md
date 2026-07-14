# 15. Designing Outbox Table

## 1. Problem Context (Bối cảnh Vấn đề)
Trong kiến trúc Microservices và các hệ thống phân tán, một vấn đề rất phổ biến thường xảy ra khi một service cần vừa thay đổi trạng thái trong cơ sở dữ liệu (Database) vừa phải phát ra một sự kiện (Event) tới Message Broker (như Kafka hoặc RabbitMQ). Ví dụ: Khi người dùng đặt hàng, hệ thống cần lưu thông tin đơn hàng vào PostgreSQL và gửi một thông báo "OrderCreated" lên Kafka để các service khác (Inventory, Notification) xử lý tiếp. Vấn đề nảy sinh khi cố gắng thực hiện hai thao tác này cùng lúc mà không có cơ chế giao dịch phân tán (Distributed Transaction), dẫn đến rủi ro mất đồng bộ dữ liệu (Dual Write Problem).

## 2. Problematic Code/Config
Đoạn mã dưới đây minh họa lỗi kinh điển khi cố gắng ghi dữ liệu vào PostgreSQL và gửi sự kiện tới Kafka trong cùng một phương thức:

```java
@Service
@RequiredArgsConstructor
public class OrderService {
    private final OrderRepository orderRepository;
    private final KafkaTemplate<String, String> kafkaTemplate;

    @Transactional
    public void createOrder(OrderRequest request) {
        // 1. Lưu đơn hàng vào Database (PostgreSQL)
        Order order = new Order(request);
        orderRepository.save(order); 

        // 2. Gửi sự kiện sang Kafka
        String eventPayload = buildEventPayload(order);
        kafkaTemplate.send("order-events", order.getId().toString(), eventPayload);
    }
}
```

## 3. Root Cause Analysis
Vấn đề cốt lõi ở đây là hiện tượng **Dual Write (Ghi kép)** trên hai hệ thống khác biệt không chia sẻ chung một Transaction Manager. Phân tích các kịch bản lỗi:
- **Kịch bản 1 (Kafka lỗi, DB thành công)**: Lệnh `kafkaTemplate.send()` thất bại (do Network timeout, Kafka down). Spring ném ngoại lệ, `@Transactional` của database bị rollback. Dữ liệu nhất quán. (Tuy nhiên, nếu Kafka gửi bất đồng bộ - async, lệnh send không ném lỗi ngay, DB vẫn commit, kết quả là mất sự kiện).
- **Kịch bản 2 (Kafka thành công, DB lỗi)**: Lệnh gửi Kafka thành công, nhưng khi Spring cố gắng commit transaction vào PostgreSQL thì thất bại (do DB deadlock, vi phạm khóa ngoại, hoặc đứt kết nối mạng). Sự kiện đã được đẩy lên Kafka, Consumer nhận được sự kiện xử lý một đơn hàng *không hề tồn tại* trong Database. Hệ thống rơi vào trạng thái bất đồng bộ nghiêm trọng.

Sự thiếu vắng tính ACID xuyên suốt các hệ thống ngoại vi là nguyên nhân khoa học dẫn đến những lỗ hổng Consistency này.

## 4. Proposed Solutions
Để giải quyết bài toán Dual Write, chúng ta có các giải pháp sau:
1. **Two-Phase Commit (2PC) / XA Transactions**: Áp dụng giao dịch phân tán toàn cục. (Không khả thi với Kafka hoặc các Message Broker hiện đại vì làm giảm hiệu năng nghiêm trọng).
2. **Transactional Outbox Pattern**: Sử dụng chính PostgreSQL database làm nơi lưu trữ trung gian cho sự kiện, nằm gọn trong cùng một Local Transaction với thực thể chính. Sau đó, dùng một tiến trình riêng để đẩy dữ liệu từ bảng Outbox sang Kafka.
3. **Event Sourcing**: Chỉ lưu trữ các sự kiện, trạng thái thực thể được tính toán từ các sự kiện này (Thay đổi hoàn toàn kiến trúc, phức tạp).

**Giải pháp tối ưu**: **Transactional Outbox Pattern** kết hợp với Change Data Capture (CDC - như Debezium) hoặc Polling Publisher.

## 5. Solution Implementation
Giải pháp Transactional Outbox Pattern đòi hỏi thiết kế một bảng `outbox_events` trong PostgreSQL và chỉnh sửa lại luồng ghi dữ liệu.

**Bước 1: Thiết kế cấu trúc bảng `outbox_events`**
```sql
CREATE TABLE outbox_events (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    aggregate_type VARCHAR(255) NOT NULL, -- Tên thực thể (e.g., 'Order')
    aggregate_id VARCHAR(255) NOT NULL,   -- ID thực thể (e.g., Order ID)
    type VARCHAR(255) NOT NULL,           -- Loại event (e.g., 'OrderCreated')
    payload JSONB NOT NULL,               -- Nội dung event định dạng JSON
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    status VARCHAR(50) DEFAULT 'PENDING'  -- Trạng thái để Poller xử lý
);

-- Index hỗ trợ Polling Publisher lấy các sự kiện chưa xử lý nhanh chóng
CREATE INDEX idx_outbox_events_status 
ON outbox_events (status, created_at) 
WHERE status = 'PENDING';
```

**Bước 2: Cập nhật mã nguồn Java (Viết vào Outbox cùng Transaction)**
```java
@Service
@RequiredArgsConstructor
public class OrderService {
    private final OrderRepository orderRepository;
    private final OutboxEventRepository outboxRepository;
    private final ObjectMapper objectMapper;

    @Transactional
    public void createOrder(OrderRequest request) throws JsonProcessingException {
        // 1. Lưu thực thể nghiệp vụ (DB Write)
        Order order = new Order(request);
        orderRepository.save(order);

        // 2. Lưu sự kiện vào Outbox Table trong CÙNG MỘT TRANSACTION (DB Write)
        OutboxEvent event = new OutboxEvent();
        event.setAggregateType("Order");
        event.setAggregateId(order.getId().toString());
        event.setType("OrderCreated");
        event.setPayload(objectMapper.writeValueAsString(order));
        event.setStatus("PENDING");
        
        outboxRepository.save(event);
    }
}
```

**Bước 3: Cơ chế đẩy sự kiện sang Message Broker (Polling Publisher)**
```java
@Component
@RequiredArgsConstructor
public class OutboxPoller {
    private final OutboxEventRepository outboxRepository;
    private final KafkaTemplate<String, String> kafkaTemplate;

    @Scheduled(fixedDelayString = "1000") // Chạy mỗi 1 giây
    @Transactional
    public void publishEvents() {
        // Lấy danh sách các sự kiện PENDING và khóa (Lock) để tránh đồng thời
        List<OutboxEvent> events = outboxRepository.findTop100ByStatusOrderByCreatedAtAsc("PENDING");
        
        for (OutboxEvent event : events) {
            // Đẩy sang Kafka
            kafkaTemplate.send("order-events", event.getAggregateId(), event.getPayload());
            // Cập nhật trạng thái
            event.setStatus("PROCESSED");
            outboxRepository.save(event);
        }
    }
}
```
*(Ghi chú: Để Enterprise thực sự, nên thay Poller bằng Debezium đọc trực tiếp WAL từ PostgreSQL).*

## 6. Trade-offs (Ưu/Nhược điểm)

| Giải pháp | Ưu điểm (Pros) | Nhược điểm (Cons) |
|---|---|---|
| **Polling Publisher** | Dễ dàng thiết kế và vận hành. Không phụ thuộc vào tool ngoài. | Lãng phí tài nguyên query DB liên tục. Độ trễ cao (Delay tùy thuộc lịch Polling). Cần xử lý khóa cẩn thận khi scale đa tiến trình (ví dụ dùng `SELECT FOR UPDATE SKIP LOCKED`). |
| **Change Data Capture (Debezium)** | Real-time độ trễ siêu thấp. Không tạo tải truy vấn phụ cho PostgreSQL. Khả năng mở rộng cực tốt. | Cấu hình phức tạp. Phải vận hành thêm Kafka Connect. Phụ thuộc tính năng Logical Decoding (WAL) của PostgreSQL. |
| **Two-Phase Commit (2PC)** | Đảm bảo tính nhất quán dữ liệu (Strong Consistency). | Cực kỳ chậm, lock block DB. Không thiết kế cho cloud-native hoặc microservices scale ngang. |

## 7. Best Practices (Thực hành chuẩn)
Đối với Enterprise Systems sử dụng PostgreSQL, cần tuân thủ nghiêm ngặt các best practices sau cho Outbox Pattern:

1. **Sử dụng CDC (Debezium)**: Khuyến nghị luôn dùng Kafka Connect / Debezium để đọc dữ liệu từ Outbox. Nó parse trực tiếp PostgreSQL WAL (Write-Ahead Log) (sử dụng plugin `pgoutput`), đảm bảo sự kiện không bao giờ bị sót và không tạo gánh nặng đọc cho Database.
2. **Loại bỏ (Purging) dữ liệu Outbox**: Bảng Outbox sẽ phình to rất nhanh. Trong PostgreSQL, việc thường xuyên `INSERT`, `UPDATE` (status) và `DELETE` sẽ sinh ra lượng lớn **Dead Tuples** gây ra hiện tượng Bloat làm chậm truy vấn và Index. Phải cấu hình Autovacuum tích cực hoặc dùng cơ chế Table Partitioning theo ngày/tuần và `DROP PARTITION` các dữ liệu đã xử lý.
3. **Chỉ dùng PENDING Status khi Polling**: Nếu dùng Debezium CDC, **KHÔNG CẦN** cột `status`. Bạn có thể an toàn xóa thẳng bản ghi sau khi Insert trong cùng một transaction (Debezium vẫn bắt được qua WAL). Việc này triệt tiêu hoàn toàn gánh nặng lưu trữ và Bloat cho bảng.
4. **Idempotency (Tính Lũy đẳng) ở Consumer**: Transactional Outbox đảm bảo "At-Least-Once Delivery". Do mạng chập chờn, Consumer ở Kafka có thể nhận một Event hai lần. Consumer buộc phải cài đặt logic Idempotency (lưu ID của event đã xử lý) để tránh nhân đôi giao dịch nghiệp vụ.
5. **Định dạng Payload JSONB**: PostgreSQL xử lý kiểu `JSONB` rất hiệu quả. Đảm bảo cấu trúc payload không quá cồng kềnh để tối ưu dung lượng băng thông bộ nhớ WAL.
