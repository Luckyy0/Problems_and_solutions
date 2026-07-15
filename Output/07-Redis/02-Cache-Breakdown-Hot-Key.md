# 02-Cache-Breakdown-Hot-Key

## 1. Problem Context (Bối cảnh Vấn đề)
Cache Breakdown (hay còn gọi là Hot Key problem) xảy ra khi một khóa (key) rất "nóng" (được truy cập với tần suất khổng lồ, ví dụ: sản phẩm flash sale hoặc thông tin chiến dịch lớn) đột ngột hết hạn (expired) trong cache. Ngay tại khoảnh khắc đó, hàng vạn yêu cầu đọc (read requests) đồng thời không tìm thấy dữ liệu trong cache (cache miss) và cùng đổ dồn vào database để truy vấn lại dữ liệu. Điều này lập tức gây quá tải tải CPU, cạn kiệt Connection Pool và I/O của database, dẫn đến nguy cơ hệ thống ngừng phản hồi hoàn toàn.

## 2. Problematic Code/Config
Đoạn mã dưới đây là nguyên nhân điển hình gây ra Cache Breakdown khi thiếu cơ chế kiểm soát truy cập đồng thời:

```java
@Service
public class ProductService {
    @Autowired
    private StringRedisTemplate redisTemplate;
    @Autowired
    private ProductRepository productRepository;

    public Product getProductInfo(String productId) {
        String cacheKey = "product:" + productId;
        // 1. Kiểm tra cache
        Product product = getFromCache(cacheKey);
        
        if (product == null) {
            // 2. Cache miss, query database ngay lập tức
            product = productRepository.findById(productId);
            
            // 3. Nạp lại vào cache
            if (product != null) {
                redisTemplate.opsForValue().set(cacheKey, toJson(product), 60, TimeUnit.MINUTES);
            }
        }
        return product;
    }
}
```

## 3. Root Cause Analysis
- **Tính chất đồng thời cao (High Concurrency):** Tại thời điểm key hết hạn, có hàng nghìn luồng (threads) cùng gọi phương thức `getProductInfo` và thực thi kiểm tra `product == null`.
- **Thực thi đồng loạt:** Tất cả các luồng này đều nhận được giá trị `null` và đi vào nhánh truy vấn cơ sở dữ liệu `productRepository.findById(productId)`.
- **Cascading Failure (Hiệu ứng domino):** Cơ sở dữ liệu truyền thống không thể chịu tải hàng chục ngàn kết nối cùng lúc. Connection pool cạn kiệt dẫn đến tắc nghẽn, từ đó làm cho các service gọi tới nó (App servers) cũng bị đình trệ vì phải chờ hồi đáp (timeout block), cuối cùng làm ngưng trệ toàn bộ hệ thống.

## 4. Proposed Solutions
Có 2 nhóm giải pháp chính thường dùng trong Enterprise:
- **Giải pháp 1: Mutex Lock (Distributed Lock - Khóa phân tán)**. Khi có cache miss, chỉ cho phép một luồng duy nhất được truy vấn DB và cập nhật lại cache. Các luồng khác phải chờ và thử lại lấy dữ liệu từ cache.
- **Giải pháp 2: Logical Expiration (Hết hạn logic)**. Cache không bao giờ thực sự hết hạn trên Redis (không dùng TTL). Ta lưu kèm một thời gian `expireAt` trong cấu trúc dữ liệu. Khi dữ liệu được đọc, nếu phát hiện thời gian hiện tại vượt qua `expireAt`, hệ thống vẫn trả về dữ liệu cũ cho người dùng, đồng thời gọi một luồng bất đồng bộ (async thread) để nạp lại dữ liệu mới từ DB.

## 5. Solution Implementation
Triển khai giải pháp **Mutex Lock** bằng `Redisson` kết hợp **Double-Check Locking**:

```java
@Service
public class ProductService {
    @Autowired
    private StringRedisTemplate redisTemplate;
    @Autowired
    private ProductRepository productRepository;
    @Autowired
    private RedissonClient redissonClient;

    public Product getProductInfo(String productId) {
        String cacheKey = "product:" + productId;
        // 1. Kiểm tra cache lần 1
        Product product = getFromCache(cacheKey);
        if (product != null) {
            return product;
        }

        // 2. Cache miss, sử dụng Distributed Lock
        String lockKey = "lock:product:" + productId;
        RLock lock = redissonClient.getLock(lockKey);

        try {
            // Thử lấy lock: chờ tối đa 3 giây, giữ lock trong 10 giây
            boolean isLocked = lock.tryLock(3, 10, TimeUnit.SECONDS);
            if (isLocked) {
                // 3. Double check cache (vì có thể thread khác vừa lấy lock và nạp cache xong)
                product = getFromCache(cacheKey);
                if (product != null) {
                    return product;
                }

                // 4. Query DB an toàn
                product = productRepository.findById(productId);
                
                // 5. Cập nhật cache
                if (product != null) {
                    redisTemplate.opsForValue().set(cacheKey, toJson(product), 60, TimeUnit.MINUTES);
                } else {
                    // Tránh Cache Penetration bằng cách lưu giá trị rỗng với TTL ngắn
                    redisTemplate.opsForValue().set(cacheKey, "NULL", 5, TimeUnit.MINUTES);
                }
                return product;
            } else {
                // Không lấy được lock (thread khác đang nạp), chờ một chút rồi thử lại
                Thread.sleep(50);
                return getProductInfo(productId); // Đệ quy thử lại
            }
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
            throw new RuntimeException("Lỗi khi đợi lấy lock", e);
        } finally {
            if (lock.isHeldByCurrentThread()) {
                lock.unlock(); // Giải phóng lock
            }
        }
    }
}
```

## 6. Trade-offs (Ưu/Nhược điểm)

| Giải pháp | Ưu điểm (Pros) | Nhược điểm (Cons) |
|---|---|---|
| **Mutex Lock** | Đảm bảo tính nhất quán (Consistency) tuyệt đối giữa Cache và DB. <br> Không dùng nhiều bộ nhớ phụ. | Các request có thể bị chờ (High Latency) nếu thread nạp cache xử lý chậm. Nguy cơ Deadlock nếu lock không release. |
| **Logical Expiration** | Trải nghiệm người dùng mượt mà nhất (High Availability), không bị blocking. | Dữ liệu có thể cũ tạm thời (Eventual Consistency). Logic phức tạp hơn, tiêu tốn memory hơn. |
| **Warm-up Cache (No TTL)** | Hiệu năng cao nhất, không lo hết hạn. | Phải có Data Sync Worker (ví dụ: dùng Canal + Kafka) cập nhật cache khi DB thay đổi. |

## 7. Best Practices (Thực hành chuẩn)
1. **Dữ liệu bình thường/Hàng ngày:** Sử dụng `Mutex Lock` là đủ để bảo vệ cơ sở dữ liệu. Thiết lập cấu hình timeout cho lock hợp lý để tránh treo hệ thống.
2. **Dữ liệu chiến dịch lớn / Flash Sale:** Tuyệt đối dùng `Logical Expiration` kết hợp với tính năng **Cache Warm-up** (Nạp cache mồi thủ công trước giờ sự kiện) để tối đa hoá Availability và Throughput.
3. Luôn thêm Jitter (thời gian ngẫu nhiên) vào TTL của các keys để tránh trường hợp nhiều khóa cùng hết hạn một lúc (Cache Avalanche).
4. Sử dụng tính năng Circuit Breaker / Rate Limiter (ví dụ: Sentinel hoặc Resilience4j) để bao bọc các lời gọi tới database như lớp phòng thủ cuối cùng.
