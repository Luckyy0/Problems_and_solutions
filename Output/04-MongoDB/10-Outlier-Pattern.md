# Chapter 10: Outlier Pattern trong MongoDB

## 1. Problem Context (Bối cảnh Vấn đề)
Trong thiết kế schema MongoDB, embedding (nhúng) dữ liệu thường là một kỹ thuật mạnh mẽ để giảm thiểu các phép `JOIN` và cải thiện hiệu suất đọc. Tuy nhiên, vấn đề phát sinh khi một tập hợp nhỏ các documents có số lượng sub-documents hoặc mảng (array) tăng trưởng vượt kiểm soát. 
Ví dụ: Trong hệ thống mạng xã hội, hầu hết người dùng có khoảng vài trăm người theo dõi (followers). Tuy nhiên, một số cá nhân nổi tiếng (celebrities) có thể có hàng triệu followers. Nếu lưu trữ toàn bộ followers dưới dạng một mảng nhúng trong document của người dùng, hệ thống sẽ nhanh chóng đối mặt với giới hạn kích thước document (16MB) và gây ra sự suy giảm hiệu suất nghiêm trọng.

## 2. Problematic Code/Config
Dưới đây là thiết kế schema gặp vấn đề với mảng không giới hạn (Unbounded Array):

```javascript
// Thiết kế Document User ban đầu
{
  "_id": ObjectId("60d5ec49f1b2c8b1f8e4e1a1"),
  "username": "super_star",
  "followers_count": 5000000,
  "followers": [
    ObjectId("60d5ec49f1b2c8b1f8e4e1a2"),
    ObjectId("60d5ec49f1b2c8b1f8e4e1a3"),
    // ... 5,000,000 phần tử
  ]
}
```

```java
// Spring Data MongoDB Document
@Document(collection = "users")
public class User {
    @Id
    private String id;
    private String username;
    private long followersCount;
    private List<String> followers; // Gây ra lỗi khi danh sách quá lớn
}
```

## 3. Root Cause Analysis
- **Giới hạn 16MB (BSON Document Size Limit)**: MongoDB quy định mỗi document không được vượt quá 16MB. Khi mảng `followers` liên tục phình to, document sẽ nhanh chóng chạm ngưỡng này và ném ra ngoại lệ `BSONObjectTooLarge`.
- **Document Relocation (Di chuyển Document)**: Trong quá trình cập nhật mảng, nếu kích thước document vượt quá không gian đã được cấp phát, MongoDB engine (đặc biệt đối với các storage engine cũ) phải di chuyển toàn bộ document sang một vị trí vật lý mới trên đĩa cứng, gây ra I/O overhead lớn và fragmentation (phân mảnh).
- **RAM và CPU Overhead**: Việc serialize/deserialize một document khổng lồ chỉ để đọc/ghi một vài phần tử mảng tiêu tốn đáng kể tài nguyên CPU và bộ nhớ RAM.

## 4. Proposed Solutions
Để khắc phục, chúng ta áp dụng **Outlier Pattern**. Thay vì thiết kế một schema duy nhất để xử lý tất cả các trường hợp, chúng ta tối ưu cho 99% người dùng thông thường và xử lý 1% "outliers" (ngoại lệ) bằng một cơ chế riêng.

**Giải pháp 1: Tách hoàn toàn mảng ra collection khác (Extended Reference)**
Tất cả followers được lưu trữ trong một collection `user_followers` riêng biệt.

**Giải pháp 2: Hybrid (Outlier Pattern)**
Lưu trữ một lượng followers giới hạn (ví dụ: 1000 người mới nhất) ngay bên trong user document. Nếu vượt quá giới hạn này, thiết lập một cờ `has_outliers: true` và lưu các followers vượt mức vào một collection khác.

## 5. Solution Implementation
Áp dụng Giải pháp 2 (Hybrid - Outlier Pattern) cho hệ thống sử dụng Spring Boot và MongoDB.

**MongoDB Schema Design:**
```javascript
// User Document
{
  "_id": "super_star",
  "username": "Super Star",
  "followers_count": 5000000,
  "recent_followers": [
    "user1", "user2", // ... Tối đa 1000 phần tử
  ],
  "has_outliers": true // Cờ đánh dấu đây là một Outlier
}

// Outlier Collection (Chứa các followers tràn ra ngoài)
{
  "_id": ObjectId("60d5ec49f1b2c8b1f8e4e1a5"),
  "user_id": "super_star",
  "follower_id": "user1001",
  "followed_at": ISODate("2026-07-14T00:00:00Z")
}
```

