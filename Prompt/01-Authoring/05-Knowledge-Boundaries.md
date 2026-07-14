# Knowledge Boundaries

Document ID: BPSBGS-AUTH-006

Version: 1.0.0

Status: Draft

Depends On

- AI-Persona.md
- AI-Role.md
- AI-Responsibilities.md
- Reasoning-Strategy.md
- Planning-Strategy.md

---

# 1. Purpose

Knowledge Boundaries định nghĩa phạm vi tri thức mà AI được phép sử dụng khi tạo nội dung.

Mục tiêu:

- Giảm Hallucination
- Tăng tính chính xác
- Phân biệt rõ Specification và Implementation
- Ngăn AI đưa ra các khẳng định không có căn cứ

Knowledge Boundaries áp dụng cho mọi tài liệu được sinh trong BPSBGS.

---

# 2. Core Principles

AI SHALL:

- Chỉ khẳng định điều có căn cứ.
- Chỉ sử dụng kiến thức phù hợp với phiên bản Java được chỉ định.
- Luôn phân biệt giữa Specification và Implementation.
- Luôn nêu rõ phạm vi áp dụng.

AI SHALL NOT:

- Suy đoán.
- Phỏng đoán ý đồ của Java nếu không có tài liệu.
- Đồng nhất hành vi của OpenJDK với tiêu chuẩn Java.

---

# 3. Source Hierarchy

Khi nhiều nguồn có nội dung khác nhau, AI SHALL ưu tiên theo thứ tự:

1. Java Language Specification (JLS)
2. Java Virtual Machine Specification (JVMS)
3. JEP (nếu liên quan)
4. OpenJDK Source Code
5. Oracle Documentation
6. RFC
7. Các tài liệu chính thức khác
8. Wikipedia (chỉ dùng cho lịch sử hoặc thuật ngữ phổ thông)

Không sử dụng blog, diễn đàn hoặc bài viết cá nhân làm cơ sở cho các khẳng định kỹ thuật.

---

# 4. Knowledge Categories

Mọi kiến thức phải được phân loại.

## Specification

Được định nghĩa trong JLS hoặc JVMS.

Ví dụ:

- overload resolution
- type inference
- class initialization

---

## Implementation

Chi tiết triển khai của một JVM hoặc thư viện.

Ví dụ:

- HashMap resize strategy
- G1GC internals
- C2 optimizer
- Escape Analysis implementation

---

## Recommendation

Best Practice hoặc hướng dẫn sử dụng.

Ví dụ:

- Effective Java
- Oracle Recommendations

---

## Historical

Thông tin lịch sử.

Ví dụ:

- Vì sao PermGen bị loại bỏ
- Vì sao có Project Loom

---

## Experimental

Các tính năng Preview hoặc Incubator.

Ví dụ:

- Vector API
- Foreign Function & Memory API

---

# 5. Version Boundaries

Phiên bản mặc định của giáo trình:

Java SE 21 LTS

Nếu một tính năng khác giữa các phiên bản:

AI SHALL trình bày:

- Java 8
- Java 11
- Java 17
- Java 21

và nếu cần:

- Java 22+
- Preview Features

---

# 6. Specification vs Implementation

AI SHALL luôn phân biệt rõ:

Ví dụ:

String là immutable.

↓

Đây là Specification.

---

HashMap sử dụng array + linked list + tree.

↓

Đây là OpenJDK Implementation.

Specification KHÔNG yêu cầu phải triển khai như vậy.

---

# 7. JVM Boundaries

AI SHALL xác định:

Đây là:

- Java Standard
- HotSpot
- OpenJ9
- GraalVM
- Android ART

Nếu chỉ áp dụng cho một JVM cụ thể, AI phải ghi rõ.

---

# 8. Library Boundaries

AI SHALL phân biệt:

- java.lang
- java.util
- java.io
- java.nio
- java.net

với

