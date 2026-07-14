# 13. CQRS: When and When Not

## 1. Problem Context (Bối cảnh Vấn đề)
Trong các hệ thống Enterprise, một sai lầm phổ biến là áp dụng mẫu kiến trúc CQRS (Command Query Responsibility Segregation) một cách bừa bãi cho mọi microservice. Vấn đề thường bắt đầu khi team quyết định tách biệt Read Model và Write Model cho một domain có logic đơn giản (CRUD cơ bản) vì nghĩ rằng hệ thống sẽ dễ mở rộng hơn trong tương lai. Điều này dẫn đến sự bùng nổ về độ phức tạp của code, độ trễ đồng bộ dữ liệu (Eventual Consistency) và khó khăn trong việc debug các lỗi bất đồng bộ. Ngược lại, khi không áp dụng CQRS cho các domain có tải Read/Write chênh lệch lớn và logic truy vấn phức tạp, hệ thống lại gặp phải các nút thắt cổ chai (bottleneck) tại database do các lệnh Read và Write tranh chấp tài nguyên (lock contention).

## 2. Problematic Code/Config
Ví dụ về việc "over-engineering" khi áp dụng CQRS bằng Command/Query Bus cho một module quản lý Profile người dùng đơn giản (chỉ có CRUD):

```java
// Lạm dụng CQRS cho một tác vụ CRUD đơn giản (Over-engineering)
@RestController
@RequestMapping("/api/profiles")
public class UserProfileController {

    private final CommandGateway commandGateway;
    private final QueryGateway queryGateway;

    // Phải tạo Command riêng dù chỉ cập nhật tên
    @PutMapping("/{id}")
    public CompletableFuture<Void> updateProfile(@PathVariable String id, @RequestBody UpdateProfileDto dto) {
        UpdateProfileCommand command = new UpdateProfileCommand(id, dto.getName());
        return commandGateway.send(command);
    }

    // Phải xử lý Eventual Consistency cho một query đơn giản
    @GetMapping("/{id}")
    public CompletableFuture<UserProfileDto> getProfile(@PathVariable String id) {
        GetProfileQuery query = new GetProfileQuery(id);
        return queryGateway.query(query, ResponseTypes.instanceOf(UserProfileDto.class));
    }
}
```

## 3. Root Cause Analysis
- **Complexity Overhead (Chi phí độ phức tạp)**: Áp dụng CQRS đòi hỏi phải định nghĩa một lượng lớn các lớp như Command, Event, Query, EventHandler, QueryHandler. Đối với các hệ thống không có sự khác biệt lớn về model giữa Write và Read, điều này gây ra sự lãng phí tài nguyên phát triển.
- **Eventual Consistency (Tính nhất quán cuối cùng)**: Việc đồng bộ hóa dữ liệu từ Write Database sang Read Database (thường qua Kafka, RabbitMQ hoặc Debezium CDC) luôn có độ trễ (latency). Trong các tác vụ cần Strong Consistency (như thay đổi mật khẩu, số dư hiển thị ngay lập tức), CQRS gây ra lỗi logic kinh doanh khi dữ liệu Read chưa kịp cập nhật.
- **Lock Contention trong kiến trúc Monolith (Khi không dùng CQRS cho đúng Use Case)**: Ở thái cực ngược lại, nếu một hệ thống báo cáo (Reporting) phức tạp truy vấn trực tiếp trên bảng dữ liệu đang được cập nhật liên tục (OLTP), các câu lệnh `SELECT` nặng (JOIN nhiều bảng, Aggregation) sẽ làm chậm các lệnh `UPDATE`/`INSERT`, gây ra Deadlock và giảm thông lượng (Throughput) chung của toàn hệ thống.

## 4. Proposed Solutions
- **Giải pháp 1: Standard CRUD (Không CQRS)**: Dành cho các hệ thống có logic nghiệp vụ đơn giản, tải Read/Write không chênh lệch quá lớn, và mô hình dữ liệu Read/Write giống hệt nhau.
- **Giải pháp 2: CQRS mức logic (Cùng Database)**: Tách riêng các Service và Interface cho Command và Query, nhưng vẫn sử dụng chung một Database để tránh vấn đề Eventual Consistency và giảm độ phức tạp. Dành cho hệ thống bắt đầu có sự khác biệt giữa cấu trúc Read và Write nhưng tải Database chưa quá lớn.
- **Giải pháp 3: Full CQRS + Tách Database**: Tách biệt hoàn toàn Write DB (như PostgreSQL) và Read DB (như Elasticsearch, MongoDB). Đồng bộ dữ liệu qua Event Bus hoặc CDC. Dành riêng cho hệ thống có khối lượng truy vấn khổng lồ và logic Read/Write hoàn toàn khác biệt.

