# 08-Improper-Bean-Lifecycle

## 1. Problem Context (Bối cảnh Vấn đề)
Trong quá trình phát triển ứng dụng Spring Boot, việc quản lý vòng đời Bean (Bean Lifecycle) là vô cùng quan trọng. Lỗi vòng đời Bean (Improper Bean Lifecycle) thường xuyên xảy ra khi các nhà phát triển cố gắng:
- Truy cập vào các dependencies được tiêm bằng Field Injection (sử dụng `@Autowired`) bên trong Constructor.
- Thực hiện các tác vụ I/O nặng (kết nối cơ sở dữ liệu, gọi API bên ngoài) bên trong các phương thức được đánh dấu `@PostConstruct`, làm chặn luồng khởi tạo chính của Spring.
- Bỏ qua việc giải phóng tài nguyên trong `@PreDestroy`, dẫn đến rò rỉ bộ nhớ (Memory Leak) hoặc rò rỉ kết nối (Connection Leak) khi ứng dụng tắt (Shutdown).

Những sai lầm này gây ra lỗi khởi động (Crash on startup), treo ứng dụng, hoặc các vấn đề nghiêm trọng về hiệu năng trong môi trường Enterprise.

## 2. Problematic Code/Config
Đoạn mã sau minh họa sự vi phạm nghiêm trọng trong việc sử dụng vòng đời Bean.

```java
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Service;
import javax.annotation.PostConstruct;

@Service
public class PaymentProcessingService {

    @Autowired
    private ExternalPaymentGateway gateway;

    public PaymentProcessingService() {
        // Lỗi 1: Truy cập Field được inject trong Constructor
        // 'gateway' lúc này luôn là null, dẫn đến NullPointerException
        System.out.println("Khởi tạo dịch vụ với gateway: " + gateway.getGatewayName());
    }

    @PostConstruct
    public void initialize() {
        // Lỗi 2: Thực thi tác vụ chặn (Blocking Task) trong @PostConstruct
        // Giả sử warm-up mất 30 giây, điều này sẽ chặn luồng main và làm chậm toàn bộ Spring Boot startup
        gateway.warmupConnections();
    }
}
```

## 3. Root Cause Analysis
- **Lỗi 1 (NullPointerException trong Constructor):** Trong vòng đời của một Spring Bean, quá trình khởi tạo (Instantiation) qua Constructor luôn diễn ra **trước** quá trình bơm phụ thuộc (Dependency Injection - Populate Properties). Do đó, khi Constructor đang chạy, các trường `@Autowired` vẫn chưa được Spring xử lý và có giá trị mặc định là `null`.
- **Lỗi 2 (Blocking I/O trong `@PostConstruct`):** Spring khởi tạo ApplicationContext một cách đồng bộ trên một luồng chính. Bất kỳ tác vụ tốn thời gian nào trong `@PostConstruct` sẽ đóng băng quá trình khởi tạo của các Bean còn lại. Trong môi trường Cloud/Kubernetes, việc này có thể khiến ứng dụng vi phạm thời gian chờ khởi động (Startup Probe Timeout), dẫn đến việc container bị khởi động lại liên tục (CrashLoopBackOff).

## 4. Proposed Solutions
- **Giải pháp 1:** Sử dụng **Constructor Injection** thay vì Field Injection. Constructor Injection yêu cầu các dependencies phải được khởi tạo và truyền vào trước khi Bean được tạo ra, ngăn ngừa lỗi `NullPointerException`.
- **Giải pháp 2:** Chuyển các tác vụ khởi tạo mất nhiều thời gian (Network I/O, Database Caching) ra khỏi `@PostConstruct`. Thay vào đó, sử dụng các sự kiện vòng đời (Lifecycle Events) như `ApplicationReadyEvent` hoặc `CommandLineRunner`/`ApplicationRunner`.
- **Giải pháp 3:** Thực hiện việc giải phóng tài nguyên một cách an toàn bằng `@PreDestroy`.

## 5. Solution Implementation
Đoạn mã dưới đây là phiên bản đã được chuẩn hóa, khắc phục triệt để các vấn đề vòng đời.

