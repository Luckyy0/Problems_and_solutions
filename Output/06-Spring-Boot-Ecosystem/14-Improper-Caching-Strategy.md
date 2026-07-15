# 14. Improper Caching Strategy (Chiến lược Caching Không Hợp lý)

## 1. Problem Context (Bối cảnh Vấn đề)
Trong các hệ thống Spring Boot có tải trọng lớn (high-traffic), việc sử dụng caching (`@Cacheable`) là bắt buộc để giảm tải cho cơ sở dữ liệu. Tuy nhiên, một chiến lược caching không hợp lý thường dẫn đến hai vấn đề nghiêm trọng: **Cache Stampede (Hiệu ứng bầy đàn)** và **Stale Data (Dữ liệu cũ, không nhất quán)**. Vấn đề thường xảy ra khi các key cache có lượng truy cập lớn đồng loạt hết hạn (TTL expired) hoặc khi ứng dụng mở rộng theo mô hình phân tán (scale out) nhưng vẫn sử dụng Local Cache (`ConcurrentMapCacheManager`).

## 2. Problematic Code/Config
Đoạn code dưới đây thể hiện việc sử dụng `@Cacheable` cơ bản, thiếu cấu hình an toàn cho môi trường production:

```java
@Service
public class ProductService {

    @Autowired
    private ProductRepository productRepository;

    // Lỗi 1: Không xử lý Cache Stampede (nhiều thread cùng query DB khi cache miss)
    // Lỗi 2: Không định nghĩa TTL, dẫn đến dữ liệu có thể stale vô thời hạn
    @Cacheable(value = "products", key = "#productId")
    public Product getProductById(Long productId) {
        return productRepository.findById(productId)
            .orElseThrow(() -> new ResourceNotFoundException("Product not found"));
    }
}
```

Cấu hình cache mặc định (Local Cache) trong môi trường microservices:
```yaml
# application.yml
spring:
  cache:
    type: simple # Gây ra bất đồng bộ dữ liệu giữa các node (Stale Data)
```

## 3. Root Cause Analysis
1. **Cache Stampede (Thundering Herd):** Khi một key phổ biến (ví dụ: sản phẩm đang flash sale) hết hạn trong cache, hàng nghìn requests đến cùng một lúc sẽ gặp tình trạng "cache miss". Do Spring Cache mặc định không có cơ chế locking chặn đồng thời, tất cả các thread này sẽ đồng loạt query trực tiếp vào Database, gây quá tải (CPU/RAM spike) và có thể làm sập DB.
2. **Stale Data trong kiến trúc phân tán:** Sử dụng `ConcurrentMapCache` (type: simple) chỉ lưu cache trên RAM của một instance. Khi hệ thống có nhiều instances (nodes), việc cập nhật dữ liệu ở node A sẽ không làm mất hiệu lực (evict) cache ở node B, dẫn đến người dùng nhận được dữ liệu không nhất quán tùy thuộc vào việc request được load balancer điều phối đến node nào.
3. **Thiếu TTL (Time-To-Live):** Việc không giới hạn thời gian sống của cache khiến bộ nhớ bị phình to (Memory Leak/OOM) với các dữ liệu ít truy cập, đồng thời làm tăng rủi ro dữ liệu sai lệch so với DB.

## 4. Proposed Solutions
- **Sử dụng Distributed Cache (Redis):** Thay thế Local Cache bằng Redis để đảm bảo tính nhất quán dữ liệu giữa các nodes.
- **Bật chế độ `sync = true`:** Kích hoạt tính năng đồng bộ hóa của `@Cacheable` để ngăn chặn Cache Stampede. Spring sẽ khóa (lock) phương thức, chỉ cho phép một thread query DB và cập nhật cache, các thread khác phải chờ.
- **Cấu hình Custom TTL theo Cache Name:** Thiết lập thời gian sống cụ thể cho từng loại dữ liệu cache để cân bằng giữa hiệu suất và độ trễ dữ liệu.
- **Áp dụng Cache Eviction hợp lý:** Sử dụng `@CacheEvict` khi có thao tác write (update/delete) để giữ cache luôn mới.

## 5. Solution Implementation
Đầu tiên, cấu hình Redis Cache Manager với TTL linh hoạt:

