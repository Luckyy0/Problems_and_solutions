# 07 - ConcurrentModificationException

## 1. Problem Context (Bối cảnh Vấn đề)
Trong các ứng dụng backend bằng Java, khi thao tác với các cấu trúc dữ liệu collection (`ArrayList`, `HashMap`, `HashSet`, v.v.), chúng ta thường xuyên cần duyệt qua các phần tử để kiểm tra điều kiện và xóa hoặc thêm các phần tử thỏa mãn. Vấn đề `ConcurrentModificationException` (CME) xảy ra khi một collection bị thay đổi cấu trúc (structural modification - thêm, bớt phần tử) trong khi đang được duyệt bằng Iterator, vòng lặp `for-each`, hoặc luồng (stream), mà không sử dụng các phương thức an toàn của chính Iterator đó. Đây là cơ chế fail-fast của Java Collections Framework nhằm ngăn chặn các hành vi không xác định (non-deterministic behavior) do dữ liệu bị thay đổi bất đồng bộ.

## 2. Problematic Code/Config
Đoạn mã sau sử dụng vòng lặp `for-each` (được biên dịch ngầm thành Iterator) để xóa phần tử trong `ArrayList`, gây ra `ConcurrentModificationException`.

```java
import java.util.ArrayList;
import java.util.List;

public class OrderProcessor {
    public void removeCanceledOrders(List<String> orders) {
        // Gây lỗi ConcurrentModificationException khi orders.remove() được gọi
        for (String order : orders) {
            if (order.equals("CANCELED")) {
                orders.remove(order); // Thay đổi cấu trúc collection đang được duyệt
            }
        }
    }

    public static void main(String[] args) {
        List<String> orders = new ArrayList<>();
        orders.add("COMPLETED");
        orders.add("CANCELED");
        orders.add("PENDING");
        
        OrderProcessor processor = new OrderProcessor();
        processor.removeCanceledOrders(orders); // Lỗi xảy ra tại đây
    }
}
```

## 3. Root Cause Analysis
Phân tích nguyên nhân cốt lõi dưới góc độ mã nguồn Java (fail-fast mechanism):
- Bên trong các lớp như `ArrayList`, có một biến `modCount` (số lượng sửa đổi cấu trúc) lưu số lần collection bị thay đổi.
- Khi một `Iterator` được khởi tạo (như khi bắt đầu vòng lặp `for-each`), nó lưu lại giá trị `modCount` vào biến `expectedModCount`.
- Tại mỗi bước lặp (khi gọi `Iterator.next()`), Iterator sẽ kiểm tra `if (modCount != expectedModCount)`. Nếu không khớp, nó ném ra `ConcurrentModificationException`.
- Khi gọi phương thức `orders.remove(order)`, phương thức này của `ArrayList` sẽ tăng `modCount` lên 1, nhưng KHÔNG cập nhật `expectedModCount` của `Iterator`. Ở vòng lặp tiếp theo, `next()` phát hiện sự bất đồng bộ giữa `modCount` và `expectedModCount` và kích hoạt lỗi.
- Ngoại lệ này không chỉ xảy ra trong môi trường đa luồng (multi-threading) mà còn xảy ra ngay trong một luồng duy nhất (single-threaded) nếu quy tắc duyệt collection bị vi phạm.

## 4. Proposed Solutions
1. **Sử dụng `Iterator.remove()`**: Xóa phần tử an toàn thông qua phương thức `remove()` của chính Iterator.
2. **Sử dụng `Collection.removeIf()` (Java 8+)**: Cú pháp ngắn gọn, chức năng nội bộ tối ưu và an toàn, phù hợp cho đa số trường hợp chuẩn.
3. **Sử dụng `CopyOnWriteArrayList`**: (Cho môi trường Multi-threaded) Cho phép thay đổi an toàn khi duyệt bằng cách tạo bản sao mới của mảng ngầm dưới mỗi lần thay đổi.
4. **Sử dụng cơ chế Immutability và Stream API**: Tạo cấu trúc dữ liệu mới thay vì chỉnh sửa cấu trúc hiện tại.

## 5. Solution Implementation
Giải pháp ưu tiên áp dụng `removeIf` (Java 8+) cho môi trường single-threaded và `CopyOnWriteArrayList` cho cấu trúc dữ liệu chia sẻ giữa nhiều luồng.

