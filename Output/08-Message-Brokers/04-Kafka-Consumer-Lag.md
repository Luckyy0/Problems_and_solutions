# 04 Kafka Consumer Lag

## 1. Problem Context (Bối cảnh Vấn đề)
Trong các hệ thống phân tán sử dụng Apache Kafka làm message broker, Consumer Lag là độ trễ giữa tin nhắn (message) mới nhất được sản xuất (produced) vào một partition và tin nhắn cuối cùng được tiêu thụ (consumed) bởi consumer group. Khi consumer xử lý tin nhắn chậm hơn tốc độ producer gửi vào topic, lag sẽ tăng dần. Nếu độ trễ vượt quá ngưỡng cho phép, hệ thống có thể gặp các vấn đề nghiêm trọng như: dữ liệu không được cập nhật theo thời gian thực (real-time), timeout từ phía client, và đặc biệt là mất dữ liệu (data loss) nếu thời gian lưu giữ (retention period) của Kafka kết thúc trước khi consumer kịp xử lý. Bối cảnh thường gặp nhất là trong các đợt tăng đột biến lưu lượng (traffic spikes) hoặc khi logic xử lý của consumer chứa các tác vụ tốn thời gian như gọi I/O, truy vấn database chậm, hoặc gọi API bên ngoài (third-party API calls).

## 2. Problematic Code/Config
Dưới đây là một ví dụ về cấu hình và mã nguồn Java Spring Boot cho consumer dễ dẫn đến tình trạng lag:

```java
@Component
public class OrderEventConsumer {

    @KafkaListener(topics = "order-events", groupId = "order-processing-group", concurrency = "1")
    public void consume(ConsumerRecord<String, String> record) {
        // Giả lập tác vụ xử lý IO hoặc Network chậm
        processOrder(record.value());
    }

    private void processOrder(String orderJson) {
        try {
            // Processing mất 500ms cho mỗi message
            Thread.sleep(500);
            // Gọi external API hoặc DB write
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
        }
    }
}
```

Cấu hình `application.yml` đi kèm thiếu tối ưu hóa:

```yaml
spring:
  kafka:
    consumer:
      max-poll-records: 500
      fetch-max-wait: 500
      properties:
        session.timeout.ms: 10000
        heartbeat.interval.ms: 3000
```

## 3. Root Cause Analysis
Phân tích nguyên nhân gốc rễ gây ra consumer lag trong đoạn code và cấu hình trên:
- **Xử lý tuần tự và IO-bound (Synchronous Processing)**: Consumer xử lý từng message một cách đồng bộ. Với thời gian xử lý 500ms mỗi message, một thread chỉ có thể xử lý tối đa 2 message/giây. Nếu producer gửi 100 message/giây, lag sẽ tăng theo cấp số nhân.
- **Concurrency thấp**: Tham số `concurrency = "1"` có nghĩa là chỉ có 1 thread đang đọc từ topic. Dù topic có nhiều partition, consumer cũng không tận dụng được cơ chế phân tán tải.
- **Cấu hình `max.poll.records` không hợp lý so với thời gian xử lý**: Consumer lấy về 500 records trong mỗi lần poll. Với 500ms/record, tổng thời gian để xử lý 500 records là 250 giây. Nếu Kafka không nhận được tín hiệu poll mới trong khoảng thời gian `max.poll.interval.ms` (mặc định là 5 phút - 300000ms), nhưng nếu thời gian xử lý vượt quá mức này, broker sẽ cho rằng consumer đã chết (dead) và thực hiện quá trình Rebalance.
- **Rebalance Storm**: Quá trình Rebalance liên tục xảy ra do consumer không kịp xử lý và không gửi poll lên broker đúng hạn, khiến các consumer khác tạm dừng hoạt động để phân bổ lại partition, càng làm trầm trọng thêm tình trạng lag.

## 4. Proposed Solutions
Để giải quyết bài toán Consumer Lag, có thể áp dụng các giải pháp sau:
1. **Tăng số lượng Partition và Concurrency (Scale out)**: Phân chia topic thành nhiều partition và tăng số lượng thread consumer (concurrency) tương ứng. Đây là cách tiếp cận phổ biến nhất để tăng throughput xử lý song song.
2. **Sử dụng Batch Processing**: Thay vì xử lý từng record một, cấu hình consumer để xử lý theo lô (batch) để giảm chi phí giao tiếp với Database hoặc API bên ngoài (ví dụ: batch insert thay vì insert từng dòng).
3. **Asynchronous Processing với Thread Pool**: Chuyển logic xử lý mất nhiều thời gian sang một Thread Pool riêng biệt bên ngoài main Kafka consumer thread để không block quá trình poll(). (Cần thận trọng với commit offset thủ công để tránh mất dữ liệu).
4. **Tối ưu hóa cấu hình Consumer**: Điều chỉnh các tham số `max.poll.records` và `max.poll.interval.ms` phù hợp với tốc độ xử lý thực tế của ứng dụng.

