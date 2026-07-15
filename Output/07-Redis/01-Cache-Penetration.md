# 01 - Cache Penetration (Xuyên thủng Cache)

## 1. Problem Context (Bối cảnh Vấn đề)
Trong các hệ thống phân tán chịu tải cao (high-traffic distributed systems), việc sử dụng Redis làm lớp bộ nhớ đệm (cache layer) đứng trước cơ sở dữ liệu (database - DB) là tiêu chuẩn bắt buộc để giảm thiểu độ trễ đọc (read latency) và giảm tải cho DB. Vấn đề "Cache Penetration" xảy ra khi các request liên tục truy vấn một dữ liệu **không tồn tại** ở cả trong Cache lẫn Database. Do cơ chế thông thường là: nếu Cache miss, hệ thống sẽ query xuống DB. Tuy nhiên, vì DB cũng không có dữ liệu này, kết quả null không được đưa lên Cache (hoặc không thiết lập TTL cho kết quả null), dẫn đến mọi request mang khóa (key) đó đều đi thẳng (bypass) qua lớp Cache và dội trực tiếp xuống Database. Dưới một lượng traffic khổng lồ (ví dụ: một cuộc tấn công DDoS hoặc botnet sử dụng key ngẫu nhiên), Database có nguy cơ bị quá tải (overload) và sụp đổ (crash) ngay lập tức.

## 2. Problematic Code/Config
Đoạn mã sau mô phỏng phương pháp truy xuất dữ liệu cơ bản nhưng dễ dính lỗ hổng Cache Penetration:

```java
@Service
public class ProductService {
    @Autowired
    private RedisTemplate<String, Object> redisTemplate;
    
    @Autowired
    private ProductRepository productRepository;

    public Product getProductById(String productId) {
        String cacheKey = "product:" + productId;
        
        // 1. Kiểm tra cache
        Product product = (Product) redisTemplate.opsForValue().get(cacheKey);
        if (product != null) {
            return product; // Cache Hit
        }

        // 2. Cache Miss, query DB
        product = productRepository.findById(productId).orElse(null);
        
        // Lỗi thiết kế: Bỏ qua việc cache nếu entity lấy từ DB là null
        if (product != null) {
            redisTemplate.opsForValue().set(cacheKey, product, 1, TimeUnit.HOURS);
        }
        
        return product;
    }
}
```

## 3. Root Cause Analysis
- **Hành vi bỏ qua kết quả rỗng (Bypassing Null Results)**: Hệ thống thường chỉ lưu lại (cache) các kết quả hợp lệ tìm thấy từ DB. Nếu DB trả về kết quả rỗng (null), developer thường có xu hướng không cache giá trị null đó.
- **Tấn công bằng Key bất hợp lệ (Invalid Key Attack)**: Kẻ tấn công hoặc các script tự động tạo ra hàng triệu request tới API với các `productId` ngẫu nhiên, không hợp lệ (ví dụ: UUID giả định). 
- **Thiếu lớp lọc phía trước (Lack of Frontend Filtering)**: Không có một cơ chế lọc xác định xem key đó có khả năng tồn tại hay không trước khi tiến hành quá trình query xuống DB.
- Hậu quả: Redis mất đi hoàn toàn vai trò bảo vệ (shield), I/O của DB tăng vọt, tiêu tốn cạn kiệt Connection Pool và CPU.

## 4. Proposed Solutions
Để khắc phục hoàn toàn vấn đề Cache Penetration, có hai phương pháp kiến trúc chính được áp dụng trong Enterprise:

1. **Cache Null Object (Caching Null Values/Empty Results)**: Khi DB trả về null, thay vì bỏ qua, ta chủ động đưa một giá trị đánh dấu (dummy/null object) vào Cache với một thời gian sống ngắn (Short TTL).
2. **Sử dụng Bloom Filter (Lọc bằng Bloom Filter)**: Sử dụng cấu trúc dữ liệu xác suất (Probabilistic Data Structure) Bloom Filter để kiểm tra xem một key có khả năng tồn tại trong DB hay không trước khi gọi xuống Cache hay DB. 

## 5. Solution Implementation
Mã nguồn kết hợp cả hai giải pháp để có độ an toàn và hiệu suất tuyệt đối. Đầu tiên ta dùng Redisson để triển khai Bloom Filter, sau đó kết hợp với cơ chế Cache Null Object.

