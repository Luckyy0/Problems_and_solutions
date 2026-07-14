# Naming Conventions

Document ID: BPSBGS-STD-001

Version: 1.0.0

Status: Draft

Depends On

- README.md
- Governance.md
- Glossary.md
- Vision.md
- Goals.md
- Scope.md
- Architecture.md
- Development-Roadmap.md
- Document-Conventions.md

---

# 1. Purpose

Tài liệu này định nghĩa các quy tắc đặt tên (Naming Conventions) áp dụng cho toàn bộ Backend Problems Book Generation Specification (BPSBGS).

Mục tiêu:

- Chuẩn hóa cách đặt tên.
- Tăng khả năng đọc.
- Dễ tìm kiếm.
- Dễ bảo trì.
- Hỗ trợ mở rộng trong tương lai.

Naming Convention áp dụng cho cả Specification và nội dung được sinh ra.

---

# 2. Scope

Áp dụng cho:

- Repository
- Folder
- Markdown File
- Prompt
- Blueprint
- Metadata
- Requirement
- Rule
- Diagram
- Knowledge Graph
- Assets

---

# 3. Naming Principles

Mọi tên phải tuân theo các nguyên tắc sau.

## Consistency

Một loại đối tượng chỉ sử dụng một kiểu đặt tên.

Ví dụ:

```
Book-Specification.md
```

không được tồn tại song song với:

```
BookSpecification.md

book_specification.md

BookSpecification.MD
```

---

## Readability

Tên phải thể hiện rõ mục đích.

Không dùng:

```
misc.md
```

Thay vào đó:

```
Reference-Conventions.md
```

---

## Stability

Tên file không nên thay đổi sau khi phát hành.

Đổi tên file được xem là Breaking Change.

---

## Predictability

Người đọc có thể đoán được vị trí của tài liệu chỉ từ tên.

Ví dụ:

```
03-Book/Book-Specification.md
```

---

# 4. Repository Naming

Repository sử dụng:

```
kebab-case
```

Ví dụ:

```
java-core-book-generation-specification

spring-book-generation-specification

distributed-system-book-specification
```

---

# 5. Folder Naming

Folder sử dụng:

```
Pascal-Case
```

hoặc

```
NN-Category
```

Ví dụ:

```
00-Project

01-Standards

02-Authoring

03-Book

04-Technical

05-QA

06-Appendix
```

Không sử dụng khoảng trắng.

---

# 6. Markdown File Naming

Định dạng:

```
NN-Document-Name.md
```

Ví dụ:

```
01-README.md

02-Vision.md

03-Goals.md

04-Scope.md
```

Trong các thư mục chuyên biệt:

```
01-AI-Role.md

02-Prompt-Structure.md

03-Generation-Lifecycle.md
```

---

# 7. Chapter Naming

Tên chương sử dụng:

```
NN-Topic.md
```

Ví dụ:

```
067-HashMap.md

101-Stream-API.md

206-JIT-Compiler.md
```

Quy tắc:

- Giữ số thứ tự cố định.
- Không đổi tên khi cập nhật nội dung.
- Chỉ đổi khi thay đổi Blueprint.

---

# 8. Document Identifier

Mỗi tài liệu có Document ID.

Định dạng:

```
BPSBGS-<CATEGORY>-<NUMBER>
```

Ví dụ:

```
BPSBGS-PRJ-001

BPSBGS-STD-002

BPSBGS-BOOK-004

BPSBGS-QA-003
```

---

# 9. Requirement Naming

Requirement:

```
REQ-0001
```

Book Rule:

```
BR-0001
```

Prompt Rule:

```
PR-0001
```

Quality Rule:

```
QR-0001
```

Architecture Decision:

```
ADR-0001
```

Knowledge Node:

```
KN-0001
```

---

# 10. Metadata Naming

Metadata sử dụng PascalCase.

Ví dụ:

```
DocumentID

Version

Status

DependsOn

LearningObjectives

Difficulty

Prerequisites
```

Không sử dụng:

```
document_id

document-id
```

---

# 11. Rule Naming

Rule nên có tên mô tả.

Ví dụ:

```
PR-001

One-Chapter-Per-Generation
```

Thay vì:

```
Rule 15
```

---

# 12. Prompt Naming

Prompt phải có tiền tố.

Ví dụ:

```
MASTER-PROMPT

BOOK-PROMPT

CHAPTER-PROMPT

QA-PROMPT

REVIEW-PROMPT
```

---

# 13. Diagram Naming

Mọi sơ đồ đều có ID.

Ví dụ:

```
FIG-001

FIG-002

ARCH-001

FLOW-001

GRAPH-001
```

---

# 14. Table Naming

Ví dụ:

```
TABLE-001

Java Version Matrix

TABLE-002

Chapter Priority Matrix
```

---

# 15. Example Naming

Ví dụ phải được đánh số.

```
Example 1

Example 2

Example 3
```

Nếu có nhiều nhóm:

```
Example 3.1

Example 3.2
```

---

# 16. Exercise Naming

```
Exercise 1

Exercise 2

Exercise 3
```

Hoặc:

```
Basic Exercise 1

Intermediate Exercise 1

Advanced Exercise 1
```

---

# 17. Lab Naming

```
Lab 1

Lab 2
```

Theo loại:

```
Basic Lab

Performance Lab

Debug Lab

Bytecode Lab

Benchmark Lab
```

---

# 18. Case Study Naming

Ví dụ:

```
Enterprise Case Study

Spring Case Study

Kafka Case Study

Netty Case Study
```

---

# 19. Appendix Naming

```
Appendix A

Appendix B

Appendix C
```

---

# 20. Version Naming

Semantic Versioning.

```
1.0.0

1.1.0

1.2.0

2.0.0
```

Không sử dụng:

```
Final

Latest

New
```

---

# 21. Reserved Words

Không sử dụng làm tên tài liệu:

```
temp

misc

draft

new

old

copy

backup

test

demo
```

---

# 22. Best Practices

- Tên phải ngắn nhưng đủ nghĩa.
- Một khái niệm chỉ có một cách đặt tên.
- Không dùng viết tắt nếu chưa được định nghĩa.
- Không phụ thuộc vào ngôn ngữ tự nhiên.
- Tránh đổi tên sau khi phát hành.

---

# 23. Validation Checklist

Kiểm tra trước khi phát hành:

- Đúng định dạng.
- Không trùng tên.
- Không viết tắt không rõ nghĩa.
- Có số thứ tự khi cần.
- Phù hợp với Document Conventions.

---

# 24. References

- ISO/IEC/IEEE 29148
- RFC 2119
- Semantic Versioning 2.0.0
- Google Engineering Style Guide
- Microsoft Writing Style Guide

---

# 25. Revision History

| Version | Date | Author | Changes |
|----------|------|--------|---------|
| 1.0.0 | TBD | Project | Initial Draft |

---

# 26. Next Document

09-Markdown-Conventions.md