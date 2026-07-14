# 04-OutOfMemoryError-Metaspace

## 1. Problem Context (Bối cảnh Vấn đề)
Trong các hệ thống enterprise Java (đặc biệt là các dự án sử dụng Spring Boot, Hibernate hoặc chạy trên các Application Server lớn như Tomcat, WildFly), bộ nhớ ứng dụng có thể bị cạn kiệt dần và gây ra ngoại lệ `java.lang.OutOfMemoryError: Metaspace`. Vấn đề này thường phát sinh khi hệ thống sinh ra quá nhiều lớp (classes) động (dynamic proxy, bytecode generation) tại runtime hoặc có tình trạng rò rỉ bộ nhớ liên quan đến ClassLoader trong quá trình hot-deploy/redeploy ứng dụng.

## 2. Problematic Code/Config
Dưới đây là một ví dụ mô phỏng việc sinh class động liên tục qua thư viện CGLIB mà không lưu trữ vào cache, dẫn đến cạn kiệt Metaspace:

```java
import net.sf.cglib.proxy.Enhancer;
import net.sf.cglib.proxy.MethodInterceptor;

public class MetaspaceOOMDemo {
    public static void main(String[] args) {
        // Sinh proxy động trong vòng lặp vô hạn mà không tái sử dụng
        while (true) {
            Enhancer enhancer = new Enhancer();
            enhancer.setSuperclass(MetaspaceOOMDemo.class);
            enhancer.setUseCache(false); // Vô hiệu hóa tính năng cache class của CGLIB
            enhancer.setCallback((MethodInterceptor) (obj, method, methodArgs, proxy) -> proxy.invokeSuper(obj, methodArgs));
            
            // Mỗi lần lặp sẽ sinh ra một class hoàn toàn mới và tải vào Metaspace
            enhancer.create();
        }
    }
}
```

## 3. Root Cause Analysis
Từ phiên bản Java 8, vùng nhớ `PermGen` đã được thay thế bằng `Metaspace` để chứa cấu trúc class, bytecode, thông tin classloader, và metadata của JVM. Metaspace sử dụng không gian Native Memory thay vì JVM Heap. `OutOfMemoryError: Metaspace` xảy ra do các nguyên nhân khoa học sau:

- **Sinh proxy động không kiểm soát**: Các framework như Spring (AOP) và Hibernate thường xuyên dùng CGLIB hoặc JDK Dynamic Proxy để sinh các lớp bao bọc (wrapper classes). Nếu cấu hình thư viện tắt tính năng cache class metadata, JVM sẽ liên tục nạp các lớp mới vào Metaspace.
- **Rò rỉ ClassLoader (ClassLoader Leak)**: Garbage Collector (GC) chỉ giải phóng metadata của một lớp trong Metaspace khi và chỉ khi ClassLoader đã tải lớp đó không còn bất kỳ tham chiếu nào. Các lỗi như quên xóa ThreadLocal variables, static field references, hoặc JDBC Drivers không unregister dẫn đến việc ClassLoader bị kẹt lại trong bộ nhớ, ngăn GC dọn dẹp không gian Metaspace.
- **Không giới hạn MaxMetaspaceSize**: Theo mặc định, Metaspace có thể nở rộng tự động cho đến khi dùng cạn kiệt Native RAM của hệ điều hành, dẫn đến việc tiến trình (process) bị hệ điều hành "kill" (OOM Killer) thay vì ném ra Exception trong Java, hoặc khi dung lượng lưu trữ cạn tới mức giới hạn của host.

## 4. Proposed Solutions
- **Bật bộ nhớ đệm (Caching) cho các bộ sinh Code**: Cấu hình các thư viện sinh bytecode sử dụng cache để tái sử dụng class proxy thay vì khởi tạo lại.
- **Thiết lập và giới hạn kích thước Metaspace**: Giới hạn thông qua cờ JVM `-XX:MaxMetaspaceSize` để bảo vệ RAM hệ thống và đưa ứng dụng vào trạng thái fail-fast.
- **Khắc phục rò rỉ ClassLoader**: Kiểm tra và dọn sạch các đối tượng có khả năng giữ tham chiếu gốc tới ClassLoader (như `ThreadLocal` hoặc `ContextClassLoader`).
- **Phân tích bộ nhớ (Heap Dump Analysis)**: Sử dụng các công cụ như Eclipse MAT để xác định Root Node nào đang chặn việc dọn rác đối với ClassLoader.

