# 07 - Khủng hoảng Connection Pool với Open Session In View (OSIV)

## 1. Problem Context (Bối cảnh Vấn đề)
Trong các ứng dụng Spring Boot, tính năng Open Session In View (OSIV) được bật mặc định (`spring.jpa.open-in-view=true`). Tính năng này giữ cho Hibernate `Session` (và do đó là kết nối cơ sở dữ liệu) mở trong suốt vòng đời của một HTTP request, từ tầng Controller cho đến khi hoàn tất việc render View (hoặc Serialize JSON).
Vấn đề thường xảy ra ở các hệ thống có lưu lượng truy cập cao (high-throughput API) hoặc khi Controller thực hiện các tác vụ tốn thời gian (network I/O, gọi 3rd party API). Kết nối database bị chiếm dụng không cần thiết trong thời gian chờ đợi, dẫn đến cạn kiệt Connection Pool (thường là HikariCP), gây ra tình trạng nghẽn cổ chai và ứng dụng từ chối phục vụ (ConnectionTimeoutException).

## 2. Problematic Code/Config
Cấu hình ngầm định hoặc tường minh trong `application.yml` gây ra vấn đề:

```yaml
spring:
  jpa:
    open-in-view: true # Hoặc không khai báo, mặc định là true trong Spring Boot
```

Đoạn code Controller dưới đây sẽ chiếm dụng DB connection trong lúc gọi dịch vụ ngoại vi:

```java
@RestController
@RequestMapping("/api/v1/orders")
public class OrderController {

    private final OrderService orderService;
    private final PaymentClient paymentClient; // External REST API client

    @GetMapping("/{id}")
    public OrderResponse getOrder(@PathVariable Long id) {
        // DB connection có thể được cấp phát từ thời điểm này
        Order order = orderService.findById(id); 
        
        // Tác vụ I/O chậm (ví dụ: mất 2 giây)
        // Trong suốt 2 giây này, DB connection vẫn bị giữ lại bởi OSIV
        PaymentStatus status = paymentClient.checkStatus(order.getPaymentId()); 
        
        // Serialize JSON cho response, quá trình này có thể trigger Lazy Loading
        // làm phát sinh N+1 queries ngầm.
        return new OrderResponse(order, status);
    }
}
```

## 3. Root Cause Analysis
- **Cơ chế hoạt động của OSIV**: Spring đăng ký `OpenEntityManagerInViewInterceptor` vào HTTP request lifecycle. Interceptor này mở một `EntityManager` trước khi request được xử lý và chỉ đóng lại sau khi request hoàn tất toàn bộ.
- **Vòng đời cấp phát Connection (Connection Acquisition)**: Trong Hibernate, DB Connection thực tế (JDBC Connection) chỉ được mượn từ pool (HikariCP) khi có câu lệnh SQL đầu tiên được thực thi. Tuy nhiên, sau khi ra khỏi block `@Transactional` ở tầng Service, OSIV **không** trả connection về pool nếu mức cô lập (isolation level) hoặc một số cấu hình buộc connection gắn chặt với `Session`. Thậm chí nếu connection được trả về, `Session` vẫn mở, cho phép việc đọc các thuộc tính Lazy Loading (Lazy-loaded associations) ở tầng View/Controller.
- **Connection Pool Exhaustion**: Khi `Session` tồn tại lâu hơn thời gian của một Transaction, các tác vụ không liên quan đến database (như HTTP calls, xử lý logic, serialization) sẽ làm tăng thời gian chiếm dụng connection. Nếu số lượng request đồng thời (concurrent requests) vượt quá `maximum-pool-size` của HikariCP (mặc định là 10), các request mới sẽ bị treo (blocked) chờ connection và cuối cùng ném ra `java.sql.SQLTransientConnectionException: Connection is not available, request timed out after 30000ms`.

## 4. Proposed Solutions
- **Giải pháp 1: Tắt hoàn toàn OSIV (Disable OSIV)**: Chuyển cấu hình `spring.jpa.open-in-view` thành `false`. Bắt buộc lấy đủ dữ liệu cần thiết (Eager Fetching, JOIN FETCH, hoặc EntityGraph) trong ranh giới `@Transactional` của tầng Service.
- **Giải pháp 2: Sử dụng DTO Projection**: Lấy trực tiếp DTO từ tầng Repository thay vì lấy Entity. DTO không bị ảnh hưởng bởi Lazy Loading.
- **Giải pháp 3: Tách biệt Transactional boundaries**: Chuyển các tác vụ gọi network API ra khỏi block xử lý database. Dù vậy, vẫn phải tắt OSIV để đảm bảo DB connection được nhả ngay lập tức.

