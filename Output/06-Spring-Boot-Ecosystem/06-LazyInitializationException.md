# 06. LazyInitializationException

## 1. Problem Context (Bối cảnh Vấn đề)
`LazyInitializationException` là một trong những ngoại lệ (exception) phổ biến nhất khi làm việc với JPA/Hibernate trong Spring Boot. Vấn đề thường phát sinh khi ứng dụng cố gắng truy cập vào một quan hệ (relationship) được nạp trễ (lazy loaded) của một entity (thường là `@OneToMany` hoặc `@ManyToMany`) bên ngoài phạm vi của một Hibernate `Session` (hay `EntityManager`) đang mở. Lỗi này điển hình xảy ra tại lớp View (như REST Controller) hoặc bất kỳ vị trí nào thao tác với proxy entity sau khi Database Transaction đã kết thúc.

## 2. Problematic Code/Config
```java
@Entity
public class Author {
    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;
    
    private String name;
    
    // Mặc định @OneToMany là FetchType.LAZY
    @OneToMany(mappedBy = "author")
    private List<Book> books = new ArrayList<>();
    
    // getters and setters omitted for brevity
}

@Service
public class AuthorService {
    private final AuthorRepository authorRepository;
    
    public AuthorService(AuthorRepository authorRepository) {
        this.authorRepository = authorRepository;
    }
    
    @Transactional(readOnly = true)
    public Author getAuthor(Long id) {
        return authorRepository.findById(id)
            .orElseThrow(() -> new EntityNotFoundException());
        // Transaction kết thúc tại đây, Session bị đóng
    }
}

@RestController
@RequestMapping("/api/authors")
public class AuthorController {
    private final AuthorService authorService;
    
    public AuthorController(AuthorService authorService) {
        this.authorService = authorService;
    }
    
    @GetMapping("/{id}")
    public ResponseEntity<AuthorDto> getAuthor(@PathVariable Long id) {
        Author author = authorService.getAuthor(id);
        
        // Gọi books.size() sẽ ném ra LazyInitializationException
        // do Session đã đóng từ trước.
        AuthorDto dto = new AuthorDto();
        dto.setName(author.getName());
        dto.setBookCount(author.getBooks().size()); 
        
        return ResponseEntity.ok(dto);
    }
}
```

## 3. Root Cause Analysis
Nguyên nhân gốc rễ (Root Cause) xuất phát từ cơ chế thiết kế Proxy và vòng đời của `Session` (hoặc `EntityManager`) trong kiến trúc Hibernate:
- Khi tải một entity có quan hệ được cấu hình lazy loading, Hibernate không truy xuất ngay dữ liệu liên kết từ cơ sở dữ liệu. Thay vào đó, nó gán một **Proxy object** (đại diện rỗng) cho collection hoặc object đó.
- Để khởi tạo (initialize) dữ liệu thực tế cho proxy, Hibernate yêu cầu một kết nối database hợp lệ thông qua một `Session` đang mở (được quản lý bởi Database Transaction).
- Khi annotation `@Transactional` trên phương thức `getAuthor` của `AuthorService` kết thúc, `Session` kết nối tới cơ sở dữ liệu sẽ bị đóng lại (flushed and closed).
- Lúc tầng Controller cố gắng lấy thông tin qua hàm `author.getBooks().size()`, proxy sẽ kích hoạt truy vấn để nạp dữ liệu. Tuy nhiên, do `Session` đã không còn khả dụng, Hibernate ném ra `LazyInitializationException` với thông báo: *"could not initialize proxy - no Session"*.

## 4. Proposed Solutions
- **Giải pháp 1: Sử dụng JPQL JOIN FETCH (Khuyến nghị)** - Viết câu truy vấn JPQL tùy chỉnh để chủ động nạp ngay dữ liệu liên kết từ database bằng mệnh đề `JOIN FETCH`.
- **Giải pháp 2: Sử dụng @EntityGraph** - Khai báo `@EntityGraph` trên phương thức của Spring Data JPA để chỉ định các thuộc tính cần tải theo dạng Eager tại thời điểm query.
- **Giải pháp 3: Trích xuất Data Transfer Object (DTO) trong Transaction** - Thực hiện việc khởi tạo lazy collection và chuyển đổi entity sang DTO ngay trong phạm vi của `@Transactional` tại Service layer.
- **Giải pháp 4: Kích hoạt Open Session In View (OSIV)** - Cho phép giữ Session mở suốt vòng đời của HTTP Request. Đây là tính năng mặc định của Spring Boot nhưng được xem là **Anti-pattern** đối với các hệ thống quy mô lớn.

## 5. Solution Implementation

