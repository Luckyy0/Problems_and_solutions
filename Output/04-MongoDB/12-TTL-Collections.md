# 12. MongoDB TTL Collections: Quá tải I/O và Độ trễ xóa dữ liệu

## 1. Problem Context (Bối cảnh Vấn đề)
Sử dụng cơ chế TTL (Time-To-Live) index trong MongoDB là cách phổ biến để tự động xóa các dữ liệu có vòng đời ngắn như user session, mã OTP, log hệ thống, hoặc event data. Tuy nhiên, khi hệ thống đạt ngưỡng truy cập cao (high-traffic), số lượng bản ghi cần xóa tại cùng một thời điểm tăng vọt (hàng triệu document mỗi giờ). Lúc này, database bắt đầu gặp hiện tượng tăng đột biến I/O (I/O spikes), CPU tăng cao mỗi phút, đồng thời quá trình xóa bị chậm trễ (TTL lag). Hậu quả là dữ liệu "đã hết hạn" vẫn tiếp tục tồn tại và làm truy vấn bị sai lệch.

## 2. Problematic Code/Config
Cách cấu hình TTL Index cơ bản dẫn đến rủi ro về hiệu suất khi xử lý lượng lớn dữ liệu:

```javascript
// Tạo collection để lưu log truy cập
db.access_logs.insertMany([
  { userId: "u123", action: "LOGIN", createdAt: new Date() },
  // ... hàng triệu bản ghi khác
]);

// Tạo TTL Index để tự động xóa log sau 24 giờ (86400 giây)
db.access_logs.createIndex(
    { "createdAt": 1 },
    { expireAfterSeconds: 86400 }
);
```
Khi hàng triệu lượt login xảy ra cùng một thời điểm hôm nay, đúng 24h sau, ngần ấy document sẽ "đến hạn" bị xóa gần như cùng lúc.

## 3. Root Cause Analysis
- **Cơ chế hoạt động của Background Thread:** TTL process trong MongoDB là một background thread chạy định kỳ mỗi 60 giây. Nó sẽ quét các TTL index để tìm những document hết hạn và tiến hành xóa. Nếu số lượng document hết hạn quá lớn, việc xóa có thể kéo dài vượt quá chu kỳ 60 giây, gây ra sự tích tụ và lag. Document không biến mất chính xác ở mili-giây nó hết hạn.
- **Áp lực lên Oplog và Replication Lag:** Việc xóa bằng TTL bản chất là các lệnh `delete` đơn lẻ chạy dưới nền. Mỗi document bị xóa sẽ sinh ra một record trong Oplog để đồng bộ sang các Secondary nodes. Hàng triệu thao tác delete sẽ tạo ra lượng lớn Oplog, làm ngập băng thông mạng và gây ra `Replication Lag` nghiêm trọng, ảnh hưởng đến Data Consistency trong Replica Set.
- **Không giải phóng dung lượng ngay lập tức (Storage Fragmentation):** WiredTiger storage engine không trả lại dung lượng đĩa ngay lập tức cho hệ điều hành khi document bị xóa, mà chỉ đánh dấu là "free space" để dùng lại sau này, dẫn đến phân mảnh ổ đĩa (fragmentation).

## 4. Proposed Solutions
1. **Chuyển đổi sang Time Series Collections (Khuyến nghị cho MongoDB >= 5.0):** Tối ưu hóa cấu trúc lưu trữ và tự động xóa một cách hiệu quả hơn cho dữ liệu chuỗi thời gian.
2. **Collection/Database Per Day/Month (Partitioning & Dropping):** Tạo collection riêng rẽ theo từng khoảng thời gian (ví dụ: `logs_2023_10_20`) và xóa nguyên cả collection (`drop()`) thay vì xóa từng document.
3. **Custom Batch Deletion Job:** Xóa TTL index và tự triển khai một cronjob chạy ở tầng Application, sử dụng `deleteMany` kết hợp giới hạn số lượng (`limit`) để dàn đều áp lực I/O.

