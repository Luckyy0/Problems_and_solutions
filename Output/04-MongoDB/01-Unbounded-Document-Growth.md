# 01. Unbounded Document Growth in MongoDB
# 01. Sự phình to tài liệu không giới hạn trong MongoDB

## 1. Problem Context (Bối cảnh Vấn đề)
Unbounded document growth occurs when a document in MongoDB continuously expands without a predefined limit.
Sự phình to tài liệu không giới hạn xảy ra khi một tài liệu trong MongoDB liên tục mở rộng mà không có giới hạn định trước.
This typically happens when using the embedded data model (arrays) for one-to-many relationships where the "many" side can grow infinitely.
Điều này thường xảy ra khi sử dụng mô hình dữ liệu nhúng (mảng) cho các mối quan hệ một-nhiều nơi phần "nhiều" có thể phát triển vô hạn.
Common use cases leading to this anti-pattern include storing user activity logs, chat messages in a single thread, or product reviews directly inside the main document.
Các trường hợp sử dụng phổ biến dẫn đến anti-pattern này bao gồm việc lưu trữ nhật ký hoạt động của người dùng, tin nhắn trò chuyện trong một luồng đơn hoặc đánh giá sản phẩm trực tiếp bên trong tài liệu chính.

## 2. Problematic Code/Config
Developers often use the `$push` operator to append new items to an array.
Các nhà phát triển thường sử dụng toán tử `$push` để thêm các mục mới vào một mảng.
Over time, this operation causes the document size to grow indefinitely.
Theo thời gian, thao tác này làm cho kích thước tài liệu tăng lên vô hạn.

```javascript
// Problematic Update Query
// Truy vấn Cập nhật Gây lỗi
db.posts.updateOne(
  { _id: ObjectId("64abcd...") },
  { $push: { comments: { userId: "u123", text: "Great post!", createdAt: new Date() } } }
);

// Problematic Schema
// Lược đồ Gây lỗi
{
  "_id": ObjectId("64abcd..."),
  "title": "MongoDB Anti-patterns",
  "comments": [
    // This array will grow infinitely
    // Mảng này sẽ phát triển vô hạn
    { "userId": "u1", "text": "..." },
    { "userId": "u2", "text": "..." }
    // ... potentially millions of elements
    // ... có khả năng lên đến hàng triệu phần tử
  ]
}
```

## 3. Root Cause Analysis
MongoDB has a hard limit of 16MB per BSON document.
MongoDB có giới hạn cứng là 16MB cho mỗi tài liệu BSON.
When an array grows without bounds, the document will eventually hit this 16MB limit, causing subsequent write operations to fail.
Khi một mảng phát triển không giới hạn, tài liệu cuối cùng sẽ đạt đến giới hạn 16MB này, khiến các thao tác ghi tiếp theo bị thất bại.
Furthermore, large documents degrade database performance significantly.
Hơn nữa, các tài liệu lớn làm giảm hiệu suất cơ sở dữ liệu một cách đáng kể.
The WiredTiger storage engine must load the entire document into memory (cache) even if only a small portion is needed.
Cơ chế lưu trữ WiredTiger phải tải toàn bộ tài liệu vào bộ nhớ (cache) ngay cả khi chỉ cần một phần nhỏ.
This leads to high memory consumption, cache eviction of other active data, and increased network overhead when retrieving the document.
Điều này dẫn đến tiêu thụ bộ nhớ cao, đẩy dữ liệu hoạt động khác khỏi cache, và tăng chi phí mạng khi truy xuất tài liệu.

## 4. Proposed Solutions
There are three primary architectural solutions to resolve this issue.
Có ba giải pháp kiến trúc chính để giải quyết vấn đề này.

1. **Subset Pattern (Mô hình Tập con)**: Store only the most recent or frequently accessed elements in the main document, and offload the rest to a separate collection.
   Lưu trữ chỉ những phần tử gần đây nhất hoặc thường được truy cập nhất trong tài liệu chính, và chuyển phần còn lại sang một bộ sưu tập riêng biệt.
2. **Bucket Pattern (Mô hình Nhóm)**: Group the related documents into logical "buckets" based on time ranges or element counts.
   Nhóm các tài liệu liên quan vào các "nhóm" (bucket) hợp lý dựa trên khoảng thời gian hoặc số lượng phần tử.
