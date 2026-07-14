# Chương 38: Connection Pool Exhaustion (Cạn kiệt Connection Pool)

## 1. Problem Context (Bối cảnh Vấn đề)
Trong các hệ thống phân tán hoặc ứng dụng có tải cao (high traffic), hệ thống thường xuyên gặp lỗi `FATAL: sorry, too many clients already` hoặc `HikariPool-1 - Connection is not available, request timed out after 30000ms`. 
Điều này xảy ra khi ứng dụng gửi quá nhiều truy vấn đến PostgreSQL cùng một lúc mà không trả lại connection cho pool, hoặc do cấu hình `max_connections` của PostgreSQL quá thấp so với số lượng worker/threads của các ứng dụng đang kết nối tới. 
Vấn đề trở nên nghiêm trọng trong các đợt spike traffic, dẫn đến downtime toàn bộ hệ thống vì không thể thực thi bất kỳ truy vấn nào mới.

## 2. Problematic Code/Config
Cấu hình HikariCP mặc định trong Spring Boot kết hợp với `max_connections` mặc định (thường là 100) của PostgreSQL, kết hợp với các truy vấn hoặc transaction kéo dài.

```yaml
# application.yml
spring:
  datasource:
    url: jdbc:postgresql://localhost:5432/mydb
    hikari:
      maximum-pool-size: 200 # Cấu hình quá cao so với database
```

```java
// Problematic Service
@Service
public class OrderService {
    
    @Autowired
    private OrderRepository orderRepository;
    
    @Autowired
    private RestTemplate restTemplate;

    @Transactional
    public void processOrder(Order order) {
        // Mở transaction và giữ connection
        orderRepository.save(order);
        
        // Gọi API bên ngoài trong khi đang giữ database connection
        // Nếu API bên ngoài chậm hoặc timeout (vd 30s), connection bị giam giữ 30s
        restTemplate.postForObject("https://external.api/payment", order, String.class);
        
        order.setStatus("PROCESSED");
        orderRepository.save(order);
    }
}
```

## 3. Root Cause Analysis
- **Resource Exhaustion**: PostgreSQL phân bổ một process backend riêng cho mỗi connection (kiến trúc process-per-connection). Mỗi connection tiêu thụ khoảng 10-20MB RAM. Việc mở quá nhiều connection dẫn đến cạn kiệt RAM và CPU context switching.
- **Connection Leak / Giữ Connection Quá Lâu**: Trong đoạn code trên, annotation `@Transactional` mở một database connection từ đầu method. Việc thực hiện I/O operation (gọi API HTTP) bên trong transaction khiến connection bị chiếm dụng trong thời gian chờ network I/O, thay vì được trả lại pool. 
- **Thiếu Connection Pooling ở mức Database**: Spring Boot (HikariCP) quản lý connection ở mức Application. Khi hệ thống scale out (chạy 10 pods, mỗi pod `maximum-pool-size=50`), tổng số connection có thể lên đến 500, dễ dàng vượt qua `max_connections` (100) của PostgreSQL.

## 4. Proposed Solutions
1. **Sử dụng PgBouncer (Connection Pooler)**: Thêm một lớp trung gian (PgBouncer) để multiplex số lượng lớn application connections thành số lượng nhỏ database connections (Transaction Pooling).
2. **Loại bỏ Network I/O khỏi Transaction**: Refactor code để đảm bảo transaction database ngắn nhất có thể, không chứa các tác vụ gọi API ngoại.
3. **Điều chỉnh cấu hình Pool Size**: Cấu hình lại HikariCP và PostgreSQL `max_connections` dựa trên công thức `connections = ((core_count * 2) + effective_spindle_count)`.
4. **Cấu hình Timeout**: Áp dụng chặt chẽ `connectionTimeout`, `idleTimeout` và thiết lập timeout cho các truy vấn bằng `statement_timeout` trong PostgreSQL.