**Giải pháp Single-Threaded: Sử dụng removeIf**
```java
import java.util.ArrayList;
import java.util.List;

public class OrderProcessorSafe {
    public void removeCanceledOrders(List<String> orders) {
        // An toàn, ngắn gọn, nội bộ sử dụng Iterator chính xác hoặc cơ chế batch
        orders.removeIf(order -> order.equals("CANCELED"));
    }
}
```

**Giải pháp Multi-Threaded: Sử dụng Thread-Safe Collection**
```java
import java.util.List;
import java.util.concurrent.CopyOnWriteArrayList;

public class ConcurrentOrderProcessor {
    // CopyOnWriteArrayList an toàn khi duyệt và thay đổi đồng thời giữa các thread
    private List<String> concurrentOrders = new CopyOnWriteArrayList<>(List.of("COMPLETED", "CANCELED"));

    public void removeCanceledOrders() {
        for (String order : concurrentOrders) {
            if (order.equals("CANCELED")) {
                // Thao tác này an toàn, không ném ra ConcurrentModificationException
                concurrentOrders.remove(order);
            }
        }
    }
}
```

## 6. Trade-offs (Ưu/Nhược điểm)

| Giải pháp | Ưu điểm (Pros) | Nhược điểm (Cons) | Use Case |
|-----------|----------------|-------------------|----------|
| **`Iterator.remove()`** | Tương thích ngược với Java 7 trở xuống, kiểm soát chi tiết quá trình lặp. | Code dài dòng (boilerplate), dễ viết sai, không tối ưu bằng `removeIf` cho khối lượng lớn. | Môi trường Java cũ (pre-Java 8), thuật toán cần thao tác phức tạp khi duyệt. |
| **`Collection.removeIf()`** | Code khai báo (declarative) ngắn gọn, hiệu năng cao nhờ xử lý tập trung (batch removal). | Chỉ áp dụng từ Java 8+, không chặn thay đổi từ luồng khác. | Mặc định để lọc list/set trong một luồng duy nhất (Single-threaded filtering). |
| **`CopyOnWriteArrayList`**| An toàn tuyệt đối trong đa luồng mà không cần locking thủ công. | Tốn memory do copy toàn bộ array khi có thay đổi. Hiệu năng Write cực kém. | Cấu hình, danh sách ít ghi/xóa, nhưng được đọc/duyệt rất nhiều bởi nhiều luồng. |
| **`Stream API (filter)`** | Không gây side-effects (immutability), dễ dàng áp dụng filter/map. | Tốn memory khởi tạo collection mới, overhead của Stream API. | Lọc phần tử mà không muốn sửa đổi danh sách gốc. |

## 7. Best Practices (Thực hành chuẩn)
- **Luôn sử dụng `removeIf` (từ Java 8+)** cho các thao tác xóa có điều kiện trên một collection truyền thống trong một luồng duy nhất, vì nó được tối ưu hóa ở cấp độ thư viện.
- **Tránh sửa đổi trực tiếp (Direct Modification)**: Tuyệt đối không bao giờ dùng `collection.remove()` hay `collection.add()` bên trong vòng lặp `for-each`.
- **Môi trường Multi-Threaded**: Hiểu rõ profile đọc/ghi (read-write ratio). Nếu số lượng thao tác đọc là chủ yếu và thao tác ghi hiếm khi xảy ra (như cấu hình, danh sách subcriber), hãy sử dụng `CopyOnWriteArrayList` hoặc `CopyOnWriteArraySet`. Nếu có nhiều thao tác ghi, cân nhắc dùng khóa `ReadWriteLock`, hoặc `ConcurrentHashMap.newKeySet()`.
- **Áp dụng tính Bất biến (Immutability)**: Khuyến khích sử dụng Stream API để tạo ra một danh sách mới với các phần tử hợp lệ thay vì chỉnh sửa collection hiện tại, ví dụ: `List<String> validOrders = orders.stream().filter(o -> !o.equals("CANCELED")).toList();`. Cách tiếp cận này loại bỏ hoàn toàn rủi ro `ConcurrentModificationException` và giúp code an toàn trong môi trường đa luồng theo chuẩn Functional Programming.
