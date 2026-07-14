# Chương 06: Bounded Context Identification (Nhận diện Bounded Context)

## 1. Problem Context (Bối cảnh Vấn đề)
Trong giai đoạn đầu phát triển ứng dụng, các nhóm kỹ sư thường thiết kế một mô hình dữ liệu dùng chung cho toàn bộ hệ thống (Enterprise Data Model). Các thực thể cốt lõi như `User`, `Product`, hay `Order` được sử dụng xuyên suốt qua nhiều module khác nhau (ví dụ: module thanh toán, module giao hàng, module hỗ trợ khách hàng). Khi hệ thống phát triển, các thực thể này phình to trở thành "God Classes" với hàng trăm trường dữ liệu và phương thức. Bất kỳ sự thay đổi nào từ một phòng ban (ví dụ: thêm trường `loyalty_points` cho marketing) cũng có nguy cơ làm hỏng logic của phòng ban khác (ví dụ: module kế toán bị lỗi do thay đổi cấu trúc bảng `users`).

## 2. Problematic Code/Config
Dưới đây là một ví dụ điển hình về "God Class" trong một hệ thống nguyên khối (Monolith) sử dụng Spring Boot và JPA, nơi thực thể `User` chứa dữ liệu của nhiều miền nghiệp vụ khác nhau.

```java
@Entity
@Table(name = "users")
public class User {
    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    // Identity & Access Management (IAM)
    private String username;
    private String passwordHash;
    private String email;
    private boolean isEmailVerified;

    // E-Commerce / Shipping
    private String shippingAddress;
    private String zipCode;
    private boolean isPremiumShipping;

    // Billing & Payment
    private String creditCardToken;
    private String taxId;
    private BigDecimal currentBalance;

    // Customer Support / CRM
    private int supportTicketsOpened;
    private String lastContactedDate;

    // God object methods handling mixed responsibilities
    public void processPayment(BigDecimal amount) { /* ... */ }
    public void shipItem(Item item) { /* ... */ }
    public void verifyEmail(String token) { /* ... */ }
}
```

## 3. Root Cause Analysis
- **Thiếu ranh giới ngữ nghĩa (Lack of Semantic Boundaries)**: Thuật ngữ `User` mang ý nghĩa khác nhau tùy thuộc vào ngữ cảnh. Đối với hệ thống thanh toán (Billing), `User` là một `Payer` (người thanh toán). Đối với hệ thống giao hàng (Shipping), `User` là một `Recipient` (người nhận). Việc ép buộc tất cả các ngữ cảnh này vào một lớp duy nhất làm mất đi tính biểu đạt của miền nghiệp vụ (Ubiquitous Language).
- **Vi phạm nguyên tắc SRP (Single Responsibility Principle)**: Lớp `User` đang gánh vác quá nhiều trách nhiệm. Nó bị thay đổi vì các lý do hoàn toàn độc lập với nhau (ví dụ: thay đổi cổng thanh toán và thay đổi đối tác giao hàng).
- **Coupling cao ở tầng Database**: Do dùng chung một bảng `users`, các transaction từ nhiều module khác nhau (thanh toán, xác thực, giao hàng) liên tục tranh chấp khóa (lock contention) trên cùng một hàng dữ liệu, gây ra các vấn đề về hiệu suất và bế tắc (deadlock) trong môi trường có độ trễ cao.

## 4. Proposed Solutions
- **Phân tách thực thể theo Bounded Context (DDD)**: Nhận diện các Bounded Context độc lập (ví dụ: `IdentityContext`, `BillingContext`, `ShippingContext`). Tái cấu trúc mô hình dữ liệu sao cho mỗi ngữ cảnh sở hữu một phiên bản riêng của khái niệm `User` với các thuộc tính chỉ phục vụ riêng cho ngữ cảnh đó.
- **Sử dụng ID làm điểm liên kết (Correlation ID)**: Các thực thể ở các ngữ cảnh khác nhau không tham chiếu trực tiếp đến nhau bằng Object Reference (trong OOP) hoặc Foreign Key (trong RDBMS một cách cứng nhắc) mà liên kết thông qua một định danh duy nhất (ví dụ: `userId`).
- **Tách biệt Database (Database per Service/Context)**: Nếu hướng đến kiến trúc Microservices, mỗi Bounded Context nên có một database riêng biệt để hoàn toàn loại bỏ Database Coupling.

