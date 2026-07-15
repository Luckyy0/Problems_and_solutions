# 07 - RabbitMQ Memory Alarm: Khi Producer Bị Chặn Hoàn Toàn

## 1. Problem Context (Bối cảnh Vấn đề)
Trong các hệ thống phân tán sử dụng RabbitMQ làm message broker, một sự cố nghiêm trọng và phổ biến là hiện tượng "Memory Alarm". Sự cố xảy ra khi RabbitMQ tiêu thụ bộ nhớ RAM vượt quá ngưỡng cho phép (được cấu hình qua `vm_memory_high_watermark`, mặc định là 40% tổng RAM hệ thống). Khi chạm ngưỡng này, RabbitMQ ngay lập tức kích hoạt cơ chế bảo vệ bằng cách chặn (block) toàn bộ các kết nối (connections) đang thực hiện việc publish message. Hậu quả là các producer (hệ thống upstream) sẽ bị nghẽn mạch, gây ra lỗi timeout hoặc crash toàn bộ luồng xử lý nghiệp vụ do không thể đẩy message vào queue.

## 2. Problematic Code/Config
Cấu hình mặc định hoặc đoạn code producer không xử lý backpressure thường là nguyên nhân chính:

```ini
# rabbitmq.conf mặc định (hoặc không cấu hình)
vm_memory_high_watermark.relative = 0.4
```

Code Spring Boot Producer thiếu cơ chế timeout hoặc fallback khi bị block:
```java
@Service
public class OrderEventPublisher {
    
    private final RabbitTemplate rabbitTemplate;

    public OrderEventPublisher(RabbitTemplate rabbitTemplate) {
        this.rabbitTemplate = rabbitTemplate;
    }

    public void publishOrder(Order order) {
        // Nếu RabbitMQ bị memory alarm, lời gọi này sẽ bị block mãi mãi 
        // hoặc ném ra AmqpException sau thời gian dài
        rabbitTemplate.convertAndSend("order.exchange", "order.routing.key", order);
    }
}
```

## 3. Root Cause Analysis
Phân tích nguyên nhân cốt lõi gây ra Memory Alarm:
- **Consumer quá chậm (Slow Consumers)**: Tốc độ consume (tiêu thụ) message chậm hơn rất nhiều so với tốc độ publish, dẫn đến lượng lớn message tích tụ trên RAM của RabbitMQ (Message Backlog).
- **Kích thước Message quá lớn (Large Message Payloads)**: Gửi các object cồng kềnh (ví dụ: file đính kèm, chuỗi JSON vài MB) làm cạn kiệt RAM một cách nhanh chóng.
- **Unacknowledged Messages quá lớn**: Consumer lấy message về nhưng bị lỗi (không gửi lại ACK/NACK) hoặc cấu hình `prefetch_count` quá lớn, khiến RabbitMQ vẫn phải giữ message trên RAM để chờ xác nhận.
- **Cấu hình Watermark không phù hợp**: Hệ thống có 64GB RAM nhưng watermark mặc định (0.4) chỉ cho phép sử dụng ~25.6GB, trong khi nhu cầu thực tế cần lưu lượng lớn hơn và server đang hoàn toàn rảnh rỗi.

## 4. Proposed Solutions
1. **Lazy Queues**: Cấu hình queue để ghi message trực tiếp xuống disk thay vì giữ trên RAM.
2. **Tối ưu Prefetch Count & ACK**: Giới hạn số lượng unacked messages mỗi consumer được phép lấy và đảm bảo luôn có cơ chế trả về ACK/NACK.
3. **Cấu hình Publisher Confirms & Timeout**: Thiết lập thời gian chờ tối đa cho producer để tránh treo thread, sử dụng fallback (lưu DB/Redis) khi RabbitMQ bị block.
4. **Điều chỉnh Memory High Watermark**: Tăng ngưỡng giới hạn nếu phần cứng cho phép và không ảnh hưởng đến OS.
5. **Giảm kích thước Payload**: Nén payload hoặc chỉ gửi reference ID qua message broker.

## 5. Solution Implementation
Giải pháp toàn diện kết hợp Lazy Queues (để giải phóng RAM RabbitMQ) và cấu hình lại Producer (để xử lý lỗi khi bị block).

**Bước 1: Chuyển queue sang chế độ Lazy (RabbitMQ 3.12+ mặc định là lazy, với phiên bản cũ hơn):**
```bash
# Áp dụng policy Lazy Queues thông qua CLI
rabbitmqctl set_policy Lazy "^order\." '{"queue-mode":"lazy"}' --apply-to queues
```

