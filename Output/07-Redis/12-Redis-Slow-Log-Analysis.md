# 12. Redis Slow Log Analysis (12. Phân tích Slow Log trong Redis)

## 1. Problem Context (Bối cảnh Vấn đề)
In a high-throughput enterprise application, Redis operations suddenly experience high latency and occasional timeouts. (Trong một ứng dụng doanh nghiệp có thông lượng cao, các thao tác Redis đột ngột gặp phải độ trễ lớn và thỉnh thoảng bị quá thời gian.) The application uses Redis for caching and session management. (Ứng dụng sử dụng Redis để lưu trữ đệm và quản lý phiên làm việc.) Monitoring tools alert that the Redis CPU usage is spiking, and application response times degrade significantly. (Các công cụ giám sát cảnh báo rằng mức sử dụng CPU của Redis đang tăng vọt, và thời gian phản hồi của ứng dụng giảm sút nghiêm trọng.)

## 2. Problematic Code/Config (Mã/Cấu hình gây lỗi)
The application executes commands that have high time complexity over large datasets. (Ứng dụng thực thi các lệnh có độ phức tạp thời gian cao trên tập dữ liệu lớn.)

```java
// Retrieving all keys to find user sessions. (Lấy tất cả các khóa để tìm phiên người dùng.)
Set<String> keys = redisTemplate.keys("session:user:*");

// Using SMEMBERS on a massive set. (Sử dụng SMEMBERS trên một tập hợp khổng lồ.)
Set<String> members = redisTemplate.opsForSet().members("active_users_set");
```

## 3. Root Cause Analysis (Phân tích nguyên nhân gốc rễ)
Redis operates primarily on a single-threaded event loop architecture. (Redis hoạt động chủ yếu trên kiến trúc vòng lặp sự kiện đơn luồng.) When a command like `KEYS *` or `SMEMBERS` is executed on a large dataset, it takes a long time to complete (O(N) complexity). (Khi một lệnh như `KEYS *` hoặc `SMEMBERS` được thực thi trên tập dữ liệu lớn, nó mất nhiều thời gian để hoàn thành (độ phức tạp O(N)).) Because Redis executes commands sequentially, this long-running command blocks all other pending operations. (Bởi vì Redis thực thi các lệnh một cách tuần tự, lệnh chạy lâu này chặn tất cả các hoạt động đang chờ xử lý khác.) This results in connection timeouts and increased latency across the entire system. (Điều này dẫn đến quá thời gian kết nối và tăng độ trễ trên toàn bộ hệ thống.) The slow log is not properly configured, making it difficult to detect these blocking commands. (Slow log không được cấu hình đúng cách, làm cho việc phát hiện các lệnh gây tắc nghẽn này trở nên khó khăn.)

## 4. Proposed Solutions (Các giải pháp đề xuất)
1. Configure and monitor the Redis slow log to identify blocking commands. (Cấu hình và giám sát slow log của Redis để xác định các lệnh gây tắc nghẽn.)
2. Replace O(N) commands like `KEYS` and `SMEMBERS` with their iterative counterparts like `SCAN` and `SSCAN`. (Thay thế các lệnh O(N) như `KEYS` và `SMEMBERS` bằng các phiên bản lặp của chúng như `SCAN` và `SSCAN`.)
3. Use data structures optimally and avoid storing massive elements in a single set, hash, or list. (Sử dụng các cấu trúc dữ liệu một cách tối ưu và tránh lưu trữ các phần tử khổng lồ trong một set, hash, hoặc list duy nhất.)
4. Set appropriate application-level timeouts and implement circuit breakers. (Thiết lập các thời gian chờ phù hợp ở cấp ứng dụng và triển khai circuit breaker.)

## 5. Solution Implementation (Triển khai giải pháp)
First, properly configure the Redis slow log in `redis.conf` or via `CONFIG SET`. (Đầu tiên, cấu hình đúng slow log của Redis trong `redis.conf` hoặc thông qua `CONFIG SET`.)

