# Backend Problems and Solutions Book Generation Specification (BPSBGS)

Version: 1.0.0

Status: Draft

Language: English (Specification) / Generated Content: Vietnamese (Default)

Target Stack: Java, Spring Boot, PostgreSQL, Redis, MongoDB, Nginx, Kafka, RabbitMQ

---

# 1. Overview

Backend Problems and Solutions Book Generation Specification (BPSBGS) là một bộ đặc tả (Software Specification) nhằm định nghĩa toàn bộ quy trình, tiêu chuẩn, quy tắc và kiến trúc để sinh ra một bộ giáo trình chất lượng Enterprise tập trung vào các vấn đề thực tiễn trong phát triển Backend bằng Large Language Models (LLMs).

BPSBGS không phải là Prompt.

BPSBGS không phải là giáo trình.

BPSBGS là bản thiết kế (Blueprint) dùng để xây dựng Prompt, từ đó Prompt sẽ sinh ra toàn bộ bộ sách Backend Problems and Solutions.

Nói cách khác:

```
Specification
        ↓
Prompt Engine
        ↓
MASTER PROMPT
        ↓
Markdown Chapters
        ↓
Backend Problems Book
```

Mọi tài liệu trong dự án này đều hướng tới việc đảm bảo rằng kết quả cuối cùng có chất lượng ổn định, nhất quán, có khả năng mở rộng và có thể bảo trì trong thời gian dài.

---

# 2. Vision

Xây dựng một Software Specification đủ chặt chẽ để bất kỳ Large Language Model nào cũng có thể sinh ra một bộ giáo trình giải quyết vấn đề Backend có chất lượng tương đương các tài liệu kỹ thuật chuyên nghiệp.

Tài liệu được tạo ra phải đạt tiêu chuẩn kỹ thuật của một cuốn sách chuyên khảo, không phải tập hợp các câu trả lời rời rạc. Nó phải tập trung giải quyết các bài toán thực tế trong kiến trúc microservices với hệ sinh thái Spring Boot, PostgreSQL, Redis, MongoDB, Nginx, Kafka, RabbitMQ.

---

# 3. Objectives

BPSBGS được xây dựng nhằm đạt các mục tiêu sau:

## 3.1 Standardization

Thiết lập một chuẩn thống nhất cho toàn bộ giáo trình.

Mọi chương đều có:

- Nêu Vấn Đề (kèm code lỗi/bad practice).
- Đề Xuất Giải Pháp.
- Cài Đặt Giải Pháp (Cách khắc phục cụ thể).
- Giải Thích Khoa Học cơ chế bên dưới.

---

## 3.2 Accuracy

Ưu tiên tính chính xác tuyệt đối.

Mọi nội dung đều phải được phân biệt rõ ràng giữa kiến trúc hệ thống, code ở mức application, và cơ sở dữ liệu.

---

## 3.3 Maintainability

Specification phải có khả năng:

- Mở rộng.
- Phiên bản hóa.
- Bảo trì.
- Kiểm thử.

Mọi thay đổi đều phải được thực hiện trên Specification thay vì sửa trực tiếp Prompt.

---

## 3.4 Reusability

Specification phải đủ tổng quát để có thể tái sử dụng hoặc mở rộng cho các hệ sinh thái khác trong tương lai (như Node.js, Go, Elasticsearch).

---

## 3.5 Enterprise Orientation

Toàn bộ giáo trình phải phản ánh cách các hệ thống Enterprise xử lý lỗi, bottleneck, race conditions, memory leaks, performance issues, và system integration.

---

# 4. Project Architecture

Dự án được chia thành hai lớp chính.

## Layer 1 — Prompt Engine

Định nghĩa cách AI hoạt động.

Bao gồm:

- AI Role
- Global Rules
- Chapter Lifecycle
- Writing Standards
- Markdown Standards
- Quality Rules

Layer này trả lời câu hỏi:

> AI phải phân tích vấn đề và viết code như thế nào?

---

## Layer 2 — Book Specification

Định nghĩa nội dung của bộ sách.

Bao gồm:

- Danh sách chương.
- Metadata của từng chương.
- Blueprint của từng chương.
- Kiến thức tiên quyết.
- Kiến thức liên quan.
- Độ khó.
- Độ ưu tiên.
- Phạm vi nội dung.

Layer này trả lời câu hỏi:

> Các vấn đề backend thực tế nào cần được đưa vào sách?

---

## Final Artifact

Khi Prompt Engine và Book Specification kết hợp với nhau sẽ sinh ra:

MASTER-PROMPT.md

MASTER PROMPT sẽ được sử dụng để tạo toàn bộ các chương Markdown.

---

# 5. Project Structure

```
Backend-Problems-Generation-Specification/

README.md

00-Project/

01-Authoring/

02-Problems_and_solutions/

03-Book/

04-Chapter-Blueprints/

05-Quality/

06-Output/

MASTER-PROMPT.md
```

Chi tiết của từng thư mục được mô tả trong tài liệu tương ứng.

---

# 6. Deliverables

Sau khi hoàn thành, dự án sẽ tạo ra các thành phần sau:

## Software Specification

Tập hợp các tài liệu định nghĩa toàn bộ hệ thống.

---

## Book Specification

Định nghĩa toàn bộ cấu trúc của bộ giáo trình Backend Problems.

---

## Prompt Engine

Định nghĩa cách AI phải tạo tài liệu phân tích lỗi.

---

## MASTER PROMPT

Prompt hoàn chỉnh được sinh từ Specification.

---

## Backend Problems Book

Các chương Markdown được sinh tự động từ MASTER PROMPT.

---

# 7. Design Principles

Mọi tài liệu trong Specification đều phải tuân theo các nguyên tắc sau.

- Code-first Approach (Problem code vs Solution code)
- Scientific Explanation (Explain the Why)
- Architecture Awareness
- Real-world Scenarios
- Progressive Difficulty

---

# 8. Project Lifecycle

```
Design Specification
        ↓
Review
        ↓
Approve
        ↓
Generate MASTER PROMPT
        ↓
Generate Markdown Chapters
        ↓
Review Chapters
        ↓
Publish
```

---

# 9. Versioning

Dự án áp dụng Semantic Versioning.

```
Major.Minor.Patch

1.0.0
```

---

# 10. Non-Goals

BPSBGS không nhằm mục đích:

- Trở thành tài liệu dạy syntax cơ bản của Java hay Spring Boot.
- Thay thế official documentation của Kafka, Postgres, Redis.

BPSBGS chỉ định nghĩa cách xây dựng một bộ sách tập trung giải quyết các Vấn đề (Problems) và cung cấp Giải pháp (Solutions) thực tế.

---

# 11. Success Criteria

Dự án được coi là thành công khi:

- Có thể sinh toàn bộ bộ sách từ Specification.
- Mọi chương đều tuân thủ cùng một cấu trúc Problem -> Solution -> Resolution.
- Các giải pháp đưa ra là best practices trong industry.

---

# 12. Roadmap

Phase 1

Software Specification

↓

Phase 2

Book Specification

↓

Phase 3

Prompt Generation

↓

Phase 4

Book Generation

↓

Phase 5

Quality Review

↓

Phase 6

Publishing

---

# 13. Next Document

00-Project/01-Vision.md
