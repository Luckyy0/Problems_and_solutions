# 07. Redis Data Inconsistency

## 1. Problem Context (Bối cảnh Vấn đề)
Trong các hệ thống phân tán, để giảm tải cho Database (DB) và tăng tốc độ phản hồi (latency), Redis thường được sử dụng làm Cache layer (bộ nhớ đệm). Pattern phổ biến nhất là **Cache-Aside**. Vấn đề bất đồng bộ dữ liệu (Data Inconsistency) giữa Redis và Database (như MySQL/PostgreSQL) xảy ra khi có các thao tác cập nhật (update) dữ liệu. Nếu không có cơ chế đồng bộ chuẩn xác, dữ liệu trong Redis có thể bị cũ (stale) so với Database, dẫn đến ứng dụng trả về sai thông tin cho người dùng cuối. Điều này đặc biệt nghiêm trọng trong các hệ thống E-commerce (sai số lượng tồn kho) hoặc Financial (sai số dư tài khoản).

## 2. Problematic Code/Config
Một cách cài đặt phổ biến gây lỗi bất đồng bộ là: cập nhật DB trước, sau đó xóa Cache.

```java
@Service
public class ProductService {
    @Autowired
    private ProductRepository productRepository;
    @Autowired
    private RedisTemplate<String, Object> redisTemplate;

    public void updateProductPrice(Long productId, BigDecimal newPrice) {
        // 1. Cập nhật Database
        productRepository.updatePrice(productId, newPrice);
        
        // 2. Xóa Cache trong Redis
        // VẤN ĐỀ: Điều gì xảy ra nếu hệ thống bị crash hoặc có network partition ở đây?
        redisTemplate.delete("product:" + productId);
    }
    
    public Product getProduct(Long productId) {
        // Lấy từ cache
        Product product = (Product) redisTemplate.opsForValue().get("product:" + productId);
        if (product == null) {
            // Lấy từ DB nếu cache miss
            product = productRepository.findById(productId).orElse(null);
            if (product != null) {
                redisTemplate.opsForValue().set("product:" + productId, product, 1, TimeUnit.HOURS);
            }
        }
        return product;
    }
}
```

## 3. Root Cause Analysis
Có 2 nguyên nhân phổ biến gây ra Data Inconsistency:
- **Partial Failure (Lỗi một phần):** Nếu bước cập nhật DB thành công, nhưng ứng dụng bị crash trước khi gọi lệnh xóa Cache, hoặc mạng kết nối tới Redis bị lỗi. Lúc này, Cache giữ dữ liệu cũ, trong khi DB có dữ liệu mới. Lỗi này làm Cache và DB vĩnh viễn không đồng bộ cho đến khi key trong Cache hết hạn (TTL).
- **Race Condition (Điều kiện tương tranh):** Đặc biệt phổ biến trong môi trường High Concurrency. Khi Thread A thực hiện update và xóa cache, nhưng cùng lúc đó Thread B đọc dữ liệu, thấy cache miss, đi xuống DB lấy dữ liệu cũ (trước khi Thread A commit) và set lại vào cache. Lúc này, cache lại bị ghi đè bởi dữ liệu cũ.

## 4. Proposed Solutions
- **Giải pháp 1: Cache Aside with TTL (Thêm thời gian sống cho Cache):** Giải quyết vấn đề dữ liệu cũ tồn tại vĩnh viễn, nhưng vẫn có khoảng thời gian inconsistency.
- **Giải pháp 2: Double Delete (Xóa Cache hai lần - Delayed Double Delete):** Xóa cache trước khi update DB, và xóa thêm một lần nữa sau khi update DB xong (cộng thêm một khoảng thời gian delay).
- **Giải pháp 3: Change Data Capture (CDC) với Debezium + Message Queue:** (Enterprise Solution) Sử dụng log của Database (như MySQL binlog, Postgres WAL) để bất đồng bộ hóa việc xóa/cập nhật Cache một cách đáng tin cậy.
- **Giải pháp 4: Distributed Locks:** Khóa tài nguyên trong quá trình cập nhật để chống Race Condition, đánh đổi lấy Performance.

