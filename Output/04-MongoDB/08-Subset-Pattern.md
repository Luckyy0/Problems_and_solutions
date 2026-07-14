# 08 - Subset Pattern in MongoDB

## 1. Problem Context (Bối cảnh Vấn đề)
In MongoDB, a common approach for one-to-many relationships is embedding child documents inside the parent document. (Trong MongoDB, một cách tiếp cận phổ biến cho mối quan hệ một-nhiều là nhúng các tài liệu con bên trong tài liệu cha.)
However, when a product receives thousands of reviews, embedding all of them causes the product document to grow uncontrollably. (Tuy nhiên, khi một sản phẩm nhận được hàng ngàn đánh giá, việc nhúng tất cả chúng khiến tài liệu sản phẩm phình to không kiểm soát.)
This severely degrades performance when retrieving the product, as the database must load a massive document into memory even if the user only wants to see basic product information. (Điều này làm giảm hiệu suất nghiêm trọng khi truy xuất sản phẩm, vì cơ sở dữ liệu phải tải một tài liệu khổng lồ vào bộ nhớ ngay cả khi người dùng chỉ muốn xem thông tin cơ bản của sản phẩm.)

## 2. Problematic Code/Config
The following code demonstrates the anti-pattern of embedding unbounded arrays. (Đoạn mã sau thể hiện một anti-pattern khi nhúng các mảng không giới hạn.)

```json
// Product Document with unbounded reviews array (Tài liệu sản phẩm với mảng đánh giá không giới hạn)
{
  "_id": ObjectId("64b8f..."),
  "name": "MacBook Pro M2",
  "price": 2000,
  "description": "High performance laptop",
  "reviews": [
    {
      "user_id": 101,
      "rating": 5,
      "comment": "Great laptop!",
      "date": "2023-01-01"
    },
    // ... potentially 10,000+ more reviews (có thể thêm hơn 10.000 đánh giá nữa)
  ]
}
```

## 3. Root Cause Analysis
MongoDB has a strict 16MB document size limit. (MongoDB có giới hạn kích thước tài liệu nghiêm ngặt là 16MB.)
If a document exceeds this limit, the database will reject the write operation entirely. (Nếu một tài liệu vượt quá giới hạn này, cơ sở dữ liệu sẽ từ chối hoàn toàn thao tác ghi.)
Even before reaching the limit, fetching a 10MB document just to read a few fields wastes network bandwidth and memory space in the working set. (Ngay cả trước khi đạt đến giới hạn, việc tải một tài liệu 10MB chỉ để đọc một vài trường sẽ làm lãng phí băng thông mạng và không gian bộ nhớ trong working set.)
When rendering a product page, the UI typically only displays the 5 most recent reviews, rendering the retrieval of all other reviews useless. (Khi hiển thị trang sản phẩm, giao diện người dùng thường chỉ hiển thị 5 đánh giá gần nhất, khiến việc truy xuất tất cả các đánh giá khác trở nên vô ích.)

## 4. Proposed Solutions
- **Solution 1: Full Referencing (Tham chiếu toàn bộ)**: Move all reviews to a separate `reviews` collection and query them using the `product_id`. (Chuyển tất cả các đánh giá sang một bộ sưu tập `reviews` riêng biệt và truy vấn chúng bằng `product_id`.) This causes an extra query (N+1 problem) to get any reviews. (Điều này gây ra một truy vấn bổ sung (vấn đề N+1) để lấy bất kỳ đánh giá nào.)
- **Solution 2: Subset Pattern (Mẫu tập con)**: Embed only a small, frequently accessed subset of reviews (e.g., top 5 most recent) in the product document, and store the rest in a separate `reviews` collection. (Chỉ nhúng một tập con nhỏ, thường xuyên được truy cập của các đánh giá (ví dụ: 5 đánh giá gần nhất) trong tài liệu sản phẩm và lưu trữ phần còn lại trong một bộ sưu tập `reviews` riêng biệt.)

## 5. Solution Implementation
We implement the Subset Pattern by keeping the 5 most recent reviews embedded within the `Product` document. (Chúng tôi triển khai Mẫu tập con bằng cách giữ 5 đánh giá gần nhất được nhúng trong tài liệu `Product`.)

