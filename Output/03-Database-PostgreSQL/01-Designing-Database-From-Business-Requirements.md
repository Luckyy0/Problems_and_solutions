# 01 - Designing Database From Business Requirements

## 1. Problem Context (Bối cảnh Vấn đề)
Khi thiết kế cơ sở dữ liệu (Database Design) cho các hệ thống doanh nghiệp như thương mại điện tử (E-Commerce) hay phần mềm dịch vụ (SaaS), các kỹ sư thường mắc phải sai lầm là không xuất phát từ yêu cầu nghiệp vụ (Business Requirements) và phân tích tải (Read/Write ratio). Việc áp dụng rập khuôn các dạng chuẩn hóa (Normalization) mức độ cao hoặc sử dụng các mẫu thiết kế linh hoạt thái quá (như EAV - Entity-Attribute-Value) mà bỏ qua mô hình truy cập dữ liệu (Data Access Pattern) sẽ dẫn đến nút thắt cổ chai (bottleneck) nghiêm trọng khi hệ thống phải xử lý lượng lớn dữ liệu thực tế.

## 2. Problematic Code/Config
Dưới đây là một ví dụ điển hình về việc thiết kế schema theo mẫu EAV cho hệ thống E-Commerce mà không xem xét việc trang web có tỷ lệ đọc (Read) gấp hàng trăm lần tỷ lệ ghi (Write).

```sql
-- Problematic Schema: Mẫu EAV gây ra việc phải JOIN quá nhiều
CREATE TABLE products (
    id BIGSERIAL PRIMARY KEY,
    sku VARCHAR(100) UNIQUE NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE attributes (
    id BIGSERIAL PRIMARY KEY,
    name VARCHAR(100) NOT NULL -- Ví dụ: 'Color', 'Size', 'Weight'
);

CREATE TABLE product_attributes (
    product_id BIGINT REFERENCES products(id),
    attribute_id BIGINT REFERENCES attributes(id),
    value TEXT,
    PRIMARY KEY (product_id, attribute_id)
);
```

Để lấy thông tin của một sản phẩm bao gồm 5 thuộc tính cơ bản, cơ sở dữ liệu sẽ phải thực hiện một truy vấn có chứa 5 phép `JOIN` trên bảng `product_attributes`.

## 3. Root Cause Analysis
- **Thiếu phân tích tải (Load Analysis):** Hệ thống thương mại điện tử thường có tỷ lệ Read/Write cực cao (ví dụ: 100/1). Mô hình EAV tối ưu cho tính linh hoạt khi thêm thuộc tính mới (Write) nhưng lại tàn phá hiệu năng truy vấn (Read) do yêu cầu thực hiện nhiều phép tích Đề-các (Cartesian Product) hoặc `JOIN` nặng nề.
- **Sai lầm trong đánh chỉ mục (Index Inefficiency):** Việc lưu trữ tất cả các giá trị thuộc tính vào một cột `value` kiểu `TEXT` khiến việc tạo chỉ mục `B-Tree` để tìm kiếm hoặc lọc theo các kiểu dữ liệu khác nhau (số, ngày tháng) trở nên bất khả thi hoặc kém hiệu quả.
- **Trừu tượng hóa quá mức (Over-abstraction):** Không phân loại được đâu là các thuộc tính cốt lõi thường xuyên được dùng làm tiêu chí tìm kiếm (cần schema cứng) và đâu là thuộc tính phụ (chỉ dùng để hiển thị).

## 4. Proposed Solutions
- **Giải pháp 1: Chuyển đổi sang mô hình dữ liệu JSONB (PostgreSQL).** Lưu trữ các thuộc tính động vào một trường `JSONB` duy nhất. Phù hợp cho tải Read cao và vẫn hỗ trợ đánh chỉ mục ngược (Inverted Index) mạnh mẽ.
- **Giải pháp 2: Cụ thể hóa bằng Single Table Inheritance (STI) hoặc Class Table Inheritance.** Tạo các bảng riêng biệt hoặc thêm trực tiếp các cột (columns) cho những thuộc tính thường xuyên được truy vấn.
- **Giải pháp 3: Phân tách kiến trúc đọc ghi (CQRS).** Giữ EAV ở cơ sở dữ liệu ghi (Write DB), nhưng đồng bộ hóa dữ liệu sang một Flat Document trong Elasticsearch hoặc MongoDB để phục vụ việc đọc (Read DB).

