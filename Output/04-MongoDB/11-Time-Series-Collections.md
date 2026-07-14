# 11-Time-Series-Collections

## 1. Problem Context (Bối cảnh Vấn đề)
Handling high-frequency time-series data, such as IoT sensor readings or financial market ticks, often leads to performance bottlenecks.
Xử lý dữ liệu chuỗi thời gian tần suất cao, chẳng hạn như chỉ số cảm biến IoT hoặc tick thị trường tài chính, thường dẫn đến các điểm nghẽn hiệu suất.
In a standard MongoDB collection, inserting thousands of documents per second creates immense storage overhead and index size bloat.
Trong một collection MongoDB tiêu chuẩn, việc chèn hàng nghìn tài liệu mỗi giây tạo ra gánh nặng lưu trữ khổng lồ và làm phình to kích thước chỉ mục (index).
When querying over time ranges, the working set quickly exceeds RAM capacity, causing severe read degradation.
Khi truy vấn qua các khoảng thời gian, tập dữ liệu làm việc (working set) nhanh chóng vượt quá dung lượng RAM, gây suy giảm nghiêm trọng hiệu suất đọc.

## 2. Problematic Code/Config
Developers typically store time-series data as flat, individual documents.
Các lập trình viên thường lưu trữ dữ liệu chuỗi thời gian dưới dạng các tài liệu đơn lẻ, phẳng.

```javascript
// Problematic structure: One document per reading
// Cấu trúc gây lỗi: Một tài liệu cho mỗi lần đọc
db.sensor_data.insertMany([
  {
    sensorId: "temp-sensor-01",
    timestamp: ISODate("2023-10-01T10:00:00Z"),
    temperature: 22.5,
    humidity: 45
  },
  {
    sensorId: "temp-sensor-01",
    timestamp: ISODate("2023-10-01T10:00:01Z"),
    temperature: 22.6,
    humidity: 45.2
  }
]);
```

This requires a compound index on `{ sensorId: 1, timestamp: -1 }` which becomes massive.
Điều này yêu cầu một chỉ mục phức hợp (compound index) trên `{ sensorId: 1, timestamp: -1 }`, thứ sẽ trở nên khổng lồ.

## 3. Root Cause Analysis
A standard collection stores each event as a fully independent BSON document with repeated field names, metadata, and ObjectIDs.
Một collection tiêu chuẩn lưu trữ mỗi sự kiện như một tài liệu BSON hoàn toàn độc lập với các tên trường, siêu dữ liệu (metadata) và ObjectIDs bị lặp lại.
This causes a high storage-to-payload ratio.
Điều này gây ra tỷ lệ lưu trữ trên dữ liệu thực tế (storage-to-payload ratio) rất cao.
Furthermore, the B-Tree index must add a new entry for every single reading, causing index fragmentation and excessive RAM usage for the working set.
Hơn nữa, chỉ mục B-Tree phải thêm một mục nhập mới cho mỗi một lần đọc, gây phân mảnh chỉ mục và sử dụng RAM quá mức cho tập dữ liệu làm việc.
When disk I/O is exhausted by continuous writes, query performance plummets.
Khi I/O của ổ đĩa bị cạn kiệt bởi các thao tác ghi liên tục, hiệu suất truy vấn giảm sút nghiêm trọng.

## 4. Proposed Solutions
- **Manual Bucketing Pattern**: Grouping multiple readings within a time window (e.g., 1 hour) into an array within a single document.
  - **Mẫu Gom nhóm Thủ công (Manual Bucketing Pattern)**: Gom nhóm nhiều lần đọc trong một khoảng thời gian (ví dụ: 1 giờ) vào một mảng bên trong một tài liệu duy nhất.
- **MongoDB Time-Series Collections (Native)**: Using MongoDB's built-in feature introduced in MongoDB 5.0, which handles bucketing automatically.
  - **Collections Chuỗi thời gian MongoDB (Mặc định)**: Sử dụng tính năng tích hợp sẵn của MongoDB được giới thiệu từ MongoDB 5.0, tự động xử lý việc gom nhóm.

## 5. Solution Implementation
The native Time-Series Collection feature is the best enterprise approach.
Tính năng Time-Series Collection mặc định là cách tiếp cận cấp doanh nghiệp tốt nhất.
It automatically buckets data under the hood while allowing you to insert and query data as if they were simple flat documents.
Nó tự động gom nhóm dữ liệu ở tầng dưới trong khi cho phép bạn chèn và truy vấn dữ liệu như thể chúng là các tài liệu phẳng đơn giản.