**Spring Boot Implementation:**

```java
import org.springframework.data.annotation.Id;
import org.springframework.data.mongodb.core.mapping.Document;
import org.springframework.data.mongodb.core.index.Indexed;
import java.time.Instant;
import java.util.ArrayList;
import java.util.List;

@Document(collection = "users")
public class User {
    @Id
    private String id;
    private String username;
    private long followersCount;
    
    // Lưu tối đa 1000 followers mới nhất để truy xuất nhanh
    private List<String> recentFollowers = new ArrayList<>();
    
    // Đánh dấu người dùng có số lượng followers vượt ngưỡng
    private boolean hasOutliers;
    
    // Getters and Setters...
    public List<String> getRecentFollowers() { return recentFollowers; }
    public boolean isHasOutliers() { return hasOutliers; }
}

@Document(collection = "outlier_followers")
public class OutlierFollower {
    @Id
    private String id;
    @Indexed
    private String userId;
    private String followerId;
    private Instant followedAt;
    
    // Getters and Setters...
    public void setUserId(String userId) { this.userId = userId; }
    public void setFollowerId(String followerId) { this.followerId = followerId; }
    public void setFollowedAt(Instant followedAt) { this.followedAt = followedAt; }
}

import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.data.mongodb.core.MongoTemplate;
import org.springframework.data.mongodb.core.query.Criteria;
import org.springframework.data.mongodb.core.query.Query;
import org.springframework.data.mongodb.core.query.Update;
import org.springframework.stereotype.Service;

@Service
public class FollowerService {
    private static final int MAX_RECENT_FOLLOWERS = 1000;
    
    @Autowired
    private MongoTemplate mongoTemplate;
    
    public void addFollower(String userId, String followerId) {
        Query query = new Query(Criteria.where("id").is(userId));
        User user = mongoTemplate.findOne(query, User.class);
        
        if (user == null) return;

        Update update = new Update().inc("followersCount", 1);

        if (user.getRecentFollowers().size() < MAX_RECENT_FOLLOWERS) {
            // Push vào mảng nhúng nếu chưa đầy
            update.push("recentFollowers").atPosition(Update.Position.FIRST).value(followerId);
        } else {
            // Đánh dấu outlier và lưu vào bảng riêng
            if (!user.isHasOutliers()) {
                update.set("hasOutliers", true);
            }
            OutlierFollower outlier = new OutlierFollower();
            outlier.setUserId(userId);
            outlier.setFollowerId(followerId);
            outlier.setFollowedAt(Instant.now());
            mongoTemplate.save(outlier);
        }
        
        mongoTemplate.updateFirst(query, update, User.class);
    }
}
```

## 6. Trade-offs (Ưu/Nhược điểm)

| Tiêu chí | Unbounded Array (Anti-pattern) | Outlier Pattern |
|----------|--------------------------------|-----------------|
| **Hiệu suất đọc thông thường** | Nhanh (chỉ 1 truy vấn) | Rất Nhanh (chỉ 1 truy vấn cho 99% cases) |
| **Kích thước Document** | Rủi ro vượt ngưỡng 16MB | Luôn ở mức an toàn |
| **Logic Ứng dụng** | Đơn giản | Phức tạp hơn (phải kiểm tra cờ `has_outliers`) |
| **Hiệu suất ghi** | Suy giảm nghiêm trọng khi mảng lớn | Ổn định và có thể dự đoán được |

## 7. Best Practices (Thực hành chuẩn)
1. **Capacity Planning (Dự trù dung lượng)**: Tính toán kích thước trung bình của một sub-document và xác định hằng số giới hạn (ví dụ: `MAX_RECENT_FOLLOWERS`) một cách hợp lý để tránh việc document chạm tới mức không an toàn.
2. **Read Path Optimization**: Khi ứng dụng cần lấy danh sách toàn bộ followers của một Outlier, thay vì truy vấn tất cả cùng lúc, luôn luôn thực hiện phân trang (Pagination/Cursor-based) kết hợp với `recent_followers` và dữ liệu từ collection `outlier_followers`.
3. **Eventual Consistency**: Trong những hệ thống lớn có hàng triệu tương tác, việc cập nhật số lượng (`followersCount`) và thêm vào collection nên được thực hiện bất đồng bộ (thông qua Kafka hoặc RabbitMQ) thay vì ghi nhận đồng bộ trên database để tăng Write Throughput.