## 5. Solution Implementation
Dưới đây là cài đặt pattern **Delayed Double Delete** (thực tế và dễ áp dụng hơn khi chưa có hệ thống CDC phức tạp) để giảm thiểu Race Condition.

```java
@Service
public class ProductService {
    @Autowired
    private ProductRepository productRepository;
    @Autowired
    private RedisTemplate<String, Object> redisTemplate;
    @Autowired
    private ScheduledExecutorService executorService;

    @Transactional
    public void updateProductPrice(Long productId, BigDecimal newPrice) {
        String cacheKey = "product:" + productId;
        
        // 1. Xóa cache lần 1
        redisTemplate.delete(cacheKey);
        
        // 2. Cập nhật Database
        productRepository.updatePrice(productId, newPrice);
        
        // 3. Xóa cache lần 2 sau một khoảng thời gian trễ (Delayed Double Delete)
        // Delay 500ms để đảm bảo các thread khác đọc từ DB (nếu có) cũng đã ghi xong dữ liệu cũ vào cache
        executorService.schedule(() -> {
            try {
                redisTemplate.delete(cacheKey);
            } catch (Exception e) {
                // Đẩy vào Message Queue hoặc DLQ để retry nếu cần thiết
                log.error("Failed to execute second delete for cache key: {}", cacheKey);
            }
        }, 500, TimeUnit.MILLISECONDS);
    }
}
```

## 6. Trade-offs (Ưu/Nhược điểm)

| Giải pháp | Ưu điểm (Pros) | Nhược điểm (Cons) | Use Case |
| :--- | :--- | :--- | :--- |
| **Chỉ dùng TTL** | Cực kỳ đơn giản, dễ triển khai. Không phụ thuộc cấu trúc phức tạp. | Bất đồng bộ trong thời gian TTL. Không hợp ứng dụng tài chính. | Ứng dụng tin tức, blog, cấu hình hệ thống ít đổi. |
| **Delayed Double Delete** | Code đơn giản, giải quyết được hầu hết các trường hợp Race Condition và Partial Failure. | Tính toán thời gian delay khó khăn (phụ thuộc tốc độ DB). Vẫn có xác suất nhỏ gây inconsistency. | E-commerce, cập nhật thông tin user, hệ thống có lượng Read cao, Write thấp. |
| **Change Data Capture (CDC)** | Độ tin cậy cực cao, decoupling giữa service và hệ thống cache. | Kiến trúc phức tạp, phải duy trì thêm Debezium, Kafka/RabbitMQ. | Financial, Core Banking, Hệ thống Enterprise quy mô lớn. |

## 7. Best Practices (Thực hành chuẩn)
- **Luôn thiết lập TTL cho mọi Key trong Redis**: Đây là chốt chặn cuối cùng (safety net) để đảm bảo dữ liệu cuối cùng sẽ được đồng bộ (Eventual Consistency). Không bao giờ set Cache vô thời hạn trừ dữ liệu thực sự tĩnh.
- **Không dùng Redis cho Strong Consistency**: Redis sinh ra để tối ưu Performance (Latency, Throughput), không phải để thay thế RDBMS. Nếu ứng dụng đòi hỏi Strong Consistency tuyệt đối (như trừ tiền tài khoản), hãy đọc trực tiếp từ Database thay vì Cache.
- **Áp dụng kiến trúc CDC cho hệ thống lớn**: Ở mức độ Enterprise, sử dụng Debezium để đọc Binlog/WAL, sau đó đẩy event qua Kafka, và có một Consumer chuyên trách làm nhiệm vụ xóa hoặc cập nhật Cache. Pattern này tách rời logic nghiệp vụ và logic đồng bộ cache.
- **Giám sát (Monitor) và Retry**: Các thao tác xóa Cache qua mạng luôn có thể thất bại. Cần có cơ chế log lại lỗi hoặc đẩy vào Dead Letter Queue (DLQ) để retry tự động nhằm tránh dữ liệu vĩnh viễn không được cập nhật.
