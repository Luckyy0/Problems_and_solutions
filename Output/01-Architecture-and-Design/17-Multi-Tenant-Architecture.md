# Chương 17: Multi-Tenant Architecture

## 1. Problem Context (Bối cảnh Vấn đề)
Kiến trúc Multi-Tenant (Đa khách hàng) là nền tảng của các hệ thống SaaS, cho phép một phiên bản ứng dụng phục vụ nhiều khách hàng (tenant) cùng lúc. Vấn đề lớn nhất thường gặp trong mô hình Shared Database - Shared Schema (chung cơ sở dữ liệu và chung schema) là rò rỉ dữ liệu (Data Leakage) giữa các tenant và bài toán Noisy Neighbor (hàng xóm ồn ào). Rò rỉ dữ liệu xảy ra khi lập trình viên quên thêm điều kiện lọc `tenant_id` vào các câu truy vấn SQL, khiến khách hàng A có thể nhìn thấy dữ liệu của khách hàng B.

## 2. Problematic Code/Config
Đoạn code dưới đây minh họa việc sử dụng Spring Data JPA để lấy danh sách đơn hàng của một người dùng, nhưng bỏ sót việc kiểm tra `tenant_id`.

```java
@Entity
@Table(name = "orders")
public class Order {
    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;
    
    @Column(name = "tenant_id", nullable = false)
    private String tenantId;
    
    @Column(name = "user_id", nullable = false)
    private Long userId;
    
    private BigDecimal amount;
    // Getters and Setters
}

@Repository
public interface OrderRepository extends JpaRepository<Order, Long> {
    // VẤN ĐỀ: Quên không kiểm tra tenant_id
    // Nếu một user_id bị trùng lặp giữa 2 tenant, hoặc hacker cố tình truyền user_id của tenant khác
    // Dữ liệu sẽ bị rò rỉ chéo.
    @Query("SELECT o FROM Order o WHERE o.userId = :userId")
    List<Order> findByUserId(@Param("userId") Long userId);
}
```

## 3. Root Cause Analysis
- **Thiếu cơ chế Isolation ở tầng CSDL (Lack of Database-Level Isolation)**: Mô hình Shared Schema hoàn toàn phụ thuộc vào Application Logic để phân tách dữ liệu. Cơ sở dữ liệu không hề biết các row thuộc về tenant nào ngoài một cột `tenant_id` thông thường.
- **Lỗi do con người (Human Error)**: Khi hệ thống phình to, việc bắt buộc lập trình viên phải nhớ nối thêm điều kiện `WHERE tenant_id = ?` ở mọi câu truy vấn `SELECT`, `UPDATE`, `DELETE` là không tưởng và tiềm ẩn rủi ro cực lớn.
- **Noisy Neighbor**: Cột `tenant_id` có thể không được đánh index hợp lý (ví dụ: Composite Index `(tenant_id, user_id)`), dẫn đến một truy vấn tồi của tenant A làm chậm toàn bộ hệ thống, ảnh hưởng đến tenant B.

## 4. Proposed Solutions
1. **Application-Level Filtering (Hibernate `@Filter` / `@TenantId`)**: Sử dụng cơ chế có sẵn của ORM framework để tự động chèn thêm `tenant_id` vào mọi câu truy vấn.
2. **Database-Level Isolation (PostgreSQL Row-Level Security - RLS)**: Thiết lập chính sách bảo mật ở tầng CSDL để tự động chặn các truy vấn không hợp lệ, không phụ thuộc vào Application Logic.
3. **Database per Tenant / Schema per Tenant**: Tách biệt hoàn toàn vật lý hoặc logic ở mức DB/Schema. Giải quyết triệt để Data Leakage và Noisy Neighbor nhưng tăng độ phức tạp vận hành (Operations Complexity).

## 5. Solution Implementation
Giải pháp tối ưu và an toàn nhất cho mô hình Shared Schema là kết hợp **PostgreSQL Row-Level Security (RLS)** với Application Context.

**Bước 1: Cấu hình PostgreSQL RLS**
```sql
-- Tạo bảng orders
CREATE TABLE orders (
    id BIGSERIAL PRIMARY KEY,
    tenant_id VARCHAR(50) NOT NULL,
    user_id BIGINT NOT NULL,
    amount DECIMAL(10, 2) NOT NULL
);

-- Bật tính năng RLS trên bảng
ALTER TABLE orders ENABLE ROW LEVEL SECURITY;

-- Tạo chính sách: Chỉ cho phép truy cập dữ liệu khi tenant_id khớp với biến session current_tenant
CREATE POLICY tenant_isolation_policy ON orders
    USING (tenant_id = current_setting('app.current_tenant'));

-- Chú ý: Cần cấp quyền ROLE phù hợp để RLS có tác dụng (không dùng superuser)
```

