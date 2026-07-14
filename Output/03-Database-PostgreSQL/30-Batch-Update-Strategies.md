# Chapter 30: Batch Update Strategies trong PostgreSQL

## 1. Problem Context (Bối cảnh Vấn đề)
Trong các hệ thống Enterprise, việc cập nhật một lượng lớn bản ghi (hàng nghìn đến hàng triệu dòng) là một yêu cầu phổ biến (ví dụ: cập nhật trạng thái đơn hàng cuối ngày, đồng bộ hóa dữ liệu tồn kho, áp dụng chiết khấu hàng loạt). Khi các lập trình viên sử dụng các ORM framework (như Hibernate/JPA) hoặc thực hiện các vòng lặp để cập nhật từng bản ghi một trong cơ sở dữ liệu PostgreSQL, hệ thống sẽ gặp phải tình trạng suy giảm hiệu suất nghiêm trọng. Quá trình cập nhật tốn quá nhiều thời gian, làm cạn kiệt connection pool, tăng tải I/O và có thể gây ra hiện tượng khóa (lock) kéo dài dẫn đến deadlock hoặc timeout cho các giao dịch khác.

## 2. Problematic Code/Config
Đoạn code Java/Spring Boot sử dụng vòng lặp để cập nhật từng dòng dữ liệu (N+1 Update Problem):

```java
@Service
public class ProductService {
    @Autowired
    private ProductRepository productRepository;

    @Transactional
    public void updatePrices(List<ProductUpdateDto> updates) {
        for (ProductUpdateDto update : updates) {
            // Thực thi 1 câu lệnh SELECT và 1 câu lệnh UPDATE cho mỗi phần tử
            Product product = productRepository.findById(update.getId())
                .orElseThrow(() -> new EntityNotFoundException("Product not found"));
            product.setPrice(update.getNewPrice());
            productRepository.save(product);
        }
    }
}
```

Tương ứng với các câu lệnh SQL được sinh ra:
```sql
UPDATE products SET price = 150 WHERE id = 1;
UPDATE products SET price = 200 WHERE id = 2;
UPDATE products SET price = 180 WHERE id = 3;
-- Hàng ngàn câu lệnh UPDATE riêng biệt...
```

## 3. Root Cause Analysis
- **Network Latency (Độ trễ mạng):** Mỗi câu lệnh `UPDATE` đơn lẻ phải chịu chi phí trễ mạng (round-trip time - RTT) giữa Application Server và Database Server. Hàng ngàn câu lệnh dẫn đến hàng ngàn RTT.
- **Transaction Overhead:** Mặc dù Spring bao bọc trong một `@Transactional`, PostgreSQL vẫn phải parse, plan và thực thi hàng ngàn câu lệnh riêng lẻ.
- **WAL (Write-Ahead Logging) Amplification:** Mỗi câu lệnh UPDATE sinh ra các bản ghi WAL riêng biệt (hoặc ít nhất là gây ra I/O liên tục), làm tăng khối lượng dữ liệu ghi xuống đĩa cứng.
- **MVCC Bloat:** PostgreSQL sử dụng kiến trúc Multi-Version Concurrency Control (MVCC), mỗi lần cập nhật sẽ tạo ra một phiên bản tuple (row) mới và đánh dấu tuple cũ là dead (cần được dọn dẹp bởi VACUUM). Cập nhật rời rạc từng bản ghi gây ra số lượng lớn dead tuples rải rác.
- **Connection Pool Exhaustion:** Vòng lặp mất thời gian dài để hoàn thành, giữ connection database không cho các luồng (thread) khác sử dụng.

## 4. Proposed Solutions
1. **Sử dụng Hibernate Batch Processing:** Cấu hình JDBC batching trong Spring Boot để gộp các câu lệnh lại với nhau.
2. **Sử dụng câu lệnh `UPDATE ... FROM ...` (PostgreSQL specific):** Truyền dữ liệu vào dưới dạng một bảng tạm (UNNEST hoặc VALUES) và thực hiện JOIN với bảng chính để cập nhật một lần.
3. **Sử dụng `INSERT ... ON CONFLICT DO UPDATE` (Upsert):** Tận dụng tính năng upsert để cập nhật hàng loạt các bản ghi.
4. **Sử dụng Temp Table & `COPY`:** Nạp dữ liệu vào bảng tạm bằng lệnh `COPY` (nhanh nhất trong PostgreSQL) sau đó thực hiện lệnh `UPDATE` nối từ bảng tạm.

## 5. Solution Implementation
Giải pháp tối ưu và hiệu suất cao nhất trong PostgreSQL là sử dụng `UPDATE ... FROM (VALUES ...)` bằng Native Query hoặc JdbcTemplate.

