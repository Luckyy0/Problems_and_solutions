# 15. Memory Visibility Problems

## 1. Problem Context (Bối cảnh Vấn đề)
Trong các hệ thống đa luồng (multi-threaded) bằng Java, đặc biệt là các ứng dụng backend hiệu suất cao, nhiều luồng thường xuyên truy cập và sửa đổi chung một biến (shared variable) như cờ trạng thái (status flag) hoặc bộ đếm (counter). Khi một luồng cập nhật giá trị của biến nhưng các luồng khác vẫn đọc được giá trị cũ, hệ thống sẽ rơi vào trạng thái không nhất quán, dẫn đến treo ứng dụng (infinite loop) hoặc tính toán sai lệch. Đây được gọi là vấn đề "Memory Visibility" (Khả năng hiển thị bộ nhớ).

## 2. Problematic Code/Config
Đoạn mã sau minh họa một luồng Worker liên tục chạy dựa trên một cờ trạng thái, trong khi luồng Main cố gắng dừng nó:

```java
public class WorkerThread extends Thread {
    private boolean isRunning = true; // Biến trạng thái không được đồng bộ hóa

    public void stopWorker() {
        this.isRunning = false;
    }

    @Override
    public void run() {
        long count = 0;
        while (isRunning) {
            count++;
            // Giả lập công việc đang chạy
        }
        System.out.println("Worker stopped after " + count + " iterations.");
    }

    public static void main(String[] args) throws InterruptedException {
        WorkerThread worker = new WorkerThread();
        worker.start();
        
        Thread.sleep(1000); // Main thread chờ 1 giây
        System.out.println("Main thread attempting to stop worker...");
        worker.stopWorker(); // Cố gắng dừng luồng
    }
}
```
Khi chạy, có khả năng cao là `WorkerThread` sẽ không bao giờ dừng lại và ứng dụng bị treo, bất chấp việc `Main thread` đã gọi `stopWorker()`.

## 3. Root Cause Analysis
Vấn đề xuất phát từ kiến trúc bộ nhớ (Memory Architecture) của phần cứng và Java Memory Model (JMM):
1. **CPU Cache Optimization**: Mỗi lõi CPU có bộ đệm (L1, L2, L3 cache) riêng để tối ưu hóa hiệu suất. Luồng `WorkerThread` có thể nạp giá trị `isRunning = true` từ Main Memory vào CPU Cache của lõi chạy nó, và liên tục đọc từ cache trong vòng lặp vô hạn.
2. **Compiler Optimization (Hoisting)**: Trình biên dịch JIT (Just-In-Time) của Java có thể tối ưu hóa vòng lặp `while (isRunning)` thành `if (isRunning) { while (true) { ... } }` vì nó phân tích và không thấy giá trị `isRunning` bị thay đổi trực tiếp trong thân vòng lặp.
3. **Thiếu Happens-Before Relationship**: Việc Main thread gọi `stopWorker()` thay đổi giá trị của `isRunning` thành `false` trong Main Memory, nhưng không có bất kỳ rào cản bộ nhớ (Memory Barrier) nào buộc `WorkerThread` phải làm mới (flush) cache của nó hoặc báo cho JMM biết về sự thay đổi này. Do đó, `WorkerThread` vĩnh viễn không thấy sự thay đổi.

## 4. Proposed Solutions
1. **Sử dụng từ khóa `volatile`**: Đảm bảo mọi thay đổi đối với biến đều được ghi trực tiếp vào Main Memory và mọi thao tác đọc đều lấy từ Main Memory (bỏ qua cache).
2. **Sử dụng cấu trúc dữ liệu nguyên tử (Atomic classes)**: Sử dụng `AtomicBoolean` từ gói `java.util.concurrent.atomic` để đảm bảo thao tác đọc/ghi là an toàn luồng (thread-safe).
3. **Sử dụng đồng bộ hóa (Synchronization)**: Dùng từ khóa `synchronized` hoặc các lock từ `java.util.concurrent.locks` để tạo "happens-before relationship", buộc hệ thống đẩy dữ liệu từ cache xuống bộ nhớ chính và ngược lại.

