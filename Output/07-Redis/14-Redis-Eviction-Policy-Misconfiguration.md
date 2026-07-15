# 14. Redis Eviction Policy Misconfiguration

## 1. Problem Context (Bối cảnh Vấn đề)
Trong các hệ thống phân tán và ứng dụng quy mô lớn, Redis thường được sử dụng như một bộ đệm (cache) chính để giảm tải cho cơ sở dữ liệu. Tuy nhiên, khi cấu hình Redis với dung lượng bộ nhớ tối đa (`maxmemory`) bị giới hạn, nếu chiến lược loại bỏ dữ liệu (`eviction policy`) không được thiết lập hoặc thiết lập sai (mặc định là `noeviction`), Redis sẽ từ chối các yêu cầu ghi mới (write requests) khi đạt đến giới hạn bộ nhớ. Hệ quả là ứng dụng nhận về ngoại lệ `OOM command not allowed when used memory > 'maxmemory'`, gây gián đoạn dịch vụ và có thể làm tăng tải đột ngột lên cơ sở dữ liệu chính khi Cache Miss đồng loạt xảy ra.

## 2. Problematic Code/Config
File cấu hình `redis.conf` thiết lập giới hạn bộ nhớ nhưng bỏ qua chính sách dọn dẹp:
```ini
# Giới hạn bộ nhớ 2GB cho Redis
maxmemory 2gb

# Cấu hình mặc định: không loại bỏ khóa nào, trả về lỗi khi đầy bộ nhớ
maxmemory-policy noeviction
```

Mã nguồn Spring Boot cố gắng ghi dữ liệu vĩnh viễn vào Redis:
```java
@Service
public class ProductService {
    @Autowired
    private RedisTemplate<String, Object> redisTemplate;

    public void cacheProductData(String productId, Product product) {
        // Ghi dữ liệu không có thời gian sống (TTL). 
        // Khi đầy bộ nhớ, thao tác này sẽ ném ra RedisSystemException (OOM).
        redisTemplate.opsForValue().set("product:" + productId, product);
    }
}
```

## 3. Root Cause Analysis
- **Cơ chế quản lý bộ nhớ**: Redis lưu trữ dữ liệu hoàn toàn trên RAM. Khi chỉ thị `maxmemory` được kích hoạt, Redis giới hạn cứng dung lượng RAM tối đa được cấp phát.
- **Chính sách noeviction**: Đây là chiến lược mặc định trong Redis. Khi bộ nhớ đầy, thay vì hoạt động như một hệ thống cache (linh hoạt xóa dữ liệu cũ), Redis hoạt động như một cơ sở dữ liệu bền vững (chứa dữ liệu cố định). Mọi lệnh yêu cầu cấp phát thêm bộ nhớ như `SET`, `LPUSH` hoặc `HSET` sẽ bị từ chối và trả về lỗi OOM.
- **Thiếu định nghĩa TTL (Time-To-Live)**: Các khóa được ghi vào không có thời gian hết hạn (`EXPIRE`). Dữ liệu rác hoặc dữ liệu không còn được truy cập vẫn tồn tại vĩnh viễn, làm cạn kiệt toàn bộ không gian RAM khả dụng.

## 4. Proposed Solutions
- **Giải pháp 1: Chuyển đổi chiến lược Eviction sang LRU hoặc LFU**. Sử dụng `allkeys-lru` (Least Recently Used) để loại bỏ khóa lâu không truy cập, hoặc `allkeys-lfu` (Least Frequently Used) để tối ưu giữ lại các dữ liệu có tần suất sử dụng cao nhất.
- **Giải pháp 2: Định nghĩa TTL bắt buộc cho mọi Cache Entry**. Đảm bảo mọi khóa được đưa vào Redis đều có một vòng đời giới hạn.
- **Giải pháp 3: Nâng cấp tài nguyên (Scale-Out)**. Chuyển đổi sang kiến trúc Redis Cluster để phân mảnh bộ nhớ trên nhiều Node khác nhau, mở rộng dung lượng `maxmemory` tổng thể.

