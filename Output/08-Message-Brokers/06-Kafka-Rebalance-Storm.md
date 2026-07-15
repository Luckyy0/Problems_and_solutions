# 06: Kafka Rebalance Storm

## 1. Problem Context (Bối cảnh Vấn đề)
Trong các hệ thống phân tán sử dụng Apache Kafka, "Kafka Rebalance Storm" (cơn bão tái cân bằng) xảy ra khi một Consumer Group liên tục kích hoạt quá trình tái cân bổ (rebalance) các partition giữa các consumers. Quá trình rebalance yêu cầu tất cả các consumer trong group phải tạm dừng việc tiêu thụ dữ liệu (hiệu ứng stop-the-world). Khi hiện tượng này lặp đi lặp lại liên tục, hệ thống sẽ bị treo, thông lượng (throughput) giảm về mức tiệm cận không, và độ trễ tiêu thụ (consumer lag) tăng vọt, gây tê liệt dòng xử lý dữ liệu thời gian thực.

## 2. Problematic Code/Config
Đoạn mã sau minh họa việc xử lý một khối lượng dữ liệu mất nhiều thời gian, kết hợp với cấu hình mặc định không phù hợp gây ra Rebalance Storm.

```java
// Spring Boot Kafka Consumer Configuration (Problematic)
@Component
public class PaymentKafkaConsumer {

    @KafkaListener(topics = "payment-events", groupId = "payment-processor-group")
    public void processPayment(ConsumerRecord<String, String> record) {
        // Giả lập xử lý nghiệp vụ I/O bound mất nhiều thời gian (ví dụ: 6 phút)
        processPaymentSlowly(record.value()); 
    }
}
```

```yaml
# application.yml (Cấu hình mặc định tiềm ẩn rủi ro)
spring:
  kafka:
    consumer:
      max-poll-records: 500
      properties:
        max.poll.interval.ms: 300000 # 5 phút
        session.timeout.ms: 10000
        heartbeat.interval.ms: 3000
```

## 3. Root Cause Analysis
Hiện tượng Rebalance Storm phát sinh chủ yếu do vi phạm các ràng buộc về "liveness" (tính sống còn) của Kafka:
- **Vượt quá `max.poll.interval.ms`**: Trong cấu hình trên, consumer lấy về tối đa 500 bản ghi mỗi lần gọi hàm `poll()`. Nếu mỗi bản ghi mất quá nhiều thời gian xử lý, tổng thời gian để xử lý hết lô dữ liệu có thể vượt quá giới hạn 5 phút (`max.poll.interval.ms`). Khi vòng lặp tiêu thụ không thể gọi `poll()` kịp thời, Broker (Group Coordinator) sẽ đánh giá consumer đó đã chết hoặc bị kẹt, và tự động loại nó khỏi Consumer Group, từ đó kích hoạt Rebalance.
- **Vòng lặp Rebalance Vô tận**: Sau khi bị loại khỏi group, consumer vẫn tiếp tục xử lý nốt phần dữ liệu cũ. Khi hoàn thành và gọi lại hàm `poll()`, Broker nhận thấy consumer này không còn nằm trong danh sách nhóm, nên bắt buộc nó gửi yêu cầu JoinGroup lại. Việc gia nhập lại này tiếp tục kích hoạt một đợt Rebalance mới, tạo thành cơn bão không có điểm dừng.
- **Giao tiếp Heartbeat gián đoạn**: Nếu tiến trình xử lý gặp phải hiện tượng dọn rác (Stop-The-World Garbage Collection Pauses) kéo dài hoặc cạn kiệt tài nguyên CPU, luồng gửi heartbeat ngầm có thể không gửi tín hiệu kịp trong khoảng `session.timeout.ms` (10 giây), khiến Broker lầm tưởng node mạng bị đứt và lại tiến hành Rebalance.

## 4. Proposed Solutions
Để triệt tiêu hoàn toàn Rebalance Storm, cần áp dụng các kỹ thuật sau:
1. **Tối ưu hóa thời gian xử lý và Cấu hình Polling**: Giảm mạnh `max.poll.records` và tăng `max.poll.interval.ms` để đảm bảo consumer luôn kịp gọi `poll()` trước khi hết hạn.
2. **Xử lý Bất đồng bộ (Asynchronous Processing)**: Tách luồng gọi `poll()` khỏi luồng thực thi nghiệp vụ (business logic) bằng cách đẩy message vào Thread Pool. Điều này giải phóng luồng chính để nó liên tục giao tiếp với Broker.
3. **Quản lý Offset Thủ công (Manual Acknowledgment)**: Khi dùng xử lý bất đồng bộ, tính năng tự động commit của Kafka không còn an toàn. Bắt buộc phải chuyển sang commit thủ công sau khi nghiệp vụ hoàn tất.
4. **Kích hoạt Static Membership**: Cấu hình thuộc tính `group.instance.id` để ngăn chặn Rebalance khi thực hiện khởi động lại hoặc triển khai (rolling updates), giúp Broker nhận diện consumer cũ dựa trên ID tĩnh thay vì cấp mới.

