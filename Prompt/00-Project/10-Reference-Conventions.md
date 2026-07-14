# Reference Conventions

Document ID: BPSBGS-STD-003

Version: 1.0.0

Status: Draft

Depends On

- README.md
- Governance.md
- Document-Conventions.md
- Naming-Conventions.md
- Markdown-Conventions.md

---

# 1. Purpose

Reference Conventions định nghĩa hệ thống trích dẫn (Citation System) và quy tắc tham chiếu (Reference System) áp dụng cho toàn bộ Backend Problems Book Generation Specification (BPSBGS).

Mục tiêu:

- Đảm bảo tính chính xác kỹ thuật.
- Giảm Hallucination.
- Cho phép truy vết mọi kiến thức.
- Phân biệt rõ giữa Specification và Implementation.
- Chuẩn hóa cách AI sử dụng nguồn tham khảo.

---

# 2. Scope

Áp dụng cho:

- Software Specification
- Prompt Specification
- Book Specification
- Generated Markdown
- Enterprise Case Studies
- Exercises
- Labs
- References
- Footnotes
- Knowledge Graph

---

# 3. Reference Principles

Mọi thông tin kỹ thuật phải tuân thủ các nguyên tắc sau.

## Accuracy

Không trích dẫn nguồn không đáng tin cậy.

---

## Traceability

Mọi kết luận kỹ thuật phải truy vết được.

---

## Verifiability

Người đọc có thể tự kiểm chứng thông tin.

---

## Stability

Ưu tiên các tài liệu có tính ổn định cao.

---

## Authority

Luôn ưu tiên nguồn chính thức thay vì bài viết cộng đồng.

---

# 4. Reference Hierarchy

Thứ tự ưu tiên của nguồn tham khảo.

| Priority | Source | Mandatory |
|-----------|---------|-----------|
| 1 | Java Language Specification (JLS) | Yes |
| 2 | Java Virtual Machine Specification (JVMS) | Yes |
| 3 | OpenJDK Source Code | Yes |
| 4 | Oracle Documentation | Yes |
| 5 | JEP (JDK Enhancement Proposal) | Recommended |
| 6 | RFC | Recommended |
| 7 | Academic Papers | Recommended |
| 8 | Official Blog | Optional |
| 9 | Books | Optional |
| 10 | Wikipedia | History Only |

---

# 5. Reference Categories

Mỗi nguồn phải thuộc một trong các loại sau.

## Specification

Ví dụ:

- JLS
- JVMS
- RFC

Đây là nguồn định nghĩa hành vi.

---

## Reference Implementation

Ví dụ:

- OpenJDK

Là một implementation của Specification.

Không đồng nghĩa với Java Specification.

---

## Vendor Documentation

Ví dụ:

- Oracle Docs

Giải thích cách sử dụng.

---

## Design Proposal

Ví dụ:

- JEP

Giải thích quá trình tiến hóa.

---

## Historical Reference

Ví dụ:

- White Papers
- Wikipedia

Chỉ dùng cho lịch sử.

---

# 6. Citation Rules

Mọi chương phải có mục:

```
## References
```

Không trích dẫn rải rác trong nội dung nếu không cần thiết.

---

# 7. Citation Format

Ví dụ:

```
Java Language Specification
Version: Java SE 21

Chapter 4

Section 4.3
```

Hoặc:

```
JEP 409

Sealed Classes
```

---

# 8. OpenJDK Reference

Khi phân tích source.

Phải ghi:

```
Module

Package

Class

Method

Version
```

Ví dụ:

```
java.base

java.util

HashMap

resize()
```

---

# 9. JLS Reference

Ví dụ:

```
JLS

Chapter 8

Classes
```

Không chỉ ghi:

```
JLS
```

---

# 10. JVMS Reference

Ví dụ:

```
JVMS

Chapter 2

Run-Time Data Areas
```

---

# 11. JEP Reference

Ví dụ:

```
JEP 444

Virtual Threads
```

Phải ghi số JEP.

---

# 12. RFC Reference

Ví dụ:

```
RFC 2119

Requirement Levels
```

---

# 13. Enterprise Reference

Các Enterprise Case Study ưu tiên:

- Spring Framework
- Hibernate
- Netty
- Kafka Client
- Elasticsearch Java Client

Không sử dụng blog cá nhân làm nguồn chính.

---

# 14. Example Reference

Ví dụ minh họa phải ghi rõ.

```
Example 4.1

ArrayList Resize
```

---

# 15. Diagram Reference

Mọi sơ đồ phải có ID.

Ví dụ:

```
FIG-001

HashMap Bucket Layout
```

---

# 16. Table Reference

Ví dụ:

```
TABLE-002

Collection Complexity Matrix
```

---

# 17. Cross Reference

Nếu kiến thức đã được giải thích.

Không lặp lại.

Ví dụ:

```
See:

Chapter 67

HashMap
```

---

# 18. Source Walkthrough

Khi phân tích OpenJDK.

Bắt buộc có:

- Package
- Class
- Method
- Call Flow
- Design Decision

---

# 19. Evolution Reference

Nếu nói về lịch sử.

Phải chỉ rõ:

```
Java 5

↓

Java 8

↓

Java 17

↓

Java 21
```

---

# 20. Deprecated References

Nếu API đã Deprecated.

Phải ghi:

- Since
- Deprecated In
- Replacement

---

# 21. Forbidden References

Không sử dụng làm nguồn chính:

- Stack Overflow
- Reddit
- Medium
- Random Blog
- AI Generated Content

Có thể nhắc đến trong phần "Further Reading" nếu phù hợp.

---

# 22. Further Reading

Mỗi chương có thể có:

```
## Further Reading
```

Bao gồm:

- Books
- White Papers
- Talks
- Research Papers

---

# 23. Reference Quality Checklist

Mọi chương phải kiểm tra:

- Có JLS nếu liên quan.
- Có JVMS nếu liên quan.
- Có OpenJDK nếu liên quan.
- Có JEP nếu tính năng mới.
- Có Oracle Docs.
- Có Enterprise Reference.

---

# 24. Compliance Rules

AI SHALL:

- Không suy diễn Specification.
- Không đánh đồng OpenJDK với Java.
- Không coi Oracle Docs là Specification.
- Không dùng Wikipedia làm nguồn chính.

---

# 25. Best Practices

- Luôn ưu tiên nguồn gốc.
- Luôn ghi phiên bản Java.
- Luôn chỉ rõ chương/mục khi tham chiếu.
- Luôn phân biệt Specification và Implementation.
- Tránh trích dẫn nguồn thứ cấp khi đã có nguồn chính thức.

---

# 26. References

- Java Language Specification
- Java Virtual Machine Specification
- OpenJDK Source
- Oracle Documentation
- JEP Index
- RFC 2119
- ISO/IEC/IEEE 29148

---

# 27. Revision History

| Version | Date | Author | Changes |
|----------|------|--------|---------|
| 1.0.0 | TBD | Project | Initial Draft |

---

# 28. Next Document

11-Versioning-Policy.md