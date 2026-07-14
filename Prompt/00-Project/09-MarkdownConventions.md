# Markdown Conventions

Document ID: BPSBGS-STD-002

Version: 1.0.0

Status: Draft

Depends On

- README.md
- Governance.md
- Document-Conventions.md
- Naming-Conventions.md

---

# 1. Purpose

Tài liệu này định nghĩa chuẩn Markdown được sử dụng xuyên suốt Backend Problems Book Generation Specification (BPSBGS).

Mục tiêu:

- Chuẩn hóa định dạng Markdown.
- Đảm bảo mọi tài liệu có cùng phong cách trình bày.
- Tăng khả năng đọc.
- Hỗ trợ chuyển đổi sang PDF, HTML, EPUB, DOCX.
- Giảm sự khác biệt giữa các chương được sinh bởi AI.

Markdown Convention là chuẩn bắt buộc đối với:

- Specification
- Prompt
- Generated Book
- Blueprint
- Quality Report

---

# 2. Markdown Standard

BPSBGS sử dụng:

- CommonMark
- GitHub Flavored Markdown (GFM)

Không sử dụng các cú pháp Markdown không tương thích với CommonMark.

---

# 3. File Encoding

Tất cả file Markdown SHALL:

- UTF-8 Encoding
- LF Line Ending
- Không có BOM

---

# 4. Heading Convention

Sử dụng ATX Heading.

Ví dụ:

# Title

## Section

### Subsection

#### Topic

Không sử dụng:

Title
=====

---

# 5. Heading Rules

- Chỉ có duy nhất một H1 trong mỗi file.
- Heading không được bỏ cấp.
- Không nhảy từ H2 lên H4.

Ví dụ sai:

```
##
####
```

---

# 6. Heading Numbering

Heading chính phải đánh số.

Ví dụ:

```
# 1. Purpose

## 1.1 Objectives

## 1.2 Scope

# 2. Overview
```

---

# 7. Paragraph Rules

- Một ý chính là một đoạn.
- Không tạo đoạn quá dài.
- Không xuống dòng giữa câu.

---

# 8. List Convention

Sử dụng:

```
-

*

1.
```

Không trộn nhiều kiểu list trong cùng một cấp.

Ví dụ:

```
- Item A
- Item B
```

---

# 9. Code Block Convention

Luôn khai báo ngôn ngữ.

Ví dụ:

```java
public class Main {

}
```

Không dùng:

```
code
```

---

# 10. Inline Code

Tên class, package, method, keyword, command phải dùng:

```
`HashMap`
```

Ví dụ:

```
`ArrayList`

`Thread`

`volatile`
```

---

# 11. Quote Convention

Dùng:

```
>
```

Ví dụ:

> Java is platform independent.

Không sử dụng quote để thay thế heading.

---

# 12. Table Convention

Bảng phải có header.

Ví dụ:

| Feature | Java 8 | Java 21 |
|----------|---------|----------|

---

# 13. Diagram Convention

Mặc định sử dụng ASCII.

Ví dụ:

```
Source

↓

Compiler

↓

Bytecode

↓

JVM
```

Không phụ thuộc Mermaid.

---

# 14. Image Convention

Chỉ sử dụng hình ảnh khi thật sự cần thiết.

Ưu tiên:

- ASCII Diagram
- Markdown Table

---

# 15. Horizontal Rule

Sử dụng:

```
---
```

Không dùng:

```
***

___
```

---

# 16. Link Convention

External Link:

```
https://openjdk.org
```

Internal Link:

```
See Section 4.2
```

Không sử dụng link chết.

---

# 17. Reference Convention

References luôn đặt cuối tài liệu.

Ví dụ:

```
## References

- Java Language Specification
- JVMS
```

---

# 18. Warning Convention

Sử dụng blockquote.

Ví dụ:

> **Warning**
>
> Không sử dụng API đã Deprecated.

---

# 19. Note Convention

Ví dụ:

> **Note**
>
> Đây là hành vi phụ thuộc JVM.

---

# 20. Tip Convention

Ví dụ:

> **Tip**
>
> Sử dụng JMH thay vì `System.nanoTime()` để benchmark.

---

# 21. Example Convention

Ví dụ luôn theo cấu trúc.

```
Problem

↓

Incorrect Example

↓

Correct Example

↓

Explanation
```

---

# 22. Comparison Convention

Sử dụng bảng.

Ví dụ:

| Array | ArrayList |
|---------|-----------|

---

# 23. Metadata Block

Metadata luôn đặt ngay sau H1.

Ví dụ:

```
Document ID

Version

Status

Depends On
```

---

# 24. Callout Convention

Các loại Callout được phép.

- Note
- Warning
- Tip
- Important
- Best Practice

Không tạo thêm loại mới.

---

# 25. Empty Lines

- Một dòng trắng giữa hai section.
- Không có nhiều hơn hai dòng trắng liên tiếp.

---

# 26. Line Length

Khuyến nghị:

100–120 ký tự mỗi dòng đối với phần văn bản.

Không áp dụng cho:

- URL
- Code
- ASCII Diagram

---

# 27. Emoji Policy

Không sử dụng Emoji trong Specification.

Được phép trong README nếu phục vụ mục đích minh họa.

---

# 28. Markdown Lint

Khuyến nghị tuân thủ:

- markdownlint
- CommonMark Validator

Không được có lỗi lint mức Error.

---

# 29. Best Practices

- Heading ngắn gọn.
- Danh sách rõ ràng.
- Không lồng quá 4 cấp.
- Luôn khai báo ngôn ngữ cho code block.
- Mọi sơ đồ ưu tiên ASCII.

---

# 30. Compliance Checklist

Kiểm tra:

- Một H1.
- Đúng thứ tự heading.
- Có Metadata.
- Có References.
- Có Revision History.
- Có Next Document.
- Không vi phạm Markdown Standard.

---

# 31. References

- CommonMark Specification
- GitHub Flavored Markdown Spec
- Markdown Guide
- ISO/IEC/IEEE 29148

---

# 32. Revision History

| Version | Date | Author | Changes |
|----------|------|--------|---------|
| 1.0.0 | TBD | Project | Initial Draft |

---

# 33. Next Document

10-Reference-Conventions.md