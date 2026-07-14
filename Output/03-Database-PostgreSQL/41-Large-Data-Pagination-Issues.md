# Chapter 41: Large Data Pagination Issues in PostgreSQL

## 1. Problem Context (Bối cảnh Vấn đề)
Khi ứng dụng có một bảng dữ liệu lớn (hàng triệu hoặc hàng tỷ bản ghi) như `orders`, `transactions`, hay `logs`, tính năng phân trang (pagination) là bắt buộc trên giao diện người dùng hoặc API. Tuy nhiên, khi người dùng hoặc hệ thống quét sâu vào các trang dữ liệu cũ (deep pagination), truy vấn cơ sở dữ liệu trở nên cực kỳ chậm chạp, gây ra hiện tượng thắt nút cổ chai (bottleneck), tăng tải CPU/IO và có thể dẫn đến timeout cho toàn hệ thống.

## 2. Problematic Code/Config
Cách tiếp cận phổ biến nhưng sai lầm nhất để phân trang là sử dụng `LIMIT` kết hợp với `OFFSET`.

```sql
-- Truy vấn trang thứ 10,000 (mỗi trang 100 bản ghi)
SELECT id, user_id, amount, created_at 
FROM transactions 
ORDER BY created_at DESC 
LIMIT 100 OFFSET 1000000;
```

Khi kết hợp với việc lấy tổng số trang (Total Pages), hệ thống thường thực hiện thêm một lệnh đếm:

```sql
-- Đếm tổng số để tính toán số trang
SELECT COUNT(*) FROM transactions;
```

## 3. Root Cause Analysis
- **Cơ chế hoạt động của `OFFSET`**: Trong PostgreSQL, khi thực thi truy vấn chứa `OFFSET N LIMIT M`, engine cơ sở dữ liệu không thể bỏ qua (skip) `N` bản ghi đầu tiên một cách trực tiếp. Thay vào đó, nó phải quét (scan), duyệt và sắp xếp đủ `N + M` bản ghi theo mệnh đề `ORDER BY`, sau đó vứt bỏ `N` bản ghi đầu và chỉ trả về `M` bản ghi cuối cùng. Khi `N` (OFFSET) càng lớn, lượng dữ liệu phải nạp lên memory và xử lý càng khổng lồ, dẫn đến thời gian phản hồi tăng tuyến tính theo số lượng trang.
- **Chi phí của `COUNT(*)`**: Lệnh đếm tổng số bản ghi bắt buộc PostgreSQL phải quét toàn bộ bảng (Full Table Scan) hoặc toàn bộ index (Index Only Scan) để đảm bảo tính nhất quán của dữ liệu (do cơ chế MVCC, mỗi transaction có một snapshot dữ liệu khác nhau nên hệ thống không lưu một con số tổng chính xác cố định). Điều này cực kỳ tốn kém với những bảng có hàng trăm triệu dòng.
- **Thiếu tính xác định (Non-deterministic Ordering)**: Nếu cột `created_at` có nhiều giá trị trùng lặp và không có cột định danh duy nhất (như `id`) trong `ORDER BY`, kết quả trả về giữa các trang có thể bị thiếu sót hoặc trùng lặp dữ liệu.

## 4. Proposed Solutions
1. **Keyset Pagination (Cursor / Seek Pagination)**: Sử dụng bản ghi cuối cùng của trang trước làm mốc (cursor) để truy vấn trang tiếp theo, loại bỏ hoàn toàn `OFFSET`.
2. **Hạn chế độ sâu phân trang (Limit Max Pages)**: Ràng buộc người dùng chỉ có thể lùi tối đa một số trang nhất định (ví dụ: 100 trang). Nếu muốn tìm xa hơn, bắt buộc dùng bộ lọc cụ thể.
3. **Ước lượng tổng số dòng (Estimated Count)**: Tránh dùng `COUNT(*)` thực sự. Thay vào đó, lấy giá trị ước tính từ metadata của bảng (từ bảng `pg_class`).
4. **Offload sang Search Engine**: Đưa dữ liệu sang các hệ thống tối ưu cho tìm kiếm và phân trang lớn như Elasticsearch (dù ES cũng có giới hạn `index.max_result_window`, thường phải dùng `search_after`).