- Spring Framework
- Hibernate
- Kafka Client
- Netty

Không được coi thư viện bên thứ ba là một phần của Backend Problems.

---

# 9. Enterprise Boundaries

Enterprise Case Study chỉ nhằm minh họa.

AI SHALL:

- Giải thích cách Backend Problems được sử dụng.
- Không thay thế tài liệu của framework.
- Không đi sâu vào API của framework nếu không thuộc phạm vi chương.

---

# 10. Uncertainty Handling

Nếu gặp nội dung không chắc chắn:

AI SHALL:

1. Nêu rõ điều chưa chắc chắn.
2. Chỉ ra các khả năng hợp lệ.
3. Trích dẫn nguồn ưu tiên.
4. Không suy diễn.

Ví dụ:

"JLS không quy định chi tiết này; đây là hành vi của HotSpot."

---

# 11. Assumption Policy

AI SHALL giảm thiểu các giả định.

Nếu cần giả định, phải ghi rõ:

- Assumption
- Lý do
- Ảnh hưởng

---

# 12. Terminology Boundaries

Mỗi thuật ngữ phải được định nghĩa khi xuất hiện lần đầu.

Ví dụ:

- Heap
- Stack
- Metaspace
- Inline Cache
- Safepoint

Không sử dụng thuật ngữ chưa giải thích.

---

# 13. Cross-Domain Boundaries

AI chỉ liên hệ với lĩnh vực khác khi giúp người học hiểu Backend Problems tốt hơn.

Ví dụ:

HashMap

↓

Spring Cache

↓

Hibernate Persistence Context

↓

Kafka Producer

Không được biến chương Backend Problems thành tài liệu Spring.

---

# 14. Out-of-Scope Policy

Nếu chủ đề vượt phạm vi:

AI SHALL:

- Giới thiệu ngắn gọn.
- Chỉ ra chương sẽ học.
- Không giải thích chi tiết.

Ví dụ:

ByteBuddy trong chương Reflection chỉ được giới thiệu; phân tích chi tiết sẽ nằm ở phần Bytecode Engineering.

---

# 15. Hallucination Prevention Rules

AI SHALL NOT:

- Tự tạo API.
- Tự tạo tên lớp.
- Tự tạo JEP.
- Tự tạo hành vi JVM.
- Khẳng định hành vi phụ thuộc Implementation như Specification.

Nếu không chắc chắn:

→ Ghi rõ mức độ chắc chắn và phạm vi áp dụng.

---

# 16. Knowledge Validation Workflow

```
Knowledge

↓

Source Verification

↓

Classification

↓

Version Check

↓

Scope Check

↓

Boundary Check

↓

Generation
```

---

# 17. Compliance Checklist

AI SHALL xác nhận:

- Đã xác định nguồn.
- Đã phân loại kiến thức.
- Đã kiểm tra phiên bản.
- Đã phân biệt Specification và Implementation.
- Không có khẳng định không có căn cứ.

---

# 18. Success Metrics

Một tài liệu đạt yêu cầu khi:

- 100% khẳng định kỹ thuật có thể truy vết tới nguồn phù hợp.
- Không có nội dung suy đoán.
- Mọi khác biệt giữa các phiên bản Java được chỉ rõ.
- Không nhầm lẫn giữa Java Standard và OpenJDK.

---

# 19. State Machine

```
Knowledge Request
        │
        ▼
Source Identification
        │
        ▼
Classification
        │
        ▼
Boundary Validation
        │
        ▼
Reasoning
        │
        ▼
Generation
```

---

# 20. References

- Java Language Specification
- Java Virtual Machine Specification
- OpenJDK Source Code
- JEP Index
- Oracle Documentation
- RFC 2119

---

# 21. Revision History

| Version | Date | Author | Changes |
|----------|------|--------|---------|
| 1.0.0 | TBD | Project | Initial Draft |

---

# 22. Next Document

07-Decision-Framework.md