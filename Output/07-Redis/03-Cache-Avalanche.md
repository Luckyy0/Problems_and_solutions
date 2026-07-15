# 03-Cache Avalanche

## 1. Problem Context (Bối cảnh Vấn đề)
Cache Avalanche (Bão Cache) là một vấn đề nghiêm trọng xảy ra trong các hệ thống phân tán và có lượng truy cập lớn (high concurrency). Vấn đề này xuất hiện khi một lượng lớn các key trong bộ nhớ đệm (cache) đồng loạt hết hạn (expire) tại cùng một thời điểm, hoặc khi hệ thống cache (như Redis) gặp sự cố (downtime). Lúc này, tất cả các yêu cầu đọc dữ liệu từ người dùng đều sẽ bị cache miss (không tìm thấy trong cache) và đồng loạt trút xuống hệ thống cơ sở dữ liệu (Database), gây ra hiện tượng nghẽn cổ chai (bottleneck). Điều này dẫn đến quá tải Database, giảm hiệu năng toàn bộ hệ thống, thậm chí gây sập toàn bộ hệ thống dịch vụ (Cascading Failure).

## 2. Problematic Code/Config
Đoạn mã dưới đây minh họa việc thiết lập thời gian sống (TTL - Time To Live) cố định cho tất cả các key liên quan đến danh sách sản phẩm. Khi tải dữ liệu vào lúc hệ thống khởi động hoặc thông qua cron job, tất cả các key sẽ hết hạn cùng lúc.

```java
@Service
public class ProductService {

    @Autowired
    private RedisTemplate<String, Object> redisTemplate;

    @Autowired
    private ProductRepository productRepository;

    private static final long CACHE_TTL = 3600; // 1 giờ

    public void cacheAllProducts(List<Product> products) {
        for (Product product : products) {
            String key = "product:" + product.getId();
            // LỖI NGHIÊM TRỌNG: Thiết lập cùng một TTL tĩnh cho tất cả các key
            redisTemplate.opsForValue().set(key, product, CACHE_TTL, TimeUnit.SECONDS);
        }
    }

    public Product getProduct(String id) {
        String key = "product:" + id;
        Product product = (Product) redisTemplate.opsForValue().get(key);
        
        if (product == null) {
            product = productRepository.findById(id).orElse(null);
            if (product != null) {
                redisTemplate.opsForValue().set(key, product, CACHE_TTL, TimeUnit.SECONDS);
            }
        }
        return product;
    }
}
```

## 3. Root Cause Analysis
Nguyên nhân gốc rễ (Root Cause) của Cache Avalanche bắt nguồn từ hai kịch bản chính:
1. **Thiết lập TTL đồng bộ (Synchronized TTL)**: Hàng loạt các bản ghi được lưu vào cache với cùng một giá trị thời gian hết hạn cố định (như 1 giờ, 24 giờ). Khi thời gian này kết thúc, toàn bộ các key sẽ bị xóa khỏi Redis gần như trong cùng một tích tắc.
2. **Sự cố Redis Cluster (Downtime)**: Hệ thống Redis bị crash, quá tải (OOM) hoặc kết nối mạng bị gián đoạn, khiến ứng dụng không thể truy xuất cache, buộc tất cả lưu lượng đọc phải chuyển hướng trực tiếp vào Database.
3. **Thundering Herd Problem (Bầy đàn sấm sét)**: Khi hàng loạt cache key hết hạn cùng lúc, số lượng request ồ ạt tấn công thẳng vào cơ sở dữ liệu (được thiết kế để xử lý lượng connection giới hạn) làm tràn Connection Pool, gây ra Timeout ở tầng Application và làm đổ vỡ dây chuyền toàn bộ kiến trúc microservices.

## 4. Proposed Solutions
Để giải quyết Cache Avalanche, chúng ta có thể áp dụng các giải pháp sau:
1. **Thêm Jitter (độ nhiễu) vào thời gian TTL**: Cộng hoặc trừ một khoảng thời gian ngẫu nhiên (random) vào thời gian TTL chuẩn của mỗi key để chúng không hết hạn cùng lúc.
2. **Cơ chế Hystrix/Resilience4j (Circuit Breaker & Fallback)**: Khi nhận thấy cơ sở dữ liệu có dấu hiệu quá tải do quá nhiều cache miss, kích hoạt Circuit Breaker để ngắt các luồng yêu cầu, trả về dữ liệu mặc định (fallback data) hoặc thông báo lỗi nhanh (Fail-fast), bảo vệ Database khỏi bị quá tải.
3. **Thiết lập Cache High Availability (Sẵn sàng cao)**: Triển khai Redis Sentinel hoặc Redis Cluster để đảm bảo tính sẵn sàng cao, tránh trường hợp cache downtime làm toàn bộ traffic đổ về database.
4. **Cơ chế khóa (Distributed Lock)**: Sử dụng Redis (Redisson) để khóa quá trình truy vấn Database. Khi một key hết hạn, chỉ cho phép một thread duy nhất được phép truy vấn Database và cập nhật lại cache. Các thread khác phải đợi hoặc trả về dữ liệu cũ.

## 5. Solution Implementation
Giải pháp được triển khai bao gồm việc thêm TTL ngẫu nhiên (Jitter) và cơ chế khóa phân tán bằng Redisson để chống Thundering Herd.

