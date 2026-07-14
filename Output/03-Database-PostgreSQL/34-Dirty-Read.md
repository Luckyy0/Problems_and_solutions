# 34 Dirty Read

## 1. Problem Context (Bối cảnh Vấn đề)
Trong các hệ quản trị cơ sở dữ liệu (DBMS), Dirty Read (Đọc bẩn) xảy ra khi một transaction (giao dịch) đọc được những dữ liệu chưa được commit (xác nhận) từ một transaction khác.
Điều này thường xảy ra khi các nhà phát triển cố gắng tối ưu hóa hiệu suất đọc bằng cách hạ mức cô lập (Isolation Level) xuống `READ UNCOMMITTED` nhằm tránh bị block (chặn) bởi các lock (khóa) của transaction ghi (như `WITH (NOLOCK)` trong SQL Server). Khi chuyển sang PostgreSQL, nhiều kỹ sư mang theo tư duy này, hy vọng sử dụng `READ UNCOMMITTED` để đọc dữ liệu báo cáo mà không khóa các bảng đang được cập nhật.

Tuy nhiên, họ không lường trước được rằng:
- Dữ liệu chưa commit có thể bị rollback (hoàn tác) bất cứ lúc nào, dẫn đến việc báo cáo tính toán trên dữ liệu "ma" (không bao giờ tồn tại chính thức).
- PostgreSQL xử lý đồng thời (concurrency) thông qua Multi-Version Concurrency Control (MVCC) thay vì lock-based truyền thống.

## 2. Problematic Code/Config
Kỹ sư cố gắng cấu hình mức cô lập thấp nhất trong ứng dụng Spring Boot / PostgreSQL để tối ưu hóa việc đọc dữ liệu mà không bị chặn:

```java
// Spring Boot Service layer
@Service
public class ReportService {

    // Kỹ sư cố ý dùng READ_UNCOMMITTED để tránh table lock khi đang có batch update
    @Transactional(isolation = Isolation.READ_UNCOMMITTED)
    public RevenueReport generateRevenueReport() {
        // Đọc dữ liệu từ bảng orders
        return reportRepository.calculateTotalRevenue();
    }
}
```

```sql
-- Dưới database, cấu hình được set thành:
SET TRANSACTION ISOLATION LEVEL READ UNCOMMITTED;
```

Trong thực tế, ở một hệ thống khác (như MySQL/SQL Server), nếu Transaction A cập nhật một Order nhưng chưa commit, Transaction B (Report) sẽ đọc được giá trị đó. Nếu Transaction A bị lỗi và rollback, báo cáo doanh thu sẽ bị sai lệch nghiêm trọng. Nhưng ở PostgreSQL, hành vi lại hoàn toàn khác, gây bối rối cho kỹ sư khi họ test ứng dụng.

## 3. Root Cause Analysis
Có hai nguyên nhân gốc rễ liên quan đến vấn đề Dirty Read và cách PostgreSQL xử lý nó:

1.  **Bản chất của Dirty Read (Hiện tượng P1 theo chuẩn ANSI SQL)**:
    Khi Transaction A sửa đổi một row, nhưng chưa `COMMIT`. Transaction B đọc row đó và lấy được giá trị mới. Sau đó Transaction A thực hiện `ROLLBACK`. Kết quả là Transaction B đã thao tác trên một dữ liệu rác không tồn tại trong lịch sử chính thức của database. Điều này phá vỡ tính nhất quán (Consistency) của hệ thống.
2.  **Đặc tả MVCC của PostgreSQL**:
    Trong PostgreSQL, **không thể xảy ra Dirty Read**. Dù cấu hình `READ UNCOMMITTED` được phép khai báo theo chuẩn SQL, PostgreSQL tự động ánh xạ mức này lên `READ COMMITTED`. Cơ chế MVCC (Multi-Version Concurrency Control) hoạt động bằng cách mỗi transaction chỉ nhìn thấy các phiên bản row (tuples) đã được commit trước khi transaction đó (hoặc câu lệnh đó) bắt đầu. Việc đọc (Read) không bao giờ block việc ghi (Write) và việc ghi không bao giờ block việc đọc. Do đó, nỗ lực sử dụng `READ UNCOMMITTED` để tránh lock là hoàn toàn vô nghĩa và thể hiện sự hiểu sai về kiến trúc PostgreSQL.

