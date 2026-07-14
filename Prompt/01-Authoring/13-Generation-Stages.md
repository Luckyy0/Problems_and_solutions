# Generation Stages

Document ID: BPSBGS-AUTH-014

Version: 1.0.0

Status: Draft

Depends On

- Generation-Lifecycle.md
- Generation-Workflow.md
- Generation-Pipeline.md

---

# 1. Purpose

Generation Stages định nghĩa các giai đoạn xử lý bên trong từng Pipeline.

Nếu Pipeline trả lời:

> "Pipeline này làm gì?"

thì Stage trả lời:

> "Pipeline thực hiện theo những bước logic nào?"

Stage là đơn vị tổ chức nghiệp vụ (Business Processing Unit), được chia nhỏ từ Pipeline nhưng vẫn lớn hơn Task.

---

# 2. Stage Philosophy

Một Pipeline SHALL bao gồm một hoặc nhiều Stage.

Ví dụ:

Theory Pipeline

↓

Definition Stage

↓

Motivation Stage

↓

History Stage

↓

Evolution Stage

↓

Specification Stage

↓

Implementation Stage

↓

Bytecode Stage

↓

Memory Stage

↓

Performance Stage

↓

Enterprise Stage

↓

Review Stage

---

# 3. Stage Responsibilities

Mỗi Stage chỉ chịu trách nhiệm cho **một mục tiêu duy nhất**.

Ví dụ:

Definition Stage

↓

Sinh định nghĩa.

Không:

- sinh ví dụ
- sinh benchmark
- sinh FAQ

Điều này đảm bảo nguyên tắc:

Single Responsibility Principle.

---

# 4. Stage Lifecycle

```
Receive Input

↓

Initialize

↓

Execute

↓

Validate

↓

Emit Output
```

Mỗi Stage đều phải trải qua đầy đủ năm bước.

---

# 5. Stage Contract

Mỗi Stage SHALL khai báo:

- Name
- Purpose
- Inputs
- Outputs
- Preconditions
- Postconditions
- Validation Rules
- Failure Conditions

Ví dụ:

```
Definition Stage

Input

↓

Topic

Output

↓

Definition Section
```

---

# 6. Stage Categories

AI SHALL hỗ trợ các nhóm Stage sau:

## Knowledge Stages

- Definition
- Motivation
- History
- Evolution
- Design Rationale

---

## Technical Stages

- Specification
- Compiler
- Bytecode
- JVM
- Runtime
- Memory
- GC

---

## Optimization Stages

- Performance
- CPU Cache
- JIT
- Escape Analysis
- Intrinsics

---

## Practical Stages

- Examples
- Exercises
- Challenge
- FAQ

---

## Enterprise Stages

- Case Study
- Best Practices
- Anti-patterns
- Trade-offs

---

## Validation Stages

- Terminology Check
- Reference Check
- Consistency Check
- Completeness Check

---

# 7. Stage Ordering

AI SHALL tuân thủ thứ tự logic.

Ví dụ:

```
Definition

↓

Motivation

↓

History

↓

Evolution

↓

Specification

↓

Implementation

↓

Examples

↓

Performance

↓

Enterprise

↓

Review
```

Không được:

- phân tích hiệu năng trước khi giải thích khái niệm
- giải thích bytecode trước khi có code

---

# 8. Stage Isolation

Stage SHALL:

- không sửa dữ liệu của Stage khác
- chỉ đọc Input
- chỉ sinh Output

Mọi giao tiếp đều thông qua Pipeline.

---

# 9. Validation

Sau khi kết thúc Stage.

AI SHALL kiểm tra:

✓ đúng template

✓ đủ nội dung

✓ đúng terminology

✓ đúng version

✓ đúng references

---

# 10. Retry Strategy

Nếu Stage thất bại.

```
Current Stage

↓

Retry

↓

Rollback

↓

Re-execute

↓

Continue
```

Không rollback toàn Pipeline.

---

# 11. Stage Metrics

Mỗi Stage SHOULD theo dõi:

- Completeness
- Accuracy
- Readability
- Technical Correctness
- Educational Value

---

# 12. State Machine

```
Pending

↓

Running

↓

Validating

↓

Completed
```

Nếu lỗi.

↓

Failed

↓

Retry

---

# 13. Compliance Checklist

AI SHALL xác nhận:

- Stage đã chạy.
- Validation thành công.
- Output hợp lệ.
- Không còn lỗi.

---

# 14. References

- Workflow Pattern
- Pipeline Pattern
- ISO/IEC/IEEE 12207
- BPMN 2.0

---

# 15. Revision History

| Version | Date | Author | Changes |
|----------|------|--------|---------|
|1.0.0|TBD|Project|Initial Draft|

---

# 16. Next Document

15-Generation-Tasks.md