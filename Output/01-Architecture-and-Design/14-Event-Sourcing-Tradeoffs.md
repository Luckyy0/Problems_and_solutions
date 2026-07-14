# Chapter 14: Event Sourcing Tradeoffs (Đánh đổi trong Event Sourcing)

## 1. Problem Context (Bối cảnh Vấn đề)
Khi thiết kế kiến trúc Microservices, các kỹ sư thường bị hấp dẫn bởi mô hình Event Sourcing và quyết định thay thế các hệ thống State-based CRUD truyền thống. Tuy nhiên, việc áp dụng Event Sourcing mà không đánh giá đúng các rủi ro (trade-offs) thường dẫn đến một hệ thống cực kỳ phức tạp, khó gỡ lỗi (debug) và hiệu năng truy vấn (query performance) suy giảm nghiêm trọng. Vấn đề bùng phát khi số lượng sự kiện (events) trong Event Store phình to đến hàng triệu bản ghi, khiến cho việc đọc trạng thái hiện tại (Current State) của một thực thể (Aggregate) tốn quá nhiều thời gian. Đồng thời, việc thiếu cơ chế tách biệt giữa luồng đọc và luồng ghi khiến cho toàn bộ API trở nên chậm chạp và không thể mở rộng.

## 2. Problematic Code/Config
Đoạn mã dưới đây minh họa một sai lầm phổ biến: tái tạo (replay) trạng thái của đối tượng từ tất cả các sự kiện một cách đồng bộ mỗi khi có yêu cầu truy xuất dữ liệu từ API.

```java
@Service
public class OrderService {
    
    private final EventStoreRepository eventStoreRepository;

    public OrderService(EventStoreRepository eventStoreRepository) {
        this.eventStoreRepository = eventStoreRepository;
    }

    // Lỗi: Truy vấn bằng cách replay toàn bộ sự kiện theo thời gian thực
    public Order getOrder(UUID orderId) {
        List<OrderEvent> events = eventStoreRepository.findByOrderIdOrderByCreatedAtAsc(orderId);
        
        if (events.isEmpty()) {
            throw new OrderNotFoundException(orderId);
        }

        Order currentOrder = new Order();
        for (OrderEvent event : events) {
            currentOrder.apply(event); // Chậm nếu có hàng nghìn events
        }
        
        return currentOrder;
    }
}
```

## 3. Root Cause Analysis
Phân tích nguyên nhân cốt lõi gây ra vấn đề:
1. **Thiết kế Write-Optimized cản trở luồng Read**: Event Sourcing bản chất chỉ lưu giữ lịch sử thay đổi (Append-only). Điều này cực kỳ tối ưu cho việc ghi (Write) nhưng lại là ác mộng cho việc đọc (Read). Tái tạo trạng thái (State Rehydration) yêu cầu CPU và I/O tải lên toàn bộ events và apply chúng tuần tự.
2. **Sự bùng nổ dữ liệu (Event Bloat)**: Các thực thể tồn tại lâu dài (Long-lived Aggregates) như `BankAccount` hay `ShoppingCart` có thể sinh ra hàng nghìn sự kiện. Việc load `N` sự kiện để trả về 1 trạng thái duy nhất tạo ra độ trễ (latency) theo cấp số nhân ($O(N)$).
3. **Thiết kế thiếu CQRS**: Gộp chung logic xử lý nghiệp vụ (Command) và truy vấn hiển thị (Query) trên cùng một mô hình sự kiện làm cho hệ thống không thể tối ưu database index cho các query phức tạp.

## 4. Proposed Solutions
Để giải quyết những nhược điểm và tối ưu hóa hệ thống Event Sourcing, chúng ta áp dụng các giải pháp sau:
1. **Mô hình CQRS (Command Query Responsibility Segregation)**: Tách biệt hoàn toàn Write Model (Event Store) và Read Model (View/Projection Database).
2. **Snapshotting**: Lưu trữ bản sao trạng thái của Aggregate sau một số lượng sự kiện nhất định (ví dụ: cứ sau 100 sự kiện) để không phải replay từ đầu.
3. **Xử lý Eventual Consistency**: Read Model sẽ được cập nhật bất đồng bộ (asynchronously) thông qua Message Broker (Kafka/RabbitMQ) mỗi khi có sự kiện mới, chấp nhận độ trễ nhỏ để đổi lấy hiệu năng lớn.

## 5. Solution Implementation
Dưới đây là mã nguồn minh họa việc áp dụng CQRS và Snapshotting để khắc phục vấn đề trên.

