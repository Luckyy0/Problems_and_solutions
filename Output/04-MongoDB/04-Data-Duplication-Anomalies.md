# 04 - Data Duplication Anomalies

## 1. Problem Context (Bối cảnh Vấn đề)
In MongoDB, we often denormalize data by embedding documents to avoid expensive joins (`$lookup`).
(Trong MongoDB, chúng ta thường phi chuẩn hóa dữ liệu bằng cách nhúng các tài liệu để tránh các phép kết nối (`$lookup`) tốn kém.)
However, this means the same piece of data may exist in multiple collections.
(Tuy nhiên, điều này có nghĩa là cùng một mẩu dữ liệu có thể tồn tại ở nhiều bộ sưu tập.)
When the source data is updated, failing to update all duplicated copies leads to data duplication anomalies.
(Khi dữ liệu nguồn được cập nhật, việc không cập nhật tất cả các bản sao bị trùng lặp sẽ dẫn đến các dị thường về trùng lặp dữ liệu.)
For example, updating a user's name in the `users` collection but forgetting to update it in the `orders` collection where the user's name is embedded.
(Ví dụ, cập nhật tên người dùng trong bộ sưu tập `users` nhưng quên cập nhật nó trong bộ sưu tập `orders` nơi tên người dùng được nhúng vào.)

## 2. Problematic Code/Config
The following Java code uses Spring Data MongoDB to update the user profile, but ignores the duplicated user data in the `orders` collection.
(Đoạn mã Java sau đây sử dụng Spring Data MongoDB để cập nhật hồ sơ người dùng, nhưng bỏ qua dữ liệu người dùng bị trùng lặp trong bộ sưu tập `orders`.)

```java
@Service
public class UserService {
    private final UserRepository userRepository;
    // Missing OrderRepository injection
    // (Thiếu việc tiêm OrderRepository)

    public UserService(UserRepository userRepository) {
        this.userRepository = userRepository;
    }

    public void updateUserName(String userId, String newName) {
        // 1. Find user (Tìm người dùng)
        User user = userRepository.findById(userId).orElseThrow();
        
        // 2. Update the name (Cập nhật tên)
        user.setName(newName);
        userRepository.save(user);
        
        // BUG: The user's name is embedded in their orders, but we didn't update it here.
        // (LỖI: Tên người dùng được nhúng trong các đơn hàng của họ, nhưng chúng ta đã không cập nhật nó ở đây.)
    }
}
```

## 3. Root Cause Analysis
MongoDB is a document-oriented NoSQL database that encourages the "Extended Reference" or "Subset" pattern.
(MongoDB là một cơ sở dữ liệu NoSQL hướng tài liệu khuyến khích mẫu "Tham chiếu Mở rộng" hoặc "Tập con".)
Developers duplicate fields to optimize read performance.
(Các lập trình viên nhân bản các trường để tối ưu hóa hiệu suất đọc.)
The root cause of this anomaly is the lack of atomic multi-document updates handled automatically by the database schema.
(Nguyên nhân gốc rễ của dị thường này là sự thiếu vắng các cập nhật đa tài liệu nguyên tử được xử lý tự động bởi lược đồ cơ sở dữ liệu.)
If the application crashes right after updating the `users` collection but before updating the `orders` collection, the system enters an inconsistent state.
(Nếu ứng dụng bị sập ngay sau khi cập nhật bộ sưu tập `users` nhưng trước khi cập nhật bộ sưu tập `orders`, hệ thống sẽ rơi vào trạng thái không nhất quán.)
Furthermore, concurrent requests can create Race Conditions if not managed carefully.
(Hơn nữa, các yêu cầu đồng thời có thể tạo ra các Điều kiện Tương tranh (Race Conditions) nếu không được quản lý cẩn thận.)

## 4. Proposed Solutions
There are three main ways to resolve data duplication anomalies in MongoDB.
(Có ba cách chính để giải quyết các dị thường trùng lặp dữ liệu trong MongoDB.)
1. **Multi-Document Transactions (Giao dịch Đa tài liệu)**: Use MongoDB's ACID transactions (MongoDB 4.0+) to update all collections atomically. (Sử dụng các giao dịch ACID của MongoDB (MongoDB 4.0+) để cập nhật tất cả các bộ sưu tập một cách nguyên tử.)
2. **Eventual Consistency with Change Streams (Nhất quán Cuối cùng với Change Streams)**: Listen to changes in the `users` collection and asynchronously update the `orders` collection. (Lắng nghe các thay đổi trong bộ sưu tập `users` và cập nhật bất đồng bộ bộ sưu tập `orders`.)
3. **Schema Redesign - Avoid Unnecessary Denormalization (Thiết kế lại Lược đồ - Tránh Phi chuẩn hóa Không cần thiết)**: Only duplicate immutable data, and use `$lookup` for mutable data. (Chỉ nhân bản dữ liệu bất biến, và sử dụng `$lookup` cho dữ liệu có thể thay đổi.)