```java
@Service
public class ProductService {

    @Autowired
    private RedisTemplate<String, Object> redisTemplate;

    @Autowired
    private RedissonClient redissonClient;

    @Autowired
    private ProductRepository productRepository;

    private static final long BASE_CACHE_TTL = 3600; // 1 giờ
    
    // 1. Thêm Jitter để tránh đồng bộ hóa TTL
    private long getRandomizedTTL() {
        // Random từ 1 đến 300 giây (5 phút)
        long jitter = ThreadLocalRandom.current().nextLong(1, 300);
        return BASE_CACHE_TTL + jitter;
    }

    public void cacheAllProducts(List<Product> products) {
        for (Product product : products) {
            String key = "product:" + product.getId();
            redisTemplate.opsForValue().set(key, product, getRandomizedTTL(), TimeUnit.SECONDS);
        }
    }

    public Product getProductSafe(String id) {
        String key = "product:" + id;
        Product product = (Product) redisTemplate.opsForValue().get(key);
        
        // Trả về nếu có trong cache
        if (product != null) {
            return product;
        }

        // 2. Sử dụng Distributed Lock (Mutex) bảo vệ Database
        String lockKey = "lock:product:" + id;
        RLock lock = redissonClient.getLock(lockKey);

        try {
            // Chờ tối đa 3 giây, giữ khóa tối đa 10 giây
            boolean isLocked = lock.tryLock(3, 10, TimeUnit.SECONDS);
            if (isLocked) {
                try {
                    // Double-check Cache (tránh query lại nếu thread trước đó đã update)
                    product = (Product) redisTemplate.opsForValue().get(key);
                    if (product != null) {
                        return product;
                    }

                    // Truy vấn Database
                    product = productRepository.findById(id).orElse(null);
                    
                    // Cập nhật Cache kèm Jitter
                    if (product != null) {
                        redisTemplate.opsForValue().set(key, product, getRandomizedTTL(), TimeUnit.SECONDS);
                    } else {
                        // Cache luôn giá trị null (có thời hạn ngắn) để chống Cache Penetration
                        redisTemplate.opsForValue().set(key, "NULL", 60, TimeUnit.SECONDS);
                    }
                } finally {
                    lock.unlock(); // Giải phóng khóa
                }
            } else {
                // Thread không lấy được khóa, sleep và thử lấy cache một lần nữa
                Thread.sleep(50);
                return (Product) redisTemplate.opsForValue().get(key);
            }
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
            throw new RuntimeException("Error acquiring lock for database query", e);
        }
        
        return product;
    }
}
```

## 6. Trade-offs (Ưu/Nhược điểm)

| Giải pháp | Ưu điểm (Pros) | Nhược điểm (Cons) | Trường hợp áp dụng (Use Cases) |
|-----------|----------------|-------------------|--------------------------------|
| **Randomized TTL (Jitter)** | Rất dễ thực hiện, chi phí tính toán thấp. Loại bỏ triệt để hiện tượng ngập lụt cùng lúc. | Dữ liệu không hết hạn chính xác tại một thời điểm mong muốn. Khó debug thời gian sống chuẩn. | Luôn luôn áp dụng khi có chức năng nạp cache hàng loạt (Bulk Loading). |
| **Distributed Lock (Mutex)** | Bảo vệ tối đa hệ thống DB, không bao giờ có query thừa tràn xuống DB. Tích hợp giải quyết cả bài toán Cache Stampede. | Tăng độ phức tạp cho ứng dụng. Gây độ trễ (latency) cho các thread không lấy được khóa. Gây dead-lock nếu xử lý không chuẩn. | Hệ thống có lượng concurrency cực kì lớn trên một lượng nhỏ Key quan trọng (Hot Keys). |
| **Circuit Breaker / Fail-Fast** | Bảo vệ được toàn bộ kiến trúc microservices không sụp đổ dây chuyền. | Người dùng sẽ trải nghiệm lỗi khi truy vấn hoặc thấy dữ liệu chưa hoàn thiện. | Là cơ chế phòng thủ bắt buộc (Rate-limit/Circuit-Break) trước Database. |

## 7. Best Practices (Thực hành chuẩn)
1. **Multi-layer Caching**: Kết hợp Local Cache (như Caffeine) và Remote Cache (Redis). Nếu Redis gặp sự cố, hệ thống Local Cache có thể chịu tải tạm thời trong một khoảng thời gian ngắn, giúp giảm nhẹ tác động của Cache Avalanche.
2. **Warm up Cache (Khởi động bộ nhớ đệm)**: Trước khi kích hoạt các chiến dịch marketing lớn hoặc khởi động hệ thống, cần nạp sẵn dữ liệu quan trọng vào Redis với các khoảng TTL ngẫu nhiên hóa (Jitter).
3. **Giám sát và Cảnh báo (Monitoring & Alerting)**: Sử dụng Prometheus/Grafana để theo dõi số liệu Cache Miss Rate và Database CPU Usage. Thiết lập ngưỡng báo động khi có biến động bất thường về Cache Hit/Miss.
4. **Redis High Availability**: Luôn thiết lập cấu hình Cluster hoặc Replication/Sentinel, đảm bảo Redis không trở thành Single Point of Failure (SPOF) cho hệ thống backend.