**1. Cập nhật Read Model bất đồng bộ (CQRS - Projection):**
```java
@Component
public class OrderEventProjection {
    
    private final OrderReadRepository orderReadRepository;

    public OrderEventProjection(OrderReadRepository orderReadRepository) {
        this.orderReadRepository = orderReadRepository;
    }

    // Lắng nghe sự kiện từ Message Broker (Kafka) và cập nhật Read Model
    @KafkaListener(topics = "order-events", groupId = "order-read-group")
    public void handleOrderCreated(OrderCreatedEvent event) {
        OrderReadModel order = new OrderReadModel();
        order.setId(event.getOrderId());
        order.setStatus("CREATED");
        order.setTotalAmount(event.getAmount());
        orderReadRepository.save(order);
    }
    
    @KafkaListener(topics = "order-events", groupId = "order-read-group")
    public void handleOrderUpdated(OrderUpdatedEvent event) {
        OrderReadModel order = orderReadRepository.findById(event.getOrderId()).orElseThrow();
        order.setStatus(event.getNewStatus());
        orderReadRepository.save(order);
    }
}
```

**2. Tối ưu Query API từ Read Model:**
```java
@RestController
@RequestMapping("/api/orders")
public class OrderQueryController {
    
    private final OrderReadRepository orderReadRepository;

    // Truy vấn trực tiếp từ bảng Read-Optimized (PostgreSQL/MongoDB) với O(1)
    @GetMapping("/{id}")
    public ResponseEntity<OrderReadModel> getOrder(@PathVariable UUID id) {
        return orderReadRepository.findById(id)
                .map(ResponseEntity::ok)
                .orElse(ResponseEntity.notFound().build());
    }
}
```

**3. Cơ chế Snapshotting trên Event Store:**
```java
@Service
public class OrderCommandService {
    
    private static final int SNAPSHOT_THRESHOLD = 100;
    private final SnapshotRepository snapshotRepository;
    private final EventStoreRepository eventStoreRepository;

    public Order getOrderForCommand(UUID orderId) {
        // 1. Tải snapshot mới nhất
        Optional<Snapshot> snapshotOpt = snapshotRepository.findLatestByOrderId(orderId);
        Order currentOrder = snapshotOpt.map(Snapshot::getOrderData).orElse(new Order());
        int lastVersion = snapshotOpt.map(Snapshot::getVersion).orElse(0);

        // 2. Chỉ replay các sự kiện từ sau snapshot
        List<OrderEvent> events = eventStoreRepository.findByOrderIdAndVersionGreaterThan(orderId, lastVersion);
        for (OrderEvent event : events) {
            currentOrder.apply(event);
        }

        // 3. Tạo snapshot mới nếu số lượng events mới vượt ngưỡng
        if (events.size() >= SNAPSHOT_THRESHOLD) {
            Snapshot newSnapshot = new Snapshot(orderId, currentOrder, lastVersion + events.size());
            snapshotRepository.save(newSnapshot);
        }

        return currentOrder;
    }
}
```

## 6. Trade-offs (Ưu/Nhược điểm)

| Tiêu chí | CRUD truyền thống | Event Sourcing + CQRS |
| :--- | :--- | :--- |
| **Độ phức tạp hệ thống** | Thấp. Dễ phát triển. | Rất cao. Đòi hỏi kỹ thuật và cơ sở hạ tầng phức tạp. |
| **Lịch sử dữ liệu (Audit)** | Mất thông tin nếu ghi đè (Overwrite). Phải có bảng Audit riêng. | Hoàn hảo. Lưu 100% nguyên nhân thay đổi state của hệ thống. |
| **Hiệu năng Ghi (Write)** | Chậm dần khi bảng lớn lên, dễ gặp lock (Deadlock). | Cực nhanh. Chỉ thực hiện Append-only vào Event Store. |
| **Hiệu năng Đọc (Read)** | Nhanh, đồng bộ tức thời (Strong Consistency). | Cực nhanh (qua Read Model), nhưng là Eventual Consistency (có độ trễ). |
| **Quản lý Schema** | Dễ thay đổi bằng Migration scripts. | Rất khó. Phải xử lý Event Versioning khi nghiệp vụ đổi. |

## 7. Best Practices (Thực hành chuẩn)
- **Không dùng Event Sourcing như một kiến trúc mặc định (Default Architecture)**: Chỉ áp dụng nó ở các "Core Domain" thật sự cần audit log và lịch sử chính xác tuyệt đối (như giao dịch tài chính, kế toán, thanh toán). Các domain phụ trợ hãy dùng CRUD.
- **Luôn đi kèm với CQRS**: Đừng bao giờ áp dụng Event Sourcing mà không có CQRS và Read Model riêng. Việc đọc dữ liệu từ Event Store trên môi trường Production sẽ làm nghẽn hệ thống.
- **Định kỳ Snapshot**: Xác định rõ số lượng `SNAPSHOT_THRESHOLD` (thường từ 100 - 500 events) để cân bằng giữa chi phí ghi snapshot và thời gian tải Aggregate.
- **Bất biến (Immutability)**: Event đã ghi vào DB tuyệt đối không được update hay delete. Nếu sai, phải phát hành một event "Bù trừ" (Compensating Event).
- **Versioning cho Event**: Sử dụng Payload dạng JSON linh hoạt và có trường `version` trong metadata của mỗi Event để hỗ trợ backward-compatibility khi business logic thay đổi trong tương lai.
