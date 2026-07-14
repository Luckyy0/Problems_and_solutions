# 23 - Lựa chọn Offset Pagination vs Keyset Pagination

## 1. Problem Context (Bối cảnh Vấn đề)
Trong các ứng dụng thực tế, việc trả về toàn bộ dữ liệu từ database cho client là không khả thi khi bảng có hàng triệu hoặc hàng tỷ bản ghi. Phân trang (Pagination) là yêu cầu bắt buộc đối với các REST API. Khi thiết kế API, kỹ sư thường mặc định sử dụng phân trang dựa trên Offset (Offset Pagination) vì tính dễ hiểu và dễ triển khai thông qua các tham số `page` và `size`. Tuy nhiên, khi hệ thống phát triển, dữ liệu tăng nhanh, người dùng thường phàn nàn rằng các trang dữ liệu ở cuối (deep pagination) tải rất chậm hoặc đôi khi dữ liệu bị trùng lặp/bỏ sót khi hiển thị (data anomaly) nếu dữ liệu liên tục được thêm mới trong quá trình người dùng chuyển trang.

## 2. Problematic Code/Config
Sử dụng hàm phân trang truyền thống bằng `OFFSET` và `LIMIT` trong PostgreSQL:

```sql
-- Client yêu cầu trang 10,000 (mỗi trang 50 bản ghi)
SELECT id, user_id, amount, created_at
FROM transactions
ORDER BY created_at DESC
LIMIT 50 OFFSET 500000;
```

Đoạn mã tương ứng bằng Spring Data JPA/Hibernate (Java):
```java
@Repository
public interface TransactionRepository extends JpaRepository<Transaction, Long> {
    // Phân trang bằng Pageable sẽ tự động sinh câu query dùng OFFSET / LIMIT
    Page<Transaction> findAllByOrderByCreatedAtDesc(Pageable pageable);
}
```

## 3. Root Cause Analysis
Có hai vấn đề cốt lõi khi sử dụng `OFFSET` trong PostgreSQL:

1. **Hiệu suất suy giảm tuyến tính (Performance Degradation)**: Database không có cách nào nhảy trực tiếp tới hàng thứ 500,000. Để trả về 50 bản ghi ở sau vị trí 500,000, PostgreSQL Engine bắt buộc phải quét, sắp xếp, và đếm lần lượt từ bản ghi đầu tiên đến bản ghi thứ 500,050, sau đó vứt bỏ đi 500,000 bản ghi đầu tiên và chỉ trả về 50 bản ghi cuối. `OFFSET N` yêu cầu chi phí thực thi `O(N)`. Khi `N` càng lớn, câu truy vấn càng tốn I/O, CPU và Memory.
2. **Dữ liệu không nhất quán (Data Inconsistency / Stale Data)**: Phân trang dựa trên `OFFSET` nhạy cảm với việc dữ liệu bị chèn/xóa. Giả sử người dùng đang ở Trang 1. Đột ngột một bản ghi mới được insert vào vị trí đầu tiên của bảng. Khi người dùng chuyển sang Trang 2, một bản ghi lẽ ra thuộc Trang 1 nay đã bị trượt xuống Trang 2, dẫn đến việc người dùng thấy dữ liệu bị trùng lặp. Ngược lại, nếu một bản ghi ở Trang 1 bị xóa đi, người dùng sẽ bị lỡ mất dữ liệu khi chuyển trang.

## 4. Proposed Solutions
Để khắc phục bài toán phân trang sâu (Deep Pagination), ta có các giải pháp sau:
1. **Sử dụng Keyset Pagination (Cursor-based Pagination/Seek Method)**: Thay vì lưu số lượng bản ghi đã bỏ qua (`OFFSET`), ta ghi nhớ "giá trị nhận diện" của bản ghi cuối cùng đã trả về ở trang trước (cursor/keyset) và tiếp tục truy vấn từ điểm đó.
2. **Giới hạn số trang tối đa (Limit Max Pages)**: Chỉ cho phép người dùng xem một số lượng trang nhất định (ví dụ 100 trang đầu). Google Search cũng giới hạn hiển thị kết quả chứ không cho phân trang đến vô tận.
3. **Sử dụng Deferred Join (Late Row Lookup)**: Chỉ select ID bằng `OFFSET` (có thể quét qua index rất nhanh), sau đó `JOIN` lại với chính bảng đó để lấy các trường còn lại. Phương pháp này giảm thiểu chi phí khi phân trang sâu so với select toàn bộ, nhưng không giải quyết triệt để bài toán.

Giải pháp ưu việt và mang tính Enterprise nhất cho API là **Keyset Pagination**.

