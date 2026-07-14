# 37 - N+1 Query Problem

## 1. Problem Context (Bối cảnh Vấn đề)
Vấn đề **N+1 Query** là một trong những nguyên nhân phổ biến nhất làm suy giảm hiệu suất (performance degradation) trong các ứng dụng sử dụng ORM (Object-Relational Mapping) như Hibernate, Entity Framework, hay Prisma. 

Vấn đề xảy ra khi hệ thống thực hiện 1 câu truy vấn để lấy ra N bản ghi cha (parent records), nhưng sau đó lại thực hiện thêm N câu truy vấn riêng biệt để lấy dữ liệu con (child records) tương ứng cho từng bản ghi cha đó. Kết quả là cơ sở dữ liệu phải xử lý **1 + N** câu truy vấn thay vì chỉ 1 hoặc 2 câu.

## 2. Problematic Code (Code gây ra vấn đề)
Giả sử chúng ta có 2 Entity là `Author` và `Book` (Một tác giả có nhiều sách).

```java
@Entity
public class Author {
    @Id
    private Long id;
    private String name;
    
    // Mặc định @OneToMany là FetchType.LAZY
    @OneToMany(mappedBy = "author")
    private List<Book> books;
}
```

Service xử lý logic lấy danh sách tác giả và in ra tên từng cuốn sách:

```java
@Service
public class AuthorService {
    @Autowired
    private AuthorRepository authorRepository;

    @Transactional
    public void printAuthorBooks() {
        // 1 Query: Lấy ra danh sách N tác giả
        List<Author> authors = authorRepository.findAll(); 

        for (Author author : authors) {
            // N Queries: Vòng lặp kích hoạt truy vấn cho mỗi tác giả
            // Hibernate thực thi: SELECT * FROM book WHERE author_id = ?
            System.out.println("Author: " + author.getName());
            for (Book book : author.getBooks()) { 
                System.out.println(" - " + book.getTitle());
            }
        }
    }
}
```

Nếu có 100 tác giả trong cơ sở dữ liệu, đoạn code trên sẽ thực thi **101 câu truy vấn** (1 để lấy authors, 100 để lấy books).

## 3. Root Cause Analysis (Phân tích nguyên nhân khoa học)
- **Lazy Loading (Tải lười):** Hầu hết các ORM mặc định thiết lập lazy loading cho các quan hệ collection (như `@OneToMany`). Điều này tốt cho bộ nhớ vì nó không tải dữ liệu thừa. Tuy nhiên, khi lập trình viên lặp qua collection đó, ORM bị ép buộc phải gửi truy vấn ngay lập tức tới CSDL để lấy dữ liệu.
- **Vòng lặp trong code ứng dụng (Application Loop):** Cơ sở dữ liệu RDBMS được tối ưu hóa cho các thao tác theo tập hợp (Set-based operations), không phải cho các vòng lặp (Procedural loops) gửi từng lệnh riêng lẻ.
- **Độ trễ mạng (Network Latency):** Thời gian thực thi của N+1 truy vấn không chỉ là thời gian CPU của CSDL, mà còn là `N * Latency` của mạng giữa Server và Database.

## 4. Proposed Solutions (Đề xuất giải pháp)

Có nhiều cách để khắc phục vấn đề N+1:

1. **Sử dụng `JOIN FETCH` (JPQL/HQL):** Ép ORM thực hiện truy vấn JOIN ngay lập tức.
2. **Sử dụng `@EntityGraph`:** Định nghĩa biểu đồ thực thể để hướng dẫn Spring Data JPA biết cần fetch những quan hệ nào.
3. **Sử dụng cơ chế Batch Fetching (`@BatchSize` / `IN` clause):** Gom nhóm các truy vấn con thành một câu lệnh `IN (id1, id2, ...)`.
4. **Viết Native SQL / DTO Projection:** Truy vấn thẳng vào DTO bằng native query nếu cấu trúc quá phức tạp.

## 5. Solution Implementation (Cài đặt giải pháp)