## 5. Solution Implementation
**Tối ưu Code (Giảm thời gian giữ Transaction):**
```java
@Service
public class OrderService {
    
    @Autowired
    private OrderRepository orderRepository;
    
    @Autowired
    private RestTemplate restTemplate;

    // Không sử dụng @Transactional bao trọn toàn bộ hàm
    public void processOrder(Order order) {
        // Bước 1: Lưu trạng thái ban đầu (Transaction 1, rất ngắn)
        saveOrderState(order, "PENDING");
        
        // Bước 2: Gọi external API (Không giữ DB connection)
        String paymentResponse = restTemplate.postForObject("https://external.api/payment", order, String.class);
        
        // Bước 3: Cập nhật trạng thái sau khi API trả về (Transaction 2, rất ngắn)
        if ("SUCCESS".equals(paymentResponse)) {
            saveOrderState(order, "PROCESSED");
        } else {
            saveOrderState(order, "FAILED");
        }
    }

    @Transactional(propagation = Propagation.REQUIRES_NEW)
    public void saveOrderState(Order order, String status) {
        order.setStatus(status);
        orderRepository.save(order);
    }
}
```

**Cấu hình PgBouncer (pgbouncer.ini):**
```ini
[databases]
mydb = host=127.0.0.1 port=5432 dbname=mydb

[pgbouncer]
listen_port = 6432
listen_addr = *
auth_type = md5
auth_file = /etc/pgbouncer/userlist.txt
pool_mode = transaction
max_client_conn = 5000
default_pool_size = 50
```

**Cấu hình HikariCP (Đã trỏ qua PgBouncer):**
```yaml
spring:
  datasource:
    # Trỏ đến port của PgBouncer thay vì DB trực tiếp
    url: jdbc:postgresql://localhost:6432/mydb
    hikari:
      maximum-pool-size: 20
      minimum-idle: 5
      connection-timeout: 10000 # 10 giây
```

## 6. Trade-offs (Ưu/Nhược điểm)
| Giải pháp | Ưu điểm | Nhược điểm |
| --- | --- | --- |
| **Refactor tách Transaction** | Giảm thiểu Connection holding time. Miễn phí, dễ triển khai ở mức code. | Đòi hỏi thay đổi logic code. Cần xử lý các vấn đề eventual consistency nếu external call fail một nửa. |
| **Dùng PgBouncer (Transaction Mode)** | Xử lý được hàng chục ngàn kết nối đồng thời từ App. Bảo vệ database khỏi cạn kiệt tài nguyên. | Tăng thêm một thành phần hạ tầng cần vận hành (SPOF nếu không thiết lập HA). |
| **Tăng `max_connections` DB** | Giải quyết vấn đề nhanh chóng. Không cần thay đổi kiến trúc/code. | Tốn nhiều RAM (process context). Gây chậm toàn bộ hệ thống do CPU phải quản lý quá nhiều backend processes. |

## 7. Best Practices (Thực hành chuẩn)
- **Công thức tính toán Pool**: Đừng bao giờ đặt `maximum-pool-size` tùy tiện. Theo nguyên tắc, số connection nên dao động quanh số luồng xử lý CPU (CPU cores * 2 + disk spindles). Ví dụ một DB server có 8 cores thì pool thực sự chỉ nên giữ khoảng 20-30 connections.
- **Sử dụng Transaction Pooling**: Trong môi trường microservices khi số lượng replica (pods) tăng cao, bắt buộc phải sử dụng connection pooler ngoài (như PgBouncer) cấu hình ở mode `transaction`.
- **Tránh Network I/O trong DB Transaction**: Việc mix giữa Network Calls (HTTP, RPC) và Database Transaction là Anti-pattern phổ biến và nguy hiểm nhất gây ra cạn kiệt pool.
- **Thiết lập giám sát (Monitoring)**: Luôn monitor số lượng `active` và `idle` connections qua `pg_stat_activity` hoặc Prometheus/Grafana để phát hiện sớm hiện tượng connection leak.
