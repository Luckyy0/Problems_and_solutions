# 14-Aggregation-Pipeline-Optimization

## 1. Problem Context (Bối cảnh Vấn đề)
Trong các hệ thống phân tán sử dụng MongoDB làm database, `Aggregation Pipeline` thường được sử dụng để tổng hợp, báo cáo hoặc xử lý dữ liệu phức tạp nhiều bước.
Tuy nhiên, khi lượng dữ liệu lớn dần (lên tới hàng triệu bản ghi), các pipeline chạy bắt đầu rất chậm, gây ra hiện tượng nghẽn cổ chai (bottleneck), tiêu tốn nhiều tài nguyên CPU và RAM. Đôi khi, các thao tác này bị vượt quá giới hạn bộ nhớ cấp phát cố định (100MB cho một in-memory stage) dẫn đến lỗi hệ thống nghiêm trọng như `Sort exceeded memory limit` hoặc quá tải.

## 2. Problematic Code/Config
Đoạn mã dưới đây là một lỗi cực kỳ phổ biến: Đặt các stage lọc, sắp xếp, và join sai vị trí, làm mất index và buộc database phải quét toàn bộ collection (COLLSCAN).

```javascript
db.orders.aggregate([
  // Sai lầm 1: Sort trên toàn bộ dữ liệu trước khi Match
  { $sort: { createdAt: -1 } },
  
  // Sai lầm 2: Match ở sau Sort, không tận dụng index tốt
  { $match: { status: "PAID" } },
  
  // Sai lầm 3: Lookup toàn bộ các bản ghi, kể cả bản ghi ngoài phạm vi phân trang
  {
    $lookup: {
      from: "users",
      localField: "userId",
      foreignField: "_id",
      as: "userDetails"
    }
  },
  { $unwind: "$userDetails" },
  { $match: { "userDetails.active": true } },
  
  { $project: { _id: 1, totalAmount: 1, "userDetails.name": 1 } },
  
  // Sai lầm 4: Skip & Limit sau cùng
  { $skip: 0 },
  { $limit: 10 }
])
```

## 3. Root Cause Analysis
- **Sai thứ tự Stage (Stage Ordering)**: MongoDB chỉ có thể tận dụng index nếu các thao tác lọc (`$match`) hoặc sắp xếp (`$sort`) nằm ở ngay đầu pipeline. Việc đặt `$sort` trước `$match` khiến database phải thực hiện In-Memory Sort cho toàn bộ collection (tốn kém RAM và CPU) trước khi thực hiện lọc dữ liệu.
- **Thực hiện `$lookup` trước Pagination (`$skip`/`$limit`)**: Pipeline join (lookup) toàn tập dữ liệu, cả những user không active hoặc các order nằm ngoài scope trang đang xem. Việc này dẫn đến chi phí thực thi IO khổng lồ do phải sinh ra lượng document trung gian rất lớn trong bộ nhớ.
- **Giới hạn bộ nhớ 100MB**: Các phép toán in-memory như `$sort`, `$group` bị giới hạn phần cứng là 100MB RAM cho mỗi stage. Nếu tập dữ liệu truyền vào pipeline stage quá lớn và không có cờ `allowDiskUse: true`, truy vấn sẽ bị abort, gây gián đoạn application.

## 4. Proposed Solutions
1. **Pipeline Push-down**: Đẩy các stage `$match`, `$sort` lên đầu pipeline để lọc bớt dữ liệu rác, tối thiểu hóa khối lượng document đổ xuống các stage phía sau.
2. **ESR Indexing (Equality, Sort, Range)**: Xây dựng composite index bám sát quy tắc ESR để hỗ trợ cả `$match` (Equality) và `$sort` (Sort) đi liền nhau nhằm tránh In-Memory Sort hoàn toàn.
3. **Late Lookup (Join muộn)**: Áp dụng các stage Pagination (`$skip` và `$limit`) TRƯỚC khi thực hiện `$lookup`. Chúng ta chỉ Join dữ liệu cho những items sẽ được đẩy về client.
4. **Sử dụng Materialized Views**: Cho các báo cáo OLAP phức tạp, sử dụng stage `$merge` hoặc `$out` chạy định kỳ để lưu kết quả ra một collection phụ thay vì tính toán thời gian thực (real-time).

