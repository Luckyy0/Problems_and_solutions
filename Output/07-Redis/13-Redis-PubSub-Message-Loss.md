# 13. Redis Pub/Sub Message Loss

## 1. Problem Context (Bối cảnh Vấn đề)
Redis Pub/Sub là cơ chế messaging có độ trễ cực thấp (ultra-low latency) được tích hợp sẵn trong Redis. Nó hoạt động theo nguyên tắc "fire-and-forget". Tuy nhiên, một vấn đề phổ biến và nghiêm trọng trong các hệ thống production là việc mất mát tin nhắn (message loss) không thể khôi phục khi sử dụng Redis Pub/Sub, đặc biệt khi mạng không ổn định, subscriber bị crash, hoặc khi tải hệ thống quá cao dẫn đến buffer tràn.

## 2. Problematic Code/Config
Mã nguồn publisher:
```java
@Service
public class MessagePublisher {
    @Autowired
    private RedisTemplate<String, Object> redisTemplate;

    public void publish(String channel, String message) {
        redisTemplate.convertAndSend(channel, message);
    }
}
```

Mã nguồn subscriber:
```java
@Component
public class MessageSubscriber implements MessageListener {
    @Override
    public void onMessage(Message message, byte[] pattern) {
        // Xử lý message tốn thời gian
        processMessage(message.getBody());
    }
}
```

Cấu hình mặc định của Redis `client-output-buffer-limit`:
```text
client-output-buffer-limit pubsub 32mb 8mb 60
```

## 3. Root Cause Analysis
- **Bản chất Fire-and-Forget của Redis Pub/Sub**: Redis Pub/Sub không lưu trữ dữ liệu trên đĩa hay trong bộ nhớ sau khi phát sóng (broadcast). Nếu một subscriber mất kết nối tại thời điểm tin nhắn được publish, tin nhắn đó sẽ vĩnh viễn bị mất. Không có cơ chế lưu trữ và chuyển tiếp (store-and-forward), cũng không có cơ chế xác nhận (acknowledgment).
- **Client Output Buffer Limit**: Redis quản lý hàng đợi xuất (output buffer) cho mỗi client kết nối. Đối với các subscriber, nếu tốc độ tiêu thụ (consume) tin nhắn chậm hơn tốc độ sản xuất (publish), buffer sẽ đầy. Dựa trên cấu hình `client-output-buffer-limit pubsub 32mb 8mb 60`, nếu buffer vượt quá 32MB ngay lập tức, hoặc vượt quá 8MB liên tục trong 60 giây, Redis sẽ ngắt kết nối (force disconnect) subscriber đó để bảo vệ bộ nhớ của chính nó, dẫn đến việc subscriber bỏ lỡ toàn bộ tin nhắn tiếp theo cho đến khi kết nối lại thành công.
- **Không có cơ chế Dead Letter Queue (DLQ)**: Khi subscriber gặp lỗi trong quá trình xử lý tin nhắn, tin nhắn đó không được tự động đưa vào hàng đợi lỗi để xử lý lại.

## 4. Proposed Solutions
- **Chuyển sang sử dụng Redis Streams (Khuyến nghị)**: Redis Streams (Redis >= 5.0) hỗ trợ dữ liệu bền vững (persistence), cơ chế Consumer Groups tương tự Kafka, Consumer Acknowledgments (ACK), và phục hồi dữ liệu bị treo (Pending Entries List).
- **Tăng giới hạn Output Buffer**: Tinh chỉnh lại cấu hình `client-output-buffer-limit pubsub` nếu không thể thay đổi kiến trúc, tuy nhiên đây chỉ là biện pháp tạm thời vì vẫn có rủi ro tràn bộ nhớ Redis.
- **Sử dụng cấu trúc dữ liệu kết hợp (List/ZSet + Pub/Sub)**: Publisher vừa đẩy tin nhắn vào Redis List (để lưu trữ), vừa publish qua Pub/Sub (để báo hiệu). Subscriber nhận tín hiệu từ Pub/Sub và lấy dữ liệu từ List.

## 5. Solution Implementation
Triển khai sử dụng Redis Streams làm giải pháp triệt để:

Publisher sử dụng Redis Streams:
```java
@Service
public class StreamPublisher {
    @Autowired
    private StringRedisTemplate redisTemplate;

    public String publishToStream(String streamKey, Map<String, String> message) {
        RecordId recordId = redisTemplate.opsForStream()
                .add(MapRecord.create(streamKey, message));
        return recordId.getValue();
    }
}
```

