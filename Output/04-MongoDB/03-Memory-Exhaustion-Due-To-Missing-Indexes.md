# 03. Memory Exhaustion Due To Missing Indexes

## 1. Problem Context (Bối cảnh Vấn đề)
Trong hệ cơ sở dữ liệu MongoDB, khi thực hiện truy vấn trên các collection chứa lượng dữ liệu lớn (hàng triệu documents) kết hợp với các thao tác sắp xếp (sort) hoặc nhóm (group) mà không có chỉ mục (index) hỗ trợ, hệ thống thường đối mặt với tình trạng cạn kiệt bộ nhớ (Memory Exhaustion). Vấn đề này thường xảy ra ở các hệ thống có tải đọc cao, đặc biệt khi triển khai tính năng phân trang, báo cáo hoặc trích xuất dữ liệu. Hệ quả là quá trình `mongod` có thể bị hệ điều hành tắt ép buộc (OOM Killed), gây gián đoạn dịch vụ nghiêm trọng.

## 2. Problematic Code/Config
Đoạn mã sau sử dụng Mongoose (Node.js) thực hiện truy vấn lấy ra các giao dịch gần nhất nhưng thiếu cấu hình chỉ mục cho trường `createdAt`.

```javascript
// Schema definition without index on createdAt
const transactionSchema = new mongoose.Schema({
    userId: { type: mongoose.Schema.Types.ObjectId, index: true },
    amount: Number,
    type: String,
    createdAt: { type: Date, default: Date.now }
});

const Transaction = mongoose.model('Transaction', transactionSchema);

// Problematic Query: Sorting by createdAt without an index
async function getRecentTransactions(userId) {
    return await Transaction.find({ userId: userId })
        .sort({ createdAt: -1 })
        .limit(50);
}
```

## 3. Root Cause Analysis
Theo cơ chế hoạt động của MongoDB, khi một thao tác sắp xếp (`sort()`) không thể sử dụng bất kỳ chỉ mục nào, cơ sở dữ liệu buộc phải thực hiện sắp xếp trên bộ nhớ (In-memory Sort). 

- **Quét toàn bộ dữ liệu (Full Collection Scan)**: Nếu không có index, MongoDB sẽ phải tải toàn bộ các document thỏa mãn điều kiện `find` từ đĩa vào bộ đệm (WiredTiger Cache) hoặc RAM, đẩy các dữ liệu đang được cache (hot data) ra ngoài (Cache Eviction), làm suy giảm hiệu năng tổng thể.
- **Giới hạn bộ nhớ sắp xếp (Sort Memory Limit)**: Mặc định, MongoDB giới hạn bộ nhớ cho thao tác in-memory sort là 100MB (hoặc 32MB ở các phiên bản cũ). Nếu kích thước dữ liệu cần sắp xếp vượt quá giới hạn này, MongoDB sẽ ném ra lỗi `Executor error: OperationFailed: Sort operation used more than the maximum 33554432 bytes of RAM`.
- Nếu tải hệ thống đủ lớn với nhiều truy vấn in-memory sort diễn ra đồng thời, việc tiêu thụ bộ nhớ tăng đột biến có thể dẫn tới cạn kiệt tổng dung lượng RAM của máy chủ, khiến tiến trình OOM Killer của Linux kích hoạt và kill quá trình `mongod`.

## 4. Proposed Solutions
- **Giải pháp 1: Tạo Compound Index hỗ trợ tìm kiếm và sắp xếp**. Đây là giải pháp triệt để nhất, giúp MongoDB lấy dữ liệu đã được sắp xếp sẵn trên cây B-Tree.
- **Giải pháp 2: Sử dụng `allowDiskUse`**. Cho phép MongoDB sử dụng không gian đĩa tạm thời để sắp xếp dữ liệu thay vì lưu hoàn toàn trong bộ nhớ.
- **Giải pháp 3: Giới hạn tập dữ liệu truy vấn (Projection)**. Chỉ trả về các trường cần thiết để giảm thiểu dung lượng RAM bị chiếm dụng khi buộc phải in-memory sort.

## 5. Solution Implementation
Giải pháp tối ưu và triệt để nhất là tạo Compound Index dựa trên quy tắc **ESR (Equality, Sort, Range)**.
Ở đây, `userId` là điều kiện bằng (Equality), và `createdAt` là điều kiện sắp xếp (Sort).

```javascript
// 1. Cập nhật Schema: Thêm Compound Index (userId: 1, createdAt: -1)
const transactionSchema = new mongoose.Schema({
    userId: { type: mongoose.Schema.Types.ObjectId },
    amount: Number,
    type: String,
    createdAt: { type: Date, default: Date.now }
});

// Tạo Compound Index tuân thủ nguyên tắc ESR
transactionSchema.index({ userId: 1, createdAt: -1 });

const Transaction = mongoose.model('Transaction', transactionSchema);

// 2. Truy vấn an toàn và hiệu suất cao
async function getRecentTransactions(userId) {
    return await Transaction.find({ userId: userId })
        .sort({ createdAt: -1 })
        .limit(50)
        // Lấy thông tin plan để đảm bảo index đang được sử dụng (IXSCAN)
        .explain("executionStats");
}
```

Nếu bắt buộc phải xử lý một aggregation lớn và vượt bộ nhớ không thể giải quyết bằng index, sử dụng `allowDiskUse`:
```javascript
async function getLargeReport() {
    return await Transaction.aggregate([
        { $match: { type: "PAYMENT" } },
        { $sort: { amount: -1 } }
    ]).allowDiskUse(true);
}
```

## 6. Trade-offs (Ưu/Nhược điểm)

| Giải pháp | Ưu điểm | Nhược điểm |
| --- | --- | --- |
| **Tạo Compound Index (ESR)** | Loại bỏ hoàn toàn in-memory sort. Cực kỳ nhanh. Giảm tải CPU và RAM. | Tốn thêm dung lượng lưu trữ trên đĩa đệm. Gây thêm độ trễ nhẹ khi Write/Update document. |
| **Sử dụng `allowDiskUse`** | Tránh lỗi giới hạn RAM 100MB cho sort. Không cần thay đổi cấu trúc bảng. | Hiệu năng rất chậm vì phải thực hiện thao tác I/O trên đĩa. Không khắc phục được việc CPU/RAM quá tải khi quét dữ liệu. |
| **Projection (Chỉ lấy field cần thiết)** | Dễ thực hiện, giảm lượng RAM bị tiêu thụ xuống đáng kể. | Vẫn dính In-memory sort. Chỉ trì hoãn được lỗi khi dữ liệu phình to hơn. |

## 7. Best Practices (Thực hành chuẩn)
- **Luôn tuân thủ quy tắc ESR**: Khi thiết kế Index trong MongoDB, thứ tự các trường phải là **E**quality (Điều kiện khớp hoàn toàn) -> **S**ort (Điều kiện sắp xếp) -> **R**ange (Điều kiện khoảng như `$gt`, `$lt`).
- **Sử dụng `explain()` để phân tích truy vấn**: Bất kỳ truy vấn nào có hàm `sort()` đều cần chạy kèm `explain()` trên môi trường Staging/Dev để đảm bảo cột `winningPlan.stage` không xuất hiện `SORT` (nghĩa là in-memory sort) mà phải là `FETCH` kèm `IXSCAN`.
- **Cấu hình Alerting cho Slow Queries**: Thiết lập cảnh báo trong MongoDB Atlas hoặc Prometheus/Grafana cho các thao tác vượt quá ngưỡng thời gian cấu hình (`slowOpThresholdMs` mặc định là 100ms) để sớm phát hiện các truy vấn lọt qua index.
