# 08-Redis-Replication-Delay

## 1. Problem Context (Bối cảnh Vấn đề)
Trong kiến trúc phân tán, Redis thường được triển khai theo mô hình Primary-Replica (Master-Slave) kết hợp với kỹ thuật Read/Write Splitting để mở rộng khả năng xử lý truy vấn đọc.
Tuy nhiên, khi một ứng dụng (client) thực hiện ghi dữ liệu vào Master và ngay lập tức đọc lại dữ liệu đó, client có thể nhận được phiên bản dữ liệu cũ.
Vấn đề này được gọi là "Replication Delay" hoặc "Replication Lag".
Hậu quả điển hình là người dùng cập nhật thông tin cá nhân thành công nhưng khi trang web tải lại, thông tin cũ vẫn hiển thị, gây nhầm lẫn về tính nhất quán của hệ thống.

## 2. Problematic Code/Config
Cấu hình Spring Boot kết nối tới cụm Redis với chính sách luôn đọc từ Replica (`ReadFrom.REPLICA`):

```java
@Configuration
public class RedisConfig {
    @Bean
    public LettuceConnectionFactory redisConnectionFactory() {
        LettuceClientConfiguration clientConfig = LettuceClientConfiguration.builder()
                .readFrom(ReadFrom.REPLICA) // Luôn định tuyến yêu cầu đọc tới Replica
                .build();
        RedisStandaloneConfiguration serverConfig = new RedisStandaloneConfiguration("master-host", 6379);
        return new LettuceConnectionFactory(serverConfig, clientConfig);
    }
}
```

Đoạn code gây lỗi khi thực hiện ghi rồi đọc ngay lập tức:

```java
public UserProfile updateProfile(String userId, UserProfile newProfile) {
    // 1. Ghi vào Master
    redisTemplate.opsForValue().set("user_profile:" + userId, newProfile);
    
    // 2. Đọc lại ngay lập tức (ReadFrom.REPLICA sẽ định tuyến request này tới Replica)
    // Nếu quá trình đồng bộ chưa hoàn tất, kết quả trả về sẽ là dữ liệu cũ (Stale Data)
    UserProfile updatedProfile = (UserProfile) redisTemplate.opsForValue().get("user_profile:" + userId);
    
    return updatedProfile;
}
```

## 3. Root Cause Analysis
- **Bản chất Asynchronous Replication**: Cơ chế sao chép của Redis mặc định là bất đồng bộ (Asynchronous Replication). Khi Master xử lý xong một lệnh ghi, nó trả về phản hồi thành công cho client ngay lập tức, sau đó mới đẩy lệnh này vào Replication Backlog và gửi đến các Replica.
- **Độ trễ mạng và Xử lý**: Việc truyền tải dữ liệu qua hạ tầng mạng, cùng với thời gian Replica cần để thực thi lệnh từ Replication Buffer, tạo ra một khoảng trễ (Replication Lag).
- **Blocking Operations**: Nếu Replica đang thực thi một script Lua nặng hoặc một lệnh tốn kém thời gian (như `KEYS *`), quá trình áp dụng dữ liệu từ Master sẽ bị nghẽn, làm tăng thêm độ trễ.
- **Full Resynchronization**: Khi kết nối mạng giữa Master và Replica không ổn định, hoặc `repl-backlog-size` quá nhỏ khiến buffer bị ghi đè, Replica sẽ phải thực hiện đồng bộ toàn phần (Full Resync). Quá trình tải file RDB và áp dụng lại vào bộ nhớ sẽ khiến lag tăng đột biến.

## 4. Proposed Solutions
- **Giải pháp 1: Chuyển hướng đọc về Master sau khi ghi (Write-then-Read-Master)**: Theo dõi các client/người dùng vừa thực hiện ghi. Trong một khoảng thời gian ngắn (ví dụ: 5-10 giây sau khi ghi), mọi yêu cầu đọc từ người dùng đó sẽ được định tuyến thẳng về Master.
- **Giải pháp 2: Sử dụng lệnh `WAIT` (Synchronous Replication)**: Ép Redis Master phải đợi cho đến khi ít nhất N Replica đã xác nhận lệnh ghi thành công rồi mới trả kết quả cho client.
- **Giải pháp 3: Đọc dựa trên Replication Offset (Offset-based Read)**: Client lưu lại Replication Offset cuối cùng khi ghi, sau đó khi đọc sẽ kiểm tra xem Replica đã đạt đến offset đó chưa.
- **Giải pháp 4: Cache cục bộ (Local Cache)**: Client tự giữ lại giá trị vừa ghi vào bộ nhớ RAM cục bộ trong vài giây để tự phục vụ mà không cần truy vấn lại Redis ngay lập tức.

