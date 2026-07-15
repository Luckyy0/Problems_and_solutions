# 04. Redis Memory OOM (Out Of Memory)

## 1. Problem Context (Bối cảnh Vấn đề)
Redis is an in-memory database, meaning all data is stored in RAM.
(Redis là một cơ sở dữ liệu in-memory, có nghĩa là toàn bộ dữ liệu được lưu trữ trên RAM.)
When the dataset grows beyond the available physical memory or the configured `maxmemory` limit, Redis encounters an Out Of Memory (OOM) state.
(Khi tập dữ liệu phát triển vượt quá bộ nhớ vật lý khả dụng hoặc giới hạn `maxmemory` đã cấu hình, Redis sẽ gặp phải trạng thái Hết bộ nhớ (OOM).)
This often happens in high-traffic applications where keys are not set with proper Expiration (TTL) or when large spikes of data ingestion occur.
(Điều này thường xảy ra trong các ứng dụng có lưu lượng truy cập cao, nơi các key không được thiết lập Thời gian sống (TTL) phù hợp hoặc khi có sự gia tăng đột biến về lượng dữ liệu được nạp vào.)
As a result, operations that require memory allocation, such as `SET` or `LPUSH`, will start failing, causing cascading failures in the backend system.
(Kết quả là, các thao tác yêu cầu cấp phát bộ nhớ, chẳng hạn như `SET` hoặc `LPUSH`, sẽ bắt đầu thất bại, gây ra các lỗi dây chuyền trong hệ thống backend.)

## 2. Problematic Code/Config
The default Redis configuration does not restrict memory usage.
(Cấu hình Redis mặc định không giới hạn việc sử dụng bộ nhớ.)

```ini
# Default redis.conf (Dangerous for production)
# maxmemory <bytes>
# maxmemory-policy noeviction
```

In the application code, caching data without setting a TTL leads to unbounded memory growth.
(Trong mã nguồn ứng dụng, việc cache dữ liệu mà không thiết lập TTL dẫn đến sự gia tăng bộ nhớ không giới hạn.)

```java
@Service
public class UserService {
    @Autowired
    private RedisTemplate<String, Object> redisTemplate;

    // Bad Practice: No TTL set for cache entries
    // Thực hành xấu: Không thiết lập TTL cho các mục cache
    public void cacheUserProfile(String userId, UserProfile profile) {
        redisTemplate.opsForValue().set("user:profile:" + userId, profile);
    }
}
```

## 3. Root Cause Analysis
By default, the `maxmemory` setting is disabled (or set to 0) on 64-bit systems, which allows Redis to consume memory until the OS kills it via the OOM Killer.
(Theo mặc định, thiết lập `maxmemory` bị vô hiệu hóa (hoặc đặt là 0) trên các hệ thống 64-bit, điều này cho phép Redis tiêu thụ bộ nhớ cho đến khi hệ điều hành tiêu diệt nó thông qua OOM Killer.)
Even if `maxmemory` is set, the default eviction policy is `noeviction`.
(Ngay cả khi `maxmemory` được thiết lập, chính sách thu hồi (eviction policy) mặc định là `noeviction`.)
With `noeviction`, Redis simply returns errors for write commands instead of freeing up space by removing older keys.
(Với `noeviction`, Redis chỉ đơn giản trả về lỗi cho các lệnh ghi thay vì giải phóng không gian bằng cách xóa các key cũ hơn.)
Additionally, unbounded data structures (like endlessly growing Lists or Hashes) and large values (Big Keys) rapidly consume available memory.
(Ngoài ra, các cấu trúc dữ liệu không giới hạn (như List hoặc Hash phát triển vô tận) và các giá trị lớn (Big Keys) nhanh chóng làm tiêu hao bộ nhớ khả dụng.)
Memory fragmentation can also cause the reported memory usage to be much higher than the actual memory used by the keys.
(Sự phân mảnh bộ nhớ cũng có thể khiến mức sử dụng bộ nhớ được báo cáo cao hơn nhiều so với bộ nhớ thực tế mà các key sử dụng.)

