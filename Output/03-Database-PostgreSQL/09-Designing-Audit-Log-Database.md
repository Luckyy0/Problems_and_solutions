# 09. Designing Audit Log Database

## 1. Problem Context (Bối cảnh Vấn đề)
Trong các hệ thống Enterprise, đặc biệt là tài chính và y tế, việc lưu vết dữ liệu (Audit Log) là yêu cầu bắt buộc để phục vụ tuân thủ (Compliance). Vấn đề xảy ra khi hệ thống lưu trữ toàn bộ các thay đổi (`INSERT`, `UPDATE`, `DELETE`) của người dùng vào một bảng `audit_logs` duy nhất trong cùng một cơ sở dữ liệu quan hệ (PostgreSQL) theo cơ chế đồng bộ (synchronous). Khi lượng giao dịch (transactions) tăng cao, API response time tăng đột biến, đồng thời bảng `audit_logs` phình to với tốc độ hàng chục GB mỗi tháng, làm chậm toàn bộ các câu truy vấn khác trên hệ thống.

## 2. Problematic Code/Config
Dưới đây là cách triển khai phổ biến nhưng sai lầm: sử dụng Hibernate `@EntityListeners` hoặc AOP để lưu log đồng bộ trong cùng một transaction.

```java
@Entity
@EntityListeners(AuditListener.class)
public class Order {
    @Id
    private Long id;
    private String status;
    // ...
}

public class AuditListener {
    @Autowired
    private AuditLogRepository auditLogRepository;

    @PostPersist
    @PostUpdate
    @PostRemove
    public void onUpdate(Object entity) {
        AuditLog log = new AuditLog();
        log.setEntityName(entity.getClass().getSimpleName());
        log.setPayload(new ObjectMapper().writeValueAsString(entity));
        log.setCreatedAt(LocalDateTime.now());
        // LƯU Ý GÂY LỖI: Lưu đồng bộ trong cùng transaction của business logic
        auditLogRepository.save(log); 
    }
}
```

```sql
-- Thiết kế table thiếu chiến lược mở rộng
CREATE TABLE audit_logs (
    id BIGSERIAL PRIMARY KEY,
    entity_name VARCHAR(255),
    payload JSONB,
    created_at TIMESTAMP
);
```

## 3. Root Cause Analysis
1. **Synchronous I/O Blocking**: Việc lưu audit log diễn ra đồng bộ trong cùng một transaction với nghiệp vụ chính. Nếu database bị nghẽn (Locking/I/O wait), thời gian commit transaction sẽ bị kéo dài, gây cạn kiệt Connection Pool và làm tăng API Latency.
2. **PostgreSQL MVCC Table Bloat**: Cơ chế Multi-Version Concurrency Control (MVCC) của PostgreSQL giữ lại các phiên bản cũ của row (Dead Tuples). Bảng `audit_logs` là bảng chỉ có thao tác `INSERT` (Append-only) nhưng do khối lượng dữ liệu khổng lồ, các thao tác VACUUM không theo kịp, dẫn đến suy giảm hiệu năng.
3. **Thiếu Partitioning (Phân mảnh dữ liệu)**: Bảng `audit_logs` không được phân vùng (Partition). Khi bảng đạt kích thước hàng trăm triệu records, kích thước B-Tree Index vượt quá dung lượng RAM, dẫn đến việc phải đọc từ ổ cứng (Disk I/O), làm các câu query tìm kiếm log cực kỳ chậm.

## 4. Proposed Solutions
Để thiết kế một hệ thống Audit Log Database hiệu năng cao, chúng ta có các giải pháp sau:
- **Giải pháp 1: Asynchronous Logging qua Message Queue (Kafka/RabbitMQ)**: Tách rời quá trình ghi log khỏi nghiệp vụ chính để giảm latency.
- **Giải pháp 2: Change Data Capture (CDC) với Debezium**: Theo dõi trực tiếp Transaction Log (WAL) của PostgreSQL và đẩy dữ liệu sang một hệ thống lưu trữ khác (Elasticsearch / ClickHouse / Data Warehouse) mà không cần can thiệp vào Application Code.
- **Giải pháp 3: PostgreSQL Table Partitioning**: Phân vùng bảng `audit_logs` theo thời gian (Range Partitioning theo tháng/tuần) để quản lý vòng đời dữ liệu, dễ dàng `DROP PARTITION` thay vì `DELETE`.

Giải pháp tối ưu nhất cho Enterprise là kết hợp **Table Partitioning** và **Asynchronous Logging**.

## 5. Solution Implementation
Dưới đây là cách giải quyết kết hợp Kafka (Asynchronous) và PostgreSQL Partitioning.

### 5.1. PostgreSQL Table Partitioning
Thay vì dùng 1 bảng duy nhất, chúng ta chia bảng theo tháng.