## 5. Solution Implementation
Cấu hình tắt OSIV trong `application.yml`:

```yaml
spring:
  jpa:
    open-in-view: false
```

Sử dụng `@EntityGraph` hoặc `JOIN FETCH` để nạp trước các Lazy collection:

```java
// 1. Repository
@Repository
public interface OrderRepository extends JpaRepository<Order, Long> {
    
    // Sử dụng @EntityGraph để nạp luôn danh sách items tránh LazyInitializationException
    @EntityGraph(attributePaths = {"items"})
    Optional<Order> findById(Long id);
}

// 2. Service
@Service
public class OrderService {
    private final OrderRepository orderRepository;

    @Transactional(readOnly = true)
    public OrderDto getOrderDto(Long id) {
        Order order = orderRepository.findById(id)
            .orElseThrow(() -> new ResourceNotFoundException("Order not found"));
            
        // Map Entity sang DTO ngay trong Transactional context (nếu không dùng EntityGraph)
        return OrderMapper.toDto(order);
    }
}

// 3. Controller
@RestController
@RequestMapping("/api/v1/orders")
public class OrderController {

    private final OrderService orderService;
    private final PaymentClient paymentClient;

    @GetMapping("/{id}")
    public OrderResponse getOrder(@PathVariable Long id) {
        // DB transaction đã đóng ngay sau khi hàm này return
        OrderDto orderDto = orderService.getOrderDto(id); 
        
        // Gọi external API mà không còn chiếm dụng DB connection
        PaymentStatus status = paymentClient.checkStatus(orderDto.getPaymentId()); 
        
        return new OrderResponse(orderDto, status);
    }
}
```

## 6. Trade-offs (Ưu/Nhược điểm)

| Tiêu chí | Giải pháp: Tắt OSIV + DTO/Fetch Join | Giải pháp: Bật OSIV (Mặc định) |
| :--- | :--- | :--- |
| **Hiệu năng & Khả năng mở rộng** | Rất cao. Connection được giải phóng ngay lập tức, tối ưu cho high-throughput API. | Thấp. Dễ dẫn đến cạn kiệt pool nếu Controller có xử lý chậm. |
| **Trải nghiệm Developer (DX)** | Thấp hơn. Thường xuyên gặp lỗi `LazyInitializationException` nếu quên fetch trước dữ liệu. Cần viết thêm DTO. | Cao. Tiện lợi, có thể truy cập bất kỳ thuộc tính Lazy nào ở tầng View mà không bị lỗi. |
| **Rủi ro N+1 Queries** | Thấp. Dữ liệu đã được định hình rõ qua câu query tĩnh và mapping. | Cao. Dễ vô tình kích hoạt các câu query ngầm khi JSON mapper serialize các object lồng nhau. |
| **Khả năng dự đoán độ trễ (Latency)** | Tốt. Tách bạch rõ thời gian query DB và thời gian gọi 3rd party API. | Kém. Thời gian giữ connection không thể đoán trước. |

## 7. Best Practices (Thực hành chuẩn)
- **Tắt OSIV ngay từ đầu**: Trong mọi ứng dụng Enterprise Spring Boot, phải chủ động thêm `spring.jpa.open-in-view: false` ngay từ khi khởi tạo dự án để ép lập trình viên xử lý dứt điểm các vấn đề Lazy Loading.
- **Kiến trúc phân lớp chặt chẽ**: Controller chỉ nên làm việc với DTO (Data Transfer Object). Tuyệt đối không trả JPA Entity nguyên bản ra Controller/View để serialize nhằm tránh rò rỉ dữ liệu nhạy cảm và vòng lặp vô tận (Infinite Recursion).
- **Tránh xa HTTP Calls trong Transaction**: Tuyệt đối không đặt các tác vụ gọi network (REST/gRPC/SOAP) hoặc I/O chậm vào bên trong các phương thức được đánh dấu `@Transactional`.
- **Sử dụng APM (Application Performance Monitoring)**: Tích hợp các công cụ APM để theo dõi số lượng connection nhàn rỗi (idle) và đang sử dụng (active) của HikariCP nhằm phát hiện sớm hiện tượng rò rỉ hoặc quá tải connection.
