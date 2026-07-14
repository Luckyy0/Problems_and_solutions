# 10. Designing Multi-Tenant Database

## 1. Problem Context (Bối cảnh Vấn đề)
Khi xây dựng một ứng dụng phần mềm dịch vụ (SaaS) phục vụ nhiều khách hàng (tenants) trên cùng một cơ sở dữ liệu PostgreSQL, thách thức lớn nhất là đảm bảo sự cách ly dữ liệu (data isolation) và duy trì hiệu suất ổn định. Trong giai đoạn đầu, các kỹ sư thường chọn kiến trúc "Shared Database - Shared Schema", trong đó tất cả dữ liệu của các tenant được lưu chung trong một bảng, phân biệt bởi cột `tenant_id`. 
Khi hệ thống mở rộng và số lượng tenant tăng lên, hai vấn đề nghiêm trọng xuất hiện:
- **Data Leakage (Rò rỉ dữ liệu)**: Lập trình viên quên thêm điều kiện `WHERE tenant_id = ?` trong một số câu truy vấn (query), dẫn đến việc khách hàng này có thể nhìn thấy hoặc sửa đổi dữ liệu của khách hàng khác.
- **Noisy Neighbor (Hàng xóm ồn ào)**: Một tenant có lượng dữ liệu khổng lồ hoặc thực hiện các truy vấn phức tạp sẽ gây khóa (lock) hoặc làm chậm toàn bộ hệ thống của tất cả các tenant khác do chia sẻ chung tài nguyên phần cứng (CPU, Memory, I/O).

## 2. Problematic Code/Config
Đoạn mã truy vấn (thường ở tầng Application như Java/Spring Boot) không đảm bảo sự cách ly dữ liệu một cách bắt buộc, phụ thuộc hoàn toàn vào sự cẩn thận của lập trình viên.

```java
// Lỗi tiềm ẩn: Quên thêm điều kiện tenant_id
@Query("SELECT o FROM Order o WHERE o.status = 'PENDING'")
List<Order> findPendingOrders(); 
```

Bảng `orders` được tạo để lưu chung dữ liệu của tất cả các tenant mà không có cơ chế rào cản nào ở tầng cơ sở dữ liệu:
```sql
CREATE TABLE orders (
    id UUID PRIMARY KEY,
    tenant_id UUID NOT NULL,
    customer_name VARCHAR(255),
    total_amount DECIMAL(10, 2),
    status VARCHAR(50)
);
CREATE INDEX idx_orders_tenant ON orders(tenant_id);
```

## 3. Root Cause Analysis
- **App-level Data Isolation (Cách ly ở tầng ứng dụng)**: Việc kiểm soát quyền truy cập dữ liệu được ủy thác hoàn toàn cho tầng logic ứng dụng thay vì tầng cơ sở dữ liệu. Không có cơ chế vật lý (physical) hay mức cơ sở dữ liệu (database-level) nào ngăn chặn việc truy xuất chéo dữ liệu giữa các tenant khi ứng dụng bị lỗi logic.
- **Shared Resources & Index Bloat**: Toàn bộ dữ liệu nằm trên một tập hợp các bảng duy nhất. Các bảng này phát triển với kích thước khổng lồ, khiến các cấu trúc chỉ mục (B-Tree index) trở nên sâu và kém hiệu quả. Các thao tác quét toàn bảng (Full Table Scan) hoặc quy trình dọn dẹp cơ sở dữ liệu (Vacuum) tiêu tốn lượng tài nguyên khổng lồ, ảnh hưởng đến thời gian phản hồi chung.
- **Bỏ qua RLS (Row-Level Security)**: Mặc dù PostgreSQL cung cấp các cơ chế bảo mật tinh tế ở cấp độ dòng dữ liệu (Row-Level Security), các hệ thống thường bỏ qua tính năng này, khiến kiến trúc trở nên mong manh trước những sai sót của con người (human error).

## 4. Proposed Solutions
1. **Shared Database, Shared Schema with Row-Level Security (RLS)**: Vẫn dùng chung bảng và schema, nhưng bật tính năng RLS của PostgreSQL. Trách nhiệm lọc dữ liệu được chuyển từ tầng ứng dụng sang tầng cơ sở dữ liệu.
2. **Shared Database, Separate Schemas (Cách ly qua Schema)**: Mỗi tenant sẽ sở hữu một schema riêng biệt trong cùng một database (ví dụ: schema `tenant_a`, `tenant_b`). Logic ứng dụng sẽ tự động điều hướng kết nối đến schema tương ứng.
3. **Separate Databases (Cách ly hoàn toàn)**: Mỗi tenant được cấp phát một cơ sở dữ liệu hoặc cụm server PostgreSQL độc lập. Đây là kiến trúc cung cấp mức độ bảo mật và hiệu năng cao nhất.

## 5. Solution Implementation
Giải pháp mang lại sự cân bằng hoàn hảo giữa chi phí, khả năng bảo trì và bảo mật cho phần lớn các hệ thống SaaS là áp dụng **Row-Level Security (RLS)** trên mô hình Shared Database - Shared Schema.

