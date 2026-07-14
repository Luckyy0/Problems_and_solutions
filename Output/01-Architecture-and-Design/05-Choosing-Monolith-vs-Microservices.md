# Chương 5: Chọn Monolith hay Microservices (Choosing Monolith vs Microservices)

## 1. Problem Context (Bối cảnh Vấn đề)
Các startup hoặc team mới thường có xu hướng chọn ngay Microservices khi bắt đầu một dự án mới vì bị ảnh hưởng bởi trào lưu công nghệ (Hype Driven Development). Tuy nhiên, sau một thời gian, hệ thống trở nên quá phức tạp, chi phí hạ tầng (infrastructure cost) tăng vọt, và việc triển khai (deployment) hoặc gỡ lỗi (debugging) trở thành ác mộng. Ngược lại, một số hệ thống lớn vẫn giữ thiết kế Monolith (nguyên khối) dù tải tăng gấp nhiều lần, dẫn đến việc khó mở rộng (scale) và các team giẫm chân lên nhau khi release. Vấn đề cốt lõi là việc lựa chọn kiến trúc không dựa trên đặc thù bài toán nghiệp vụ, kích thước đội ngũ (team size), và ranh giới nghiệp vụ (bounded contexts).

## 2. Problematic Code/Config
Cấu trúc gây ra vấn đề trong hệ thống "Microservices sinh non" (Premature Microservices):

```yaml
# docker-compose.yml của một startup chỉ có 3 backend developer
version: '3.8'
services:
  user-service:
    image: myapp/user-service:latest
    ports: ["8081:8081"]
  product-service:
    image: myapp/product-service:latest
    ports: ["8082:8082"]
  order-service:
    image: myapp/order-service:latest
    ports: ["8083:8083"]
  payment-service:
    image: myapp/payment-service:latest
    ports: ["8084:8084"]
  notification-service:
    image: myapp/notification-service:latest
    ports: ["8085:8085"]
  api-gateway:
    image: myapp/api-gateway:latest
    ports: ["8080:8080"]
  # Cần thêm Service Discovery (Eureka/Consul), Config Server, Distributed Tracing...
  # Quá nhiều overhead cho một team nhỏ.
```

Trái lại, cấu trúc của một Monolith khổng lồ (Big Ball of Mud):

```java
// UserService.java - Tích hợp chặt chẽ các domain không liên quan
@Service
public class UserService {
    @Autowired private UserRepository userRepo;
    @Autowired private OrderRepository orderRepo; // Vi phạm ranh giới (boundary)
    @Autowired private PaymentGateway paymentGateway;

    @Transactional
    public void createUserAndProcessInitialOrder(UserDto userDto, OrderDto orderDto) {
        // Business logic hỗn độn (spaghetti code)
        User user = userRepo.save(new User(userDto));
        Order order = new Order(orderDto, user.getId());
        orderRepo.save(order);
        paymentGateway.charge(user, order.getTotal());
    }
}
```

## 3. Root Cause Analysis
1. **Conway's Law (Định luật Conway)**: "Hệ thống phần mềm phản ánh cấu trúc giao tiếp của tổ chức tạo ra nó". Một team nhỏ 3-5 người xây dựng Microservices sẽ gặp khó khăn vì chi phí giao tiếp giữa các service vượt quá lợi ích mang lại.
2. **Distributed System Fallacies (Sự ngụy biện về hệ thống phân tán)**: Mạng không đáng tin cậy, độ trễ không bằng không, băng thông không phải vô hạn. Gọi hàm nội bộ (in-process call) trong Monolith chỉ tốn vài nano-giây, trong khi network call qua HTTP/gRPC tốn vài mili-giây và có thể bị rớt (timeout, network partition).
3. **Data Consistency**: Monolith sử dụng Local ACID transaction dễ dàng. Microservices đòi hỏi Distributed Transactions (Saga, 2PC) cực kỳ phức tạp để duy trì tính nhất quán cuối cùng (Eventual Consistency).
4. **Deployment & Observability Overhead**: Khó khăn trong việc theo dõi luồng request (Distributed Tracing), quản lý logs tập trung, và CI/CD pipelines phức tạp.

## 4. Proposed Solutions
- **Giải pháp 1: Modular Monolith (Khuyến nghị cho khởi đầu)**: Xây dựng trong một codebase, deploy dưới dạng một process duy nhất, nhưng mã nguồn được chia thành các module độc lập theo Bounded Context (Domain-Driven Design).
- **Giải pháp 2: Microservices Architecture**: Áp dụng khi hệ thống thực sự cần mở rộng độc lập từng phần (independent scalability), team size đã lớn (vượt qua giới hạn "Two-Pizza Team"), và domain đã được hiểu rõ.
- **Giải pháp 3: Trích xuất Dần Dần (Strangler Fig Pattern)**: Bắt đầu với Monolith, sau đó tách riêng những phần chịu tải cao hoặc có vòng đời phát triển khác biệt ra thành các Microservice.

