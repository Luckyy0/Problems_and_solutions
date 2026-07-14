# 22. Lựa chọn JOIN thay vì Subquery (Choosing JOIN vs Subquery)

## 1. Problem Context (Bối cảnh Vấn đề)
Trong quá trình phát triển ứng dụng, khi truy vấn các bảng có mối quan hệ với nhau (ví dụ: `orders` và `users`), các lập trình viên thường đứng trước hai lựa chọn phổ biến: sử dụng **JOIN** hoặc **Subquery** (truy vấn con). 
Vấn đề thường nảy sinh khi lập trình viên lạm dụng Subquery (đặc biệt là Correlated Subquery - truy vấn con tương quan) cho các nghiệp vụ lấy dữ liệu hàng loạt. Khi dữ liệu trong bảng tăng lên hàng triệu bản ghi, việc sử dụng Subquery không hợp lý sẽ dẫn đến tình trạng suy giảm hiệu năng nghiêm trọng, gây ra bottleneck (thắt cổ chai) cho hệ thống cơ sở dữ liệu.

## 2. Problematic Code/Config
Dưới đây là một ví dụ truy vấn danh sách người dùng và tổng số tiền họ đã chi tiêu bằng cách sử dụng **Correlated Subquery**:

```sql
-- Lấy danh sách user và tổng giá trị đơn hàng của từng user
SELECT 
    u.id, 
    u.username,
    (SELECT SUM(o.total_amount) 
     FROM orders o 
     WHERE o.user_id = u.id) AS total_spent
FROM users u
WHERE u.status = 'ACTIVE';
```

## 3. Root Cause Analysis
Phân tích nguyên nhân cốt lõi gây suy giảm hiệu năng khi sử dụng Correlated Subquery:
- **Thực thi lặp lại (Iterative Execution)**: Với Correlated Subquery, truy vấn con bên trong mệnh đề `SELECT` sẽ được thực thi **một lần cho mỗi dòng** kết quả trả về từ bảng `users`. Nếu bảng `users` có 100,000 bản ghi thỏa mãn điều kiện `status = 'ACTIVE'`, truy vấn con sẽ bị gọi 100,000 lần. Điều này dẫn đến chi phí CPU và I/O tăng theo cấp số nhân (độ phức tạp O(N*M)).
- **Giới hạn của Query Planner**: Optimizer (bộ tối ưu hóa truy vấn) của PostgreSQL thường gặp khó khăn trong việc tối ưu các Correlated Subquery. Nó không thể dễ dàng áp dụng các thuật toán tối ưu như Hash Join hay Merge Join mà buộc phải sử dụng Nested Loop Join lặp lại một cách kém hiệu quả.
- **Cache Invalidation**: Việc đọc đi đọc lại cùng một bảng trong các truy vấn con riêng lẻ làm giảm hiệu suất của buffer cache.

## 4. Proposed Solutions
Để giải quyết bài toán này, chúng ta có các giải pháp sau:
1. **Sử dụng Explicit JOIN kết hợp với GROUP BY**: Chuyển đổi Subquery thành phép `LEFT JOIN` (hoặc `INNER JOIN`) và thực hiện tính toán tập hợp (`SUM()`) trên toàn bộ tập dữ liệu, cho phép PostgreSQL sử dụng các thuật toán Hash Join hoặc Merge Join.
2. **Sử dụng CTE (Common Table Expressions)**: Tính toán tổng tiền trước ở một bảng tạm (CTE), sau đó `JOIN` với bảng `users`. Phù hợp khi truy vấn phức tạp hoặc cần tái sử dụng logic tính toán.
3. **Sử dụng LATERAL JOIN**: Áp dụng trong một số trường hợp cần giới hạn số dòng từ bảng liên kết (ví dụ: top 3 đơn hàng gần nhất) mà JOIN thông thường khó thực hiện, tối ưu hơn so với Correlated Subquery độc lập.

## 5. Solution Implementation
Giải pháp tối ưu và phổ biến nhất để thay thế Subquery trong trường hợp này là sử dụng **LEFT JOIN** kết hợp **GROUP BY**.