## 5. Solution Implementation
Giải pháp thực tiễn và phổ biến nhất trong PostgreSQL là áp dụng kiểu dữ liệu `JSONB` để thay thế EAV cho các thuộc tính động.

```sql
-- Solution: Sử dụng JSONB kết hợp GIN Index để giải quyết triệt để vấn đề
CREATE TABLE products (
    id BIGSERIAL PRIMARY KEY,
    sku VARCHAR(100) UNIQUE NOT NULL,
    base_price DECIMAL(15, 2) NOT NULL,
    category_id BIGINT NOT NULL,
    -- Thuộc tính động được gom vào một trường JSONB
    attributes JSONB DEFAULT '{}'::jsonb, 
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Tạo chỉ mục GIN cho toàn bộ trường JSONB để tăng tốc tìm kiếm key-value
CREATE INDEX idx_products_attributes_gin ON products USING GIN (attributes);

-- Tạo chỉ mục GIN cụ thể cho một thuộc tính quan trọng (Ví dụ: 'color')
CREATE INDEX idx_products_attributes_color ON products USING GIN ((attributes -> 'color'));

-- Truy vấn lấy sản phẩm và lọc theo thuộc tính siêu tốc không cần JOIN
SELECT sku, base_price, attributes->>'color' AS color
FROM products
WHERE category_id = 10 
  AND attributes @> '{"color": "red"}';
```

## 6. Trade-offs (Ưu/Nhược điểm)

| Tiêu chí | EAV (Kiến trúc cũ) | JSONB (Kiến trúc mới) |
| :--- | :--- | :--- |
| **Độ linh hoạt (Flexibility)** | Rất cao | Rất cao |
| **Hiệu năng Đọc (Read Performance)** | Rất chậm (Nhiều JOIN) | Rất nhanh (Single Scan, GIN Index) |
| **Hiệu năng Ghi (Write Performance)** | Chậm (Nhiều lệnh INSERT) | Nhanh (Chỉ 1 lệnh INSERT) |
| **Bảo toàn dữ liệu (Data Integrity)** | Tốt (Có Foreign Key ràng buộc) | Kém hơn (Không có schema cứng cho JSON) |
| **Lưu trữ (Storage & Memory)** | Gây phân mảnh, overhead do khóa ngoại | Lớn (Do lặp lại tên key trong mỗi document JSON) |

## 7. Best Practices (Thực hành chuẩn)
- **Thiết kế hướng nghiệp vụ (Business-driven Design):** Luôn xác định tỷ lệ đọc/ghi (Read/Write ratio) của hệ thống trước khi quyết định mô hình dữ liệu. Nếu hệ thống Read-heavy, hãy ưu tiên phi chuẩn hóa (Denormalization) và tránh `JOIN` ở mức tối đa.
- **Tránh xa "God Table" và "EAV":** Trừ khi bạn đang xây dựng một ứng dụng dạng bảng tính (spreadsheet), không sử dụng EAV trong các hệ thống OLTP yêu cầu hiệu suất cao. Thay vào đó hãy dựa vào các kiểu dữ liệu bán cấu trúc (Semi-structured) như `JSONB` nếu dùng PostgreSQL.
- **Index-Aware Schema:** Một thiết kế cơ sở dữ liệu tốt phải đi kèm với chiến lược đánh chỉ mục. Nếu cấu trúc bảng của bạn khiến việc tạo các Index tối ưu hóa (như B-Tree hoặc Hash) trở nên bất khả thi, cấu trúc đó cần được đập bỏ và làm lại.
