# 02. Poor Sharding Key Selection

## 1. Problem Context (Bối cảnh Vấn đề)
Trong các hệ thống sử dụng MongoDB làm cơ sở dữ liệu phân tán (distributed database), khi dữ liệu vượt quá khả năng xử lý của một node duy nhất, sharding (phân mảnh) là giải pháp bắt buộc. Tuy nhiên, khi hệ thống đi vào vận hành thực tế với tải (load) ngày càng tăng, thay vì tải được chia đều cho các shard, toàn bộ request đọc/ghi lại dồn vào một shard duy nhất (hiện tượng Hot Shard) hoặc quá trình truy vấn yêu cầu quét toàn bộ các shard (Scatter-Gather). Vấn đề này làm giảm nghiêm trọng hiệu năng của toàn bộ cluster và gây quá tải hệ thống, dẫn đến thời gian phản hồi (latency) tăng đột biến.

## 2. Problematic Code/Config
Khi thiết lập sharding, kỹ sư chọn `createdAt` (timestamp) làm shard key cho collection `transactions` để hỗ trợ các câu truy vấn thời gian.
```javascript
// Thiết lập Shard Key sai lầm trên trường tăng dần liên tục (Monotonically Increasing)
sh.shardCollection("finance.transactions", { "createdAt": 1 })
```

Một truy vấn sai lầm khác, chọn shard key có cardinality (số lượng giá trị phân biệt) quá thấp như `status`:
```javascript
sh.shardCollection("ecommerce.orders", { "status": 1 })
```

## 3. Root Cause Analysis
- **Monotonically Increasing Shard Key (`createdAt`, `ObjectId`, Auto-increment ID)**: Các giá trị shard key tăng dần theo thời gian. Do MongoDB phân bổ dữ liệu dựa trên phạm vi (Range-based sharding), tất cả các bản ghi mới chèn vào (write operations) sẽ rơi vào chung một chunk và được định tuyến đến cùng một shard (thường là shard có chứa chunk có giá trị max). Điều này tạo ra "Hot Shard" – một shard phải gánh 100% lượng write throughput, trong khi các shard khác hoàn toàn rảnh rỗi.
- **Low Cardinality Shard Key (`status`)**: Nếu một hệ thống chỉ có vài trạng thái (như `PENDING`, `PAID`, `CANCELLED`), số lượng chunk tối đa chỉ có thể bằng số lượng trạng thái. Nó giới hạn khả năng mở rộng của cluster (ví dụ cluster có 10 shards nhưng dữ liệu chỉ nằm ở 3 shards). Khi một trạng thái chiếm đa số dữ liệu (như `PAID`), shard chứa dữ liệu đó sẽ phình to không kiểm soát, tạo ra "Jumbo Chunk" không thể chia nhỏ (split) hay di chuyển (migrate).
- **Scatter-Gather Query**: Khi câu truy vấn không chứa Shard Key, `mongos` router phải gửi truy vấn (broadcast) đến tất cả các shard để thu thập dữ liệu, sau đó tổng hợp lại, làm tốn băng thông mạng và tài nguyên CPU một cách vô ích.

## 4. Proposed Solutions
1. **Hashed Sharding**: Sử dụng `Hashed Shard Key` cho các trường có giá trị tăng dần liên tục (như `ObjectId` hoặc timestamp) để đảm bảo dữ liệu phân bổ đồng đều qua các shard trong các tác vụ ghi (write).
2. **Compound Shard Key**: Kết hợp một trường có độ phân tán tốt (như `tenantId`, `customerId`) với một trường khác (như `createdAt`) để vừa đảm bảo phân bổ dữ liệu, vừa tối ưu cho truy vấn (read).
3. **Randomized / Computed Shard Key**: Tạo thêm một trường được tính toán bằng hàm hash hoặc số ngẫu nhiên làm shard key (trong trường hợp muốn chia đều dữ liệu bất chấp các trường khác).

## 5. Solution Implementation
**Giải pháp 1: Sử dụng Hashed Sharding**
Phù hợp nhất nếu hệ thống có lượng write rất lớn và đọc thường theo ID.
```javascript
// Tạo hashed index trước
db.transactions.createIndex({ "_id": "hashed" });

// Thiết lập sharding sử dụng Hashed Shard Key
sh.shardCollection("finance.transactions", { "_id": "hashed" });
```

**Giải pháp 2: Sử dụng Compound Shard Key**
Giải quyết bài toán vừa muốn dữ liệu phân bổ tốt vừa hỗ trợ truy vấn hiệu quả. (Ví dụ: Truy vấn các giao dịch của khách hàng theo thời gian).
```javascript
// Tạo index kết hợp
db.transactions.createIndex({ "customerId": 1, "createdAt": 1 });

// Thiết lập sharding sử dụng Compound Shard Key
sh.shardCollection("finance.transactions", { "customerId": 1, "createdAt": 1 });
```

## 6. Trade-offs (Ưu/Nhược điểm)

| Chiến lược Shard Key | Ưu điểm (Pros) | Nhược điểm (Cons) | Use Case Lý tưởng |
| --- | --- | --- | --- |
| **Range-based (createdAt)** | Truy vấn range theo thời gian rất nhanh. | Gây ra Hot Shard khi Write, khả năng mở rộng Write kém. | Hệ thống Read-heavy trên các dải dữ liệu liền kề. |
| **Hashed (_id)** | Phân bổ Write hoàn hảo trên tất cả các shard. | Truy vấn range (ví dụ: lấy dữ liệu 1 tháng) sẽ bị Scatter-Gather. | Hệ thống Write-heavy cần tối đa băng thông ghi. |
| **Compound (customerId, createdAt)** | Tối ưu hóa được cả phân mảnh dữ liệu (nhờ `customerId`) và truy vấn range (nhờ `createdAt`). | Yêu cầu phải xác định được `customerId` trong đa số các query quan trọng. Khó thay đổi sau này. | Các ứng dụng SaaS nhiều Tenant hoặc ứng dụng hướng người dùng cá nhân. |

## 7. Best Practices (Thực hành chuẩn)
- **Chọn Shard Key dựa trên truy vấn (Query Pattern)**: Luôn khảo sát các câu query quan trọng nhất (chiếm phần lớn tải) và đảm bảo Shard Key nằm trong các query đó để cho phép `Targeted Queries` (truy vấn định tuyến thẳng đến shard cần thiết).
- **Kiểm tra Cardinality**: Shard Key phải có đủ giá trị phân biệt để mở rộng theo thời gian. Đừng bao giờ chọn những trường như boolean, Enum ít trạng thái, hoặc `country_code` nếu người dùng tập trung ở một vài quốc gia.
- **Tránh "Jumbo Chunks"**: Jumbo chunks là những chunk lớn hơn kích thước tối đa và không thể tách nhỏ do mọi document trong chunk đó có cùng một giá trị shard key. Luôn bổ sung thêm một trường khác làm hậu tố vào shard key nếu nghi ngờ có sự trùng lặp giá trị lớn.
- **Không thay đổi Shard Key sau khi thiết lập**: Bắt đầu từ MongoDB 4.4 và 5.0, mặc dù có thể tinh chỉnh lại shard key (Refine Shard Key), nhưng thao tác này rất tốn kém và nguy hiểm. Hãy thiết kế shard key kỹ lưỡng trên giấy trước khi chạy lệnh.
