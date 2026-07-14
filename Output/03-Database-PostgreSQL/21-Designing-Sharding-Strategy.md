# 21. Designing Sharding Strategy

## 1. Problem Context (Bối cảnh Vấn đề)
Trong các hệ thống Enterprise có lưu lượng ghi lớn (high-write throughput) hoặc kích thước bảng vượt quá khả năng xử lý của một node cơ sở dữ liệu duy nhất (ví dụ: bảng `orders` lên đến hàng tỷ bản ghi, đạt kích thước hàng chục Terabyte), hiệu năng truy xuất giảm sút nghiêm trọng. Vacuuming của PostgreSQL quá chậm, chỉ mục B-Tree trở nên quá lớn (B-Tree depth >= 4) và không thể cache hoàn toàn trong RAM, dẫn đến việc hệ thống liên tục phải hoán đổi bộ nhớ (Disk I/O bottleneck). Để giải quyết, thay vì chỉ Scale-up (nâng cấp phần cứng), hệ thống phải áp dụng Sharding để Scale-out theo chiều ngang (horizontal scaling). Tuy nhiên, thiết kế chiến lược Sharding sai lầm sẽ dẫn đến hiện tượng "Hotspot", các truy vấn liên node (cross-shard queries) vô cùng chậm, và gây ra khó khăn cực độ khi cần Resharding.

## 2. Problematic Code/Config
Mô hình sharding ngây thơ tại tầng ứng dụng (Application-level), sử dụng hàm băm modulo dựa trên `order_id`:

```sql
-- Bảng chứa hàng chục TB dữ liệu trên một PostgreSQL node duy nhất
CREATE TABLE orders (
    id BIGSERIAL PRIMARY KEY,
    user_id BIGINT NOT NULL,
    status VARCHAR(20) NOT NULL,
    total_amount DECIMAL(10,2),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX idx_orders_user_id ON orders(user_id);
```

```java
// Java: Sharding ngây thơ trên Application Level
int numShards = 4;
int shardId = (int) (orderId % numShards); 

// Vấn đề 1: Nếu truy vấn danh sách order theo user_id, 
// không có order_id để tính shardId.
// Ứng dụng phải truy vấn (scatter) tới TẤT CẢ 4 shard và gom kết quả lại (gather).

// Vấn đề 2: Khi muốn nâng lên 5 shards (resharding), hàm băm bị thay đổi toàn bộ, 
// yêu cầu phải di chuyển (migrate) 80% lượng dữ liệu hệ thống, gây downtime khổng lồ.
```

## 3. Root Cause Analysis
1. **Lựa chọn Shard Key sai lầm (Wrong Shard Key)**: Phân mảnh theo `order_id` nhưng các Use Case chính lại truy vấn theo `user_id`. Hậu quả là sinh ra **Scatter-Gather Pattern** (hệ thống phải truy vấn toàn bộ các shard chỉ để phục vụ một request đơn giản), làm sụp đổ hoàn toàn lợi ích của hệ thống phân tán.
2. **Thuật toán phân phối tĩnh (Static Hashing/Modulo)**: Sử dụng modulo sinh ra vấn đề di chuyển dữ liệu khổng lồ (Data Resharding / Rebalancing complexity) mỗi khi thêm hoặc bớt một node cơ sở dữ liệu.
3. **Vấn đề Hotspots do Range Sharding**: Nếu quyết định phân mảnh theo thời gian `created_at` (Range Sharding), mọi tác vụ Insert mới nhất đều dồn vào shard đại diện cho thời gian hiện tại, khiến duy nhất node đó chịu tải 100% Write I/O, trong khi các shard quá khứ lại không hoạt động (idle).

## 4. Proposed Solutions
1. **Hash-based Sharding trên Logical/Entity Key**: Sử dụng hàm băm trên định danh của thực thể (ví dụ: `user_id` hoặc `tenant_id`) để nhóm toàn bộ dữ liệu liên quan vào cùng một phân mảnh.
2. **Sử dụng Công nghệ Database-level Sharding**: Áp dụng Citus (extension của PostgreSQL) hoặc Postgres-XL để minh bạch hóa (transparent) logic sharding, giải phóng tầng Application khỏi việc định tuyến (routing) truy vấn phức tạp.
3. **Data Colocation (Gom nhóm dữ liệu)**: Thiết kế lại schema (thực hiện Denormalization) bằng cách thêm `user_id` (Shard Key) vào tất cả các bảng liên quan như `order_items`, `payments` để bảo đảm các JOIN query diễn ra cục bộ tại một shard (Local Join).

