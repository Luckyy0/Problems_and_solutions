# Chapter 31: Bulk Insert Optimization

## 1. Problem Context (Bối cảnh Vấn đề)
Khi làm việc với các hệ thống backend, đặc biệt là các quy trình ETL (Extract, Transform, Load), import dữ liệu từ file CSV/Excel, hoặc đồng bộ hóa dữ liệu từ hệ thống khác, chúng ta thường xuyên phải chèn (insert) một lượng lớn dữ liệu (hàng nghìn đến hàng triệu dòng) vào PostgreSQL.
Nếu sử dụng vòng lặp `FOR` hoặc các câu lệnh `INSERT` đơn lẻ, hiệu suất sẽ cực kỳ tệ hại. Hệ thống sẽ tiêu tốn tài nguyên cho việc mở connection, parsing câu lệnh SQL, và ghi disk/WAL (Write-Ahead Logging) lặp đi lặp lại cho mỗi dòng dữ liệu. Điều này dẫn đến thời gian xử lý kéo dài hàng giờ, gây bottleneck cho toàn bộ hệ thống.

## 2. Problematic Code/Config
Dưới đây là một ví dụ điển hình về anti-pattern khi xử lý bulk insert trong Spring Data JPA. Đoạn mã này lặp qua một danh sách lớn và gọi `save()` cho từng đối tượng.

```java
@Service
public class DataImportService {

    @Autowired
    private UserRepository userRepository;

    @Transactional
    public void importUsers(List<User> users) {
        // Anti-pattern: Chèn từng record một
        for (User user : users) {
            userRepository.save(user); 
        }
    }
}
```

Trong PostgreSQL, khi không được tối ưu, đoạn code trên sẽ dịch ra hàng vạn câu lệnh SQL độc lập:
```sql
INSERT INTO users (id, name, email) VALUES (1, 'Alice', 'alice@example.com');
INSERT INTO users (id, name, email) VALUES (2, 'Bob', 'bob@example.com');
-- ... hàng nghìn câu lệnh như vậy
```

## 3. Root Cause Analysis
Phân tích nguyên nhân gốc rễ gây ra hiệu năng kém khi chèn dữ liệu từng dòng (row-by-row insertion):

1.  **Network Overhead**: Mỗi câu lệnh `INSERT` yêu cầu một round-trip qua mạng từ ứng dụng đến database. Nếu latency là 1ms, 1 triệu dòng sẽ mất 1000 giây (gần 17 phút) chỉ riêng cho thời gian truyền tải mạng.
2.  **Transaction Overhead**: Theo mặc định, nếu không nằm trong một transaction rõ ràng, mỗi câu lệnh `INSERT` sẽ tự động mở và commit một transaction riêng biệt (Auto-commit mode). Quá trình commit đòi hỏi phải flush dữ liệu xuống đĩa (WAL fsync), làm cho ổ cứng bị quá tải (Disk I/O bottleneck).
3.  **Parsing & Planning Overhead**: PostgreSQL phải thực hiện phân tích cú pháp (parse), lập kế hoạch thực thi (plan), và tối ưu hóa cho từng câu lệnh SQL đơn lẻ thay vì thực hiện một lần cho tất cả.
4.  **Index và Constraint Maintenance**: Sau mỗi câu lệnh `INSERT`, PostgreSQL phải cập nhật ngay lập tức các index và kiểm tra các constraints (Unique, Foreign Key). Việc cập nhật index từng dòng gây ra nhiều thao tác phân tách trang (page splits) và phân mảnh (fragmentation) trên cấu trúc B-Tree.

## 4. Proposed Solutions
Để giải quyết bài toán bulk insert, chúng ta có các giải pháp từ cấp độ ứng dụng đến cấp độ Database:

1.  **Batch Insert (Hibernate/JPA Batching)**: Nhóm nhiều câu lệnh `INSERT` lại thành một lô (batch) và gửi một lần.
2.  **Multi-row `INSERT` (VALUES ...)**: Sử dụng cú pháp SQL chèn nhiều hàng trong một câu lệnh `INSERT`.
3.  **Sử dụng `COPY` Command (Fastest)**: Đây là cơ chế native của PostgreSQL, thiết kế chuyên biệt cho việc load lượng lớn dữ liệu.
4.  **Tắt tạm thời Index và Constraints**: Drop các index/trigger trước khi bulk load và tạo lại (rebuild) sau khi xong.

## 5. Solution Implementation

### Giải pháp 1: Multi-row `INSERT` với JdbcTemplate (Spring Boot)
Thực hiện chèn hàng ngàn record trong một câu lệnh SQL duy nhất bằng `JdbcTemplate.batchUpdate`.

