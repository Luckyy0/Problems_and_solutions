# Vision

Document ID: BPSBGS-PRJ-002

Version: 1.0.0

Status: Draft

Depends On

- README.md
- Governance.md
- Glossary.md

---

# 1. Purpose

Tài liệu này xác định tầm nhìn (Vision) của Backend Problems Book Generation Specification (BPSBGS).

Vision mô tả trạng thái cuối cùng mà dự án hướng tới.

Tài liệu này không định nghĩa quy tắc triển khai.

Các quy tắc chi tiết sẽ được mô tả trong các tài liệu khác.

---

# 2. Vision Statement

Backend Problems Book Generation Specification hướng tới việc trở thành một tiêu chuẩn (Standard Specification) để các Large Language Models có thể tạo ra một bộ giáo trình Backend Problems đạt chất lượng tương đương sách kỹ thuật chuyên nghiệp.

Một chương được sinh ra từ BPSBGS không chỉ trả lời câu hỏi:

> "Java hoạt động như thế nào?"

mà còn phải trả lời:

- Vì sao Java được thiết kế như vậy?
- Compiler xử lý điều gì?
- JVM xử lý điều gì?
- Runtime thay đổi điều gì?
- Bộ nhớ thay đổi như thế nào?
- Hiệu năng bị ảnh hưởng ra sao?
- Trade-off là gì?
- Khi nào nên sử dụng?
- Khi nào không nên sử dụng?
- Framework Enterprise sử dụng tính năng này như thế nào?

---

# 3. Long-term Vision

BPSBGS không chỉ hướng tới Backend Problems.

Kiến trúc của Specification phải đủ tổng quát để có thể mở rộng sang:

- Spring Framework
- Spring Boot
- Hibernate
- Kafka
- Redis
- Docker
- Kubernetes
- PostgreSQL
- MongoDB
- Elasticsearch
- Netty
- System Design
- Distributed Systems
- Software Architecture

mà không cần thiết kế lại Prompt Engine.

---

# 4. Educational Vision

Sau khi hoàn thành giáo trình được sinh từ Specification này, người học không chỉ biết sử dụng Java.

Người học phải có khả năng:

- Đọc tài liệu JLS.
- Đọc tài liệu JVMS.
- Đọc OpenJDK Source.
- Phân tích Bytecode.
- Đọc Heap Dump.
- Phân tích Thread Dump.
- Benchmark Java Code.
- Debug JVM.
- Thiết kế hệ thống Backend sử dụng Java.

Specification phải luôn hướng người học tới việc hiểu bản chất thay vì ghi nhớ API.

---

# 5. Technical Vision

Mọi chương trong giáo trình phải phản ánh đầy đủ các tầng của hệ sinh thái Java.

```
Business Problem
        │
        ▼
Language Design
        │
        ▼
Java Syntax
        │
        ▼
Compiler
        │
        ▼
Bytecode
        │
        ▼
Class Loader
        │
        ▼
JVM Runtime
        │
        ▼
Operating System
        │
        ▼
CPU
        │
        ▼
Hardware
```

Người học phải hiểu được mối liên hệ giữa các tầng này.

---

# 6. Enterprise Vision

Mọi kiến thức Backend Problems đều phải được kết nối với các hệ thống thực tế.

Ví dụ:

Collections

↓

Spring Container

↓

Hibernate

↓

Kafka Client

↓

Netty

↓

Microservices

↓

Cloud Native

Người học phải hiểu Backend Problems là nền tảng của toàn bộ hệ sinh thái Java.

---

# 7. Quality Vision

Specification hướng tới việc mọi chương đều đạt các tiêu chí sau.

## Technical Accuracy

Không có thông tin trái với JLS hoặc JVMS.

---

## Consistency

Mọi chương có cùng cấu trúc.

---

## Completeness

Không bỏ sót nội dung quan trọng.

---

## Maintainability

Có thể cập nhật khi Java phát hành phiên bản mới.

---

## Reusability

Có thể tái sử dụng cho các công nghệ khác.

---

## Extensibility

Có thể bổ sung chương mới mà không phá vỡ cấu trúc hiện tại.

---

# 8. Success Definition

Một chương được coi là thành công nếu đáp ứng đồng thời tất cả các tiêu chí sau.

## Technical

- Chính xác.
- Có dẫn chiếu nguồn chính thức.
- Có phân biệt Specification và Implementation.

---

## Educational

- Dễ học.
- Có lộ trình rõ ràng.
- Có thực hành.
- Có kiểm tra.

---

## Engineering

- Có khả năng tái sử dụng.
- Có khả năng bảo trì.
- Có thể xuất bản thành sách.

---

# 9. Vision Constraints

Để đạt được Vision này, Specification phải tuân thủ các ràng buộc sau.

- Không hy sinh độ chính xác để lấy độ ngắn.
- Không bỏ qua Trade-off.
- Không bỏ qua Hidden Cost.
- Không bỏ qua Edge Case.
- Không tạo ví dụ phi thực tế.
- Không đánh đồng OpenJDK với Java Specification.

---

# 10. Guiding Principles

Mọi quyết định thiết kế của BPSBGS phải trả lời được các câu hỏi sau.

1. Có giúp người học hiểu bản chất hơn không?

2. Có làm giảm Hallucination không?

3. Có làm tăng tính nhất quán không?

4. Có thể mở rộng cho Java phiên bản mới không?

5. Có thể tái sử dụng cho công nghệ khác không?

Nếu câu trả lời là "Không", quyết định đó cần được xem xét lại.

---

# 11. Measurable Outcomes

Specification được xem là thành công khi:

- Có thể sinh toàn bộ bộ giáo trình Backend Problems.
- Mọi chương đều tuân thủ cùng một tiêu chuẩn.
- Không có chương bị thiếu mục bắt buộc.
- Có thể cập nhật lên Java phiên bản mới với thay đổi tối thiểu.
- Có thể sinh giáo trình Spring Framework mà chỉ cần thay Book Specification.

---

# 12. Dependencies

Vision phụ thuộc vào:

- Governance
- Glossary

Các tài liệu sau sẽ hiện thực hóa Vision này thông qua các Requirement cụ thể.

---

# 13. References

- ISO/IEC/IEEE 29148 - Requirements Engineering
- RFC 2119 - Key words for use in RFCs
- Java Language Specification
- Java Virtual Machine Specification

---

# 14. Revision History

| Version | Date | Author | Changes |
|----------|------|--------|---------|
| 1.0.0 | TBD | Project | Initial Draft |

---

# 15. Next Document

03-Goals.md