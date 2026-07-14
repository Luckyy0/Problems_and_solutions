# 02 - Service Coupling Problems

## 1. Problem Context (Bối cảnh Vấn đề)
Trong kiến trúc Microservices, mục tiêu cốt lõi là các dịch vụ phải được triển khai, mở rộng và phát triển độc lập (Independent Deployability). Tuy nhiên, một trong những cạm bẫy phổ biến nhất là thiết kế các dịch vụ bị phụ thuộc lẫn nhau quá mức (Tight Coupling).

Vấn đề thường xảy ra khi Service A cần dữ liệu từ Service B để hoàn thành một tác vụ, dẫn đến việc Service A liên tục gọi API đồng bộ (REST/gRPC) sang Service B. Điều này biến Microservices trở thành một hệ thống nguyên khối phân tán (Distributed Monolith) với hiệu năng kém và độ ổn định thấp.

## 2. Problematic Architecture / Code (Kiến trúc/Code gây ra vấn đề)
Giả sử chúng ta có `OrderService` cần lấy thông tin chi tiết của `User` từ `UserService` để kiểm tra điều kiện giảm giá trước khi tạo đơn hàng.

```java
@Service
public class OrderService {
    
    @Autowired
    private RestTemplate restTemplate;

    @Transactional
    public Order createOrder(OrderRequest request) {
        // 1. Gọi đồng bộ sang UserService để lấy thông tin User
        String userApiUrl = "http://user-service/api/users/" + request.getUserId();
        UserDTO user = restTemplate.getForObject(userApiUrl, UserDTO.class);
        
        // 2. Xử lý logic nghiệp vụ phụ thuộc vào dữ liệu của User
        if (user.getMembershipLevel().equals("GOLD")) {
            request.applyDiscount(0.1);
        }
        
        // 3. Lưu Order
        Order order = new Order(request);
        return orderRepository.save(order);
    }
}
```

## 3. Root Cause Analysis (Phân tích nguyên nhân)
Kiến trúc này tạo ra sự liên kết chặt chẽ (Coupling) ở mức Runtime và Data:

- **Cascading Failures (Lỗi dây chuyền):** Nếu `UserService` bị sập hoặc phản hồi chậm, `OrderService` cũng sẽ thất bại hoặc cạn kiệt Thread Pool do phải chờ đợi phản hồi từ HTTP call. Uptime của hệ thống giảm xuống bằng tích Uptime của cả hai dịch vụ.
- **Network Overhead (Chi phí mạng):** Quá trình xử lý một order phải gánh thêm độ trễ (latency) của giao tiếp mạng qua HTTP.
- **Synchronous Blocking:** Việc gọi API đồng bộ khóa Thread của `OrderService` trong suốt quá trình xử lý, làm giảm thông lượng (throughput) của hệ thống.

## 4. Proposed Solutions (Đề xuất giải pháp)

Để giảm thiểu sự phụ thuộc lẫn nhau, chúng ta có thể áp dụng các giải pháp sau:

1. **Local Data Projection (CQRS/Event-Driven):** `OrderService` sao chép và lưu trữ nội bộ những dữ liệu cần thiết từ `UserService` (ví dụ: `membershipLevel`). Dữ liệu này được cập nhật thông qua Kafka Events mỗi khi `UserService` có thay đổi.
2. **Caching qua Redis:** Cache thông tin User vào Redis. `OrderService` sẽ đọc từ Redis thay vì gọi API trực tiếp sang `UserService`.
3. **API Gateway / BFF (Backend for Frontend) Composition:** Đẩy logic lấy dữ liệu lên tầng Gateway. Gateway sẽ gọi đồng thời (parallel) cả hai service nếu cần, giảm tải cho nội bộ service.

## 5. Solution Implementation (Cài đặt giải pháp)

Dưới đây là giải pháp tốt nhất: **Local Data Projection với Kafka**.

**Bước 1:** `UserService` phát Event mỗi khi User thay đổi hạng thẻ.

```java
@Service
public class UserService {
    public void upgradeUser(Long userId, String newLevel) {
        // ... update user in DB ...
        
        // Phát sự kiện lên Kafka
        UserMembershipUpdatedEvent event = new UserMembershipUpdatedEvent(userId, newLevel);
        kafkaTemplate.send("user-membership-topic", event);
    }
}
```

**Bước 2:** `OrderService` lắng nghe Event và lưu bản sao dữ liệu (Local Projection).

```java
@Service
public class OrderLocalUserSyncService {
    @Autowired
    private OrderUserRepository orderUserRepository;

    @KafkaListener(topics = "user-membership-topic")
    public void handleMembershipUpdate(UserMembershipUpdatedEvent event) {
        // Lưu trữ một bản sao (thường là Read-Model) dữ liệu cần thiết vào DB của OrderService
        LocalUser user = orderUserRepository.findById(event.getUserId()).orElse(new LocalUser(event.getUserId()));
        user.setMembershipLevel(event.getNewLevel());
        orderUserRepository.save(user);
    }
}
```

**Bước 3:** `OrderService` sử dụng dữ liệu cục bộ thay vì gọi API.

```java
@Service
public class OrderService {
    @Autowired
    private OrderUserRepository orderUserRepository;

    @Transactional
    public Order createOrder(OrderRequest request) {
        // 1. Truy vấn DB CỤC BỘ với tốc độ cực nhanh, không phụ thuộc mạng
        LocalUser user = orderUserRepository.findById(request.getUserId())
                            .orElseThrow(() -> new UserNotFoundException());
                            
        // 2. Áp dụng discount
        if (user.getMembershipLevel().equals("GOLD")) {
            request.applyDiscount(0.1);
        }
        
        // 3. Lưu Order
        Order order = new Order(request);
        return orderRepository.save(order);
    }
}
```

## 6. Trade-offs (Ưu/Nhược điểm)

| Giải pháp | Ưu điểm | Nhược điểm |
| :--- | :--- | :--- |
| **Local Data Projection (Event-Driven)** | Khử hoàn toàn rủi ro nghẽn mạng. Hai service độc lập hoàn toàn. Thông lượng rất cao. | Dữ liệu bị trùng lặp (Data Duplication). Phải xử lý Eventual Consistency (Tính nhất quán cuối). Tăng chi phí lưu trữ. |
| **Redis Caching** | Triển khai nhanh, giảm tải cho UserService. | Vẫn có rủi ro Cache Miss phải gọi lại API. Redis trở thành SPOF (Single Point of Failure) nếu không cấu hình Cluster. |
| **Direct REST Call** | Code đơn giản, dữ liệu luôn nhất quán tức thời (Strong Consistency). | Liên kết chặt, hiệu năng kém, dễ sập dây chuyền. |

## 7. Best Practices (Thực hành chuẩn)

1. **Share Nothing Architecture:** Các microservices không nên chia sẻ DB và nên hạn chế gọi API đồng bộ để lấy dữ liệu. Nếu một service A cần dữ liệu của B thường xuyên, hãy sao chép dữ liệu đó vào A thông qua Event (CQRS pattern).
2. **Design for Failure (Thiết kế phòng lỗi):** Nếu bắt buộc phải dùng REST/gRPC (như thanh toán cổng bên thứ 3), LUÔN LUÔN phải bọc method đó bằng **Circuit Breaker** (như Resilience4j) và có cơ chế **Fallback**.
3. **Tránh Data Joins qua Mạng:** Nếu bạn thấy mình liên tục gọi REST để lấy dữ liệu ghép (join) với kết quả truy vấn cục bộ, bạn đã xác định sai Bounded Context. Hãy gộp hai service đó lại hoặc cấu trúc lại dữ liệu.
