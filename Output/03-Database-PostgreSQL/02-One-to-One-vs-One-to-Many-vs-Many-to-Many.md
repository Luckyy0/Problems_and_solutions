# 02. One-to-One vs One-to-Many vs Many-to-Many: Cạm Bẫy Trong Thiết Kế Ràng Buộc Dữ Liệu

## 1. Problem Context (Bối cảnh Vấn đề)
Khi thiết kế schema cơ sở dữ liệu quan hệ (PostgreSQL), lập trình viên thường dựa vào các ORM (như Hibernate/JPA hoặc Prisma) để tự động sinh bảng. Trong nhiều trường hợp, sự thiếu hiểu biết về bản chất của các loại quan hệ (One-to-One, One-to-Many, Many-to-Many) ở mức độ cơ sở dữ liệu dẫn đến việc bỏ sót các ràng buộc (constraints) quan trọng. Hậu quả là dữ liệu bị trùng lặp, các quan hệ 1-1 biến thành 1-N một cách âm thầm, và bảng trung gian (junction table) trong quan hệ N-N chứa các bản ghi thừa thãi không toàn vẹn. Vấn đề này thường bùng phát thành lỗi logic ứng dụng khi có đồng thời nhiều transaction cố gắng ghi dữ liệu (Race Condition).

## 2. Problematic Code/Config
Dưới đây là một thiết kế cơ sở dữ liệu bằng SQL (hoặc được sinh ra từ cấu hình ORM sai) cho ba loại quan hệ phổ biến nhưng chứa đầy lỗi tiềm ẩn:

```sql
-- Lỗi 1: Quan hệ 1-1 giữa User và UserProfile thiếu UNIQUE constraint
CREATE TABLE users (
    id SERIAL PRIMARY KEY,
    username VARCHAR(50) NOT NULL
);

CREATE TABLE user_profiles (
    id SERIAL PRIMARY KEY,
    user_id INT REFERENCES users(id), -- Bị thiếu UNIQUE, thực chất đây là 1-N
    bio TEXT
);

-- Lỗi 2: Quan hệ N-N giữa Student và Course thiếu Primary Key hoặc Unique Index cho cặp khóa ngoại
CREATE TABLE students (
    id SERIAL PRIMARY KEY,
    name VARCHAR(50) NOT NULL
);

CREATE TABLE courses (
    id SERIAL PRIMARY KEY,
    title VARCHAR(100) NOT NULL
);

CREATE TABLE student_courses (
    id SERIAL PRIMARY KEY, -- Khóa chính giả tạo (Surrogate Key) vô nghĩa
    student_id INT REFERENCES students(id),
    course_id INT REFERENCES courses(id)
    -- Lỗ hổng: Một học sinh có thể đăng ký cùng một khóa học nhiều lần
);
```

## 3. Root Cause Analysis
- **Quan hệ One-to-One bị suy biến**: Ở mức CSDL, quan hệ 1-1 thực chất là quan hệ 1-N nhưng được giới hạn bởi ràng buộc `UNIQUE` trên khóa ngoại (`FOREIGN KEY`). Khi thiếu `UNIQUE`, hệ quản trị CSDL cho phép chèn nhiều bản ghi `user_profiles` trỏ đến cùng một `user_id`. Nếu có hai request đồng thời tạo profile cho cùng một user, hiện tượng Race Condition sẽ xảy ra, tạo ra dữ liệu rác. Khi ứng dụng truy vấn profile, hệ thống có thể trả về lỗi `NonUniqueResultException` (trong Hibernate) hoặc lấy sai dữ liệu.
- **Quan hệ Many-to-Many thiếu tính toàn vẹn**: Bảng trung gian (`student_courses`) sử dụng khóa chính giả tạo (`id SERIAL`) thay vì khóa chính tổ hợp (`COMPOSITE PRIMARY KEY`) từ hai khóa ngoại. Điều này cho phép lưu trữ nhiều bản ghi giống hệt nhau về mặt logic (cùng `student_id` và `course_id`), làm sai lệch dữ liệu thống kê và gây lỗi khi xóa hoặc cập nhật.

## 4. Proposed Solutions
1. **Thêm Ràng buộc UNIQUE cho Khóa Ngoại (One-to-One)**: Ép buộc quan hệ 1-1 bằng cách đảm bảo cột khóa ngoại chỉ chứa các giá trị duy nhất.
2. **Sử dụng Khóa Chính Tổ Hợp cho Bảng Trung Gian (Many-to-Many)**: Khóa chính của bảng trung gian phải là sự kết hợp của hai khóa ngoại tham chiếu đến hai bảng gốc, loại bỏ hoàn toàn khả năng trùng lặp.
3. **Áp dụng Constraint Kiểm Tra (CHECK constraints)**: Đối với các quan hệ phức tạp, có thể dùng trigger hoặc check để đảm bảo tính đúng đắn.
4. **Sử dụng Khóa Chính Chia Sẻ (Shared Primary Key)**: Trong quan hệ 1-1, bảng con có thể sử dụng chính khóa ngoại làm khóa chính của nó.

