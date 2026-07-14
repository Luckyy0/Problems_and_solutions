# 10. Shared Database Anti-Pattern

## 1. Problem Context (Bối cảnh Vấn đề)
Trong kiến trúc Microservices, một sai lầm phổ biến trong quá trình chuyển đổi từ hệ thống Monolithic (nguyên khối) là việc tách mã nguồn thành các dịch vụ độc lập nhưng vẫn giữ lại một cơ sở dữ liệu (database) dùng chung duy nhất (Shared Database). Việc chia sẻ cơ sở dữ liệu giữa nhiều dịch vụ có thể giúp quá trình di chuyển ban đầu nhanh chóng hơn và giảm thiểu việc phải xử lý tính nhất quán phân tán (distributed consistency). Tuy nhiên, cách tiếp cận này tạo ra một điểm nghẽn cổ chai (bottleneck) nghiêm trọng, phá vỡ tính đóng gói (encapsulation), và gây ra sự phụ thuộc chặt chẽ (tight coupling) giữa các microservices. Khi tải hệ thống tăng lên, hiệu suất giảm sút đáng kể, việc nâng cấp cấu trúc bảng dữ liệu trở nên cực kỳ rủi ro vì nó có thể làm sập nhiều dịch vụ cùng lúc.

## 2. Problematic Code/Config
Sự cố thường không nằm ở mã nguồn cụ thể mà nằm ở cấu hình kết nối và thiết kế mô hình cơ sở dữ liệu. Dưới đây là ví dụ cấu hình Spring Boot khi nhiều service cùng kết nối trực tiếp đến một schema.

```yaml
# Order Service application.yml
spring:
  datasource:
    url: jdbc:postgresql://db-master.internal:5432/ecommerce_db
    username: ecommerce_user
    password: password
```

```yaml
# Inventory Service application.yml
spring:
  datasource:
    url: jdbc:postgresql://db-master.internal:5432/ecommerce_db
    username: ecommerce_user
    password: password
```

Trong cơ sở dữ liệu, `ecommerce_db` chứa cả bảng `orders` và bảng `inventory`. Bất kỳ thay đổi cấu trúc nào trên bảng `inventory` (ví dụ: đổi kiểu dữ liệu cột) đòi hỏi cả Order Service và Inventory Service phải cập nhật cùng lúc để tránh gây lỗi runtime.

## 3. Root Cause Analysis
- **Phá vỡ ranh giới Service (Coupling at the database level)**: Trong Microservices, mỗi dịch vụ phải quản lý độc lập dữ liệu và logic nghiệp vụ của riêng mình. Khi dùng chung database, sự tích hợp (integration) xảy ra ở tầng cơ sở dữ liệu chứ không phải qua API, làm mất đi lợi ích độc lập của microservices.
- **Xung đột tài nguyên (Resource Contention)**: Các dịch vụ có đặc thù tải khác nhau (ví dụ: Report Service thiên về Read với các câu query phức tạp, Order Service thiên về Write nhanh) tranh giành cùng một tài nguyên CPU, Memory và IOPS của database, dẫn tới tình trạng "Noisy Neighbor" (Hàng xóm ồn ào). Một query tốn kém từ một service có thể khóa bảng (table lock) hoặc làm cạn kiệt Connection Pool, gây sập toàn bộ các service khác.
- **Khó khăn trong mở rộng (Scalability limitations)**: Không thể mở rộng linh hoạt cơ sở dữ liệu theo nhu cầu của từng dịch vụ. Service yêu cầu NoSQL không thể sử dụng RDBMS dùng chung một cách tối ưu.

## 4. Proposed Solutions
1. **Database per Service (Cơ sở dữ liệu trên mỗi dịch vụ)**: Tách cơ sở dữ liệu vật lý riêng biệt cho từng microservice.
2. **Schema per Service (Lược đồ trên mỗi dịch vụ)**: Sử dụng chung một database server vật lý nhưng tạo schema riêng biệt. Giúp cách ly cấu trúc dữ liệu, tiết kiệm chi phí hạ tầng ban đầu.
3. **Table per Service (Bảng trên mỗi dịch vụ)**: Sử dụng chung schema nhưng phân quyền nghiêm ngặt để service nào chỉ được truy cập các bảng của nó. Tuy nhiên, cách này vẫn không khắc phục triệt để vấn đề "Noisy Neighbor".

Giải pháp triệt để và phù hợp nhất cho Enterprise là **Database per Service** kết hợp với kiến trúc **Event-Driven** để đồng bộ dữ liệu.