## 5. Solution Implementation
Dưới đây là giải pháp áp dụng Batch Processing và tăng Concurrency, đồng thời cấu hình lại các tham số cần thiết trong Spring Boot.

**Cập nhật cấu hình (application.yml):**
```yaml
spring:
  kafka:
    listener:
      type: batch # Chuyển sang xử lý theo lô
      concurrency: 5 # Tăng số lượng thread song song bằng số partition
    consumer:
      max-poll-records: 50 # Giảm số lượng record lấy về mỗi lần poll để tránh vượt quá max.poll.interval.ms
      properties:
        max.poll.interval.ms: 300000
        session.timeout.ms: 45000
        heartbeat.interval.ms: 15000
```

**Cập nhật mã nguồn Consumer:**
```java
@Component
public class OptimizedOrderEventConsumer {

    // Xử lý một danh sách message cùng lúc
    @KafkaListener(topics = "order-events", groupId = "order-processing-group")
    public void consumeBatch(List<ConsumerRecord<String, String>> records, Acknowledgment ack) {
        try {
            List<String> orderPayloads = records.stream()
                .map(ConsumerRecord::value)
                .collect(Collectors.toList());
            
            // Xử lý dữ liệu theo lô (Ví dụ: Batch Insert vào Database)
            processOrdersInBatch(orderPayloads);
            
            // Xác nhận thủ công (Manual Commit) sau khi toàn bộ batch thành công
            ack.acknowledge();
        } catch (Exception e) {
            // Xử lý lỗi, có thể đẩy vào Dead Letter Queue (DLQ) để không block consumer
            handleError(records, e);
        }
    }

    private void processOrdersInBatch(List<String> orders) {
        // Thực hiện xử lý theo lô mất ít thời gian hơn so với vòng lặp tuần tự
        // Ví dụ: repository.saveAll(entities);
    }
    
    private void handleError(List<ConsumerRecord<String, String>> records, Exception e) {
        // Logic gửi vào DLQ và log lỗi
    }
}
```

## 6. Trade-offs (Ưu/Nhược điểm)

| Giải pháp | Ưu điểm | Nhược điểm |
| :--- | :--- | :--- |
| **Tăng Partition & Concurrency** | Tăng throughput ngay lập tức một cách tuyến tính. Dễ cấu hình và theo dõi. | Bị giới hạn bởi số lượng partition tối đa hợp lý. Cần cấp thêm tài nguyên CPU/RAM cho consumer. Không giảm được độ trễ gốc của tác vụ IO. |
| **Batch Processing** | Giảm thiểu network rountrip và I/O overhead. Rất hiệu quả khi thao tác với Database. | Tăng độ phức tạp của code. Nếu một message trong batch bị lỗi, việc xử lý retry/rollback có thể gặp khó khăn và dễ bị trùng lặp dữ liệu (duplicate processing). |
| **Async Processing (Thread Pool)** | Không bao giờ bị timeout vòng lặp `poll()`. Tận dụng tối đa tài nguyên server. | Khó quản lý offset (chữ ký Acknowledgment). Nguy cơ cao bị mất dữ liệu (data loss) nếu ứng dụng crash khi message đã lấy khỏi topic nhưng chưa xử lý xong. Cần xây dựng cơ chế giám sát phức tạp. |

## 7. Best Practices (Thực hành chuẩn)
- **Giám sát chặt chẽ (Monitoring)**: Sử dụng các công cụ như Prometheus, Grafana, hoặc Burrow để theo dõi Consumer Lag theo thời gian thực và thiết lập cảnh báo (alert) trước khi lag vượt ngưỡng nguy hiểm.
- **Dead Letter Queue (DLQ)**: Khi một message gặp lỗi không thể xử lý (poison pill), không nên retry vô hạn khiến consumer bị tắc nghẽn (block). Hãy bắt lỗi, đẩy message đó sang topic DLQ và commit offset để đi tiếp.
- **Idempotent Processing (Xử lý lũy đẳng)**: Đảm bảo logic xử lý của consumer là lũy đẳng để khi có sự cố mạng hoặc Rebalance, việc xử lý lại message không làm sai lệch trạng thái hệ thống.
- **Phân tách luồng dữ liệu (Topic Segregation)**: Không nên trộn lẫn các sự kiện yêu cầu xử lý tức thời (real-time, SLA cao) vào chung một topic với các sự kiện cho phép độ trễ cao (batch analytics). Hãy chia thành nhiều topic khác nhau với các consumer độc lập.
- **Cấu hình `max.poll.interval.ms` an toàn**: Tính toán kỹ thời gian tồi tệ nhất (worst-case scenario) để xử lý xong một batch dựa trên `max.poll.records` và cấu hình `max.poll.interval.ms` lớn hơn giá trị đó để tránh Rebalance Storm.
