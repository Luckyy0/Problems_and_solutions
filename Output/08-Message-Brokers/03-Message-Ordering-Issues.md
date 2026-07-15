# Chapter 03: Message Ordering Issues (Vấn đề thứ tự tin nhắn)

## 1. Problem Context (Bối cảnh Vấn đề)
Trong các hệ thống phân tán sử dụng Message Broker như Apache Kafka hoặc RabbitMQ, việc đảm bảo thứ tự của các tin nhắn (messages) là một yêu cầu cực kỳ quan trọng đối với một số nghiệp vụ cụ thể. Ví dụ, trong một hệ thống thương mại điện tử, các sự kiện của một đơn hàng (Order) như `ORDER_CREATED`, `PAYMENT_PROCESSED`, `ORDER_SHIPPED` phải được xử lý theo đúng trình tự. Nếu `ORDER_SHIPPED` được xử lý trước `ORDER_CREATED`, hệ thống sẽ rơi vào trạng thái không nhất quán (inconsistent state), gây ra lỗi nghiêm trọng về dữ liệu và logic nghiệp vụ.

## 2. Problematic Code/Config
Khi cấu hình Kafka Producer không đúng hoặc sử dụng nhiều partitions mà không có partition key, thứ tự tin nhắn sẽ không được đảm bảo.

```java
// Problematic Kafka Producer Configuration in Spring Boot
@Bean
public ProducerFactory<String, String> producerFactory() {
    Map<String, Object> configProps = new HashMap<>();
    configProps.put(ProducerConfig.BOOTSTRAP_SERVERS_CONFIG, "localhost:9092");
    configProps.put(ProducerConfig.KEY_SERIALIZER_CLASS_CONFIG, StringSerializer.class);
    configProps.put(ProducerConfig.VALUE_SERIALIZER_CLASS_CONFIG, StringSerializer.class);
    
    // Gửi tin nhắn có thể bị thay đổi thứ tự do retry
    configProps.put(ProducerConfig.RETRIES_CONFIG, 3);
    configProps.put(ProducerConfig.MAX_IN_FLIGHT_REQUESTS_PER_CONNECTION, 5); 
    
    return new DefaultKafkaProducerFactory<>(configProps);
}

// Gửi tin nhắn không có Key
kafkaTemplate.send("order-events-topic", "{\"orderId\": \"123\", \"event\": \"ORDER_CREATED\"}");
kafkaTemplate.send("order-events-topic", "{\"orderId\": \"123\", \"event\": \"PAYMENT_PROCESSED\"}");
```

## 3. Root Cause Analysis
Có hai nguyên nhân chính dẫn đến việc mất thứ tự tin nhắn:
1. **Phân bổ vào nhiều Partitions mà không có Key (Partitioning without Key)**: Trong Kafka, thứ tự chỉ được đảm bảo trong phạm vi một Partition duy nhất. Khi Producer gửi tin nhắn mà không chỉ định `Key`, Kafka sẽ sử dụng thuật toán Round-Robin hoặc Sticky Partitioning để phân phối tin nhắn đều trên tất cả các partitions của topic. Do đó, các sự kiện của cùng một thực thể (ví dụ: cùng một `orderId`) có thể rơi vào các partitions khác nhau và được tiêu thụ (consume) bởi các consumers khác nhau một cách đồng thời (concurrently), dẫn đến sai lệch thứ tự xử lý.
2. **Cấu hình In-Flight Requests và Retries (In-Flight Requests and Retries)**: Nếu `MAX_IN_FLIGHT_REQUESTS_PER_CONNECTION` được thiết lập lớn hơn 1 (mặc định là 5) và có lỗi mạng xảy ra khiến batch thứ nhất thất bại nhưng batch thứ hai lại thành công, batch thứ nhất sẽ được retry và ghi vào Kafka sau batch thứ hai. Điều này làm đảo lộn hoàn toàn thứ tự các tin nhắn đã gửi.

## 4. Proposed Solutions
1. **Sử dụng Message Key (Partition Key)**: Luôn gắn Key (ví dụ: `orderId` hoặc `userId`) cho các tin nhắn cần đảm bảo thứ tự. Kafka sẽ hash Key này và đảm bảo tất cả các tin nhắn có cùng Key luôn được đưa vào cùng một partition.
2. **Cấu hình Producer để đảm bảo thứ tự khi Retry**: 
   - Thiết lập `MAX_IN_FLIGHT_REQUESTS_PER_CONNECTION = 1` (đối với các phiên bản Kafka cũ).
   - Kích hoạt **Idempotent Producer** bằng cách set `ENABLE_IDEMPOTENCE_CONFIG = true`, điều này cho phép `MAX_IN_FLIGHT_REQUESTS_PER_CONNECTION` lên tới 5 mà vẫn đảm bảo thứ tự và tránh trùng lặp tin nhắn.
