# Chapter 5: Design Database From CMS Requirements

## 1. Phân tích yêu cầu nghiệp vụ
Hệ thống quản lý nội dung (CMS) dùng để xuất bản, chỉnh sửa và quản lý vòng đời bài viết, tin tức.
- **Đặc thù tải (Read/Write heavy)**: Hệ thống mang tính chất **Read-heavy** rất rõ rệt (Tỉ lệ đọc/ghi thường ở mức 100:1 đến 1000:1). Số lượng người dùng truy cập để đọc bài viết lớn hơn rất nhiều so với quản trị viên tạo nội dung.
- **Yêu cầu quan trọng**: Hỗ trợ tìm kiếm theo chuyên mục, thẻ, đường dẫn thân thiện với SEO (slug), quản lý trạng thái bài viết (nháp, xuất bản), và hệ thống bình luận (comment) đệ quy.

## 2. Xác định Entity và Relationship
Các thực thể cốt lõi bao gồm:
- **User (Người dùng/Tác giả)**: Quản lý thông tin tác giả, quản trị viên.
- **Category (Chuyên mục)**: Phân loại chính của bài viết, có tính chất phân cấp (parent/child). Quan hệ 1-Nhiều với Post.
- **Tag (Thẻ)**: Thẻ phân loại bài viết. Quan hệ Nhiều-Nhiều với Post.
- **Post (Bài viết)**: Nội dung chính. Chứa tiêu đề, nội dung, slug, trạng thái. Quan hệ Nhiều-1 với User và Category.
- **Comment (Bình luận)**: Cho phép người đọc phản hồi bài viết. Quan hệ đệ quy (1-Nhiều) với chính nó, và Nhiều-1 với Post.

## 3. Thiết kế ERD

```mermaid
erDiagram
    USER ||--o{ POST : "writes"
    USER ||--o{ COMMENT : "posts"
    CATEGORY ||--o{ CATEGORY : "parent_id"
    CATEGORY ||--o{ POST : "contains"
    POST ||--o{ COMMENT : "receives"
    POST }o--o{ TAG : "tagged with"
    
    POST_TAG {
        BIGINT post_id FK
        BIGINT tag_id FK
    }
    
    USER {
        BIGINT id PK
        VARCHAR username
        VARCHAR role
    }
    POST {
        BIGINT id PK
        BIGINT author_id FK
        BIGINT category_id FK
        VARCHAR title
        VARCHAR slug
        TEXT content
        VARCHAR status
        TIMESTAMP published_at
    }
    CATEGORY {
        BIGINT id PK
        VARCHAR name
        VARCHAR slug
        BIGINT parent_id FK
    }
    TAG {
        BIGINT id PK
        VARCHAR name
        VARCHAR slug
    }
    COMMENT {
        BIGINT id PK
        BIGINT post_id FK
        BIGINT parent_id FK
        TEXT content
    }
```

## 4. Chuẩn hóa (1NF → 3NF/BCNF)
- **1NF (First Normal Form)**: Loại bỏ các nhóm lặp lại bằng cách không lưu mảng (array) các Tag hay Comment dưới dạng chuỗi (string/JSON) trong bảng `Post`. Thay vào đó, tạo bảng `Post_Tag` và bảng `Comment`.
- **2NF (Second Normal Form)**: Khóa chính của bảng `Post_Tag` là `(post_id, tag_id)`. Mọi thuộc tính nếu có (ví dụ ngày gắn tag) phải phụ thuộc vào toàn bộ khóa chính chứ không phải một phần.
- **3NF (Third Normal Form)**: Đảm bảo không có phụ thuộc bắc cầu. Trong bảng `Post`, không lưu tên và email tác giả, mà lưu `author_id` tham chiếu đến bảng `User`.