## 5. Solution Implementation
Đoạn mã sau sửa chữa các khiếm khuyết trong thiết kế trên bằng các best practices của PostgreSQL:

```sql
-- Giải pháp cho One-to-One: Sử dụng UNIQUE constraint hoặc Shared Primary Key
CREATE TABLE users (
    id SERIAL PRIMARY KEY,
    username VARCHAR(50) NOT NULL UNIQUE
);

CREATE TABLE user_profiles (
    user_id INT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE, -- Shared PK và FK
    bio TEXT
    -- Đảm bảo tuyệt đối 1 user chỉ có tối đa 1 profile
);

-- Giải pháp cho Many-to-Many: Composite Primary Key
CREATE TABLE students (
    id SERIAL PRIMARY KEY,
    name VARCHAR(50) NOT NULL
);

CREATE TABLE courses (
    id SERIAL PRIMARY KEY,
    title VARCHAR(100) NOT NULL
);

CREATE TABLE student_courses (
    student_id INT REFERENCES students(id) ON DELETE CASCADE,
    course_id INT REFERENCES courses(id) ON DELETE CASCADE,
    enrollment_date TIMESTAMP DEFAULT NOW(),
    PRIMARY KEY (student_id, course_id) -- Khóa chính tổ hợp chống trùng lặp dữ liệu
);
```

## 6. Trade-offs (Ưu/Nhược điểm)

| Giải pháp | Ưu điểm (Pros) | Nhược điểm (Cons) | Trường hợp sử dụng |
| --- | --- | --- | --- |
| **Shared Primary Key (1-1)** | Tối ưu dung lượng (không tốn thêm index cho surrogate key). Đảm bảo toàn vẹn dữ liệu ở cấp DB. | Khó thay đổi cấu trúc bảng sau này nếu muốn chuyển thành 1-N. | Dữ liệu gắn kết chặt chẽ (User - Profile, Order - Payment). |
| **UNIQUE Foreign Key (1-1)** | Linh hoạt hơn, dễ dàng nâng cấp lên 1-N bằng cách drop constraint. | Tốn thêm dung lượng cho khóa chính (id) và một index (UNIQUE). | Quan hệ có thể thay đổi trong tương lai. |
| **Composite PK (N-N)** | Chống duplicate 100% ở cấp DB. Tự động sinh một B-Tree index tốt cho truy vấn. | Cập nhật khó khăn nếu cần sửa đổi cặp khóa (hiếm khi xảy ra). Không có một ID đơn lẻ dễ gọi từ API. | Các bảng junction đơn giản (như bảng mapping User-Role, Student-Course). |
| **Surrogate PK + UNIQUE Index (N-N)** | Dễ dàng quản lý qua ORM và gọi qua API bằng 1 ID đơn lẻ. | Tốn dung lượng lữu trữ dư thừa (cột id riêng, index cho id, index cho unique constraint). | Bảng junction chứa logic nghiệp vụ phức tạp (ví dụ: `order_items` với quantity riêng biệt). |

## 7. Best Practices (Thực hành chuẩn)
- **Đừng phó mặc cho ORM**: Luôn kiểm tra các file migration SQL được sinh ra bởi Hibernate, Prisma hoặc Entity Framework để đảm bảo các `UNIQUE constraint` và `FOREIGN KEY` được tạo chính xác.
- **Sử dụng Composite PK cho bảng Many-to-Many mặc định**: Nếu bảng trung gian không có vòng đời độc lập hoặc không được truy xuất trực tiếp qua một API REST độc lập (ví dụ `/student-courses/{id}`), hãy sử dụng khóa chính tổ hợp.
- **Cascading Deletes**: Khi định nghĩa khóa ngoại, hãy cân nhắc cẩn thận việc sử dụng `ON DELETE CASCADE`. Đối với bảng trung gian N-N, `CASCADE` thường là lựa chọn bắt buộc để dọn dẹp dữ liệu rác, trong khi đối với bảng dữ liệu gốc, điều này cần được cân nhắc kỹ lưỡng để tránh mất mát dữ liệu dây chuyền.
- **Lập chỉ mục thông minh**: Khóa chính tổ hợp `PRIMARY KEY (student_id, course_id)` tự động hỗ trợ tối ưu việc tìm kiếm theo `student_id`. Tuy nhiên, nếu bạn thường xuyên truy vấn ngược (ví dụ tìm tất cả học sinh của một khóa học), bạn cần chủ động tạo thêm chỉ mục độc lập cho `course_id`.
