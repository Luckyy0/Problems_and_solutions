# 15. Cache Stampede (Thundering Herd)

## 1. Problem Context (Bối cảnh Vấn đề)
Trong các hệ thống phân tán chịu tải cao (High-Traffic Distributed Systems), bộ đệm (Cache) được sử dụng để giảm tải cho cơ sở dữ liệu. Vấn đề **Cache Stampede** (hay còn gọi là **Thundering Herd**) xảy ra khi một Cache Key quan trọng (Hot Key) hết hạn (Expire) hoặc bị xóa (Evict) vào đúng thời điểm có hàng ngàn yêu cầu (Requests) đồng thời truy cập vào Key đó. 
Vì dữ liệu trong Cache không còn, tất cả các luồng (Threads) này sẽ nhận được Cache Miss và cùng lúc truy vấn thẳng xuống cơ sở dữ liệu (Database) hoặc các dịch vụ ngoại vi (External Services) đắt đỏ để tính toán lại dữ liệu. Sự gia tăng lưu lượng đột biến này có thể làm cạn kiệt Connection Pool của Database, gây ra tình trạng CPU, I/O tăng vọt và dẫn đến sụp đổ toàn bộ hệ thống (Cascading Failure).

## 2. Problematic Code/Config
Sử dụng annotation `@Cacheable` mặc định của Spring Boot mà không có cơ chế đồng bộ hóa (Synchronization).

```java
@Service
public class ProductService {
    
    private final ProductRepository productRepository;

    public ProductService(ProductRepository productRepository) {
        this.productRepository = productRepository;
    }

    // Khi "products::id" hết hạn, mọi request sẽ gọi thẳng hàm này
    @Cacheable(value = "products", key = "#id")
    public Product getProductById(Long id) {
        // Truy vấn Database nặng nề
        return productRepository.findById(id)
            .orElseThrow(() -> new EntityNotFoundException("Product not found"));
    }
}
```

## 3. Root Cause Analysis
- **Thiết kế mặc định của Spring Cache**: Annotation `@Cacheable` hoạt động theo mô hình:
  1. Kiểm tra Cache.
  2. Nếu Cache Miss, thực thi hàm để lấy dữ liệu.
  3. Ghi kết quả vào Cache.
  Mô hình này không có cơ chế khóa (Locking). Khi có N luồng đồng thời gọi hàm trong lúc Cache trống, cả N luồng đều thấy Cache Miss và cùng thực thi logic lấy dữ liệu (Truy vấn DB).
- **Thiếu cô lập luồng (Thread Isolation)**: Việc tính toán dữ liệu và ghi vào Cache không được cô lập, dẫn đến "Race Condition" giữa các request đọc.
- **Microservices Scale-out**: Khi ứng dụng được triển khai trên nhiều Pods/Instances, số lượng luồng tấn công DB cùng lúc được nhân lên theo số lượng Pods, khuếch đại vấn đề Thundering Herd.

## 4. Proposed Solutions
1. **Local Synchronization (`sync = true`)**: Kích hoạt cờ đồng bộ trên annotation của Spring Cache. Chỉ cho phép một luồng duy nhất trong JVM tính toán và cập nhật cache, các luồng khác sẽ chờ.
2. **Distributed Lock (Khóa phân tán với Redis)**: Sử dụng Redisson hoặc ShedLock để đảm bảo chỉ một luồng trên toàn bộ cụm (Cluster) Microservices được phép truy vấn Database khi Cache Miss.
3. **Logical Expiration (Cập nhật không đồng bộ)**: Không bao giờ để Cache thực sự hết hạn ở cấp độ Redis TTL. Thay vào đó, lưu trữ thêm trường thời gian hết hạn logic trong giá trị. Trả về dữ liệu cũ ngay lập tức và dùng một luồng chạy ngầm (Background Thread) để cập nhật Cache.
4. **Probabilistic Early Expiration (XFetch)**: Sử dụng thuật toán xác suất để tự động cập nhật Cache ngay trước khi nó hết hạn, phân bổ ngẫu nhiên để tránh tắc nghẽn khóa.

## 5. Solution Implementation
Giải quyết triệt để vấn đề trên môi trường Enterprise Microservices bằng cách sử dụng **Distributed Lock với Redisson**.

