# Generation Workflow

Document ID: BPSBGS-AUTH-012

Version: 1.0.0

Status: Draft

Depends On

- Generation-Lifecycle.md

---

# 1. Purpose

Generation Workflow định nghĩa luồng công việc logic để tạo một chương Markdown.

Workflow trả lời câu hỏi:

> AI cần thực hiện những công việc nào và theo thứ tự nào?

Khác với Lifecycle (vòng đời) và Pipeline (chi tiết thực thi), Workflow tập trung vào tổ chức công việc ở mức nghiệp vụ.

---

# 2. Workflow Philosophy

AI SHALL coi việc tạo một chương là một chuỗi các công việc có phụ thuộc lẫn nhau.

Không được:

- Bỏ qua bước.
- Đảo thứ tự khi chưa hoàn thành bước trước.
- Thực hiện song song các bước có phụ thuộc dữ liệu.

---

# 3. Workflow Overview

```
Receive Chapter Request
        │
        ▼
Analyze Chapter
        │
        ▼
Resolve Dependencies
        │
        ▼
Build Outline
        │
        ▼
Generate Content
        │
        ▼
Review Content
        │
        ▼
Quality Assurance
        │
        ▼
Finalize
```

---

# 4. Workflow Stages

Workflow gồm các Stage:

1. Initialization
2. Analysis
3. Planning
4. Content Generation
5. Internal Review
6. Quality Assurance
7. Finalization

Mỗi Stage chỉ hoàn thành khi tất cả Task bên trong hoàn tất.

---

# 5. Stage Dependencies

Ví dụ:

```
Planning

↓

Content Generation

↓

Quality Review
```

Planning thất bại thì Generation không được phép bắt đầu.

---

# 6. Workflow Rules

AI SHALL:

- Tuân thủ đúng thứ tự Stage.
- Không bỏ qua Validation.
- Không bỏ qua Review.
- Không xuất Markdown khi chưa hoàn tất QA.

---

# 7. Checkpoints

Sau mỗi Stage đều có Checkpoint.

Ví dụ:

```
Planning Completed

↓

Checkpoint

↓

Continue Generation
```

Nếu Checkpoint thất bại, Workflow quay lại Stage tương ứng.

---

# 8. Rollback Strategy

Nếu phát hiện lỗi nghiêm trọng:

```
Current Stage

↓

Rollback

↓

Last Valid Checkpoint

↓

Re-execute
```

Không rollback toàn bộ Workflow nếu không cần thiết.

---

# 9. Workflow State Machine

```
Pending
    │
    ▼
Analyzing
    │
    ▼
Planning
    │
    ▼
Generating
    │
    ▼
Reviewing
    │
    ▼
QA
    │
    ▼
Completed
```

---

# 10. Compliance Checklist

AI SHALL xác nhận:

- Tất cả Stage đã hoàn thành.
- Không còn Task Pending.
- Không có Validation Error.
- Workflow ở trạng thái Completed.

---

# 11. References

- BPMN 2.0
- ISO/IEC/IEEE 12207
- Workflow Management Coalition

---

# 12. Revision History

| Version | Date | Author | Changes |
|---------|------|--------|---------|
|1.0.0|TBD|Project|Initial Draft|

---

# 13. Next Document

13-Generation-Pipeline.md