## 5. Solution Implementation
**Giải pháp 1: Sử dụng Time Series Collection (Tối ưu nhất cho Logs/Events)**
Từ MongoDB 5.0, Time Series Collections nhóm các data point theo khối (buckets), giúp nén dữ liệu tốt hơn và xử lý hết hạn (expiration) hiệu quả hơn rất nhiều so với index thông thường.

```javascript
// Tạo Time Series Collection tự động xóa data sau 24h (86400 giây)
db.createCollection(
    "access_logs_ts",
    {
       timeseries: {
          timeField: "createdAt",    // Field thời gian
          metaField: "action",       // Field phân loại dữ liệu (metadata)
          granularity: "seconds"     // Độ phân giải thời gian
       },
       expireAfterSeconds: 86400
    }
);

// Insert dữ liệu tương tự như thông thường
db.access_logs_ts.insertOne({
    createdAt: new ISODate(),
    action: "LOGIN",
    userId: "u123"
});
```

**Giải pháp 2: Data Bucketing và Dropping Collection (Dùng cho MongoDB cũ hoặc dữ liệu siêu lớn)**
```javascript
// Thay vì lưu tất cả vào 'access_logs', tạo collection theo ngày
const collectionName = `access_logs_${new Date().toISOString().split('T')[0].replace(/-/g, '')}`; // vd: access_logs_20231020

db.getCollection(collectionName).insertOne({
    createdAt: new ISODate(),
    action: "LOGIN",
    userId: "u123"
});

// Chạy cronjob hàng ngày để drop các collection cũ hơn 30 ngày
// Lệnh drop siêu nhẹ, không tạo delete Oplog cho từng record và giải phóng disk space ngay lập tức.
db.getCollection("access_logs_20230920").drop();
```

## 6. Trade-offs (Ưu/Nhược điểm)

| Giải pháp | Ưu điểm (Pros) | Nhược điểm (Cons) | Use Case Lý tưởng |
|---|---|---|---|
| **Standard TTL Index** | Cấu hình đơn giản nhất, native support. | CPU I/O spikes, replication lag lớn, dọn dẹp không chuẩn giờ. | Dữ liệu hết hạn thưa thớt, lưu lượng thấp (OTP, User Sessions). |
| **Time Series Collections** | Nén đĩa cứng rất tốt, xử lý xóa tối ưu hơn, giảm kích thước Oplog. | Giới hạn về update/delete các document lẻ bên trong. Chỉ hỗ trợ bản >= 5.0. | Logs, Event tracking, IoT Sensor data. |
| **Collection Dropping** | Giải phóng disk space ngay lập tức, hoàn toàn không bị replication lag. | Cần tự quản lý logic định tuyến ghi/đọc theo tên collection. Truy vấn xuyên ngày phức tạp. | Báo cáo theo ngày, Logs khổng lồ (hàng tỷ record/ngày). |

## 7. Best Practices (Thực hành chuẩn)
- **Tuyệt đối không dùng TTL Index cho Log Data khối lượng lớn:** Hệ lụy về Replication Lag sẽ ảnh hưởng nghiêm trọng đến các tiến trình đọc/ghi trên database chính.
- **Sử dụng `drop()` thay vì `delete()`:** Trong thế giới Database phân tán, việc xóa (delete) hàng triệu dòng dữ liệu luôn tốn kém (do phải sinh Undo/Redo log, Oplog). Việc Drop toàn bộ một partition/collection luôn là cách "vứt rác" thanh lịch và tiết kiệm I/O nhất.
- **Cảnh báo độ trễ (Delay Awareness):** Khi dùng TTL Index, tầng Application của bạn phải luôn tự kiểm tra điều kiện (ví dụ `if (doc.expiredAt < now())`) sau khi fetch dữ liệu ra, vì TTL Thread của database có thể chưa kịp xóa document đó.
