# 02. Improper Transaction Boundaries (Ranh giới giao dịch không hợp lý)

## 1. Problem Context (Bối cảnh Vấn đề)
Trong các ứng dụng Spring Boot, việc quản lý giao dịch (transaction) thường được thực hiện thông qua annotation `@Transactional`. Tuy nhiên, các kỹ sư thường mắc sai lầm khi định nghĩa ranh giới của một giao dịch quá rộng (chứa các tác vụ I/O chậm như gọi API bên ngoài, gửi email) hoặc quá hẹp, dẫn đến tình trạng cạn kiệt kết nối cơ sở dữ liệu (Connection Pool Exhaustion) hoặc khóa (lock) dữ liệu quá lâu gây nghẽn hệ thống.

## 2. Problematic Code/Config
Đoạn mã dưới đây minh họa một phương thức xử lý đơn hàng, trong đó toàn bộ phương thức được đặt trong một giao dịch. Tuy nhiên, nó bao gồm cả việc gọi API thanh toán của bên thứ ba (chậm và không thể dự đoán thời gian phản hồi).

```java
@Service
public class OrderService {

    @Autowired
    private OrderRepository orderRepository;
    
    @Autowired
    private PaymentGatewayClient paymentGatewayClient;

    @Transactional
    public void processOrder(OrderRequest request) {
        // 1. Lưu thông tin đơn hàng vào DB (Cần Transaction)
        Order order = new Order();
        order.setStatus("PENDING");
        order.setAmount(request.getAmount());
        orderRepository.save(order);

        // 2. Gọi API bên thứ 3 (I/O operation CHẬM - KHÔNG nên nằm trong Transaction)
        PaymentResponse payment = paymentGatewayClient.charge(request.getPaymentDetails());

        // 3. Cập nhật trạng thái đơn hàng (Cần Transaction)
        if (payment.isSuccess()) {
            order.setStatus("COMPLETED");
        } else {
            order.setStatus("FAILED");
        }
        orderRepository.save(order);
    }
}
```

## 3. Root Cause Analysis
1. **Connection Pool Starvation (Cạn kiệt Connection Pool)**: Khi `@Transactional` được khai báo ở mức phương thức, Spring sẽ lấy một connection từ pool (như HikariCP) ngay từ khi bắt đầu phương thức và chỉ trả lại khi phương thức kết thúc. Việc gọi `paymentGatewayClient.charge()` có thể mất vài giây. Trong thời gian này, connection bị giữ lại nhưng không làm gì ngoài việc chờ đợi (idle). Nếu có nhiều request đồng thời, toàn bộ connection trong pool sẽ bị chiếm dụng, khiến hệ thống không thể xử lý các truy vấn DB khác.
2. **Lock Hold Time (Thời gian giữ Lock lâu)**: Bất kỳ bản ghi nào bị thay đổi trong transaction có thể bị khóa (Row-level lock). Việc kéo dài transaction qua các cuộc gọi I/O chậm sẽ giữ các khóa này lâu hơn mức cần thiết, làm giảm tính đồng thời (concurrency) và dễ gây ra `Deadlock` hoặc `LockWaitTimeout`.

## 4. Proposed Solutions
- **Tách biệt ranh giới giao dịch (Transaction Propagation)**: Chỉ sử dụng `@Transactional` cho các thao tác trực tiếp với cơ sở dữ liệu. Đẩy các thao tác I/O ra ngoài phạm vi của giao dịch.
- **Sử dụng Programmatic Transaction Management**: Dùng `TransactionTemplate` để quản lý chính xác khối lệnh nào cần giao dịch thay vì dùng Declarative (`@Transactional`).
- **Sử dụng Saga Pattern / Event-Driven Architecture**: Đối với các nghiệp vụ phức tạp liên quan đến hệ thống bên ngoài, sử dụng các pattern phân tán và asynchronous (như Spring Events hoặc Kafka).

## 5. Solution Implementation
Giải pháp tối ưu là tái cấu trúc (refactor) lại mã nguồn để đảm bảo gọi API bên thứ ba nằm ngoài giao dịch cơ sở dữ liệu.

```java
@Service
public class OrderService {

    @Autowired
    private OrderRepository orderRepository;
    
    @Autowired
    private PaymentGatewayClient paymentGatewayClient;
    
    @Autowired
    private OrderTransactionService orderTransactionService;

    // Không dùng @Transactional ở hàm cha
    public void processOrder(OrderRequest request) {
        // 1. Tạo đơn hàng với trạng thái PENDING trong 1 transaction ngắn
        Order order = orderTransactionService.createPendingOrder(request);

        // 2. Gọi API bên thứ 3 (Ngoại vi - Không block DB Connection)
        PaymentResponse payment = paymentGatewayClient.charge(request.getPaymentDetails());

        // 3. Cập nhật kết quả thanh toán trong 1 transaction ngắn khác
        orderTransactionService.updateOrderStatus(order.getId(), payment.isSuccess());
    }
}

// Lớp phụ trách Transaction
@Service
public class OrderTransactionService {

    @Autowired
    private OrderRepository orderRepository;

    @Transactional(propagation = Propagation.REQUIRES_NEW)
    public Order createPendingOrder(OrderRequest request) {
        Order order = new Order();
        order.setStatus("PENDING");
        order.setAmount(request.getAmount());
        return orderRepository.save(order);
    }

    @Transactional(propagation = Propagation.REQUIRES_NEW)
    public void updateOrderStatus(Long orderId, boolean isSuccess) {
        Order order = orderRepository.findById(orderId)
            .orElseThrow(() -> new EntityNotFoundException("Order not found"));
        order.setStatus(isSuccess ? "COMPLETED" : "FAILED");
        orderRepository.save(order);
    }
}
```

## 6. Trade-offs (Ưu/Nhược điểm)

| Giải pháp | Ưu điểm (Pros) | Nhược điểm (Cons) |
|---|---|---|
| Tách lớp Transaction (Refactoring) | Giữ connection tối thiểu, tăng throughput (thông lượng) cao, tránh lock contention. | Phải tạo thêm service hoặc facade (do proxy của Spring không hoạt động khi gọi hàm nội bộ). |
| Sử dụng `TransactionTemplate` | Quản lý block code chính xác, không lo lỗi Self-Invocation của AOP. | Code trở nên cồng kềnh, trộn lẫn business logic và transaction logic. |
| Event-Driven (Saga Pattern) | Khả năng mở rộng tuyệt đối, không block luồng xử lý chính. | Độ phức tạp cao, khó debug, cần cơ chế bù trừ (compensating transaction) nếu lỗi. |

## 7. Best Practices (Thực hành chuẩn)
- **Giữ Giao dịch Càng Ngắn Càng Tốt**: Tuyệt đối không bao gồm RPC, HTTP calls, hoặc I/O (file, network) bên trong ranh giới `@Transactional`.
- **Cẩn thận với Lỗi Tự Gọi (Self-Invocation)**: Trong Spring AOP, gọi một phương thức `@Transactional` từ một phương thức khác trong cùng một class sẽ không kích hoạt giao dịch. Luôn tách ra class khác hoặc lấy proxy từ `ApplicationContext`.
- **Chú ý Exception Rollback**: Mặc định `@Transactional` chỉ rollback đối với các `RuntimeException`. Nếu muốn rollback cả với Checked Exception, hãy sử dụng `@Transactional(rollbackFor = Exception.class)`.
- **Cấu hình HikariCP**: Luôn thiết lập `leakDetectionThreshold` để theo dõi và phát hiện các connection bị giữ quá lâu.
