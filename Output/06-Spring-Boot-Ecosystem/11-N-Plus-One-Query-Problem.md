# 11 - Bài toán Truy vấn N+1 (N+1 Query Problem)

## 1. Problem Context (Bối cảnh Vấn đề)
Bài toán Truy vấn N+1 (N+1 Query Problem) là một trong những lỗi hiệu suất phổ biến nhất khi sử dụng Object-Relational Mapping (ORM) frameworks như Hibernate trong hệ sinh thái Spring Boot. Vấn đề này xảy ra khi ứng dụng thực hiện một câu truy vấn (1) để lấy danh sách các thực thể cha (ví dụ: `Author`), sau đó thực hiện thêm N câu truy vấn để lấy danh sách các thực thể con tương ứng (ví dụ: `Book`) cho mỗi thực thể cha.
Kết quả là thay vì thực thi 1 hoặc 2 câu truy vấn SQL để lấy toàn bộ dữ liệu, ứng dụng lại thực thi 1 + N câu truy vấn, gây ra độ trễ mạng (network latency) nghiêm trọng và làm quá tải hệ thống quản trị cơ sở dữ liệu (RDBMS) khi N lớn.

## 2. Problematic Code/Config
Dưới đây là một ví dụ điển hình gây ra lỗi truy vấn N+1.

**Entity Classes:**
```java
@Entity
@Table(name = "authors")
public class Author {
    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;
    
    private String name;

    // Mặc định @OneToMany là FetchType.LAZY
    @OneToMany(mappedBy = "author")
    private List<Book> books = new ArrayList<>();
    
    // getters and setters
}

@Entity
@Table(name = "books")
public class Book {
    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;
    
    private String title;

    @ManyToOne(fetch = FetchType.LAZY)
    @JoinColumn(name = "author_id")
    private Author author;
    
    // getters and setters
}
```

**Service Layer:**
```java
@Service
public class AuthorService {
    private final AuthorRepository authorRepository;

    public AuthorService(AuthorRepository authorRepository) {
        this.authorRepository = authorRepository;
    }

    @Transactional(readOnly = true)
    public List<AuthorDto> getAllAuthorsWithBooks() {
        // (1) Truy vấn 1: Lấy tất cả Authors
        List<Author> authors = authorRepository.findAll(); 
        
        return authors.stream().map(author -> {
            AuthorDto dto = new AuthorDto();
            dto.setName(author.getName());
            // (N) Truy vấn N: Lazy loading được kích hoạt khi gọi author.getBooks()
            dto.setBookTitles(author.getBooks().stream()
                                    .map(Book::getTitle)
                                    .collect(Collectors.toList()));
            return dto;
        }).collect(Collectors.toList());
    }
}
```

## 3. Root Cause Analysis
Nguyên nhân gốc rễ (Root Cause) của N+1 Query đến từ cơ chế **Lazy Loading** kết hợp với cách truy xuất dữ liệu dạng vòng lặp. 
1. **Lazy Loading Initialization**: ORM không nạp (load) các entity con (`Book`) ngay khi lấy entity cha (`Author`) để tối ưu hóa bộ nhớ. Thay vào đó, Hibernate sử dụng các Proxy object cho collection `books`.
2. **Thực thi vòng lặp**: Trong phương thức `getAllAuthorsWithBooks()`, câu lệnh `authorRepository.findAll()` sẽ sinh ra 1 câu lệnh SQL: `SELECT * FROM authors`. Nếu trong database có N tác giả, Hibernate sẽ trả về N đối tượng `Author`.
3. **Proxy Triggering**: Khi duyệt qua danh sách N tác giả và gọi hàm `author.getBooks().stream()`, Hibernate Proxy sẽ đánh chặn (intercept) lời gọi hàm và phát sinh một câu truy vấn SQL riêng rẽ để lấy books của tác giả đó: `SELECT * FROM books WHERE author_id = ?`. Hành động này lặp lại N lần.

Hậu quả là hệ thống chịu N overhead do connection, parse SQL, và network RTT (Round Trip Time), làm giảm băng thông tổng thể (Throughput) trầm trọng.

## 4. Proposed Solutions
Để giải quyết bài toán N+1 trong Spring Data JPA/Hibernate, chúng ta có các giải pháp sau:
1. **Sử dụng `JOIN FETCH` trong JPQL**: Tải toàn bộ đồ thị thực thể (Entity Graph) trong một câu truy vấn duy nhất qua INNER/LEFT JOIN.
2. **Sử dụng `@EntityGraph`**: Tính năng của JPA 2.1 cho phép định nghĩa các đường dẫn thuộc tính (attribute paths) cần được Fetch Eagerly mà không phải viết JPQL thủ công.
3. **Sử dụng Hibernate `@BatchSize`**: Tránh N truy vấn bằng cách gom (batch) các lượt tải con lại với nhau thành các nhóm có kích thước cố định.
4. **Sử dụng DTO Projections kết hợp SQL/JPQL tùy chỉnh**: Truy vấn trực tiếp vào các Data Transfer Object thay vì Managed Entities.

