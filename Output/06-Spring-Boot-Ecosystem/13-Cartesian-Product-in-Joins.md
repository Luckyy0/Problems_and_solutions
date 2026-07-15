# 13. Cartesian Product in Joins (Tích Đề-các trong truy vấn JOIN)

## 1. Problem Context (Bối cảnh Vấn đề)
Trong các ứng dụng Spring Boot sử dụng Spring Data JPA và Hibernate, khi thực hiện truy vấn để lấy một thực thể (Entity) kèm theo nhiều tập hợp dữ liệu quan hệ (collections) loại One-to-Many hoặc Many-to-Many, lập trình viên thường sử dụng `JOIN FETCH` hoặc cấu hình `FetchType.EAGER` để tránh lỗi `LazyInitializationException` và giải quyết vấn đề N+1 query.

Tuy nhiên, việc kết hợp (`JOIN`) hai hoặc nhiều tập hợp con độc lập trong cùng một truy vấn SQL sẽ dẫn đến hiện tượng **Cartesian Product** (Tích Đề-các). Cơ sở dữ liệu sẽ trả về số lượng bản ghi bằng tích của số lượng phần tử trong các tập hợp con ($N \times M$). Vấn đề này gây bùng nổ bộ nhớ (Memory Explosion), làm chậm đáng kể hiệu năng ứng dụng và quá tải băng thông mạng, thậm chí gây lỗi `MultipleBagFetchException` nếu sử dụng kiểu dữ liệu `List`.

## 2. Problematic Code/Config
Dưới đây là một ví dụ phổ biến dẫn đến Cartesian Product. Giả sử chúng ta có thực thể `Author` với hai danh sách liên kết: `books` và `articles`.

```java
@Entity
public class Author {
    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;
    
    private String name;

    @OneToMany(mappedBy = "author", fetch = FetchType.LAZY)
    private List<Book> books;

    @OneToMany(mappedBy = "author", fetch = FetchType.LAZY)
    private List<Article> articles;
}
```

Truy vấn JPQL sử dụng nhiều `JOIN FETCH` để nạp trước (eager fetch) dữ liệu:

```java
public interface AuthorRepository extends JpaRepository<Author, Long> {
    
    // Gây ra Cartesian Product và MultipleBagFetchException (nếu dùng List)
    @Query("SELECT a FROM Author a " +
           "LEFT JOIN FETCH a.books " +
           "LEFT JOIN FETCH a.articles " +
           "WHERE a.id = :id")
    Optional<Author> findByIdWithBooksAndArticles(@Param("id") Long id);
}
```

Khi ứng dụng chạy, Hibernate sẽ ném ra ngoại lệ `MultipleBagFetchException: cannot simultaneously fetch multiple bags`. Nếu đổi `List` thành `Set` để lách luật, truy vấn SQL vẫn được tạo ra bằng cách `JOIN` cả bảng `books` và `articles`, sinh ra Cartesian Product ở mức cơ sở dữ liệu.

## 3. Root Cause Analysis
Phân tích nguyên nhân cốt lõi:
- **Tích Đề-các ở mức cơ sở dữ liệu**: Khi sử dụng `JOIN` nhiều bảng con không liên quan trực tiếp đến nhau, RDBMS sẽ kết hợp mỗi dòng của bảng này với mọi dòng của bảng kia. Ví dụ: một `Author` có 50 `books` và 50 `articles`. Kết quả truy vấn SQL sẽ trả về $1 \times 50 \times 50 = 2500$ dòng thay vì $50 + 50 = 100$ dòng.
- **Xử lý dữ liệu dư thừa tại tầng Application**: RDBMS chuyển hàng nghìn dòng dữ liệu lặp lại qua mạng. Hibernate phải cấp phát bộ nhớ để lưu trữ `ResultSet` khổng lồ, sau đó duyệt qua toàn bộ để loại bỏ dữ liệu trùng lặp (nếu dùng `Set`) và tái tạo lại object graph. Quá trình này tiêu tốn rất nhiều CPU và RAM, dẫn đến rủi ro OutOfMemoryError (OOM) trong môi trường production.
- **MultipleBagFetchException**: Hibernate chặn việc fetch nhiều `Bag` (tương ứng với `List` không có thứ tự) cùng lúc vì nó không thể xác định chính xác cách loại bỏ dữ liệu trùng lặp trong tích Đề-các để ánh xạ về đúng các list ban đầu.

## 4. Proposed Solutions
Để giải quyết bài toán Cartesian Product khi cần nạp nhiều collections, có các giải pháp sau:
1. **Chia nhỏ truy vấn (Multiple Queries)**: Truy vấn thực thể gốc và từng tập hợp riêng biệt, tận dụng bộ đệm (First-Level Cache) của Hibernate.
2. **Sử dụng `@BatchSize` (Batch Fetching)**: Giữ nguyên `FetchType.LAZY` và cấu hình kích thước lô (batch) để Hibernate tự động tối ưu việc tải các collections bằng mệnh đề `IN`.
3. **Sử dụng `@Fetch(FetchMode.SUBSELECT)`**: Sử dụng câu truy vấn con (sub-query) để lấy danh sách liên kết thay vì dùng `JOIN`.
4. **Sử dụng EntityGraph chia làm nhiều bước**: Định nghĩa các tập hợp đồ thị thực thể tách biệt.

## 5. Solution Implementation
Giải pháp tối ưu và an toàn nhất ở quy mô Enterprise là **Chia nhỏ truy vấn** kết hợp với cấu hình Hibernate's First-Level Cache, hoặc sử dụng `@BatchSize`.

