# 07. Domain-Driven Design Common Mistakes

## 1. Problem Context (Bối cảnh Vấn đề)
Domain-Driven Design (DDD) is often misunderstood by teams adopting it, leading to a system that uses DDD terminology but actually implements a procedural, data-driven architecture.
(Thiết kế Hướng Miền (DDD) thường bị hiểu sai bởi các đội ngũ khi áp dụng, dẫn đến một hệ thống sử dụng thuật ngữ DDD nhưng thực chất lại triển khai kiến trúc hướng dữ liệu, thủ tục.)
A typical mistake is creating an Anemic Domain Model where entities are just data bags with getters and setters, and all business logic resides in "Services".
(Một sai lầm điển hình là tạo ra Mô hình Miền Thiếu máu nơi các thực thể chỉ là các túi chứa dữ liệu với các phương thức getter và setter, và toàn bộ logic nghiệp vụ nằm trong các "Service".)
This leads to scattered logic, duplication, and makes the domain model useless for managing complexity.
(Điều này dẫn đến logic bị phân tán, trùng lặp và làm cho mô hình miền trở nên vô dụng trong việc quản lý độ phức tạp.)

## 2. Problematic Code/Config
This is an example of an Anemic Domain Model.
(Đây là một ví dụ về Mô hình Miền Thiếu máu.)

```java
// English: Anemic Domain Entity which acts only as a data container.
// Vietnamese: Thực thể Miền Thiếu máu chỉ đóng vai trò như một bộ chứa dữ liệu.
@Entity
public class Order {
    private Long id;
    private List<OrderItem> items;
    private OrderStatus status;
    private BigDecimal totalAmount;

    // English: Getters and Setters without behavior.
    // Vietnamese: Các getter và setter không có hành vi.
    public OrderStatus getStatus() { return status; }
    public void setStatus(OrderStatus status) { this.status = status; }
    public BigDecimal getTotalAmount() { return totalAmount; }
    public void setTotalAmount(BigDecimal totalAmount) { this.totalAmount = totalAmount; }
    public List<OrderItem> getItems() { return items; }
    public void setItems(List<OrderItem> items) { this.items = items; }
}

// English: Transaction script disguised as a Domain Service.
// Vietnamese: Kịch bản giao dịch ngụy trang thành một Domain Service.
@Service
public class OrderService {
    @Autowired
    private OrderRepository orderRepository;

    public void checkout(Long orderId) {
        Order order = orderRepository.findById(orderId).orElseThrow();
        
        // English: Business logic is exposed and duplicated outside the entity.
        // Vietnamese: Logic nghiệp vụ bị phơi bày và trùng lặp bên ngoài thực thể.
        if (order.getStatus() != OrderStatus.PENDING) {
            throw new IllegalStateException("Order is not pending");
        }
        
        BigDecimal total = BigDecimal.ZERO;
        for (OrderItem item : order.getItems()) {
            total = total.add(item.getPrice().multiply(new BigDecimal(item.getQuantity())));
        }
        
        order.setTotalAmount(total);
        order.setStatus(OrderStatus.CONFIRMED);
        
        orderRepository.save(order);
    }
}
```

## 3. Root Cause Analysis
Engineers often approach DDD with a database-first mindset, focusing on how data is stored rather than how the business operates.
(Các kỹ sư thường tiếp cận DDD với tư duy ưu tiên cơ sở dữ liệu, tập trung vào cách dữ liệu được lưu trữ thay vì cách nghiệp vụ vận hành.)
By exposing internal state through setters, entities lose control over their invariants, violating encapsulation.
(Bằng cách phơi bày trạng thái bên trong thông qua các setter, các thực thể mất quyền kiểm soát các bất biến của chúng, vi phạm tính đóng gói.)
Services become bloated "God Classes" that orchestrate state changes, turning the application into a Transaction Script architecture.
(Các Service trở nên cồng kềnh thành các "Lớp Thần thánh" điều phối các thay đổi trạng thái, biến ứng dụng thành kiến trúc Kịch bản Giao dịch.)
Consequently, the Ubiquitous Language is not reflected in the code, widening the gap between business experts and developers.
(Hậu quả là, Ngôn ngữ Phổ quát không được phản ánh trong mã nguồn, nới rộng khoảng cách giữa các chuyên gia nghiệp vụ và các nhà phát triển.)

## 4. Proposed Solutions
First, implement a Rich Domain Model where entities encapsulate both state and behavior.
(Đầu tiên, triển khai một Mô hình Miền Phong phú nơi các thực thể đóng gói cả trạng thái và hành vi.)
Second, remove setters and require state changes to occur through meaningful business methods.
(Thứ hai, loại bỏ các setter và yêu cầu các thay đổi trạng thái diễn ra thông qua các phương thức nghiệp vụ có ý nghĩa.)
Third, use Value Objects for concepts that measure, quantify, or describe things in the domain.
(Thứ ba, sử dụng Đối tượng Giá trị cho các khái niệm đo lường, định lượng hoặc mô tả các thực thể trong miền.)
Finally, push business rules and invariant checks into the Aggregate Root.
(Cuối cùng, đẩy các quy tắc nghiệp vụ và kiểm tra bất biến vào Gốc Tập hợp.)

