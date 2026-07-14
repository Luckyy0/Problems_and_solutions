# 06. Embedding vs Referencing trong MongoDB

## 1. Problem Context (Bối cảnh Vấn đề)
Khi thiết kế schema trong MongoDB (hoặc các cơ sở dữ liệu Document-based nói chung), kỹ sư phần mềm thường xuyên phải đối mặt với một quyết định thiết kế cốt lõi: nên nhúng dữ liệu (Embedding) trực tiếp vào một document hay tách thành collection riêng biệt và tham chiếu (Referencing). Nếu mang tư duy thiết kế cơ sở dữ liệu quan hệ (RDBMS) áp dụng trực tiếp sang MongoDB, hệ thống sẽ gặp các vấn đề nghiêm trọng về hiệu suất do thực hiện các phép `JOIN` (thông qua `$lookup`) quá mức. Ngược lại, nếu lạm dụng việc nhúng, kích thước document sẽ nhanh chóng phình to, vượt qua giới hạn cứng 16MB của BSON Document, hoặc gây ra hiện tượng phân mảnh bộ nhớ (Memory Fragmentation) khi document liên tục được cập nhật.

## 2. Problematic Code/Config
Dưới đây là hai ví dụ điển hình của việc áp dụng sai chiến lược thiết kế dữ liệu:

**Lỗi 1: Unbounded Embedding (Nhúng dữ liệu không giới hạn)**
Nhúng toàn bộ bình luận (comments) vào bài viết (post) bất kể số lượng.
```javascript
// Collection: posts
{
  "_id": ObjectId("64a1b2c3..."),
  "title": "MongoDB Schema Design",
  "content": "A comprehensive guide...",
  "author": "Alice",
  "comments": [ // ❌ Vấn đề: Mảng này có thể tăng trưởng vô tận (Unbounded Growth)
    { "user": "Bob", "text": "Great article!", "date": "2023-01-01" },
    // ... 1,000,000 comments khác
  ]
}
```

**Lỗi 2: Over-Referencing (Tham chiếu quá mức - Tư duy RDBMS)**
Tách rời mọi thực thể thành các collection riêng lẻ, kể cả dữ liệu gắn kết chặt chẽ (One-to-Few).
```javascript
// Collection: users
{
  "_id": ObjectId("user_1"),
  "name": "Alice"
}
// Collection: addresses
{ // ❌ Vấn đề: Địa chỉ thường được query cùng User, tách ra sẽ làm chậm tốc độ đọc (Read)
  "_id": ObjectId("addr_1"),
  "user_id": ObjectId("user_1"),
  "street": "123 Main St",
  "city": "NY"
}
```

## 3. Root Cause Analysis
Nguyên nhân gốc rễ dẫn đến lỗi thiết kế schema trong MongoDB bao gồm:
- **Tư duy chuẩn hóa (Normalization Bias)**: Các kỹ sư chuyển từ RDBMS thường áp dụng chuẩn hóa 3NF (Third Normal Form) vào MongoDB, tạo ra nhiều collection nhỏ lẻ, dẫn tới việc hệ thống phải thực thi vô số câu lệnh query hoặc `$lookup` đắt đỏ để tập hợp lại dữ liệu.
- **Giới hạn kích thước BSON (16MB BSON Limit)**: Bỏ qua việc một document trong MongoDB có kích thước tối đa là 16MB. Mảng (Array) lưu trữ dữ liệu nhúng phát triển không kiểm soát (Unbounded Array) sẽ làm ứng dụng crash khi vượt quá giới hạn này.
- **Chi phí cập nhật (Update Cost)**: Khi một mảng nhúng liên tục lớn lên, MongoDB có thể phải cấp phát lại bộ nhớ (Reallocate) và di chuyển toàn bộ document trên đĩa, làm giảm nghiêm trọng thông lượng ghi (Write Throughput).

## 4. Proposed Solutions
Để khắc phục vấn đề này, các thiết kế Schema MongoDB tuân theo quy tắc tỷ lệ (Cardinality Rules) và Mẫu thiết kế (Design Patterns) sau:
1. **One-to-Few (Một - Vài)**: Sử dụng **Embedding**. (Ví dụ: User và Addresses).
2. **One-to-Many (Một - Nhiều)**: Sử dụng **Child Referencing** hoặc **Extended Reference Pattern**. Lưu một mảng ID tham chiếu tới con.
3. **One-to-Squillions (Một - Rất Nhiều)**: Sử dụng **Parent Referencing**. Đối tượng con lưu ID của đối tượng cha, loại bỏ hoàn toàn mảng IDs bên trong đối tượng cha để tránh giới hạn bộ nhớ.
4. **Extended Reference Pattern (Tham chiếu mở rộng)**: Kết hợp nhúng và tham chiếu. Nhúng dữ liệu thường xuyên được truy cập cùng nhau (truy xuất nhanh), và tham chiếu đến phần chi tiết ít được dùng hơn.

