# Chương 7: MongoDB Bucket Pattern

## 1. Problem Context (Bối cảnh Vấn đề)
Trong các hệ thống lưu trữ dữ liệu chuỗi thời gian (time-series), nhật ký hệ thống (system logs), dữ liệu thiết bị IoT, hoặc danh sách tin nhắn/bình luận, một thiết kế phổ biến nhưng sai lầm là nhúng (embed) toàn bộ bản ghi con vào trong một tài liệu cha duy nhất (mảng không giới hạn - unbounded array). Khi hệ thống liên tục ghi dữ liệu mới theo thời gian, kích thước của mảng trong tài liệu ngày càng tăng, có khả năng vượt quá giới hạn 16MB của BSON document trong MongoDB.

## 2. Problematic Code/Config
Mô hình dữ liệu sai lầm (Unbounded Array Anti-pattern):

```json
{
  "_id": ObjectId("64abcd..."),
  "sensor_id": "sensor_101",
  "location": "Factory_A",
  "readings": [
    { "timestamp": ISODate("2023-01-01T00:00:00Z"), "temperature": 25.4 },
    { "timestamp": ISODate("2023-01-01T00:01:00Z"), "temperature": 25.5 }
    // Mảng này sẽ mở rộng vô hạn theo thời gian
  ]
}
```

## 3. Root Cause Analysis
- **Document Size Limit**: MongoDB giới hạn kích thước mỗi BSON document ở mức 16MB. Mảng `readings` mở rộng không kiểm soát sẽ nhanh chóng chạm ngưỡng này, dẫn đến lỗi hệ thống `BSONObjectTooLarge`.
- **Performance Degradation**: Quá trình cập nhật (push) vào một mảng lớn đòi hỏi MongoDB phải di chuyển document trên đĩa nếu không còn đủ dung lượng lân cận (trong engine cũ) hoặc tốn kém bộ nhớ/CPU để deserialize/serialize các document lớn. Việc cập nhật liên tục làm giảm hiệu suất ghi một cách đáng kể.
- **Index Overhead**: Việc tạo index trên mảng chứa hàng triệu phần tử sẽ làm lãng phí không gian bộ nhớ và làm chậm tiến trình ghi.
- **Network I/O Inefficiency**: Khi chỉ cần lấy vài điểm dữ liệu mới nhất, việc truy vấn document sẽ trả về toàn bộ mảng khổng lồ, tiêu tốn băng thông mạng và RAM của máy chủ ứng dụng.

## 4. Proposed Solutions
- **Giải pháp 1: Tham chiếu 1-N (One-to-Many Relationship)**: Tách mỗi điểm dữ liệu thành một document riêng biệt trong collection khác, đánh chỉ mục trên thuộc tính liên kết.
- **Giải pháp 2: Bucket Pattern**: Gom nhóm dữ liệu (bucketing) thành các khoảng thời gian hoặc số lượng bản ghi cố định trong một document cha, ngăn ngừa việc mảng mở rộng vô hạn.

## 5. Solution Implementation
Áp dụng **Bucket Pattern** kết hợp với **Pre-aggregation** để gom nhóm dữ liệu theo ngày.

Cấu trúc Schema (Bucket theo Ngày):

```json
{
  "_id": ObjectId("..."),
  "sensor_id": "sensor_101",
  "start_date": ISODate("2023-01-01T00:00:00Z"),
  "end_date": ISODate("2023-01-01T23:59:59Z"),
  "transaction_count": 1440,
  "sum_temperature": 36720.5,
  "readings": [
    { "timestamp": ISODate("2023-01-01T00:00:00Z"), "temperature": 25.4 }
    // Tối đa 1440 bản ghi (nếu ghi 1 phút/lần)
  ]
}
```

Mã Java/Spring Boot thực thi việc cập nhật (upsert) sử dụng Bucket Pattern:

