# Chapter 09: Synchronous vs Asynchronous Communication

## 1. Problem Context (Bối cảnh Vấn đề)
Trong kiến trúc vi dịch vụ (Microservices Architecture), giao tiếp đồng bộ (Synchronous Communication) thông qua các giao thức như HTTP/REST hoặc gRPC thường được sử dụng làm phương thức mặc định để các dịch vụ tương tác với nhau. Vấn đề phát sinh khi một luồng nghiệp vụ đơn lẻ (ví dụ: đăng ký tài khoản người dùng) đòi hỏi sự tham gia của nhiều dịch vụ khác nhau (User Service, Email Service, Notification Service, Billing Service) theo một chuỗi phản ứng dây chuyền.
Khi số lượng dịch vụ tăng lên, giao tiếp đồng bộ dẫn đến các hậu quả nghiêm trọng:
- **Độ trễ gia tăng (Increased Latency):** Thời gian phản hồi tổng thể bằng tổng thời gian phản hồi của tất cả các dịch vụ tham gia.
- **Lỗi dây chuyền (Cascading Failures):** Nếu một dịch vụ ở cuối chuỗi bị chậm (bottleneck) hoặc sập (down), toàn bộ request bị treo hoặc thất bại.
- **Tính liên kết chặt chẽ (Tight Coupling):** Các dịch vụ phải biết rõ về API của nhau, gây khó khăn cho việc nâng cấp và mở rộng độc lập.

## 2. Problematic Code/Config
Đoạn code Java/Spring Boot dưới đây minh họa việc sử dụng `RestTemplate` để gọi các dịch vụ đồng bộ trong luồng đăng ký người dùng:

```java
@Service
public class UserRegistrationService {

    private final UserRepository userRepository;
    private final RestTemplate restTemplate;

    public UserRegistrationService(UserRepository userRepository, RestTemplate restTemplate) {
        this.userRepository = userRepository;
        this.restTemplate = restTemplate;
    }

    @Transactional
    public User registerUser(UserDto userDto) {
        // 1. Lưu user vào database
        User user = new User(userDto.getUsername(), userDto.getEmail());
        userRepository.save(user);

        // 2. Gọi đồng bộ Email Service
        ResponseEntity<String> emailResponse = restTemplate.postForEntity(
            "http://email-service/api/emails/welcome", user, String.class);
            
        // 3. Gọi đồng bộ Billing Service
        ResponseEntity<String> billingResponse = restTemplate.postForEntity(
            "http://billing-service/api/billing/init", user, String.class);

        // 4. Gọi đồng bộ Notification Service
        ResponseEntity<String> notifResponse = restTemplate.postForEntity(
            "http://notification-service/api/notifications/sms", user, String.class);

        return user;
    }
}
```

## 3. Root Cause Analysis
Phân tích khoa học nguyên nhân gây ra lỗi và hạn chế trong thiết kế trên:
- **Thread Blocking (Nghẽn luồng xử lý):** Khi gọi `restTemplate.postForEntity`, luồng (thread) hiện tại của Tomcat/Undertow bị block hoàn toàn (chuyển sang trạng thái `WAITING`) để chờ I/O mạng từ các dịch vụ khác. Nếu `email-service` chậm, số lượng thread bị block sẽ tăng vọt, dẫn đến cạn kiệt Thread Pool (Thread Pool Exhaustion) và dịch vụ đăng ký sẽ từ chối các request mới.
- **Distributed Transaction Complexity (Phức tạp trong giao dịch phân tán):** An toàn dữ liệu (Data Consistency) không được đảm bảo. Nếu `billing-service` thành công nhưng `notification-service` thất bại (ném ra ngoại lệ), Spring `@Transactional` chỉ có thể rollback dữ liệu ở cơ sở dữ liệu nội bộ (`userRepository`), nhưng không thể tự động thu hồi (rollback) các thao tác đã gửi qua mạng tới `email-service` và `billing-service`.
- **Availability Degradation (Suy giảm tính khả dụng):** Tính khả dụng của hệ thống (Availability) được tính bằng tích của tính khả dụng của từng thành phần. Giả sử mỗi dịch vụ có độ tin cậy là 99.9%, độ tin cậy tổng thể của luồng đăng ký là 99.9% * 99.9% * 99.9% * 99.9% ≈ 99.6%. Càng nhiều dịch vụ tham gia, hệ thống càng dễ gặp sự cố.

## 4. Proposed Solutions
Để khắc phục vấn đề trên, có các hướng tiếp cận sau:
1. **Sử dụng Circuit Breaker (Resilience4j) cho giao tiếp đồng bộ:** Chặn lỗi dây chuyền và trả về phản hồi mặc định (fallback) khi một dịch vụ phụ thuộc bị lỗi. Tuy nhiên, cách này không giải quyết được vấn đề trễ mạng và nghẽn luồng gốc.
2. **Chuyển sang Giao tiếp Bất đồng bộ (Asynchronous Communication) bằng Message Broker (Kafka/RabbitMQ):** Tách rời (Decoupling) dịch vụ sản xuất và dịch vụ tiêu thụ, biến mô hình gọi đồng bộ thành Event-Driven Architecture (Kiến trúc hướng sự kiện).
3. **Mô hình Outbox Pattern kết hợp Asynchronous:** Lưu sự kiện (event) vào cơ sở dữ liệu cùng một transaction với nghiệp vụ chính, sau đó có một tiến trình (worker) gửi bất đồng bộ sự kiện vào Message Broker để đảm bảo At-Least-Once Delivery.