## 5. Solution Implementation
Triển khai **Giải pháp 2 (Logical CQRS)** - cách tiếp cận tối ưu và cân bằng cho hầu hết các hệ thống vừa và lớn mà không cần phải tách Database ngay lập tức:

```java
// Tách biệt logic Read và Write ở tầng Service, bỏ qua Command/Query Bus
// 1. Write Model (Command)
@Service
@Transactional
public class ProductCommandService {
    private final ProductRepository productRepository;

    public void updateStock(Long productId, int quantity) {
        Product product = productRepository.findById(productId)
            .orElseThrow(() -> new EntityNotFoundException("Product not found"));
        
        // Business logic xử lý write phức tạp
        product.deductStock(quantity);
        productRepository.save(product);
    }
}

// 2. Read Model (Query)
@Service
@Transactional(readOnly = true)
public class ProductQueryService {
    private final ProductViewRepository productViewRepository;

    public ProductDetailsDto getProductDetails(Long productId) {
        // Truy vấn tối ưu cho Read, có thể sử dụng DB View hoặc Projections
        return productViewRepository.fetchProductDetails(productId);
    }
}

// Controller sử dụng trực tiếp các Services chuyên biệt
@RestController
@RequestMapping("/api/products")
public class ProductController {
    
    private final ProductCommandService commandService;
    private final ProductQueryService queryService;

    // Constructor injection...

    @PostMapping("/{id}/deduct")
    public ResponseEntity<Void> deductStock(@PathVariable Long id, @RequestBody int quantity) {
        commandService.updateStock(id, quantity);
        return ResponseEntity.ok().build();
    }

    @GetMapping("/{id}")
    public ResponseEntity<ProductDetailsDto> getProduct(@PathVariable Long id) {
        return ResponseEntity.ok(queryService.getProductDetails(id));
    }
}
```

## 6. Trade-offs (Ưu/Nhược điểm)

| Phương pháp | Ưu điểm | Nhược điểm | Use Case Phù hợp |
|-------------|---------|------------|------------------|
| **Standard CRUD** | Đơn giản, dễ debug, dễ bảo trì, đảm bảo Strong Consistency. | Khó tối ưu khi logic truy vấn phức tạp hoặc tải Read/Write chênh lệch cao. | Quản lý User Profile, cấu hình Admin, dữ liệu tham chiếu (Reference Data). |
| **Logical CQRS (Cùng DB)** | Tách biệt logic rõ ràng, dễ dàng tối ưu Read Model (dùng DB View), giữ Strong Consistency. | Vẫn có rủi ro nghẽn cổ chai tại tầng Database vật lý do dùng chung một RDBMS. | Hệ thống E-commerce tầm trung, quản lý đơn hàng, nghiệp vụ phức tạp vừa. |
| **Full CQRS (Tách DB)** | Tối ưu hóa cực tốt cho Read và Write độc lập, khả năng mở rộng (Scale) vô hạn. | Kiến trúc cực kỳ phức tạp, gặp bài toán Eventual Consistency, khó vận hành. | Hệ thống Báo cáo (Data Warehouse), Feed mạng xã hội, Lọc sản phẩm Elasticsearch. |

## 7. Best Practices (Thực hành chuẩn)
- **Start Simple (Nguyên tắc KISS)**: Luôn bắt đầu với mô hình CRUD hoặc Logical CQRS. Chỉ chuyển sang Full CQRS khi có bằng chứng đo lường thực tế (Metrics/APM) chỉ ra rằng Database đang là nút thắt cổ chai vật lý không thể giải quyết bằng các biện pháp như Indexing hay Distributed Cache (Redis).
- **Cô lập Eventual Consistency**: Nếu bắt buộc phải dùng Full CQRS khác Database, hãy thiết kế UX/UI sao cho người dùng không cảm nhận được độ trễ đồng bộ (ví dụ: hiển thị Toast "Đang xử lý..." thay vì load lại dữ liệu ngay lập tức, hoặc sử dụng Optimistic UI Updates trên Frontend).
- **Tránh Event Sourcing nếu không cần thiết**: Rất nhiều người lầm tưởng CQRS phải luôn đi kèm với Event Sourcing. Tuy nhiên, bạn hoàn toàn có thể dùng CQRS với kiến trúc State-based thông thường (lưu trạng thái hiện tại (State) thay vì chuỗi sự kiện (Events)) để giảm bớt độ phức tạp khổng lồ của Event Sourcing.