## 5. Solution Implementation
The refactored code correctly implements a Rich Domain Model.
(Mã nguồn được tái cấu trúc triển khai đúng Mô hình Miền Phong phú.)

```java
// English: Value Object for Money
// Vietnamese: Đối tượng Giá trị cho Tiền
@Embeddable
public class Money {
    private BigDecimal amount;
    
    // English: Encapsulated logic for calculation.
    // Vietnamese: Logic tính toán được đóng gói.
    public Money add(Money other) {
        return new Money(this.amount.add(other.amount));
    }
}

// English: Rich Domain Model - Aggregate Root
// Vietnamese: Mô hình Miền Phong phú - Gốc Tập hợp
@Entity
public class Order {
    @Id
    private Long id;
    
    @OneToMany(cascade = CascadeType.ALL, orphanRemoval = true)
    private List<OrderItem> items = new ArrayList<>();
    
    @Enumerated(EnumType.STRING)
    private OrderStatus status;
    
    @Embedded
    private Money totalAmount;

    // English: Protected constructor for ORM only.
    // Vietnamese: Constructor được bảo vệ chỉ dành cho ORM.
    protected Order() {}

    public Order() {
        this.status = OrderStatus.PENDING;
        this.totalAmount = new Money(BigDecimal.ZERO);
    }

    // English: Behavior method enforcing invariants.
    // Vietnamese: Phương thức hành vi thực thi các bất biến.
    public void confirm() {
        if (this.status != OrderStatus.PENDING) {
            throw new DomainException("Only pending orders can be confirmed.");
        }
        if (this.items.isEmpty()) {
            throw new DomainException("Cannot confirm an empty order.");
        }
        this.status = OrderStatus.CONFIRMED;
    }

    // English: Only Getters are exposed, NO SETTERS.
    // Vietnamese: Chỉ có các Getter được phơi bày, KHÔNG CÓ SETTER.
    public OrderStatus getStatus() { return status; }
    public Money getTotalAmount() { return totalAmount; }
}

// English: Application Service merely coordinates, delegating logic to the domain.
// Vietnamese: Application Service chỉ điều phối, ủy quyền logic cho miền.
@Service
public class OrderCheckoutUseCase {
    @Autowired
    private OrderRepository orderRepository;

    @Transactional
    public void execute(Long orderId) {
        Order order = orderRepository.findById(orderId)
            .orElseThrow(() -> new EntityNotFoundException("Order not found"));
            
        // English: Domain logic execution.
        // Vietnamese: Thực thi logic miền.
        order.confirm();
        
        orderRepository.save(order);
    }
}
```

## 6. Trade-offs (Ưu/Nhược điểm)
This table compares the approaches.
(Bảng này so sánh các cách tiếp cận.)

| Aspect (Khía cạnh) | Anemic Domain Model (Mô hình Miền Thiếu máu) | Rich Domain Model (Mô hình Miền Phong phú) |
| --- | --- | --- |
| Simplicity (Độ đơn giản) | High initially; easy to scaffold. (Cao ban đầu; dễ dàng tạo bộ khung.) | Steeper learning curve. (Đường cong học tập dốc hơn.) |
| Encapsulation (Tính đóng gói) | Poor; state is manipulated everywhere. (Kém; trạng thái bị thao tác khắp nơi.) | Excellent; invariants are protected. (Xuất sắc; các bất biến được bảo vệ.) |
| Testability (Khả năng kiểm thử) | Hard; requires mocking databases and services. (Khó; yêu cầu giả lập cơ sở dữ liệu và service.) | Easy; business rules can be tested in isolation. (Dễ dàng; quy tắc nghiệp vụ có thể được kiểm thử độc lập.) |
| Refactoring (Tái cấu trúc) | High risk of breaking scattered logic. (Nguy cơ cao phá vỡ logic phân tán.) | Safe and localized within the Aggregate. (An toàn và cục bộ bên trong Tập hợp.) |

## 7. Best Practices (Thực hành chuẩn)
Always map your software components closely to the business concepts using the Ubiquitous Language.
(Luôn ánh xạ các thành phần phần mềm của bạn sát với các khái niệm nghiệp vụ bằng Ngôn ngữ Phổ quát.)
Avoid public setters in your Domain Entities; use intention-revealing methods instead.
(Tránh các setter công khai trong các Thực thể Miền của bạn; thay vào đó hãy sử dụng các phương thức thể hiện ý định.)
Keep Application Services thin by delegating all business logic and state transitions to the Aggregate Roots.
(Giữ cho các Application Service mỏng bằng cách ủy quyền toàn bộ logic nghiệp vụ và chuyển đổi trạng thái cho các Gốc Tập hợp.)
Treat the database as a persistence mechanism, not the core of your application design.
(Coi cơ sở dữ liệu như một cơ chế lưu trữ, không phải là cốt lõi của thiết kế ứng dụng của bạn.)
