# 09. Redis Split-Brain
(09. Split-Brain trong Redis)

## 1. Problem Context (Bối cảnh Vấn đề)
(1. Bối cảnh Vấn đề)

In a highly available Redis Sentinel deployment, a network partition can divide the nodes into two isolated groups.
(Trong một mô hình triển khai Redis Sentinel tính sẵn sàng cao, một sự chia cắt mạng có thể chia các node thành hai nhóm bị cô lập.)
If a master node is isolated from the majority of Sentinels but can still communicate with some clients, the majority group will elect a new master.
(Nếu một node master bị cô lập khỏi phần lớn các Sentinel nhưng vẫn có thể giao tiếp với một số client, nhóm đa số sẽ bầu ra một master mới.)
This results in two active master nodes accepting write operations simultaneously.
(Điều này dẫn đến việc có hai node master cùng hoạt động và chấp nhận các thao tác ghi đồng thời.)
When the network partition is resolved, the old master is demoted to a replica and its data is overwritten by the new master, causing permanent data loss for all writes accepted by the old master during the partition.
(Khi sự chia cắt mạng được khắc phục, master cũ bị giáng cấp xuống thành replica và dữ liệu của nó bị ghi đè bởi master mới, gây mất dữ liệu vĩnh viễn cho tất cả các bản ghi mà master cũ đã chấp nhận trong suốt quá trình chia cắt mạng.)

## 2. Problematic Code/Config
(2. Code/Cấu hình gây lỗi)

The following `redis.conf` configuration is vulnerable to Split-Brain because it does not restrict writes when replicas are unavailable.
(Cấu hình `redis.conf` sau đây dễ bị lỗi Split-Brain vì nó không hạn chế các thao tác ghi khi các replica không khả dụng.)

```text
# Problematic redis.conf on Master
# Cấu hình redis.conf gây lỗi trên Master
bind 0.0.0.0
port 6379
protected-mode no
# No minimum replica configurations set
# Không có cấu hình replica tối thiểu nào được thiết lập
```

## 3. Root Cause Analysis
(3. Phân tích nguyên nhân cốt lõi)

The root cause of Redis Split-Brain is the lack of strict consistency guarantees and write restrictions during network partitions.
(Nguyên nhân cốt lõi của lỗi Split-Brain trong Redis là do thiếu các cam kết nhất quán nghiêm ngặt và các hạn chế ghi trong quá trình chia cắt mạng.)
Redis prioritizes availability and performance over strong consistency (Eventual Consistency).
(Redis ưu tiên tính khả dụng và hiệu suất hơn là tính nhất quán mạnh (Nhất quán cuối).)
When a network partition occurs, Sentinel instances detect the master's failure via quorum and promote a replica to master.
(Khi một sự chia cắt mạng xảy ra, các phiên bản Sentinel phát hiện sự cố của master thông qua túc số (quorum) và thăng cấp một replica lên thành master.)
However, the original master does not automatically step down if it loses connection to the Sentinels; it continues to serve clients connected to its side of the partition.
(Tuy nhiên, master ban đầu không tự động từ bỏ quyền nếu nó mất kết nối với các Sentinel; nó vẫn tiếp tục phục vụ các client được kết nối ở phía của nó trong vùng chia cắt mạng.)
Since Redis asynchronous replication does not require acknowledgement from replicas before confirming writes to the client, the isolated master blindly accepts new data.
(Bởi vì quá trình nhân bản bất đồng bộ của Redis không yêu cầu xác nhận từ các replica trước khi xác nhận các thao tác ghi cho client, nên master bị cô lập tiếp tục chấp nhận dữ liệu mới một cách mù quáng.)
Upon network recovery, the isolated master syncs with the newly elected master by flushing its own dataset, resulting in the deletion of all partitioned writes.
(Khi mạng được khôi phục, master bị cô lập đồng bộ với master mới được bầu bằng cách xóa sạch tập dữ liệu của chính nó, dẫn đến việc xóa toàn bộ các thao tác ghi trong thời gian chia cắt.)

