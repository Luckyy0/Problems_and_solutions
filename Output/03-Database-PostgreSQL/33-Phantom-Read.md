# 33. Phantom Read trong PostgreSQL

## 1. Problem Context (Bối cảnh Vấn đề)
Phantom Read (Đọc bóng ma) là hiện tượng xảy ra trong môi trường truy cập đồng thời (concurrency) khi một Transaction (Giao dịch) thực hiện truy vấn với một tập hợp các điều kiện (WHERE clause) hai lần, nhưng kết quả trả về ở lần thứ hai xuất hiện thêm hoặc mất đi các bản ghi so với lần đầu.
Vấn đề này thường phát sinh khi sử dụng mức độ cô lập (Isolation Level) mặc định là `READ COMMITTED`. Khi ứng dụng cần tính toán các số liệu tổng hợp (aggregate) hoặc thực hiện các quy trình kiểm tra điều kiện kinh doanh phức tạp nhiều bước trên một tập dữ liệu, sự chèn lấn của các Transaction thực hiện `INSERT` hoặc `DELETE` sẽ phá vỡ tính nhất quán của dữ liệu đọc được, gây ra các lỗi logic nghiệp vụ nghiêm trọng.

## 2. Problematic Code/Config
Dưới đây là một kịch bản sử dụng Spring Boot và Spring Data JPA, trong đó cấu hình mặc định cho phép Phantom Read xảy ra.

```java
@Service
public class ReportService {

    // Mặc định Isolation Level của PostgreSQL và Spring là READ COMMITTED
    @Transactional 
    public void generateFinancialReport(LocalDate date) {
        // Lần đọc thứ nhất: Lấy danh sách hóa đơn theo ngày
        List<Invoice> initialInvoices = invoiceRepository.findByDate(date);
        int totalAmount = initialInvoices.stream().mapToInt(Invoice::getAmount).sum();
        
        // ... (Thời gian xử lý logic phức tạp, trong lúc này Transaction khác thực hiện INSERT một hóa đơn mới và COMMIT) ...
        
        // Lần đọc thứ hai: Lấy lại danh sách để kiểm tra chéo
        List<Invoice> finalInvoices = invoiceRepository.findByDate(date);
        int recheckedTotal = finalInvoices.stream().mapToInt(Invoice::getAmount).sum();
        
        // Lỗi logic xảy ra vì totalAmount != recheckedTotal do xuất hiện bản ghi (phantom) mới
        if (totalAmount != recheckedTotal) {
            throw new IllegalStateException("Data inconsistency detected: Phantom Read!");
        }
    }
}
```

## 3. Root Cause Analysis
Trong chuẩn SQL ANSI, mức độ cô lập `READ COMMITTED` cho phép các Transaction chỉ đọc được những thay đổi đã được commit bởi các Transaction khác. Mức độ này giúp chống lại hiện tượng Dirty Read.
Tuy nhiên, `READ COMMITTED` không khóa các bản ghi mới có khả năng thỏa mãn điều kiện `WHERE` của truy vấn.
Khi Transaction B tiến hành `INSERT` một bản ghi mới và `COMMIT` thành công ngay giữa hai lần đọc của Transaction A, lần đọc thứ hai của Transaction A sẽ nhìn thấy một "bóng ma" (phantom) - một bản ghi hoàn toàn mới mà trước đó chưa hề tồn tại.
Trong cơ chế MVCC (Multi-Version Concurrency Control) của PostgreSQL, ở mức `READ COMMITTED`, mỗi câu lệnh (statement) riêng lẻ bên trong một Transaction đều sẽ tự động tạo ra một snapshot (ảnh chụp dữ liệu) mới nhất tại thời điểm câu lệnh đó thực thi. Do vậy, câu lệnh `SELECT` thứ hai sẽ nhận được một snapshot mới chứa các bản ghi vừa được commit từ các Transaction khác.

## 4. Proposed Solutions
- **Sử dụng Isolation Level là REPEATABLE READ**: Tại PostgreSQL, `REPEATABLE READ` được triển khai nghiêm ngặt hơn so với tiêu chuẩn ANSI SQL. Nó không chỉ chống lại Non-Repeatable Read mà còn loại bỏ hoàn toàn Phantom Read bằng cách giữ nguyên một snapshot cố định cho toàn bộ Transaction từ câu lệnh đầu tiên đến câu lệnh cuối cùng.
- **Sử dụng Isolation Level là SERIALIZABLE**: Mức độ an toàn tuyệt đối nhất, giả lập việc các giao dịch được thực hiện tuần tự với nhau. Tuy nhiên, hiệu năng bị giảm sút do cơ chế Predicate Locking.
- **Sử dụng Table Lock (Khóa bảng)**: Sử dụng các câu lệnh khóa bảng tường minh (`LOCK TABLE`) để chặn các hành vi ghi mới (INSERT/DELETE). Không được khuyến khích vì làm tắc nghẽn toàn bộ hệ thống.

