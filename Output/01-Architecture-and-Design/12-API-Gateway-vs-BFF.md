# 12. API Gateway vs BFF (Backend for Frontend)

## 1. Problem Context (Bối cảnh Vấn đề)
Trong kiến trúc Microservices, hệ thống thường sử dụng một API Gateway tập trung (Monolithic API Gateway) duy nhất để phục vụ cho tất cả các loại client (Web App, Mobile App, Third-party API). Khi hệ thống phát triển, các client khác nhau đòi hỏi các định dạng dữ liệu, mức độ tổng hợp (aggregation), và giao thức khác nhau (ví dụ: Mobile cần payload nhỏ hơn Web). Sự dồn nén tất cả các logic xử lý, chuyển đổi dữ liệu và routing này vào một API Gateway duy nhất biến nó thành một "nút thắt cổ chai" (bottleneck), gây ra sự phụ thuộc chặt chẽ (tight coupling) giữa các đội phát triển Frontend và Backend.

## 2. Problematic Code/Config
Cấu hình Spring Cloud Gateway dưới đây thể hiện sự cồng kềnh khi phải xử lý chung cho cả Web và Mobile trong cùng một ứng dụng. Logic phân nhánh dựa trên `User-Agent` làm tăng độ phức tạp và nguy cơ lỗi.

```yaml
spring:
  cloud:
    gateway:
      routes:
        - id: product_service_web
          uri: lb://product-service
          predicates:
            - Path=/api/products/**
            - Header=User-Agent, .*Mozilla.*
          filters:
            - RewritePath=/api/products/(?<segment>.*), /$\{segment}
            # Add large aggregated data for web

        - id: product_service_mobile
          uri: lb://product-service
          predicates:
            - Path=/api/products/**
            - Header=User-Agent, .*Mobile.*
          filters:
            - RewritePath=/api/products/(?<segment>.*), /mobile/$\{segment}
            # Remove redundant fields for mobile
```

## 3. Root Cause Analysis
- **Vi phạm nguyên tắc Single Responsibility Principle (SRP):** API Gateway đang phải gánh vác quá nhiều trách nhiệm, từ xác thực (authentication), giới hạn tốc độ (rate limiting) cho đến việc biến đổi cấu trúc payload cho từng loại client riêng biệt.
- **Tắc nghẽn triển khai (Deployment Bottleneck):** Mỗi thay đổi từ đội Mobile hoặc đội Web đều yêu cầu phải cập nhật và triển khai lại toàn bộ API Gateway trung tâm. Điều này làm tăng rủi ro hệ thống và giảm tốc độ phát hành (time-to-market).
- **Over-fetching và Under-fetching:** Một API dùng chung cho tất cả client thường dẫn đến tình trạng trả về dữ liệu thừa thãi cho Mobile (gây lãng phí băng thông) hoặc không đủ dữ liệu cho Web (buộc Web phải gọi nhiều API liên tiếp).

## 4. Proposed Solutions
1. **Sử dụng mẫu kiến trúc BFF (Backend for Frontend):** Tách Monolithic API Gateway thành nhiều API Gateway nhỏ, mỗi Gateway phục vụ và được tối ưu hóa cho riêng biệt một loại client (Web BFF, Mobile BFF).
2. **Triển khai GraphQL Gateway:** Sử dụng GraphQL làm lớp trung gian để client có thể chủ động định nghĩa và truy vấn cấu trúc dữ liệu mà chúng cần, thay vì phụ thuộc vào REST API tĩnh.

## 5. Solution Implementation
Dưới đây là kiến trúc tách biệt sử dụng Spring Boot cho **Web BFF** và **Mobile BFF**. Mỗi BFF sẽ tập hợp dữ liệu theo đúng nhu cầu của client mà nó phục vụ, sử dụng `CompletableFuture` để tối ưu thời gian phản hồi.