```json
// Product Document - Subset (Tài liệu sản phẩm - Tập con)
{
  "_id": ObjectId("64b8f..."),
  "name": "MacBook Pro M2",
  "price": 2000,
  "recent_reviews": [
    { "user_id": 101, "rating": 5, "comment": "Great!", "date": "2023-01-05" },
    { "user_id": 102, "rating": 4, "comment": "Good", "date": "2023-01-04" }
  ],
  "review_count": 105,
  "average_rating": 4.5
}

// Review Document - Separate Collection (Tài liệu đánh giá - Bộ sưu tập riêng biệt)
{
  "_id": ObjectId("77c9a..."),
  "product_id": ObjectId("64b8f..."),
  "user_id": 105,
  "rating": 5,
  "comment": "Amazing battery life.",
  "date": "2023-01-02"
}
```

When adding a new review, we must insert it into the `reviews` collection and update the subset in the product document using the `$push` operator with `$slice`. (Khi thêm một đánh giá mới, chúng ta phải chèn nó vào bộ sưu tập `reviews` và cập nhật tập con trong tài liệu sản phẩm bằng toán tử `$push` với `$slice`.)

```java
// Spring Data MongoDB implementation (Triển khai Spring Data MongoDB)
@Service
public class ReviewService {
    @Autowired
    private MongoTemplate mongoTemplate;

    public void addReview(String productId, Review newReview) {
        // 1. Insert into separate reviews collection (Chèn vào bộ sưu tập reviews riêng biệt)
        mongoTemplate.insert(newReview, "reviews");

        // 2. Update the subset inside the product (Cập nhật tập con bên trong sản phẩm)
        Query query = new Query(Criteria.where("_id").is(productId));
        Update update = new Update()
            .push("recent_reviews").slice(-5).each(newReview) // Keep only last 5 (Chỉ giữ lại 5 mục cuối)
            .inc("review_count", 1);
        
        mongoTemplate.updateFirst(query, update, Product.class);
    }
}
```

## 6. Trade-offs (Ưu/Nhược điểm)

| Criteria (Tiêu chí) | Subset Pattern (Mẫu tập con) | Full Embedding (Nhúng toàn bộ) | Full Referencing (Tham chiếu toàn bộ) |
| --- | --- | --- | --- |
| **Read Performance** (Hiệu suất đọc) | High for main page (Cao cho trang chính) | Low for large data (Thấp đối với dữ liệu lớn) | Requires 2 queries (Yêu cầu 2 truy vấn) |
| **Document Size** (Kích thước tài liệu) | Small & Predictable (Nhỏ & Dự đoán được) | Can exceed 16MB (Có thể vượt 16MB) | Small (Nhỏ) |
| **Write Complexity** (Độ phức tạp khi ghi) | Higher (Requires double writes) (Cao hơn (Yêu cầu ghi kép)) | Low (Thấp) | Low (Thấp) |
| **Data Duplication** (Trùng lặp dữ liệu) | Yes (Subset data is duplicated) (Có (Dữ liệu tập con bị trùng lặp)) | No (Không) | No (Không) |

## 7. Best Practices (Thực hành chuẩn)
- Always use the Subset Pattern for heavily accessed 1-to-N relationships where only a partial set is required on the initial load. (Luôn sử dụng Mẫu tập con cho các mối quan hệ 1-N được truy cập nhiều nơi chỉ cần một tập hợp con trong lần tải đầu tiên.)
- Maintain consistency using MongoDB transactions if the double-write fails, or rely on eventual consistency via background jobs. (Duy trì tính nhất quán bằng cách sử dụng các giao dịch MongoDB nếu ghi kép không thành công hoặc dựa trên tính nhất quán cuối cùng thông qua các công việc nền.)
- Limit the size of the subset explicitly (e.g., top 10 items) using operators like `$slice` during updates. (Giới hạn rõ ràng kích thước của tập con (ví dụ: 10 mục đầu trang) bằng cách sử dụng các toán tử như `$slice` trong quá trình cập nhật.)
- Denormalize aggregate fields (like total count or average score) inside the parent document to avoid expensive runtime calculations. (Giải chuẩn hóa các trường tổng hợp (như tổng số lượng hoặc điểm trung bình) bên trong tài liệu cha để tránh tính toán tốn kém trong thời gian chạy.)