Subscriber sử dụng Consumer Group trong Redis Streams:
```java
@Configuration
public class RedisStreamConfig {

    @Autowired
    private StreamListener<String, MapRecord<String, String, String>> streamListener;

    @Bean
    public StreamMessageListenerContainer<String, MapRecord<String, String, String>> streamMessageListenerContainer(RedisConnectionFactory connectionFactory) {
        StreamMessageListenerContainer.StreamMessageListenerContainerOptions<String, MapRecord<String, String, String>> options =
                StreamMessageListenerContainer.StreamMessageListenerContainerOptions
                        .builder()
                        .pollTimeout(Duration.ofMillis(100))
                        .build();

        StreamMessageListenerContainer<String, MapRecord<String, String, String>> container =
                StreamMessageListenerContainer.create(connectionFactory, options);

        // Tạo Consumer Group (nếu chưa tồn tại)
        try {
            connectionFactory.getConnection()
                    .streamCommands()
                    .xGroupCreate("my-stream".getBytes(), "my-group", ReadOffset.from("0-0"), true);
        } catch (RedisSystemException e) {
            // Group đã tồn tại
        }

        container.receive(
                Consumer.from("my-group", "consumer-1"),
                StreamOffset.create("my-stream", ReadOffset.lastConsumed()),
                streamListener
        );

        container.start();
        return container;
    }
}

@Component
public class StreamMessageSubscriber implements StreamListener<String, MapRecord<String, String, String>> {
    @Autowired
    private StringRedisTemplate redisTemplate;

    @Override
    public void onMessage(MapRecord<String, String, String> message) {
        try {
            // Xử lý message
            processMessage(message.getValue());
            
            // Xác nhận (Acknowledge) message đã xử lý thành công
            redisTemplate.opsForStream().acknowledge("my-group", message);
        } catch (Exception e) {
            // Log lỗi, message vẫn nằm trong Pending Entries List (PEL)
            log.error("Lỗi xử lý message: " + message.getId(), e);
        }
    }
    
    private void processMessage(Map<String, String> data) {
        // Business logic here
    }
}
```

## 6. Trade-offs (Ưu/Nhược điểm)

| Tiêu chí | Redis Pub/Sub | Redis Streams | Giải pháp kết hợp (List + Pub/Sub) |
| :--- | :--- | :--- | :--- |
| **Độ tin cậy dữ liệu** | Rất thấp (Mất trắng nếu ngắt kết nối) | Cao (Lưu trữ và phục hồi qua PEL) | Trung bình - Cao |
| **Độ trễ (Latency)** | Cực thấp (<1ms) | Thấp (Vài ms) | Thấp |
| **Tiêu thụ bộ nhớ** | Rất ít (Dữ liệu không lưu lại) | Cao (Phụ thuộc vào chính sách Retention/Eviction) | Trung bình (Dữ liệu bị xóa sau khi lấy) |
| **Mô hình tiêu thụ** | Fan-out (Mọi sub đều nhận) | Hỗ trợ cả Fan-out và Consumer Group | Khó triển khai Consumer Group |
| **Độ phức tạp triển khai**| Thấp | Trung bình | Khá cao (Phải tự quản lý race condition) |

## 7. Best Practices (Thực hành chuẩn)
- **Tránh Redis Pub/Sub cho Dữ Liệu Quan Trọng**: Tuyệt đối không sử dụng Redis Pub/Sub cho các nghiệp vụ yêu cầu tính đảm bảo giao hàng (delivery guarantee) như giao dịch tài chính, thông báo thanh toán.
- **Chuyển dịch sang Redis Streams**: Trong hệ sinh thái Redis hiện tại (>= 5.0), Redis Streams là công cụ tiêu chuẩn để xây dựng hệ thống message queue/event bus nhờ tính năng Consumer Group và ACK.
- **Giới hạn dung lượng Stream (Capping)**: Luôn sử dụng lệnh `XADD` với tham số `MAXLEN` (ví dụ `XADD mystream MAXLEN ~ 10000 * value`) để tránh Stream phình to chiếm hết dung lượng RAM của Redis.
- **Giám sát Pending Entries List (PEL)**: Xây dựng cơ chế chạy nền (background job) sử dụng `XPENDING` và `XCLAIM` để phát hiện, thu hồi và xử lý lại các tin nhắn (messages) bị kẹt do consumer gặp lỗi hoặc crash đột ngột.