## 5. Solution Implementation
We will implement Solution 2 using MongoDB Change Streams in Spring Boot, as it provides excellent scalability without locking multiple documents.
(Chúng ta sẽ triển khai Giải pháp 2 sử dụng MongoDB Change Streams trong Spring Boot, vì nó cung cấp khả năng mở rộng tuyệt vời mà không cần khóa nhiều tài liệu.)

```java
import com.mongodb.client.model.changestream.OperationType;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.data.mongodb.core.MongoTemplate;
import org.springframework.data.mongodb.core.messaging.ChangeStreamRequest;
import org.springframework.data.mongodb.core.messaging.DefaultMessageListenerContainer;
import org.springframework.data.mongodb.core.messaging.MessageListenerContainer;
import org.springframework.data.mongodb.core.query.Criteria;
import org.springframework.data.mongodb.core.query.Query;
import org.springframework.data.mongodb.core.query.Update;

@Configuration
public class MongoChangeStreamConfig {

    @Bean
    public MessageListenerContainer messageListenerContainer(MongoTemplate mongoTemplate) {
        MessageListenerContainer container = new DefaultMessageListenerContainer(mongoTemplate);
        container.start();
        
        // Listen to changes in 'users' collection
        // (Lắng nghe các thay đổi trong bộ sưu tập 'users')
        ChangeStreamRequest<User> request = ChangeStreamRequest.builder()
            .collection("users")
            .publishTo(message -> {
                if (message.getRaw() != null && message.getRaw().getOperationType() == OperationType.UPDATE) {
                    String userId = message.getRaw().getDocumentKey().getObjectId("_id").getValue().toHexString();
                    
                    // Extract the updated name if it exists in the updated fields
                    // (Trích xuất tên được cập nhật nếu nó tồn tại trong các trường được cập nhật)
                    var updatedFields = message.getRaw().getUpdateDescription().getUpdatedFields();
                    if (updatedFields != null && updatedFields.containsKey("name")) {
                        String newName = updatedFields.getString("name").getValue();
                        
                        // Asynchronously update duplicated data in orders
                        // (Cập nhật bất đồng bộ dữ liệu trùng lặp trong orders)
                        Query query = new Query(Criteria.where("user.id").is(userId));
                        Update update = new Update().set("user.name", newName);
                        mongoTemplate.updateMulti(query, update, Order.class);
                    }
                }
            })
            .build();
            
        container.register(request, User.class);
        return container;
    }
}
```

This guarantees that whenever a user's name is updated, the change is propagated to the `orders` collection automatically and asynchronously.
(Điều này đảm bảo rằng bất cứ khi nào tên của người dùng được cập nhật, sự thay đổi đó sẽ được lan truyền đến bộ sưu tập `orders` một cách tự động và bất đồng bộ.)

## 6. Trade-offs (Ưu/Nhược điểm)

| Solution (Giải pháp) | Pros (Ưu điểm) | Cons (Nhược điểm) |
| --- | --- | --- |
| **Multi-Document Transactions (Giao dịch Đa tài liệu)** | Absolute consistency (Nhất quán tuyệt đối). Prevents reading stale data (Ngăn chặn việc đọc dữ liệu cũ). | High latency and lock contention (Độ trễ cao và cạnh tranh khóa). Impacts write performance (Ảnh hưởng hiệu suất ghi). |
| **Change Streams (Luồng Thay đổi)** | High write throughput (Thông lượng ghi cao). Decoupled architecture (Kiến trúc tách rời). | Eventual Consistency means users might briefly see old data (Nhất quán Cuối cùng có nghĩa là người dùng có thể thấy dữ liệu cũ trong chốc lát). |
| **Avoid Denormalization (Tránh Phi chuẩn hóa)** | Single source of truth (Nguồn sự thật duy nhất). No update anomalies (Không có dị thường cập nhật). | High read latency due to `$lookup` operations (Độ trễ đọc cao do các phép toán `$lookup`). |

## 7. Best Practices (Thực hành chuẩn)
Apply the "Extended Reference" pattern carefully.
(Áp dụng mẫu "Tham chiếu Mở rộng" một cách cẩn thận.)
Only denormalize data that is read frequently but changed rarely.
(Chỉ phi chuẩn hóa dữ liệu được đọc thường xuyên nhưng hiếm khi thay đổi.)
If you must duplicate mutable data, use Event-Driven Architecture (like Kafka or MongoDB Change Streams) to propagate changes and achieve Eventual Consistency.
(Nếu bạn phải nhân bản dữ liệu có thể thay đổi, hãy sử dụng Kiến trúc Hướng Sự kiện (như Kafka hoặc MongoDB Change Streams) để lan truyền các thay đổi và đạt được Tính nhất quán Cuối cùng.)
Avoid using multi-document transactions in MongoDB unless strictly required for critical financial operations, as they significantly reduce the database's horizontal scalability.
(Tránh sử dụng các giao dịch đa tài liệu trong MongoDB trừ khi thực sự cần thiết cho các hoạt động tài chính quan trọng, vì chúng làm giảm đáng kể khả năng mở rộng ngang của cơ sở dữ liệu.)
