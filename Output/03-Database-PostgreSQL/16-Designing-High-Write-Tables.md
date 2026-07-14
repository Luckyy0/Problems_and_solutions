# Chapter 16: Designing High-Write Tables

## 1. Problem Context (Bối cảnh Vấn đề)
Trong các hệ thống Enterprise có đặc thù tải ghi cực lớn (High-Write Throughput) như IoT telemetry, logging, audit trails, hoặc hệ thống tracking người dùng, cơ sở dữ liệu PostgreSQL thường gặp phải nút thắt cổ chai (bottleneck) về hiệu suất ghi.
Khi tốc độ insert/update vượt quá khả năng xử lý của disk I/O, hệ thống sẽ gặp các vấn đề:
- Tăng độ trễ (latency) của các giao dịch ghi.
- Mức độ tranh chấp khóa (lock contention) cao trên các trang B-Tree (B-Tree page).
- Tràn bộ nhớ đệm (buffer pool eviction) dẫn đến suy giảm hiệu suất đọc.
- Phình to dữ liệu (Table/Index Bloat) do Autovacuum không theo kịp tốc độ cập nhật.

## 2. Problematic Code/Config
Dưới đây là thiết kế bảng gây ra hiệu suất ghi kém trong môi trường tải cao:

```sql
CREATE TABLE user_activity_logs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id BIGINT NOT NULL,
    action_type VARCHAR(50) NOT NULL,
    payload JSONB,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- Tạo quá nhiều index B-Tree dư thừa
CREATE INDEX idx_user_activity_user_id ON user_activity_logs(user_id);
CREATE INDEX idx_user_activity_action ON user_activity_logs(action_type);
CREATE INDEX idx_user_activity_created_at ON user_activity_logs(created_at);
```

## 3. Root Cause Analysis
Có nhiều nguyên nhân khoa học dẫn đến sự cố suy giảm hiệu suất trong thiết kế trên:
1. **Random Insert do UUID v4**: Việc sử dụng UUID v4 ngẫu nhiên làm Primary Key khiến các thao tác chèn (insert) vào B-Tree index bị phân tán ngẫu nhiên. Điều này gây ra hiện tượng phân mảnh trang (page split), gia tăng đáng kể Disk I/O do các trang index không nằm liền kề.
2. **Write Amplification do quá nhiều Index**: Mỗi một thao tác `INSERT` hoặc `UPDATE` không chỉ ghi vào bảng (Heap) mà còn phải cập nhật tất cả các index liên quan. Trong PostgreSQL, 3 index phụ cộng với 1 index của PK sẽ nhân hệ số ghi lên nhiều lần (Write Amplification).
3. **WAL (Write-Ahead Logging) Overhead**: Tốc độ ghi lớn cộng với page splits liên tục gây ra Full Page Writes trong WAL, làm nghẽn băng thông ghi đĩa cứng.
4. **Không tận dụng HOT (Heap-Only Tuples)**: Nếu có thao tác `UPDATE` tác động lên các cột được đánh index, PostgreSQL không thể thực hiện HOT updates, dẫn đến tạo ra các tuple mới và cần Vacuum dọn dẹp (gây bloat).

## 4. Proposed Solutions
Để tối ưu hóa bảng có tải ghi lớn, có thể áp dụng các giải pháp sau:
1. **Sử dụng UUID v7 hoặc Sequential ID**: Dùng UUID v7 (sắp xếp theo thời gian) hoặc `BIGSERIAL` (hay `SEQUENCE`) để các insert trên B-Tree chỉ diễn ra ở trang cuối cùng (right-most page), tránh page splits.
2. **Table Partitioning (Phân vùng bảng)**: Phân vùng dữ liệu theo thời gian (Time-based Partitioning) chia nhỏ bảng, giúp insert nhanh hơn và dễ dàng xóa dữ liệu cũ (Data Retention) qua `DROP PARTITION`.
3. **Thay thế B-Tree bằng BRIN Index**: Với các cột có tính chất tăng dần (như `created_at`), Block Range Index (BRIN) cực kỳ nhỏ gọn và chi phí cập nhật gần như bằng không so với B-Tree.
4. **Sử dụng Unlogged Tables**: Nếu dữ liệu ghi không yêu cầu tính bền vững tuyệt đối (có thể khôi phục từ nguồn khác hoặc chấp nhận mất khi crash), sử dụng bảng unlogged sẽ bỏ qua việc ghi WAL.
5. **Điều chỉnh FILLFACTOR**: Giảm `FILLFACTOR` xuống dưới 100 (ví dụ 90) cho bảng có nhiều `UPDATE` để chừa không gian trống, cho phép HOT updates.

## 5. Solution Implementation
Dưới đây là kịch bản khắc phục triệt để bằng Table Partitioning, UUID v7 và BRIN index:

```sql
-- Cài đặt extension để hỗ trợ uuid v7 (nếu dùng PG 17+, pgcrypto đã hỗ trợ, hoặc dùng hàm tự viết cho PG thấp hơn)
-- Ở đây giả định sử dụng kiểu dữ liệu tuần tự tăng dần.

-- Tạo bảng chính với Partitioning theo khoảng thời gian (RANGE)
CREATE TABLE user_activity_logs_optimized (
    id BIGINT GENERATED ALWAYS AS IDENTITY,
    user_id BIGINT NOT NULL,
    action_type VARCHAR(50) NOT NULL,
    payload JSONB,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW() NOT NULL
) PARTITION BY RANGE (created_at);

-- Tạo các phân vùng (Partitions)
CREATE TABLE user_activity_logs_2024_01 PARTITION OF user_activity_logs_optimized
    FOR VALUES FROM ('2024-01-01') TO ('2024-02-01');

CREATE TABLE user_activity_logs_2024_02 PARTITION OF user_activity_logs_optimized
    FOR VALUES FROM ('2024-02-01') TO ('2024-03-01');

-- Chỉ tạo Primary Key trên các cột thực sự cần thiết (bao gồm cột partition key)
ALTER TABLE user_activity_logs_optimized ADD PRIMARY KEY (id, created_at);

-- Sử dụng BRIN index thay vì B-Tree cho cột thời gian
CREATE INDEX idx_user_activity_created_brin 
ON user_activity_logs_optimized USING BRIN (created_at);

-- Tối ưu hóa FILLFACTOR nếu bảng có UPDATE (nếu chỉ INSERT thì giữ mặc định 100)
-- ALTER TABLE user_activity_logs_optimized SET (fillfactor = 90);
```

## 6. Trade-offs (Ưu/Nhược điểm)

| Giải pháp | Ưu điểm (Pros) | Nhược điểm (Cons) | Trường hợp sử dụng (Use Cases) |
|---|---|---|---|
| **Sequential PK / UUID v7** | Giảm thiểu Page Split, tối ưu B-Tree insert. | UUID v7 phụ thuộc vào clock đồng bộ, BigInt có thể gây rò rỉ id. | Hầu hết các bảng High-Write. |
| **BRIN Index** | Kích thước index rất nhỏ, chi phí cập nhật thấp, giảm thiểu I/O. | Truy vấn tìm kiếm điểm (Point lookup) chậm hơn B-Tree. | Dữ liệu Timeseries, Log, Analytics. |
| **Table Partitioning** | Tăng tốc độ ghi, Autovacuum chạy nhanh hơn trên partition nhỏ, dễ xóa dữ liệu cũ. | Tăng độ phức tạp quản lý cấu trúc, truy vấn xuyên partition chậm. | Bảng > 100GB hoặc cần xóa dữ liệu cũ (TTL). |
| **Unlogged Table** | Hiệu suất insert tăng 2x - 3x do không ghi WAL. | Dữ liệu bị mất hoàn toàn nếu server crash. | Dữ liệu tạm, Cache, Session state. |
| **HOT Updates** | Không tạo ra index bloat, vacuum không cần dọn dẹp nhiều. | Phải hy sinh dung lượng lưu trữ do giảm FILLFACTOR (tăng dung lượng vật lý). | Các bảng có tần suất UPDATE cao. |

## 7. Best Practices (Thực hành chuẩn)
1. **Minimize Indexing on High-Write Tables**: Chỉ tạo những index thực sự quan trọng. Trì hoãn việc tạo index cho đến khi quá trình import/bulk insert lượng dữ liệu khổng lồ hoàn tất.
2. **Batch / Bulk Insert**: Thay vì thực hiện hàng nghìn câu lệnh `INSERT` đơn lẻ, hãy gom nhóm bằng `INSERT INTO ... VALUES (...), (...), ...` hoặc sử dụng lệnh `COPY` của PostgreSQL để đạt tốc độ tối đa.
3. **Connection Pooling & PgBouncer**: Trong môi trường High-Write với nhiều kết nối đồng thời, cấu hình PgBouncer (Transaction mode) để giảm chi phí thiết lập kết nối của PostgreSQL.
4. **Tuning `wal_buffers` và `commit_delay`**: Nếu hệ thống có SSD tốc độ cao và nhiều concurrent writes, tăng `wal_buffers` (lên khoảng 16MB) và cấu hình `commit_delay`/`commit_siblings` để gộp các giao dịch lại với nhau (Group Commit).
5. **Monitor Table Bloat**: Thiết lập giám sát liên tục với các view pg_stat_user_tables (theo dõi n_dead_tup) để điều chỉnh mức độ kích hoạt autovacuum cho riêng bảng này (ví dụ: `autovacuum_vacuum_scale_factor`).
