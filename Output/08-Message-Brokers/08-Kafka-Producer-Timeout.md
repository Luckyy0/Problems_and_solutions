# Chapter 08: Kafka Producer Timeout & Message Loss

## 1. Problem Context (Bối cảnh Vấn đề)
Trong các hệ thống phân tán chịu tải cao (High-throughput), việc sử dụng Apache Kafka làm Message Broker là tiêu chuẩn. Tuy nhiên, khi hệ thống gặp tải đột biến (Spike) hoặc Kafka Cluster đang trải qua quá trình bầu lại Leader (Leader Election) do lỗi mạng hoặc node sập, Kafka Producer thường xuyên ném ra ngoại lệ `TimeoutException`.
Cụ thể, bạn sẽ gặp các lỗi như `Failed to update metadata after 60000 ms` hoặc `Expiring N record(s) for topic: 120000 ms has passed since batch creation`. Nếu không được xử lý đúng đắn, tình trạng timeout này sẽ dẫn đến mất mát dữ liệu nghiêm trọng (Data Loss) hoặc làm treo các luồng (Thread) gọi nếu lập trình viên sử dụng cơ chế chặn (blocking).

## 2. Problematic Code/Config
Đoạn cấu hình và code dưới đây sử dụng thiết lập mặc định hoặc cơ chế gửi bất đồng bộ (fire-and-forget) mà không có hàm phản hồi (callback).

**application.yml (Cấu hình ngây thơ):**
```yaml
spring:
  kafka:
    producer:
      retries: 0 # Không thử lại khi lỗi
      acks: 1    # Chỉ chờ Leader phản hồi
```

**OrderEventPublisher.java:**
```java
@Service
@RequiredArgsConstructor
public class OrderEventPublisher {
    private final KafkaTemplate<String, OrderEvent> kafkaTemplate;

    public void publish(OrderEvent event) {
        // Anti-pattern: Bắn và quên (Fire-and-forget) không có callback xử lý lỗi
        // Hoặc sử dụng kafkaTemplate.send().get() gây block thread vô thời hạn nếu không set timeout.
        kafkaTemplate.send("order-events", event.getId(), event); 
    }
}
```

## 3. Root Cause Analysis
Phân tích nguyên nhân cốt lõi gây ra lỗi Timeout và mất thông điệp:
- Khi phương thức `send()` được gọi, các bản ghi (records) không được gửi thẳng tới Broker ngay mà được đưa vào một bộ đệm trong bộ nhớ gọi là `RecordAccumulator`.
- Vấn đề Timeout xảy ra do các giới hạn thời gian sau bị vượt quá:
  - **`max.block.ms` (Mặc định 60s)**: Bị ném ra khi không thể lấy được Metadata (ví dụ Kafka down) hoặc khi bộ đệm bộ nhớ bị đầy (buffer full). Producer thread sẽ bị block tối đa 60 giây trước khi bắn ra lỗi.
  - **`request.timeout.ms` (Mặc định 30s)**: Thời gian tối đa Producer đợi Broker phản hồi sau khi gói tin đã thực sự được gửi đi.
  - **`delivery.timeout.ms` (Mặc định 120s)**: Tổng thời gian tối đa để gửi một bản ghi tính từ lúc nó được đưa vào mẻ (batch), bao gồm cả thời gian thử lại (retries). Khi hết 120s mà vẫn chưa gửi thành công, lỗi Expiring records sẽ xảy ra.
- Việc đặt `retries=0` hoặc không xử lý lỗi trong Callback khi `TimeoutException` xảy ra sẽ khiến dữ liệu biến mất trong im lặng từ RAM, dẫn tới mất dữ liệu hoàn toàn (Silent Data Loss).

## 4. Proposed Solutions
Để khắc phục hoàn toàn vấn đề này, chúng ta cần:
1. **Tinh chỉnh các tham số Timeout và Retries (Tuning Configs)**: Cấu hình lại các biến môi trường để Producer kiên nhẫn hơn hoặc báo lỗi sớm hơn tùy chiến lược.
2. **Sử dụng Asynchronous Send kèm Callbacks**: Bắt ngoại lệ và có phương án dự phòng (Fallback) khi timeout thất bại.
3. **Áp dụng Mẫu Outbox (Outbox Pattern) hoặc Hàng đợi lỗi (Dead Letter Queue - DLQ)**: Đảm bảo không mất dữ liệu bằng cách ghi vào Database hoặc lưu trữ tạm thời khi Kafka không khả dụng.

## 5. Solution Implementation
Dưới đây là cấu hình và mã nguồn chuẩn mức doanh nghiệp để giải quyết lỗi.

