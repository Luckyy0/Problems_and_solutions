# 12. Missing Pagination in JPA

## 1. Problem Context (Bối cảnh Vấn đề)
Trong các ứng dụng enterprise, một API trả về danh sách dữ liệu (ví dụ: danh sách hóa đơn, danh sách người dùng) thường được phát triển ban đầu với lượng dữ liệu nhỏ. Tuy nhiên, khi hệ thống đi vào vận hành thực tế (production), bảng dữ liệu có thể tăng lên hàng triệu bản ghi. Nếu không áp dụng cơ chế phân trang (pagination) từ đầu, việc truy vấn toàn bộ dữ liệu sẽ gây ra thảm họa về hiệu năng cho cả Database, Application Server và Network.

## 2. Problematic Code/Config
Dưới đây là một ví dụ điển hình khi truy vấn toàn bộ dữ liệu mà không có phân trang sử dụng Spring Data JPA:

```java
@Repository
public interface OrderRepository extends JpaRepository<Order, Long> {
    // Trả về toàn bộ bản ghi có trong database
    List<Order> findAllByStatus(String status);
}

@Service
public class OrderService {
    @Autowired
    private OrderRepository orderRepository;

    public List<OrderDto> getPendingOrders() {
        // Lấy tất cả Order có trạng thái PENDING
        List<Order> orders = orderRepository.findAllByStatus("PENDING");
        return orders.stream()
                     .map(OrderMapper::toDto)
                     .collect(Collectors.toList());
    }
}
```

## 3. Root Cause Analysis
- **Database I/O & CPU (Disk & Memory Bound)**: Khi bảng `orders` chứa hàng triệu bản ghi với `status = PENDING`, database phải thực hiện Table Scan hoặc Index Scan để đọc toàn bộ hàng triệu dòng dữ liệu từ disk lên memory (Buffer Pool).
- **Network Congestion**: Truyền tải lượng dữ liệu khổng lồ (hàng trăm MB hoặc vài GB) từ Database đến Application Server gây nghẽn băng thông mạng, làm tăng độ trễ (latency).
- **Application Memory (OOM - Out of Memory)**: JPA/Hibernate phải ánh xạ (mapping) từng dòng kết quả từ `ResultSet` thành các Java Object (`Entity`). Việc tải hàng triệu object vào bộ nhớ Heap sẽ nhanh chóng kích hoạt Garbage Collector (GC) hoạt động liên tục (GC Pause) và cuối cùng dẫn đến lỗi `java.lang.OutOfMemoryError: Java heap space`, khiến server crash.

## 4. Proposed Solutions
1. **Sử dụng Offset-based Pagination (Phân trang dựa trên Offset/Limit)**: Giải pháp phổ biến nhất sử dụng `Pageable` trong Spring Data JPA. Phù hợp với giao diện cần hiển thị số trang cụ thể (Page 1, 2, 3...).
2. **Sử dụng Keyset-based Pagination (Phân trang dựa trên Cursor/Keyset)**: Giải pháp tối ưu hiệu năng nhất cho các truy vấn dữ liệu lớn và tính năng "Load More" hoặc "Infinite Scroll". Tránh hiện tượng suy giảm hiệu năng ở các trang sâu (deep pagination) của offset.
3. **Giới hạn số lượng kết quả (Top/Limit)**: Nếu nghiệp vụ chỉ yêu cầu dữ liệu mới nhất (ví dụ: 100 đơn hàng gần đây), hãy giới hạn kết quả bằng `Top` hoặc `First` thay vì lấy toàn bộ rồi xử lý trên RAM.

## 5. Solution Implementation
**Giải pháp 1: Offset-based Pagination với `Pageable`**

```java
@Repository
public interface OrderRepository extends JpaRepository<Order, Long> {
    // Trả về Page chứa dữ liệu và thông tin phân trang
    Page<Order> findAllByStatus(String status, Pageable pageable);
}

@Service
public class OrderService {
    @Autowired
    private OrderRepository orderRepository;

    public Page<OrderDto> getPendingOrders(int page, int size) {
        Pageable pageable = PageRequest.of(page, size, Sort.by("createdAt").descending());
        Page<Order> orderPage = orderRepository.findAllByStatus("PENDING", pageable);
        return orderPage.map(OrderMapper::toDto);
    }
}
```