## 5. Solution Implementation
Triển khai **Modular Monolith** bằng Spring Modulith. Các module tương tác với nhau thông qua events thay vì gọi trực tiếp (direct method calls), giúp chuẩn bị sẵn sàng cho việc tách thành Microservices trong tương lai.

```java
// Module User: Xử lý nghiệp vụ User và phát ra Event
package com.myapp.user;

@Service
public class UserService {
    private final UserRepository userRepo;
    private final ApplicationEventPublisher events;

    public UserService(UserRepository userRepo, ApplicationEventPublisher events) {
        this.userRepo = userRepo;
        this.events = events;
    }

    @Transactional
    public User createUser(UserDto dto) {
        User user = userRepo.save(new User(dto));
        // Phát event thay vì gọi trực tiếp Order/Payment service
        events.publishEvent(new UserCreatedEvent(user.getId(), user.getEmail()));
        return user;
    }
}

// Module Notification: Lắng nghe Event từ Module User một cách bất đồng bộ
package com.myapp.notification;

@Component
public class NotificationEventListener {
    
    @Async
    @TransactionalEventListener(phase = TransactionPhase.AFTER_COMMIT)
    public void onUserCreated(UserCreatedEvent event) {
        // Gửi email chào mừng. Tách biệt hoàn toàn khỏi transaction của UserService
        sendWelcomeEmail(event.getEmail());
    }
    
    private void sendWelcomeEmail(String email) {
        // logic gửi email
    }
}
```

```xml
<!-- pom.xml sử dụng Spring Modulith để kiểm tra ranh giới kiến trúc (Architectural Boundaries) -->
<dependency>
    <groupId>org.springframework.experimental</groupId>
    <artifactId>spring-modulith-starter-core</artifactId>
</dependency>
<dependency>
    <groupId>org.springframework.experimental</groupId>
    <artifactId>spring-modulith-starter-test</artifactId>
    <scope>test</scope>
</dependency>
```

```java
// Test để đảm bảo không module nào vi phạm dependency
@SpringBootTest
class ModulithApplicationTests {
    @Test
    void verifyModulithStructure() {
        ApplicationModules modules = ApplicationModules.of(MyApplication.class);
        modules.verify(); // Fail nếu Module A gọi trực tiếp code nội bộ (internal) của Module B
    }
}
```

## 6. Trade-offs (Ưu/Nhược điểm)

| Kiến trúc | Ưu điểm | Nhược điểm | Use Case Phù hợp |
|-----------|----------|-------------|------------------|
| **Monolith Truyền Thống** | Dễ phát triển, test và deploy ban đầu; Không có độ trễ mạng giữa các module. | Dễ trở thành "Spaghetti Code"; Rủi ro "một lỗi làm sập toàn bộ hệ thống". | Dự án nhỏ, POC (Proof of Concept), deadline gấp. |
| **Modular Monolith** | Cấu trúc code rõ ràng; Dễ dàng refactor; Không chịu overhead của mạng/hạ tầng. | Vẫn phải deploy toàn bộ (all-or-nothing); Không thể scale độc lập từng module. | Startups, các dự án enterprise vừa/lớn, domain chưa thực sự rõ ràng. |
| **Microservices** | Triển khai độc lập; Scale độc lập từng service; Cho phép sử dụng nhiều ngôn ngữ (Polyglot). | Cực kỳ phức tạp về hạ tầng (K8s, Service Mesh); Đau đầu với Distributed Data. | Hệ thống quy mô cực lớn (Netflix, Uber), có nhiều team phát triển song song. |

## 7. Best Practices (Thực hành chuẩn)
1. **"Monolith First" Strategy**: Theo lời khuyên của Martin Fowler, hãy bắt đầu với Monolith (tốt nhất là Modular Monolith) để hiểu rõ Domain. Chỉ chuyển sang Microservices khi Monolith trở thành nút thắt cổ chai (bottleneck) về sự phát triển hoặc hiệu năng.
2. **Domain-Driven Design (DDD)**: Luôn xác định đúng Bounded Context trước khi thiết kế API hoặc Database. Nếu hai domain liên tục chia sẻ chung bảng Database và thay đổi cùng nhau, chúng nên thuộc về một Service/Module.
3. **Database per Service/Module**: Ngay cả trong Modular Monolith, hãy phân tách Database schema theo module để tránh "Shared Database Integration". 
4. **Strangler Fig Pattern**: Khi chuyển đổi từ Monolith sang Microservices, hãy làm từng phần nhỏ. Intercept các request tại API Gateway và định tuyến dần sang dịch vụ mới thay vì đập đi xây lại (Big Bang Rewrite).