```java
@Repository
public class SensorReadingRepository {
    
    @Autowired
    private MongoTemplate mongoTemplate;

    public void insertReading(String sensorId, Date timestamp, double temperature) {
        // Gom nhóm theo ngày
        LocalDate date = timestamp.toInstant().atZone(ZoneId.of("UTC")).toLocalDate();
        Date startDate = Date.from(date.atStartOfDay(ZoneId.of("UTC")).toInstant());
        Date endDate = Date.from(date.plusDays(1).atStartOfDay(ZoneId.of("UTC")).toInstant());

        // Tìm bucket chưa đầy hoặc tạo mới
        Query query = new Query(Criteria.where("sensor_id").is(sensorId)
                .and("start_date").is(startDate)
                .and("transaction_count").lt(1440)); 

        Update update = new Update()
                .setOnInsert("sensor_id", sensorId)
                .setOnInsert("start_date", startDate)
                .setOnInsert("end_date", endDate)
                .inc("transaction_count", 1)
                .inc("sum_temperature", temperature)
                .push("readings", new BasicDBObject("timestamp", timestamp).append("temperature", temperature));

        // Thực hiện Upsert
        mongoTemplate.upsert(query, update, "sensor_readings_bucket");
    }
}
```

## 6. Trade-offs (Ưu/Nhược điểm)

| Giải pháp | Ưu điểm | Nhược điểm |
|---|---|---|
| **Tham chiếu 1-N (One document per reading)** | Dễ triển khai, dễ dàng viết query lọc từng bản ghi con. | Số lượng document cực lớn, kích thước index khổng lồ, hiệu suất phân tích (aggregation) thấp. |
| **Bucket Pattern** | Giảm đáng kể số lượng document và dung lượng index, tối ưu hóa I/O, giảm băng thông trả về khi fetch dữ liệu, thuận lợi cho tính toán tổng hợp nhanh (Pre-aggregation). | Logic mã nguồn ứng dụng phức tạp hơn (xử lý upsert, chia ranh giới bucket), việc truy vấn qua ranh giới bucket (cross-bucket query) đòi hỏi aggregation pipeline phức tạp (`$unwind`). |
| **Mảng không giới hạn (Unbounded Array)** | Dễ viết query truy xuất toàn bộ dữ liệu của một thực thể. | Dễ dính lỗi giới hạn 16MB của BSON, hệ thống suy thoái dần, lãng phí tài nguyên RAM và CPU máy chủ Database. |

## 7. Best Practices (Thực hành chuẩn)
- **Xác định ranh giới Bucket hợp lý**: Cần chia Bucket theo thời gian (giờ, ngày, tuần) hoặc giới hạn cứng dựa trên số lượng phần tử cố định (ví dụ: 1000 phần tử mỗi Bucket) để đảm bảo không vi phạm kích thước tài liệu tối đa.
- **Kết hợp với Pre-aggregation Pattern**: Lưu các giá trị đã được tổng hợp (như min, max, sum, count) ở cấp độ root document của mỗi Bucket để tăng tốc các truy vấn thống kê (ví dụ tính nhiệt độ trung bình thông qua `sum_temperature / transaction_count`).
- **Sử dụng Index tối ưu**: Đánh chỉ mục hỗn hợp (Compound Index) trên trường `sensor_id` kết hợp với `start_date` với hướng sắp xếp `{-1}` để tối ưu tốc độ đọc hoặc ghi đè dữ liệu mới nhất.
- **Sử dụng Time Series Collections (từ MongoDB 5.0)**: Đối với bài toán dữ liệu chuỗi thời gian đích thực, hãy chuyển sang dùng bảng thời gian chuyên dụng (Time Series Collections). Khung cơ sở dữ liệu sẽ tự động quản lý bucketing dưới nền hiệu quả hơn. Pattern Bucket truyền thống này vẫn cực kỳ hữu ích cho dữ liệu không mang tính thời gian liên tục (như lịch sử thay đổi phiên bản, lưu trữ comment bài báo).