**application.yml (Enterprise Config):**
```yaml
spring:
  kafka:
    producer:
      acks: all # Đảm bảo Leader và mọi Replicas đồng bộ
      retries: 2147483647 # MAX_INT: Dựa vào delivery.timeout.ms để giới hạn thay vì đếm số lần
      properties:
        delivery.timeout.ms: 120000 # 2 phút tối đa cho vòng đời của 1 message
        request.timeout.ms: 30000
        retry.backoff.ms: 500       # Chờ 500ms trước mỗi lần retry
        max.block.ms: 60000         # Block tối đa 60s khi buffer đầy
        enable.idempotence: true    # Chống trùng lặp tin nhắn (Exactly-once semantics)
```

**ResilientKafkaProducer.java:**
```java
@Slf4j
@Service
@RequiredArgsConstructor
public class ResilientKafkaProducer {

    private final KafkaTemplate<String, OrderEvent> kafkaTemplate;

    public void publishWithCallback(OrderEvent event) {
        CompletableFuture<SendResult<String, OrderEvent>> future = 
            kafkaTemplate.send("order-events", event.getId(), event);

        future.whenComplete((result, ex) -> {
            if (ex == null) {
                // Success path
                RecordMetadata metadata = result.getRecordMetadata();
                log.debug("Gửi thành công tới partition {}: offset {}", 
                    metadata.partition(), metadata.offset());
            } else {
                // Failure path: Xử lý timeout hoặc network error
                log.error("Lỗi khi gửi thông điệp cho orderId {}: {}", 
                    event.getId(), ex.getMessage());
                
                // Fallback action: Lưu lại vào DB (Outbox Pattern) để Retry sau bằng Cronjob
                saveToOutboxForLaterRetry(event, ex);
            }
        });
    }

    private void saveToOutboxForLaterRetry(OrderEvent event, Throwable ex) {
        // Code lưu event xuống bảng outbox_events trong PostgreSQL
        log.info("Đã lưu sự kiện orderId {} vào Outbox Table.", event.getId());
    }
}
```

## 6. Trade-offs (Ưu/Nhược điểm)

| Chiến lược | Ưu điểm (Pros) | Nhược điểm (Cons) |
|---|---|---|
| **Fire-and-forget (Bắn và quên)** | Throughput cao nhất, độ trễ (latency) thấp nhất. Code đơn giản. | Mất dữ liệu (Data Loss) khi timeout, khó trace log lỗi, thiếu độ tin cậy. |
| **Async Callback + Outbox Pattern** | Không chặn (block) thread gọi. Đảm bảo Không mất dữ liệu (Zero Data Loss). | Tăng độ phức tạp kiến trúc, cần thêm tiến trình Cronjob hoặc CDC để đọc bảng Outbox. |
| **Sync (Dùng `future.get()`)** | Cực kỳ dễ implement. Đảm bảo dữ liệu được xử lý tuần tự chặn. | Giảm Throughput nghiêm trọng. Nguy cơ cạn kiệt luồng (Thread Starvation) nếu Kafka chậm. |
| **Tăng quá cao `delivery.timeout.ms`** | Cho phép cụm Kafka có thời gian dài để phục hồi (recover). | Có thể gây quá tải bộ nhớ (OOM) do bộ đệm `RecordAccumulator` bị đầy khi hệ thống gián đoạn lâu. |

## 7. Best Practices (Thực hành chuẩn)
- **Luôn bắt ngoại lệ Asynchronous**: Tuyệt đối không gọi `send()` mà bỏ qua kết quả trả về. Hãy luôn đính kèm một `Callback` (sử dụng `whenComplete` trong Java 11+) để ghi Log lỗi chi tiết.
- **Bật tính năng Idempotent Producer**: Luôn cấu hình `enable.idempotence=true` và `acks=all` cho các dịch vụ cốt lõi (như Thanh toán, Đơn hàng) nhằm đảm bảo hệ thống không mất dữ liệu hay bị gửi đúp (Duplicate) ngay cả khi có Timeout và Retry.
- **Không đặt số lần thử lại cố định (Retries Limit)**: Đặt `retries` thành tối đa (`MAX_INT`) và để cấu hình thời gian `delivery.timeout.ms` quyết định khi nào cần loại bỏ (drop) message.
- **Giám sát (Monitoring)**: Cần thiết lập các dashboard (Prometheus, Grafana) để theo dõi các metric thiết yếu của Producer như `record-error-rate`, `record-send-rate`, và đặc biệt là `bufferpool-wait-time` để phát hiện sớm dấu hiệu mạng tắc nghẽn hoặc Kafka quá tải.