## 4. Proposed Solutions
(4. Các giải pháp đề xuất)

There are two primary solutions to mitigate Redis Split-Brain in a Sentinel or Cluster topology.
(Có hai giải pháp chính để giảm thiểu lỗi Split-Brain của Redis trong kiến trúc Sentinel hoặc Cluster.)
1. Configuration Restrictions: Configure `min-replicas-to-write` and `min-replicas-max-lag` to prevent the master from accepting writes if it cannot communicate with enough replicas.
(1. Hạn chế qua cấu hình: Cấu hình `min-replicas-to-write` và `min-replicas-max-lag` để ngăn master chấp nhận các thao tác ghi nếu nó không thể giao tiếp với đủ số lượng replica.)
2. Redlock Algorithm or ZooKeeper/etcd: Use a distributed consensus system or locking algorithm to ensure only a valid master can acquire the lock for critical operations.
(2. Thuật toán Redlock hoặc ZooKeeper/etcd: Sử dụng một hệ thống đồng thuận phân tán hoặc thuật toán khóa để đảm bảo chỉ có master hợp lệ mới có thể giành được khóa cho các thao tác quan trọng.)
3. Use Redis Cluster: While Redis Cluster can still suffer from data loss during partitions, node timeout settings (`cluster-node-timeout`) can quickly stop the isolated master from accepting writes.
(3. Sử dụng Redis Cluster: Mặc dù Redis Cluster vẫn có thể bị mất dữ liệu trong quá trình chia cắt, các cài đặt timeout của node (`cluster-node-timeout`) có thể nhanh chóng ngăn chặn master bị cô lập chấp nhận các thao tác ghi.)

The most standard enterprise solution for Redis Sentinel is updating the master node's replication configuration to enforce a minimum number of healthy replicas.
(Giải pháp doanh nghiệp tiêu chuẩn nhất cho Redis Sentinel là cập nhật cấu hình nhân bản của node master để bắt buộc phải có một số lượng tối thiểu các replica khỏe mạnh.)

## 5. Solution Implementation
(5. Triển khai Giải pháp)

To safely resolve this, update your `redis.conf` with the following parameters on all nodes.
(Để giải quyết vấn đề này một cách an toàn, hãy cập nhật các tham số sau trong file `redis.conf` trên tất cả các node.)

```text
# Standard Enterprise redis.conf
# Cấu hình redis.conf chuẩn Enterprise
bind 0.0.0.0
port 6379
protected-mode yes

# Require at least 1 replica to be connected and online
# Yêu cầu ít nhất 1 replica được kết nối và trực tuyến
min-replicas-to-write 1

# Require the replica to acknowledge writes within 10 seconds
# Yêu cầu replica xác nhận các thao tác ghi trong vòng 10 giây
min-replicas-max-lag 10
```

From the Java Spring Boot client perspective, you must handle the `RedisSystemException` or `RedisCommandTimeoutException` that occurs when the master rejects writes because of insufficient replicas.
(Từ góc độ của client Java Spring Boot, bạn phải xử lý các ngoại lệ `RedisSystemException` hoặc `RedisCommandTimeoutException` xảy ra khi master từ chối các thao tác ghi do không đủ số lượng replica.)

