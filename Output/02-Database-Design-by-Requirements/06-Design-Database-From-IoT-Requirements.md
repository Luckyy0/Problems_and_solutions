# 06-Design-Database-From-IoT-Requirements

## 1. Phân tích yêu cầu nghiệp vụ (Business Requirement Analysis)
An IoT system typically involves thousands or millions of devices sending sensor data continuously. (Một hệ thống IoT thường bao gồm hàng ngàn hoặc hàng triệu thiết bị gửi dữ liệu cảm biến liên tục.)
The workload is extremely write-heavy, often reaching thousands of inserts per second. (Đặc thù tải cực kỳ nặng về ghi, thường đạt hàng ngàn thao tác chèn mỗi giây.)
Read operations are usually time-series based aggregations, such as calculating the average temperature over the last hour. (Các thao tác đọc thường là các phép tổng hợp dựa trên chuỗi thời gian, chẳng hạn như tính nhiệt độ trung bình trong giờ qua.)
Therefore, the database must handle high throughput insertion and efficient time-range queries. (Do đó, cơ sở dữ liệu phải xử lý được thông lượng chèn cao và các truy vấn khoảng thời gian hiệu quả.)

## 2. Xác định Entity và Relationship (Entity and Relationship Identification)
The core entities in an IoT system include Device, Location, Sensor, and Telemetry Data. (Các thực thể cốt lõi trong hệ thống IoT bao gồm Device, Location, Sensor và Telemetry Data.)
A Device belongs to a specific Location and has multiple Sensors. (Một Thiết bị thuộc về một Vị trí cụ thể và có nhiều Cảm biến.)
Each Sensor continuously generates Telemetry Data over time. (Mỗi Cảm biến liên tục tạo ra Dữ liệu Đo lường theo thời gian.)
The relationship between Device and Telemetry Data is one-to-many. (Mối quan hệ giữa Thiết bị và Dữ liệu Đo lường là một-nhiều.)

## 3. Thiết kế ERD (ERD Design)
Below is the Entity Relationship Diagram for the IoT system. (Dưới đây là Biểu đồ Quan hệ Thực thể cho hệ thống IoT.)

```mermaid
erDiagram
    LOCATION {
        uuid id PK
        string name
        string address
    }
    DEVICE {
        uuid id PK
        uuid location_id FK
        string status
        timestamp created_at
    }
    SENSOR {
        uuid id PK
        uuid device_id FK
        string type
    }
    TELEMETRY_DATA {
        uuid sensor_id PK, FK
        timestamp recorded_at PK
        float value
    }

    LOCATION ||--|{ DEVICE : "contains"
    DEVICE ||--|{ SENSOR : "has"
    SENSOR ||--|{ TELEMETRY_DATA : "generates"
```

## 4. Chuẩn hóa 1NF → 3NF/BCNF (Normalization)
We apply normalization up to 3NF for metadata entities like Device and Location to avoid data anomaly. (Chúng ta áp dụng chuẩn hóa lên đến 3NF cho các thực thể siêu dữ liệu như Thiết bị và Vị trí để tránh dị thường dữ liệu.)
For instance, Location details are separated from the Device table. (Ví dụ, thông tin chi tiết về Vị trí được tách khỏi bảng Thiết bị.)
However, for the Telemetry Data table, we intentionally keep it slightly denormalized by storing only `sensor_id` and timestamp. (Tuy nhiên, đối với bảng Dữ liệu Đo lường, chúng ta cố ý giữ nó hơi phi chuẩn hóa bằng cách chỉ lưu trữ `sensor_id` và dấu thời gian.)
This reduces join operations during high-speed data ingestion. (Điều này giúp giảm các thao tác kết nối trong quá trình nạp dữ liệu tốc độ cao.)

## 5. Xác định khóa chính, khóa ngoại (Primary Key and Foreign Key Strategy)
For metadata tables like Device and Sensor, UUIDv7 is recommended to avoid collision and maintain chronological sortability. (Đối với các bảng siêu dữ liệu như Thiết bị và Cảm biến, UUIDv7 được khuyến nghị để tránh va chạm và duy trì khả năng sắp xếp theo thời gian.)
For the Telemetry Data table, a Composite Key combining `sensor_id` and `recorded_at` is optimal. (Đối với bảng Dữ liệu Đo lường, Khóa Hỗn hợp kết hợp `sensor_id` và `recorded_at` là tối ưu.)
Using BigInt as an auto-incrementing ID for telemetry data is not ideal because it provides no value for time-series queries. (Sử dụng BigInt làm ID tự động tăng cho dữ liệu đo lường không lý tưởng vì nó không mang lại giá trị nào cho các truy vấn chuỗi thời gian.)