## 5. Solution Implementation
Giải pháp thực tiễn nhất để khắc phục triệt để lỗi này là nâng cấp mức độ cô lập lên `REPEATABLE READ` trong quá trình khởi tạo Transaction của Spring Boot.

```java
@Service
public class ReportService {

    // Nâng cấp Isolation Level lên REPEATABLE READ để chặn Phantom Read
    @Transactional(isolation = Isolation.REPEATABLE_READ)
    public void generateFinancialReport(LocalDate date) {
        // Trong mức REPEATABLE READ, toàn bộ Transaction dùng chung một Snapshot cố định
        List<Invoice> initialInvoices = invoiceRepository.findByDate(date);
        int totalAmount = initialInvoices.stream().mapToInt(Invoice::getAmount).sum();
        
        // ... (Kể cả khi Transaction khác có INSERT và COMMIT bản ghi mới,
        // PostgreSQL MVCC vẫn không cho phép Transaction hiện tại nhìn thấy bản ghi đó) ...
        
        List<Invoice> finalInvoices = invoiceRepository.findByDate(date);
        int recheckedTotal = finalInvoices.stream().mapToInt(Invoice::getAmount).sum();
        
        // Lúc này totalAmount LUÔN BẰNG recheckedTotal, hiện tượng Phantom Read đã được giải quyết.
        System.out.println("Report generated successfully: " + totalAmount);
    }
}
```
*Lưu ý: Mặc dù giải quyết được Phantom Read, khi sử dụng `REPEATABLE READ` có thể phát sinh exception `SerializationFailureException` (Mã lỗi PSQL: 40001) nếu ứng dụng cố gắng thực hiện cập nhật đồng thời lên cùng một dòng dữ liệu. Ứng dụng phải tự triển khai cơ chế retry.*

## 6. Trade-offs (Ưu/Nhược điểm)

| Giải pháp | Ưu điểm | Nhược điểm |
| --- | --- | --- |
| **READ COMMITTED (Mặc định)** | Concurrency rất cao, không bao giờ bị lock dữ liệu vô lý, cung cấp hiệu năng tổng thể tốt nhất. | Phải chấp nhận rủi ro gặp Phantom Read và Non-Repeatable Read, dễ gây lỗi sai lệch số liệu thống kê. |
| **REPEATABLE READ** | Ngăn chặn triệt để Phantom Read, giữ được tính nhất quán toàn vẹn cho các truy vấn báo cáo và thống kê. | Đòi hỏi lập trình viên phải xây dựng cơ chế Retry khi gặp xung đột (Serialization Failure). Suy giảm hiệu năng nhẹ do quản lý snapshot. |
| **SERIALIZABLE** | Tuyệt đối an toàn trước tất cả các anomaly dữ liệu. | Hiệu năng thấp nhất, tần suất abort transaction cao, tốn kém chi phí xử lý retry từ phía client. |

## 7. Best Practices (Thực hành chuẩn)
- **Thiết lập mặc định khôn ngoan**: Đối với phần lớn các nghiệp vụ OLTP (90%), hãy tiếp tục sử dụng `READ COMMITTED` để tận dụng tối đa băng thông (throughput) hệ thống.
- **Dành riêng REPEATABLE READ cho Báo cáo**: Đối với các tác vụ yêu cầu tính tổng, tính trung bình hoặc truy vấn chéo nhiều bảng cần sự nhất quán toàn vẹn trong cùng một phiên chạy, hãy sử dụng `REPEATABLE READ`.
- **Cơ chế Retry bắt buộc**: Khi nâng cấp mức độ cô lập, phải xây dựng kèm theo cơ chế thử lại tự động (sử dụng `@Retryable` trong Spring) để xử lý mượt mà các exception `40001` mà không ném thẳng lỗi về phía người dùng (Client).
- **Thiết kế Idempotent**: Khi retry transaction, hãy đảm bảo rằng các hành động (nếu có gọi external API) có tính chất lũy đẳng (idempotent) để không sinh ra tác dụng phụ ngoài ý muốn.