## 5. Solution Implementation
Cập nhật `redis.conf` để chuyển sang chiến lược LFU cho toàn bộ các khóa:
```ini
maxmemory 2gb

# Ưu tiên xóa các khóa ít được truy cập nhất (LFU) trên toàn bộ không gian khóa
maxmemory-policy allkeys-lfu

# (Tùy chọn) Điều chỉnh thuật toán LFU: log-factor càng cao thì counter càng khó tăng,
# decay-time là số phút để giảm giá trị counter nếu không được truy cập
lfu-log-factor 10
lfu-decay-time 1
```

Cập nhật mã Java (Spring Boot) để đảm bảo luôn áp dụng TTL cho mọi thao tác bộ nhớ đệm:
```java
@Configuration
public class RedisConfig {
    @Bean
    public RedisCacheManager cacheManager(RedisConnectionFactory connectionFactory) {
        RedisCacheConfiguration config = RedisCacheConfiguration.defaultCacheConfig()
            .entryTtl(Duration.ofHours(2)) // Đặt TTL mặc định an toàn là 2 giờ
            .disableCachingNullValues();
            
        return RedisCacheManager.builder(connectionFactory)
            .cacheDefaults(config)
            .build();
    }
}

@Service
public class ProductService {
    @Autowired
    private RedisTemplate<String, Object> redisTemplate;

    public void cacheProductData(String productId, Product product) {
        // Áp dụng TTL rõ ràng là 1 giờ thay vì lưu trữ vĩnh viễn
        redisTemplate.opsForValue().set(
            "product:" + productId, 
            product, 
            Duration.ofHours(1)
        );
    }
}
```

## 6. Trade-offs (Ưu/Nhược điểm)

| Chiến lược Eviction | Ưu điểm | Nhược điểm | Use Case Phù hợp |
|---------------------|---------|------------|------------------|
| **noeviction** | Đảm bảo tuyệt đối không mất dữ liệu quan trọng, hoạt động như Database chính. | Gây lỗi ứng dụng (OOM) khi bộ nhớ đầy. Cần theo dõi dung lượng chặt chẽ. | Hệ thống sử dụng Redis làm Storage, Queue, hoặc Distributed Lock. |
| **allkeys-lru** | Thuật toán đơn giản, luôn giữ lại dữ liệu mới truy cập. | Dễ bị "Cache Pollution" (Dữ liệu truy cập 1 lần vô tình đẩy dữ liệu hữu ích ra ngoài). | Các ứng dụng Cache chung, Traffic phân tán không tập trung. |
| **allkeys-lfu** | Tỷ lệ Hit Rate tối ưu nhất do giữ lại dữ liệu được truy cập thường xuyên. | Cần tốn CPU tính toán bộ đếm. Cấu hình log-factor, decay phức tạp hơn. | E-Commerce, News Feed, Content Delivery có High Traffic vào một số Hot Keys. |
| **volatile-ttl** | Dễ dàng quản lý vòng đời, không vô tình xóa dữ liệu tĩnh (không có TTL). | Hệ thống vẫn sập (OOM) nếu không có khóa nào chứa TTL hoặc tất cả đều chưa hết hạn. | Redis đóng vai trò hỗn hợp (Vừa làm Storage, vừa làm Cache). |

## 7. Best Practices (Thực hành chuẩn)
- **Giám sát Memory và Eviction Metrics**: Giám sát liên tục các chỉ số `used_memory`, `evicted_keys`, và `cache_hit_ratio` thông qua hệ thống Prometheus và Grafana. Đặt mức cảnh báo (Alert) khi bộ nhớ chạm mốc 80% dung lượng tối đa.
- **Tách biệt Storage và Cache Cluster**: Không dùng chung một Cụm Redis cho lưu trữ dài hạn (như Session, Rate Limiter) và bộ nhớ đệm (Cache). Cluster làm Cache nên dùng `allkeys-lfu`, còn Cluster làm Storage bắt buộc dùng `noeviction`.
- **Ngăn chặn Cache Stampede**: Khi gán TTL, hãy thêm một khoảng nhiễu ngẫu nhiên (Jitter) khoảng 1-5 phút vào cấu hình thời gian hết hạn mặc định để tránh việc hàng triệu khóa bị hết hạn (eviction/expire) trong cùng một thời điểm.
- **Nén Dữ Liệu Lớn**: Nếu các Value lưu trữ (ví dụ JSON Object) quá lớn (trên 10KB), hãy tích hợp nén dữ liệu (như GZIP hoặc Snappy) ở tầng Application trước khi lưu vào Redis nhằm tiết kiệm dung lượng RAM.