```bash
# Log commands taking longer than 10,000 microseconds (10 milliseconds). (Ghi nhật ký các lệnh mất nhiều hơn 10.000 microgiây (10 mili giây).)
CONFIG SET slowlog-log-slower-than 10000

# Keep the last 128 slow log entries. (Giữ lại 128 mục slow log cuối cùng.)
CONFIG SET slowlog-max-len 128
```

Next, refactor the application code to use `SCAN` instead of `KEYS`. (Tiếp theo, tái cấu trúc mã ứng dụng để sử dụng `SCAN` thay vì `KEYS`.)

```java
// Iteratively scan for keys to avoid blocking the Redis thread. (Quét lặp để tìm khóa nhằm tránh chặn luồng Redis.)
ScanOptions options = ScanOptions.scanOptions().match("session:user:*").count(100).build();
Cursor<byte[]> cursor = redisTemplate.getConnectionFactory().getConnection().scan(options);

List<String> keys = new ArrayList<>();
while (cursor.hasNext()) {
    keys.add(new String(cursor.next()));
}
cursor.close();
```

## 6. Trade-offs (Ưu/Nhược điểm)
| Solution (Giải pháp) | Pros (Ưu điểm) | Cons (Nhược điểm) |
|---|---|---|
| `KEYS` command (Lệnh `KEYS`) | Simple to implement. (Dễ triển khai.) | Blocks Redis, degrades performance heavily. (Chặn Redis, làm suy giảm hiệu suất nặng nề.) |
| `SCAN` command (Lệnh `SCAN`) | Non-blocking, safe for production use. (Không chặn, an toàn để sử dụng trong môi trường sản xuất.) | Returns partial results per call, may return duplicate elements requiring client-side deduplication. (Trả về kết quả một phần cho mỗi lần gọi, có thể trả về các phần tử trùng lặp yêu cầu loại bỏ trùng lặp ở phía máy khách.) |
| Slow Log Monitoring (Giám sát Slow Log) | Provides deep insights into problematic commands. (Cung cấp cái nhìn sâu sắc về các lệnh có vấn đề.) | Requires integration with external monitoring systems for proactive alerting. (Yêu cầu tích hợp với các hệ thống giám sát bên ngoài để cảnh báo chủ động.) |

## 7. Best Practices (Thực hành chuẩn)
1. **Never use `KEYS` in production**: Always use `SCAN`, `HSCAN`, `ZSCAN`, or `SSCAN` for iteration. (**Không bao giờ sử dụng `KEYS` trong môi trường sản xuất**: Luôn sử dụng `SCAN`, `HSCAN`, `ZSCAN`, hoặc `SSCAN` để lặp.)
2. **Monitor Slow Logs Continuously**: Export Redis slow logs to centralized logging systems like ELK or Datadog for automated anomaly detection. (**Giám sát Slow Logs liên tục**: Xuất slow log của Redis sang các hệ thống ghi nhật ký tập trung như ELK hoặc Datadog để phát hiện bất thường tự động.)
3. **Limit Data Structure Sizes**: Avoid large collections; if a Hash or Set grows beyond a few thousand items, consider partitioning or sharding the data. (**Giới hạn kích thước cấu trúc dữ liệu**: Tránh các tập hợp lớn; nếu một Hash hoặc Set phát triển vượt quá vài nghìn mục, hãy cân nhắc phân vùng hoặc sharding dữ liệu.)
4. **Rename Dangerous Commands**: Use the `rename-command` directive in `redis.conf` to disable commands like `KEYS`, `FLUSHALL`, or `FLUSHDB` in production environments. (**Đổi tên các lệnh nguy hiểm**: Sử dụng chỉ thị `rename-command` trong `redis.conf` để vô hiệu hóa các lệnh như `KEYS`, `FLUSHALL`, hoặc `FLUSHDB` trong các môi trường sản xuất.)