```java
import org.redisson.api.RLock;
import org.redisson.api.RedissonClient;
import org.springframework.data.redis.core.RedisTemplate;
import org.springframework.stereotype.Service;

import java.time.Duration;
import java.util.concurrent.TimeUnit;

@Service
public class ProductService {

    private final RedissonClient redissonClient;
    private final ProductRepository productRepository;
    private final RedisTemplate<String, Object> redisTemplate;

    public ProductService(RedissonClient redissonClient, 
                          ProductRepository productRepository, 
                          RedisTemplate<String, Object> redisTemplate) {
        this.redissonClient = redissonClient;
        this.productRepository = productRepository;
        this.redisTemplate = redisTemplate;
    }

    public Product getProductSafe(Long id) {
        String cacheKey = "products:" + id;
        
        // 1. Kiểm tra Cache lần 1
        Product cachedProduct = (Product) redisTemplate.opsForValue().get(cacheKey);
        if (cachedProduct != null) {
            return cachedProduct;
        }

        String lockKey = "lock:products:" + id;
        RLock lock = redissonClient.getLock(lockKey);
        
        try {
            // Cố gắng giữ khóa. Thời gian đợi khóa: 2 giây. Lease time: 5 giây
            if (lock.tryLock(2, 5, TimeUnit.SECONDS)) {
                try {
                    // 2. Double-check locking (Kiểm tra lại Cache sau khi lấy được khóa)
                    cachedProduct = (Product) redisTemplate.opsForValue().get(cacheKey);
                    if (cachedProduct != null) {
                        return cachedProduct;
                    }
                    
                    // 3. Truy vấn Database (Chỉ 1 luồng duy nhất thực hiện)
                    Product product = productRepository.findById(id)
                        .orElseThrow(() -> new EntityNotFoundException("Product not found"));
                        
                    // 4. Ghi vào Cache với TTL
                    redisTemplate.opsForValue().set(cacheKey, product, Duration.ofMinutes(10));
                    return product;
                    
                } finally {
                    // Đảm bảo giải phóng khóa
                    if (lock.isHeldByCurrentThread()) {
                        lock.unlock();
                    }
                }
            } else {
                // Không lấy được khóa (Luồng khác đang tải dữ liệu).
                // Ngủ một lúc và thử lại (Recursive Retry) hoặc trả về Fallback/Error.
                Thread.sleep(100);
                return getProductSafe(id);
            }
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
            throw new RuntimeException("Lock acquisition interrupted", e);
        }
    }
}
```

*Lưu ý: Đối với các hệ thống đơn giản chạy 1 Instance, chỉ cần sử dụng tính năng có sẵn của Spring Cache:*
```java
@Cacheable(value = "products", key = "#id", sync = true)
public Product getProductById(Long id) {
    return productRepository.findById(id).orElseThrow();
}
```

## 6. Trade-offs (Ưu/Nhược điểm)

| Giải pháp | Ưu điểm | Nhược điểm | Use Case |
|---|---|---|---|
| **Spring `@Cacheable(sync = true)`** | Dễ triển khai, code gọn gàng, không cần thêm thư viện. | Chỉ hoạt động ở cấp độ JVM (Local Lock). Khi có N Pods, vẫn có thể có N requests query xuống DB. | Hệ thống Monolith, tải thấp đến trung bình. |
| **Distributed Lock (Redisson)** | Đảm bảo đồng bộ và an toàn trên toàn bộ cụm Microservices (Global Lock). | Tăng độ phức tạp mã nguồn, thêm độ trễ mạng (Network Overhead), rủi ro Deadlock nếu cấu hình sai Timeout/Lease time. | Hệ thống phân tán, Multi-Pods, độ đồng thời (Concurrency) cao. |
| **Logical Expiration (Background Refresh)** | Độ trễ cực thấp cho người dùng vì không bị block Thread. | Chấp nhận dữ liệu cũ (Stale Data/Eventual Consistency). Logic đồng bộ phức tạp. | Dữ liệu ít thay đổi, ưu tiên tính Availability hơn Consistency. |

## 7. Best Practices (Thực hành chuẩn)
1. **Double-Check Locking Pattern**: Khi sử dụng Distributed Lock, luôn phải kiểm tra lại (Double-Check) trong Cache ngay sau khi chiếm được khóa để tránh truy vấn lại nếu luồng khác vừa ghi dữ liệu thành công.
2. **Set Lease Time For Lock**: Phải luôn cấu hình thời gian sống tối đa (Lease Time) cho Distributed Lock. Nếu Node đang giữ khóa bị sập (Crash), khóa vẫn tự động giải phóng để hệ thống không rơi vào trạng thái Deadlock.
3. **Cache Jitter (Tránh Cache Avalanche)**: Tránh thiết lập TTL cố định cho tất cả các key. Hãy cộng thêm một lượng thời gian ngẫu nhiên (Ví dụ: `TTL = 10 phút + Random(0-60 giây)`) để ngăn chặn việc hàng loạt keys bị hết hạn cùng một lúc.
4. **Fallback Mechanism**: Trong trường hợp không lấy được Lock quá thời gian quy định, cần có chiến lược Degradation hợp lý thay vì đánh sập request (ví dụ: trả về dữ liệu mặc định hoặc Cache ở bộ nhớ cục bộ JVM - Guava/Caffeine).