## 5. Xác định khóa chính, khóa ngoại
- **Khóa chính**: Thay vì dùng `UUID` gây phình to chỉ mục, `BIGINT GENERATED ALWAYS AS IDENTITY` (tự tăng) được sử dụng làm khóa chính cho các bảng. Việc lộ `ID` thường không đáng ngại trong CMS, nhưng nếu cần ẩn, ta có thể dùng thư viện như `Hashids` ở tầng ứng dụng hoặc kết hợp `slug` cho các định danh public.
- **Khóa ngoại**: Liên kết `post_id` từ `Comment` tới `Post`, thiết lập `ON DELETE CASCADE` để khi xóa bài viết, toàn bộ bình luận liên quan bị xóa. `author_id` sử dụng `ON DELETE RESTRICT` để không lỡ tay xóa tác giả nếu họ đã có bài.

## 6. Thiết kế index
- Bảng `Post` thường truy vấn theo bài viết mới nhất đã xuất bản. Cần sử dụng B-Tree Index: `CREATE INDEX idx_posts_status_published_at ON posts(status, published_at DESC);`
- Bảng `Post` và `Category` đều truy vấn theo `slug` để ánh xạ URL thân thiện SEO: `UNIQUE INDEX` trên cột `slug`.
- Bảng `Comment`: Phân trang bình luận bằng Index: `CREATE INDEX idx_comments_post_id_created_at ON comments(post_id, created_at DESC);`

## 7. Thiết kế transaction
- **Tạo bài viết với thẻ (tags)**: Quá trình insert dữ liệu vào `posts` và insert nhiều dòng vào `post_tags` phải nằm trong một giao dịch (ACID). Mức cô lập `READ COMMITTED` là đủ an toàn và cho hiệu năng tốt, tránh dirty read.
- **Đếm số lượng view (nếu có)**: Nên được thực hiện tách biệt khỏi transaction cập nhật bài viết để tránh Lock Contention. Nên gom nhóm ghi (Batch Writing) qua Redis.

## 8. Thiết kế cache
- Vì CMS chủ yếu là thao tác đọc, kiến trúc cache cực kỳ quan trọng. 
- **Redis String / Hash**: Lưu toàn bộ nội dung của bài viết với `key = post:slug:my-post`. 
- **Cache Invalidation**: Bất cứ khi nào tác giả cập nhật bài, xóa (hoặc update đè) cache này tại Redis. 
- Các khối dữ liệu chung (danh sách chuyên mục, menu, bài viết xem nhiều nhất) thường xuyên được cache bằng Redis, giảm tải cho PostgreSQL.

## 9. Thiết kế phân vùng / Sharding
- Khi bảng `Post` phình lên hàng chục triệu bài viết (ví dụ nền tảng báo điện tử lớn), ta tiến hành **Partitioning** theo năm/tháng (Range Partitioning trên cột `created_at` hoặc `published_at`). Dữ liệu các năm cũ ít người đọc có thể lưu trên đĩa chậm hoặc tách phân vùng.
- Với các trang tin tức nhỏ và vừa, phân vùng thường là không cần thiết do giới hạn phần cứng không quá lớn.

## 10. Các lỗi thiết kế thường gặp
- **N+1 Query ở Comment hoặc Category**: Nếu dùng đệ quy duyệt từng Comment để lấy reply, hoặc duyệt cây Category. Cần phải sử dụng `Recursive CTE` trong SQL hoặc Fetch một lần sau đó dựng cây ở Application Level.
- **Lưu file đính kèm trực tiếp vào DB**: Không nên. Chỉ lưu URL hoặc đường dẫn sau khi upload ảnh/video lên AWS S3 hoặc CDN.
- **Đánh index quá nhiều cột chuỗi dài**: Index `TEXT content` bằng B-Tree là thảm họa. Đối với việc tìm kiếm trong nội dung bài viết, sử dụng Full-Text Search của PostgreSQL (`tsvector`) hoặc tốt hơn là sử dụng Elasticsearch.