## 5. Solution Implementation
Đoạn cấu hình MongoDB dưới đây khắc phục triệt để bài toán về độ trễ và tải tài nguyên.

```javascript
// 1. Tạo Composite Index theo quy tắc ESR 
// Equality: status, Sort: createdAt
db.orders.createIndex({ status: 1, createdAt: -1 });
db.users.createIndex({ _id: 1, active: 1 });

// 2. Query tối ưu Enterprise
db.orders.aggregate([
  // Step 1: Filter Early. Đẩy $match lên trên cùng. (Tận dụng Equality Index)
  { $match: { status: "PAID" } },
  
  // Step 2: Sort ngay sau Match. (Tận dụng Sort Index, tránh in-memory sort)
  { $sort: { createdAt: -1 } },
  
  // Step 3: Pagination TRƯỚC lookup. Thu hẹp tập dữ liệu xuống tối đa 10 bản ghi.
  { $skip: 0 },
  { $limit: 10 },
  
  // Step 4: Late Lookup. Chỉ join những users thuộc 10 bản ghi ở trên.
  {
    $lookup: {
      from: "users",
      localField: "userId",
      foreignField: "_id",
      // Sub-pipeline trong lookup để lọc dữ liệu trực tiếp trong collection bị join
      pipeline: [
        { $match: { active: true } },
        { $project: { name: 1 } }
      ],
      as: "userDetails"
    }
  },
  
  // Step 5: Unwind (Dùng preserveNullAndEmptyArrays để tránh mất data nếu không match user)
  { $unwind: { path: "$userDetails", preserveNullAndEmptyArrays: false } },
  
  // Step 6: Lấy các properties cần thiết để giảm thiểu network payload
  { $project: { _id: 1, totalAmount: 1, "userDetails.name": 1 } }
], {
  // Chỉ nên bật `allowDiskUse` cho batch processing/background jobs.
  allowDiskUse: false
})
```

## 6. Trade-offs (Ưu/Nhược điểm)

| Giải pháp | Ưu điểm (Pros) | Nhược điểm (Cons) | Use Case (Khi nào dùng) |
| --- | --- | --- | --- |
| **Pipeline Push-down & ESR Index** | Tối đa hóa TPS. Giảm thiểu I/O và RAM. Vượt qua lỗi 100MB một cách tự nhiên. | Yêu cầu phải hiểu rõ bản chất query để tạo Composite Index chính xác. | Mọi query aggregation có tính chất filter và sort dữ liệu lớn. |
| **Late Lookup (Pagination First)** | Tốc độ load cực lẹ, tiết kiệm RAM. Lượng document trung gian cực kỳ nhỏ. | Nếu logic business lọc dữ liệu dựa trên property của collection được join (vd lọc `$userDetails.age > 18`), skip/limit sẽ sai kết quả trang. | Phân trang danh sách với các điều kiện nằm gọn ở bảng gốc. |
| **Bật allowDiskUse: true** | Cứu hệ thống không bị crash/abort truy vấn khi in-memory sort quá nặng. | Gây độ trễ I/O đĩa trầm trọng, ảnh hưởng performance tổng thể database. | Chỉ dùng cho tác vụ Export, Data Migration, Nightly Batch Processing. |

## 7. Best Practices (Thực hành chuẩn)
- **Match Early, Match Often**: Một nguyên tắc bất di bất dịch, hãy lọc dữ liệu ngay khi bắt đầu. Điều này thu hẹp luồng stream data đi qua các node trong cụm Replica Set.
- **Tuân thủ quy tắc lập Index ESR**: Với truy vấn phối hợp lọc và sắp xếp, `Equality` (dữ liệu truy vấn bằng) phải đứng đầu, tiếp theo là `Sort` (sắp xếp), và cuối cùng là `Range` (lớn hơn, nhỏ hơn). 
- **Phân tích với `explain("executionStats")`**: Đừng bao giờ đoán mò hiệu năng pipeline. Luôn chèn `explain` để giám sát xem database engine có tận dụng `IXSCAN` thay vì `COLLSCAN` hay không, lượng keys/documents examined là bao nhiêu.
- **Loại bỏ `$unwind` dư thừa**: Thay vì dùng array `$unwind` theo mô hình truyền thống (tạo Cartesian product tạm thời), từ MongoDB 3.6+ hãy sử dụng biến thể `pipeline` ngay bên trong `$lookup` để tiền xử lý.
