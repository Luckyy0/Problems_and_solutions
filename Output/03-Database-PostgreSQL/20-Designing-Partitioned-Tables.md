# Designing Partitioned Tables

## 1. Problem Context (Bối cảnh Vấn đề)
Trong các hệ thống Enterprise có dữ liệu tăng trưởng nhanh (như log, events, transactions), kích thước của một bảng có thể đạt đến hàng trăm triệu hoặc hàng tỷ dòng. Khi đó, các thao tác quản trị như vacuum, rebuild index, và quét tuần tự (sequential scans) sẽ tiêu tốn lượng lớn tài nguyên I/O và CPU. Việc xóa dữ liệu cũ (data retention/purging) bằng lệnh `DELETE` trở nên cực kỳ đắt đỏ, gây khóa bảng và làm phình to dữ liệu (table bloat) do dead tuples.

## 2. Problematic Code/Config
```sql
-- Bảng chứa tất cả lịch sử giao dịch mà không có phân vùng
CREATE TABLE payment_transactions (
    id BIGSERIAL PRIMARY KEY,
    user_id BIGINT NOT NULL,
    amount DECIMAL(15, 2) NOT NULL,
    status VARCHAR(20) NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT NOW()
);

-- Index khổng lồ trên bảng lớn
CREATE INDEX idx_payment_created_at ON payment_transactions(created_at);

-- Lệnh xóa dữ liệu cũ cực kỳ chậm và gây bloat
DELETE FROM payment_transactions WHERE created_at < NOW() - INTERVAL '1 year';
```

## 3. Root Cause Analysis
- **Kích thước Index phình to**: Khi bảng lớn lên, B-Tree index cho khóa chính và các khóa tìm kiếm không còn vừa trong bộ nhớ RAM (shared_buffers). Khi đó, các thao tác tìm kiếm phải thực hiện disk I/O, làm giảm hiệu suất truy vấn đáng kể (Cache eviction tăng cao).
- **Vacuum và Bloat**: Lệnh `DELETE` trong PostgreSQL không giải phóng không gian ngay lập tức mà chỉ đánh dấu các rows là dead (MVCC). Nếu autovacuum không chạy kịp, bảng sẽ bị phình to (bloat), làm chậm mọi thao tác đọc/ghi tiếp theo.
- **Thắt nút cổ chai (Bottleneck) khi ghi**: Ghi dữ liệu đồng thời vào một bảng đơn nguyên (monolithic table) gây ra khóa (lock contention) trên index và các trang dữ liệu (data pages).

## 4. Proposed Solutions
1. **Sử dụng Declarative Partitioning (Phân vùng khai báo)**: Chia nhỏ bảng mẹ thành các bảng con (partitions) theo thời gian (RANGE) hoặc danh sách giá trị (LIST) để giảm kích thước mỗi bảng.
2. **Sử dụng Hash Partitioning**: Trải đều dữ liệu (ví dụ: `user_id`) ra các phân vùng để cân bằng tải ghi/đọc, tránh khóa ở mức độ cao.
3. **Partition Pruning (Cắt tỉa phân vùng)**: Cho phép query planner tự động bỏ qua các phân vùng không chứa dữ liệu cần tìm, giảm lượng disk I/O.
4. **Data Retention bằng lệnh DROP TABLE**: Xóa dữ liệu cũ bằng cách drop các phân vùng lỗi thời thay vì dùng `DELETE`, ngay lập tức lấy lại không gian đĩa mà không sinh dead tuples.

