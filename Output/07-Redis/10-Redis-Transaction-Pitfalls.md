# 10. Redis Transaction Pitfalls

## 1. Problem Context (Bối cảnh Vấn đề)
Trong các hệ thống Enterprise đòi hỏi hiệu năng cao, Redis thường được sử dụng như một In-Memory Data Grid để xử lý các tác vụ liên quan đến tài chính, giỏ hàng, hoặc bộ đếm (counter). Khi cần thực hiện nhiều thao tác thay đổi trạng thái cùng lúc, các lập trình viên thường nghĩ đến việc sử dụng tính năng Transaction của Redis thông qua các lệnh `MULTI`, `EXEC`, `WATCH`.

Tuy nhiên, Transaction trong Redis hoàn toàn khác biệt so với Transaction trong hệ quản trị cơ sở dữ liệu quan hệ (RDBMS) tuân thủ chuẩn ACID. Việc áp dụng tư duy RDBMS vào Redis Transaction thường dẫn đến hai cạm bẫy nghiêm trọng:
1. Đọc dữ liệu bên trong block `MULTI` và hy vọng nhận được kết quả ngay lập tức để xử lý logic.
2. Kỳ vọng Redis sẽ tự động Rollback (hoàn tác) toàn bộ thay đổi nếu có một lệnh gặp lỗi Runtime.

## 2. Problematic Code/Config
Đoạn code Spring Boot dưới đây cố gắng thực hiện chuyển tiền giữa hai tài khoản bằng `SessionCallback` của `RedisTemplate`.

```java
@Service
public class WalletService {
    @Autowired
    private RedisTemplate<String, Object> redisTemplate;

    public void transferBalance(String fromAccount, String toAccount, double amount) {
        redisTemplate.execute(new SessionCallback<List<Object>>() {
            @Override
            public List<Object> execute(RedisOperations operations) throws DataAccessException {
                // Bắt đầu Transaction
                operations.multi();
                
                // LỖI CHẾT NGƯỜI: Lệnh GET sẽ không trả về giá trị thực tế mà trả về NULL 
                // do Redis chỉ xếp hàng (QUEUE) lệnh này.
                Double balance = (Double) operations.opsForValue().get(fromAccount);
                
                // NullPointerException có thể xảy ra hoặc logic kiểm tra luôn sai
                if (balance != null && balance >= amount) {
                    operations.opsForValue().decrement(fromAccount, amount);
                    operations.opsForValue().increment(toAccount, amount);
                }
                
                // Thực thi Transaction
                return operations.exec();
            }
        });
    }
}
```

## 3. Root Cause Analysis
Phân tích nguyên nhân gốc rễ theo cơ chế hoạt động của Redis:

1. **Queued Commands (Lệnh xếp hàng)**: Khi gọi `MULTI`, Redis Client chuyển sang trạng thái Transaction. Bất kỳ lệnh nào được gửi sau đó (bao gồm cả `GET`) đều không được thực thi ngay mà được Redis đưa vào hàng đợi (`QUEUED`). Do đó, Spring Data Redis (hoặc Lettuce/Jedis) sẽ lập tức trả về `null` cho các phương thức read. Logic kiểm tra `balance != null` sẽ luôn thất bại, làm sai lệch hoàn toàn nghiệp vụ.
2. **Không có cơ chế Rollback**: Redis được thiết kế với triết lý tối giản và hiệu năng cao. Nếu một lệnh trong block `MULTI` bị lỗi cú pháp trước khi gọi `EXEC`, toàn bộ transaction bị hủy. Tuy nhiên, nếu lỗi xảy ra ở thời điểm chạy (Runtime Error) do sai kiểu dữ liệu (VD: dùng lệnh `HSET` lên một String key), các lệnh hợp lệ khác trong block vẫn được thực thi bình thường. Không có chuyện Rollback.
3. **Race Condition (Điều kiện tương tranh)**: Ngay cả khi lập trình viên đưa lệnh `GET` ra khỏi block `MULTI`, việc đọc dữ liệu rồi mới mở `MULTI` sẽ sinh ra Race Condition nếu không có cơ chế Locking (như `WATCH`).