## 5. Solution Implementation
**Mã khắc phục CGLIB Leak:**
```java
// Đảm bảo cache được bật đối với thư viện sinh code
Enhancer enhancer = new Enhancer();
enhancer.setSuperclass(MyService.class);
enhancer.setUseCache(true); // CGLIB sẽ cache lại bytecode để tái sử dụng, ngăn OOM
```

**Cấu hình JVM tối ưu cho môi trường Enterprise:**
Bảo vệ tài nguyên hệ điều hành bằng cách luôn quy định ngưỡng Metaspace, cùng với cấu hình sinh Heap Dump để phục vụ việc truy vết rò rỉ bộ nhớ (memory profiling):
```bash
java -Xms2048m -Xmx2048m \
     -XX:MetaspaceSize=256m \
     -XX:MaxMetaspaceSize=512m \
     -XX:+HeapDumpOnOutOfMemoryError \
     -XX:HeapDumpPath=/var/log/app/metaspace-oom.hprof \
     -jar backend-service.jar
```
*(Ghi chú: `-XX:MetaspaceSize` thiết lập mức high-water mark ban đầu mà khi đạt ngưỡng sẽ kích hoạt Full GC, trong khi `-XX:MaxMetaspaceSize` áp đặt ranh giới tối đa)*

## 6. Trade-offs (Ưu/Nhược điểm)

| Giải pháp | Ưu điểm | Nhược điểm |
| :--- | :--- | :--- |
| **Sử dụng Cache cho sinh Proxy** | Hiệu suất sinh bytecode tốt hơn, tái sử dụng hiệu quả Metaspace | Yêu cầu kiểm soát chặt vòng đời của cache trong một số trường hợp động phức tạp |
| **Giới hạn `MaxMetaspaceSize`** | Bảo vệ được RAM của hệ điều hành (chống OOM Killer), fail-fast kịp thời | Ứng dụng sẽ bị crash cứng khi đạt tới giới hạn thay vì tiếp tục hoạt động |
| **Điều tra bằng Heap Dump / MAT** | Tìm ra chính xác nguyên nhân cốt lõi gây rò rỉ ClassLoader | Phân tích tốn nhiều thời gian, công cụ đòi hỏi kinh nghiệm tối ưu cao |

## 7. Best Practices (Thực hành chuẩn)
- **Cấu hình MaxMetaspaceSize bắt buộc**: Không để Metaspace tự động phình to (Uncapped). Theo khuyến nghị chung tại các doanh nghiệp, kích thước `256m` hoặc `512m` cho `MaxMetaspaceSize` là hoàn toàn đủ dùng cho hầu hết các kiến trúc Microservices và nguyên khối (Monolith) lớn bằng Spring Boot.
- **Tránh Hot-Deploy / Redeploy**: Tránh việc tái triển khai liên tục trên cùng một JVM runtime (ví dụ Tomcat/JBoss) ở production. Hãy ứng dụng tư duy hạ tầng bất biến (Immutable Infrastructure) thông qua việc đóng gói ứng dụng hoàn chỉnh bằng Docker và chạy container hoàn toàn mới trong mỗi lần triển khai.
- **Sử dụng APM Monitoring**: Sử dụng Prometheus + Grafana với các metrics của JVM thông qua thẻ `jvm.memory.used` và `jvm.memory.max` (area="nonheap", id="Metaspace"). Cài đặt cảnh báo (Alerting) khi mức sử dụng Metaspace vượt quá 85%.
- **Dọn dẹp tài nguyên**: Chắc chắn rằng mọi giá trị bên trong `ThreadLocal.set()` đều được dọn bằng `ThreadLocal.remove()` tại các khối `finally` hoặc interceptor tương ứng.
