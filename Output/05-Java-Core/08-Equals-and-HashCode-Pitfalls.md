# Chapter 08: Equals and HashCode Pitfalls (Cạm bẫy Equals và HashCode)

## 1. Problem Context (Bối cảnh Vấn đề)
Trong Java, các cấu trúc dữ liệu dựa trên băm (hash-based collections) như `HashMap`, `HashSet`, hoặc `ConcurrentHashMap` sử dụng hai phương thức `equals()` và `hashCode()` để xác định sự bằng nhau (equality) và lưu trữ/truy xuất đối tượng. Vấn đề thường xảy ra khi các lập trình viên ghi đè (override) phương thức `equals()` nhưng quên ghi đè `hashCode()`, hoặc triển khai không nhất quán giữa hai phương thức này. Hậu quả là ứng dụng bị rò rỉ bộ nhớ (memory leak), không thể tìm thấy các đối tượng trong map, hoặc lưu trữ nhiều bản sao của cùng một thực thể (duplicate entities) trong `HashSet`. Đặc biệt, khi sử dụng các framework ORM như Hibernate/JPA, việc triển khai `equals()` và `hashCode()` sai trên các Entity có thể dẫn đến các ngoại lệ như `LazyInitializationException` hoặc sai lệch trạng thái quản lý của persistence context.

## 2. Problematic Code/Config
Đoạn mã sau minh họa việc một đối tượng `User` được định nghĩa lại `equals()` dựa trên trường `id` và `email`, nhưng hoàn toàn bỏ qua việc ghi đè `hashCode()`.

```java
public class User {
    private Long id;
    private String email;
    private String fullName;

    public User(Long id, String email, String fullName) {
        this.id = id;
        this.email = email;
        this.fullName = fullName;
    }

    // Chỉ ghi đè equals()
    @Override
    public boolean equals(Object o) {
        if (this == o) return true;
        if (o == null || getClass() != o.getClass()) return false;
        User user = (User) o;
        return id != null && id.equals(user.id) && 
               email != null && email.equals(user.email);
    }

    // KHÔNG ghi đè hashCode()
}
```

Kiểm tra hành vi lỗi:
```java
public class HashCodePitfallDemo {
    public static void main(String[] args) {
        Map<User, String> cache = new HashMap<>();
        User user1 = new User(1L, "admin@example.com", "Admin");
        
        cache.put(user1, "Cached Data");

        // Một request khác tạo ra đối tượng có cùng dữ liệu
        User user2 = new User(1L, "admin@example.com", "Admin");

        // Kết quả sẽ là null dù user1.equals(user2) == true
        System.out.println("Data for user2: " + cache.get(user2)); 
    }
}
```

## 3. Root Cause Analysis
Theo hợp đồng (contract) của lớp `java.lang.Object` trong Java:
1. Nếu hai đối tượng bằng nhau khi gọi `equals()`, chúng phải có cùng giá trị `hashCode()`.
2. Nếu hai đối tượng có cùng `hashCode()`, chúng có thể (nhưng không bắt buộc) bằng nhau thông qua `equals()`.

Trong đoạn mã trên, phương thức `equals()` đã được ghi đè để hai đối tượng `User` bằng nhau nếu chúng có cùng `id` và `email`. Tuy nhiên, vì `hashCode()` không được ghi đè, nó mặc định sử dụng cơ chế băm địa chỉ vùng nhớ (memory address) từ `Object.hashCode()`. Do `user1` và `user2` là hai thể hiện độc lập trên Heap, chúng có mã băm khác nhau.

Khi `HashMap` hoạt động, hàm `get()` sẽ lấy giá trị `hashCode()` của `user2` để tìm "bucket" tương ứng. Do mã băm khác nhau, `HashMap` sẽ tìm vào một bucket sai (hoặc bucket trống), và lập tức kết luận là khóa không tồn tại mà không cần gọi hàm `equals()`. Hậu quả là đối tượng không được tìm thấy, dẫn đến lỗi logic ứng dụng nghiêm trọng, tăng tỷ lệ cache miss vô lý hoặc chèn lặp dữ liệu vào `HashSet`.

## 4. Proposed Solutions
- **Giải pháp 1: Ghi đè `hashCode()` tương thích với `equals()`**. Luôn luôn ghi đè đồng thời cả hai phương thức. Chỉ sử dụng những trường được dùng trong `equals()` để tính toán `hashCode()`.
- **Giải pháp 2: Sử dụng thư viện `java.util.Objects` (Java 7+)**. Cung cấp phương thức `Objects.hash()` tiện dụng và an toàn để tạo mã băm dựa trên các tham số truyền vào.
- **Giải pháp 3: Sử dụng Lombok `@EqualsAndHashCode`**. Giảm thiểu boilerplate code và tự động hóa việc tạo phương thức chuẩn xác, nhưng cần chú ý khi áp dụng trên các JPA Entity.
- **Giải pháp 4: Tránh dùng các trường thay đổi (Mutable fields)**. Chỉ nên dùng các trường bất biến (Immutable/final fields) hoặc định danh nghiệp vụ (Business key) để tính toán `hashCode()`, tránh làm thay đổi hash sau khi đối tượng đã được đưa vào một Hash-based collection.

