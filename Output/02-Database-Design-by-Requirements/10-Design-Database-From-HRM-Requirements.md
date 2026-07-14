# 10. Design Database From HRM Requirements (Thiết kế cơ sở dữ liệu từ các yêu cầu HRM)

## 1. Phân tích yêu cầu nghiệp vụ
Business requirement analysis: Human Resource Management (HRM) system needs to manage employee information, departments, attendance, payroll, and performance evaluations.
(Phân tích yêu cầu nghiệp vụ: Hệ thống Quản lý Nguồn nhân lực (HRM) cần quản lý thông tin nhân viên, phòng ban, chấm công, bảng lương và đánh giá hiệu suất.)
The system is typically read-heavy, as employees frequently view their information, while HR administrators write data occasionally.
(Hệ thống thường có tải nặng về đọc, vì nhân viên thường xuyên xem thông tin của họ, trong khi quản trị viên nhân sự thỉnh thoảng ghi dữ liệu.)

## 2. Xác định Entity và Relationship
Identifying Entity and Relationship: Core entities include Employee, Department, Attendance, Payroll, and Performance.
(Xác định Entity và Relationship: Các thực thể cốt lõi bao gồm Nhân viên, Phòng ban, Điểm danh, Bảng lương và Hiệu suất.)
Relationships: One Department has many Employees (1:N), an Employee belongs to one Department.
(Mối quan hệ: Một Phòng ban có nhiều Nhân viên (1:N), một Nhân viên thuộc về một Phòng ban.)
One Employee has many Attendance records (1:N).
(Một Nhân viên có nhiều bản ghi Chấm công (1:N).)
One Employee has many Payroll records (1:N).
(Một Nhân viên có nhiều bản ghi Bảng lương (1:N).)
One Employee has many Performance evaluations (1:N).
(Một Nhân viên có nhiều bản đánh giá Hiệu suất (1:N).)

## 3. Thiết kế ERD
ERD Design: We use mermaid code block for the Entity Relationship Diagram.
(Thiết kế ERD: Chúng tôi sử dụng khối mã mermaid cho Sơ đồ quan hệ thực thể.)

```mermaid
erDiagram
    DEPARTMENT ||--o{ EMPLOYEE : "has"
    EMPLOYEE ||--o{ ATTENDANCE : "logs"
    EMPLOYEE ||--o{ PAYROLL : "receives"
    EMPLOYEE ||--o{ PERFORMANCE : "evaluates"

    DEPARTMENT {
        int id PK
        string name
        string code
    }
    EMPLOYEE {
        int id PK
        int department_id FK
        string full_name
        string email
        string phone
        date hire_date
    }
    ATTENDANCE {
        int id PK
        int employee_id FK
        date work_date
        datetime check_in
        datetime check_out
    }
    PAYROLL {
        int id PK
        int employee_id FK
        decimal base_salary
        decimal bonus
        date payment_date
    }
    PERFORMANCE {
        int id PK
        int employee_id FK
        int score
        string feedback
        date review_date
    }
```

## 4. Chuẩn hóa (1NF → 3NF/BCNF)
Normalization: We normalize the data to the Third Normal Form (3NF) to eliminate data redundancy.
(Chuẩn hóa: Chúng tôi chuẩn hóa dữ liệu về Dạng chuẩn 3 (3NF) để loại bỏ sự dư thừa dữ liệu.)
Every non-prime attribute is non-transitively dependent on the primary key.
(Mỗi thuộc tính không chính không phụ thuộc bắc cầu vào khóa chính.)
For example, employee's department information is stored in the `Department` table instead of repeating it in the `Employee` table.
(Ví dụ, thông tin phòng ban của nhân viên được lưu trữ trong bảng `Department` thay vì lặp lại trong bảng `Employee`.)

## 5. Xác định khóa chính, khóa ngoại
Determining Primary Key and Foreign Key: We evaluate UUID vs BigInt vs Composite Key.
(Xác định Khóa chính và Khóa ngoại: Chúng tôi đánh giá UUID so với BigInt so với Khóa tổng hợp.)
We use `BigInt` (`BIGSERIAL` in PostgreSQL) with auto-increment for Primary Keys because it provides better read/write performance and lower index size compared to UUID.
(Chúng tôi sử dụng `BigInt` (`BIGSERIAL` trong PostgreSQL) với tính năng tự động tăng cho Khóa chính vì nó cung cấp hiệu suất đọc/ghi tốt hơn và kích thước chỉ mục nhỏ hơn so với UUID.)
Foreign keys are used to enforce referential integrity between tables.
(Khóa ngoại được sử dụng để thực thi tính toàn vẹn tham chiếu giữa các bảng.)

## 6. Thiết kế index
Index Design: We use B-Tree indexes for primary keys and foreign keys to speed up joins.
(Thiết kế Index: Chúng tôi sử dụng chỉ mục B-Tree cho khóa chính và khóa ngoại để tăng tốc độ kết nối.)
Partial Indexes can be applied for specific queries, such as fetching employees who are currently active.
(Chỉ mục một phần có thể được áp dụng cho các truy vấn cụ thể, chẳng hạn như lấy các nhân viên hiện đang hoạt động.)
We use a Hash index or B-Tree index on `email` since it requires exact match lookups.
(Chúng tôi sử dụng chỉ mục Hash hoặc B-Tree trên `email` vì nó yêu cầu tra cứu khớp chính xác.)