### Cách 1: Chia nhỏ truy vấn (Multiple Queries)
Thực hiện truy vấn thành 2 bước riêng biệt. Việc này phát sinh 2 câu query nhưng loại bỏ hoàn toàn Cartesian Product, truyền tải chính xác lượng dữ liệu cần thiết ($N + M$ thay vì $N \times M$).

```java
public interface AuthorRepository extends JpaRepository<Author, Long> {
    
    // Bước 1: Fetch Author và Books
    @Query("SELECT a FROM Author a LEFT JOIN FETCH a.books WHERE a.id = :id")
    Optional<Author> findByIdWithBooks(@Param("id") Long id);

    // Bước 2: Fetch Articles (Hibernate tự động gộp dữ liệu nhờ First-Level Cache)
    @Query("SELECT a FROM Author a LEFT JOIN FETCH a.articles WHERE a.id = :id")
    Optional<Author> findByIdWithArticles(@Param("id") Long id);
}

@Service
@RequiredArgsConstructor
public class AuthorService {
    private final AuthorRepository authorRepository;

    @Transactional(readOnly = true)
    public Author getAuthorDetails(Long id) {
        // Tải Author và danh sách Books (Query 1)
        Author author = authorRepository.findByIdWithBooks(id)
            .orElseThrow(() -> new EntityNotFoundException("Author not found"));
        
        // Tải danh sách Articles (Query 2) - cùng transaction
        // Object author đã nằm trong cache, Hibernate sẽ tự động fetch thêm danh sách articles.
        author = authorRepository.findByIdWithArticles(id).get();
        
        return author;
    }
}
```

### Cách 2: Sử dụng `@BatchSize` (Giải pháp tự động hóa cao)
Loại bỏ `JOIN FETCH` trong câu truy vấn và điều khiển cơ chế fetch của Hibernate bằng `@BatchSize`.

```java
@Entity
public class Author {
    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @OneToMany(mappedBy = "author", fetch = FetchType.LAZY)
    @BatchSize(size = 50)
    private List<Book> books;

    @OneToMany(mappedBy = "author", fetch = FetchType.LAZY)
    @BatchSize(size = 50)
    private List<Article> articles;
}
```
Truy vấn đơn giản:
```java
// Lấy Author đơn thuần
Optional<Author> author = authorRepository.findById(id);

// Khi access vào list, Hibernate sẽ tự động fetch batch:
// SELECT * FROM books WHERE author_id IN (?, ?, ...)
author.get().getBooks().size();
```

## 6. Trade-offs (Ưu/Nhược điểm)

| Giải pháp | Ưu điểm | Nhược điểm | Use Case Phù hợp |
|-----------|---------|------------|------------------|
| **Chia nhỏ truy vấn (Multiple Queries)** | Ngăn chặn tuyệt đối Cartesian Product. Dễ dàng kiểm soát SQL sinh ra. Giảm tối đa tải bộ nhớ và Network I/O. | Phải viết nhiều repository methods. Cần chạy trong cùng một `@Transactional` để gom object graph. | Khi cần nạp chính xác một hoặc một số ít entity với dữ liệu phức tạp. |
| **`@BatchSize`** | Cấu hình đơn giản. Tự động xử lý vấn đề N+1 query. Mã nguồn (Service/Repository) cực kì gọn nhẹ. | Vẫn phát sinh thêm query bổ sung khi chạm vào Lazy properties. Dữ liệu load theo lô thay vì toàn bộ ngay lập tức. | Ứng dụng đọc/ghi danh sách lớn, tải nhiều thực thể mẹ cùng lúc. |
| **Đổi List thành Set & Dùng 1 Query** | Tạm thời vượt qua lỗi `MultipleBagFetchException`. Giữ nguyên 1 câu query duy nhất. | Vẫn bị Cartesian Product. Lãng phí CPU/RAM nghiêm trọng ở backend và network. | KHÔNG NÊN DÙNG trong môi trường thực tế, là anti-pattern. |
| **`@Fetch(FetchMode.SUBSELECT)`** | Tối ưu số lượng query (1 cho gốc, 1 cho mỗi collection). Giải quyết N+1 cho tất cả entity mẹ. | Phụ thuộc chặt chẽ vào Hibernate, khó porting. Có thể query chậm nếu sub-query phức tạp. | Các kịch bản truy vấn phân trang số lượng lớn kết hợp nạp collections. |

## 7. Best Practices (Thực hành chuẩn)
1. **Không bao giờ dùng nhiều `JOIN FETCH` cho các collections độc lập**: Việc `JOIN FETCH` tối đa một (1) `Collection` kết hợp với nhiều `ToOne` entity là giới hạn an toàn.
2. **Sử dụng `@BatchSize` như chiến lược mặc định**: Cấu hình `spring.jpa.properties.hibernate.default_batch_fetch_size=50` (hoặc 100-500) ở cấp độ toàn cục (global level) trong `application.yml` thay vì đặt rải rác annotation.
3. **Sử dụng DTO Projection cho các báo cáo (Read-Only queries)**: Nếu chỉ cần hiển thị dữ liệu lên giao diện, đừng fetch ngược thành Entity. Hãy truy vấn thẳng ra DTO bằng JPQL (ví dụ `SELECT new com.example.MyDto(...) ...`) để tăng hiệu năng tối đa.
4. **Giữ mặc định `FetchType.LAZY`**: Không thay đổi `LAZY` thành `EAGER` chỉ để tránh lỗi cấu hình, vì `EAGER` thường là nguyên nhân gốc sinh ra các Cartesian Product ngầm (Implicit Cartesian Product).