```javascript
// 1. Create the native Time-Series Collection
// 1. Tạo Time-Series Collection mặc định
db.createCollection("sensor_data_ts", {
  timeseries: {
    timeField: "timestamp",
    metaField: "sensorId",
    granularity: "seconds" // Choose "seconds", "minutes", or "hours" based on ingestion rate
                           // Chọn "seconds", "minutes", hoặc "hours" dựa trên tốc độ đẩy dữ liệu
  },
  expireAfterSeconds: 2592000 // Automatically delete data older than 30 days
                              // Tự động xóa dữ liệu cũ hơn 30 ngày
});

// 2. Insert data normally (MongoDB groups them into buckets internally)
// 2. Chèn dữ liệu bình thường (MongoDB nhóm chúng vào các bucket ở bên trong)
db.sensor_data_ts.insertMany([
  {
    sensorId: "temp-sensor-01",
    timestamp: ISODate("2023-10-01T10:00:00Z"),
    temperature: 22.5,
    humidity: 45
  },
  {
    sensorId: "temp-sensor-01",
    timestamp: ISODate("2023-10-01T10:00:01Z"),
    temperature: 22.6,
    humidity: 45.2
  }
]);

// 3. Query optimized for time-series data
// 3. Truy vấn được tối ưu hóa cho dữ liệu chuỗi thời gian
db.sensor_data_ts.aggregate([
  {
    $match: { sensorId: "temp-sensor-01", timestamp: { $gte: ISODate("2023-10-01T00:00:00Z") } }
  },
  {
    // Density-based downsampling
    // Lấy mẫu giảm dần dựa trên mật độ
    $group: {
      _id: {
        $dateTrunc: { date: "$timestamp", unit: "hour" }
      },
      avgTemperature: { $avg: "$temperature" },
      maxHumidity: { $max: "$humidity" }
    }
  }
]);
```

## 6. Trade-offs (Ưu/Nhược điểm)

| Feature (Tính năng) | Native Time-Series (Chuỗi thời gian Mặc định) | Manual Bucketing (Gom nhóm Thủ công) | Flat Documents (Tài liệu Phẳng) |
| :--- | :--- | :--- | :--- |
| **Storage Efficiency (Hiệu suất Lưu trữ)** | High (Cao) | High (Cao) | Low (Thấp) |
| **Developer Experience (Trải nghiệm Lập trình)**| High (Insert as flat) (Cao - Chèn dưới dạng phẳng) | Low (Requires complex logic) (Thấp - Yêu cầu logic phức tạp) | High (Cao) |
| **Update/Delete Support (Hỗ trợ Cập nhật/Xóa)**| Limited (Hạn chế) | Complex (Phức tạp) | Full (Đầy đủ) |
| **Index Size (Kích thước Chỉ mục)** | Minimal (Tối thiểu) | Minimal (Tối thiểu) | Massive (Khổng lồ) |

## 7. Best Practices (Thực hành chuẩn)
1. **Choose the Right Granularity (Chọn Độ mịn Phù hợp)**: Select `seconds`, `minutes`, or `hours` accurately based on how frequently data from the same metadata arrives.
   1. Lựa chọn chính xác `seconds`, `minutes`, hoặc `hours` dựa trên tần suất dữ liệu từ cùng một siêu dữ liệu (metadata) đến.
2. **Design the `metaField` Correctly (Thiết kế `metaField` Đúng cách)**: The `metaField` should be a unique identifier for the data source (like `sensorId` or `deviceId`), as it heavily dictates how buckets are formed.
   2. `metaField` nên là một định danh duy nhất cho nguồn dữ liệu (như `sensorId` hoặc `deviceId`), vì nó quyết định phần lớn cách các bucket được hình thành.
3. **Use Secondary Indexes Judiciously (Sử dụng Chỉ mục Phụ Cẩn trọng)**: Time-series collections automatically index `timeField` and `metaField`. Add secondary indexes only if querying extensively by other fields.
   3. Các collection chuỗi thời gian tự động tạo chỉ mục cho `timeField` và `metaField`. Chỉ thêm chỉ mục phụ nếu truy vấn chuyên sâu theo các trường khác.
4. **Leverage `expireAfterSeconds` (Tận dụng `expireAfterSeconds`)**: Always combine time-series collections with automated TTL (Time-To-Live) deletion to manage storage lifecycle natively.
   4. Luôn kết hợp các collection chuỗi thời gian với việc xóa TTL (Time-To-Live) tự động để quản lý vòng đời lưu trữ một cách mặc định.