**Cách 1: Sử dụng JdbcTemplate với Batch Update (Mức độ phổ biến cao)**
```java
@Repository
public class ProductBatchRepository {
    @Autowired
    private JdbcTemplate jdbcTemplate;

    @Transactional
    public void batchUpdatePrices(List<ProductUpdateDto> updates) {
        String sql = "UPDATE products SET price = ? WHERE id = ?";
        
        jdbcTemplate.batchUpdate(sql, new BatchPreparedStatementSetter() {
            @Override
            public void setValues(PreparedStatement ps, int i) throws SQLException {
                ProductUpdateDto update = updates.get(i);
                ps.setBigDecimal(1, update.getNewPrice());
                ps.setLong(2, update.getId());
            }

            @Override
            public int getBatchSize() {
                return updates.size();
            }
        });
    }
}
```
*Lưu ý: Cần cấu hình `reWriteBatchedInserts=true` trong chuỗi kết nối JDBC của PostgreSQL.*

**Cách 2: Sử dụng `UPDATE ... FROM (UNNEST ...)` (Hiệu suất cực cao cho PostgreSQL)**
Tránh giới hạn số lượng tham số JDBC bằng cách truyền mảng (Array).
```java
@Repository
public class ProductFastBatchRepository {
    @Autowired
    private JdbcTemplate jdbcTemplate;

    @Transactional
    public void fastBatchUpdatePrices(List<Long> ids, List<BigDecimal> prices) {
        String sql = """
            UPDATE products p
            SET price = data.new_price
            FROM (
                SELECT unnest(?::bigint[]) as id, unnest(?::numeric[]) as new_price
            ) AS data
            WHERE p.id = data.id
            """;
        
        jdbcTemplate.update(connection -> {
            PreparedStatement ps = connection.prepareStatement(sql);
            Array idArray = connection.createArrayOf("bigint", ids.toArray());
            Array priceArray = connection.createArrayOf("numeric", prices.toArray());
            ps.setArray(1, idArray);
            ps.setArray(2, priceArray);
            return ps;
        });
    }
}
```

## 6. Trade-offs (Ưu/Nhược điểm)

| Chiến lược | Ưu điểm | Nhược điểm | Use Case Phù hợp |
|------------|---------|------------|------------------|
| **Vòng lặp (N+1)** | Dễ code, tận dụng được bộ đệm L1 của ORM. | Hiệu suất cực tệ, quá tải I/O và Network. | Số lượng cực nhỏ (< 10 records). |
| **JDBC Batch Update** | Đơn giản, chuẩn bị sẵn framework, độc lập CSDL. | Phụ thuộc driver, vẫn tốn nhiều câu lệnh nội bộ. | Cập nhật vừa phải (vài trăm đến vài ngàn bản ghi). |
| **`UPDATE ... FROM UNNEST`** | Cực nhanh, chỉ 1 network round-trip, tiết kiệm bộ nhớ. | Phụ thuộc hoàn toàn vào PostgreSQL (Native SQL), thao tác mảng phức tạp. | Bulk update cực lớn (hàng trăm nghìn bản ghi). |
| **Temp Table + COPY** | Nhanh nhất có thể trên PostgreSQL. | Phức tạp trong việc setup transaction và vòng đời Temp Table. | Di chuyển/Cập nhật dữ liệu khổng lồ (vài triệu bản ghi) qua cronjob. |

## 7. Best Practices (Thực hành chuẩn)
1. **Sử dụng `UNNEST` hoặc `VALUES` cho PostgreSQL:** Với dữ liệu > 1,000 bản ghi, luôn ưu tiên sử dụng mệnh đề `FROM` cùng với mảng (Array) thay vì JDBC Batch truyền thống. Nó loại bỏ hoàn toàn chi phí chuẩn bị hàng ngàn tham số.
2. **Kích hoạt `reWriteBatchedInserts=true`:** Bắt buộc phải có cờ này trong JDBC URL nếu dùng Spring Data JPA / Hibernate Batching (`jdbc:postgresql://localhost:5432/db?reWriteBatchedInserts=true`).
3. **Chunking / Pagination:** Đừng gộp 1 triệu dòng vào 1 batch. Hãy chia nhỏ (chunk) thành các lô từ `5,000` đến `10,000` dòng/batch để tránh quá tải bộ nhớ RAM (OutOfMemory) trên Application và tránh việc giữ Lock quá lớn ở Database (gây chậm các Transaction khác).
4. **Vô hiệu hóa Auto-Commit:** Đảm bảo `auto-commit` được đặt thành `false` trước khi chạy batch (điều kiện tự nhiên nếu chạy trong một `@Transactional`).
5. **Cân nhắc Deadlocks:** Nếu cập nhật hàng loạt một bảng, hãy SẮP XẾP các record theo thứ tự tăng dần của Khóa chính (Primary Key) trước khi update. Nếu ứng dụng X update ID (1,2) và ứng dụng Y update ID (2,1) đồng thời, deadlock chắc chắn sẽ xảy ra.
