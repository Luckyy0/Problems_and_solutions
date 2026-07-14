# 15. Designing for High Availability

## 1. Problem Context (Bối cảnh Vấn đề)
Trong các hệ thống phân tán và ứng dụng quy mô lớn, tính sẵn sàng cao (High Availability - HA) là một yêu cầu bắt buộc. Vấn đề thường gặp là khi hệ thống được thiết kế với các điểm yếu chí mạng (Single Point of Failure - SPOF). Khi một thành phần duy nhất (như một server ứng dụng, một database instance, hoặc một network switch) gặp sự cố, toàn bộ hệ thống sẽ bị gián đoạn dịch vụ (Downtime). Bối cảnh này đặc biệt nghiêm trọng trong các đợt tải cao (traffic spikes) hoặc khi có sự cố phần cứng/mạng bất ngờ, dẫn đến tổn thất doanh thu và trải nghiệm người dùng tệ hại.

## 2. Problematic Code/Config
Kiến trúc nguyên khối (Monolith) triển khai trên một máy chủ duy nhất kết nối trực tiếp đến một cơ sở dữ liệu duy nhất mà không có cơ chế dự phòng (failover) hoặc cân bằng tải (load balancing).

```yaml
# application.yml (Problematic Configuration)
server:
  port: 8080

spring:
  datasource:
    # Kết nối trực tiếp đến một DB instance duy nhất, tạo ra SPOF
    url: jdbc:postgresql://192.168.1.100:5432/enterprise_db
    username: admin
    password: password
  redis:
    # Sử dụng Redis standalone thay vì Redis Cluster hoặc Sentinel
    host: 192.168.1.101
    port: 6379

# Không có cấu hình Circuit Breaker hoặc Timeout cho các external calls
```

## 3. Root Cause Analysis
Phân tích nguyên nhân cốt lõi dẫn đến thiếu tính sẵn sàng cao:
- **Single Point of Failure (SPOF)**: Việc sử dụng một instance duy nhất cho ứng dụng, cơ sở dữ liệu hoặc cache khiến hệ thống không có khả năng chống chịu lỗi (fault tolerance). Khi tiến trình bị crash hoặc phần cứng hỏng, không có bản sao (replica) nào thay thế.
- **Thiếu cơ chế Load Balancing**: Tất cả các request (yêu cầu) đều đi thẳng vào một node. Khi node này quá tải (CPU/Memory exhaustion), hệ thống từ chối phục vụ (Denial of Service).
- **Synchronous Blocking Calls (Gọi đồng bộ chẹn)**: Khi một service phụ thuộc bị chậm (latency spike) hoặc chết, service gọi nó cũng sẽ bị treo vì chờ đợi phản hồi (thread pool exhaustion), dẫn đến hiệu ứng domino (Cascading Failures) sụp đổ toàn hệ thống.
- **Không có cơ chế Failover**: Hệ thống không tự động phát hiện lỗi và chuyển hướng lưu lượng (traffic) sang các node dự phòng đang hoạt động bình thường.

## 4. Proposed Solutions
Để đạt được High Availability, cần áp dụng các giải pháp kiến trúc sau:
1. **Loại bỏ SPOF (Redundancy & Replication)**: Triển khai ít nhất hai instances cho mỗi thành phần ở các vùng tính khả dụng (Availability Zones) khác nhau. Sử dụng cơ sở dữ liệu có cơ chế Master-Slave Replication.
2. **Cân bằng tải (Load Balancing)**: Sử dụng các reverse proxy như NGINX, HAProxy hoặc AWS ALB để phân phối lưu lượng đều đến các node.
3. **Áp dụng Circuit Breaker & Timeout**: Sử dụng thư viện như Resilience4j để ngăn chặn Cascading Failures khi gọi các dịch vụ ngoại vi.
4. **Sử dụng Cache và Database Connection Pooling**: Giảm tải cho cơ sở dữ liệu thông qua Redis Cluster / Sentinel và sử dụng connection pool như HikariCP một cách hiệu quả.

## 5. Solution Implementation
Dưới đây là việc áp dụng NGINX Load Balancer kết hợp với Spring Boot Resilience4j để xử lý HA.