## 6. Thiết kế index (Indexing Design)
A B-Tree index on the `recorded_at` column is crucial for filtering data by time ranges. (Chỉ mục B-Tree trên cột `recorded_at` là rất quan trọng để lọc dữ liệu theo khoảng thời gian.)
We also implement a compound index on `(sensor_id, recorded_at)` to optimize queries fetching historical data for a specific sensor. (Chúng ta cũng triển khai một chỉ mục phức hợp trên `(sensor_id, recorded_at)` để tối ưu hóa các truy vấn lấy dữ liệu lịch sử cho một cảm biến cụ thể.)
A BRIN (Block Range Index) is extremely effective for massive time-series tables in PostgreSQL because it consumes minimal memory. (Chỉ mục BRIN (Block Range Index) cực kỳ hiệu quả đối với các bảng chuỗi thời gian khổng lồ trong PostgreSQL vì nó tiêu thụ bộ nhớ tối thiểu.)

## 7. Thiết kế transaction (Transaction Design)
Telemetry data insertion does not strictly require ACID transactions across multiple tables. (Việc chèn dữ liệu đo lường không yêu cầu nghiêm ngặt các giao dịch ACID trên nhiều bảng.)
We can use asynchronous batch inserts to maximize write throughput without blocking concurrent transactions. (Chúng ta có thể sử dụng các thao tác chèn hàng loạt bất đồng bộ để tối đa hóa thông lượng ghi mà không chặn các giao dịch đồng thời.)
However, updating device metadata status requires strict concurrency control to prevent race conditions. (Tuy nhiên, việc cập nhật trạng thái siêu dữ liệu thiết bị yêu cầu kiểm soát đồng thời nghiêm ngặt để ngăn chặn các tình trạng tương tranh.)

## 8. Thiết kế cache (Cache Design)
Redis is highly useful for caching the latest status and configuration of each device. (Redis cực kỳ hữu ích để bộ nhớ đệm trạng thái và cấu hình mới nhất của mỗi thiết bị.)
Instead of querying the relational database for the current temperature, we can store a key like `sensor:{id}:latest` in Redis. (Thay vì truy vấn cơ sở dữ liệu quan hệ để lấy nhiệt độ hiện tại, chúng ta có thể lưu một khóa như `sensor:{id}:latest` trong Redis.)
This drastically reduces read pressure on the main database when displaying real-time dashboards. (Điều này làm giảm đáng kể áp lực đọc trên cơ sở dữ liệu chính khi hiển thị các bảng điều khiển thời gian thực.)

## 9. Thiết kế phân vùng / Sharding (Partitioning and Sharding)
Time-series data grows infinitely, so declarative table partitioning by time (e.g., daily or monthly) is mandatory. (Dữ liệu chuỗi thời gian phát triển vô hạn, do đó việc phân vùng bảng khai báo theo thời gian (ví dụ: hàng ngày hoặc hàng tháng) là bắt buộc.)
When a partition becomes old, it can be archived or dropped entirely to reclaim storage. (Khi một phân vùng trở nên cũ, nó có thể được lưu trữ hoặc xóa hoàn toàn để lấy lại không gian lưu trữ.)
If a single PostgreSQL node reaches its limit, we must implement database sharding based on `device_id` across multiple physical servers. (Nếu một nút PostgreSQL duy nhất đạt đến giới hạn, chúng ta phải triển khai phân mảnh cơ sở dữ liệu dựa trên `device_id` trên nhiều máy chủ vật lý.)

