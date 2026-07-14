# Chapter 16: Scalability Patterns - Solving Stateful Service Bottlenecks

## 1. Problem Context (Bối cảnh Vấn đề)
Trong các hệ thống phân tán, một vấn đề phổ biến cản trở khả năng mở rộng (scalability) là việc lưu trữ trạng thái (state) ngay trong bộ nhớ của application server. 
Ví dụ, một hệ thống thương mại điện tử (E-Commerce) lưu trữ giỏ hàng và phiên đăng nhập (session) của người dùng trong `HttpSession`. Khi có sự kiện Flash Sale, lượng truy cập tăng đột biến. Đội ngũ kỹ thuật thực hiện mở rộng ngang (horizontal scaling) bằng cách thêm nhiều server đằng sau một Load Balancer. Tuy nhiên, người dùng liên tục báo lỗi mất giỏ hàng hoặc bị văng khỏi hệ thống vì các request tiếp theo của họ được Load Balancer điều hướng tới một server khác không chứa dữ liệu session ban đầu.

## 2. Problematic Code/Config
Cấu hình ứng dụng Spring Boot mặc định lưu session trong RAM:

```java
@RestController
@RequestMapping("/cart")
public class CartController {

    @PostMapping("/add")
    public ResponseEntity<String> addToCart(@RequestParam String itemId, HttpSession session) {
        // Anti-pattern: Lưu trạng thái vào in-memory session của JVM
        List<String> cart = (List<String>) session.getAttribute("cart");
        if (cart == null) {
            cart = new ArrayList<>();
        }
        cart.add(itemId);
        session.setAttribute("cart", cart);
        return ResponseEntity.ok("Item added to cart");
    }
}
```

Cấu hình Nginx Load Balancer sử dụng Round-Robin mặc định:
```nginx
upstream backend_servers {
    server backend1.example.com;
    server backend2.example.com;
}

server {
    listen 80;
    location / {
        proxy_pass http://backend_servers;
    }
}
```

## 3. Root Cause Analysis
Việc không thể mở rộng hệ thống một cách trơn tru bắt nguồn từ sự vi phạm nguyên tắc "Stateless Architecture":
- **Stateful Server (Máy chủ mang trạng thái)**: `HttpSession` mặc định của Java/Spring được lưu trữ trực tiếp trên bộ nhớ (Heap Memory) của máy ảo JVM. Dữ liệu này bị cô lập và không được đồng bộ với các node khác trong cluster.
- **Load Balancing Mismatch**: Thuật toán Round-Robin phân phối request đồng đều đến tất cả các node. Request đầu tiên lưu giỏ hàng ở `backend1`. Request thứ hai (thanh toán) bị chuyển sang `backend2`. Tại `backend2`, `HttpSession` hoàn toàn trống rỗng, dẫn đến việc mất phiên đăng nhập và dữ liệu.
- **Điểm yếu của Sticky Session**: Mặc dù Load Balancer có thể cấu hình Sticky Session (gắn chặt một user với một node), điều này làm mất cân bằng tải trầm trọng khi có node bị crash (dữ liệu bốc hơi) hoặc khi hệ thống tự động thu hẹp (scale-in).

## 4. Proposed Solutions
Để giải quyết bài toán Scalability cho trạng thái ứng dụng, có 3 giải pháp kiến trúc chính:
1. **Sticky Session ở Load Balancer**: Dùng cookie định tuyến request của một người dùng về đúng server cũ. (Không khuyến nghị cho hệ thống lớn).
2. **Externalized/Distributed Session State**: Đẩy toàn bộ trạng thái phiên ra một hệ thống lưu trữ phân tán có tốc độ cực cao, thường là In-Memory Cache như Redis hoặc Memcached.
3. **Stateless JWT & Client-side State**: Sử dụng JSON Web Token (JWT) cho xác thực và lưu trữ giỏ hàng dưới Client-side hoặc lưu trực tiếp vào Database thông qua API không trạng thái.

## 5. Solution Implementation
Giải pháp tốt nhất cho Enterprise là **Distributed Session State** sử dụng Spring Session kết hợp với Redis.

**Bước 1**: Thêm dependencies vào `pom.xml`:
```xml
<dependency>
    <groupId>org.springframework.boot</groupId>
    <artifactId>spring-boot-starter-data-redis</artifactId>
</dependency>
<dependency>
    <groupId>org.springframework.session</groupId>
    <artifactId>spring-session-data-redis</artifactId>
</dependency>
```

**Bước 2**: Cấu hình kết nối Redis trong `application.yml`:
```yaml
spring:
  redis:
    host: redis-cluster.internal
    port: 6379
  session:
    store-type: redis # Kích hoạt việc đưa HttpSession vào Redis
    redis:
      namespace: ecom:session
      flush-mode: on_save
```

**Bước 3**: Enable Spring Session Redis bằng annotation:
```java
@Configuration
@EnableRedisHttpSession(maxInactiveIntervalInSeconds = 3600)
public class RedisSessionConfig {
    // Spring Boot tự động cấu hình RedisConnectionFactory 
    // và thiết lập SessionRepository bean đằng sau hậu trường.
}
```
Lúc này, toàn bộ code tại `CartController` có thể giữ nguyên. Spring sẽ tự động chặn (intercept) các lời gọi tới `HttpSession` và thao tác trực tiếp lên Redis. Bất kỳ node nào trong cluster cũng sẽ truy cập chung một cụm Redis, đảm bảo tính đồng nhất của session.

## 6. Trade-offs (Ưu/Nhược điểm)

| Giải pháp | Ưu điểm | Nhược điểm | Use Case |
|---|---|---|---|
| **Sticky Session** | Dễ triển khai, không cần sửa đổi code, không cần hạ tầng thêm. | Lỗi khi node chết (Data Loss), mất cân bằng tải (Hotspot). | Hệ thống legacy không thể sửa đổi code. |
| **Distributed Cache (Redis)** | Khả năng mở rộng ngang hoàn hảo, node crash không mất dữ liệu, tải phân bố đều. | Cần quản lý thêm cụm Redis, độ trễ mạng (Network Latency) nhỏ. | Ứng dụng Enterprise, E-commerce có traffic lớn. |
| **Stateless (JWT)** | Hoàn toàn phi trạng thái ở Backend, siêu mở rộng, tiết kiệm RAM server. | Payload lớn dần, khó thu hồi token (Revoke/Blacklist) ngay lập tức. | Microservices API, Mobile Backend. |

## 7. Best Practices (Thực hành chuẩn)
1. **Luôn tuân thủ The Twelve-Factor App**: Treat backend processes as stateless and share-nothing. Bất kỳ trạng thái nào cần thiết kế lưu trữ ở hệ thống dịch vụ hỗ trợ (Backing Services như Redis, PostgreSQL).
2. **Thiết kế Auto-scaling an toàn**: Việc sử dụng Distributed Session State (như Redis) là điều kiện kiên quyết (prerequisite) để áp dụng Auto-scaling (EC2 Auto Scaling Group hoặc Kubernetes HPA). Các node có thể bị kill bất cứ lúc nào mà không ảnh hưởng tới trải nghiệm người dùng.
3. **Cấu hình High Availability (HA) cho Redis**: Redis trở thành Single Point of Failure (SPOF) cho hệ thống xác thực. Cần triển khai Redis Sentinel hoặc Redis Cluster để đảm bảo tính chịu lỗi (Fault Tolerance) cực cao cho phân hệ lưu session.