## 7. Thiết kế transaction
Transaction Design: We must strictly adhere to ACID properties for operations like Payroll processing.
(Thiết kế Transaction: Chúng tôi phải tuân thủ nghiêm ngặt các thuộc tính ACID cho các hoạt động như xử lý Bảng lương.)
Concurrency control using Row-Level Locking (`SELECT FOR UPDATE`) prevents Race Conditions when multiple HR admins update the same employee's salary concurrently.
(Kiểm soát đồng thời sử dụng Khóa cấp dòng (`SELECT FOR UPDATE`) ngăn chặn Tình trạng tương tranh khi nhiều quản trị viên nhân sự cập nhật lương của cùng một nhân viên cùng lúc.)

## 8. Thiết kế cache
Cache Design: We use Redis to cache frequently accessed but rarely changed data, such as Department lists or company-wide policies.
(Thiết kế Cache: Chúng tôi sử dụng Redis để lưu trữ bộ nhớ đệm cho dữ liệu được truy cập thường xuyên nhưng hiếm khi thay đổi, chẳng hạn như danh sách Phòng ban hoặc các chính sách toàn công ty.)
This reduces the database load significantly.
(Điều này làm giảm đáng kể tải cơ sở dữ liệu.)
We implement Cache Invalidation strategies when HR updates these records.
(Chúng tôi triển khai các chiến lược Vô hiệu hóa bộ nhớ đệm khi nhân sự cập nhật các bản ghi này.)

## 9. Thiết kế phân vùng / Sharding
Partitioning/Sharding Design: The `Attendance` table grows rapidly every day.
(Thiết kế Phân vùng/Sharding: Bảng `Attendance` phát triển nhanh chóng mỗi ngày.)
We implement Table Partitioning by range, specifically partitioning the `Attendance` table by `work_date` (e.g., monthly partitions).
(Chúng tôi triển khai Phân vùng Bảng theo phạm vi, cụ thể là phân vùng bảng `Attendance` theo `work_date` (ví dụ: phân vùng hàng tháng).)
This strategy handles massive data volumes efficiently.
(Chiến lược này xử lý hiệu quả khối lượng dữ liệu khổng lồ.)

## 10. Các lỗi thiết kế thường gặp
Common Design Mistakes: A frequent pitfall is storing calculated values like total working hours without a proper materialized view, leading to slow reporting queries.
(Các lỗi thiết kế thường gặp: Một cạm bẫy thường xuyên là lưu trữ các giá trị tính toán như tổng số giờ làm việc mà không có materialized view (khung nhìn cụ thể hóa) phù hợp, dẫn đến các truy vấn báo cáo chậm.)
Another mistake is ignoring indexes on foreign keys, which causes full table scans during cascade deletes or complex joins.
(Một lỗi khác là bỏ qua các chỉ mục trên các khóa ngoại, gây ra quá trình quét toàn bộ bảng trong quá trình xóa liên tiếp hoặc kết nối phức tạp.)

## 11. Trade-offs
Trade-offs: Comparing with NoSQL, a Relational Database (PostgreSQL) guarantees ACID properties essential for Payroll and HR records.
(Đánh đổi: So với NoSQL, Cơ sở dữ liệu quan hệ (PostgreSQL) đảm bảo các thuộc tính ACID cần thiết cho hồ sơ Bảng lương và Nhân sự.)
However, relational DBs might require more effort to scale horizontally compared to distributed NoSQL architectures.
(Tuy nhiên, cơ sở dữ liệu quan hệ có thể đòi hỏi nhiều nỗ lực hơn để mở rộng theo chiều ngang so với các kiến trúc NoSQL phân tán.)
Given the structured nature of HRM data, PostgreSQL is the superior choice.
(Với bản chất có cấu trúc của dữ liệu HRM, PostgreSQL là sự lựa chọn vượt trội.)

## 12. Triển khai PostgreSQL
PostgreSQL Implementation: Below are the SQL DDL scripts and real-world sample data.
(Triển khai PostgreSQL: Dưới đây là các kịch bản SQL DDL và dữ liệu mẫu thực tế.)

```sql
-- DDL Script
CREATE TABLE department (
    id BIGSERIAL PRIMARY KEY,
    name VARCHAR(255) NOT NULL,
    code VARCHAR(50) UNIQUE NOT NULL
);

CREATE TABLE employee (
    id BIGSERIAL PRIMARY KEY,
    department_id BIGINT REFERENCES department(id),
    full_name VARCHAR(255) NOT NULL,
    email VARCHAR(255) UNIQUE NOT NULL,
    phone VARCHAR(20),
    hire_date DATE NOT NULL
);

CREATE TABLE attendance (
    id BIGSERIAL PRIMARY KEY,
    employee_id BIGINT REFERENCES employee(id),
    work_date DATE NOT NULL,
    check_in TIMESTAMP,
    check_out TIMESTAMP
);

CREATE TABLE payroll (
    id BIGSERIAL PRIMARY KEY,
    employee_id BIGINT REFERENCES employee(id),
    base_salary DECIMAL(15, 2) NOT NULL,
    bonus DECIMAL(15, 2) DEFAULT 0,
    payment_date DATE NOT NULL
);

CREATE TABLE performance (
    id BIGSERIAL PRIMARY KEY,
    employee_id BIGINT REFERENCES employee(id),
    score INT CHECK (score >= 0 AND score <= 100),
    feedback TEXT,
    review_date DATE NOT NULL
);

-- Indexes
CREATE INDEX idx_employee_department_id ON employee(department_id);
CREATE INDEX idx_attendance_employee_id ON attendance(employee_id);

-- Sample Data
INSERT INTO department (name, code) VALUES ('Engineering', 'ENG');
INSERT INTO employee (department_id, full_name, email, phone, hire_date) 
VALUES (1, 'Nguyen Van A', 'a.nguyen@company.com', '0123456789', '2023-01-15');
```