## 5. Solution Implementation
Triển khai Giải pháp 2 (Sử dụng lệnh `WAIT`) bằng Spring Data Redis để chuyển từ bất đồng bộ sang đồng bộ có điều kiện, đảm bảo Eventual Consistency được thắt chặt thành Strong Consistency tại thời điểm ghi:

```java
import org.springframework.data.redis.core.RedisTemplate;
import org.springframework.data.redis.core.SessionCallback;
import org.springframework.data.redis.core.RedisOperations;
import org.springframework.stereotype.Service;

import java.util.List;

@Service
public class RedisReplicationService {

    private final RedisTemplate<String, Object> redisTemplate;

    public RedisReplicationService(RedisTemplate<String, Object> redisTemplate) {
        this.redisTemplate = redisTemplate;
    }

    /**
     * Cập nhật dữ liệu và chờ đợi ít nhất 1 Replica đồng bộ thành công trong tối đa 1000ms.
     */
    public boolean updateProfileWithWait(String userId, UserProfile newProfile) {
        String key = "user_profile:" + userId;
        
        List<Object> results = redisTemplate.execute(new SessionCallback<List<Object>>() {
            @Override
            public List<Object> execute(RedisOperations operations) {
                // Đảm bảo cùng một kết nối mạng được sử dụng cho cả SET và WAIT bằng Transaction
                operations.multi();
                
                operations.opsForValue().set(key, newProfile);
                
                // Lệnh WAIT: yêu cầu ít nhất 1 Replica xác nhận, timeout 1000 milliseconds
                operations.getConnectionFactory().getConnection()
                        .commands().waitReplicas(1, 1000);
                        
                return operations.exec();
            }
        });
        
        // results.get(1) chứa kết quả của lệnh WAIT (số lượng Replica đã xác nhận)
        Long replicasAcknowledged = (Long) results.get(1);
        
        if (replicasAcknowledged == null || replicasAcknowledged < 1) {
            // Replication delay hoặc Replica down, có thể ném Exception hoặc handle tùy nghiệp vụ
            throw new RuntimeException("Data was not replicated within the timeout period.");
        }
        
        return true;
    }
}
```

## 6. Trade-offs (Ưu/Nhược điểm)

| Giải pháp | Ưu điểm | Nhược điểm |
|---|---|---|
| **Write-then-Read-Master** | Đảm bảo 100% client ghi nhận được dữ liệu mới. Không làm chậm tốc độ ghi. | Tăng tải cho Master. Đòi hỏi cơ chế lưu trạng thái người dùng (session/token). |
| **Sử dụng lệnh `WAIT`** | Dễ triển khai. Đảm bảo dữ liệu đã có trên ít nhất N Replica. | Làm tăng độ trễ (latency) của lệnh ghi. Tắc nghẽn nếu Replica bị chậm hoặc chết. |
| **Offset-based Read** | Tránh đọc dữ liệu cũ mà không dồn tải lên Master. | Cần tuỳ biến thư viện kết nối (Lettuce/Jedis) sâu. Phức tạp để vận hành. |
| **Local Cache** | Latency bằng 0 cho lần đọc tiếp theo. Giảm tải cho toàn bộ hệ thống. | Tiêu tốn RAM của Server. Có rủi ro mất đồng bộ giữa các instance ứng dụng. |

## 7. Best Practices (Thực hành chuẩn)
- **Điều chỉnh `repl-backlog-size`**: Cấu hình tham số `repl-backlog-size` đủ lớn (thường >= 100MB cho các hệ thống tải cao) để tránh Full Resync không mong muốn khi mạng chập chờn.
- **Giám sát Replication Lag**: Tích hợp Prometheus và Grafana để liên tục giám sát metrics `master_repl_offset` và `slave_repl_offset`. Thiết lập Alert khi chênh lệch offset (Lag) vượt quá ngưỡng cho phép.
- **Phân loại Data Criticality**: Không áp dụng `WAIT` cho mọi dữ liệu. Chỉ áp dụng mô hình Strong Consistency cho dữ liệu cốt lõi (như số dư, quyền truy cập). Dữ liệu ít quan trọng nên chấp nhận Eventual Consistency để tối ưu Throughput.
- **Tách biệt Data Store**: Redis chủ yếu đóng vai trò Cache. Nếu yêu cầu tính nhất quán quá khắt khe, hãy ưu tiên sử dụng RDBMS mạnh về ACID làm Source of Truth.