## 5. Solution Implementation
Triển khai giải pháp chuẩn nhất cho ứng dụng Core Java thông qua lớp tiện ích `Objects`:

```java
import java.util.Objects;

public class User {
    private Long id;
    private String email;
    private String fullName;

    public User(Long id, String email, String fullName) {
        this.id = id;
        this.email = email;
        this.fullName = fullName;
    }

    @Override
    public boolean equals(Object o) {
        if (this == o) return true; // Kiểm tra tham chiếu
        if (o == null || getClass() != o.getClass()) return false; // Kiểm tra kiểu dữ liệu an toàn
        
        User user = (User) o;
        
        // Sử dụng Objects.equals để tránh lỗi NullPointerException
        return Objects.equals(id, user.id) && 
               Objects.equals(email, user.email);
    }

    @Override
    public int hashCode() {
        // Chỉ băm các trường được sử dụng trong hàm equals()
        return Objects.hash(id, email);
    }
}
```

Đối với trường hợp là Hibernate / JPA Entity, cần có cách triển khai đặc thù để tránh lỗi Lazy Loading hoặc mất Id khi đối tượng chuyển trạng thái từ Transient sang Persistent (chưa lưu vào DB nên Id = null, sau khi lưu thì Id tự sinh thay đổi):

```java
import javax.persistence.*;

@Entity
@Table(name = "users")
public class UserEntity {
    
    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;
    
    @Column(nullable = false, unique = true)
    private String email; // Sử dụng Natural Key (Khóa tự nhiên) thay cho Surrogate Key (Id tự sinh)

    // ... constructors, getters, setters ...

    @Override
    public boolean equals(Object o) {
        if (this == o) return true;
        if (!(o instanceof UserEntity)) return false; // Dùng instanceof do Hibernate Proxy
        
        UserEntity that = (UserEntity) o;
        
        // Luôn sử dụng getter thay vì truy cập field trực tiếp để vượt qua lớp Proxy
        return getEmail() != null && getEmail().equals(that.getEmail());
    }

    @Override
    public int hashCode() {
        // Trả về một hằng số hoặc hash của Business Key. 
        // Trả về hằng số (VD: 31) tuy làm giảm hiệu năng Hash collection xuống O(N) 
        // nhưng bảo toàn hợp đồng khi Id Entity thay đổi. 
        // Tốt nhất là băm Business Key (trong trường hợp này là email).
        return getClass().hashCode(); 
    }
}
```

## 6. Trade-offs (Ưu/Nhược điểm)

| Giải pháp | Ưu điểm | Nhược điểm |
| --- | --- | --- |
| Thuần Java `Objects.hash()` | Chuẩn JDK, hiệu năng cao, dễ kiểm soát, không lệ thuộc thư viện. | Tăng lượng mã Boilerplate (phải viết bằng tay hoặc sinh tự động bằng IDE). |
| Lombok `@EqualsAndHashCode` | Viết code nhanh chóng, mã nguồn ngắn gọn, cực kỳ rõ ràng. | Dễ gây lỗi đối với JPA Entity do tự động sinh lệnh truy cập biến instance thay vì getter (bị lỗi proxy). |
| Business Key Equals cho JPA | Ngăn chặn lỗi mất Hash khi đối tượng chuyển state (Transient -> Persistent). | Đòi hỏi bảng phải có khóa tự nhiên (Natural ID) không đổi (như UUID, Email). |
| Constant `hashCode()` cho JPA | Chống lỗi Hash hoàn toàn trên các hệ thống không có Business Key. | Làm suy giảm cấu trúc dữ liệu Hash thành cấu trúc LinkedList, hiệu suất O(N) thay vì O(1). |

## 7. Best Practices (Thực hành chuẩn)
1. **Luôn ghi đè cặp đôi (Rule of Pair)**: Đã ghi đè `equals()` thì phải ghi đè `hashCode()` và ngược lại.
2. **Nguyên tắc nhất quán dữ liệu tham chiếu (Consistency Rule)**: Hai thuộc tính được dùng để định nghĩa `equals()` là A và B thì `hashCode()` cũng CHỈ được cấu thành từ A và B.
3. **Tránh sử dụng trường có thể thay đổi (Mutable Properties)**: Tuyệt đối không đưa các trường thường xuyên bị set lại giá trị (như `status`, `balance`) vào hàm tính `hashCode`. Nếu giá trị thay đổi khi đối tượng đang ở trong `HashSet`, đối tượng đó sẽ "lạc mất" vĩnh viễn (memory leak).
4. **Đối với Entity JPA/Hibernate**: Sử dụng `instanceof` thay cho `getClass() == o.getClass()` để đảm bảo hỗ trợ cơ chế lazy loading proxy của Hibernate. Tránh dùng trực tiếp `this.id`, mà hãy dùng `this.getId()`. Tối ưu nhất là sử dụng một Natural Business Key bất biến để tạo mã băm.