```java
import org.springframework.data.redis.core.RedisTemplate;
import org.springframework.data.redis.RedisSystemException;
import org.springframework.stereotype.Service;
import io.lettuce.core.RedisCommandTimeoutException;

@Service
public class RedisSafeService {
    // Injecting RedisTemplate
    // Tiêm RedisTemplate
    private final RedisTemplate<String, Object> redisTemplate;

    public RedisSafeService(RedisTemplate<String, Object> redisTemplate) {
        this.redisTemplate = redisTemplate;
    }

    public void safeWrite(String key, Object value) {
        // Attempting to safely write to Redis
        // Cố gắng ghi an toàn vào Redis
        try {
            redisTemplate.opsForValue().set(key, value);
        } catch (RedisSystemException | RedisCommandTimeoutException ex) {
            // Master has rejected the write because of min-replicas constraints or network failure
            // Master đã từ chối thao tác ghi do các ràng buộc min-replicas hoặc lỗi mạng
            System.err.println("Write rejected due to replication failure: " + ex.getMessage());
            // Fallback strategy: Write to DB, alert admins, or return 503 Service Unavailable
            // Chiến lược dự phòng: Ghi vào CSDL, cảnh báo quản trị viên, hoặc trả về lỗi 503 Service Unavailable
        }
    }
}
```

## 6. Trade-offs
(6. Ưu/Nhược điểm)

Here is the evaluation of using `min-replicas-to-write`.
(Dưới đây là phần đánh giá việc sử dụng `min-replicas-to-write`.)

| Aspect (Khía cạnh) | Impact (Tác động) | Description (Mô tả) |
| --- | --- | --- |
| Data Consistency (Tính nhất quán dữ liệu) | High (Cao) | Significantly reduces the window of data loss during a split-brain scenario. (Giảm đáng kể khoảng thời gian có thể mất dữ liệu trong kịch bản split-brain.) |
| Availability (Tính khả dụng) | Lower (Thấp hơn) | The master will stop accepting writes if replicas lag or disconnect, sacrificing availability for consistency. (Master sẽ ngừng chấp nhận các thao tác ghi nếu các replica bị trễ hoặc ngắt kết nối, hy sinh tính khả dụng để đổi lấy sự nhất quán.) |
| Performance (Hiệu suất) | Medium (Trung bình) | Latency might spike slightly if network conditions degrade, but replication remains asynchronous. (Độ trễ có thể tăng nhẹ nếu điều kiện mạng suy giảm, nhưng quá trình nhân bản vẫn là bất đồng bộ.) |
| Complexity (Độ phức tạp) | Low (Thấp) | Trivial to configure in `redis.conf`, but requires client applications to handle write rejections gracefully. (Cấu hình đơn giản trong `redis.conf`, nhưng yêu cầu các ứng dụng client phải xử lý việc từ chối ghi một cách cẩn thận.) |

## 7. Best Practices
(7. Thực hành chuẩn)

In an enterprise environment, always prioritize strict monitoring and robust fallback mechanisms.
(Trong môi trường doanh nghiệp, hãy luôn ưu tiên việc giám sát nghiêm ngặt và các cơ chế dự phòng mạnh mẽ.)
- **Always configure `min-replicas-to-write` and `min-replicas-max-lag`** on Redis master nodes where data loss is unacceptable.
(Luôn cấu hình `min-replicas-to-write` và `min-replicas-max-lag` trên các node master Redis nơi không thể chấp nhận việc mất dữ liệu.)
- **Ensure Odd Number of Sentinels**: Deploy at least 3 Sentinel instances in different Availability Zones to prevent quorum failures.
(Đảm bảo số lượng Sentinel lẻ: Triển khai ít nhất 3 phiên bản Sentinel ở các Vùng sẵn sàng khác nhau để ngăn ngừa lỗi túc số.)
- **Client-Side Resilience**: Configure Spring Boot clients to fail-fast and retry on alternative nodes or fall back to the primary relational database.
(Khả năng phục hồi phía Client: Cấu hình các client Spring Boot thất bại nhanh (fail-fast) và thử lại trên các node thay thế hoặc dự phòng bằng cơ sở dữ liệu quan hệ chính.)
- **Monitor Network Partitions**: Use tools like Prometheus and Grafana to track `connected_slaves` and `master_repl_offset` metrics aggressively.
(Giám sát chia cắt mạng: Sử dụng các công cụ như Prometheus và Grafana để theo dõi chặt chẽ các chỉ số `connected_slaves` và `master_repl_offset`.)