**Bước 2: Quản lý Tenant Context trong Spring Boot**
```java
public class TenantContext {
    private static final ThreadLocal<String> CURRENT_TENANT = new ThreadLocal<>();
    public static void setTenantId(String tenantId) { CURRENT_TENANT.set(tenantId); }
    public static String getTenantId() { return CURRENT_TENANT.get(); }
    public static void clear() { CURRENT_TENANT.remove(); }
}
```

**Bước 3: Cấu hình Hibernate Interceptor để gán biến session cho PostgreSQL**
```java
@Component
public class RlsConnectionProvider implements MultiTenantConnectionProvider {

    private final DataSource dataSource;

    public RlsConnectionProvider(DataSource dataSource) {
        this.dataSource = dataSource;
    }

    @Override
    public Connection getAnyConnection() throws SQLException {
        return dataSource.getConnection();
    }

    @Override
    public void releaseAnyConnection(Connection connection) throws SQLException {
        connection.close();
    }

    @Override
    public Connection getConnection(String tenantIdentifier) throws SQLException {
        Connection connection = dataSource.getConnection();
        // Thiết lập current_tenant cho PostgreSQL session
        try (Statement statement = connection.createStatement()) {
            statement.execute("SET app.current_tenant = '" + tenantIdentifier + "'");
        }
        return connection;
    }

    @Override
    public void releaseConnection(String tenantIdentifier, Connection connection) throws SQLException {
        // Reset lại giá trị session khi trả connection về pool
        try (Statement statement = connection.createStatement()) {
            statement.execute("RESET app.current_tenant");
        }
        connection.close();
    }

    @Override
    public boolean supportsAggressiveRelease() { return false; }
    
    @Override
    public boolean isUnwrappableAs(Class unwrapType) { return false; }
    
    @Override
    public <T> T unwrap(Class<T> unwrapType) { return null; }
}
```

Bây giờ, câu truy vấn `SELECT o FROM Order o WHERE o.userId = :userId` của repository sẽ tự động bị PostgreSQL chặn lại nếu trả về các dòng không thuộc `app.current_tenant`.

## 6. Trade-offs (Ưu/Nhược điểm)

| Giải pháp | Ưu điểm (Pros) | Nhược điểm (Cons) |
| :--- | :--- | :--- |
| **Shared DB + Hibernate `@TenantId`** | Dễ triển khai, chi phí hạ tầng thấp nhất, dễ scale số lượng tenant. | Vẫn có rủi ro rò rỉ nếu query bằng Native SQL bỏ qua ORM. Vấn đề Noisy Neighbor nghiêm trọng. |
| **Shared DB + PostgreSQL RLS** | An toàn tuyệt đối khỏi rò rỉ dữ liệu (kể cả với Native SQL). Chi phí hạ tầng thấp. | Giảm hiệu năng nhẹ do overhead của RLS. Phải dùng PostgreSQL. Connection pooling phức tạp hơn. |
| **Schema per Tenant** | Cân bằng tốt giữa bảo mật và vận hành. Backup/Restore từng tenant dễ dàng. | Tốn tài nguyên quản lý Schema. Khó khăn khi chạy Migration (flyway/liquibase) cho hàng ngàn schema. |
| **Database per Tenant** | Cách ly dữ liệu và tài nguyên (Noisy Neighbor) tuyệt đối 100%. | Chi phí cực cao, giới hạn số lượng tenant vật lý. Khó lấy báo cáo tổng hợp (Cross-tenant Reporting). |

## 7. Best Practices (Thực hành chuẩn)
- **Mặc định sử dụng PostgreSQL RLS** nếu bạn chọn kiến trúc Shared Schema. Đừng bao giờ tin tưởng hoàn toàn vào Application Logic.
- **Sử dụng Composite Index**: Luôn đánh index theo cụm `(tenant_id, column_name)` thay vì chỉ đánh trên một cột đơn lẻ, để tối ưu tốc độ đọc và giảm ảnh hưởng chéo.
- **Tách riêng Tenant VIP**: Đối với các khách hàng lớn (Enterprise), sử dụng kiến trúc Hybrid: Các khách hàng nhỏ dùng chung Shared DB, khách hàng lớn (VIP) có hẳn một Database vật lý riêng (Dedicated DB). Cơ chế định tuyến tenant (Tenant Routing) ở API Gateway hoặc Application level sẽ quyết định trỏ vào DB nào.