## 11. Trade-offs
- **PostgreSQL vs MongoDB**: Nhiều CMS chọn MongoDB để dễ lưu trữ mảng (tags, metadata JSON). Tuy nhiên PostgreSQL cung cấp kiểu dữ liệu `JSONB` hoàn toàn có thể lưu metadata tùy ý, trong khi vẫn duy trì được Data Integrity (Khóa ngoại an toàn giữa Post và User, Comment). Do đó, PostgreSQL vẫn là một lựa chọn cực kỳ chắc chắn.
- **Flat comments vs Nested comments**: Thiết kế nested comment bằng `parent_id` đòi hỏi viết CTE đệ quy. Một cách tiếp cận khác (Trade-off) là lưu cấu trúc `Path Enumeration` (Materialized Path) dạng cột `path = '1.4.15'` giúp lấy toàn bộ bình luận con dễ dàng hơn nhưng khó update hơn.

## 12. Triển khai PostgreSQL
Dưới đây là Script SQL (DDL) chuẩn theo các yêu cầu trên:

```sql
-- DDL
CREATE TABLE users (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    username VARCHAR(50) UNIQUE NOT NULL,
    email VARCHAR(255) UNIQUE NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    role VARCHAR(20) NOT NULL DEFAULT 'AUTHOR',
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE categories (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name VARCHAR(100) NOT NULL,
    slug VARCHAR(100) UNIQUE NOT NULL,
    parent_id BIGINT REFERENCES categories(id) ON DELETE SET NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE tags (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name VARCHAR(50) NOT NULL,
    slug VARCHAR(50) UNIQUE NOT NULL
);

CREATE TABLE posts (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    author_id BIGINT NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    category_id BIGINT REFERENCES categories(id) ON DELETE SET NULL,
    title VARCHAR(255) NOT NULL,
    slug VARCHAR(255) UNIQUE NOT NULL,
    summary TEXT,
    content TEXT NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'DRAFT',
    published_at TIMESTAMP WITH TIME ZONE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE post_tags (
    post_id BIGINT NOT NULL REFERENCES posts(id) ON DELETE CASCADE,
    tag_id BIGINT NOT NULL REFERENCES tags(id) ON DELETE CASCADE,
    PRIMARY KEY (post_id, tag_id)
);

CREATE TABLE comments (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    post_id BIGINT NOT NULL REFERENCES posts(id) ON DELETE CASCADE,
    user_id BIGINT REFERENCES users(id) ON DELETE SET NULL,
    parent_id BIGINT REFERENCES comments(id) ON DELETE CASCADE,
    content TEXT NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- Indexes
CREATE INDEX idx_posts_status_published_at ON posts(status, published_at DESC);
CREATE INDEX idx_comments_post_id_created_at ON comments(post_id, created_at DESC);

-- Sample Data
INSERT INTO users (username, email, password_hash, role) 
VALUES ('nguyenvan', 'nguyenvan@example.com', 'hashed_pass_123', 'ADMIN');

INSERT INTO categories (name, slug, parent_id)
VALUES ('Công nghệ', 'cong-nghe', NULL),
       ('Phần mềm', 'phan-mem', 1);

INSERT INTO tags (name, slug)
VALUES ('Database', 'database'), ('Architecture', 'architecture');

INSERT INTO posts (author_id, category_id, title, slug, summary, content, status, published_at)
VALUES (
    1, 
    2, 
    'Thiết kế DB cho CMS', 
    'thiet-ke-db-cho-cms', 
    'Tổng quan về thiết kế CSDL', 
    '<p>Chi tiết bài viết...</p>', 
    'PUBLISHED', 
    CURRENT_TIMESTAMP
);

INSERT INTO post_tags (post_id, tag_id)
VALUES (1, 1), (1, 2);

INSERT INTO comments (post_id, user_id, parent_id, content)
VALUES (1, 1, NULL, 'Bài viết rất hữu ích.');
```