**Cách 1: Sử dụng JPQL JOIN FETCH**
```java
@Repository
public interface AuthorRepository extends JpaRepository<Author, Long> {
    // Chủ động nạp books trong một truy vấn duy nhất
    @Query("SELECT a FROM Author a JOIN FETCH a.books WHERE a.id = :id")
    Optional<Author> findByIdWithBooks(@Param("id") Long id);
}

@Service
public class AuthorService {
    // ...
    @Transactional(readOnly = true)
    public Author getAuthorWithBooks(Long id) {
        return authorRepository.findByIdWithBooks(id)
            .orElseThrow(() -> new EntityNotFoundException());
    }
}
```

**Cách 2: Sử dụng @EntityGraph**
```java
@Repository
public interface AuthorRepository extends JpaRepository<Author, Long> {
    // Cấu hình Entity Graph để tải eager cho trường books
    @EntityGraph(attributePaths = {"books"})
    Optional<Author> findById(Long id);
}
```

**Cách 3: Mapping sang DTO trong Service layer**
```java
@Service
public class AuthorService {
    // ...
    @Transactional(readOnly = true)
    public AuthorDto getAuthorDto(Long id) {
        Author author = authorRepository.findById(id)
            .orElseThrow(() -> new EntityNotFoundException());
            
        // Truy cập collection khi transaction/session vẫn đang được mở
        AuthorDto dto = new AuthorDto();
        dto.setName(author.getName());
        dto.setBookCount(author.getBooks().size()); 
        return dto;
    }
}
```

**Cấu hình bắt buộc: Vô hiệu hóa OSIV**
```yaml
# src/main/resources/application.yml
spring:
  jpa:
    open-in-view: false # Bắt buộc đặt là false trong môi trường Enterprise
```

## 6. Trade-offs (Ưu/Nhược điểm)

| Giải pháp | Ưu điểm | Nhược điểm |
|---|---|---|
| **JPQL JOIN FETCH** | Hiệu năng tốt do chỉ sử dụng 1 query. Giải quyết triệt để N+1 Query. Rõ ràng và dễ kiểm soát. | Dữ liệu trả về có thể dư thừa nếu không sử dụng tới. Dễ sinh ra Cartesian product nếu fetch đồng thời nhiều `OneToMany`. |
| **@EntityGraph** | Cú pháp gọn gàng, hỗ trợ sẵn trong Spring Data JPA. Tránh hardcode chuỗi SQL. | Dễ gây rối cấu hình nếu số lượng graph lớn. Có thể xảy ra rủi ro Cartesian product tương tự JOIN FETCH. |
| **Mapping trong Service** | Không cần viết query mới. Có thể tận dụng Lazy loading một cách linh hoạt. | Có nguy cơ dẫn đến N+1 Query nếu duyệt qua list entity. Logic chuyển đổi DTO bị rò rỉ vào tầng Service thay vì Controller/Mapper. |
| **Kích hoạt OSIV** | Tiện dụng trong giai đoạn prototyping. Giải quyết toàn bộ lỗi LazyInit mà không cần code thêm. | **Anti-pattern**: Giếm dụng kết nối database (Connection) qua các giao tiếp I/O tốn thời gian, dễ gây cạn kiệt Connection Pool và N+1 Query ngầm. |

## 7. Best Practices (Thực hành chuẩn)
- **Luôn tắt Open Session In View (OSIV)**: Khai báo rõ ràng `spring.jpa.open-in-view=false` trong cấu hình. OSIV dễ dàng che giấu các vấn đề truy xuất dữ liệu không hiệu quả, ảnh hưởng nghiêm trọng đến Scalability.
- **Áp dụng chiến lược nạp trễ (Lazy Loading)**: Đảm bảo mọi mapping quan hệ bao gồm `@ManyToOne` và `@OneToOne` đều được định nghĩa là `FetchType.LAZY` (do giá trị mặc định của chúng là EAGER). Chỉ nạp dữ liệu liên quan khi thực sự cần thiết.
- **Ưu tiên sử dụng DTO Projections**: Thay vì truy xuất Entity rồi map sang DTO, cân nhắc việc sử dụng JPQL constructor expression (`SELECT new com.app.dto.AuthorDto(...)`) hoặc Spring Data Projections để tăng tốc độ truy vấn ở tầng Data Access.
- **Đóng gói logic trong Boundary ranh giới giao dịch**: Giới hạn thao tác truy vấn CSDL nằm hoàn toàn bên trong tầng được đánh dấu `@Transactional`. Trả về đối tượng DTO detached (đã ngắt kết nối session) cho Presentation Layer thay vì Hibernate Proxy.
