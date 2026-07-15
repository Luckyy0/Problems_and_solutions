# 11-Redis-Connection-Pool-Exhaustion

## 1. Problem Context (Bối cảnh Vấn đề)
Trong các hệ thống phân tán chịu tải cao (high-traffic distributed systems), Redis thường được sử dụng làm lớp cache hoặc bộ lưu trữ session. Khi lưu lượng truy cập tăng vọt (spike in traffic) hoặc khi có sự cố mạng (network latency/partitions), ứng dụng bắt đầu báo lỗi `RedisConnectionException` hoặc `JedisConnectionException: Could not get a resource from the pool`. Hệ thống không thể lấy kết nối (connection) từ Redis Connection Pool để thực thi các lệnh, dẫn đến ứng dụng bị treo (stall) hoặc từ chối phục vụ (downtime). Vấn đề này thường xuất hiện khi số lượng request vượt quá số lượng kết nối tối đa được cấu hình trong pool, hoặc do ứng dụng không trả lại kết nối sau khi sử dụng (connection leak).

## 2. Problematic Code/Config
Dưới đây là cấu hình Spring Boot điển hình và đoạn code gây ra lỗi cạn kiệt kết nối Redis:

```yaml
# application.yml
spring:
  redis:
    host: localhost
    port: 6379
    jedis:
      pool:
        max-active: 8       # Quá nhỏ so với tải thực tế
        max-wait: -1ms      # Chờ vô hạn khi cạn kiệt pool
        max-idle: 8
        min-idle: 0
```

```java
@Service
public class ProductCacheService {

    @Autowired
    private JedisPool jedisPool;

    public String getProductDetail(String productId) {
        // Lấy connection nhưng không sử dụng try-with-resources
        Jedis jedis = jedisPool.getResource();
        String product = jedis.get("product:" + productId);
        
        // Nếu có Exception xảy ra ở đây, kết nối sẽ không bao giờ được trả lại pool (Connection Leak)
        if (product == null) {
            throw new RuntimeException("Product not found in cache");
        }
        
        // Trả lại connection thủ thủ công
        jedis.close(); 
        return product;
    }
}
```

## 3. Root Cause Analysis
Có ba nguyên nhân cốt lõi dẫn đến tình trạng cạn kiệt Redis Connection Pool:

1. **Cấu hình Pool không tương xứng với tải (Inadequate Pool Sizing):** Số lượng kết nối tối đa (`max-active`) được cấu hình quá thấp so với số luồng (threads) đồng thời yêu cầu kết nối Redis. Ví dụ, Tomcat có 200 worker threads nhưng Redis pool chỉ có 8 kết nối. Điều này dẫn đến tranh chấp tài nguyên (Resource Contention).
2. **Cấu hình chờ vô hạn (Infinite Wait Time):** Thuộc tính `max-wait = -1` hoặc cấu hình tương đương khiến ứng dụng chờ đợi vô thời hạn cho đến khi có một kết nối rảnh. Nếu pool cạn kiệt do tắc nghẽn (bottleneck) phía Redis (ví dụ: lệnh chậm, slowlog), toàn bộ các worker thread của ứng dụng sẽ bị block, dẫn đến cạn kiệt thread pool của application server (Thread Pool Exhaustion).
3. **Rò rỉ kết nối (Connection Leak):** Việc quản lý kết nối thủ công không đảm bảo kết nối được trả về pool khi có ngoại lệ (Exception) xảy ra trong quá trình xử lý. Khi kết nối không được gọi phương thức `close()`, nó vẫn được tính là đang hoạt động (active), làm giảm dần số lượng kết nối rảnh cho đến khi pool hoàn toàn cạn kiệt.

## 4. Proposed Solutions
Để khắc phục vấn đề này triệt để, chúng ta có thể áp dụng các giải pháp sau:

- **Giải pháp 1: Chuyển đổi từ Jedis sang Lettuce (Non-blocking I/O).** Lettuce sử dụng Netty để xử lý I/O bất đồng bộ, cho phép chia sẻ một kết nối duy nhất (thread-safe single connection) cho nhiều request, giảm sự phụ thuộc vào connection pool đối với các thao tác đồng bộ thông thường.
- **Giải pháp 2: Tối ưu hóa kích thước Connection Pool.** Định cỡ lại các tham số `max-active`, `max-idle`, và đặc biệt phải thiết lập `max-wait` một cách hợp lý (Timeout pattern) để fail-fast khi có sự cố.
- **Giải pháp 3: Xử lý triệt để Connection Leak bằng Try-With-Resources hoặc Spring Data Redis.** Sử dụng `RedisTemplate` của Spring Boot để framework tự động quản lý vòng đời kết nối.