## 5. Solution Implementation
Áp dụng giải pháp **Event-Driven Architecture với Kafka** kết hợp với **Outbox Pattern** để giải quyết triệt để lỗi.

**Bước 1:** Thay vì gọi REST trực tiếp, hệ thống xuất bản một sự kiện `UserRegisteredEvent`.

```java
@Service
public class UserRegistrationService {

    private final UserRepository userRepository;
    private final KafkaTemplate<String, UserRegisteredEvent> kafkaTemplate;

    public UserRegistrationService(UserRepository userRepository, 
                                   KafkaTemplate<String, UserRegisteredEvent> kafkaTemplate) {
        this.userRepository = userRepository;
        this.kafkaTemplate = kafkaTemplate;
    }

    @Transactional
    public User registerUser(UserDto userDto) {
        // 1. Lưu user vào database (Local Transaction)
        User user = new User(userDto.getUsername(), userDto.getEmail());
        userRepository.save(user);

        // 2. Xuất bản sự kiện bất đồng bộ vào Kafka (Fire and Forget)
        UserRegisteredEvent event = new UserRegisteredEvent(user.getId(), user.getEmail());
        
        // Cần kết hợp Outbox Pattern ở thực tế để đảm bảo Consistency nếu Kafka down, 
        // nhưng ở mức cơ bản, ta gửi trực tiếp vào Topic "user-registration-events"
        kafkaTemplate.send("user-registration-events", user.getId().toString(), event);

        return user; // Trả về ngay lập tức cho client
    }
}
```

**Bước 2:** Các dịch vụ tiêu thụ (Email, Billing) sẽ lắng nghe (Listen) sự kiện này.

```java
// Trong Email Service
@Service
public class EmailEventListener {

    @KafkaListener(topics = "user-registration-events", groupId = "email-service-group")
    public void handleUserRegistrationEvent(UserRegisteredEvent event) {
        // Xử lý gửi email độc lập
        sendWelcomeEmail(event.getEmail());
    }
}

// Trong Billing Service
@Service
public class BillingEventListener {

    @KafkaListener(topics = "user-registration-events", groupId = "billing-service-group")
    public void handleUserRegistrationEvent(UserRegisteredEvent event) {
        // Xử lý khởi tạo billing account độc lập
        initializeBillingAccount(event.getUserId());
    }
}
```

## 6. Trade-offs (Ưu/Nhược điểm)

| Tiêu chí | Giao tiếp Đồng bộ (REST/HTTP) | Giao tiếp Bất đồng bộ (Kafka/Event-Driven) |
| :--- | :--- | :--- |
| **Độ trễ (Latency)** | Cao (cộng dồn thời gian của tất cả dịch vụ) | Thấp (chỉ tốn thời gian xử lý cục bộ và publish event) |
| **Tính liên kết (Coupling)** | Cao (tightly coupled), cần biết API endpoint | Thấp (loosely coupled), chỉ phụ thuộc vào Event Schema |
| **Xử lý lỗi (Error Handling)**| Lỗi dây chuyền, cần triển khai Circuit Breaker | Lỗi cục bộ, Retry dễ dàng thông qua Dead Letter Queue (DLQ) |
| **Độ phức tạp hệ thống** | Thấp, dễ debug và tracing | Cao, yêu cầu quản lý Broker, Message Ordering và Idempotency |
| **Tính nhất quán (Consistency)**| Thường là ACID (nếu 2PC) hoặc không đảm bảo | Eventual Consistency (Nhất quán cuối), cần xử lý dữ liệu trễ |

## 7. Best Practices (Thực hành chuẩn)
Khuyến nghị Enterprise khi áp dụng mô hình Asynchronous Communication:
1. **Idempotent Consumers (Consumer có tính lũy đẳng):** Trong môi trường phân tán, các sự kiện có thể được gửi nhiều lần (At-Least-Once Delivery). Mọi Consumer phải được thiết kế Idempotent để xử lý trùng lặp an toàn (ví dụ: kiểm tra `eventId` đã được xử lý chưa trước khi gửi email).
2. **Transactional Outbox Pattern:** Tuyệt đối không gọi `kafkaTemplate.send()` trực tiếp sau `repository.save()` trong cùng một method Spring `@Transactional`. Nếu Kafka chậm, nó sẽ block DB connection. Nếu Kafka ném lỗi, DB rollback nhưng event đã bị đẩy đi (nếu send trước), hoặc DB commit thành công nhưng service sập trước khi kịp send message. Cần ghi Message vào bảng `Outbox` cùng một transaction với dữ liệu nghiệp vụ, dùng Debezium hoặc Polling để chuyển Message từ bảng `Outbox` sang Kafka.
3. **Dead Letter Queue (DLQ):** Mọi Consumer đều phải có cơ chế đẩy message lỗi không thể xử lý sau N lần retry sang một DLQ (ví dụ: `email-service-dlq`) để điều tra thủ công (manual investigation) và phát lại (replay).
4. **Distributed Tracing:** Bắt buộc áp dụng OpenTelemetry hoặc Jaeger. Đính kèm `traceId` vào Header của Kafka Message để theo dõi toàn bộ vòng đời của yêu cầu qua các dịch vụ bất đồng bộ.