## 5. Solution Implementation
Triển khai giải pháp **Database per Service** và giao tiếp qua API hoặc Message Broker (Kafka) để đảm bảo tính nhất quán cuối (Eventual Consistency).

**Cấu hình hạ tầng độc lập:**

```yaml
# Order Service application.yml
spring:
  datasource:
    url: jdbc:postgresql://order-db.internal:5432/order_db
    username: order_user
    password: secure_password
```

```yaml
# Inventory Service application.yml
spring:
  datasource:
    url: jdbc:postgresql://inventory-db.internal:5432/inventory_db
    username: inventory_user
    password: secure_password
```

**Đồng bộ dữ liệu bằng Outbox Pattern và Kafka:**
Khi Order Service cần cập nhật số lượng tồn kho, thay vì cập nhật trực tiếp vào bảng `inventory` thông qua transaction dùng chung, nó lưu vào một bảng `outbox` và phát một sự kiện `OrderCreatedEvent`.

```java
@Service
@Transactional
public class OrderService {
    
    private final OrderRepository orderRepository;
    private final OutboxEventRepository outboxEventRepository;
    
    public void createOrder(OrderRequest request) {
        // 1. Lưu Order vào Order Database
        Order order = new Order(request.getProductId(), request.getQuantity());
        orderRepository.save(order);
        
        // 2. Lưu Event vào Outbox table trong cùng một Transaction
        OutboxEvent event = new OutboxEvent(
            UUID.randomUUID(),
            "OrderCreated",
            serializeToJson(order)
        );
        outboxEventRepository.save(event);
    }
}
```

Inventory Service sẽ tiêu thụ sự kiện từ Kafka để tự cập nhật cơ sở dữ liệu của mình:

```java
@Service
public class InventoryEventListener {

    private final InventoryService inventoryService;

    @KafkaListener(topics = "order-events", groupId = "inventory-group")
    public void handleOrderCreatedEvent(String eventPayload) {
        OrderCreatedEvent event = deserialize(eventPayload);
        // Cập nhật tồn kho trong Inventory Database
        inventoryService.deductInventory(event.getProductId(), event.getQuantity());
    }
}
```

## 6. Trade-offs (Ưu/Nhược điểm)

| Tiêu chí | Shared Database | Database per Service |
| :--- | :--- | :--- |
| **Tính độc lập (Decoupling)** | Thấp - Rất dễ xảy ra xung đột khi thay đổi schema. | Cao - Các service hoàn toàn tự chủ cấu trúc dữ liệu. |
| **Khả năng mở rộng (Scalability)** | Giới hạn bởi server database dùng chung. | Linh hoạt - Từng database có thể mở rộng (Scale-up/out) theo nhu cầu tải riêng biệt. |
| **Bảo mật và Phân quyền** | Khó quản lý ở cấp độ bảng. | Tốt - Tách biệt kết nối và quyền hạn ở cấp network/database. |
| **Tính nhất quán dữ liệu (Consistency)**| Nhất quán tức thì (ACID/Strong Consistency). | Nhất quán cuối (Eventual Consistency), cần xử lý SAGA hoặc Two-Phase Commit. |
| **Chi phí vận hành & Hạ tầng** | Thấp - Quản lý duy nhất một cluster database. | Cao - Phải quản lý nhiều cluster database và hệ thống Message Broker (như Kafka). |

## 7. Best Practices (Thực hành chuẩn)
- Bắt buộc áp dụng **Database per Service** ngay từ khi thiết kế kiến trúc Microservices để tránh nợ kỹ thuật (Technical Debt) khổng lồ về sau.
- Nếu chi phí cơ sở hạ tầng là một trở ngại đối với startup nhỏ, hãy khởi đầu bằng **Schema per Service** trên cùng một Instance Database, tạo tiền đề để tách cluster vật lý sau này mà không phải sửa đổi code.
- Tuyệt đối không chia sẻ kết nối cơ sở dữ liệu qua các dự án. Giao tiếp giữa các module phải thực hiện thông qua API/gRPC nội bộ hoặc các hệ thống event streaming (Kafka, RabbitMQ).
- Áp dụng **Saga Pattern** (Choreography hoặc Orchestration) khi cần thực thi các business transaction phân tán trải dài trên nhiều services. Sử dụng **Outbox Pattern** để ngăn chặn mất sự kiện do hệ thống sập giữa lúc ghi vào database và đẩy sự kiện lên message broker.