## 4. Proposed Solutions
1. **Configure Maxmemory and Eviction Policy**: Set a strict memory limit and choose an appropriate eviction policy like `allkeys-lru` or `volatile-lru`.
(Cấu hình Maxmemory và Chính sách Thu hồi: Đặt giới hạn bộ nhớ nghiêm ngặt và chọn một chính sách thu hồi phù hợp như `allkeys-lru` hoặc `volatile-lru`.)
2. **Implement TTL for All Cache Keys**: Ensure that every cached item has an expiration time so stale data is automatically purged.
(Triển khai TTL cho Tất cả Cache Key: Đảm bảo rằng mỗi mục được cache đều có thời gian hết hạn để dữ liệu cũ tự động được dọn dẹp.)
3. **Monitor and Handle Big Keys**: Use `redis-cli --bigkeys` to identify and break down exceptionally large keys.
(Giám sát và Xử lý Big Keys: Sử dụng lệnh `redis-cli --bigkeys` để xác định và chia nhỏ các key có kích thước đặc biệt lớn.)
4. **Enable Active Memory Defragmentation**: Configure Redis to actively defragment memory to reclaim wasted space.
(Bật Chống Phân mảnh Bộ nhớ Chủ động: Cấu hình Redis để chủ động chống phân mảnh bộ nhớ nhằm thu hồi không gian bị lãng phí.)

## 5. Solution Implementation
Below is the optimized `redis.conf` to prevent OOM errors:
(Dưới đây là tệp `redis.conf` đã được tối ưu hóa để ngăn chặn lỗi OOM:)

```ini
# redis.conf (Optimized for Production)
# Tối ưu hóa cho môi trường Production

# Set max memory limit (e.g., 2GB)
# Thiết lập giới hạn bộ nhớ tối đa (ví dụ: 2GB)
maxmemory 2gb

# Evict least recently used keys when maxmemory is reached
# Thu hồi các key ít được sử dụng nhất gần đây khi đạt đến giới hạn maxmemory
maxmemory-policy allkeys-lru

# Enable active memory defragmentation (Redis 4.0+)
# Bật tính năng chống phân mảnh bộ nhớ chủ động (Redis 4.0+)
activedefrag yes
```

In the Spring Boot application, always enforce a TTL when storing data.
(Trong ứng dụng Spring Boot, luôn bắt buộc sử dụng TTL khi lưu trữ dữ liệu.)

```java
@Service
public class UserService {
    @Autowired
    private RedisTemplate<String, Object> redisTemplate;

    // Good Practice: Enforce TTL (e.g., 1 hour)
    // Thực hành tốt: Bắt buộc áp dụng TTL (ví dụ: 1 giờ)
    public void cacheUserProfile(String userId, UserProfile profile) {
        redisTemplate.opsForValue().set(
            "user:profile:" + userId, 
            profile, 
            Duration.ofHours(1)
        );
    }
}
```

## 6. Trade-offs (Ưu/Nhược điểm)

| Policy (Chính sách) | Pros (Ưu điểm) | Cons (Nhược điểm) |
|---|---|---|
| `noeviction` | Guarantees no data loss. (Đảm bảo không mất dữ liệu.) | Causes writes to fail and triggers application errors on OOM. (Khiến các thao tác ghi thất bại và gây ra lỗi ứng dụng khi OOM.) |
| `allkeys-lru` | Prevents OOM by keeping only frequently used data. (Ngăn chặn OOM bằng cách chỉ giữ lại dữ liệu thường được sử dụng.) | Might evict keys that were meant to be persistent. (Có thể thu hồi các key được dự định lưu trữ dài hạn.) |
| `volatile-lru` | Protects persistent keys (without TTL) from being evicted. (Bảo vệ các key lưu trữ dài hạn (không có TTL) khỏi bị thu hồi.) | OOM can still occur if all keys have no TTL. (OOM vẫn có thể xảy ra nếu tất cả các key đều không có TTL.) |

## 7. Best Practices (Thực hành chuẩn)
- Always set `maxmemory` to about 70-80% of system RAM to leave room for OS processes and background saving operations like BGSAVE.
(Luôn thiết lập `maxmemory` ở mức khoảng 70-80% RAM của hệ thống để dành không gian cho các tiến trình của hệ điều hành và các thao tác lưu nền như BGSAVE.)
- Choose `allkeys-lru` for pure caching workloads, and `volatile-lru` if you mix caching with persistent data.
(Chọn `allkeys-lru` cho các khối lượng công việc chỉ thuần túy làm cache, và `volatile-lru` nếu bạn kết hợp cache với dữ liệu lưu trữ dài hạn.)
- Implement robust monitoring and set up alerts when memory usage exceeds 80%.
(Triển khai hệ thống giám sát mạnh mẽ và thiết lập cảnh báo khi mức sử dụng bộ nhớ vượt quá 80%.)
- Avoid Big Keys by chunking large data sets into smaller elements (e.g., using Hash fields or smaller Lists).
(Tránh Big Keys bằng cách chia nhỏ các tập dữ liệu lớn thành các phần tử nhỏ hơn (ví dụ: sử dụng các trường của Hash hoặc các List nhỏ hơn).)