## 4. Proposed Solutions
Để giải quyết bài toán giao dịch đồng thời và an toàn trên Redis, chúng ta có hai phương án tiếp cận kiến trúc:
1. **Sử dụng cơ chế Optimistic Locking với lệnh `WATCH`**: Giám sát key trước khi thực hiện Transaction. Nếu key bị thay đổi bởi thread khác, Transaction sẽ thất bại và client có thể retry.
2. **Sử dụng Lua Scripts (`EVAL`)**: Đẩy toàn bộ logic kiểm tra và cập nhật xuống Redis Server dưới dạng một kịch bản Lua. Redis đảm bảo kịch bản Lua được thực thi một cách nguyên tử (Atomic).

## 5. Solution Implementation
Giải pháp tối ưu và chuẩn mực nhất cho Enterprise là sử dụng **Lua Script**. Kịch bản Lua được chạy đơn luồng (single-threaded) trên Redis, loại bỏ hoàn toàn Overhead của việc Lock và Retry.

### Định nghĩa Lua Script (transfer.lua)
```lua
local fromAccount = KEYS[1]
local toAccount = KEYS[2]
local amount = tonumber(ARGV[1])

local currentBalance = tonumber(redis.call('GET', fromAccount) or '0')

if currentBalance >= amount then
    redis.call('DECRBY', fromAccount, amount)
    redis.call('INCRBY', toAccount, amount)
    return 1 -- Success
else
    return 0 -- Insufficient balance
end
```

### Triển khai trên Spring Boot (Java)
```java
@Service
public class WalletService {
    @Autowired
    private StringRedisTemplate stringRedisTemplate;

    private DefaultRedisScript<Long> transferScript;

    @PostConstruct
    public void init() {
        transferScript = new DefaultRedisScript<>();
        transferScript.setLocation(new ClassPathResource("scripts/transfer.lua"));
        transferScript.setResultType(Long.class);
    }

    public boolean transferBalanceSafely(String fromAccount, String toAccount, long amount) {
        List<String> keys = Arrays.asList(fromAccount, toAccount);
        
        // Execute Lua Script atomicaly
        Long result = stringRedisTemplate.execute(
            transferScript, 
            keys, 
            String.valueOf(amount)
        );
        
        return result != null && result == 1L;
    }
}
```

## 6. Trade-offs (Ưu/Nhược điểm)

| Tiêu chí | Sử dụng `WATCH` + `MULTI`/`EXEC` | Sử dụng Lua Script (`EVAL`) |
| :--- | :--- | :--- |
| **Tính nguyên tử (Atomicity)** | Nguyên tử dựa trên Optimistic Lock. Có thể thất bại (abort). | 100% nguyên tử. Script chạy không bị gián đoạn. |
| **Hiệu năng (Performance)** | Thấp khi có tính tương tranh (Contention) cao do phải Retry. | Rất cao. Chỉ tốn 1 RTT (Round Trip Time) đến mạng. |
| **Network Overhead** | Tốn nhiều Network I/O (nhiều lệnh gọi qua lại giữa Client-Server). | Cực thấp (gửi script 1 lần bằng `SCRIPT LOAD`, sau đó gọi qua SHA). |
| **Bảo trì / Debug** | Dễ debug trực tiếp trên code Java/Node.js. | Khó debug hơn do code nằm trong Lua Script. |
| **Khả năng mở rộng (Cluster)** | Phức tạp, tất cả key phải nằm trên cùng một Hash Slot. | Cũng yêu cầu các key phải thuộc chung một Hash Slot. |

## 7. Best Practices (Thực hành chuẩn)
1. **Ưu tiên Lua Script cho các thao tác phức tạp**: Đối với các logic Read-Compute-Write, luôn sử dụng Lua Script thay vì `MULTI`/`EXEC` để đảm bảo tính nguyên tử tuyệt đối và tránh lỗi logic do `QUEUED` command.
2. **Sử dụng Hash Tags trong Redis Cluster**: Khi thao tác với nhiều key trong cùng một transaction/script (như `fromAccount` và `toAccount`), luôn sử dụng Hash Tags (VD: `{user:123}:wallet` và `{user:123}:point`) để buộc các key này được phân bổ vào cùng một Slot trên Redis Cluster.
3. **Giữ Lua Script ngắn gọn và nhanh chóng**: Redis là hệ thống đơn luồng (đối với engine thực thi). Một kịch bản Lua mất quá nhiều thời gian xử lý sẽ làm chặn (block) toàn bộ các Request khác trên hệ thống.
4. **Tuyệt đối không kỳ vọng Rollback**: Hãy xây dựng cơ chế Compensating Transaction (Saga/Compensating Event) ở tầng Application nếu nghiệp vụ thực sự cần rollback thay vì ép Redis làm việc đó.