```sql
-- 1. Tạo bảng cha (Partitioned Table)
CREATE TABLE audit_logs (
    id BIGSERIAL,
    entity_name VARCHAR(100) NOT NULL,
    action VARCHAR(10) NOT NULL,
    payload JSONB,
    created_at TIMESTAMP NOT NULL,
    PRIMARY KEY (id, created_at)
) PARTITION BY RANGE (created_at);

-- 2. Tạo các bảng con (Partitions) cho từng tháng
CREATE TABLE audit_logs_2023_10 PARTITION OF audit_logs 
    FOR VALUES FROM ('2023-10-01') TO ('2023-11-01');

CREATE TABLE audit_logs_2023_11 PARTITION OF audit_logs 
    FOR VALUES FROM ('2023-11-01') TO ('2023-12-01');

-- 3. Tạo Index trên cột thường xuyên tìm kiếm
CREATE INDEX idx_audit_logs_entity_created ON audit_logs (entity_name, created_at);
```

### 5.2. Asynchronous Logging với Kafka và Spring Boot
Tách quá trình ghi log thành Message Producer.

```java
@Service
public class OrderService {
    @Autowired
    private OrderRepository orderRepository;
    @Autowired
    private KafkaTemplate<String, String> kafkaTemplate;

    @Transactional
    public void updateOrderStatus(Long orderId, String newStatus) {
        Order order = orderRepository.findById(orderId).orElseThrow();
        order.setStatus(newStatus);
        orderRepository.save(order);
        
        // Bắn event Audit bất đồng bộ
        AuditMessage message = new AuditMessage("Order", "UPDATE", order);
        kafkaTemplate.send("audit-log-topic", message.toJson());
    }
}
```

Service thứ hai (Consumer) sẽ đọc từ Kafka và batch insert vào PostgreSQL hoặc ClickHouse:

```java
@Service
public class AuditLogConsumer {
    @Autowired
    private JdbcTemplate jdbcTemplate;

    @KafkaListener(topics = "audit-log-topic", groupId = "audit-group")
    public void consume(List<ConsumerRecord<String, String>> records) {
        // Batch insert để tối ưu Disk I/O trên PostgreSQL
        String sql = "INSERT INTO audit_logs (entity_name, action, payload, created_at) VALUES (?, ?, ?::jsonb, ?)";
        jdbcTemplate.batchUpdate(sql, new BatchPreparedStatementSetter() {
            @Override
            public void setValues(PreparedStatement ps, int i) throws SQLException {
                AuditMessage msg = parse(records.get(i).value());
                ps.setString(1, msg.getEntityName());
                ps.setString(2, msg.getAction());
                ps.setString(3, msg.getPayload());
                ps.setTimestamp(4, Timestamp.valueOf(LocalDateTime.now()));
            }

            @Override
            public int getBatchSize() {
                return records.size();
            }
        });
    }
}
```

## 6. Trade-offs (Ưu/Nhược điểm)

| Solution | Ưu điểm (Pros) | Nhược điểm (Cons) |
| :--- | :--- | :--- |
| **Sync DB Insert** | Dễ triển khai, đảm bảo tính Consistency (ACID) tuyệt đối. | Gây API Latency cao, Table Bloat, hệ thống khó scale. |
| **Async (Kafka) + Partitioning** | Tách rời I/O, giảm API Latency. Dữ liệu được quản lý vòng đời tốt qua Partitioning. | Tăng độ phức tạp (Eventual Consistency), cần vận hành thêm Kafka. |
| **CDC (Debezium)** | Không làm thay đổi Application code, không làm chậm transaction chính. | Phức tạp trong vận hành Debezium/Kafka Connect, delay nhỏ khi replication. |
| **OLAP DB (ClickHouse)** | Truy vấn log siêu tốc độ cho khối lượng hàng tỷ records. | Phải thiết lập ETL/Data Pipeline, không phải là hệ quản trị CSDL quan hệ. |

## 7. Best Practices (Thực hành chuẩn)
1. **Never Block Core Transactions**: Tránh việc ghi log làm chậm các luồng nghiệp vụ kinh doanh. Hãy áp dụng Fire-and-Forget (Kafka) hoặc CDC (Debezium).
2. **Data Lifecycle Management**: Log không thể lưu vĩnh viễn trong cơ sở dữ liệu chính. Hãy áp dụng Time-based Partitioning và lập lịch (cron job) để chuyển (archive) các partition cũ sang AWS S3 hoặc cold storage sau 3-6 tháng, và dùng `DROP PARTITION` thay vì `DELETE` để tránh overhead của VACUUM.
3. **Format Standard**: Lưu payload ở định dạng JSON/JSONB để linh hoạt khi Schema của các Entity bị thay đổi trong tương lai, nhưng không nên lạm dụng Index trên cột JSONB nếu không thật sự cần thiết để tránh chi phí ghi (Write Penalty).
4. **Dedicated Datastore**: Khi dữ liệu Audit Log đạt mốc hàng Terabytes, hãy di chuyển tải (workload) ra khỏi PostgreSQL sang các Time-Series Database hoặc OLAP như Elasticsearch, ClickHouse.