## 5. Solution Implementation
Phân tách "God Class" thành các thực thể nhỏ gọn, tập trung vào miền nghiệp vụ cụ thể thuộc các Bounded Context khác nhau.

**Trong Identity & Access Context:**
```java
package com.company.identity.domain;

@Entity
@Table(name = "iam_users")
public class User {
    @Id
    private UUID id; // Global unique identifier
    
    private String username;
    private String passwordHash;
    private String email;
    
    public void changePassword(String newHash) { /* ... */ }
}
```

**Trong Billing Context:**
```java
package com.company.billing.domain;

@Entity
@Table(name = "billing_customers")
public class Customer {
    @Id
    private UUID customerId; // Matches the User ID from Identity context
    
    private String creditCardToken;
    private String taxId;
    private BigDecimal currentBalance;
    
    public void charge(BigDecimal amount) { /* ... */ }
}
```

**Trong Shipping Context:**
```java
package com.company.shipping.domain;

@Entity
@Table(name = "shipping_recipients")
public class Recipient {
    @Id
    private UUID recipientId; // Matches the User ID from Identity context
    
    private String shippingAddress;
    private String zipCode;
    
    public void generateShippingLabel(Order order) { /* ... */ }
}
```

## 6. Trade-offs (Ưu/Nhược điểm)

| Yếu tố đánh giá | Mô hình God Class (Nguyên khối) | Mô hình Bounded Contexts (DDD) |
| :--- | :--- | :--- |
| **Tính đơn giản (Simplicity)** | Dễ hiểu cho người mới, truy vấn đơn giản (chỉ 1 bảng). | Phức tạp hơn, yêu cầu kiến thức về DDD và tích hợp dữ liệu (Eventual Consistency). |
| **Độ độc lập (Autonomy)** | Rất thấp. Một team thay đổi có thể làm hỏng team khác. | Rất cao. Các team có thể phát triển, deploy và mở rộng hoàn toàn độc lập. |
| **Hiệu năng Database** | Dễ gặp Lock Contention, bảng phình to (vài trăm cột). | Tối ưu cho từng ngữ cảnh, lock được giới hạn trong từng context cụ thể. |
| **Tính toàn vẹn dữ liệu** | Đảm bảo ACID dễ dàng qua Database Transaction (Local). | Đòi hỏi mô hình Saga Pattern hoặc Outbox Pattern cho Distributed Transactions. |

## 7. Best Practices (Thực hành chuẩn)
- **Tổ chức Event Storming**: Sử dụng các buổi workshop Event Storming cùng với các chuyên gia miền (Domain Experts) để khám phá ngôn ngữ chung (Ubiquitous Language) và xác định ranh giới tự nhiên của các hệ thống.
- **Tuân thủ quy tắc "Chỉ chia sẻ ID"**: Giữa các Bounded Context, không bao giờ chia sẻ toàn bộ đối tượng (Object instances). Chỉ chia sẻ định danh (IDs) để giữ cho các giới hạn được phân tách lỏng lẻo (loosely coupled).
- **Xây dựng Anti-Corruption Layer (ACL)**: Khi một Bounded Context mới cần giao tiếp với hệ thống nguyên khối cũ (Legacy System), hãy tạo một ACL để dịch chuyển dữ liệu từ mô hình cũ sang ngôn ngữ của mô hình mới, ngăn chặn việc thiết kế tồi "rò rỉ" sang hệ thống mới.
- **Sử dụng Domain Events cho việc giao tiếp**: Khi một `User` được tạo trong `IdentityContext`, hãy phát ra một sự kiện `UserRegisteredEvent` qua Kafka/RabbitMQ để `BillingContext` và `ShippingContext` có thể lắng nghe và khởi tạo các thực thể `Customer` và `Recipient` tương ứng một cách bất đồng bộ.
