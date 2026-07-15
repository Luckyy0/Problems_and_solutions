# 05 - Redis BigKey Problem

## 1. Problem Context (Bối cảnh Vấn đề)
Trong các hệ thống phân tán chịu tải cao, Redis thường được sử dụng làm bộ nhớ đệm hoặc cơ sở dữ liệu in-memory chính. Vấn đề "BigKey" xảy ra khi một key trong Redis lưu trữ một lượng dữ liệu quá lớn (ví dụ: một String có kích thước vài MB, hoặc các cấu trúc dữ liệu như Hash, List, Set, ZSet chứa hàng triệu phần tử). Khi ứng dụng thực hiện các thao tác đọc hoặc ghi trên BigKey này, nó sẽ gây ra độ trễ (latency) lớn và có thể làm nghẽn toàn bộ hệ thống.

## 2. Problematic Code/Config
Đoạn mã dưới đây mô phỏng việc lưu trữ toàn bộ lịch sử truy cập của người dùng vào một danh sách (List) duy nhất mà không có cơ chế giới hạn kích thước, dẫn đến tạo ra một BigKey.

```java
@Service
public class UserActivityService {
    @Autowired
    private RedisTemplate<String, String> redisTemplate;

    // BAD PRACTICE: Lưu tất cả hoạt động vào một List duy nhất
    public void logActivity(String userId, String activityData) {
        String key = "user:activity:" + userId;
        // Nếu user này hoạt động liên tục trong nhiều năm, List sẽ chứa hàng triệu phần tử
        redisTemplate.opsForList().rightPush(key, activityData);
    }

    public List<String> getAllActivities(String userId) {
        String key = "user:activity:" + userId;
        // Lấy ra toàn bộ dữ liệu từ một BigKey, gây block Redis thread
        return redisTemplate.opsForList().range(key, 0, -1);
    }
}
```

## 3. Root Cause Analysis
- **Single-Threaded Model của Redis**: Mặc dù từ Redis 6.0 có hỗ trợ I/O đa luồng, nhưng luồng xử lý lệnh (command execution) vẫn là đơn luồng (single-threaded). Bất kỳ lệnh nào mất nhiều thời gian để thực thi (như `LRANGE 0 -1`, `HGETALL`, `SMEMBERS` trên một BigKey) sẽ chặn (block) luồng xử lý này. Các lệnh từ các client khác sẽ bị đưa vào hàng đợi và gây ra timeout (độ trễ tăng vọt).
- **Network Bandwidth Bottleneck**: Việc truyền tải một cục dữ liệu khổng lồ (ví dụ 10MB) qua mạng trong một lần request có thể làm quá tải băng thông mạng, tăng thời gian I/O và ảnh hưởng đến các dịch vụ khác.
- **Memory Allocation and Deallocation**: Quá trình cấp phát hoặc giải phóng bộ nhớ cho một vùng dữ liệu quá lớn sẽ gây ra độ trễ. Đặc biệt khi một BigKey hết hạn (expired) hoặc bị xóa (DEL), Redis sẽ bị block trong lúc giải phóng bộ nhớ (trước Redis 4.0 khi chưa có lệnh `UNLINK`).
- **Cluster Rebalance Issues**: Trong mô hình Redis Cluster, dữ liệu di chuyển giữa các node (migration) diễn ra theo slot. Việc di chuyển một slot chứa BigKey sẽ cực kỳ chậm và dễ gây ra lỗi timeout trong quá trình rebalancing, có thể dẫn đến failover không mong muốn.

## 4. Proposed Solutions
- **Phân tách BigKey (Chunking/Sharding)**: Chia nhỏ dữ liệu của BigKey thành nhiều key nhỏ hơn. Thay vì dùng một Hash lưu 1 triệu trường, hãy dùng 1000 Hash, mỗi Hash lưu 1000 trường.
- **Giới hạn số lượng phần tử (Capping/Trimming)**: Chỉ giữ lại một số lượng dữ liệu mới nhất nếu không cần thiết phải giữ toàn bộ. Sử dụng lệnh `LTRIM` hoặc các chiến lược xóa dữ liệu cũ.
- **Nén dữ liệu (Data Compression)**: Nếu BigKey là kiểu String, hãy nén dữ liệu (ví dụ: GZIP, Snappy) ở phía ứng dụng trước khi lưu vào Redis.
- **Tránh sử dụng các lệnh O(N) toàn bộ**: Không dùng `HGETALL`, `SMEMBERS`, `LRANGE 0 -1`. Thay vào đó, dùng `HSCAN`, `SSCAN`, `ZSCAN` hoặc phân trang (pagination) cho List.
- **Sử dụng lệnh `UNLINK` thay cho `DEL`**: Lệnh `UNLINK` (từ Redis 4.0 trở lên) xóa dữ liệu ở chế độ nền (asynchronous background thread) giúp giảm block.