## 5. Solution Implementation
Triển khai giải pháp Enterprise sử dụng **Citus** kết hợp chiến lược **Colocation** theo `user_id`.

```sql
-- 1. Kích hoạt Citus extension
CREATE EXTENSION citus;

-- 2. Thiết kế bảng orders với Composite Primary Key chứa Shard Key
CREATE TABLE orders (
    order_id UUID NOT NULL,
    user_id BIGINT NOT NULL, -- Sẽ làm Shard Key
    status VARCHAR(20) NOT NULL,
    total_amount DECIMAL(10,2),
    created_at TIMESTAMPTZ DEFAULT NOW(),
    PRIMARY KEY (user_id, order_id) 
);

-- 3. Thiết kế bảng order_items với kỹ thuật Denormalize (chứa user_id)
CREATE TABLE order_items (
    item_id UUID NOT NULL,
    order_id UUID NOT NULL,
    user_id BIGINT NOT NULL, -- Denormalize để gom nhóm dữ liệu (Colocate)
    product_id BIGINT NOT NULL,
    quantity INT,
    price DECIMAL(10,2),
    PRIMARY KEY (user_id, item_id)
);

-- 4. Phân phối dữ liệu (Sharding) trên nhiều node bằng thuật toán Hash
SELECT create_distributed_table('orders', 'user_id');

-- 5. Colocate order_items cùng phân mảnh với orders dựa vào user_id
SELECT create_distributed_table('order_items', 'user_id', colocate_with => 'orders');
```

```java
// Spring Boot: Ứng dụng chỉ cấu hình DataSource kết nối tới Citus Coordinator duy nhất
@Repository
public interface OrderRepository extends JpaRepository<Order, OrderId> {
    
    // Câu truy vấn này sẽ được Citus Coordinator định tuyến (route) thẳng 
    // tới một Data Node chứa user_id tương ứng, không tạo ra Cross-shard query.
    @Query("SELECT o FROM Order o JOIN o.items i WHERE o.userId = :userId")
    List<Order> findAllByUserIdWithItems(@Param("userId") Long userId);
}
```

## 6. Trade-offs (Ưu/Nhược điểm)

| Giải pháp | Ưu điểm (Pros) | Nhược điểm (Cons) |
| :--- | :--- | :--- |
| **Application-Level Sharding** | Linh hoạt tối đa, không phụ thuộc vào công nghệ Database cụ thể, dễ dàng mô phỏng trên các RDBMS khác. | Logic ở Code Base cực kỳ phức tạp (Routing, Retry, Distributed Join/Transaction). |
| **Citus / DB-Level Sharding** | Kiến trúc hoàn toàn minh bạch đối với Application. Cung cấp Local JOINs với hiệu năng cao nhất nhờ Colocation. | Cần kỹ năng vận hành (Ops) cho Cluster Citus. Coordinator Node có nguy cơ trở thành Single Point Of Failure. |
| **Colocation Data (Gom nhóm)** | Tối ưu hóa tối đa hiệu suất đọc, loại trừ hoàn toàn các vấn đề về Scatter-Gather Query. | Yêu cầu Denormalize dữ liệu diện rộng, dẫn tới dư thừa lưu trữ (Redundancy). Các truy vấn Global Analytics diễn ra rất chậm. |

## 7. Best Practices (Thực hành chuẩn)
1. **Lựa chọn Shard Key theo Access Pattern**: Luôn dùng các thuộc tính có tần suất truy vấn lớn nhất làm Shard Key. Trong B2C là `user_id`, đối với SaaS B2B là `tenant_id` hoặc `organization_id`.
2. **Denormalization (Phi chuẩn hóa)**: Thêm Shard Key vào tất cả bảng con thuộc một Bounded Context để duy trì Local Join, giúp tránh hoàn toàn các Distributed Transaction phức tạp.
3. **Phân tán sinh ID (Distributed ID Generator)**: Không sử dụng `SERIAL` hay Auto-increment đơn thuần khi làm Sharding. Phải sử dụng UUID v7 hoặc thuật toán Snowflake/Sonyflake để tạo ID duy nhất có chứa thông tin Timestamp và Shard ID, phục vụ quá trình sắp xếp.
4. **Cô lập kiến trúc OLAP và OLTP**: Citus phục vụ cho OLTP Sharding rất tốt. Tuy nhiên đối với các truy vấn thống kê toàn cục (Data Analytics), hãy triển khai Logical Replication hoặc Kafka Connect (CDC - Debezium) để chuyển tải dữ liệu sang Data Warehouse như ClickHouse hoặc Snowflake.
