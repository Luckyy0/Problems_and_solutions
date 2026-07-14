# 06. Mutable Key in HashMap

## 1. Problem Context (Bối cảnh Vấn đề)
Trong Java, `HashMap` và `HashSet` là các cấu trúc dữ liệu cực kỳ phổ biến để lưu trữ và truy xuất dữ liệu với độ phức tạp thời gian trung bình là O(1). Tuy nhiên, một trong những lỗi nghiêm trọng nhất thường gặp ở môi trường Enterprise là việc sử dụng các đối tượng có thể thay đổi trạng thái (mutable objects) làm khóa (key) trong `HashMap`. Khi các thuộc tính bên trong của khóa bị thay đổi sau khi đối tượng đã được chèn vào Map, hệ thống sẽ không thể truy xuất lại giá trị tương ứng, dẫn đến thất thoát dữ liệu (data loss), lỗi logic nghiệp vụ, và nguy cơ rò rỉ bộ nhớ (memory leak).

## 2. Problematic Code/Config
Đoạn code dưới đây minh họa việc sử dụng một mutable object (`Employee`) làm khóa. Sau khi chèn vào `HashMap`, ID của nhân viên bị thay đổi.

```java
import java.util.HashMap;
import java.util.Map;
import java.util.Objects;

class Employee {
    private int id;
    private String name;

    public Employee(int id, String name) {
        this.id = id;
        this.name = name;
    }

    public void setId(int id) { this.id = id; }
    public int getId() { return id; }

    @Override
    public boolean equals(Object o) {
        if (this == o) return true;
        if (o == null || getClass() != o.getClass()) return false;
        Employee employee = (Employee) o;
        return id == employee.id;
    }

    @Override
    public int hashCode() {
        return Objects.hash(id);
    }
}

public class MutableKeyAntiPattern {
    public static void main(String[] args) {
        Map<Employee, String> employeeDepartments = new HashMap<>();
        
        Employee emp = new Employee(1, "Alice");
        employeeDepartments.put(emp, "Engineering");
        
        // Trạng thái của đối tượng khóa (key) bị thay đổi
        emp.setId(2);
        
        // Truy xuất lại giá trị
        String department = employeeDepartments.get(emp);
        System.out.println("Department: " + department); // Output: null
        
        // Map vẫn chứa phần tử nhưng không thể truy xuất bằng khóa hiện tại
        System.out.println("Map size: " + employeeDepartments.size()); // Output: 1
    }
}
```

## 3. Root Cause Analysis
Bản chất của `HashMap` trong Java hoạt động dựa trên cơ chế băm (hashing). Khi một cặp key-value được gọi thông qua `put()`, Java sẽ:
1. Gọi phương thức `hashCode()` của key để tính toán một số nguyên (hash value).
2. Dựa vào hash value này, `HashMap` thực hiện phép toán bitwise (hash & (n - 1)) để xác định vị trí ngăn xếp (bucket index) trong mảng lưu trữ nội bộ (internal array).
3. Đặt Node chứa key-value vào bucket đó.

Khi thực hiện thao tác `get()`, `HashMap` lại tính toán `hashCode()` của key được truyền vào để tìm đúng bucket, sau đó dùng hàm `equals()` để duyệt qua các Node trong bucket đó nhằm tìm ra key khớp hoàn toàn.

Trong đoạn code trên, khi `emp.setId(2)` được gọi, hàm `hashCode()` của `Employee` bị thay đổi (từ hash của `1` thành hash của `2`). Khi gọi `employeeDepartments.get(emp)`, `HashMap` sử dụng `hashCode` mới để tìm kiếm và quét ở một bucket hoàn toàn khác so với bucket lúc ban đầu khi đối tượng được chèn vào. Do đó, nó không thể tìm thấy dữ liệu và trả về `null`. Object gốc vẫn nằm trong bộ nhớ của `HashMap` nhưng trở nên không thể tiếp cận (unreachable) thông qua các phương thức tra cứu chuẩn, gây ra Memory Leak.

## 4. Proposed Solutions
Để giải quyết triệt để vấn đề này, các kiến trúc sư phần mềm đề xuất các giải pháp sau:
- **Giải pháp 1: Sử dụng các lớp Immutable có sẵn**: Sử dụng `String`, `Integer`, `UUID` làm khóa thay vì custom objects.
- **Giải pháp 2: Thiết kế Immutable Custom Class**: Nếu bắt buộc phải dùng đối tượng tùy chỉnh làm khóa, hãy đảm bảo lớp đó là bất biến (Immutable). Tất cả các trường phải là `final` và không cung cấp hàm setter.
- **Giải pháp 3: Sử dụng Java Record (từ Java 14+)**: Sử dụng bản ghi (Record) để tạo các lớp bất biến một cách ngắn gọn và an toàn làm key.

