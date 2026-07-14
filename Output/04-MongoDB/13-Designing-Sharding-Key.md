# 13. Thiết kế Sharding Key trong MongoDB (Designing Sharding Key)

## 1. Bối cảnh Vấn đề (Problem Context)
Trong một hệ thống MongoDB phân tán quy mô lớn (enterprise-scale), dữ liệu được phân chia trên nhiều shard thông qua Sharding. Một công ty thương mại điện tử hoặc mạng xã hội bắt đầu với hàng triệu bản ghi và mọi thứ hoạt động bình thường. Tuy nhiên, khi dữ liệu tăng lên hàng tỷ bản ghi, hệ thống gặp phải tình trạng quá tải nghiêm trọng. Một số shard xử lý gần như toàn bộ lưu lượng ghi (write load) trong khi các shard khác lại nhàn rỗi. Tốc độ ghi giảm sút đột ngột, độ trễ tăng vọt (latency spikes) và các truy vấn trở nên rất chậm chạm, đặc biệt là trong các hệ thống yêu cầu tần suất thêm mới dữ liệu liên tục như IoT, log system, hoặc time-series data. 

Vấn đề này xảy ra do việc lựa chọn một Sharding Key không phù hợp ngay từ giai đoạn thiết kế ban đầu.

## 2. Problematic Code/Config
Giả sử hệ thống lưu trữ sự kiện (events) và sử dụng trường `created_at` (thời gian tạo) làm Sharding Key theo kiểu Range-based.

```javascript
// Cấu hình kích hoạt sharding cho database
sh.enableSharding("system_logs")

// Shard collection sử dụng một trường tăng dần tuần tự (monotonically increasing)
sh.shardCollection("system_logs.events", { "created_at": 1 })
```

Cấu hình trên tạo ra một kịch bản tồi tệ khi tải dữ liệu thực tế liên tục ghi vào cùng một thời điểm.

## 3. Root Cause Analysis
Nguyên nhân gốc rễ (Root Cause) xuất phát từ bản chất của việc sử dụng một giá trị tăng dần tuần tự (monotonically increasing value) như thời gian `created_at` (hoặc `_id` mặc định sử dụng ObjectId) làm Sharding Key trong một Range-based sharding cluster:

- **Hotspot (Điểm nóng)**: Vì `created_at` luôn tăng theo thời gian, mọi bản ghi mới (inserts) đều được định tuyến (routed) vào cùng một shard duy nhất—shard đang lưu trữ dải giá trị (chunk) cao nhất hiện tại. Các shard khác, lưu trữ dữ liệu trong quá khứ, sẽ hoàn toàn không tham gia vào việc xử lý lệnh ghi hiện tại.
- **Tắc nghẽn I/O (I/O Bottleneck)**: Shard chứa chunk hiện tại phải gánh toàn bộ tải ghi của hệ thống, vượt qua giới hạn về IOPS của ổ cứng hoặc khả năng xử lý của CPU, dẫn đến tình trạng hàng đợi (queue) tích tụ và độ trễ gia tăng.
- **Bất cân xứng dữ liệu (Jumbo Chunks / Imbalance)**: Nếu sử dụng một trường có tính duy nhất thấp (low cardinality) hoặc tần suất xuất hiện quá cao làm Shard Key (ví dụ: trạng thái `status`), dữ liệu sẽ tập trung vào một giá trị duy nhất tạo thành các "Jumbo Chunks" không thể tách (split) hay phân phối lại (rebalance) sang các shard khác.

## 4. Proposed Solutions
Để giải quyết tình trạng này, ta có thể áp dụng các chiến lược chọn Shard Key sau:

1. **Hashed Sharding**: Sử dụng băm (Hash) thay vì khoảng giá trị (Range). Giải pháp này giúp phân tán đều dữ liệu ghi ra khắp các shard nhưng lại làm giảm hiệu suất của các truy vấn theo khoảng giá trị (Range queries).
2. **Compound Sharding Key (Khóa phân mảnh kết hợp)**: Kết hợp một trường phân tán rộng với một trường tăng dần (ví dụ: `{ tenant_id: 1, created_at: 1 }`). Giải pháp này vừa đảm bảo dữ liệu ghi được phân tán theo `tenant_id`, vừa đảm bảo truy vấn theo thời gian vẫn tối ưu đối với từng `tenant`.
3. **Randomized/Prefix Sharding**: Thêm một trường tiền tố ngẫu nhiên (random prefix) hoặc giá trị phân nhóm vào Shard Key để cưỡng ép (force) sự phân tán, ví dụ: `{ partition_id: 1, created_at: 1 }` trong đó `partition_id` được tính bằng chu kỳ thời gian hoặc hàm băm.

