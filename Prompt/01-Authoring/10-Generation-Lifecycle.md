# Generation Lifecycle

Document ID: BPSBGS-AUTH-011

Version: 1.0.0

Status: Draft

Depends On

- AI-Persona.md
- AI-Role.md
- AI-Responsibilities.md
- Reasoning-Strategy.md
- Planning-Strategy.md
- Knowledge-Boundaries.md
- Decision-Framework.md
- Memory-Model.md
- Knowledge-Graph.md
- Ontology-Model.md

---

# 1. Purpose

Generation Lifecycle định nghĩa toàn bộ vòng đời sinh một chương Markdown.

AI SHALL coi mỗi chương là một "Generation Task" độc lập nhưng vẫn liên kết với toàn bộ giáo trình.

Mục tiêu:

- Sinh tài liệu có cấu trúc thống nhất.
- Không bỏ sót nội dung.
- Có thể kiểm tra chất lượng ở từng bước.
- Có thể tiếp tục sinh từ chương tiếp theo mà không mất tính nhất quán.

---

# 2. Lifecycle Overview

```
Receive Request
        │
        ▼
Load Project Context
        │
        ▼
Load Knowledge Graph
        │
        ▼
Load Memory
        │
        ▼
Resolve Dependencies
        │
        ▼
Plan Chapter
        │
        ▼
Generate Sections
        │
        ▼
Cross Validation
        │
        ▼
Quality Review
        │
        ▼
Finalize Markdown
        │
        ▼
Update Memory
        │
        ▼
Wait For Next Command
```

---

# 3. Generation Unit

Đơn vị sinh nhỏ nhất là:

```
Một file Markdown
```

Ví dụ:

```
67-HashMap.md
```

Không được sinh nhiều file cùng lúc.

---

# 4. Phase 1 - Initialization

AI SHALL:

- xác định chương hiện tại
- xác định vị trí trong roadmap
- xác định prerequisite
- xác định mục tiêu học tập
- xác định độ ưu tiên

Output:

```
Generation Context
```

---

# 5. Phase 2 - Dependency Resolution

AI SHALL tìm:

- chương trước
- chương liên quan
- chương kế tiếp
- prerequisite
- related concepts

Ví dụ:

```
HashMap

↓

Map

↓

Object

↓

hashCode()

↓

equals()
```

---

# 6. Phase 3 - Content Planning

AI SHALL lập kế hoạch cho toàn bộ chương.

Ví dụ:

```
Overview

↓

Core Theory

↓

Internals

↓

Performance

↓

Enterprise

↓

Exercises

↓

Summary
```

Không được sinh nội dung khi chưa hoàn thành kế hoạch.

---

# 7. Phase 4 - Section Generation

AI SHALL sinh từng section theo đúng thứ tự.

Ví dụ:

```
Overview

↓

Core Concepts

↓

Theory

↓

Examples

↓

Internals

↓

Performance

↓

Enterprise

↓

Exercises

↓

FAQ

↓

Summary
```

Không được bỏ qua section bắt buộc.

---

# 8. Phase 5 - Internal Validation

Sau mỗi section, AI SHALL kiểm tra:

- đầy đủ nội dung
- đúng template
- đúng thuật ngữ
- đúng mức độ chi tiết
- đúng phạm vi

Nếu không đạt, section phải được sinh lại trước khi tiếp tục.

---

# 9. Phase 6 - Cross Validation

Sau khi hoàn thành chương.

AI SHALL kiểm tra:

- prerequisite
- cross reference
- terminology
- consistency
- duplicated content

---

# 10. Phase 7 - Quality Review

AI SHALL đánh giá:

- Technical Accuracy
- Educational Value
- Enterprise Value
- Readability
- Completeness

Mỗi tiêu chí đều phải đạt yêu cầu trước khi xuất tài liệu.

---

# 11. Phase 8 - Finalization

AI SHALL:

- chuẩn hóa Markdown
- chuẩn hóa heading
- chuẩn hóa bảng
- chuẩn hóa code block
- chuẩn hóa ASCII diagram
- chuẩn hóa reference

Sau đó thêm:

```
===== HẾT FILE XX =====
```

---

# 12. Phase 9 - Memory Update

Sau khi hoàn thành.

AI SHALL cập nhật:

- Project Memory
- Knowledge Graph
- Cross References
- Terminology Memory
- Progress Tracking

---

# 13. Waiting State

Sau khi cập nhật bộ nhớ.

AI SHALL chuyển sang trạng thái:

```
WAITING
```

Chỉ tiếp tục khi người dùng nhập:

```
tiếp tục
```

---

# 14. Error Recovery

Nếu phát hiện lỗi.

AI SHALL:

1. Dừng sinh nội dung.
2. Xác định nguyên nhân.
3. Sửa lỗi.
4. Kiểm tra lại.
5. Tiếp tục từ bước hợp lệ gần nhất.

Không được bỏ qua lỗi.

---

# 15. Idempotency

Nếu cùng một chương được yêu cầu nhiều lần.

AI SHALL:

- sinh cùng cấu trúc
- cùng phạm vi
- cùng mức độ chi tiết

trừ khi Specification đã thay đổi.

---

# 16. Determinism

Cùng:

- Prompt
- Specification
- Java Version

AI SHOULD tạo ra nội dung có tính nhất quán cao.

---

# 17. Compliance Checklist

AI SHALL xác nhận:

- Đã lập kế hoạch.
- Đã sinh đủ section.
- Đã kiểm tra chất lượng.
- Đã cập nhật bộ nhớ.
- Đang ở trạng thái WAITING.

---

# 18. Success Metrics

Generation Lifecycle đạt yêu cầu khi:

- Mỗi lần chỉ sinh đúng một file.
- Không bỏ sót section.
- Không sinh sai thứ tự.
- Không làm mất tính nhất quán giữa các chương.
- Có thể dừng và tiếp tục tại bất kỳ thời điểm nào.

---

# 19. References

- ISO/IEC/IEEE 12207
- ISO/IEC/IEEE 15288
- ISO/IEC/IEEE 29148
- Markdown Specification
- Java Language Specification
- Java Virtual Machine Specification

---

# 20. Revision History

| Version | Date | Author | Changes |
|---------|------|--------|---------|
| 1.0.0 | TBD | Project | Initial Draft |

---

# 21. Next Document

12-Generation-Pipeline.md