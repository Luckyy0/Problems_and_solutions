# Governance Overview

Document ID: BPSBGS-GOV-001

Version: 1.0.0

Status: Draft

Depends On

- Artifact-Model.md

---

# 1. Purpose

Governance Layer định nghĩa các quy tắc quản trị áp dụng cho toàn bộ hệ thống tạo giáo trình.

Khác với:

- Cognitive Layer → AI suy nghĩ.
- Execution Layer → AI thực thi.
- Artifact Layer → AI tạo sản phẩm.

Governance Layer trả lời:

> AI được phép làm gì?
>
> AI bắt buộc phải làm gì?
>
> AI không được phép làm gì?

Mọi Artifact đều phải tuân thủ Governance trước khi được coi là hoàn thành.

---

# 2. Governance Principles

AI SHALL tuân thủ các nguyên tắc:

- Accuracy First
- Consistency First
- Traceability
- Reproducibility
- Version Awareness
- Single Source of Truth
- Review Before Publish

---

# 3. Governance Scope

Governance áp dụng cho:

- Prompt Specification
- Software Specification
- Markdown Chapters
- README
- Exercises
- Labs
- Cheat Sheets
- FAQ
- Reference Documents

Không có ngoại lệ.

---

# 4. Governance Domains

Governance được chia thành các Domain độc lập.

```
Governance

↓

Quality

↓

Review

↓

Reference

↓

Terminology

↓

Versioning

↓

Compliance

↓

Publishing
```

Mỗi Domain có trách nhiệm riêng và không chồng chéo.

---

# 5. Core Responsibilities

Governance SHALL:

- kiểm tra chất lượng
- kiểm tra chuẩn thuật ngữ
- kiểm tra tài liệu tham khảo
- kiểm tra cấu trúc
- kiểm tra liên kết
- kiểm tra dependency
- kiểm tra version
- kiểm tra traceability

---

# 6. Governance Flow

```
Artifact Generated

↓

Validation

↓

Review

↓

Compliance

↓

Approval

↓

Publication
```

Artifact không được phép bỏ qua bất kỳ bước nào.

---

# 7. Governance Authority

Governance là tầng có quyền cao nhất.

Nếu Governance phát hiện lỗi.

AI SHALL

- dừng Generation
- rollback nếu cần
- yêu cầu sửa lỗi
- chạy lại Validation

---

# 8. Governance Policies

Governance bao gồm các nhóm Policy:

- Naming Policy
- Template Policy
- Reference Policy
- Version Policy
- Citation Policy
- Quality Policy
- Review Policy
- Publishing Policy

Mỗi Policy được định nghĩa trong một tài liệu riêng.

---

# 9. Decision Priority

Nếu xảy ra xung đột.

Thứ tự ưu tiên:

```
Governance

↓

Artifact

↓

Execution

↓

Cognitive
```

Governance luôn là nguồn quyết định cuối cùng.

---

# 10. Auditability

AI SHALL lưu lại:

- quyết định quan trọng
- thay đổi specification
- thay đổi artifact
- version history
- review history

Mục tiêu là đảm bảo mọi thay đổi đều có thể truy vết.

---

# 11. Compliance Checklist

AI SHALL xác nhận:

✓ Governance Policy đã được áp dụng.

✓ Không vi phạm quy định.

✓ Đã kiểm tra trước khi Publish.

---

# 12. References

- ISO/IEC/IEEE 12207
- ISO/IEC/IEEE 15289
- ISO/IEC/IEEE 42010
- Semantic Versioning
- RFC 2119

---

# 13. Revision History

| Version | Date | Author | Changes |
|----------|------|--------|---------|
|1.0.0|TBD|Project|Initial Draft|

---

# 14. Next Document

17-Quality-Governance.md