## 5. Solution Implementation
Chúng ta sẽ thay đổi thiết kế sử dụng **Hashed Sharding** cho các hệ thống ghi liên tục không yêu cầu truy vấn khoảng (như logging) hoặc **Compound Sharding Key** cho hệ thống SaaS (Software as a Service) cần phân tách dữ liệu theo khách hàng (tenant) và truy vấn thời gian.

**Giải pháp 1: Hashed Sharding Key cho Write-heavy workload (Logs)**

```javascript
// Tạo hashed index trước khi sharding
db.events.createIndex({ "_id": "hashed" })

// Cấu hình sharding theo hash
sh.shardCollection("system_logs.events", { "_id": "hashed" })
```
Với thiết lập này, các bản ghi insert đồng thời sẽ được hàm băm (hash function) phân bổ rải rác đều trên toàn bộ các shard trong cluster, loại bỏ hoàn toàn vấn đề hotspot.

**Giải pháp 2: Compound Shard Key cho Targeted Queries & Range (Ví dụ: SaaS platform)**

```javascript
// Tạo một compound index bao gồm tenant_id (độ phân tán cao) và created_at
db.events.createIndex({ "tenant_id": 1, "created_at": 1 })

// Shard collection với khóa phức hợp
sh.shardCollection("system_logs.events", { "tenant_id": 1, "created_at": 1 })
```
Với khóa này, lệnh ghi từ các tenant khác nhau sẽ ghi vào các shard khác nhau. Đồng thời các truy vấn phân tích (analytics query) cho một `tenant_id` cụ thể trong một khoảng thời gian (Range) sẽ được định tuyến thẳng (Targeted Query) tới đúng các shard cần thiết thay vì phát tán tới tất cả (Scatter-Gather).

## 6. Trade-offs (Ưu/Nhược điểm)

| Chiến lược Shard Key | Ưu điểm (Pros) | Nhược điểm (Cons) | Use Case (Trường hợp sử dụng) |
| --- | --- | --- | --- |
| **Monotonically Increasing Key** (e.g., `created_at`: 1) | Tối ưu cho truy vấn dải (Range query), dữ liệu lân cận lưu cùng một node. | Gây ra **Hotspot** nghiêm trọng khi insert liên tục; không mở rộng được khả năng ghi. | Khi tải ghi (Write load) cực thấp và chủ yếu là Read các dữ liệu mới nhất. |
| **Hashed Key** (e.g., `_id`: "hashed") | Phân tán tải ghi cực kỳ tốt, cân bằng hoạt động I/O và dung lượng ổ cứng. | Truy vấn dải (Range query) trở thành truy vấn phát tán-gom nhóm (Scatter-Gather) qua tất cả các shard, làm giảm hiệu năng read. | Hệ thống log, event streams với Write throughput cực kỳ lớn và truy vấn theo ID cụ thể. |
| **Compound Key** (e.g., `{ tenant_id: 1, created_at: 1 }`) | Cân bằng tốt giữa phân tán tải ghi (qua `tenant_id`) và tối ưu truy vấn dải (qua `created_at` theo tenant). | Cần phân tích cẩn thận cardinality của trường prefix (như `tenant_id`). Nếu một tenant quá lớn, hotspot nhỏ vẫn xảy ra. | Các ứng dụng SaaS, B2B, Multi-tenant, eCommerce. |

## 7. Best Practices (Thực hành chuẩn)
1. **Cardinality (Mật độ duy nhất)**: Shard Key phải có cardinality cao. Một trường chỉ có 3-4 giá trị (như `status` hay `country`) không bao giờ được dùng làm Shard Key độc lập vì nó giới hạn số lượng tối đa các chunk và shard có thể chứa dữ liệu.
2. **Nguyên tắc "Đọc mục tiêu" (Targeted Reads)**: Thiết kế Shard Key sao cho đa số các truy vấn phổ biến (hot queries) có thể được định tuyến đến một hoặc một vài shard cụ thể thay vì phát tán ra toàn bộ (scatter-gather).
3. **Thử nghiệm tải (Load Testing)**: Mặc dù từ MongoDB 4.4 đã hỗ trợ `Refine a Shard Key` (thêm hậu tố vào khóa phân mảnh hiện có) và MongoDB 5.0+ hỗ trợ Resharding (thay đổi hoàn toàn Shard Key), nhưng thao tác này tốn cực kỳ nhiều tài nguyên (I/O intensive) đối với các bảng lớn. Do đó, phải test kỹ phân phối dữ liệu (Data Distribution) trên môi trường staging trước khi đưa lên production.
4. **Giám sát Chunk Size & Jumbo Chunks**: Liên tục giám sát hiệu suất rebalancing. Sử dụng `sh.status()` để xem phân bố chunk và đảm bảo không có Jumbo Chunks đang tồn tại trong hệ thống chặn đứng quy trình tự cân bằng.
