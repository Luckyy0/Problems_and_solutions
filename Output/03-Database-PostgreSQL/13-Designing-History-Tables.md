# Chapter 13: Designing History Tables (Thiết kế Bảng Lịch sử)

## 1. Problem Context (Bối cảnh Vấn đề)
Trong các hệ thống tài chính, y tế hoặc ERP (Enterprise Resource Planning), việc lưu trữ lịch sử thay đổi của dữ liệu (Audit Trail) là bắt buộc để tuân thủ pháp lý (compliance) và phục vụ điều tra (troubleshooting). Vấn đề thường xảy ra khi hệ thống phình to, bảng dữ liệu chính (main table) chứa hàng triệu bản ghi và các kỹ sư phần mềm thường kết hợp dữ liệu hiện tại và lịch sử trong cùng một bảng bằng cách thêm cột `version` hoặc `status`, dẫn đến hiện tượng phình to chỉ mục (index bloat) và làm chậm các truy vấn đọc/ghi. Đồng thời, việc ghi nhận lịch sử tại tầng ứng dụng (application level) thường bỏ sót các thao tác cập nhật trực tiếp vào cơ sở dữ liệu (Database).

## 2. Problematic Code/Config
Cách tiếp cận sai lầm phổ biến là ghi nhận lịch sử bằng cách thực hiện INSERT vào bảng lịch sử một cách thủ công tại tầng ứng dụng (Application Layer):

```java
@Service
public class EmployeeService {
    @Autowired
    private EmployeeRepository employeeRepo;
    
    @Autowired
    private EmployeeHistoryRepository historyRepo;

    @Transactional
    public void updateSalary(Long employeeId, BigDecimal newSalary) {
        Employee emp = employeeRepo.findById(employeeId)
            .orElseThrow(() -> new EntityNotFoundException());
            
        // Ghi lại lịch sử thủ công trước khi cập nhật
        EmployeeHistory history = new EmployeeHistory();
        history.setEmployeeId(emp.getId());
        history.setOldSalary(emp.getSalary());
        history.setNewSalary(newSalary);
        history.setUpdatedAt(LocalDateTime.now());
        historyRepo.save(history); // Dễ bị bỏ quên ở các function khác
        
        // Cập nhật lương
        emp.setSalary(newSalary);
        employeeRepo.save(emp);
    }
}
```

Một số hệ thống khác lại lưu tất cả lịch sử trên cùng một bảng, sử dụng cờ (flag) `is_active`:
```sql
CREATE TABLE employees (
    id BIGSERIAL PRIMARY KEY,
    name VARCHAR(100),
    salary DECIMAL,
    is_active BOOLEAN, -- Lưu cả bản ghi cũ với is_active = false
    valid_from TIMESTAMP,
    valid_to TIMESTAMP
);
```

## 3. Root Cause Analysis
- **Ứng dụng phụ thuộc quá nhiều vào Application Layer**: Nếu một quản trị viên (DBA) cập nhật dữ liệu trực tiếp bằng truy vấn SQL trên Console, hệ thống sẽ không ghi lại được bất kỳ lịch sử nào. Lịch sử bị mất tính toàn vẹn.
- **Index Bloat và Cache Pollution**: Khi lưu chung dữ liệu cũ và mới trên cùng một bảng (SCD Type 2), các câu truy vấn `SELECT * FROM employees WHERE is_active = true` sẽ phải quét qua một lượng lớn dữ liệu rác (từ các bản ghi lịch sử), làm giảm hiệu suất của B-Tree index và đẩy các dữ liệu hữu ích ra khỏi Shared Buffers (Cache Pollution).
- **Maintenance Overhead**: Khi cấu trúc bảng thay đổi (thêm, sửa, xóa cột), các kỹ sư phải đồng bộ lại cấu trúc của bảng lịch sử, dẫn đến nguy cơ sai sót cao và khó khăn trong quá trình migrate.

## 4. Proposed Solutions
1. **Application-level Auditing (e.g., Hibernate Envers)**: Tự động hóa ở tầng ORM. Tuy nhiên vẫn bỏ sót các truy vấn gốc (native query/direct DB updates).
2. **Shadow Tables with Database Triggers**: Tạo bảng lịch sử có cấu trúc tương đương và sử dụng PostgreSQL Trigger để sao chép dữ liệu. Đảm bảo 100% thay đổi đều được ghi nhận ở tầng CSDL.
3. **Generic JSONB Audit Table**: Sử dụng một bảng log tập trung bằng kiểu dữ liệu `JSONB` trong PostgreSQL để lưu trữ trạng thái cũ/mới (old/new state) của bất kỳ bảng nào, kết hợp với Trigger.
4. **Change Data Capture (CDC)**: Sử dụng các công cụ như Debezium (Kafka) để đọc Write-Ahead Log (WAL) và đẩy sự kiện thay đổi ra một hệ thống lưu trữ bên ngoài (ví dụ: Elasticsearch, Data Warehouse).

## 5. Solution Implementation
Giải pháp tối ưu và linh hoạt nhất cho PostgreSQL trong Enterprise là **Generic JSONB Audit Table with Trigger**. Bảng này có thể theo dõi mọi thay đổi (INSERT, UPDATE, DELETE) của nhiều bảng khác nhau mà không cần sửa cấu trúc khi bảng chính thêm cột.