## 5. Solution Implementation
Dưới đây là mã nguồn khắc phục vấn đề bằng cách áp dụng Static Membership, tinh chỉnh thời gian timeout và tách luồng xử lý bất đồng bộ.

```yaml
# application.yml (Cấu hình tối ưu Enterprise)
spring:
  kafka:
    consumer:
      enable-auto-commit: false # Vô hiệu hóa auto-commit
      max-poll-records: 50 # Giảm lượng dữ liệu kéo về mỗi batch
      properties:
        max.poll.interval.ms: 600000 # Nới lỏng thời gian xử lý tối đa lên 10 phút
        session.timeout.ms: 30000 # Tăng để tránh false-positive do mạng chập chờn hoặc GC pause
        heartbeat.interval.ms: 10000 # Bằng 1/3 session.timeout.ms
        group.instance.id: ${HOSTNAME:payment-processor-node-1} # Static Membership
    listener:
      ack-mode: MANUAL_IMMEDIATE # Xác nhận offset ngay sau khi gọi acknowledge()
```

```java
// PaymentKafkaConsumer.java
@Component
@Slf4j
public class PaymentKafkaConsumer {

    // Thread pool chuyên dụng cho tác vụ I/O bound
    private final ExecutorService executorService = Executors.newFixedThreadPool(20);

    @KafkaListener(topics = "payment-events", groupId = "payment-processor-group")
    public void processPayment(ConsumerRecord<String, String> record, Acknowledgment acknowledgment) {
        // Chuyển việc xử lý nặng sang luồng khác, giải phóng luồng Kafka Listener
        executorService.submit(() -> {
            try {
                // Thực thi logic nghiệp vụ phức tạp
                processPaymentLogic(record.value());
                
                // Đánh dấu hoàn thành để xác nhận offset với Broker một cách an toàn
                acknowledgment.acknowledge();
            } catch (Exception e) {
                log.error("Lỗi khi xử lý message {}: {}", record.key(), e.getMessage());
                // Triển khai logic Dead Letter Queue (DLQ) để lưu trữ lỗi
            }
        });
    }

    private void processPaymentLogic(String payload) {
        // Enterprise business logic...
    }
}
```

## 6. Trade-offs (Ưu/Nhược điểm)

| Giải pháp Kiến trúc | Ưu điểm (Pros) | Nhược điểm (Cons) | Khi nào sử dụng |
| --- | --- | --- | --- |
| **Tối ưu hóa `max.poll.records` / `interval.ms`** | Đơn giản, không phải thay đổi kiến trúc mã nguồn. Dễ triển khai nhanh. | Không tối ưu throughput tổng thể, rủi cấu rủi ro tăng độ trễ (lag) nếu TPS đầu vào lớn. | Các nghiệp vụ đồng bộ đơn giản, tải ổn định và thời gian xử lý có thể đoán trước. |
| **Xử lý Bất đồng bộ (Thread Pool)** | Thông lượng xử lý cao nhất, cách ly hoàn toàn lỗi timeout khỏi Kafka broker. | Quản lý vòng đời tiến trình, commit offset thủ công phức tạp. Nguy cơ trùng lặp thông điệp (Duplicate Processing). | Các hệ thống Enterprise I/O bound, cần thông lượng dữ liệu cao và chịu tải lớn. |
| **Static Membership (`group.instance.id`)** | Loại bỏ tối đa Rebalance khi deploy, rolling restart (bảo trì không downtime). | Chậm phát hiện khi node sập thực sự (phải đợi hết `session.timeout.ms`). | Môi trường triển khai Kubernetes/Docker có tần suất cập nhật liên tục. |

## 7. Best Practices (Thực hành chuẩn)
1. **Thiết kế Idempotent (Tính lũy đẳng)**: Khi Rebalance xảy ra, việc tiêu thụ lại cùng một thông điệp là khó tránh khỏi (At-least-once delivery). Toàn bộ hệ thống cơ sở dữ liệu hoặc xử lý downstream phải thiết kế cơ chế lũy đẳng để chống trùng lặp (dùng Unique ID trên DB hoặc khóa Redis).
2. **Dead Letter Queue (DLQ)**: Bắt buộc áp dụng DLQ cho các thông điệp liên tục thất bại hoặc vượt quá thời gian xử lý (poison pills), tránh việc một thông điệp kẹt làm nghẽn toàn bộ partition.
3. **Giám sát Metric Cảnh báo (Monitoring/Alerting)**: Đo lường các chỉ số cốt lõi từ `KafkaConsumer` như `records-lag-max`, `poll-idle-ratio-avg`, `join-rate`, và `sync-rate`. Nếu chỉ số `join-rate` (tần suất tham gia nhóm) cao liên tục, chứng tỏ Rebalance Storm đang manh nha diễn ra.
4. **Phân bổ cấu hình Heap Size**: Tránh để JVM gây ra lỗi Stop-The-World kéo dài, hãy chuyển đổi sang các Garbage Collector hiện đại như G1GC hoặc ZGC và cấu hình tham số `-XX:MaxGCPauseMillis` nghiêm ngặt.
