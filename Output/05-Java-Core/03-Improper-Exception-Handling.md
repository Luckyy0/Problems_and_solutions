# Chương: Improper Exception Handling (Xử lý Ngoại lệ Không Đúng Cách)

## 1. Problem Context (Bối cảnh Vấn đề)
Trong các ứng dụng Java quy mô lớn, việc xử lý ngoại lệ (Exception Handling) thường bị xem nhẹ hoặc thực hiện một cách cẩu thả. Vấn đề thường xảy ra khi các lập trình viên lạm dụng việc bắt (catch) `Exception` chung chung, nuốt ngoại lệ (swallowing exceptions) mà không ghi log (logging), hoặc không xử lý đúng cách các tài nguyên chưa được đóng (resource leaks). Điều này dẫn đến khó khăn trong việc gỡ lỗi (debugging) khi có sự cố trên môi trường production, làm ẩn đi các lỗi nghiệp vụ nghiêm trọng và có thể gây rò rỉ tài nguyên hệ thống (như connection pool, file handle).

## 2. Problematic Code/Config
Đoạn mã dưới đây minh họa việc xử lý ngoại lệ sai lầm phổ biến: bắt ngoại lệ chung `Exception`, nuốt ngoại lệ, và không đảm bảo giải phóng tài nguyên.

```java
public void processUserData(String userId) {
    Connection conn = null;
    try {
        conn = database.getConnection();
        // Thực hiện truy vấn dữ liệu người dùng
        PreparedStatement stmt = conn.prepareStatement("SELECT * FROM users WHERE id = ?");
        stmt.setString(1, userId);
        ResultSet rs = stmt.executeQuery();
        
        while(rs.next()) {
            // Xử lý logic nghiệp vụ phức tạp
            processComplexLogic(rs);
        }
    } catch (Exception e) {
        // Anti-pattern: Nuốt ngoại lệ hoặc log một cách nghèo nàn
        System.out.println("Error occurred");
    } finally {
        // Anti-pattern: Có thể ném thêm ngoại lệ trong finally, che khuất ngoại lệ gốc
        if (conn != null) {
            try {
                conn.close();
            } catch (SQLException ex) {
                // Nuốt ngoại lệ lần nữa
            }
        }
    }
}
```

## 3. Root Cause Analysis
- **Catching Generic Exception**: Việc bắt `Exception` chung chung hoặc `Throwable` sẽ bắt luôn cả các lỗi hệ thống không thể phục hồi (như `OutOfMemoryError` nếu là `Throwable`, hoặc `NullPointerException`, `IllegalArgumentException` thuộc `RuntimeException`) mà ứng dụng lẽ ra không nên tự phục hồi. Điều này che giấu nguyên nhân gốc rễ và làm mất dấu stack trace.
- **Exception Swallowing**: Ghi log bằng `System.out.println` hoặc không làm gì cả sẽ làm mất đi toàn bộ stack trace và chi tiết (message) của ngoại lệ. Ở môi trường enterprise, thiếu log tập trung (centralized logging) khiến việc truy vết gần như bất khả thi.
- **Resource Leaks in Finally**: Mặc dù khối `finally` được sử dụng, nhưng việc xử lý thủ công các tài nguyên cũ (`ResultSet`, `PreparedStatement`) đã bị bỏ qua, dẫn tới nguy cơ cạn kiệt con trỏ cơ sở dữ liệu (cursor leak).

## 4. Proposed Solutions
1. **Sử dụng Try-With-Resources**: Tự động quản lý vòng đời và giải phóng tài nguyên (AutoCloseable).
2. **Bắt ngoại lệ cụ thể (Specific Exception Catching)**: Chỉ catch những ngoại lệ có thể xử lý được hoặc cần chuyển đổi sang Custom/Business Exception.
3. **Log ngoại lệ đầy đủ và ném lại (Log and Rethrow/Wrap)**: Ghi log bằng các framework chuyên dụng (SLF4J, Logback) kèm stack trace, sau đó đóng gói lại thành ngoại lệ nghiệp vụ (Custom Exception).
4. **Sử dụng Global Exception Handler**: Ở cấp độ framework (như Spring Boot với `@ControllerAdvice`) để xử lý thống nhất thay vì rải rác.

## 5. Solution Implementation
Giải pháp tiêu chuẩn sử dụng `try-with-resources` và ném ra các `Custom Exception`.

```java
// 1. Định nghĩa Custom Runtime Exception
public class UserProcessingException extends RuntimeException {
    public UserProcessingException(String message, Throwable cause) {
        super(message, cause);
    }
}

// 2. Cài đặt chuẩn
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

public void processUserData(String userId) {
    Logger logger = LoggerFactory.getLogger(this.getClass());
    String query = "SELECT * FROM users WHERE id = ?";

    // Sử dụng try-with-resources để đảm bảo tự động đóng Connection, PreparedStatement và ResultSet
    try (Connection conn = database.getConnection();
         PreparedStatement stmt = conn.prepareStatement(query)) {
        
        stmt.setString(1, userId);
        
        try (ResultSet rs = stmt.executeQuery()) {
            while(rs.next()) {
                processComplexLogic(rs);
            }
        }
    } catch (SQLException e) {
        // Log đầy đủ lỗi với framework chuyên dụng
        logger.error("Database error while processing user data for ID: {}", userId, e);
        // Nén lại (wrap) bằng ngoại lệ nghiệp vụ
        throw new UserProcessingException("Could not process data for user: " + userId, e);
    } catch (BusinessValidationException e) {
        // Bắt các ngoại lệ nghiệp vụ cụ thể riêng biệt
        logger.warn("Validation failed for user ID: {}", userId, e);
        throw e;
    }
}
```

## 6. Trade-offs (Ưu/Nhược điểm)

| Giải pháp | Ưu điểm (Pros) | Nhược điểm (Cons) |
|-----------|----------------|-------------------|
| **Try-With-Resources** | Ngăn chặn rò rỉ tài nguyên, mã nguồn sạch sẽ, không cần khối `finally` phức tạp. | Yêu cầu Java 7+, đối tượng phải implement `AutoCloseable`. |
| **Custom Exceptions** | Dễ dàng phân loại lỗi (Business vs Technical), ẩn đi chi tiết DB với tầng Controller. | Tăng số lượng class trong project. |
| **Catch Specific Exceptions** | Tránh che giấu các lỗi không lường trước (như NPE), logic xử lý rõ ràng cho từng loại lỗi. | Code có thể dài hơn nếu có nhiều loại ngoại lệ (có thể khắc phục bằng multi-catch). |

## 7. Best Practices (Thực hành chuẩn)
- **Fail Fast**: Để các lỗi lập trình (như `NullPointerException`, `IllegalArgumentException`) làm crash tiến trình hoặc bị ném lên tới tầng cao nhất để phát hiện sớm thay vì cố gắng catch chúng.
- **Log Framework**: Luôn sử dụng thư viện logging chuẩn (như SLF4J + Logback). Đừng bao giờ sử dụng `e.printStackTrace()` hoặc `System.out.println()`.
- **Rethrow Carefully**: Khi bắt (catch) và ném lại (rethrow), luôn truyền nguyên bản `exception` vào (như `new CustomException("msg", e)`) để bảo toàn stack trace gốc.
- **Global Handling**: Đối với các ứng dụng Web/API (như Spring Boot), không dùng `try-catch` trong Controller. Thay vào đó, để ngoại lệ lan truyền lên tầng trên và xử lý tập trung bằng `@ExceptionHandler`.