**Bước 1: Tạo bảng Audit Log**
```sql
CREATE SCHEMA IF NOT EXISTS audit;

CREATE TABLE audit.history_logs (
    id BIGSERIAL PRIMARY KEY,
    table_name TEXT NOT NULL,
    record_id TEXT NOT NULL,
    action TEXT NOT NULL CHECK (action IN ('INSERT', 'UPDATE', 'DELETE')),
    old_data JSONB,
    new_data JSONB,
    changed_by TEXT,
    changed_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- Tạo Index để truy xuất lịch sử của một bản ghi cụ thể siêu tốc
CREATE INDEX idx_audit_history_table_record ON audit.history_logs (table_name, record_id);
```

**Bước 2: Viết một hàm Trigger chung (Generic Trigger Function)**
```sql
CREATE OR REPLACE FUNCTION audit.log_changes()
RETURNS TRIGGER AS $$
DECLARE
    v_old_data JSONB;
    v_new_data JSONB;
    v_record_id TEXT;
BEGIN
    IF (TG_OP = 'UPDATE') THEN
        v_old_data := to_jsonb(OLD);
        v_new_data := to_jsonb(NEW);
        
        -- Nếu không có sự thay đổi dữ liệu, bỏ qua (tối ưu hóa)
        IF v_old_data = v_new_data THEN
            RETURN NEW;
        END IF;

        EXECUTE format('SELECT ($1).%I', 'id') USING NEW INTO v_record_id;
        
        INSERT INTO audit.history_logs (table_name, record_id, action, old_data, new_data, changed_by)
        VALUES (TG_TABLE_NAME, v_record_id, 'UPDATE', v_old_data, v_new_data, current_user);
        RETURN NEW;

    ELSIF (TG_OP = 'DELETE') THEN
        v_old_data := to_jsonb(OLD);
        EXECUTE format('SELECT ($1).%I', 'id') USING OLD INTO v_record_id;
        
        INSERT INTO audit.history_logs (table_name, record_id, action, old_data, changed_by)
        VALUES (TG_TABLE_NAME, v_record_id, 'DELETE', v_old_data, current_user);
        RETURN OLD;

    ELSIF (TG_OP = 'INSERT') THEN
        v_new_data := to_jsonb(NEW);
        EXECUTE format('SELECT ($1).%I', 'id') USING NEW INTO v_record_id;
        
        INSERT INTO audit.history_logs (table_name, record_id, action, new_data, changed_by)
        VALUES (TG_TABLE_NAME, v_record_id, 'INSERT', v_new_data, current_user);
        RETURN NEW;
    END IF;
    
    RETURN NULL;
END;
$$ LANGUAGE plpgsql;
```

**Bước 3: Gắn Trigger vào các bảng cần theo dõi**
```sql
CREATE TABLE public.employees (
    id BIGSERIAL PRIMARY KEY,
    name VARCHAR(100),
    salary DECIMAL
);

CREATE TRIGGER trg_employees_audit
AFTER INSERT OR UPDATE OR DELETE ON public.employees
FOR EACH ROW EXECUTE FUNCTION audit.log_changes();
```

## 6. Trade-offs (Ưu/Nhược điểm)

| Giải pháp | Ưu điểm | Nhược điểm |
| :--- | :--- | :--- |
| **Application level (Envers)** | Dễ cấu hình, quản lý từ code, mapping object rõ ràng. | Không bắt được SQL chạy tay, tăng tải CPU cho server app. |
| **Shadow Tables (1-1)** | Dữ liệu chia cột cụ thể, dễ truy vấn SQL thuần. | Quản lý schema phức tạp, phình số lượng bảng lên gấp đôi. |
| **Generic JSONB Trigger** | Cực kỳ linh hoạt, quản lý bằng một bảng duy nhất, bắt 100% thay đổi ở CSDL. | Truy vấn JSONB chậm hơn cột thông thường, lưu trữ tốn dung lượng hơn do lưu cả keys của JSON. |
| **Debezium CDC (Kafka)** | Tách bạch hệ thống, không ảnh hưởng hiệu suất DB chính, tốt cho Event-Driven. | Cấu hình phức tạp, chi phí hạ tầng cao, độ trễ nhỏ (Eventual Consistency). |

## 7. Best Practices (Thực hành chuẩn)
- **Luôn cô lập dữ liệu lịch sử**: Thiết kế bảng history ở một Schema riêng biệt (ví dụ `audit`). Điều này giúp phân quyền dễ dàng và ngăn các ứng dụng chạm nhầm vào bảng lịch sử.
- **Table Partitioning**: Bảng lịch sử (History logs) sẽ phình to rất nhanh. Enterprise bắt buộc phải phân vùng (Partitioning) dữ liệu theo tháng hoặc tuần (`PARTITION BY RANGE (changed_at)`), cho phép xóa bỏ (Drop/Detach partition) hoặc lưu trữ dữ liệu cũ (Cold Storage) dễ dàng mà không gây ra chi phí khóa bảng (Locking).
- **Chỉ theo dõi những gì cần thiết**: Không gắn Trigger cho các bảng log hệ thống, bảng session hoặc bảng cache tạm thời.
- **Bảo mật bất biến (Immutability)**: Thu hồi hoàn toàn quyền `UPDATE` và `DELETE` trên bảng lịch sử để đảm bảo tính bất biến của Audit Trail, chống lại việc giả mạo dữ liệu.