## 5. Solution Implementation
Dưới đây là giải pháp tối ưu nhất cho Enterprise: Sử dụng Lettuce với Spring Data Redis thay cho Jedis, kết hợp cấu hình Timeout (Fail-fast).

**Cập nhật cấu hình (application.yml):**
```yaml
spring:
  redis:
    host: localhost
    port: 6379
    timeout: 2000ms # Timeout kết nối đến Redis server (Tránh treo mạng)
    lettuce:
      pool:
        # Lettuce sử dụng pool chủ yếu cho blocking operations hoặc transactions
        max-active: 50
        max-idle: 10
        min-idle: 2
        max-wait: 3000ms # Fail-fast sau 3 giây chờ
```

**Sử dụng RedisTemplate thay thế kết nối thủ công:**
```java
@Configuration
public class RedisConfig {

    @Bean
    public RedisTemplate<String, Object> redisTemplate(RedisConnectionFactory connectionFactory) {
        RedisTemplate<String, Object> template = new RedisTemplate<>();
        template.setConnectionFactory(connectionFactory);
        template.setKeySerializer(new StringRedisSerializer());
        template.setValueSerializer(new GenericJackson2JsonRedisSerializer());
        return template;
    }
}

@Service
public class ProductCacheService {

    @Autowired
    private RedisTemplate<String, Object> redisTemplate;

    public String getProductDetail(String productId) {
        // RedisTemplate tự động quản lý vòng đời connection (lấy và trả lại pool an toàn)
        Object result = redisTemplate.opsForValue().get("product:" + productId);
        
        if (result == null) {
            throw new RuntimeException("Product not found in cache");
        }
        return result.toString();
    }
}
```

*Trong trường hợp bắt buộc phải sử dụng Jedis Pool và quản lý kết nối thủ công, luôn sử dụng khối `try-with-resources`:*
```java
public String getProductDetailSafe(String productId) {
    // Tự động gọi jedis.close() ngay cả khi có Exception xảy ra
    try (Jedis jedis = jedisPool.getResource()) {
        return jedis.get("product:" + productId);
    }
}
```

## 6. Trade-offs (Ưu/Nhược điểm)

| Giải pháp | Ưu điểm (Pros) | Nhược điểm (Cons) |
| --- | --- | --- |
| **Chuyển sang Lettuce (Mặc định trong Spring Boot 2.x+)** | Hiệu suất cao, tiêu thụ ít bộ nhớ. Giảm sự phụ thuộc vào Connection Pool lớn do I/O bất đồng bộ. | Code bất đồng bộ (Reactive) có thể phức tạp để debug khi có lỗi xảy ra. |
| **Sử dụng `RedisTemplate`** | Framework quản lý hoàn toàn connection, loại bỏ 100% rò rỉ kết nối (Connection Leak) từ phía logic ứng dụng. | Có thêm overhead nhỏ của việc serialization/deserialization đối tượng. |
| **Tăng kích thước Jedis Pool** | Giải quyết ngay vấn đề cạn kiệt nếu tải thực sự lớn hơn giới hạn của pool hiện tại. | Tốn tài nguyên RAM và socket file descriptor trên cả máy chủ ứng dụng và Redis server. |

## 7. Best Practices (Thực hành chuẩn)
1. **Thiết lập Timeout hợp lý (Fail-fast):** Không bao giờ cấu hình `max-wait = -1` (chờ vô hạn). Luôn đặt một giới hạn thời gian (ví dụ: 3000ms) để hệ thống có thể áp dụng chiến lược Fallback (như truy vấn DB dự phòng) hoặc ngắt kết nối (Fail-fast), bảo vệ Thread Pool của ứng dụng khỏi hiện tượng hiệu ứng dây chuyền (Cascading Failure).
2. **Sử dụng Lettuce thay vì Jedis:** Ưu tiên Lettuce Client cho các hệ thống Spring Boot mới. Lettuce tận dụng sức mạnh của kiến trúc Event-Driven và Non-Blocking từ Netty.
3. **Giám sát (Monitoring):** Tích hợp JMX hoặc Micrometer để giám sát các chỉ số (metrics) của Connection Pool như `pool.active`, `pool.idle`, và `pool.wait`. Cảnh báo (Alert) sớm khi `pool.active` tiệm cận `max-active`.
4. **Tránh Slow Commands:** Redis là đơn luồng (Single-Threaded). Một câu lệnh chạy chậm (như `KEYS *`) có thể làm block Redis server, làm tất cả các client khác phải chờ đợi, gián tiếp gây ra cạn kiệt pool do các timeout dồn ứ.