```java
import org.springframework.boot.context.event.ApplicationReadyEvent;
import org.springframework.context.event.EventListener;
import org.springframework.stereotype.Service;
import javax.annotation.PreDestroy;

@Service
public class PaymentProcessingService {

    // Khuyến nghị: Đánh dấu dependency là final để đảm bảo tính bất biến
    private final ExternalPaymentGateway gateway;

    // Giải pháp 1: Sử dụng Constructor Injection
    // Spring sẽ đảm bảo 'gateway' được inject và không null trước khi gọi constructor
    public PaymentProcessingService(ExternalPaymentGateway gateway) {
        this.gateway = gateway;
        System.out.println("Khởi tạo dịch vụ với gateway: " + this.gateway.getGatewayName());
    }

    // Giải pháp 2: Sử dụng ApplicationReadyEvent thay cho @PostConstruct
    // Sự kiện này được kích hoạt sau khi Spring ApplicationContext đã khởi động thành công
    @EventListener(ApplicationReadyEvent.class)
    public void onApplicationReady() {
        System.out.println("Context đã sẵn sàng. Bắt đầu quá trình warm-up bất đồng bộ...");
        // Tác vụ nặng giờ đây không còn chặn quá trình khởi động của Spring
        gateway.warmupConnections();
    }

    // Giải pháp 3: Đảm bảo Graceful Shutdown
    @PreDestroy
    public void destroy() {
        System.out.println("Giải phóng tài nguyên hệ thống...");
        gateway.closeConnections();
    }
}
```

## 6. Trade-offs (Ưu/Nhược điểm)

| Giải Pháp | Ưu Điểm | Nhược Điểm |
| --- | --- | --- |
| **Constructor Injection** | Đảm bảo tính bất biến (immutability), tránh `NullPointerException`, dễ dàng Unit Test mà không cần nạp Spring Context. Báo lỗi `Circular Dependency` ngay lập tức. | Nếu Bean có quá nhiều dependencies, danh sách tham số constructor sẽ rất dài (dấu hiệu vi phạm Single Responsibility Principle). |
| **ApplicationReadyEvent** | Ngăn chặn việc làm chậm quá trình boot-up của Spring ApplicationContext. Ứng dụng báo "Up" nhanh chóng với nền tảng quản lý (VD: Kubernetes). | Cần cấu hình cẩn thận Readiness Probe. Nếu ứng dụng bắt đầu nhận request HTTP trước khi quá trình warm-up hoàn tất, có thể xảy ra lỗi. |
| **Khởi tạo qua @PostConstruct** | Logic khởi tạo đơn giản, dễ đọc, phù hợp với các tác vụ In-memory siêu nhẹ (VD: cấp phát ArrayList). | Không thể xử lý bất kỳ tác vụ I/O chậm nào, tiềm ẩn nguy cơ Timeout nghiêm trọng. |

## 7. Best Practices (Thực hành chuẩn)
- **Từ chối hoàn toàn Field Injection:** Không sử dụng `@Autowired` trên các thuộc tính. Việc sử dụng Constructor Injection là tiêu chuẩn số một trong phát triển ứng dụng Java/Spring hiện đại.
- **Quy tắc cho @PostConstruct:** Chỉ sử dụng `@PostConstruct` để kiểm tra độ hợp lệ của các biến môi trường cấu hình (Validation) hoặc khởi tạo dữ liệu trong bộ nhớ siêu nhanh.
- **Đồng bộ hóa với Kubernetes Probes:** Nếu sử dụng `ApplicationReadyEvent` cho các thao tác khởi động nặng, hãy đảm bảo rằng **Readiness Probe** của Kubernetes (hoặc Load Balancer) không định tuyến lưu lượng truy cập (traffic) vào ứng dụng cho đến khi quá trình này báo cáo trạng thái thành công. Điều này thường đạt được bằng cách kết hợp với Spring Boot Actuator `/actuator/health/readiness`.
- **Triển khai Graceful Shutdown:** Đảm bảo toàn bộ tài nguyên ngoại vi (Database Connection Pools, Kafka Producers/Consumers) được đóng an toàn bằng `@PreDestroy` hoặc `DisposableBean` để ngăn chặn rò rỉ tài nguyên.
