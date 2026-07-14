# Chương 18: Idempotency Design (Thiết Kế API Tính Đẳng Cấu)

## 1. Problem Context (Bối cảnh Vấn đề)
Trong các hệ thống phân tán (Distributed Systems) và Microservices, giao tiếp qua mạng không bao giờ đạt độ tin cậy 100%. Khi một client (Frontend, Mobile, hoặc một service khác) gọi một API quan trọng như thanh toán (Payment) hoặc tạo đơn hàng (Create Order), timeout có thể xảy ra. Khi timeout xảy ra, client rơi vào trạng thái không xác định: không rõ request đã được xử lý thành công ở server hay chưa. 
Để đảm bảo tính khả dụng (Availability), các hệ thống thường áp dụng cơ chế tự động thử lại (Retry Mechanism). Tuy nhiên, nếu server đã xử lý request đầu tiên thành công nhưng response bị mất trên đường truyền về client, việc thử lại sẽ dẫn đến tình trạng xử lý trùng lặp dữ liệu (Duplicate Processing). Ví dụ kinh điển là khách hàng bị trừ tiền hai lần (Double Charge) cho cùng một giao dịch.

## 2. Problematic Code/Config
Đoạn code Java/Spring Boot dưới đây mô phỏng một API thanh toán đơn thuần không hỗ trợ Idempotency.

```java
@RestController
@RequestMapping("/api/v1/payments")
public class PaymentController {

    @Autowired
    private PaymentService paymentService;

    @PostMapping("/process")
    public ResponseEntity<PaymentResponse> processPayment(@RequestBody PaymentRequest request) {
        // Giao dịch không có cơ chế chặn duplicate request
        PaymentResponse response = paymentService.charge(request.getUserId(), request.getAmount());
        return ResponseEntity.ok(response);
    }
}

@Service
public class PaymentService {
    @Transactional
    public PaymentResponse charge(Long userId, BigDecimal amount) {
        // Trừ tiền user và lưu lịch sử giao dịch
        userRepository.deductBalance(userId, amount);
        transactionRepository.save(new Transaction(userId, amount));
        return new PaymentResponse("SUCCESS", "Payment processed");
    }
}
```

## 3. Root Cause Analysis
- **Mạng máy tính không đáng tin cậy (Unreliable Networks)**: Timeout xảy ra không đồng nghĩa với việc request bị thất bại. Nó có thể thất bại trước khi đến server, hoặc server đã xử lý xong nhưng network bị ngắt khi trả response.
- **Thiếu định danh duy nhất (Lack of Unique Identifier)**: Server không có cách nào phân biệt được một request mới hay một request retry từ client. Nó coi mọi incoming request là độc lập.
- **Thiếu tính đẳng cấu (Lack of Idempotency)**: Hàm `charge()` thực thi trừ tiền (deductBalance) mỗi khi được gọi. Một hàm toán học $f(x)$ được gọi là Idempotent nếu $f(f(x)) = f(x)$. API POST mặc định không có tính chất này theo chuẩn HTTP semantics.

## 4. Proposed Solutions
1. **Sử dụng Database Unique Constraint**: Dựa vào tính chất ACID của RDBMS, tạo ra một Unique Index cho một trường định danh (ví dụ `transaction_ref`). Rất an toàn nhưng áp lực (load) đẩy trực tiếp vào Database.
2. **Optimistic Locking (Khóa lạc quan)**: Sử dụng trường `version` trong entity để đảm bảo tính nhất quán khi cập nhật trạng thái. Thường kết hợp cho các tác vụ cập nhật (PUT/PATCH).
3. **Sử dụng Redis + Idempotency Key (Khuyến nghị)**: Yêu cầu client sinh ra một chuỗi duy nhất (ví dụ: UUIDv4) và gửi kèm trong HTTP Header `Idempotency-Key`. Server sẽ sử dụng Redis để lưu trạng thái của request này. Nếu request bị lặp lại, server sẽ kiểm tra trong Redis và trả về kết quả đã cache mà không thực thi lại logic nghiệp vụ.

## 5. Solution Implementation
Triển khai giải pháp sử dụng Redis và `Idempotency-Key` với Spring Boot.

**Bước 1: Cấu hình Redis Cache cho Idempotency**

