# Document Conventions

Document ID: BPSBGS-PRJ-007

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

---

# 1. Purpose

Document Conventions định nghĩa các quy tắc chung được áp dụng cho toàn bộ tài liệu trong Backend Problems Book Generation Specification (BPSBGS).

Mục tiêu:

- Chuẩn hóa toàn bộ tài liệu.
- Tăng tính nhất quán.
- Giảm trùng lặp quy tắc.
- Làm nền tảng cho các Specification phía sau.

Không tài liệu nào được phép định nghĩa lại các quy tắc đã được mô tả tại đây.

---

# 2. Scope

Các quy tắc trong tài liệu này áp dụng cho:

- Software Specification
- Book Specification
- Prompt Specification
- Chapter Blueprint
- Metadata
- Quality Report
- Generated Markdown
- Future Specifications

---

# 3. Documentation Principles

Toàn bộ tài liệu phải tuân thủ các nguyên tắc sau.

## Accuracy

Thông tin phải chính xác.

Không được suy diễn nếu không có nguồn.

---

## Consistency

Một khái niệm chỉ được định nghĩa một lần.

Các tài liệu khác chỉ được tham chiếu.

---

## Traceability

Mọi Requirement phải có khả năng truy vết.

Ví dụ:

```
REQ-001

↓

Architecture

↓

Prompt

↓

Generated Chapter
```

---

## Separation of Concerns

Mỗi tài liệu chỉ mô tả một nhóm vấn đề.

Ví dụ:

Architecture

↓

Không chứa Prompt.

---

Prompt

↓

Không chứa Book Metadata.

---

## Single Source of Truth

Không sao chép định nghĩa giữa các tài liệu.

Ví dụ:

Danh sách chương

↓

Book Specification

Prompt chỉ tham chiếu.

---

# 4. Document Structure

Mọi tài liệu phải có cấu trúc sau.

```
Title

Metadata

Purpose

Scope

Main Content

References

Revision History

Next Document
```

Không được thay đổi thứ tự.

---

# 5. Metadata Standard

Mọi tài liệu phải có phần Metadata.

Ví dụ:

```
Document ID

Version

Status

Author

Depends On
```

---

## Document ID Convention

```
BPSBGS-<CATEGORY>-<NUMBER>
```

Ví dụ:

```
BPSBGS-PRJ-001

BPSBGS-AUTH-001

BPSBGS-BOOK-003

BPSBGS-QA-002
```

---

## Version Format

Semantic Versioning.

```
Major.Minor.Patch
```

Ví dụ:

```
1.0.0

1.1.0

2.0.0
```

---

## Status

Chỉ sử dụng các trạng thái sau.

- Draft
- Review
- Approved
- Deprecated
- Archived

---

# 6. Heading Convention

Heading phải tuân theo Markdown ATX Style.

Ví dụ:

```
#

##

###

####
```

Không sử dụng underline heading.

---

# 7. Numbering Convention

Heading được đánh số liên tục.

Ví dụ:

```
1

1.1

1.2

2

2.1
```

Không reset trong cùng một tài liệu.

---

# 8. Terminology Convention

Các thuật ngữ sau phải được giữ nguyên bằng tiếng Anh.

Ví dụ:

- Bytecode
- Garbage Collection
- Runtime
- Thread
- Heap
- Stack
- Class Loader
- Escape Analysis
- HotSpot
- JVM
- JIT

Không dịch sang tiếng Việt.

---

# 9. Keyword Convention

Các từ khóa bắt buộc phải viết IN HOA.

```
SHALL

SHALL NOT

SHOULD

SHOULD NOT

MAY

MUST
```

Ý nghĩa tuân theo RFC 2119.

---

# 10. Diagram Convention

Sơ đồ mặc định sử dụng ASCII.

Ví dụ:

```
Compiler

↓

Bytecode

↓

JVM

↓

Execution
```

Không phụ thuộc Mermaid hoặc PlantUML.

---

# 11. Example Convention

Ví dụ luôn theo thứ tự.

```
Problem

↓

Incorrect Example

↓

Correct Example

↓

Explanation

↓

Best Practice
```

Không chỉ đưa code.

---

# 12. Code Convention

Toàn bộ code sử dụng:

```
Java SE 21
```

Không sử dụng API đã Deprecated.

Nếu cần minh họa lịch sử phải ghi rõ phiên bản.

---

# 13. Table Convention

Bảng phải có tiêu đề rõ ràng.

Ví dụ:

| Feature | Java 8 | Java 21 |
|----------|---------|----------|

---

# 14. Reference Convention

Nguồn tham khảo theo thứ tự ưu tiên.

1. Java Language Specification
2. Java Virtual Machine Specification
3. Oracle Documentation
4. OpenJDK Source
5. JEP
6. RFC
7. Academic Paper
8. Wikipedia (chỉ khi cần lịch sử)

---

# 15. Cross Reference Convention

Không sao chép nội dung giữa các tài liệu.

Sử dụng:

```
See:

Book Specification

Section 4.3
```

---

# 16. Requirement Identifier

Requirement sử dụng định dạng.

```
REQ-0001
```

Quality Rule.

```
QR-0001
```

Book Rule.

```
BR-0001
```

Prompt Rule.

```
PR-0001
```

---

# 17. Revision History Convention

Mọi tài liệu đều phải có bảng.

| Version | Date | Author | Changes |
|----------|------|--------|---------|

---

# 18. Definition of Done

Một tài liệu được coi là hoàn thành khi:

- Đúng Template.
- Có Metadata.
- Có References.
- Có Revision History.
- Có Next Document.
- Không vi phạm Document Convention.

---

# 19. Compliance Checklist

Trước khi phát hành, kiểm tra:

- Có đúng Metadata.
- Có đúng Heading.
- Có đúng Numbering.
- Có đúng Terminology.
- Có đúng References.
- Có đúng Version.
- Có đúng Status.
- Có đúng Requirement ID.

---

# 20. References

- ISO/IEC/IEEE 29148
- ISO/IEC/IEEE 42010
- RFC 2119
- Semantic Versioning 2.0.0
- CommonMark Specification

---

# 21. Revision History

| Version | Date | Author | Changes |
|----------|------|--------|---------|
| 1.0.0 | TBD | Project | Initial Draft |

---

# 22. Next Document

08-Naming-Conventions.md