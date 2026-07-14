# 14. Thiết kế Event Tables (Bảng Sự kiện)

## 1. Problem Context (Bối cảnh Vấn đề)
Trong các hệ thống Enterprise, chúng ta thường xuyên phải ghi lại lịch sử thao tác của người dùng, log hệ thống, hoặc triển khai mô hình Event Sourcing. Các bảng sự kiện (Event Tables) có đặc thù là **Write-Heavy** (tải ghi lớn) và **Append-Only** (chỉ thêm mới, hiếm khi cập nhật hoặc xóa từng dòng). Khi thiết kế bảng bằng cấu trúc cơ bản, hệ thống sẽ hoạt động ổn định trong thời gian đầu. Tuy nhiên, khi khối lượng dữ liệu phình to lên hàng trăm triệu hoặc hàng tỷ bản ghi, tốc độ `INSERT` sẽ giảm đáng kể, đồng thời các truy vấn quét dữ liệu trở nên cực kỳ chậm chạp.

## 2. Problematic Code/Config
Đoạn mã cấu hình cơ bản dưới đây thường được sử dụng và gây ra thảm họa về sau:

```sql
CREATE TABLE user_events (
    id SERIAL PRIMARY KEY,
    user_id INT NOT NULL,
    event_type VARCHAR(50) NOT NULL,
    payload JSONB,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Tạo B-Tree index cho tất cả các trường thường được truy vấn
CREATE INDEX idx_user_events_user_id ON user_events(user_id);
CREATE INDEX idx_user_events_created_at ON user_events(created_at);
```

## 3. Root Cause Analysis
Phân tích khoa học lý do gây lỗi:
- **Index Bloat (Phình to chỉ mục)**: Cấu trúc B-Tree Index cực kỳ hiệu quả, nhưng chúng cần nằm trong RAM (Memory) để duy trì tốc độ đọc/ghi nhanh. Với một bảng hàng tỷ dòng, B-Tree Index cho `created_at` sẽ chiếm dung lượng khổng lồ. Mỗi khi có lệnh `INSERT`, hệ thống phải cập nhật các index này, dẫn đến hiệu suất ghi giảm sâu khi RAM bị tràn và phải hoán đổi bộ nhớ (swap) với đĩa cứng.
- **Không có chiến lược dọn dẹp (Retention Strategy)**: Dữ liệu cũ ít khi được truy cập nhưng vẫn nằm chung trên một bảng lớn (Monolithic Table). Việc thực hiện lệnh `DELETE` các bản ghi cũ sẽ làm phân mảnh dữ liệu nặng nề (dead tuples), yêu cầu quá trình Vacuum hoạt động liên tục và tiêu tốn CPU/I/O.
- **Vượt giới hạn ID**: Sử dụng `SERIAL` (số nguyên 32-bit) thay vì `BIGSERIAL` (64-bit) sẽ giới hạn bảng ở khoảng 2.1 tỷ bản ghi, rất dễ bị cạn kiệt trong các hệ thống Event Sourcing có lưu lượng cao.

## 4. Proposed Solutions
Danh sách các giải pháp khắc phục:
- **Sử dụng Table Partitioning (Phân vùng bảng)**: Chia nhỏ bảng chính thành các bảng con (partition) theo thời gian (ví dụ: theo tháng hoặc tuần). Điều này giới hạn kích thước của mỗi bảng vật lý, giúp quá trình Vacuum dễ thở hơn và giữ Index đủ nhỏ để nằm trọn trong RAM.
- **Sử dụng BRIN Index (Block Range INdex)**: Thay thế B-Tree Index bằng BRIN cho các trường tăng dần theo thời gian như `created_at`. BRIN chỉ lưu giá trị min/max của một khối dữ liệu (block) nên kích thước index vô cùng nhỏ, tối ưu cho dữ liệu dạng chuỗi thời gian (time-series).
- **Thiết lập chu kỳ vòng đời dữ liệu (Data Lifecycle)**: Dễ dàng hủy bỏ dữ liệu cũ thông qua lệnh `DROP TABLE partition_name` thay vì dùng `DELETE`.

## 5. Solution Implementation
Code hoàn chỉnh giải quyết triệt để lỗi bằng PostgreSQL Partitioning và BRIN index:

```sql
-- Bước 1: Tạo bảng chính với Partition theo Range (khoảng thời gian)
CREATE TABLE user_events (
    id BIGSERIAL,               -- Bắt buộc dùng BIGSERIAL cho Event Table
    user_id BIGINT NOT NULL,
    event_type VARCHAR(50) NOT NULL,
    payload JSONB,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    -- Khóa chính phải chứa cột dùng để phân vùng
    PRIMARY KEY (id, created_at)
) PARTITION BY RANGE (created_at);

-- Bước 2: Tạo BRIN Index cho cột thời gian thay vì B-Tree
CREATE INDEX idx_user_events_created_at_brin 
ON user_events USING BRIN(created_at);

-- B-Tree cho user_id (chỉ khi thực sự cần truy vấn nhanh theo user)
CREATE INDEX idx_user_events_user_id 
ON user_events USING BTREE(user_id);

-- Bước 3: Tạo các phân vùng vật lý (Partition) theo từng tháng
CREATE TABLE user_events_2024_01 PARTITION OF user_events
    FOR VALUES FROM ('2024-01-01') TO ('2024-02-01');

CREATE TABLE user_events_2024_02 PARTITION OF user_events
    FOR VALUES FROM ('2024-02-01') TO ('2024-03-01');

-- Ví dụ về việc dọn dẹp dữ liệu cũ ngay lập tức (không tốn I/O của DELETE)
-- DROP TABLE user_events_2024_01;
```

## 6. Trade-offs (Ưu/Nhược điểm)

| Giải pháp | Ưu điểm (Pros) | Nhược điểm (Cons) |
|---|---|---|
| **Bảng đơn + B-Tree Index** | Dễ cấu hình, truy vấn chính xác (point lookup) cực nhanh. | Phình to Index nhanh chóng, chậm dần theo thời gian, `DELETE` gây dead tuples. |
| **Partitioning + B-Tree** | Tách bạch dữ liệu vật lý, xóa dữ liệu cũ cực nhanh (`DROP PARTITION`). | Việc quản lý partition thủ công khó khăn (cần tự động hóa), truy vấn qua nhiều partition sẽ chậm. |
| **Partitioning + BRIN** | Index siêu nhỏ (tiết kiệm 99% không gian so với B-Tree), tối ưu hóa I/O hiệu quả. | Không phù hợp nếu truy vấn dữ liệu bị phân tán lộn xộn, chậm hơn B-Tree khi truy xuất một row duy nhất. |

## 7. Best Practices (Thực hành chuẩn)
Khuyến nghị Enterprise khi xử lý Event Tables:
- **Tự động hóa quản lý Partition**: Sử dụng extension `pg_partman` để tự động tạo partition mới cho tương lai và lên lịch dọn dẹp phân vùng cũ.
- **Tách biệt Storage**: Chuyển các partition dữ liệu cũ (Cold Data) sang vùng đĩa cứng (Tablespace) rẻ tiền hơn để tối ưu hóa chi phí.
- **Tránh INDEX bừa bãi**: Hạn chế tối đa các loại index trên Event Tables. Với dữ liệu append-only, quá nhiều Index sẽ triệt tiêu hiệu năng ghi (`INSERT`).
- **Gom nhóm sự kiện (Batching)**: Nếu throughput cực lớn, nên gom log (batch) ở phía Backend (hoặc qua Kafka) trước khi thực hiện bulk insert vào PostgreSQL.