**Bước 2: Cấu hình Spring Boot Producer với Timeout và Publisher Confirms:**
```yaml
# application.yml
spring:
  rabbitmq:
    template:
      reply-timeout: 3000 # Timeout sau 3 giây nếu không thể publish
    publisher-confirm-type: correlated
    publisher-returns: true
```

**Bước 3: Implement Fallback trong Producer:**
```java
@Service
@Slf4j
public class ResilientOrderPublisher {

    private final RabbitTemplate rabbitTemplate;
    private final OrderFallbackRepository fallbackRepository;

    public ResilientOrderPublisher(RabbitTemplate rabbitTemplate, OrderFallbackRepository fallbackRepository) {
        this.rabbitTemplate = rabbitTemplate;
        this.fallbackRepository = fallbackRepository;
        
        // Setup ConfirmCallback
        this.rabbitTemplate.setConfirmCallback((correlationData, ack, cause) -> {
            if (!ack) {
                log.error("Failed to publish message. Cause: {}", cause);
                // Xử lý retry hoặc ghi log
            }
        });
    }

    public void publishOrder(Order order) {
        try {
            MessageProperties properties = new MessageProperties();
            properties.setDeliveryMode(MessageDeliveryMode.PERSISTENT);
            Message message = new Message(new ObjectMapper().writeValueAsBytes(order), properties);
            
            // Sẽ throw AmqpException nếu bị block và vượt quá reply-timeout
            rabbitTemplate.send("order.exchange", "order.routing.key", message);
            log.info("Order {} published successfully", order.getId());
        } catch (AmqpException | JsonProcessingException e) {
            log.error("RabbitMQ is blocked or unavailable. Applying fallback for order: {}", order.getId(), e);
            // Fallback: Lưu vào DB để batch job xử lý sau
            fallbackRepository.saveFallbackEvent(order);
        }
    }
}
```

**Bước 4 (Tùy chọn): Điều chỉnh Watermark nếu cần thiết (cẩn trọng):**
```ini
# rabbitmq.conf
# Nâng giới hạn lên 60% RAM thay vì 40% (chỉ khi dedicate server cho RabbitMQ)
vm_memory_high_watermark.relative = 0.6
```

## 6. Trade-offs (Ưu/Nhược điểm)

| Giải pháp | Ưu điểm | Nhược điểm |
|-----------|---------|------------|
| **Lazy Queues** | Giảm thiểu hoàn toàn rủi ro OOM và Memory Alarm. Hỗ trợ hàng triệu message. | Tăng I/O disk (Disk IOPS), làm giảm thông lượng (throughput) khi cần đọc message cũ. |
| **Publisher Timeout & Fallback** | Đảm bảo High Availability cho upstream service. Tránh hiệu ứng domino (Cascading failures). | Phải bảo trì thêm storage phụ (DB/Redis) cho cơ chế fallback và job retry định kỳ. |
| **Tăng Memory Watermark** | Dễ cấu hình, giúp vượt qua các đợt spike traffic ngắn hạn. | Có nguy cơ RabbitMQ crash hoàn toàn do bị OS OOM Killer tiêu diệt nếu dùng cạn RAM. |

## 7. Best Practices (Thực hành chuẩn)
1. **Mặc định sử dụng Lazy Queues** cho các hàng đợi dự kiến có độ trễ tiêu thụ lớn hoặc dung lượng tích lũy khổng lồ (Message Backlog). RabbitMQ 3.12+ đã chuyển đổi hoàn toàn kiến trúc lưu trữ theo hướng ưu tiên disk.
2. **Luôn set `prefetch_count`**: Ở consumer (Spring AMQP), luôn cấu hình `spring.rabbitmq.listener.simple.prefetch` về một con số cụ thể (ví dụ 50 hoặc 100), thay vì để giá trị quá lớn hoặc không giới hạn, ngăn chặn tình trạng unacked messages làm tràn RAM.
3. **Giám sát (Monitoring)**: Tích hợp RabbitMQ Prometheus plugin kết hợp Grafana để đặt cảnh báo chủ động (Alerting) khi Memory usage chạm ngưỡng 30% thay vì đợi đến 40% mới biết.
4. **Dead Letter Exchange (DLX)**: Cấu hình TTL (Time-To-Live) kết hợp với DLX để tự động đẩy các message bị "kẹt" lâu ngày ra khỏi queue chính, giải phóng bộ nhớ.