```java
@Service
public class ProductAdvancedService {
    
    @Autowired
    private RedisTemplate<String, Object> redisTemplate;
    
    @Autowired
    private ProductRepository productRepository;
    
    @Autowired
    private RedissonClient redissonClient;
    
    private RBloomFilter<String> productBloomFilter;
    
    private static final String NULL_VALUE = "EMPTY_OBJECT_PLACEHOLDER";
    
    @PostConstruct
    public void init() {
        // Khởi tạo Bloom Filter, ước tính 1,000,000 phần tử, tỷ lệ false positive 0.01
        productBloomFilter = redissonClient.getBloomFilter("productBloomFilter");
        productBloomFilter.tryInit(1_000_000L, 0.01);
    }
    
    public Product getProductByIdSafe(String productId) {
        // 1. Kiểm tra Bloom Filter
        // Nếu Bloom Filter trả về false, key CHẮC CHẮN KHÔNG TỒN TẠI trong DB -> Trả về null ngay
        if (!productBloomFilter.contains(productId)) {
            return null;
        }
        
        String cacheKey = "product:" + productId;
        Object cachedValue = redisTemplate.opsForValue().get(cacheKey);
        
        // 2. Cache Hit: Nếu dữ liệu tồn tại, có thể là dữ liệu thực hoặc Null placeholder
        if (cachedValue != null) {
            if (NULL_VALUE.equals(cachedValue)) {
                return null; // Chặn Penetration nhờ Null Object
            }
            return (Product) cachedValue;
        }
        
        // 3. Cache Miss: Đã pass Bloom Filter nhưng chưa có trong Cache
        Product dbProduct = productRepository.findById(productId).orElse(null);
        
        // 4. Cơ chế Cache Null Object (Ngăn ngừa false-positive của Bloom Filter xuyên thủng DB)
        if (dbProduct == null) {
            // Lưu giữ giá trị cờ với TTL ngắn (ví dụ: 5 phút)
            redisTemplate.opsForValue().set(cacheKey, NULL_VALUE, 5, TimeUnit.MINUTES);
        } else {
            // Dữ liệu hợp lệ, TTL dài
            redisTemplate.opsForValue().set(cacheKey, dbProduct, 1, TimeUnit.HOURS);
        }
        
        return dbProduct;
    }
}
```
*(Ghi chú: Khi Insert/Update product mới, cần thêm logic `productBloomFilter.add(productId)` để đồng bộ)*.

## 6. Trade-offs (Ưu/Nhược điểm)

| Giải pháp | Ưu điểm | Nhược điểm |
| --- | --- | --- |
| **Cache Null Object** | Dễ triển khai, code đơn giản.<br/>Hiệu quả phòng thủ tức thời cực tốt. | Tốn bộ nhớ Redis nếu hacker gửi quá nhiều key ngẫu nhiên khác nhau (tạo ra rác).<br/>Nếu không set TTL hợp lý sẽ dẫn đến lỗi logic dữ liệu. |
| **Bloom Filter** | Tiết kiệm Memory tối đa.<br/>Lọc trước được hầu như toàn bộ request giả mạo (invalid keys). | Có tỷ lệ False-Positive nhất định.<br/>Khó loại bỏ phần tử (delete element) khỏi Bloom Filter thông thường.<br/>Cần phải đồng bộ data với Bloom Filter ban đầu (warm-up). |

## 7. Best Practices (Thực hành chuẩn)
- **Áp dụng Hybrid (Kết hợp hai phương pháp)**: Trong các kiến trúc Enterprise, kết hợp Bloom Filter phía trước và Cache Null Object bên dưới (để che đậy các False-Positive) là cấu trúc chuẩn mực.
- **Thắt chặt quyền lợi TTL cho Null Object**: Không bao giờ set TTL quá dài hoặc vô hạn cho Null Object. Nên để từ 3-5 phút (ngắn hơn rất nhiều so với real object cache) để giải phóng RAM cho Redis.
- **Giám sát (Monitoring) False Positives**: Liên tục theo dõi tỷ lệ miss của Bloom Filter (những request cho qua nhưng query DB lại null) để có phương án rebuild (tái thiết lập) lại bộ lọc với dung lượng lớn hơn nếu cần.
- **Security Rate Limiting**: Triển khai Rate Limit theo IP hoặc User-Token tại API Gateway để chặn triệt để tấn công DDoS ở mức ứng dụng trước khi luồng truy cập có thể xuống tới logic lấy dữ liệu bằng key ngẫu nhiên.
