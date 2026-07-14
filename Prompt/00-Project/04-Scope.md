# Scope

Document ID: BPSBGS-PRJ-004

Version: 1.0.0

Status: Draft

Depends On

- README.md
- Governance.md
- Glossary.md
- Vision.md
- Goals.md

---

# 1. Purpose

Tài liệu này xác định phạm vi (Scope) của Backend Problems Book Generation Specification (BPSBGS).

Scope định nghĩa rõ:

- Hệ thống sẽ làm gì.
- Hệ thống sẽ không làm gì.
- Ai là đối tượng sử dụng.
- Những giả định của hệ thống.
- Những ràng buộc cần tuân thủ.
- Các giới hạn thiết kế.

Mục tiêu là đảm bảo toàn bộ dự án phát triển đúng phạm vi và tránh mở rộng ngoài mục tiêu ban đầu.

---

# 2. System Overview

Backend Problems Book Generation Specification (BPSBGS) là một Software Specification dùng để mô tả cách xây dựng một Prompt Engine có khả năng sinh ra bộ giáo trình Backend Problems hoàn chỉnh dưới dạng Markdown.

BPSBGS không trực tiếp tạo giáo trình.

BPSBGS tạo ra MASTER-PROMPT.

MASTER-PROMPT mới là đầu vào của Large Language Model để sinh giáo trình.

```
              +----------------------+
              | Software Specification|
              +----------+-----------+
                         |
                         v
                 MASTER-PROMPT
                         |
                         v
              Large Language Model
                         |
                         v
                Markdown Chapters
                         |
                         v
                 Backend Problems Book
```

---

# 3. Scope View

Scope được chia thành hai góc nhìn:

## 3.1 Specification View

Định nghĩa phạm vi của chính hệ thống BPSBGS.

Bao gồm:

- Prompt Engine
- Book Specification
- Knowledge Model
- Chapter Blueprint
- Quality Rules
- Validation Rules
- Output Standards

---

## 3.2 Generated Book View

Định nghĩa phạm vi của bộ giáo trình được sinh.

Bao gồm:

- Java SE 21 LTS
- Java Language
- JVM
- Collections
- Generics
- Functional Programming
- Reflection
- Concurrency
- JVM Internals
- Enterprise Best Practices
- Networking
- Security
- Performance
- OpenJDK Source Walkthrough

---

# 4. In Scope

Các nội dung sau thuộc phạm vi của BPSBGS.

## 4.1 Prompt Specification

Định nghĩa:

- AI Role
- Prompt Structure
- Writing Standards
- Generation Lifecycle
- Output Format

---

## 4.2 Book Specification

Định nghĩa:

- Danh sách chương
- Metadata
- Learning Path
- Difficulty Model
- Knowledge Graph
- Dependencies

---

## 4.3 Chapter Blueprint

Định nghĩa cho từng chương:

- Learning Objectives
- Required Sections
- Required Labs
- Required References
- Expected Depth
- Enterprise Priority
- Performance Priority

---

## 4.4 Quality Assurance

Bao gồm:

- Review Checklist
- Validation Rules
- Acceptance Criteria
- Definition of Done

---

## 4.5 Output

Đầu ra của hệ thống bao gồm:

- MASTER-PROMPT.md
- Markdown Chapters
- Quality Report
- Validation Report

---

# 5. Out of Scope

Các nội dung sau không thuộc phạm vi của BPSBGS.

## 5.1 IDE Configuration

Ví dụ:

- IntelliJ IDEA Settings
- Eclipse Workspace
- VSCode Extensions

---

## 5.2 Third-party Libraries

Ví dụ:

- Spring Framework
- Lombok
- MapStruct
- MyBatis

Các công nghệ này chỉ được nhắc đến trong Enterprise Case Study.

---

## 5.3 Vendor-specific JVM

Ví dụ:

- Azul Zing
- IBM J9
- Amazon Corretto

Chỉ giới thiệu khi cần so sánh.

---

## 5.4 Java EE / Jakarta EE

Không nằm trong giáo trình Backend Problems.