## 5. Solution Implementation
```sql
-- 1. Tạo bảng mẹ (Partitioned Table) theo kiểu RANGE trên cột created_at
CREATE TABLE payment_transactions (
    id BIGINT NOT NULL,
    user_id BIGINT NOT NULL,
    amount DECIMAL(15, 2) NOT NULL,
    status VARCHAR(20) NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT NOW()
) PARTITION BY RANGE (created_at);

-- (Lưu ý: Không thể định nghĩa PRIMARY KEY trực tiếp trên bảng mẹ nếu khóa không bao gồm cột phân vùng. Nên thiết kế Composite Primary Key)
ALTER TABLE payment_transactions ADD CONSTRAINT payment_transactions_pkey PRIMARY KEY (id, created_at);

-- 2. Tạo các phân vùng (Partitions) theo từng tháng
CREATE TABLE payment_transactions_2024_01 PARTITION OF payment_transactions
    FOR VALUES FROM ('2024-01-01') TO ('2024-02-01');

CREATE TABLE payment_transactions_2024_02 PARTITION OF payment_transactions
    FOR VALUES FROM ('2024-02-01') TO ('2024-03-01');

-- 3. Tạo phân vùng mặc định (Default Partition) cho dữ liệu nằm ngoài các vùng đã định nghĩa
CREATE TABLE payment_transactions_default PARTITION OF payment_transactions DEFAULT;

-- 4. Bật tính năng Partition Pruning (đảm bảo nó đang được bật)
-- postgresql.conf: enable_partition_pruning = on

-- 5. Xóa dữ liệu cũ tức thì (thay vì chạy DELETE)
DROP TABLE payment_transactions_2023_01;
```

## 6. Trade-offs (Ưu/Nhược điểm)

| Giải pháp | Ưu điểm | Nhược điểm |
|---|---|---|
| **Declarative Partitioning (RANGE/LIST)** | Cắt giảm đáng kể I/O nhờ tính năng Partition Pruning. Thu hồi không gian đĩa lập tức (DROP partition). Autovacuum hoạt động nhanh chóng trên các bảng nhỏ. | Tăng chi phí quản lý (phải tạo partition mới liên tục). Không hỗ trợ Foreign Key trỏ trực tiếp đến bảng khác mà không cần cấu hình phức tạp. Primary/Unique key phải chứa khóa phân vùng. |
| **Không dùng Partitioning (Bảng đơn nguyên)** | Dễ thiết lập, quản lý. Hỗ trợ mọi loại ràng buộc (Constraints, Foreign Keys) một cách dễ dàng. | Chậm nghiêm trọng khi vượt quá RAM. Xóa dữ liệu cũ (DELETE) gây lock và table bloat. Maintenance index cực kỳ tốn thời gian. |
| **Hash Partitioning** | Tránh điểm nóng (hot spots) khi chèn dữ liệu song song. Trải đều I/O ra nhiều ổ đĩa hoặc tablespaces. | Không hỗ trợ Data Retention dựa trên thời gian dễ dàng. Khó chạy range queries. Khó khăn nếu muốn thay đổi số lượng hash partitions sau này. |

## 7. Best Practices (Thực hành chuẩn)
- **Tự động hóa quản lý Partition**: Sử dụng extension như `pg_partman` để tự động tạo trước (pre-create) các partition trong tương lai và gỡ bỏ các partition cũ theo chính sách (retention policy). Không nên quản lý bằng tay.
- **Giới hạn số lượng Partitions**: PostgreSQL có thể bị chậm quá trình Query Planning (hoạch định truy vấn) nếu có quá nhiều phân vùng. Nên giữ số lượng dưới vài nghìn. Lựa chọn độ lớn (granularity) hợp lý: ví dụ 1 tuần/partition hoặc 1 tháng/partition thay vì 1 ngày/partition nếu dữ liệu trong ngày không quá lớn.
- **Kích hoạt Partition Pruning**: Luôn đảm bảo tham số `enable_partition_pruning` được bật (mặc định là `on` từ PostgreSQL 11). Thiết kế các truy vấn có chứa cột phân vùng (partition key) ở mệnh đề `WHERE`.
- **Tạo Index trên Partition con**: Thay vì tạo index chung chung trên bảng mẹ, hãy đánh giá việc tạo index cụ thể trên từng partition, điều này sẽ giúp quá trình rebuild index diễn ra nhanh chóng và không ảnh hưởng đến dữ liệu lịch sử.
- **Lưu ý về Primary Key**: Khi phân vùng bảng, khóa chính (Primary Key) hoặc ràng buộc duy nhất (Unique Constraint) bắt buộc phải chứa khóa phân vùng (Partition Key). Do đó, hãy thiết kế kiến trúc theo hướng UUID hoặc Composite Key (VD: `id` + `created_at`).
