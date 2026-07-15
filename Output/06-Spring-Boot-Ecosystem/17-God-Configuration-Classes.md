# 17. God Configuration Classes

### 1. Problem Context (Bối cảnh Vấn đề)
Trong các dự án Spring Boot nguyên khối (monolithic) hoặc microservices đang phát triển nhanh, các lập trình viên thường có xu hướng gộp tất cả các cấu hình ứng dụng vào một lớp duy nhất, thường được đặt tên là `AppConfig` hoặc `GlobalConfig`. Lớp cấu hình "Thượng đế" (God Configuration Class) này đảm nhiệm việc khởi tạo toàn bộ các Bean từ Database, Security, Redis, Kafka, cho đến các cấu hình API của bên thứ ba. Điều này dẫn đến một tập tin khổng lồ, khó bảo trì và dễ xảy ra xung đột khi nhiều người cùng thao tác.

### 2. Problematic Code/Config
```java
package com.example.enterprise.config;

import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.security.config.annotation.web.builders.HttpSecurity;
import org.springframework.security.web.SecurityFilterChain;
import org.springframework.data.redis.connection.RedisConnectionFactory;
import org.springframework.data.redis.core.RedisTemplate;
import org.springframework.kafka.core.ProducerFactory;
import org.springframework.kafka.core.KafkaTemplate;
import org.springframework.web.client.RestTemplate;
import org.springframework.web.servlet.config.annotation.CorsRegistry;
import org.springframework.web.servlet.config.annotation.WebMvcConfigurer;
import javax.sql.DataSource;

@Configuration
public class GodAppConfig implements WebMvcConfigurer {

    // 1. Database Configuration
    @Bean
    public DataSource dataSource() {
        // ... (Database setup logic)
        return null;
    }

    // 2. Security Configuration
    @Bean
    public SecurityFilterChain filterChain(HttpSecurity http) throws Exception {
        // ... (Security setup logic)
        return http.build();
    }

    // 3. Redis Configuration
    @Bean
    public RedisTemplate<String, Object> redisTemplate(RedisConnectionFactory factory) {
        // ... (Redis setup logic)
        return new RedisTemplate<>();
    }

    // 4. Kafka Configuration
    @Bean
    public KafkaTemplate<String, String> kafkaTemplate(ProducerFactory<String, String> producerFactory) {
        // ... (Kafka setup logic)
        return new KafkaTemplate<>(producerFactory);
    }

    // 5. Web/CORS Configuration
    @Override
    public void addCorsMappings(CorsRegistry registry) {
        registry.addMapping("/**").allowedOrigins("*");
    }

    // 6. RestTemplate for API Calls
    @Bean
    public RestTemplate restTemplate() {
        return new RestTemplate();
    }
    
    // ... Hàng trăm Bean khác
}
```

### 3. Root Cause Analysis
- **Vi phạm Nguyên tắc Đơn trách nhiệm (Single Responsibility Principle - SRP)**: Một lớp cấu hình đảm nhận quá nhiều trách nhiệm, từ bảo mật (Security), truy cập dữ liệu (Data Access), giao tiếp tin nhắn (Messaging) đến xử lý web (Web MVC).
- **Merge Conflict và Thắt cổ chai vòng đời phát triển**: Vì mọi thành viên trong nhóm đều phải sửa đổi lớp này khi cần thêm một Bean mới, tần suất xảy ra xung đột mã (merge conflict) là rất cao, làm chậm quá trình CI/CD.
- **Tăng chi phí khởi động và Khó khăn trong kiểm thử (Testing)**: Khi viết các unit test hoặc integration test (sử dụng `@SpringBootTest`), toàn bộ các Bean trong cấu hình "God" này sẽ được nạp. Nếu chỉ muốn test một module nhỏ (ví dụ, Web layer), bạn vẫn phải cung cấp đủ các phụ thuộc (dependencies) cho Kafka, Redis, Database, gây hao tổn tài nguyên và làm chậm quá trình chạy test (ApplicationContext loading time).
- **Vấn đề về Circular Dependency (Phụ thuộc vòng)**: Khả năng cao sẽ xuất hiện lỗi phụ thuộc vòng giữa các Bean khi số lượng Bean được khởi tạo tập trung quá lớn và logic móc nối phức tạp.

### 4. Proposed Solutions
- **Phân tách theo Domain/Chức năng**: Tách lớp cấu hình khổng lồ thành các lớp `@Configuration` chuyên biệt theo từng miền (domain) hoặc tính năng kỹ thuật (Technical concern).
- **Sử dụng Profile-Specific Configuration**: Tách các cấu hình phụ thuộc vào môi trường (Dev, Test, Prod) ra các lớp riêng hoặc sử dụng `@Profile`.
- **Tận dụng Spring Boot Auto-configuration**: Giảm thiểu việc định nghĩa thủ công các Bean mặc định mà Spring Boot đã tự động hỗ trợ thông qua `application.yml`/`application.properties`.
- **Sử dụng `@Import` để nhóm cấu hình**: Khi cần thiết, sử dụng `@Import` để tập hợp các lớp cấu hình lại với nhau một cách có tổ chức.

### 5. Solution Implementation
Phân tách `GodAppConfig` thành nhiều lớp `@Configuration` chuyên biệt.

