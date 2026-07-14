# 05. Schema Design for MongoDB: Unbounded Arrays and Subset Pattern

## 1. Problem Context (Bối cảnh Vấn đề)
Trong các ứng dụng mạng xã hội hoặc hệ thống thương mại điện tử, các kỹ sư thường lạm dụng tính năng "Embedding" (nhúng tài liệu) của MongoDB để tối ưu số lượng truy vấn. Một ví dụ điển hình là lưu trữ tất cả các bình luận (comments) hoặc lịch sử giao dịch trực tiếp bên trong một document `Post` hoặc `User`. Ban đầu hệ thống hoạt động rất nhanh chóng do chỉ cần đọc một document duy nhất. Tuy nhiên, khi dữ liệu phát triển theo thời gian, mảng nhúng này phình to mất kiểm soát (Unbounded Array), gây ra hiện tượng giảm hiệu năng nghiêm trọng và cuối cùng dẫn đến việc vượt quá giới hạn 16MB của BSON document.

## 2. Problematic Code/Config
```json
// Document User lưu lịch sử toàn bộ các giao dịch một cách sai lầm
{
  "_id": ObjectId("64f1b2c..."),
  "username": "nguyenvana",
  "email": "a@example.com",
  "transactions": [
    {
      "transaction_id": "TXN_001",
      "amount": 1000,
      "date": ISODate("2023-01-01T10:00:00Z"),
      "status": "SUCCESS"
    },
    // ... Hàng chục nghìn giao dịch khác được nhúng vào đây ...
  ]
}
```

## 3. Root Cause Analysis
- **BSON Size Limit**: MongoDB áp đặt giới hạn kích thước tối đa của mỗi BSON document là 16MB. Khi mảng `transactions` phát triển không có điểm dừng, document chắc chắn sẽ chạm ngưỡng này và gây lỗi khi chèn thêm dữ liệu (`BSONObjectTooLarge`).
- **Memory Allocation & Fragmentation**: Mỗi khi một mảng phát triển và làm thay đổi đáng kể kích thước document, Storage Engine (WiredTiger) có thể phải ghi lại dữ liệu, gây ra phân mảnh đĩa và làm tăng độ trễ ghi (Write Latency). Mặc dù WiredTiger quản lý bộ nhớ tốt, việc update thường xuyên một mảng khổng lồ làm phình to kích thước cache và gây hiện tượng Cache Eviction liên tục.
- **Network Overhead & RAM Abuse**: Nếu ứng dụng chỉ cần lấy thông tin cơ bản của người dùng, việc truy vấn document này sẽ kéo theo toàn bộ hàng nghìn giao dịch qua network, làm tăng độ trễ mạng và tiêu tốn lượng lớn RAM của ứng dụng một cách không cần thiết.

## 4. Proposed Solutions
1. **Referencing (Data Reference)**: Tách `transactions` sang một collection riêng biệt và liên kết bằng `user_id`. (Mô hình dành cho dữ liệu One-to-Many lớn hoặc One-to-Squillions).
2. **Subset Pattern**: Nhúng một tập hợp dữ liệu nhỏ (ví dụ: 10 giao dịch gần nhất) trực tiếp vào document chính để phục vụ các luồng đọc nhanh, đồng thời lưu trữ tất cả các giao dịch vào một collection riêng.
3. **Outlier Pattern**: Giữ mảng nhúng đối với những User có ít giao dịch, nhưng khi một User vượt quá một ngưỡng giao dịch nhất định (ví dụ 1,000), hệ thống sẽ đánh dấu cờ `has_extra_transactions` và bắt đầu dùng Referencing cho User đó.

## 5. Solution Implementation
Giải pháp tối ưu và phổ biến nhất ở quy mô Enterprise là áp dụng **Subset Pattern** kết hợp với **Referencing**.

**Collection `users` (Chỉ lưu subset dữ liệu để truy vấn nhanh):**
```json
{
  "_id": ObjectId("64f1b2c..."),
  "username": "nguyenvana",
  "email": "a@example.com",
  "recent_transactions": [
    {
      "transaction_id": "TXN_9999",
      "amount": 500,
      "date": ISODate("2023-12-01T10:00:00Z"),
      "status": "SUCCESS"
    }
    // Chỉ lưu trữ tối đa 10 giao dịch mới nhất (Fast Read)
  ]
}
```

**Collection `transactions` (Lưu trữ toàn bộ dữ liệu):**
```json
{
  "_id": ObjectId("74f2c3d..."),
  "user_id": ObjectId("64f1b2c..."),
  "amount": 500,
  "date": ISODate("2023-12-01T10:00:00Z"),
  "status": "SUCCESS"
}
```

**Mã nguồn Spring Boot Data MongoDB áp dụng Subset Pattern với toán tử `$slice`:**
```java
@Service
public class TransactionService {

    @Autowired
    private MongoTemplate mongoTemplate;

    @Transactional
    public void addTransaction(String userId, Transaction newTx) {
        // 1. Lưu giao dịch mới vào collection `transactions`
        newTx.setUserId(userId);
        mongoTemplate.save(newTx, "transactions");

        // 2. Cập nhật mảng `recent_transactions` trong collection `users`
        Query query = new Query(Criteria.where("_id").is(userId));
        Update update = new Update().push("recent_transactions")
                                    .slice(-10) // Chỉ giữ lại 10 phần tử mới nhất ở cuối mảng
                                    .each(newTx);
        
        mongoTemplate.updateFirst(query, update, User.class);
    }
}
```

## 6. Trade-offs (Ưu/Nhược điểm)

| Giải pháp | Ưu điểm | Nhược điểm |
| --- | --- | --- |
| **Embedding (Mảng không giới hạn)** | Đọc toàn bộ dữ liệu chỉ bằng 1 truy vấn. | Dễ chạm trần 16MB. Write Latency cao. Tốn băng thông mạng. |
| **Referencing (Tách 100%)** | Kích thước document nhỏ gọn. Không bao giờ giới hạn số lượng. | Phải thực hiện 2 truy vấn hoặc dùng `$lookup`, làm giảm tốc độ đọc. |
| **Subset Pattern (Kết hợp)** | Đọc dữ liệu thường xuyên sử dụng siêu nhanh. Khắc phục lỗi 16MB. | Phải Dual-Write (ghi 2 collections). Logic ứng dụng phức tạp hơn. |

## 7. Best Practices (Thực hành chuẩn)
- **One-to-Few (1 - n nhỏ)**: Bắt buộc sử dụng **Embedding** để tối ưu hóa Read IOPS. (Ví dụ: Địa chỉ hoặc SĐT của người dùng).
- **One-to-Many (1 - n lớn)**: Khuyến nghị sử dụng **Referencing**. (Ví dụ: Sản phẩm trong một đơn hàng, Số bình luận trong một bài viết).
- **One-to-Squillions (1 - n siêu lớn)**: Bắt buộc sử dụng **Referencing** với Parent Referencing (Document con lưu trữ ObjectID của Document cha). Tuyệt đối không dùng Child Referencing (Mảng ObjectID trên Document cha).
- Tránh sử dụng mảng không giới hạn (Unbounded Arrays) trong mọi thiết kế MongoDB.
- Luôn giám sát kích thước trung bình và độ phân mảnh của Document thông qua lệnh `db.collection.stats()`.