## 10. Các lỗi thiết kế thường gặp (Common Design Flaws)
A common pitfall is adding an auto-incrementing surrogate key to the telemetry table, which wastes space and degrades write performance. (Một cạm bẫy phổ biến là thêm một khóa đại diện tự động tăng vào bảng đo lường, làm lãng phí không gian và làm giảm hiệu suất ghi.)
Another flaw is over-indexing the telemetry table, where maintaining the B-Tree indexes slows down the high-speed inserts. (Một lỗi khác là lập chỉ mục quá mức bảng đo lường, nơi việc duy trì các chỉ mục B-Tree làm chậm các thao tác chèn tốc độ cao.)
Using row-by-row inserts instead of bulk inserts can also cause a massive bottleneck. (Sử dụng thao tác chèn từng hàng thay vì chèn hàng loạt cũng có thể gây ra một nút thắt cổ chai khổng lồ.)

## 11. Trade-offs (Trade-offs)
While PostgreSQL with partitioning handles IoT data reasonably well, it might struggle with extreme write loads compared to specialized databases. (Mặc dù PostgreSQL với tính năng phân vùng xử lý dữ liệu IoT khá tốt, nhưng nó có thể gặp khó khăn với tải ghi cực lớn so với các cơ sở dữ liệu chuyên dụng.)
Using a NoSQL solution like Cassandra or a time-series DB like InfluxDB offers superior write performance. (Sử dụng giải pháp NoSQL như Cassandra hoặc cơ sở dữ liệu chuỗi thời gian như InfluxDB mang lại hiệu suất ghi vượt trội.)
However, choosing PostgreSQL allows us to maintain complex relational joins between devices and business entities without learning a new query language. (Tuy nhiên, việc chọn PostgreSQL cho phép chúng ta duy trì các kết nối quan hệ phức tạp giữa các thiết bị và thực thể nghiệp vụ mà không cần học một ngôn ngữ truy vấn mới.)

## 12. Triển khai PostgreSQL (PostgreSQL Implementation)
We will use standard SQL DDL with PostgreSQL declarative partitioning for the telemetry table. (Chúng ta sẽ sử dụng SQL DDL tiêu chuẩn với tính năng phân vùng khai báo của PostgreSQL cho bảng đo lường.)

```sql
-- Create Location and Device tables
-- (Tạo bảng Vị trí và Thiết bị)
CREATE TABLE locations (
    id UUID PRIMARY KEY,
    name VARCHAR(255) NOT NULL,
    address TEXT
);

CREATE TABLE devices (
    id UUID PRIMARY KEY,
    location_id UUID REFERENCES locations(id),
    status VARCHAR(50) NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE sensors (
    id UUID PRIMARY KEY,
    device_id UUID REFERENCES devices(id),
    type VARCHAR(100) NOT NULL
);

-- Create Time-Series Table with Partitioning
-- (Tạo Bảng Chuỗi Thời Gian với Phân Vùng)
CREATE TABLE telemetry_data (
    sensor_id UUID NOT NULL,
    recorded_at TIMESTAMP NOT NULL,
    value DOUBLE PRECISION NOT NULL,
    PRIMARY KEY (sensor_id, recorded_at)
) PARTITION BY RANGE (recorded_at);

-- Create a partition for January 2026
-- (Tạo một phân vùng cho tháng 1 năm 2026)
CREATE TABLE telemetry_data_2026_01 PARTITION OF telemetry_data
    FOR VALUES FROM ('2026-01-01') TO ('2026-02-01');

-- Create a BRIN index for time range queries
-- (Tạo một chỉ mục BRIN cho các truy vấn khoảng thời gian)
CREATE INDEX idx_telemetry_time ON telemetry_data USING BRIN (recorded_at);

-- Insert sample data
-- (Chèn dữ liệu mẫu)
INSERT INTO locations (id, name, address) VALUES 
('11111111-1111-1111-1111-111111111111', 'Factory A', '123 Industrial Rd');

INSERT INTO devices (id, location_id, status) VALUES 
('22222222-2222-2222-2222-222222222222', '11111111-1111-1111-1111-111111111111', 'ACTIVE');

INSERT INTO sensors (id, device_id, type) VALUES 
('33333333-3333-3333-3333-333333333333', '22222222-2222-2222-2222-222222222222', 'TEMPERATURE');

INSERT INTO telemetry_data (sensor_id, recorded_at, value) VALUES 
('33333333-3333-3333-3333-333333333333', '2026-01-14 12:00:00', 35.5),
('33333333-3333-3333-3333-333333333333', '2026-01-14 12:01:00', 36.2);
```