```java
@Service
public class IdempotencyService {
    @Autowired
    private StringRedisTemplate redisTemplate;

    public boolean tryLockRequest(String idempotencyKey) {
        // Lưu key vào Redis với thời gian sống (TTL) là 24 giờ. SETNX (Set if Not Exists)
        Boolean success = redisTemplate.opsForValue()
            .setIfAbsent("IDEMPOTENCY:" + idempotencyKey, "PROCESSING", 24, TimeUnit.HOURS);
        return Boolean.TRUE.equals(success);
    }

    public void completeRequest(String idempotencyKey, String responseJson) {
        redisTemplate.opsForValue().set("IDEMPOTENCY:" + idempotencyKey, responseJson, 24, TimeUnit.HOURS);
    }

    public String getCachedResponse(String idempotencyKey) {
        return redisTemplate.opsForValue().get("IDEMPOTENCY:" + idempotencyKey);
    }
}
```

**Bước 2: Cập nhật Controller với cơ chế chặn trùng lặp**

```java
@RestController
@RequestMapping("/api/v2/payments")
public class PaymentController {

    @Autowired
    private PaymentService paymentService;
    @Autowired
    private IdempotencyService idempotencyService;
    @Autowired
    private ObjectMapper objectMapper;

    @PostMapping("/process")
    public ResponseEntity<?> processPayment(
            @RequestHeader("Idempotency-Key") String idempotencyKey,
            @RequestBody PaymentRequest request) throws Exception {
        
        if (idempotencyKey == null || idempotencyKey.isEmpty()) {
            return ResponseEntity.badRequest().body("Missing Idempotency-Key header");
        }

        // Cố gắng khóa request bằng Redis SETNX
        if (!idempotencyService.tryLockRequest(idempotencyKey)) {
            String cachedResponse = idempotencyService.getCachedResponse(idempotencyKey);
            if ("PROCESSING".equals(cachedResponse)) {
                return ResponseEntity.status(HttpStatus.CONFLICT).body("Request is currently being processed");
            }
            // Trả về response đã lưu từ lần gọi trước
            PaymentResponse response = objectMapper.readValue(cachedResponse, PaymentResponse.class);
            return ResponseEntity.ok(response);
        }

        try {
            // Thực thi logic nghiệp vụ
            PaymentResponse response = paymentService.charge(request.getUserId(), request.getAmount());
            
            // Lưu kết quả xử lý thành công
            idempotencyService.completeRequest(idempotencyKey, objectMapper.writeValueAsString(response));
            return ResponseEntity.ok(response);
        } catch (Exception e) {
            // Xóa khóa nếu xảy ra lỗi (có thể retry)
            // Cần truy cập redisTemplate trực tiếp hoặc wrap phương thức
            throw e;
        }
    }
}
```

## 6. Trade-offs (Ưu/Nhược điểm)

| Giải pháp | Ưu điểm | Nhược điểm |
| :--- | :--- | :--- |
| **Database Unique Constraint** | ACID Compliant, không cần thêm infrastructure mới, dễ bảo trì. | Database có thể bị bottleneck (Thắt cổ chai) khi request retry liên tục. |
| **Redis + Idempotency-Key** | Tốc độ siêu nhanh, chặn spam request ngay tại Application Layer, giảm tải cho Database. | Yêu cầu phải triển khai Redis, có thể gặp rủi ro nếu Redis bị crash (Redis persistence cần được cấu hình chuẩn). |
| **Optimistic Locking** | Tốt cho xử lý Update đồng thời, tránh Lost Updates. | Không phù hợp để giải quyết bài toán Idempotency cho Insert (Create resource). |

## 7. Best Practices (Thực hành chuẩn)
- **Chuẩn HTTP Headers**: Luôn sử dụng header tên `Idempotency-Key` (hoặc `X-Idempotency-Key`) từ client. Client nên sinh khóa này bằng UUID v4.
- **Vòng đời Idempotency Key (TTL)**: Không lưu key mãi mãi. Enterprise thông thường sẽ đặt TTL từ 24 giờ đến 30 ngày tùy thuộc vào nghiệp vụ, nhằm tránh memory leak trên Redis.
- **Trạng thái PROCESSING**: Khi request đang xử lý (In-Flight), nếu client gọi tiếp, trả về mã lỗi `HTTP 409 Conflict` (hoặc HTTP 425 Too Early) thay vì block thread chờ đợi.
- **Client Handling**: Client app (iOS/Android/Web) có trách nhiệm giữ nguyên `Idempotency-Key` cũ nếu gặp các mã HTTP Error liên quan đến Network Timeout (504) hoặc 500/502/503.
- **Tầng Database Fallback**: Ngay cả khi đã dùng Redis, thiết kế Database Scheme bắt buộc phải có `Unique Constraint` kết hợp (`user_id`, `idempotency_key`) như phòng tuyến cuối cùng chặn Double Charge.