**Bước 1: Bật tính năng Row-Level Security trên bảng**
```sql
-- Bật RLS cho bảng orders
ALTER TABLE orders ENABLE ROW LEVEL SECURITY;

-- Bắt buộc RLS áp dụng ngay cả với các user là owner của bảng (Force RLS)
ALTER TABLE orders FORCE ROW LEVEL SECURITY;
```

**Bước 2: Tạo Policy để tự động lọc dữ liệu theo tenant**
Thay vì truyền tham số `tenant_id` qua từng truy vấn một cách thủ công, ta thiết lập một biến môi trường của phiên làm việc (session variable) và database sẽ tự động dựa vào biến này để đánh giá quyền truy cập dòng dữ liệu.
```sql
-- Chỉ cho phép truy cập các dòng có tenant_id khớp với cấu hình hiện tại ở session
CREATE POLICY tenant_isolation_policy ON orders
    USING (tenant_id = current_setting('app.current_tenant_id')::UUID);
```

**Bước 3: Thiết lập ngữ cảnh Tenant ở tầng Application (ví dụ Spring Boot)**
Tại tầng ứng dụng, trước khi thực hiện bất kỳ thao tác nào, ta thiết lập biến session cho PostgreSQL connection:

```java
import org.springframework.stereotype.Component;
import java.sql.Connection;
import java.sql.SQLException;

@Component
public class TenantConnectionInterceptor {
    
    // Gọi phương thức này trước khi bắt đầu một Transaction
    public void setTenantContext(Connection connection, String tenantId) throws SQLException {
        try (var statement = connection.createStatement()) {
            // Đặt biến session an toàn cho PostgreSQL
            statement.execute("SET app.current_tenant_id = '" + tenantId + "'");
        }
    }
    
    // Phải luôn reset context khi trả connection về Pool
    public void clearTenantContext(Connection connection) throws SQLException {
        try (var statement = connection.createStatement()) {
            statement.execute("RESET app.current_tenant_id");
        }
    }
}
```

Với cơ chế này, lệnh `SELECT * FROM orders;` từ ứng dụng sẽ bị PostgreSQL tự động viết lại thành `SELECT * FROM orders WHERE tenant_id = current_setting('app.current_tenant_id')`. Data leakage do lỗi quên `WHERE` đã bị triệt tiêu ở mức core database.

## 6. Trade-offs (Ưu/Nhược điểm)

| Kiến trúc | Ưu điểm (Pros) | Nhược điểm (Cons) |
|---|---|---|
| **Shared Schema + RLS** | Tiết kiệm tối đa chi phí vận hành. Quản lý schema đơn giản (chỉ cần chạy migration một lần). Giải quyết triệt để vấn đề rò rỉ dữ liệu (data leakage). | Gây ra một chút overhead về CPU khi PostgreSQL đánh giá RLS policy. Bảng dữ liệu vẫn phình to. Khó thực hiện backup hoặc restore dữ liệu cho một tenant đơn lẻ. |
| **Separate Schemas** | Cô lập dữ liệu vật lý tốt hơn RLS. Có thể dễ dàng backup và restore một schema (1 tenant) mà không ảnh hưởng tenant khác. | Database có giới hạn vật lý về số lượng schema; khi có hàng nghìn schema, quá trình quy hoạch bộ nhớ của PostgreSQL bị chậm. Chạy DDL migration rất khó khăn. |
| **Separate Databases** | Cách ly dữ liệu và tài nguyên tuyệt đối. Không có rủi ro "hàng xóm ồn ào". Dễ dàng cấp phát cụm server mạnh cho khách hàng cực lớn. | Chi phí phần cứng và hạ tầng tốn kém nhất. Cực kỳ khó khăn khi thực hiện các báo cáo hoặc phân tích dữ liệu tổng hợp (Cross-tenant queries). |

## 7. Best Practices (Thực hành chuẩn)
1. **Thiết kế Hybrid (Tiered Tenancy)**: Áp dụng chiến lược lai. Đối với các khách hàng gói cơ bản (Free/Standard tier), hãy gộp họ vào kiến trúc "Shared Schema + RLS" để tối ưu hóa chi phí. Đối với các khách hàng doanh nghiệp lớn (Enterprise/Premium) mang lại lợi nhuận cao, hãy cung cấp cho họ "Separate Database" riêng biệt để đảm bảo hiệu suất và bảo mật tốt nhất.
2. **Quản lý Connection Pooling chặt chẽ**: Khi sử dụng RLS kết hợp với HikariCP hoặc PgBouncer, luôn phải có cơ chế dọn dẹp (reset) các biến session state (như `app.current_tenant_id`) trước khi kết nối được tái sử dụng bởi một request khác. Nếu bỏ quên bước này, yêu cầu của một tenant có thể chạy trong ngữ cảnh của tenant trước đó.
3. **Tối ưu hóa bảng lớn bằng Partitioning**: Đối với thiết kế Shared Schema, sự phình to của bảng là tất yếu. Hãy kết hợp RLS với cơ chế `PARTITION BY LIST (tenant_id)`. Dữ liệu của các khách hàng lớn sẽ được lưu vào một partition vật lý riêng biệt, giúp thu nhỏ kích thước B-Tree index và tăng tốc độ dọn dẹp Vacuum.