**1. Cấu hình Database (DatabaseConfig.java)**
```java
package com.example.enterprise.config.database;

import org.springframework.context.annotation.Configuration;
import org.springframework.data.jpa.repository.config.EnableJpaRepositories;
import org.springframework.transaction.annotation.EnableTransactionManagement;

@Configuration
@EnableTransactionManagement
@EnableJpaRepositories(basePackages = "com.example.enterprise.repository")
public class DatabaseConfig {
    // Chỉ định nghĩa các Bean custom về Database nếu cần (DataSource, EntityManagerFactory...)
    // Hoặc để Spring Boot Auto-configuration lo việc này.
}
```

**2. Cấu hình Bảo mật (SecurityConfig.java)**
```java
package com.example.enterprise.config.security;

import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.security.config.annotation.web.builders.HttpSecurity;
import org.springframework.security.web.SecurityFilterChain;

@Configuration
public class SecurityConfig {

    @Bean
    public SecurityFilterChain filterChain(HttpSecurity http) throws Exception {
        http
            .csrf(csrf -> csrf.disable())
            .authorizeHttpRequests(auth -> auth
                .requestMatchers("/api/public/**").permitAll()
                .anyRequest().authenticated()
            );
        return http.build();
    }
}
```

**3. Cấu hình Redis (RedisConfig.java)**
```java
package com.example.enterprise.config.cache;

import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.data.redis.connection.RedisConnectionFactory;
import org.springframework.data.redis.core.RedisTemplate;

@Configuration
public class RedisConfig {

    @Bean
    public RedisTemplate<String, Object> redisTemplate(RedisConnectionFactory factory) {
        RedisTemplate<String, Object> template = new RedisTemplate<>();
        template.setConnectionFactory(factory);
        return template;
    }
}
```

**4. Cấu hình Web/CORS (WebMvcConfig.java)**
```java
package com.example.enterprise.config.web;

import org.springframework.context.annotation.Configuration;
import org.springframework.web.servlet.config.annotation.CorsRegistry;
import org.springframework.web.servlet.config.annotation.WebMvcConfigurer;

@Configuration
public class WebMvcConfig implements WebMvcConfigurer {

    @Override
    public void addCorsMappings(CorsRegistry registry) {
        registry.addMapping("/api/**")
                .allowedOrigins("https://frontend.enterprise.com")
                .allowedMethods("GET", "POST", "PUT", "DELETE");
    }
}
```

**5. Cấu hình WebClient/RestTemplate (RestClientConfig.java)**
```java
package com.example.enterprise.config.client;

import org.springframework.boot.web.client.RestTemplateBuilder;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.web.client.RestTemplate;

@Configuration
public class RestClientConfig {

    @Bean
    public RestTemplate restTemplate(RestTemplateBuilder builder) {
        return builder.build();
    }
}
```

### 6. Trade-offs (Ưu/Nhược điểm)
| Tiêu chí | God Configuration Class | Phân tách Configuration Classes |
| :--- | :--- | :--- |
| **Tính dễ đọc (Readability)** | Kém, file có thể dài hàng ngàn dòng. | Tốt, mỗi file tập trung vào một vấn đề. |
| **Tần suất xung đột (Merge Conflict)** | Rất cao khi làm việc nhóm. | Thấp, các thành viên làm việc trên các file tách biệt. |
| **Khả năng Test độc lập (Testability)** | Kém, khó cô lập ApplicationContext. | Tuyệt vời, có thể chỉ nạp đúng `@Configuration` cần test. |
| **Số lượng class** | Ít (chỉ 1 class). | Nhiều, số lượng file tăng lên. |
| **Thời gian khởi động (Startup Time)** | Lâu hơn, nạp tất cả Bean cùng lúc. | Tối ưu hơn, dễ dàng sử dụng Lazy-loading cho các module. |

### 7. Best Practices (Thực hành chuẩn)
1. **Chia nhỏ theo Bounded Context hoặc Technical Concern**: Tổ chức các class trong các package `config.*` như `config.security`, `config.database`, `config.messaging`, v.v.
2. **Sử dụng `@Conditional` và `@Profile`**: Đối với các Bean chỉ chạy trong một môi trường cụ thể, sử dụng `@Profile("prod")` hoặc `@ConditionalOnProperty`.
3. **Ưu tiên Auto-Configuration của Spring Boot**: Thay vì định nghĩa thủ công `DataSource` hay `RedisConnectionFactory`, hãy thiết lập trong `application.yml` và để Spring tự cấu hình. Chỉ `@Bean` khi bạn cần thay đổi hành vi mặc định (customization).
4. **Sử dụng `@ConfigurationProperties` cho các tham số tùy chỉnh**: Tách các tham số ra khỏi mã nguồn để dễ dàng quản lý thông qua file cấu hình, tránh hardcode các giá trị chuỗi (string) hoặc số vào các lớp `Config`.
5. **Đóng gói Cấu hình (Configuration Packaging)**: Đối với các module phức tạp, hãy tạo một tính năng dạng `Starter` với Auto-Configuration riêng (sử dụng `spring.factories` hoặc `org.springframework.boot.autoconfigure.AutoConfiguration.imports` ở Spring Boot 2.7+) để chia sẻ giữa nhiều Microservices.