## 5. Solution Implementation
Áp dụng **Extended Reference Pattern** và **Parent Referencing** để xử lý bài toán Bài viết (Post) và Bình luận (Comments) có quy mô lớn:

```javascript
// 1. Collection: posts (Chỉ lưu một số comment mới nhất để hiển thị nhanh)
{
  "_id": ObjectId("post_1"),
  "title": "MongoDB Schema Design",
  "content": "A comprehensive guide...",
  "author": { // Nhúng thông tin tác giả cần thiết (Extended Reference)
    "user_id": ObjectId("user_99"),
    "name": "Alice",
    "avatar_url": "http://img.url/alice.jpg"
  },
  // Subset Pattern: Nhúng 10 comment mới nhất để giảm tải Read query
  "recent_comments": [
    {
      "comment_id": ObjectId("cmt_999"),
      "user": "Bob",
      "text": "Great article!",
      "date": "2023-01-01"
    }
    // ... tối đa 10 phần tử
  ],
  "comment_count": 15000 // Bộ đếm (Computed Pattern)
}

// 2. Collection: comments (Lưu trữ toàn bộ comment - Parent Referencing)
{
  "_id": ObjectId("cmt_1000"),
  "post_id": ObjectId("post_1"), // Tham chiếu ngược lại bài viết cha
  "user_id": ObjectId("user_42"),
  "text": "Can you explain subset pattern more?",
  "date": "2023-01-02"
}
```
**Giải thích code:** 
- Giao diện người dùng thường chỉ cần hiển thị vài bình luận đầu tiên khi mở bài viết. Nhúng `recent_comments` (Subset Pattern) cho phép truy xuất mọi thứ trong một lần đọc (`Disk I/O` thấp nhất).
- Toàn bộ bình luận được lưu độc lập (`Parent Referencing`) giúp bài viết `post` không bao giờ gặp lỗi vượt ngưỡng 16MB.

## 6. Trade-offs (Ưu/Nhược điểm)

| Tiêu chí | Embedding (Nhúng) | Referencing (Tham chiếu) |
| :--- | :--- | :--- |
| **Hiệu suất Đọc (Read I/O)** | Cực nhanh (1 Query trả về toàn bộ dữ liệu) | Chậm hơn (Cần nhiều Query hoặc `$lookup`) |
| **Tính nhất quán (Consistency)**| Đồng nhất trong 1 Document (Atomic updates) | Dễ bất đồng bộ khi cập nhật (Eventual Consistency) |
| **Kích thước lưu trữ** | Dễ bị phình to, giới hạn 16MB (Unbounded limit) | Phân mảnh tốt, không bị giới hạn kích thước |
| **Cập nhật dữ liệu (Update)** | Có thể chậm nếu document thay đổi kích thước lớn | Rất nhanh do cập nhật trên collection riêng biệt |
| **Sự trùng lặp (Duplication)**| Cao (Dữ liệu bị lặp lại ở nhiều nơi) | Không có trùng lặp dữ liệu (Normalized) |

## 7. Best Practices (Thực hành chuẩn)
1. **"Data that is accessed together, should be stored together"**: Nếu ứng dụng thường xuyên cần truy xuất dữ liệu A và dữ liệu B cùng lúc, hãy nhúng B vào A.
2. **Luôn đề phòng Unbounded Arrays**: Nếu một mảng có thể phát triển vượt quá hàng trăm phần tử, tuyệt đối không dùng Embedding.
3. **Ưu tiên Read-Heavy Operations**: Thiết kế MongoDB schema dựa trên các câu lệnh truy vấn (Queries) bạn sẽ thực hiện, chứ không phải dựa trên cấu trúc tự nhiên của dữ liệu.
4. **Sử dụng Computed/Subset Patterns**: Đối với One-to-Many lớn, lưu một tập hợp nhỏ (Subset) hoặc bộ đếm (Counters/Computed) trong document chính và tham chiếu tới collection phụ.