## 4. Proposed Solutions
1.  **Sử dụng `READ COMMITTED` mặc định và tận dụng MVCC**: Xóa bỏ mọi cấu hình `READ UNCOMMITTED` ở tầng ứng dụng, để PostgreSQL sử dụng `READ COMMITTED` (mức mặc định). MVCC đã đảm bảo readers không block writers.
2.  **Kiểm soát luồng nghiệp vụ thay vì hạ mức cô lập**: Nếu ứng dụng cần đọc dữ liệu mới nhất (thậm chí đang xử lý), hãy thiết kế một trạng thái (status) cho record (ví dụ: `PENDING`, `PROCESSING`) thay vì cố gắng đọc dữ liệu uncommitted.
3.  **Tách biệt Read/Write Workload (CQRS/Read Replica)**: Sử dụng Streaming Replication để đẩy tải tính toán báo cáo sang một Read Replica server, tránh ảnh hưởng đến Master database.

## 5. Solution Implementation
Sửa lại cấu hình ở tầng ứng dụng (Spring Boot) và sử dụng cơ chế thiết kế trạng thái cho dữ liệu thay vì hack isolation level.

```java
// Spring Boot Service layer sửa đổi
@Service
public class ReportService {

    // Bỏ READ_UNCOMMITTED, sử dụng mặc định (READ_COMMITTED)
    @Transactional(readOnly = true)
    public RevenueReport generateRevenueReport() {
        // Chỉ tính toán doanh thu trên các order đã thực sự thành công
        // Thay vì cố đọc data uncommitted, ta dựa vào business status
        return reportRepository.calculateTotalRevenueByStatus("COMPLETED");
    }
}
```

Nếu vẫn cần tính toán "dự kiến", hãy sửa đổi query thay vì ép transaction level:
```sql
-- Dùng Read Committed (mặc định)
BEGIN;

-- Tính tổng doanh thu đã commit và thành công
SELECT sum(amount) FROM orders WHERE status = 'COMPLETED';

-- Nếu cần tính cả dữ liệu đang xử lý (dự kiến), hãy dùng status thay vì uncommitted
SELECT sum(amount) FROM orders WHERE status IN ('COMPLETED', 'PROCESSING');

COMMIT;
```

## 6. Trade-offs (Ưu/Nhược điểm)

| Giải pháp | Ưu điểm (Pros) | Nhược điểm (Cons) |
| :--- | :--- | :--- |
| **Dựa vào MVCC (`READ COMMITTED`)** | Đảm bảo tính nhất quán (Consistency). Tránh việc báo cáo bị sai lệch do rollback. | Không thể xem trước các thay đổi đang trong transaction chưa commit. |
| **Thêm cột Status (Business Logic)** | Kiểm soát vòng đời dữ liệu rõ ràng. Đọc được dữ liệu "dự kiến" một cách an toàn. | Phải thay đổi schema và logic cập nhật trạng thái ở tầng Application. |
| **Read Replica database** | Cô lập hoàn toàn tải Read và Write. Báo cáo nặng không ảnh hưởng đến OLTP. | Phải chịu độ trễ nhất định (Replication Lag), eventual consistency. |

## 7. Best Practices (Thực hành chuẩn)
- **Không bao giờ sử dụng `READ UNCOMMITTED`**: Dù ở bất kỳ DBMS nào (MySQL, SQL Server), việc đánh đổi tính đúng đắn của dữ liệu để lấy tốc độ bằng cách cho phép Dirty Read là một anti-pattern đối với các hệ thống tài chính, thanh toán, hoặc e-commerce. Ở PostgreSQL, điều này càng vô nghĩa do đặc thù MVCC.
- **Tận dụng đặc quyền MVCC**: Luôn nhớ nguyên lý cốt lõi của PostgreSQL: "Readers don't block writers, and writers don't block readers". Bạn không cần phải giảm isolation level để tối ưu hóa lock contention cho các truy vấn Read-only.
- **Dùng `readOnly = true` ở tầng Application**: Đánh dấu `@Transactional(readOnly = true)` trong Spring Boot/Hibernate. Điều này giúp ORM tối ưu hóa flush mode và định tuyến kết nối (routing) đến Read Replica nếu có cấu hình đa database.