**Giải pháp 2: Cursor/Keyset Pagination (Tối ưu cho Deep Pagination)**

```java
@Repository
public interface OrderRepository extends JpaRepository<Order, Long> {
    // Trả về số bản ghi dựa trên ID cuối cùng của trang trước đó
    @Query("SELECT o FROM Order o WHERE o.status = :status AND o.id < :lastId ORDER BY o.id DESC")
    List<Order> findNextPageByStatusAndCursor(
        @Param("status") String status, 
        @Param("lastId") Long lastId, 
        Pageable pageable
    );
}

@Service
public class OrderService {
    @Autowired
    private OrderRepository orderRepository;

    public List<OrderDto> getPendingOrdersByCursor(Long lastId, int size) {
        Pageable limit = PageRequest.of(0, size);
        List<Order> orders = orderRepository.findNextPageByStatusAndCursor("PENDING", lastId, limit);
        return orders.stream().map(OrderMapper::toDto).collect(Collectors.toList());
    }
}
```

## 6. Trade-offs (Ưu/Nhược điểm)

| Giải pháp | Ưu điểm (Pros) | Nhược điểm (Cons) | Use Case (Trường hợp sử dụng) |
| --- | --- | --- | --- |
| **Offset-based Pagination (`Page`)** | Dễ triển khai, hỗ trợ chuyển đến trang bất kỳ (ví dụ: Trang 5). Client dễ tính toán tổng số trang vì có trả về `totalElements`. | Hiệu năng kém với **Deep Pagination** (vd: `OFFSET 100000 LIMIT 10`) do DB vẫn phải quét toàn bộ các bản ghi trước đó. | Bảng quản trị (Admin Dashboard), dữ liệu có kích thước vừa và nhỏ. |
| **Cursor-based Pagination** | Hiệu năng tuyệt vời bất kể độ sâu của trang (sử dụng Index Seek thay vì Scan). Không bị lặp/sót dữ liệu khi có bản ghi chèn mới liên tục. | Khó triển khai hơn. Không thể nhảy đến một trang ngẫu nhiên (chỉ có thể Next/Prev). Yêu cầu trường dùng làm cursor (như `id`) phải tuần tự. | Mạng xã hội, Infinite Scroll trên Mobile App, dữ liệu rất lớn. |
| **Limit Results (`TopN`)** | Cực kì nhanh, tài nguyên sử dụng tối giản. Dễ cài đặt (`findTop100ByStatus`). | Không cung cấp tính năng xem tiếp trang dữ liệu. | Xem lịch sử giao dịch gần nhất, Bảng xếp hạng (Leaderboard). |

## 7. Best Practices (Thực hành chuẩn)
- **Luôn giới hạn số lượng kết quả (`Max Limit`)**: Cho dù dùng phân trang, tuyệt đối không cho phép client request với `size = 10000`. Cấu hình thông qua `spring.data.web.pageable.max-page-size=100` để bắt buộc hạn mức tối đa mỗi trang.
- **Tránh `Page` nếu không cần tổng số**: Hàm `findAll(...)` trả về đối tượng `Page<T>` sẽ ngầm gọi thêm một truy vấn `SELECT COUNT(*)` (rất tốn kém trên bảng lớn). Nếu chỉ cần biết có trang tiếp theo hay không, hãy dùng `Slice<T>` thay vì `Page<T>`.
- **Sử dụng DTO, không trả về Entity**: Đảm bảo phân trang được thực hiện ở cấp độ cơ sở dữ liệu (`SQL LIMIT`) và ánh xạ sang DTO ngay, tránh serialize/lazy-load không kiểm soát đối tượng `Entity` ở Controller.
- **Index cho cột Filter và Sort**: Luôn tạo composite index bao gồm cột `status` (dùng để `WHERE`) và cột dùng để sắp xếp (như `createdAt` hoặc `id`) để phân trang hoạt động tối ưu nhất (Index Seek + Avoid Sort).