## 5. Solution Implementation
Giải pháp toàn diện nhất cho Enterprise là thiết kế Custom Key class theo mô hình Immutable hoặc sử dụng Java Record.

**Cách 1: Sử dụng Immutable Class truyền thống**
```java
import java.util.Objects;

public final class ImmutableEmployeeKey {
    private final int id;
    private final String departmentCode;

    public ImmutableEmployeeKey(int id, String departmentCode) {
        this.id = id;
        this.departmentCode = departmentCode;
    }

    public int getId() { return id; }
    public String getDepartmentCode() { return departmentCode; }

    @Override
    public boolean equals(Object o) {
        if (this == o) return true;
        if (o == null || getClass() != o.getClass()) return false;
        ImmutableEmployeeKey that = (ImmutableEmployeeKey) o;
        return id == that.id && Objects.equals(departmentCode, that.departmentCode);
    }

    @Override
    public int hashCode() {
        return Objects.hash(id, departmentCode);
    }
}
```

**Cách 2: Sử dụng Java Record (Khuyến nghị cho Java 14+)**
```java
import java.util.HashMap;
import java.util.Map;

// Record mặc định là immutable. Các trường là final, có sẵn equals() và hashCode()
public record EmployeeKey(int id, String departmentCode) {}

public class BestPracticeSolution {
    public static void main(String[] args) {
        Map<EmployeeKey, String> map = new HashMap<>();
        
        EmployeeKey key = new EmployeeKey(1, "ENG");
        map.put(key, "Alice");
        
        // Không có cách nào thay đổi thuộc tính của EmployeeKey sau khi khởi tạo
        // key.id = 2; // Lỗi biên dịch
        
        System.out.println("Employee: " + map.get(new EmployeeKey(1, "ENG"))); // Output: Alice
    }
}
```

## 6. Trade-offs (Ưu/Nhược điểm)

| Giải pháp | Ưu điểm | Nhược điểm | Use Case Phù hợp |
|-----------|---------|------------|------------------|
| **Dùng String/UUID làm Key** | Đơn giản, an toàn tuyệt đối, hiệu suất băm (hashing) cực tốt. | Có thể gây trùng lặp khóa hoặc khó map nhiều điều kiện logic phức tạp. | Các Hash map cơ bản, tra cứu ID đơn giản. |
| **Dùng Immutable Class** | Đóng gói được nhiều thuộc tính thành một khóa, đảm bảo an toàn, tránh memory leak. | Boilerplate code cao (phải viết constructor, getters, `equals()`, `hashCode()`). | Các dự án dùng phiên bản Java cũ (< 14). |
| **Dùng Java Record** | Mã nguồn cực kỳ ngắn gọn, tự động sinh `equals()`/`hashCode()` chuẩn, hiệu năng cao, an toàn. | Chỉ khả dụng từ Java 14 trở đi, không thể kế thừa các lớp khác. | Enterprise backend dùng phiên bản Java hiện đại. |

## 7. Best Practices (Thực hành chuẩn)
1. **Immutable Keys Only**: TUYỆT ĐỐI KHÔNG sử dụng các đối tượng có thể thay đổi trạng thái (Mutable Objects) làm khóa trong `HashMap`, `HashSet` hoặc `ConcurrentHashMap`.
2. **Override đồng thời equals() và hashCode()**: Khi tạo custom key class, hãy luôn ghi đè cả hai phương thức. Nếu hai object `equals() == true` thì chúng bắt buộc phải có `hashCode()` bằng nhau.
3. **Ưu tiên Java Record**: Đối với các dự án Java hiện đại (Java 14+), luôn sử dụng `record` khi định nghĩa các Data Transfer Objects (DTO) hoặc các đối tượng sử dụng chuyên biệt làm khóa.
4. **Trường hợp bắt buộc dùng Mutable Key**: Nếu vì lý do nghiệp vụ đặc biệt phải dùng đối tượng mutable, KHÔNG BAO GIỜ thay đổi các trường tham gia vào việc tính toán `hashCode()` sau khi đã thêm vào Map. (Tuy nhiên, điều này rất khó kiểm soát và không được khuyến khích trong thực tế).