3. **Document Reference Pattern (Mô hình Tham chiếu)**: Completely normalize the data by storing the "many" side in a separate collection with a reference to the parent ID.
   Chuẩn hóa hoàn toàn dữ liệu bằng cách lưu trữ phần "nhiều" trong một bộ sưu tập riêng với một tham chiếu đến ID cha.

## 5. Solution Implementation
The Bucket Pattern is highly recommended for time-series data or logs to avoid unbounded growth while maintaining performance.
Mô hình Nhóm (Bucket Pattern) được đặc biệt khuyến nghị cho dữ liệu chuỗi thời gian hoặc nhật ký để tránh sự phình to không giới hạn trong khi vẫn duy trì hiệu suất.
Here is the implementation of the Bucket Pattern for storing an entity's comments.
Dưới đây là việc triển khai Mô hình Nhóm cho việc lưu trữ bình luận của một thực thể.

```javascript
// Solution: Bucket Pattern
// Giải pháp: Mô hình Nhóm (Bucket Pattern)

// Instead of pushing to the original post, we create a bucket for comments.
// Thay vì đẩy vào bài viết ban đầu, chúng ta tạo một nhóm (bucket) cho các bình luận.
const MAX_COMMENTS_PER_BUCKET = 50;

db.comments_buckets.updateOne(
  {
    postId: ObjectId("64abcd..."),
    count: { $lt: MAX_COMMENTS_PER_BUCKET } // Only add if bucket is not full
                                            // Chỉ thêm nếu nhóm chưa đầy
  },
  {
    $push: {
      comments: {
        userId: "u123",
        text: "Great post!",
        createdAt: new Date()
      }
    },
    $inc: { count: 1 },
    $setOnInsert: {
      postId: ObjectId("64abcd..."),
      startDate: new Date()
    }
  },
  { upsert: true } // Create a new bucket if no non-full bucket exists
                   // Tạo một nhóm mới nếu không có nhóm nào chưa đầy tồn tại
);
```

## 6. Trade-offs (Ưu/Nhược điểm)
This section evaluates the Bucket Pattern against the traditional Unbounded Array and the Subset Pattern.
Phần này đánh giá Mô hình Nhóm (Bucket Pattern) so với Mảng Không giới hạn truyền thống và Mô hình Tập con (Subset Pattern).

| Approach (Phương pháp) | Advantages (Ưu điểm) | Disadvantages (Nhược điểm) |
|---|---|---|
| **Unbounded Array (Mảng không giới hạn)** | Simple to query and implement. (Dễ truy vấn và triển khai.) | Reaches 16MB limit; severe memory/network issues. (Đạt giới hạn 16MB; vấn đề nghiêm trọng về bộ nhớ/mạng.) |
| **Subset Pattern (Mô hình Tập con)** | Very fast for reading the most recent data. (Rất nhanh để đọc dữ liệu gần đây nhất.) | Requires application logic to move older data out. (Yêu cầu logic ứng dụng để di chuyển dữ liệu cũ ra ngoài.) |
| **Bucket Pattern (Mô hình Nhóm)** | Balances document size and read efficiency; avoids 16MB limit. (Cân bằng kích thước tài liệu và hiệu quả đọc; tránh giới hạn 16MB.) | Slightly more complex querying (needs aggregation or multi-document fetch). (Truy vấn phức tạp hơn một chút (cần aggregation hoặc lấy nhiều tài liệu).) |

## 7. Best Practices (Thực hành chuẩn)
Always calculate the maximum theoretical size of a document during the schema design phase.
Luôn tính toán kích thước lý thuyết tối đa của một tài liệu trong giai đoạn thiết kế lược đồ.
If an array can grow indefinitely based on user action or system events, do not embed it completely.
Nếu một mảng có thể phát triển vô hạn dựa trên hành động của người dùng hoặc sự kiện hệ thống, đừng nhúng nó hoàn toàn.
Use the Subset Pattern if the application primarily reads the most recent data (e.g., top 10 latest comments).
Sử dụng Mô hình Tập con nếu ứng dụng chủ yếu đọc dữ liệu gần đây nhất (ví dụ: 10 bình luận mới nhất).
Use the Bucket Pattern for telemetry, logging, or historical data where batch retrieval is necessary.
Sử dụng Mô hình Nhóm cho dữ liệu viễn trắc, nhật ký hoặc dữ liệu lịch sử nơi cần truy xuất theo lô.