```java
@Service
public class UserBulkService {

    @Autowired
    private JdbcTemplate jdbcTemplate;

    @Transactional
    public void batchInsertUsers(List<User> users) {
        String sql = "INSERT INTO users (name, email) VALUES (?, ?)";

        jdbcTemplate.batchUpdate(sql, new BatchPreparedStatementSetter() {
            @Override
            public void setValues(PreparedStatement ps, int i) throws SQLException {
                User user = users.get(i);
                ps.setString(1, user.getName());
                ps.setString(2, user.getEmail());
            }

            @Override
            public int getBatchSize() {
                return users.size();
            }
        });
    }
}
```
*Lưu ý: Bạn cần thêm cấu hình `reWriteBatchedInserts=true` trong chuỗi kết nối JDBC của PostgreSQL để trình điều khiển (driver) thực sự gom các giá trị lại thành cú pháp `INSERT INTO ... VALUES (...), (...)`.*
`spring.datasource.url=jdbc:postgresql://localhost:5432/mydb?reWriteBatchedInserts=true`

### Giải pháp 2: Sử dụng `COPY` Command qua PostgreSQL JDBC (Hiệu năng cực cao)
Cơ chế `COPY` là cách chuẩn và nhanh nhất để bulk load trong PostgreSQL. Sử dụng `CopyManager` từ thư viện `org.postgresql`.

```java
import org.postgresql.copy.CopyManager;
import org.postgresql.core.BaseConnection;
import java.io.StringReader;

@Service
public class PostgresCopyService {

    @Autowired
    private DataSource dataSource;

    public void bulkLoadUsingCopy(List<User> users) throws Exception {
        try (Connection conn = dataSource.getConnection()) {
            BaseConnection baseConn = conn.unwrap(BaseConnection.class);
            CopyManager copyManager = new CopyManager(baseConn);
            
            // Xây dựng dữ liệu dạng CSV in-memory
            StringBuilder csvData = new StringBuilder();
            for (User user : users) {
                csvData.append(user.getName())
                       .append(",")
                       .append(user.getEmail())
                       .append("\n");
            }
            
            // Thực thi lệnh COPY native của PostgreSQL
            String copySql = "COPY users (name, email) FROM STDIN WITH CSV";
            copyManager.copyIn(copySql, new StringReader(csvData.toString()));
        }
    }
}
```

## 6. Trade-offs (Ưu/Nhược điểm)

| Giải pháp | Ưu điểm | Nhược điểm | Use case tốt nhất |
| :--- | :--- | :--- | :--- |
| **Row-by-row `save()`** | Dễ code, kiểm soát tốt logic nghiệp vụ trên từng Entity. | Hiệu năng cực kỳ tệ, gây quá tải Disk I/O và Network. | Chèn 1 - 10 records. |
| **JPA/Hibernate Batching** | Vẫn sử dụng được ORM, mã nguồn hướng đối tượng (OO). | Khó cấu hình đúng, tốn RAM do Hibernate session cache phình to. | Vài nghìn records, logic JPA phức tạp. |
| **JDBC `batchUpdate`** | Nhanh hơn nhiều JPA, dễ kiểm soát SQL thuần, ít tốn RAM. | Phải viết raw SQL, mất tính tiện lợi của ORM. Cần set `reWriteBatchedInserts`. | Vài vạn records. ETL cơ bản. |
| **PostgreSQL `COPY`** | Hiệu năng vô địch (nhanh nhất). Tối ưu I/O và WAL ở mức database. | Khó bảo trì, phải format dữ liệu (CSV/Binary). Bypass qua cơ chế ORM. | Hàng triệu records. Import từ file, Data Migration. |

## 7. Best Practices (Thực hành chuẩn)

Đối với hệ thống Enterprise, khi thực hiện tác vụ Bulk Insert vào PostgreSQL, cần tuân thủ các quy tắc sau:

1.  **Cấu hình `reWriteBatchedInserts=true`**: Luôn đảm bảo JDBC Driver của PostgreSQL được bật cờ này khi cấu hình DataSource kết nối. Nó cải thiện hiệu năng 2-3 lần cho JDBC Batch.
2.  **Sử dụng Transaction phù hợp**: Phải wrap quá trình bulk insert trong một transaction. PostgreSQL không cần phải sync WAL xuống đĩa cho mỗi dòng.
3.  **Chia nhỏ chunk size**: Không ném 1 triệu record vào RAM cùng lúc (gây `OutOfMemoryError`). Chia nhỏ thành các batch (ví dụ: 5000 hoặc 10000 records mỗi batch) rồi mới `INSERT` hoặc `COPY`.
4.  **Tắt Index/Constraint tạm thời (Nếu load dữ liệu rất lớn)**: Nếu bulk load hàng gigabytes dữ liệu ban đầu, hãy thực hiện:
    *   Drop Index và Foreign Keys.
    *   Tăng `maintenance_work_mem`.
    *   Thực hiện lệnh `COPY`.
    *   Recreate lại Index và Foreign Keys.
5.  **Dùng Unlogged Tables (Tùy chọn)**: Nếu dữ liệu import là tạm thời (staging table), hãy sử dụng bảng `UNLOGGED` trong PostgreSQL để bỏ qua quá trình ghi WAL (Write-Ahead Log), tốc độ sẽ tăng đáng kể.