**Web BFF (Trả về dữ liệu đầy đủ):**
```java
@RestController
@RequestMapping("/web/api/products")
public class WebProductBffController {
    
    private final ProductClient productClient;
    private final ReviewClient reviewClient;
    private final InventoryClient inventoryClient;

    @GetMapping("/{id}")
    public CompletableFuture<WebProductDetailDto> getProductDetails(@PathVariable String id) {
        CompletableFuture<Product> productFuture = productClient.getProduct(id);
        CompletableFuture<List<Review>> reviewsFuture = reviewClient.getReviews(id);
        CompletableFuture<Inventory> inventoryFuture = inventoryClient.getInventory(id);

        return CompletableFuture.allOf(productFuture, reviewsFuture, inventoryFuture)
                .thenApply(v -> new WebProductDetailDto(
                        productFuture.join(),
                        reviewsFuture.join(),
                        inventoryFuture.join() // Web cần xem số lượng tồn kho và toàn bộ đánh giá
                ));
    }
}
```

**Mobile BFF (Trả về dữ liệu tinh gọn):**
```java
@RestController
@RequestMapping("/mobile/api/products")
public class MobileProductBffController {
    
    private final ProductClient productClient;
    private final ReviewClient reviewClient;

    @GetMapping("/{id}")
    public CompletableFuture<MobileProductDetailDto> getProductSummary(@PathVariable String id) {
        CompletableFuture<Product> productFuture = productClient.getProduct(id);
        CompletableFuture<Double> averageRatingFuture = reviewClient.getAverageRating(id);

        return CompletableFuture.allOf(productFuture, averageRatingFuture)
                .thenApply(v -> new MobileProductDetailDto(
                        productFuture.join().getName(),
                        productFuture.join().getPrice(),
                        averageRatingFuture.join() // Mobile chỉ cần điểm đánh giá trung bình, không cần chi tiết
                ));
    }
}
```

## 6. Trade-offs (Ưu/Nhược điểm)

| Tiêu chí | Monolithic API Gateway | BFF (Backend for Frontend) |
| :--- | :--- | :--- |
| **Bảo trì & Mở rộng** | Khó khăn khi số lượng client tăng lên | Dễ dàng, mỗi đội sở hữu một BFF riêng biệt |
| **Hiệu suất Client** | Thường bị over-fetching hoặc under-fetching | Tối ưu hóa tuyệt đối payload cho từng client |
| **Chi phí vận hành** | Thấp (chỉ quản lý 1 dịch vụ Gateway) | Cao (phải quản lý, giám sát nhiều dịch vụ BFF) |
| **Tốc độ triển khai** | Chậm (đòi hỏi phối hợp giữa nhiều đội) | Nhanh (đội Frontend độc lập cập nhật BFF của họ) |
| **Độ trễ (Latency)** | Một bước nhảy (1 hop) từ Gateway tới Service | Vẫn là 1 bước nhảy, nhưng cần quản lý giao tiếp nội bộ |

## 7. Best Practices (Thực hành chuẩn)
- **Ownership (Quyền sở hữu):** Đội ngũ Frontend (Mobile/Web) nên trực tiếp phát triển, sở hữu và duy trì BFF tương ứng của họ, do họ là người hiểu rõ nhất nhu cầu về dữ liệu UI.
- **Không chứa Business Logic:** BFF chỉ nên chứa các logic liên quan đến trình diễn (presentation logic) như: định dạng dữ liệu, tổng hợp dữ liệu (aggregation), và phân giải giao thức (protocol translation). Tuyệt đối không nhúng logic nghiệp vụ cốt lõi vào BFF.
- **Resilience (Khả năng chịu lỗi):** Áp dụng các mẫu thiết kế bảo vệ như Circuit Breaker (vd: Resilience4j), Timeout, và Bulkhead tại tầng BFF để ngăn chặn lỗi lan truyền (cascading failures) từ các Microservices backend về phía client.
- **Security:** Xử lý xác thực (Authentication) tại BFF và truyền thông tin người dùng (vd: JWT claims) xuống các dịch vụ backend nội bộ.