### Giải pháp 1: Sử dụng `JOIN FETCH` (Đơn giản nhất)
Chỉ định rõ trong Repository để Hibernate join 2 bảng trong 1 truy vấn.

```java
public interface AuthorRepository extends JpaRepository<Author, Long> {
    
    // Hibernate sẽ thực thi 1 câu: 
    // SELECT a.*, b.* FROM author a JOIN FETCH book b ON a.id = b.author_id
    @Query("SELECT a FROM Author a JOIN FETCH a.books")
    List<Author> findAllWithBooks();
}
```

### Giải pháp 2: Sử dụng `@EntityGraph` (Linh hoạt trong Spring Data)
Bạn có thể định nghĩa quan hệ cần lấy trực tiếp trên method.

```java
public interface AuthorRepository extends JpaRepository<Author, Long> {
    
    @EntityGraph(attributePaths = {"books"})
    List<Author> findAll(); // Tương đương JOIN FETCH nhưng code ngắn hơn
}
```

### Giải pháp 3: Sử dụng Hibernate `@BatchSize`
Cấu hình này cực kỳ hữu ích nếu bạn có nhiều mức độ quan hệ (ví dụ: Author -> Book -> Review) và không muốn tạo ra một câu truy vấn khổng lồ (Cartesian Product).

Trong `application.properties`:
```properties
# Sẽ gom các ID lại: SELECT * FROM book WHERE author_id IN (?, ?, ?, ?...) 
spring.jpa.properties.hibernate.default_batch_fetch_size=50
```

Khi đó, nếu có 100 Authors, thay vì 101 câu queries, Hibernate sẽ chỉ chạy: 
1 câu lấy Authors + 2 câu (mỗi câu lấy books cho 50 authors) = **3 câu queries**.

## 6. Trade-offs (Ưu/Nhược điểm)

| Giải pháp | Ưu điểm | Nhược điểm |
| :--- | :--- | :--- |
| **JOIN FETCH** | Chỉ tốn đúng 1 query. Tốc độ rất nhanh. | Có thể gây lỗi `MultipleBagFetchException` nếu join nhiều quan hệ List. Gây thừa thãi dữ liệu (Cartesian Product) nếu không phân trang cẩn thận. |
| **EntityGraph** | Giữ code query sạch sẽ, không cần viết lại JPQL. | Vẫn gặp vấn đề Cartesian Product như JOIN FETCH khi có >1 Collection. |
| **Batch Fetching** | Cực kỳ an toàn, cấu hình 1 lần áp dụng toàn hệ thống, tránh được Cartesian Product. Phân trang hoạt động tốt. | Vẫn tốn > 1 query (nhưng đã giảm đáng kể), ví dụ Batch 50 thì 1000 record tốn 21 queries. |

## 7. Best Practices (Thực hành chuẩn)

1. **Tránh EAGER Fetching ở cấp độ Entity:** Đừng bao giờ giải quyết N+1 bằng cách đặt `@OneToMany(fetch = FetchType.EAGER)`. Điều này sẽ khiến CSDL luôn tải danh sách Book ngay cả khi bạn chỉ muốn đếm số lượng Author, dẫn đến thảm họa hiệu năng khác.
2. **Ưu tiên Batch Fetching làm Default:** Luôn luôn cấu hình `default_batch_fetch_size = 50` hoặc `100` trong mọi dự án Spring Boot sử dụng JPA để tạo ra một "mạng lưới an toàn" ngăn chặn N+1 bùng nổ.
3. **Dùng DTO Projection khi chỉ đọc:** Nếu bạn chỉ cần API trả về JSON, không có ý định sửa dữ liệu, hãy truy vấn thẳng ra DTO bằng JPQL/Native SQL thay vì lôi nguyên một cục Entity (cùng các quan hệ của nó) vào bộ nhớ.
4. **Sử dụng Hibernate-types / Hypersistence Optimizer:** Nếu có khả năng, tích hợp các công cụ báo lỗi N+1 ngay trong lúc chạy test (ví dụ: `vladmihalcea/hypersistence-optimizer`).