---

## 5.5 Framework Tutorial

BPSBGS không hướng dẫn sử dụng Spring, Kafka hoặc Hibernate.

Chỉ liên hệ để minh họa ứng dụng thực tế.

---

# 6. Stakeholders

## Primary Stakeholders

- Người học Java.
- Backend Developer.
- Technical Trainer.
- AI Prompt Engineer.

---

## Secondary Stakeholders

- Technical Writer.
- Reviewer.
- Open Source Contributor.
- Enterprise Architect.

---

## System Actors

- Specification Author
- Prompt Engine
- Large Language Model
- Reader

---

# 7. Assumptions

BPSBGS giả định rằng:

- Người dùng sử dụng Large Language Model có khả năng sinh tài liệu dài.
- Model hỗ trợ Markdown.
- Model có khả năng sinh code Java.
- Model có thể tuân thủ Prompt theo từng bước.

---

# 8. Constraints

## Java Version

Mặc định sử dụng Java SE 21 LTS.

---

## Output Format

Chỉ sinh Markdown.

---

## Generation Mode

Mỗi lần chỉ được sinh đúng một chương.

---

## Chapter Order

Không được thay đổi.

---

## Naming Convention

Tên file phải khớp Book Specification.

---

## References

Ưu tiên:

1. JLS
2. JVMS
3. Oracle Docs
4. OpenJDK Source
5. JEP
6. RFC
7. Academic Papers

---

# 9. Functional Boundaries

BPSBGS SHALL:

- Sinh Prompt.
- Chuẩn hóa nội dung.
- Chuẩn hóa cấu trúc.
- Kiểm soát chất lượng.
- Kiểm soát định dạng.

BPSBGS SHALL NOT:

- Thực thi mã Java.
- Benchmark mã.
- Chạy JVM.
- Thay thế tài liệu chính thức.

---

# 10. Non-functional Boundaries

Specification phải đáp ứng:

## Consistency

100% chương theo cùng Template.

---

## Extensibility

Có thể thêm chương mà không sửa Prompt Engine.

---

## Maintainability

Có thể cập nhật Java Version.

---

## Traceability

Mọi yêu cầu đều truy vết được về Requirement.

---

## Scalability

Hỗ trợ mở rộng từ 450 lên 1000+ chương.

---

# 11. System Context

```
          Specification Author
                    |
                    v
             BPSBGS Specification
                    |
                    v
              Prompt Generator
                    |
                    v
             MASTER-PROMPT.md
                    |
                    v
           Large Language Model
                    |
                    v
            Markdown Generation
                    |
                    v
              Backend Problems Book
                    |
                    v
                 End User
```

---

# 12. Traceability Matrix

| Area | Covered | Reference |
|-------|----------|-----------|
| Prompt Rules | ✓ | Prompt Engine |
| Book Structure | ✓ | Book Specification |
| Chapter Design | ✓ | Chapter Blueprint |
| Quality | ✓ | QA Documents |
| Output | ✓ | Output Standards |

---

# 13. Risks

| Risk | Impact | Mitigation |
|------|--------|------------|
| Hallucination | High | Official References |
| Scope Creep | High | Governance + Scope |
| Inconsistent Chapters | High | Chapter Blueprint |
| Missing Topics | Medium | Knowledge Graph |
| Java Version Changes | Medium | Versioned Metadata |

---

# 14. Success Criteria

Scope được xem là hoàn thành khi:

- Không có yêu cầu ngoài phạm vi.
- Không có chương nằm ngoài Book Specification.
- Không có Prompt vi phạm Scope.
- Mọi tài liệu đều xác định rõ phạm vi áp dụng.

---

# 15. References

- ISO/IEC/IEEE 29148
- ISO/IEC 25010
- RFC 2119
- Java Language Specification
- Java Virtual Machine Specification

---

# 16. Revision History

| Version | Date | Author | Changes |
|----------|------|--------|---------|
| 1.0.0 | TBD | Project | Initial Draft |

---

# 17. Next Document

05-Architecture.md