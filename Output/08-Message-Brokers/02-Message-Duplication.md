# 02. Message Duplication

## 1. Problem Context (Bối cảnh Vấn đề)
Trong các hệ thống phân tán sử dụng Message Broker (như Kafka, RabbitMQ), hiện tượng "Message Duplication" (tin nhắn bị lặp) xảy ra khi một Consumer nhận và xử lý cùng một thông điệp nhiều hơn một lần. Điều này dẫn đến sự sai lệch nghiêm trọng về dữ liệu nghiệp vụ, ví dụ như tài khoản khách hàng bị trừ tiền nhiều lần cho một giao dịch, hoặc hệ thống gửi nhiều email thông báo cho cùng một sự kiện. Vấn đề thường xuất hiện khi mạng lưới không ổn định (network partition), hoặc hệ thống bị crash đột ngột trong quá trình truyền tải và xác nhận (acknowledgment) tin nhắn.

## 2. Problematic Code/Config
Đoạn mã dưới đây là ví dụ điển hình của một Consumer đọc tin nhắn từ Kafka và cập nhật cơ sở dữ liệu nhưng thiếu cơ chế kiểm soát lũy đẳng (Idempotency).

```java
@Service
public class PaymentConsumer {

    private final AccountRepository accountRepository;

    public PaymentConsumer(AccountRepository accountRepository) {
        this.accountRepository = accountRepository;
    }

    @KafkaListener(topics = "payment-events", groupId = "payment-group")
    public void processPayment(PaymentEvent event) {
        // Cập nhật dữ liệu trực tiếp không qua kiểm tra trùng lặp
        accountRepository.deductBalance(event.getAccountId(), event.getAmount());
        
        // Lỗi: Nếu Consumer bị crash sau dòng code này nhưng trước khi commit offset lên Kafka,
        // message sẽ được xử lý lại ở lần khởi động sau, dẫn đến việc trừ tiền nhiều lần.
    }
}
```

## 3. Root Cause Analysis
Phân tích nguyên nhân cốt lõi gây ra việc lặp tin nhắn trong hệ thống Message Broker:
- **At-Least-Once Delivery Semantics**: Hầu hết các Message Broker cung cấp chế độ phân phối "At-Least-Once" (Ít nhất một lần) để đảm bảo không mất mát dữ liệu. Sự đánh đổi là tin nhắn có thể được chuyển giao nhiều lần.
- **Producer Retries**: Khi Producer gửi tin nhắn đến Broker, nếu có sự cố mạng khiến gói tin ACK từ Broker trả về Producer bị thất lạc (timeout), Producer sẽ tự động gửi lại (retry). Kết quả là Broker lưu trữ nhiều bản sao của cùng một tin nhắn.
- **Consumer Failure**: Một Consumer có thể nhận tin nhắn, thực thi logic nghiệp vụ (cập nhật DB thành công) nhưng bị crash, mất kết nối mạng, hoặc quá thời gian timeout trước khi gửi ACK/Commit Offset lại cho Broker. Khi đó, Broker sẽ coi như tin nhắn chưa được xử lý và phân phối lại nó cho Consumer khác (hoặc chính Consumer đó sau khi phục hồi).

## 4. Proposed Solutions
Để giải quyết bài toán Message Duplication, chúng ta cần thiết kế hệ thống xử lý lũy đẳng (Idempotent).
- **Giải pháp 1: Database Idempotency Key (Sử dụng bảng trạng thái)**: Sử dụng một `message_id` duy nhất đi kèm mỗi sự kiện. Consumer sẽ kiểm tra `message_id` này trong cơ sở dữ liệu quan hệ (bằng ràng buộc UNIQUE hoặc bảng lịch sử) trước khi xử lý. 
- **Giải pháp 2: Redis Distributed Lock / Cache**: Lưu `message_id` vào Redis với một TTL (Time-To-Live) nhất định để kiểm tra trùng lặp ở tốc độ cao, giảm áp lực lên cơ sở dữ liệu chính.
- **Giải pháp 3: Idempotent Producer Configuration**: Cấu hình Producer để tránh tạo ra các bản sao tại nguồn do cơ chế retry.