## 5. Solution Implementation
Giải pháp chuẩn và tối ưu hiệu suất nhất cho bài toán cờ trạng thái (flag) là dùng từ khóa `volatile`.

```java
public class WorkerThreadFixed extends Thread {
    // Thêm volatile để ngăn chặn CPU cache và JIT optimizations sai lệch
    private volatile boolean isRunning = true; 

    public void stopWorker() {
        this.isRunning = false; // Luôn được ghi trực tiếp vào Main Memory
    }

    @Override
    public void run() {
        long count = 0;
        // Luôn đọc giá trị mới nhất từ Main Memory do rào cản bộ nhớ
        while (isRunning) { 
            count++;
        }
        System.out.println("Worker stopped after " + count + " iterations.");
    }
}
```

Nếu bài toán phức tạp hơn, đòi hỏi các thao tác kiểm tra rồi cập nhật (Compare-And-Swap - CAS), ta sử dụng `AtomicBoolean`:

```java
import java.util.concurrent.atomic.AtomicBoolean;

public class AtomicWorkerThread extends Thread {
    private final AtomicBoolean isRunning = new AtomicBoolean(true);

    public void stopWorker() {
        isRunning.set(false);
    }

    @Override
    public void run() {
        long count = 0;
        while (isRunning.get()) {
            count++;
        }
        System.out.println("Worker stopped.");
    }
}
```

## 6. Trade-offs (Ưu/Nhược điểm)

| Phương pháp | Ưu điểm | Nhược điểm | Use Case |
| --- | --- | --- | --- |
| **`volatile`** | Rất nhẹ, không gây chặn luồng (lock-free). Hiệu năng cao cho thao tác đọc. | Chỉ giải quyết tính hiển thị (visibility), không đảm bảo tính nguyên tử (atomicity) (ví dụ: `count++` với volatile vẫn sai). | Cờ trạng thái (Status Flags), biến cấu hình chia sẻ, Double-checked locking. |
| **`synchronized`** | Giải quyết cả tính hiển thị (visibility) và tính nguyên tử (atomicity). An toàn tuyệt đối. | Gây block luồng, chi phí ngữ cảnh (context switch) lớn, làm giảm mạnh hiệu năng hệ thống. | Khi cần khóa nhiều biến cùng lúc hoặc thay đổi trạng thái phức tạp phụ thuộc nhau. |
| **`AtomicBoolean` / `AtomicInteger`** | Không gây block (lock-free), hỗ trợ CAS, đảm bảo cả nguyên tử và hiển thị. | Tốn nhiều bộ nhớ hơn một chút (do tạo object trên Heap). Có thể gặp vấn đề ABA trong thao tác CAS nâng cao. | Các bộ đếm (Counters), ID generators, cập nhật trạng thái đơn lẻ đòi hỏi tính nguyên tử. |

## 7. Best Practices (Thực hành chuẩn)
1. **Sử dụng đúng mục đích cho `volatile`**: Luôn dùng `volatile` cho các cờ trạng thái (flags) được chia sẻ giữa nhiều luồng để ra hiệu kết thúc (shutdown) hoặc tạm dừng tiến trình (interrupt signals).
2. **Tuyệt đối không dùng `volatile` cho các thao tác phụ thuộc giá trị cũ**: Chẳng hạn `count++` hay `balance = balance - 10`. Trong những trường hợp này, `AtomicInteger` / `AtomicLong` là sự lựa chọn bắt buộc.
3. **Ưu tiên Immutable Objects**: Thiết kế các Data Transfer Object truyền qua lại giữa các luồng dưới dạng bất biến (Immutable) có thể loại bỏ hoàn toàn các lỗi liên quan đến Memory Visibility.
4. **Tận dụng `Thread.interrupt()`**: Đối với việc ngắt luồng đang chờ (sleep/wait/blocking IO), thay vì tự xây dựng cờ `isRunning`, hãy ưu tiên cơ chế chuẩn của Java bằng việc gọi `thread.interrupt()` và xử lý `InterruptedException`.