## 5. Solution Implementation

**Giải pháp tối ưu nhất (Sử dụng `@EntityGraph` để tránh Hardcode JPQL):**

Chúng ta sẽ điều chỉnh lại `AuthorRepository` để sử dụng `@EntityGraph`:

```java
import org.springframework.data.jpa.repository.EntityGraph;
import org.springframework.data.jpa.repository.JpaRepository;

public interface AuthorRepository extends JpaRepository<Author, Long> {
    
    // Spring Data JPA sẽ tự động build query sử dụng LEFT OUTER JOIN với bảng books
    @EntityGraph(attributePaths = {"books"})
    List<Author> findAll();
}
```

**Hoặc nếu sử dụng `JOIN FETCH` thủ công:**

```java
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Query;

public interface AuthorRepository extends JpaRepository<Author, Long> {
    
    // Sử dụng từ khóa JOIN FETCH
    @Query("SELECT a FROM Author a LEFT JOIN FETCH a.books")
    List<Author> findAllAuthorsWithBooks();
}
```

**Sử dụng `@BatchSize` cho giải pháp toàn cục (Global level):**

Thêm thuộc tính cấu hình trong `application.yml` để Hibernate tự động gom lô các lazy collections:

```yaml
spring:
  jpa:
    properties:
      hibernate:
        default_batch_fetch_size: 50 # Hoặc 100 tùy thuộc vào kích thước RAM và DB engine
```
Với cấu hình này, thay vì N câu truy vấn, Hibernate sẽ gộp lại bằng toán tử `IN` (ví dụ `WHERE author_id IN (?, ?, ..., ?)`), giảm số lượng truy vấn xuống còn `1 + (N / BatchSize)`.

## 6. Trade-offs (Ưu/Nhược điểm)

| Giải pháp | Ưu điểm (Pros) | Nhược điểm (Cons) | Khi nào nên dùng? |
| :--- | :--- | :--- | :--- |
| **`JOIN FETCH` / `@EntityGraph`** | Chỉ mất đúng 1 query. Giải quyết triệt để vấn đề mạng RTT. | Cartesian Product: Dữ liệu cha bị nhân bản (duplicate) ở Application Layer, gây ngốn RAM nếu collection quá lớn. Cảnh báo lỗi cấu hình nếu có nhiều túi (Multiple Bags). | Khi cần đọc cùng lúc cha và một tập con nhất định, kích thước dữ liệu vừa phải. |
| **`@BatchSize` / `default_batch_fetch_size`** | Giải quyết vấn đề Cartesian Product, không bị lỗi Multiple Bags. Dễ dàng bật ở cấp độ toàn cục. | Vẫn tốn `1 + (N / BatchSize)` queries thay vì 1 query. | Khi làm việc với nhiều collection liên kết hoặc muốn giảm N+1 nhanh nhất mà không phải thay đổi code nhiều. |
| **DTO Projections (Native/JPQL)** | Hiệu suất (Performance) tuyệt đối nhất vì chỉ select các cột cần thiết. Không vướng bận cơ chế quản lý Entity của Hibernate. | Mất đi sức mạnh ORM, phải map thủ công. Viết SQL phức tạp. | Các API báo cáo (Reports) hoặc API đọc lưu lượng siêu cao (High Read Throughput). |

## 7. Best Practices (Thực hành chuẩn)
- **Mặc định Lazy Loading**: Luôn giữ cài đặt `@ManyToOne(fetch = FetchType.LAZY)` và `@OneToOne(fetch = FetchType.LAZY)`. Tuyệt đối không dùng `FetchType.EAGER` vì nó có thể kích hoạt N+1 ở những nơi không mong muốn.
- **Áp dụng Batch Fetching toàn cục**: Luôn set `spring.jpa.properties.hibernate.default_batch_fetch_size` từ `50` đến `100` trong mọi ứng dụng Enterprise. Nó là phao cứu sinh ("safety net") tuyệt vời cho những chỗ quên tối ưu.
- **Sử dụng DTO thay vì Entity**: Tại Controller/API Layer, không bao giờ expose Entity (và các Proxy của nó) ra JSON/Jackson serialize để tránh việc serializer vô tình trigger lazy loading và gây lỗi vòng lặp (Circular Reference) hoặc N+1.
- **Theo dõi số lượng truy vấn (Query Monitoring)**: Dùng các công cụ cấu hình như `spring.jpa.show-sql=true` kết hợp với `DataSource-Proxy` (như library `datasource-proxy` của vladmihalcea) trên môi trường DEV để assert số lượng truy vấn (ví dụ viết Test case kiểm tra số lượng câu lệnh SQL không được vượt quá một giới hạn cụ thể).
