# 06. Redis Hot Key Problem

## 1. Problem Context (Bối cảnh Vấn đề)
Hot Key (Phím Nóng) trong Redis xảy ra khi một lượng lớn các yêu cầu đọc hoặc ghi cùng truy cập vào một key duy nhất trong một khoảng thời gian rất ngắn.
Trong các hệ thống phân tán và kiến trúc microservices, vấn đề này thường xuất hiện trong các sự kiện như Flash Sale (bán hàng chớp nhoáng), tin tức nóng, hoặc các chiến dịch marketing có lưu lượng truy cập đột biến.
Khi hàng triệu request truy cập vào một key, tải trọng này sẽ tập trung vào một node duy nhất (một Redis shard hoặc instance) chứa key đó, vượt quá khả năng xử lý của CPU và băng thông mạng, dẫn đến suy giảm hiệu năng hệ thống hoặc thậm chí làm sập Redis node.

## 2. Problematic Code/Config
Đoạn code dưới đây cho thấy cách tiếp cận ngây thơ khi truy xuất thông tin sản phẩm (có thể là một sản phẩm Flash Sale đang rất hot) từ Redis:

```java
@Service
public class ProductService {

    @Autowired
    private RedisTemplate<String, Object> redisTemplate;

    @Autowired
    private ProductRepository productRepository;

    public Product getProductDetails(String productId) {
        String redisKey = "product:" + productId;
        // Tất cả request truy cập vào chung một key
        Product product = (Product) redisTemplate.opsForValue().get(redisKey);
        
        if (product == null) {
            product = productRepository.findById(productId).orElse(null);
            if (product != null) {
                redisTemplate.opsForValue().set(redisKey, product, 10, TimeUnit.MINUTES);
            }
        }
        return product;
    }
}
```

## 3. Root Cause Analysis
- **Cấu trúc dữ liệu và Phân tán Hash (Hash Distribution)**: Trong Redis Cluster, dữ liệu được phân phối qua các node dựa trên giá trị băm (hash) của key. Một key cụ thể luôn được ánh xạ (map) tới một hash slot duy nhất trên một node duy nhất. Do đó, cho dù cụm Redis có hàng chục node, toàn bộ lưu lượng truy cập vào key đó đều dồn về một node duy nhất.
- **Giới hạn về Tài nguyên (Resource Bottlenecks)**: Redis hoạt động chủ yếu dựa trên single-thread model cho việc xử lý các lệnh. Khi một node phải chịu mức độ I/O và CPU cực cao cho một key, độ trễ (latency) tăng vọt. Network bandwidth của node đó cũng có thể bị cạn kiệt, gây rớt gói tin hoặc timeout cho toàn bộ cụm.
- **Thiếu Cache Đa tầng (Lack of Multi-level Caching)**: Việc chỉ dựa vào Redis (Remote Cache) để chịu tải cao mà không có các lớp Local Cache (như Caffeine hoặc Guava) dẫn đến việc mạng (network I/O) trở thành nút thắt cổ chai.

## 4. Proposed Solutions
1. **Local Caching (Cache cục bộ)**: Sử dụng bộ nhớ cục bộ của ứng dụng (Caffeine, Guava) để lưu trữ các Hot Key trong thời gian ngắn (ví dụ: vài giây đến một phút). Điều này chặn phần lớn các request trước khi chúng chạm tới Redis.
2. **Key Replication/Splitting (Nhân bản Key)**: Thêm các hậu tố (suffix) hoặc tiền tố ngẫu nhiên vào Hot Key để phân tán key đó ra nhiều bản sao (replicas) nằm trên các node khác nhau trong Redis Cluster.
3. **Traffic Shaping/Rate Limiting**: Hạn chế số lượng request có thể được thực hiện từ phía client hoặc qua API Gateway để giảm bớt áp lực trực tiếp lên hệ thống.
4. **Tách riêng Cụm Redis cho Hot Data**: Thiết lập một cụm Redis mạnh mẽ hơn, tối ưu hóa riêng cho các Hot Key, tách biệt với các dữ liệu thông thường.

## 5. Solution Implementation
Áp dụng giải pháp kết hợp **Local Caching (Caffeine)** và **Key Replication** (nếu vẫn cần truy vấn phân tán). Dưới đây là code Java Spring Boot minh họa sử dụng Caffeine như lớp Local Cache L1 và Redis như lớp L2:

```java
import com.github.benmanes.caffeine.cache.Cache;
import com.github.benmanes.caffeine.cache.Caffeine;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.data.redis.core.RedisTemplate;
import org.springframework.stereotype.Service;

import java.util.concurrent.ThreadLocalRandom;
import java.util.concurrent.TimeUnit;

@Service
public class OptimizedProductService {

    @Autowired
    private RedisTemplate<String, Object> redisTemplate;

    @Autowired
    private ProductRepository productRepository;

    // L1 Cache: Local Cache
    private final Cache<String, Product> localCache = Caffeine.newBuilder()
            .expireAfterWrite(5, TimeUnit.SECONDS) // Giữ thời gian tồn tại ngắn để tránh dữ liệu cũ (stale data)
            .maximumSize(1000)
            .build();

    public Product getProductDetails(String productId) {
        String cacheKey = "product:" + productId;

        // 1. Kiểm tra L1 Cache (Local)
        Product product = localCache.getIfPresent(cacheKey);
        if (product != null) {
            return product;
        }

        // 2. Nếu L1 Miss, kiểm tra L2 Cache (Redis) với kỹ thuật Key Splitting
        // Giả sử ta nhân bản Hot Key ra 5 bản sao: product:123#0 đến product:123#4
        int suffix = ThreadLocalRandom.current().nextInt(5); 
        String splitKey = cacheKey + "#" + suffix;
        
        product = (Product) redisTemplate.opsForValue().get(splitKey);
        
        if (product == null) {
            // 3. Fallback xuống Database
            // Lưu ý: Cần thêm cơ chế chống Cache Stampede (ví dụ: Redisson Lock) ở đây trong môi trường production
            product = productRepository.findById(productId).orElse(null);
            
            if (product != null) {
                // Ghi lại vào L2 Cache (Tất cả 5 bản sao để đảm bảo tính sẵn sàng cho các request sau)
                for (int i = 0; i < 5; i++) {
                    redisTemplate.opsForValue().set(cacheKey + "#" + i, product, 10, TimeUnit.MINUTES);
                }
            }
        }

        // 4. Ghi ngược lại L1 Cache
        if (product != null) {
            localCache.put(cacheKey, product);
        }

        return product;
    }
}
```

## 6. Trade-offs (Ưu/Nhược điểm)

| Giải pháp | Ưu điểm | Nhược điểm |
| --- | --- | --- |
| **Local Caching (L1 Cache)** | Cực kỳ nhanh (độ trễ microsecond), giảm tải Redis lên đến 99% cho các Hot Key. | Dữ liệu có thể không nhất quán (inconsistent) giữa các instance của ứng dụng trong thời gian ngắn (ví dụ 5 giây). |
| **Key Replication (Split Key)** | Phân phối tải đều ra toàn bộ các node của Redis Cluster, tránh quá tải một node đơn lẻ. | Gấp N lần dung lượng lưu trữ, độ phức tạp khi cập nhật/xóa (phải đồng bộ tất cả các bản sao). |
| **Tách riêng cụm Redis (Dedicated Cluster)** | Cô lập rủi ro, không làm ảnh hưởng đến các service khác nếu cụm Hot Data bị lỗi. | Chi phí phần cứng và vận hành tăng cao, cần cơ chế phát hiện (detect) Hot Key tự động. |

## 7. Best Practices (Thực hành chuẩn)
- **Kiến trúc L1/L2 Cache (Multi-level Caching)**: Luôn thiết kế một lớp In-memory cache cục bộ (như Caffeine, Ehcache) phía trước Redis cho các kịch bản đọc dữ liệu siêu cao. Thiết lập thời gian sống (TTL) cục bộ ở mức ngắn (1-10 giây) để cân bằng giữa hiệu suất và độ nhất quán dữ liệu (Data Consistency).
- **Phát hiện Phím Nóng Tự động (Hot Key Detection)**: Sử dụng các công cụ giám sát hoặc tính năng của Redis (như `redis-cli --hotkeys` đối với cấu hình LFU) để liên tục phát hiện các key có tần suất truy cập bất thường và chủ động đưa chúng vào cơ chế Local Cache trước khi tải chạm đỉnh.
- **Tiền nạp dữ liệu (Cache Pre-warming)**: Trong các sự kiện có thể dự đoán trước như Flash Sale, hệ thống nên chủ động đẩy (push) dữ liệu sản phẩm nóng vào Redis và Local Cache của tất cả các Application Node trước khi sự kiện bắt đầu.
- **Ngăn chặn Cache Stampede**: Khi kết hợp với Hot Key, hiện tượng Cache Miss có thể gây ra hàng ngàn request lao thẳng vào Database (Cache Stampede). Luôn sử dụng Distributed Lock (như Redisson) hoặc cơ chế Mutex trong Local Cache để đảm bảo chỉ có 1 thread thực hiện quá trình truy vấn DB và nạp lại Cache.
