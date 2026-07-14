# 09 - MongoDB Attribute Pattern: Tối ưu hóa truy vấn trên dữ liệu đa thuộc tính

## 1. Problem Context (Bối cảnh Vấn đề)
Trong các hệ thống thương mại điện tử (E-Commerce) hoặc quản lý sản phẩm (PIM - Product Information Management), mỗi sản phẩm có thể có hàng trăm hoặc hàng ngàn thuộc tính khác nhau tùy thuộc vào phân loại. Ví dụ: laptop có `ram`, `cpu`, `vga`; áo thun có `size`, `color`, `material`. Nếu chúng ta lưu trữ mỗi thuộc tính dưới dạng một trường riêng biệt (field) trong document của MongoDB, schema sẽ trở nên hỗn độn (sparse data). Khi cần tìm kiếm sản phẩm theo một hoặc nhiều thuộc tính bất kỳ, việc tạo chỉ mục (index) cho tất cả các trường là bất khả thi vì MongoDB giới hạn tối đa 64 index trên mỗi collection.

## 2. Problematic Code/Config
```json
// Thiết kế Anti-pattern: Đưa tất cả thuộc tính thành các trường ngang hàng
{
  "_id": ObjectId("64f1a2b3c9e7a1b2c3d4e5f6"),
  "product_name": "ThinkPad X1 Carbon Gen 10",
  "category": "Laptop",
  "price": 1500,
  "ram": "16GB",
  "cpu": "Core i7",
  "storage": "512GB SSD",
  "weight": "1.12 kg",
  "screen_size": "14 inch"
}
```
```javascript
// Cần tạo index cho từng thuộc tính để phục vụ tìm kiếm -> Vượt quá giới hạn index hoặc lãng phí dung lượng
db.products.createIndex({ "ram": 1 })
db.products.createIndex({ "cpu": 1 })
db.products.createIndex({ "weight": 1 })
// ... hàng chục index khác
```

## 3. Root Cause Analysis
1. **Index Limitation**: MongoDB chỉ hỗ trợ tối đa 64 index trên một collection. Nếu sản phẩm có hàng trăm thuộc tính, không thể đánh index cho toàn bộ.
2. **Write Performance Degradation**: Mỗi khi chèn hoặc cập nhật một document, MongoDB phải cập nhật lại cấu trúc cây B-Tree cho tất cả các index liên quan. Việc có quá nhiều index sẽ làm giảm nghiêm trọng hiệu suất ghi (Write Performance).
3. **Query Complexity**: Các truy vấn động (dynamic queries) trở nên phức tạp vì application level phải biết chính xác tên các trường (fields) tương ứng với từng phân loại sản phẩm để tạo query filter.
4. **Sparse Index Overhead**: Việc sử dụng Sparse Index cho các trường không thường xuyên xuất hiện vẫn tiêu tốn dung lượng RAM để lưu trữ cấu trúc index, làm giảm lượng working set có thể nằm trong bộ nhớ.

## 4. Proposed Solutions
- **Sử dụng Attribute Pattern**: Chuyển đổi các trường dữ liệu động thành một mảng (array) chứa các cặp key-value (k, v). Điều này cho phép tạo một **Multikey Index** duy nhất trên cấu trúc mảng này, phục vụ cho việc tìm kiếm trên bất kỳ thuộc tính nào.

## 5. Solution Implementation
```json
// Áp dụng Attribute Pattern
{
  "_id": ObjectId("64f1a2b3c9e7a1b2c3d4e5f6"),
  "product_name": "ThinkPad X1 Carbon Gen 10",
  "category": "Laptop",
  "price": 1500,
  "attributes": [
    { "k": "ram", "v": "16GB" },
    { "k": "cpu", "v": "Core i7" },
    { "k": "storage", "v": "512GB SSD" },
    { "k": "weight", "v": "1.12 kg" },
    { "k": "screen_size", "v": "14 inch" }
  ]
}
```
```javascript
// Tạo một Multikey Index duy nhất để bao quát toàn bộ thuộc tính
db.products.createIndex({ "attributes.k": 1, "attributes.v": 1 })

// Truy vấn sản phẩm có ram 16GB và cpu Core i7
db.products.find({
  attributes: {
    $all: [
      { $elemMatch: { k: "ram", v: "16GB" } },
      { $elemMatch: { k: "cpu", v: "Core i7" } }
    ]
  }
}).explain("executionStats")
```

## 6. Trade-offs (Ưu/Nhược điểm)
| Tiêu chí | Anti-Pattern (Phẳng hóa) | Attribute Pattern |
| --- | --- | --- |
| **Số lượng Index** | Hàng chục đến hàng trăm (vượt giới hạn) | Chỉ 1 Multikey Index |
| **Hiệu năng Ghi (Write)** | Cực kỳ thấp (do cập nhật nhiều index) | Cao (chỉ cập nhật 1 index) |
| **Cú pháp Query** | Đơn giản (`{ ram: "16GB" }`) | Phức tạp hơn (dùng `$elemMatch`, `$all`) |
| **Dung lượng Index** | Lớn (Nhiều cây B-Tree) | Trung bình (Một cây B-Tree lớn) |
| **Sự linh hoạt** | Khó mở rộng thuộc tính mới | Cực kỳ dễ dàng thêm thuộc tính mới |

## 7. Best Practices (Thực hành chuẩn)
- **Phân loại dữ liệu**: Chỉ áp dụng Attribute Pattern cho các thuộc tính hiếm khi xuất hiện chung, hoặc các thuộc tính phục vụ chủ yếu cho việc lọc (filtering). Đối với các thuộc tính cốt lõi luôn có mặt (như `price`, `category`, `status`), hãy giữ chúng ở dạng field thông thường ở root level.
- **Sử dụng Index hợp lý**: Đánh index `{ "attributes.k": 1, "attributes.v": 1 }` thay vì chỉ `{ "attributes": 1 }` để tối ưu cho việc tìm kiếm chính xác key và value.
- **Giới hạn số lượng phần tử**: Đảm bảo mảng `attributes` không quá lớn để tránh hiện tượng Unbounded Array, gây ảnh hưởng đến hiệu suất và vượt giới hạn 16MB BSON Document Size.
