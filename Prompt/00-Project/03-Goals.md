# Goals

Document ID: BPSBGS-PRJ-003

Version: 1.0.0

Status: Draft

Depends On

- README.md
- Governance.md
- Glossary.md
- Vision.md

---

# 1. Purpose

Tài liệu này xác định các mục tiêu (Goals) của Backend Problems Book Generation Specification (BPSBGS).

Goals mô tả những kết quả mà dự án phải đạt được, đồng thời cung cấp các tiêu chí có thể đo lường để đánh giá mức độ thành công.

Khác với Vision (mang tính định hướng dài hạn), Goals là những mục tiêu cụ thể có thể kiểm chứng.

---

# 2. Goal Hierarchy

```

Project Goals

├── Specification Goals

│ ├── Functional Goals

│ ├── Quality Goals

│ ├── Maintainability Goals

│ └── Extensibility Goals

│

└── Generated Book Goals

├── Educational Goals

├── Technical Goals

├── Engineering Goals

└── Enterprise Goals

```

---

# 3. Specification Goals

Specification View

## G1. Single Source of Truth

BPSBGS SHALL là nguồn định nghĩa duy nhất cho toàn bộ bộ giáo trình.

Không một Prompt nào được phép tự bổ sung quy tắc nằm ngoài Specification.

### Success Criteria

- 100% Prompt được sinh từ Specification.
- Không tồn tại Prompt viết thủ công.

---

## G2. Standardization

Mọi chương được sinh ra SHALL có cùng chuẩn trình bày.

Bao gồm:

- Metadata
- Cấu trúc chương
- Định dạng Markdown
- Quy tắc đánh số
- Quy tắc đặt tiêu đề
- Quy tắc viết ví dụ
- Quy tắc trích dẫn

### Success Criteria

- Không có chương vi phạm Template.
- Không có hai chương sử dụng cấu trúc khác nhau.

---

## G3. Accuracy

Specification SHALL giảm tối đa Hallucination.

Mọi kiến thức phải được phân biệt rõ:

- Java Language Specification
- Java Virtual Machine Specification
- OpenJDK
- HotSpot
- Vendor Implementation

### Success Criteria

- Không có nội dung trái JLS.
- Không có nội dung trái JVMS.

---

## G4. Maintainability

Specification SHALL hỗ trợ cập nhật khi Java phát hành phiên bản mới.

Ví dụ:

Java 22

↓

Java 23

↓

Java 24

Không cần viết lại toàn bộ Prompt.

### Success Criteria

- Chỉ cập nhật Blueprint hoặc Metadata.
- Không thay đổi Prompt Engine.

---

## G5. Reusability

Prompt Engine SHALL có khả năng tái sử dụng.

Ví dụ:

Backend Problems

↓

Spring

↓

Kafka

↓

Docker

↓

System Design

Chỉ cần thay Book Specification.

---

## G6. Scalability

Specification SHALL hỗ trợ mở rộng.

Ví dụ:

450 chương

↓

600 chương

↓

1000 chương

mà không làm thay đổi kiến trúc.

---

# 4. Generated Book Goals

Generated Book View

## G7. Knowledge Completeness

Bộ giáo trình phải bao phủ toàn bộ Java SE 21 LTS.

Không bỏ sót các chủ đề quan trọng.

### Success Criteria

- Bao phủ toàn bộ Java Language.
- Bao phủ JVM.
- Bao phủ Concurrency.
- Bao phủ Performance.
- Bao phủ Enterprise Practices.

---

## G8. Progressive Learning

Kiến thức SHALL được xây dựng theo lộ trình.

```

Foundation

↓

Language

↓

OOP

↓

Collections

↓

Generics

↓

Functional

↓

Concurrency

↓

JVM

↓

Enterprise

```

Không có chương nào yêu cầu kiến thức chưa học.

---

## G9. Deep Understanding

Mỗi chương phải giúp người học trả lời được:

- What
- Why
- How
- When
- Why Not
- Trade-offs
- Hidden Costs

Thay vì chỉ học cú pháp.

---

## G10. Enterprise Readiness

Sau khi hoàn thành giáo trình, người học phải đủ nền tảng để học:

- Spring Framework
- Hibernate
- Kafka
- Netty
- Microservices
- Cloud Native

mà không cần học lại Backend Problems.

---

## G11. Production Awareness

Mỗi chương phải liên hệ với hệ thống thực tế.

Ví dụ:

HashMap

↓

Spring Cache

↓

ConcurrentHashMap

↓

Kafka Client

↓

Netty

↓

JDK Source

Người học hiểu Java được sử dụng như thế nào trong Production.

---

## G12. Interview Readiness

Bộ giáo trình phải chuẩn bị người học cho các cấp độ:

- Junior
- Middle
- Senior
- Staff
- Architect

---

# 5. Quality Goals

## Consistency

Mọi chương đều có cùng mức chất lượng.

---

## Correctness

Không có thông tin sai.

---

## Traceability

Mọi kết luận kỹ thuật đều có thể truy vết về:

- JLS
- JVMS
- JEP
- Oracle Docs
- OpenJDK Source

---

## Practicality

Mọi chương đều có:

- Ví dụ
- Lab
- Case Study
- Exercises

---

## Performance Awareness

Khi phù hợp, chương phải giải thích:

- CPU
- Memory
- JIT
- GC
- Cache
- Branch Prediction

---

# 6. Educational Goals

Sau mỗi chương, người học phải đạt được:

## Remember

Nhớ được khái niệm.

---

## Understand

Hiểu bản chất.

---

## Apply

Biết áp dụng.

---

## Analyze

Biết phân tích.

---

## Evaluate

Biết lựa chọn giải pháp.

---

## Create

Có khả năng tự xây dựng giải pháp.

Mục tiêu này dựa trên Bloom's Taxonomy.

---

# 7. Non-Goals

BPSBGS không nhằm:

- Thay thế Oracle Documentation.
- Thay thế JLS.
- Thay thế JVMS.
- Thay thế OpenJDK Source.

BPSBGS nhằm giúp người học tiếp cận các tài liệu trên một cách có hệ thống.

---

# 8. Goal Metrics

| Goal | Metric | Target |
|-------|--------|--------|
| Completeness | Coverage | 100% Java SE 21 |
| Consistency | Template Compliance | 100% |
| Accuracy | Specification Violations | 0 |
| Reusability | Supported Domains | ≥ 5 |
| Maintainability | Major Refactoring | None |
| Educational Quality | Complete Learning Path | 100% |

---

# 9. Acceptance Criteria

BPSBGS được xem là đạt mục tiêu khi:

- Có thể sinh toàn bộ giáo trình từ Specification.
- Không có chương vi phạm Template.
- Không có chương thiếu Metadata.
- Không có chương thiếu Learning Objectives.
- Không có chương thiếu References.
- Không có chương thiếu Exercises.
- Không có chương thiếu Enterprise Case Study.

---

# 10. Dependencies

Goals phụ thuộc:

- Vision
- Governance
- Glossary

Goals là cơ sở để xây dựng Scope, Architecture và các Requirement ở các tài liệu tiếp theo.

---

# 11. References

- ISO/IEC/IEEE 29148
- Bloom's Taxonomy
- Java Language Specification
- Java Virtual Machine Specification

---

# 12. Revision History

| Version | Date | Author | Changes |
|----------|------|--------|---------|
| 1.0.0 | TBD | Project | Initial Draft |

---

# 13. Next Document

04-Scope.md