### Cấu hình NGINX Load Balancer (Health Check & Failover)
```nginx
# nginx.conf
upstream backend_servers {
    # Thuật toán cân bằng tải (Round Robin by default)
    # Cơ chế Active Health Check (cần module nginx-plus hoặc ngx_http_healthcheck_module đối với Nginx OSS)
    # hoặc Passive Health Check:
    server 10.0.1.10:8080 max_fails=3 fail_timeout=30s;
    server 10.0.1.11:8080 max_fails=3 fail_timeout=30s;
    server 10.0.1.12:8080 backup; # Node dự phòng chỉ dùng khi các node chính lỗi
}

server {
    listen 80;
    server_name api.enterprise.com;

    location / {
        proxy_pass http://backend_servers;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_connect_timeout 2s; # Ngắt kết nối nhanh nếu node chết
        proxy_next_upstream error timeout http_500 http_502 http_503 http_504; # Failover sang node khác
    }
}
```

### Cấu hình Resilience4j trong Spring Boot (Circuit Breaker & Fallback)
```yaml
# application.yml (HA Configuration)
resilience4j.circuitbreaker:
  instances:
    externalPaymentService:
      registerHealthIndicator: true
      slidingWindowSize: 10
      minimumNumberOfCalls: 5
      permittedNumberOfCallsInHalfOpenState: 3
      automaticTransitionFromOpenToHalfOpenEnabled: true
      waitDurationInOpenState: 10s
      failureRateThreshold: 50 # Mở circuit nếu tỷ lệ lỗi > 50%
      eventConsumerBufferSize: 10
```

```java
// PaymentService.java
import io.github.resilience4j.circuitbreaker.annotation.CircuitBreaker;
import org.springframework.stereotype.Service;

@Service
public class PaymentService {

    @CircuitBreaker(name = "externalPaymentService", fallbackMethod = "fallbackPayment")
    public String processPayment(PaymentRequest request) {
        // Gọi đến 3rd party payment gateway
        return restTemplate.postForObject("http://external-payment-gateway/pay", request, String.class);
    }

    // Phương thức Fallback (Graceful Degradation)
    public String fallbackPayment(PaymentRequest request, Throwable t) {
        // Ghi log lỗi và trả về phản hồi mặc định thay vì báo lỗi toàn bộ hệ thống
        log.error("Payment Gateway is down. Using fallback for request: " + request.getId(), t);
        return "PAYMENT_PENDING_RETRY_LATER";
    }
}
```

## 6. Trade-offs (Ưu/Nhược điểm)

| Giải pháp Kiến trúc | Ưu điểm (Pros) | Nhược điểm (Cons) |
|---------------------|----------------|-------------------|
| **Multi-Node Deployment & Load Balancing** | Chịu tải tốt hơn, loại bỏ SPOF, có thể nâng cấp không gián đoạn (Zero-downtime deployment). | Tăng chi phí phần cứng (Infrastructure Cost) và độ phức tạp vận hành. |
| **Database Replication (Master-Slave)** | Tách biệt Read/Write (Read Scaling), an toàn dữ liệu khi có sự cố. | Độ trễ đồng bộ (Replication Lag), nguy cơ đọc dữ liệu cũ (Eventual Consistency). |
| **Circuit Breaker Pattern** | Ngăn chặn Cascading Failures, giúp hệ thống phục hồi nhanh (Fast Recovery). | Cần điều chỉnh kỹ tham số (threshold, timeout) để tránh mở mạch sai (False Positives). |

## 7. Best Practices (Thực hành chuẩn)
1. **Redundancy ở mọi tầng (N-Tier Redundancy)**: Luôn đảm bảo N+1 redundancy cho Web Servers, Application Servers và Databases.
2. **Stateless Architecture**: Thiết kế ứng dụng phi trạng thái (stateless). Lưu trữ phiên người dùng (Session) trên bộ đệm phân điểm như Redis Cluster thay vì bộ nhớ cục bộ của một server (Local RAM) để request có thể điều hướng đến bất kỳ node nào.
3. **Graceful Degradation**: Khi dịch vụ phụ thuộc gặp lỗi, hãy thiết kế để hệ thống vô hiệu hóa chức năng đó một cách an toàn mà không làm sập các chức năng cốt lõi khác.
4. **Chaos Engineering**: Thực hành kiểm thử tính hỗn loạn (như sử dụng Netflix Chaos Monkey) bằng cách cố tình tắt các server ngẫu nhiên trên môi trường Staging/Production để kiểm chứng khả năng tự phục hồi (Self-healing).
5. **Giám sát toàn diện (Observability)**: Triển khai Prometheus, Grafana, và ELK Stack để theo dõi Health Metrics, Logs và Traces để phát hiện sớm dấu hiệu hệ thống sắp sập trước khi điều đó xảy ra.
