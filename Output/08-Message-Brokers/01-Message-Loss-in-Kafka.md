# 01. Message Loss in Kafka

## 1. Problem Context (Bối cảnh Vấn đề)
Trong các hệ thống phân tán sử dụng Apache Kafka, mất mát tin nhắn (Message Loss) là một vấn đề nghiêm trọng khi dữ liệu giao dịch hoặc sự kiện quan trọng không được ghi nhận. Vấn đề này thường xuất hiện dưới điều kiện tải cao, sự cố mạng, hoặc khi cấu hình hệ thống không đồng bộ giữa tốc độ sản xuất và tiêu thụ tin nhắn.

## 2. Problematic Code/Config
Cấu hình mặc định hoặc cấu hình thiếu an toàn của Producer và Consumer thường là nguyên nhân chính gây mất tin nhắn:

```java
// Problematic Producer Config
Properties producerProps = new Properties();
producerProps.put("bootstrap.servers", "localhost:9092");
producerProps.put("acks", "1"); // Chỉ đợi leader xác nhận
producerProps.put("retries", "0"); // Không thử lại khi lỗi

// Problematic Consumer Config
Properties consumerProps = new Properties();
consumerProps.put("bootstrap.servers", "localhost:9092");
consumerProps.put("enable.auto.commit", "true"); // Tự động commit offset
consumerProps.put("auto.commit.interval.ms", "1000");
```

## 3. Root Cause Analysis
- **Acks = 1**: Khi Producer nhận được xác nhận từ Leader nhưng Leader gặp sự cố trước khi dữ liệu được sao chép sang các Follower, tin nhắn sẽ bị mất nếu một Follower chưa đồng bộ kịp lên làm Leader mới.
- **Retries = 0**: Các lỗi tạm thời (Transient Errors) như network partition sẽ khiến tin nhắn bị loại bỏ ngay lập tức mà không có cơ chế phục hồi.
- **Enable Auto Commit = True**: Consumer sẽ tự động commit offset vào một khoảng thời gian cố định. Nếu ứng dụng crash trong khi đang xử lý bản ghi mà offset đã được commit, các bản ghi đó sẽ không bao giờ được xử lý lại, dẫn đến mất dữ liệu từ góc độ ứng dụng.
- **Unclean Leader Election**: Khi broker cho phép một follower chưa đồng bộ đầy đủ (out-of-sync) lên làm Leader, các tin nhắn chưa được sao chép sẽ bị mất vĩnh viễn.

## 4. Proposed Solutions
1. **Sử dụng Acks = all (hoặc -1)**: Đảm bảo tất cả các in-sync replicas (ISR) đã nhận được dữ liệu trước khi báo thành công cho Producer.
2. **Cấu hình Retries và Delivery Timeout**: Bật cơ chế tự động thử lại khi có lỗi mạng tạm thời.
3. **Vô hiệu hóa Auto Commit**: Consumer phải quản lý việc commit offset một cách thủ công (Manual Commit) sau khi tin nhắn đã được xử lý thành công.
4. **Cấu hình Broker an toàn**: Đảm bảo `min.insync.replicas >= 2` và `unclean.leader.election.enable = false`.

## 5. Solution Implementation
Cấu hình an toàn cho hệ thống ở mức Enterprise, kết hợp Spring Boot / Java Kafka:

**Broker Configuration (`server.properties`):**
```properties
min.insync.replicas=2
unclean.leader.election.enable=false
replication.factor=3
```

**Safe Producer Configuration:**
```java
Properties producerProps = new Properties();
producerProps.put(ProducerConfig.BOOTSTRAP_SERVERS_CONFIG, "localhost:9092");
producerProps.put(ProducerConfig.ACKS_CONFIG, "all"); // Đảm bảo mọi bản sao đều có dữ liệu
producerProps.put(ProducerConfig.RETRIES_CONFIG, Integer.MAX_VALUE);
producerProps.put(ProducerConfig.DELIVERY_TIMEOUT_MS_CONFIG, 120000); // 2 phút chờ
producerProps.put(ProducerConfig.ENABLE_IDEMPOTENCE_CONFIG, "true"); // Tránh trùng lặp tin nhắn khi retries
```

**Safe Consumer Configuration:**
```java
Properties consumerProps = new Properties();
consumerProps.put(ConsumerConfig.BOOTSTRAP_SERVERS_CONFIG, "localhost:9092");
consumerProps.put(ConsumerConfig.ENABLE_AUTO_COMMIT_CONFIG, "false"); // Tắt tự động commit
consumerProps.put(ConsumerConfig.AUTO_OFFSET_RESET_CONFIG, "earliest");

KafkaConsumer<String, String> consumer = new KafkaConsumer<>(consumerProps);
consumer.subscribe(Collections.singletonList("my-topic"));

try {
    while (true) {
        ConsumerRecords<String, String> records = consumer.poll(Duration.ofMillis(100));
        for (ConsumerRecord<String, String> record : records) {
            // Process the message (Xử lý tin nhắn)
            processRecord(record);
        }
        // Commit đồng bộ sau khi toàn bộ batch được xử lý thành công
        if (!records.isEmpty()) {
            consumer.commitSync();
        }
    }
} finally {
    consumer.close();
}
```

## 6. Trade-offs (Ưu/Nhược điểm)

| Giải pháp | Ưu điểm (Pros) | Nhược điểm (Cons) |
|---|---|---|
| `acks=all` + `min.insync.replicas=2` | Đảm bảo tính nhất quán và không mất dữ liệu ngay cả khi 1 broker chết. | Giảm Throughput (thông lượng) của Producer, tăng Latency do phải chờ nhiều node xác nhận. |
| Vô hiệu hóa `auto.commit` | Tránh mất dữ liệu khi Consumer gặp sự cố trong lúc xử lý tin nhắn. | Tăng độ phức tạp của code. Nguy cơ xử lý trùng lặp (Duplicate processing) nếu commit thất bại. |
| Bật tính năng `idempotence` | Không bị trùng lặp dữ liệu do cơ chế retry của Producer tạo ra. | Tạo ra một chút overhead nhỏ cho CPU và bộ nhớ để lưu giữ trạng thái Sequence Number. |

## 7. Best Practices (Thực hành chuẩn)
- Luôn sử dụng `acks=all` kết hợp với `min.insync.replicas` lớn hơn 1 (thường là 2) để cân bằng giữa sự an toàn và hiệu năng.
- Xử lý tin nhắn ở Consumer phải đảm bảo tính lũy đẳng (Idempotent), vì khi tự quản lý offset và hệ thống crash, một số tin nhắn có thể được giao lại (At-least-once delivery).
- Thiết lập cảnh báo (Monitoring & Alerting) trên chỉ số `UnderReplicatedPartitions` để phát hiện sớm các rủi ro liên quan đến sự đồng bộ của cụm Kafka.