```sql
-- Solution 1: Explicit JOIN kết hợp GROUP BY
SELECT 
    u.id, 
    u.username,
    COALESCE(SUM(o.total_amount), 0) AS total_spent
FROM users u
LEFT JOIN orders o ON u.id = o.user_id
WHERE u.status = 'ACTIVE'
GROUP BY u.id, u.username;
```

**Giải pháp với CTE (cho các kịch bản phức tạp hơn):**

```sql
-- Solution 2: CTE kết hợp JOIN
WITH user_orders AS (
    SELECT user_id, SUM(total_amount) AS total_spent
    FROM orders
    GROUP BY user_id
)
SELECT 
    u.id, 
    u.username,
    COALESCE(uo.total_spent, 0) AS total_spent
FROM users u
LEFT JOIN user_orders uo ON u.id = uo.user_id
WHERE u.status = 'ACTIVE';
```

Với các cách tiếp cận này, PostgreSQL Optimizer có thể quét qua bảng `orders` một lần duy nhất, thực hiện Aggregate, sau đó Hash Join với bảng `users`, giảm thiểu số lần I/O disk.

## 6. Trade-offs (Ưu/Nhược điểm)

| Phương pháp | Ưu điểm | Nhược điểm |
| :--- | :--- | :--- |
| **Correlated Subquery** | Viết tự nhiên, dễ đọc với những người mới; Dễ hiểu logic 1-1. | Hiệu suất rất kém với tập dữ liệu lớn (O(N*M)); Không tận dụng được index tối ưu của PostgreSQL. |
| **Explicit JOIN + GROUP BY** | Hiệu suất tuyệt vời nhờ thực thi tập hợp (Set-based processing); Tối đa hóa khả năng của Query Planner (Hash Join). | Code dài hơn; Có thể tạo ra bản ghi trùng lặp (Cartesian product) nếu không chú ý quan hệ khóa ngoại và `GROUP BY` đúng. |
| **CTE (WITH clause)** | Code sạch, dễ bảo trì; Xử lý rõ ràng logic tính toán độc lập trước khi JOIN. | Chi phí khởi tạo bảng tạm trên bộ nhớ có thể lớn nếu CTE trả về quá nhiều dữ liệu; Hiệu suất có thể thấp hơn JOIN trực tiếp một chút. |
| **LATERAL JOIN** | Linh hoạt như Subquery nhưng mạnh mẽ như JOIN; Thích hợp cho bài toán lấy top-N cho mỗi nhóm. | Cú pháp phức tạp hơn; Chỉ hữu ích trong một vài ngữ cảnh cụ thể (không phải bài toán Aggregate thuần túy). |

## 7. Best Practices (Thực hành chuẩn)
1. **Tránh Correlated Subqueries**: Trong môi trường Enterprise, tuyệt đối tránh sử dụng Correlated Subquery trong mệnh đề `SELECT` hoặc `WHERE` nếu có thể chuyển đổi thành `JOIN` hoặc `EXISTS`.
2. **Tư duy theo tập hợp (Set-based) thay vì vòng lặp (Procedural/Iterative)**: SQL được sinh ra để làm việc với các tập dữ liệu lớn. Hãy sử dụng các phép `JOIN` và hàm cửa sổ (Window Functions) để tận dụng sức mạnh xử lý song song và thuật toán join của CSDL.
3. **Sử dụng `EXPLAIN ANALYZE`**: Luôn luôn kiểm tra execution plan. Nếu bạn thấy `Nested Loop` với chi phí (cost) cực kỳ lớn và thời gian thực thi dài do một subquery, hãy nghĩ ngay đến việc tái cấu trúc thành `JOIN`.
4. **Subquery không phải lúc nào cũng xấu**: Các Non-correlated Subquery (truy vấn con độc lập, chỉ thực thi 1 lần) vẫn rất hiệu quả. Ví dụ: `WHERE user_id IN (SELECT id FROM blocked_users)`.
5. **Index**: Đảm bảo các cột được dùng để `JOIN` (như `o.user_id`) đều được đánh index (B-Tree) đầy đủ để quá trình JOIN diễn ra nhanh chóng.