3. **Consumer song song an toàn**: Nếu consumer lấy dữ liệu từ một partition nhưng sử dụng Thread Pool xử lý song song, thứ tự lại bị phá vỡ. Cần phải phân nhóm tin nhắn theo Key tại phía Consumer nếu muốn xử lý song song đa luồng.

## 5. Solution Implementation
Dưới đây là cấu hình Spring Boot để đảm bảo thứ tự tin nhắn sử dụng Idempotent Producer và gửi tin nhắn kèm Key.

```java
// Correct Kafka Producer Configuration in Spring Boot
@Bean
public ProducerFactory<String, String> producerFactory() {
    Map<String, Object> configProps = new HashMap<>();
    configProps.put(ProducerConfig.BOOTSTRAP_SERVERS_CONFIG, "localhost:9092");
    configProps.put(ProducerConfig.KEY_SERIALIZER_CLASS_CONFIG, StringSerializer.class);
    configProps.put(ProducerConfig.VALUE_SERIALIZER_CLASS_CONFIG, StringSerializer.class);
    
    // Đảm bảo tính tuần tự và tránh trùng lặp (Idempotent Producer)
    configProps.put(ProducerConfig.ENABLE_IDEMPOTENCE_CONFIG, true);
    // Khi Idempotence = true, retries tự động set lớn (thường là Integer.MAX_VALUE)
    configProps.put(ProducerConfig.ACKS_CONFIG, "all"); 
    configProps.put(ProducerConfig.MAX_IN_FLIGHT_REQUESTS_PER_CONNECTION, 5); // An toàn nếu idempotence=true
    
    return new DefaultKafkaProducerFactory<>(configProps);
}

@Service
public class OrderEventPublisher {
    
    private final KafkaTemplate<String, String> kafkaTemplate;

    public OrderEventPublisher(KafkaTemplate<String, String> kafkaTemplate) {
        this.kafkaTemplate = kafkaTemplate;
    }

    public void publishOrderEvent(String orderId, String eventPayload) {
        // Luôn sử dụng orderId làm Key để đảm bảo cùng partition
        ProducerRecord<String, String> record = new ProducerRecord<>(
            "order-events-topic", 
            orderId, // Message Key
            eventPayload
        );
        kafkaTemplate.send(record);
    }
}
```

## 6. Trade-offs (Ưu/Nhược điểm)

| Giải pháp | Ưu điểm | Nhược điểm |
| --- | --- | --- |
| **Sử dụng Message Key (Partitioning)** | Dễ cấu hình, đảm bảo tính tuần tự một cách tự nhiên theo đặc thù thiết kế của Kafka. | Có nguy cơ dẫn đến **Hot Partition** nếu một số Key có lượng giao dịch quá lớn so với các Key khác. |
| **Bật Idempotent Producer** | Vừa giữ được thứ tự khi xảy ra retry, vừa tối ưu hiệu suất vì cho phép max in-flight requests > 1. | Yêu cầu `acks=all`, làm tăng độ trễ (latency) ghi do phải chờ các replicas đồng bộ dữ liệu. |
| **Chỉ dùng 1 Partition cho toàn Topic** | Thứ tự tuyệt đối (Strict Ordering) toàn cục (Global Ordering) trên toàn bộ topic. | Hoàn toàn không thể mở rộng (scale-out) khả năng consume và produce, hiệu năng cực thấp (throughput bottleneck). |

## 7. Best Practices (Thực hành chuẩn)
- **Local Ordering (Thứ tự cục bộ) thay vì Global Ordering**: Trong hệ thống enterprise, hiếm khi cần thứ tự tuyệt đối trên quy mô toàn hệ thống. Hãy chỉ đảm bảo thứ tự cho các thực thể cụ thể (dựa vào `Entity ID` làm Message Key).
- **Idempotent Consumer**: Ngay cả khi Broker đã đảm bảo thứ tự, các sự cố mạng vẫn có thể gây ra hiện tượng *at-least-once delivery* (gửi trùng lặp). Consumer phải được thiết kế để xử lý lặp (Idempotent) thông qua việc kiểm tra trạng thái trong Database trước khi cập nhật.
- **Concurrency ở cấp Consumer**: Khi một Kafka Consumer poll một batch từ một partition, nếu muốn xử lý đa luồng (multi-threading) để tăng tốc, không được chia việc ngẫu nhiên cho các threads. Phải sử dụng bộ định tuyến nội bộ (như hash-based dispatcher) để đẩy các task có chung Key vào chung một single-thread Queue (ví dụ sử dụng Project Reactor hoặc bộ điều phối actor model).