## 5. Solution Implementation
Mã nguồn dưới đây triển khai Giải pháp 1, đảm bảo tính ACID bằng cách sử dụng chung Database Transaction cho nghiệp vụ và lưu trạng thái xử lý tin nhắn.

**Tạo bảng lưu trữ trạng thái thông điệp:**
```sql
CREATE TABLE processed_messages (
    message_id VARCHAR(255) PRIMARY KEY,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
```

**Mã nguồn Consumer đảm bảo tính lũy đẳng:**
```java
@Service
public class PaymentConsumer {

    private final AccountRepository accountRepository;
    private final ProcessedMessageRepository processedMessageRepository;

    public PaymentConsumer(AccountRepository accountRepository, 
                           ProcessedMessageRepository processedMessageRepository) {
        this.accountRepository = accountRepository;
        this.processedMessageRepository = processedMessageRepository;
    }

    @Transactional
    @KafkaListener(topics = "payment-events", groupId = "payment-group")
    public void processPayment(PaymentEvent event) {
        // 1. Kiểm tra tính lũy đẳng (Idempotency) dựa trên messageId duy nhất
        if (processedMessageRepository.existsById(event.getMessageId())) {
            // Tin nhắn đã được xử lý, bỏ qua để tránh lặp nghiệp vụ
            return; 
        }

        // 2. Thực thi logic nghiệp vụ an toàn
        accountRepository.deductBalance(event.getAccountId(), event.getAmount());

        // 3. Lưu lại dấu vết tin nhắn đã xử lý cùng trong một Transaction
        ProcessedMessage processed = new ProcessedMessage();
        processed.setMessageId(event.getMessageId());
        processedMessageRepository.save(processed);
        
        // Nếu hệ thống crash sau bước này, Transaction DB sẽ bị rollback,
        // tin nhắn có thể được xử lý lại nhưng dữ liệu nghiệp vụ không bị sai lệch.
    }
}
```

## 6. Trade-offs (Ưu/Nhược điểm)

| Giải pháp | Ưu điểm | Nhược điểm |
|-----------|---------|------------|
| **Database Transaction + Idempotency Key** | Đảm bảo tính toàn vẹn dữ liệu tuyệt đối (ACID). An toàn cao nhất. | Tăng tải lên Database, có thể gây bottleneck nếu lưu lượng message quá lớn (High throughput). |
| **Redis / In-memory Check** | Hiệu năng cực cao, độ trễ thấp (low latency), thích hợp cho hệ thống phân tán quy mô lớn. | Dữ liệu kiểm tra có thể bị mất nếu Redis crash hoặc cấu hình eviction/TTL sai sót. Yêu cầu vận hành thêm component. |
| **Kafka Idempotent Producer** (`enable.idempotence=true`) | Đơn giản, cấu hình ở cấp độ Client, ngăn ngừa lặp từ phía gửi. | Chỉ giải quyết được lỗi retry từ Producer. Không xử lý được lỗi do Consumer crash hoặc rebalance. |

## 7. Best Practices (Thực hành chuẩn)
- **Thiết kế Consumer lũy đẳng**: Luôn xây dựng Consumer theo tư duy "Idempotent by default" cho các tác vụ thay đổi trạng thái (mutate state). Dù hệ thống phân phối tin nhắn có cam kết Exactly-Once, ứng dụng vẫn cần tự phòng vệ.
- **Sử dụng Global Unique ID**: ID của tin nhắn (`message_id`, `event_id`) phải được sinh ra từ hệ thống gốc (upstream) sớm nhất có thể thay vì ở các hệ thống trung gian, ví dụ như sinh ra cùng lúc với HTTP Request của người dùng.
- **Kết hợp nhiều tầng phòng ngự**: Trong hệ thống Enterprise, kết hợp cấu hình `enable.idempotence=true` ở Producer và lưu trữ `message_id` ở Database hoặc Cache phía Consumer để đạt độ tin cậy tối đa.
- **Database Partitioning cho bảng Idempotency**: Bảng lưu trữ trạng thái xử lý (`processed_messages`) sẽ phình to rất nhanh. Cần áp dụng chiến lược Partitioning (theo ngày/tháng) và Data Retention policy (xóa dữ liệu cũ sau 30-90 ngày tùy vào vòng đời của nghiệp vụ) để duy trì hiệu suất truy vấn.