```java
@Configuration
@EnableCaching
public class RedisCacheConfig {

    @Bean
    public RedisCacheManager cacheManager(RedisConnectionFactory connectionFactory) {
        RedisCacheConfiguration defaultConfig = RedisCacheConfiguration.defaultCacheConfig()
            .entryTtl(Duration.ofMinutes(10)) // Mặc định TTL là 10 phút
            .disableCachingNullValues()
            .serializeKeysWith(RedisSerializationContext.SerializationPair.fromSerializer(new StringRedisSerializer()))
            .serializeValuesWith(RedisSerializationContext.SerializationPair.fromSerializer(new GenericJackson2JsonRedisSerializer()));

        Map<String, RedisCacheConfiguration> specificConfigs = new HashMap<>();
        // Cấu hình TTL riêng cho từng loại cache
        specificConfigs.put("products", defaultConfig.entryTtl(Duration.ofMinutes(5)));
        specificConfigs.put("static_data", defaultConfig.entryTtl(Duration.ofHours(24)));

        return RedisCacheManager.builder(connectionFactory)
            .cacheDefaults(defaultConfig)
            .withInitialCacheConfigurations(specificConfigs)
            .build();
    }
}
```

Sửa lại Service để xử lý Cache Stampede và Eviction:

```java
@Service
public class ProductService {

    @Autowired
    private ProductRepository productRepository;

    // Sử dụng sync = true để ngăn chặn Cache Stampede
    @Cacheable(value = "products", key = "#productId", sync = true)
    public Product getProductById(Long productId) {
        return productRepository.findById(productId)
            .orElseThrow(() -> new ResourceNotFoundException("Product not found"));
    }

    // Xóa cache khi dữ liệu bị thay đổi
    @CacheEvict(value = "products", key = "#product.id")
    @Transactional
    public Product updateProduct(Product product) {
        return productRepository.save(product);
    }
}
```

## 6. Trade-offs (Ưu/Nhược điểm)

| Giải pháp | Ưu điểm (Pros) | Nhược điểm (Cons) |
| :--- | :--- | :--- |
| **`@Cacheable(sync=true)`** | Ngăn chặn hoàn toàn Cache Stampede, giảm tải tức thời cho DB. Dễ dàng triển khai chỉ với một cờ (flag). | Các thread đến sau bị block (chờ lock), có thể gây tăng latency hoặc timeout nếu quá trình query DB gốc chậm. |
| **Redis Distributed Cache** | Đảm bảo tính nhất quán (Eventual/Strong Consistency) trong hệ thống microservices. Dễ dàng scale độc lập. | Tăng độ phức tạp của hạ tầng. Có độ trễ mạng (Network Latency) so với In-memory Local Cache. |
| **TTL Configuration** | Tránh rò rỉ bộ nhớ (OOM) và đảm bảo dữ liệu tự động làm mới. | Khó xác định TTL tối ưu. Nếu quá ngắn sẽ vô tác dụng, nếu quá dài sẽ gây stale data. |

## 7. Best Practices (Thực hành chuẩn)
- **Luôn sử dụng `sync = true`** cho các endpoint có nguy cơ truy cập đồng thời cao vào cùng một resource.
- **Phân tách Cache Layer:** Sử dụng Redis cho các dữ liệu thay đổi thường xuyên hoặc chia sẻ giữa các instances. Cân nhắc sử dụng kiến trúc **Two-Level Cache** (Local Cache + Redis) thông qua thư viện như Caffeine kết hợp Redis (e.g., Redisson) cho các dữ liệu cực kỳ "hot" (Read-heavy) để giảm Network I/O.
- **Tránh Cache Null Values:** Cấu hình `.disableCachingNullValues()` để tránh tốn không gian nhớ cho các bản ghi không tồn tại, kết hợp với cơ chế Bloom Filter nếu đối diện với nguy cơ Cache Penetration (tấn công xuyên thủng cache bằng ID giả mạo).
- **Thiết kế Eviction Chủ động:** Luôn đi kèm `@CacheEvict` hoặc Pub/Sub cơ chế xóa cache khi dữ liệu thay đổi, không nên chỉ dựa vào TTL.