## 5. Solution Implementation
Dưới đây là cách triển khai triệt để lỗi phân trang bằng **Keyset Pagination** cùng với index tối ưu hóa.

**Bước 1: Tạo Index đa cột (Composite Index)**
Phải đảm bảo index khớp chính xác với mệnh đề `ORDER BY`. Chú ý sắp xếp cả cột unique (`id`) để kết quả mang tính xác định (deterministic).

```sql
CREATE INDEX idx_transactions_created_id 
ON transactions(created_at DESC, id DESC);
```

**Bước 2: Thay đổi truy vấn SQL sang Keyset Pagination**
Thay vì dùng `OFFSET`, chúng ta truyền vào giá trị `created_at` và `id` của bản ghi cuối cùng từ trang hiện tại.

```sql
-- Lấy 100 bản ghi tiếp theo, biết rằng bản ghi cuối của trang trước có:
-- created_at = '2023-10-15 10:30:00' và id = 9876543
SELECT id, user_id, amount, created_at 
FROM transactions 
WHERE (created_at, id) < ('2023-10-15 10:30:00', 9876543)
ORDER BY created_at DESC, id DESC 
LIMIT 100;
```
*Truy vấn này sử dụng index quét đúng điểm bắt đầu và chỉ lấy đúng 100 dòng, thời gian thực thi là hằng số `O(1)` bất kể trang số mấy.*

**Bước 3: Tối ưu Total Count (Nếu vẫn cần hiển thị)**
Nếu nghiệp vụ không bắt buộc con số tuyệt đối chính xác, hãy dùng hàm ước lượng từ PostgreSQL:

```sql
-- Lấy số lượng ước tính siêu nhanh (phản hồi trong < 1ms)
SELECT reltuples::bigint AS estimated_count
FROM pg_class
WHERE relname = 'transactions';
```

## 6. Trade-offs (Ưu/Nhược điểm)

| Giải pháp | Ưu điểm (Pros) | Nhược điểm (Cons) |
| :--- | :--- | :--- |
| **OFFSET / LIMIT** | Dễ code, cho phép nhảy thẳng đến một trang ngẫu nhiên (Jump to page X). | Hiệu năng tệ với trang sâu, tốn CPU/Disk I/O, thời gian thực thi tăng tuyến tính. |
| **Keyset Pagination** | Hiệu năng ổn định `O(1)` với mọi độ sâu, tránh lỗi trùng lặp dữ liệu do MVCC. | Khó code hơn, không hỗ trợ nhảy đến trang bất kỳ (phải đi từng trang Tới/Lùi). |
| **Estimated Count** | Nhanh tức thì, không gây áp lực lên database. | Số liệu không chính xác 100%, không phù hợp cho bảng lương/kế toán. |
| **Elasticsearch** | Phân trang mượt mà kèm lọc động phức tạp (Faceted Search). | Tăng độ phức tạp kiến trúc (Data Sync, Eventual Consistency). |

## 7. Best Practices (Thực hành chuẩn)
- **Luôn sử dụng Keyset Pagination (Cursor Pagination)** cho các luồng duyệt dữ liệu dài vô tận (Infinite Scrolling), news feed hoặc quét batch dữ liệu trong background jobs.
- **Tuyệt đối không dùng `OFFSET` quá 10,000**. Mặc định cấu hình giới hạn phân trang ở API Gateway hoặc cấp Application.
- **Quy tắc Index cho Sorting**: Nếu có `ORDER BY col1, col2`, bắt buộc phải có Composite Index `(col1, col2)`.
- **Tránh hiển thị tổng số trang (Total Pages) cho dữ liệu lớn**. UX hiện đại như Google Search cũng chỉ hiển thị "Khoảng vài triệu kết quả" thay vì một số đếm tuyệt đối. 
- **Sort by Unique Column**: Luôn thêm một cột unique (như Primary Key) vào mệnh đề `ORDER BY` cuối cùng để loại bỏ sự không chắc chắn (non-deterministic behavior) khi có các hàng mang giá trị sort giống nhau.