## 5. Solution Implementation
Triển khai **Keyset Pagination** dựa trên một trường không đổi, có thứ tự rõ ràng (thường là sự kết hợp giữa `created_at` và Primary Key `id` để đảm bảo tính duy nhất nếu nhiều bản ghi có cùng timestamp).

**Câu lệnh SQL Query cho lần truy cập đầu tiên (Trang 1):**
```sql
SELECT id, user_id, amount, created_at
FROM transactions
ORDER BY created_at DESC, id DESC
LIMIT 50;
```
*Client nhận lại kết quả. Giả sử bản ghi cuối cùng của mảng trả về có `created_at = '2023-12-01 10:00:00'` và `id = 987654`.*

**Câu lệnh SQL Query cho trang tiếp theo, lấy giá trị của phần tử cuối làm Cursor:**
```sql
SELECT id, user_id, amount, created_at
FROM transactions
WHERE (created_at, id) < ('2023-12-01 10:00:00', 987654)
ORDER BY created_at DESC, id DESC
LIMIT 50;
```
Lúc này, PostgreSQL có thể sử dụng Index trên `(created_at, id)` để nhảy trực tiếp (Seek) đến đúng bản ghi tiếp theo mà không cần phải duyệt qua các bản ghi trước đó.

**Triển khai với Spring Data (Java):**
```java
@Repository
public interface TransactionRepository extends JpaRepository<Transaction, Long> {
    
    @Query("""
        SELECT t FROM Transaction t 
        WHERE t.createdAt < :cursorTime OR (t.createdAt = :cursorTime AND t.id < :cursorId)
        ORDER BY t.createdAt DESC, t.id DESC 
        LIMIT :limit
    """)
    List<Transaction> findNextPage(
        @Param("cursorTime") LocalDateTime cursorTime, 
        @Param("cursorId") Long cursorId, 
        @Param("limit") int limit
    );
}
```

Tạo Index (Composite Index) để Query tối ưu:
```sql
CREATE INDEX idx_transactions_created_id ON transactions (created_at DESC, id DESC);
```

## 6. Trade-offs (Ưu/Nhược điểm)

| Tiêu chí | Offset Pagination | Keyset / Cursor Pagination |
| :--- | :--- | :--- |
| **Hiệu suất ở trang đầu** | Nhanh, độ trễ thấp | Nhanh, độ trễ thấp |
| **Hiệu suất ở trang sâu** | Rất chậm (O(N) data scanning) | Rất nhanh (O(1) index seek) |
| **Tính nhất quán dữ liệu** | Kém (Dữ liệu bị trùng/mất nếu có thay đổi) | Tốt (Được gắn cố định vào con trỏ vật lý) |
| **Khả năng chuyển trực tiếp đến trang X** | Hỗ trợ tự nhiên (VD: Nhảy trực tiếp tới trang 15) | Không thể (Bắt buộc phải đi qua các trang trước) |
| **Tính phức tạp triển khai** | Dễ triển khai | Phức tạp hơn (Cần quản lý Cursor ở Client/Backend) |

## 7. Best Practices (Thực hành chuẩn)
1. **Mặc định sử dụng Keyset Pagination cho các luồng Infinite Scroll**: Với UI kiểu vuốt (Feed, Timeline, Log Stream) hoặc luồng đồng bộ API, luôn luôn sử dụng Keyset Pagination.
2. **Sử dụng Composite Cursor**: Luôn kết hợp trường dùng để sort (ví dụ `created_at`) với một trường Unique (thường là khóa chính `id`) làm Cursor. Lý do: Thời gian (`timestamp`) có thể trùng lặp, nếu không có ID độc nhất đi kèm để phân định, PostgreSQL có thể trả về sót các hàng cùng timestamp ở biên giới trang.
3. **Cung cấp chỉ mục phù hợp**: Phải tạo Composite Index tương ứng chính xác với định nghĩa `ORDER BY`. Ví dụ `ORDER BY created_at DESC, id DESC` thì cần có `CREATE INDEX ON ... (created_at DESC, id DESC)`.
4. **Giới hạn số trang của Offset**: Nếu Business Requirement bắt buộc phải dùng Pagination dạng trang số (Page numbers: 1, 2, ..., 10), hãy giới hạn số lượng trang có thể tiếp cận (vd tối đa hiển thị đến trang 50). Khi vượt quá, có thể yêu cầu User thực hiện filter/search thu hẹp khoảng tìm kiếm.
5. **Mã hóa Cursor (Encode Cursor)**: Để che bảo mật cấu trúc database và dễ dàng cho việc truyền qua REST API, hãy Base64-encode tham số cursor (Ví dụ: Encode chuỗi `20231201_100000:987654` thành một Cursor String).