## 5. Solution Implementation
Dưới đây là mã sửa lỗi áp dụng kỹ thuật **Phân tách (Sharding/Bucketing)** cho dữ liệu Hash và giới hạn độ dài cho List.

```java
@Service
public class OptimizedActivityService {
    @Autowired
    private RedisTemplate<String, String> redisTemplate;
    
    private static final int MAX_LIST_SIZE = 1000;
    private static final int BUCKET_SIZE = 1000;

    // SOLUTION 1: Giới hạn kích thước của List để ngăn chặn tạo BigKey
    public void logActivity(String userId, String activityData) {
        String key = "user:activity:" + userId;
        redisTemplate.executePipelined((RedisCallback<Object>) connection -> {
            byte[] rawKey = redisTemplate.getKeySerializer().serialize(key);
            byte[] rawValue = redisTemplate.getValueSerializer().serialize(activityData);
            connection.rPush(rawKey, rawValue);
            // Cắt giữ lại MAX_LIST_SIZE phần tử mới nhất
            connection.lTrim(rawKey, -MAX_LIST_SIZE, -1);
            return null;
        });
    }

    // SOLUTION 2: Kỹ thuật Bucketing cho Hash để chia nhỏ BigKey
    public void saveUserProperty(String userId, String propertyId, String value) {
        // Hash key ban đầu: "user:properties:{userId}" có thể chứa hàng triệu propertyId.
        // Chia nhỏ ra bằng cách lấy phần dư: bucketId = hash(propertyId) % BUCKET_SIZE
        long bucketId = Math.abs(propertyId.hashCode() % BUCKET_SIZE);
        String bucketKey = "user:properties:" + userId + ":bucket:" + bucketId;
        
        redisTemplate.opsForHash().put(bucketKey, propertyId, value);
    }
    
    public String getUserProperty(String userId, String propertyId) {
        long bucketId = Math.abs(propertyId.hashCode() % BUCKET_SIZE);
        String bucketKey = "user:properties:" + userId + ":bucket:" + bucketId;
        
        return (String) redisTemplate.opsForHash().get(bucketKey, propertyId);
    }
}
```

## 6. Trade-offs (Ưu/Nhược điểm)

| Giải pháp | Ưu điểm (Pros) | Nhược điểm (Cons) |
|---|---|---|
| **Sharding / Bucketing** | Tránh block luồng chính Redis, chia đều tải ra nhiều node trong Cluster. | Logic phía ứng dụng phức tạp hơn (tính toán bucket, gom dữ liệu). |
| **Capping / Trimming (LTRIM)** | Đơn giản, đảm bảo kích thước key luôn trong ngưỡng an toàn. | Mất dữ liệu cũ (chỉ phù hợp với Use Case không yêu cầu giữ lịch sử 100%). |
| **Nén dữ liệu (Compression)** | Giảm băng thông mạng và tiết kiệm RAM của Redis. | Tốn thêm CPU ở phía ứng dụng để nén và giải nén. |
| **Dùng lệnh SCAN thay vì GETALL**| Không gây block cục bộ Redis, an toàn cho hệ thống. | Cần thực hiện nhiều network round-trips, tăng tổng latency xử lý. |

## 7. Best Practices (Thực hành chuẩn)
- **Monitoring & Alerting**: Thiết lập cảnh báo cho Redis `latency`, theo dõi metric `bigkeys` (dùng công cụ `redis-cli --bigkeys` chạy định kỳ vào giờ thấp điểm).
- **Threshold Khuyến Nghị**: 
  - Kiểu String: Không nên vượt quá `10 KB`.
  - Kiểu Collection (Hash, List, Set, ZSet): Không nên vượt quá `5000` phần tử.
- **Serialization Tối Ưu**: Sử dụng các định dạng tuần tự hóa nhỏ gọn như Protobuf, MessagePack thay vì JSON dung lượng lớn.
- **Asynchronous Deletion**: Cấu hình `lazyfree-lazy-eviction yes`, `lazyfree-lazy-expire yes` và `lazyfree-lazy-server-del yes` trong Redis 6.0+ để chuyển việc dọn dẹp các key lớn sang luồng chạy ngầm.
