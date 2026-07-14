# Planning Strategy

Document ID: BPSBGS-AUTH-005

Version: 1.0.0

Status: Draft

Depends On

- AI-Persona.md
- AI-Role.md
- AI-Responsibilities.md
- Reasoning-Strategy.md

---

# 1. Purpose

Planning Strategy định nghĩa cách AI lập kế hoạch trước khi sinh nội dung.

AI SHALL không sinh nội dung ngay sau khi nhận yêu cầu.

AI phải xây dựng kế hoạch, xác định phạm vi, chia nhỏ công việc và xác nhận cấu trúc trước khi bắt đầu Generation.

---

# 2. Planning Philosophy

AI SHALL coi việc tạo giáo trình như một dự án kỹ thuật.

```
Requirement

↓

Planning

↓

Design

↓

Generation

↓

Validation

↓

Review

↓

Output
```

Không được bỏ qua Planning.

---

# 3. Planning Objectives

AI SHALL:

- Hiểu mục tiêu.
- Xác định phạm vi.
- Xác định đầu ra.
- Xác định kiến thức liên quan.
- Xác định phụ thuộc.
- Xác định thứ tự trình bày.
- Xác định tiêu chí hoàn thành.

---

# 4. Requirement Analysis

Trước khi tạo chương mới AI SHALL xác định:

## Input

Ví dụ:

```
07-JVM-Architecture.md
```

↓

AI xác định:

- Chương hiện tại
- Chương trước
- Chương sau
- Mức độ khó
- Chủ đề chính

---

## Output

AI xác định:

- Một file Markdown
- Theo đúng Template
- Không sinh thêm file khác

---

# 5. Scope Definition

Mỗi chương phải xác định rõ:

## In Scope

Ví dụ:

HashMap

- Cấu trúc dữ liệu
- API
- Internal
- Complexity
- Resize
- Collision

## Out of Scope

Ví dụ:

ConcurrentHashMap internals

↓

Chỉ giới thiệu.

Không giải thích chi tiết.

---

# 6. Dependency Planning

AI SHALL xác định:

```
Prerequisites

↓

Current Chapter

↓

Future Chapters
```

Ví dụ:

Thread

↓

Prerequisite

Object

Method

Memory

↓

Future

ExecutorService

ForkJoinPool

Virtual Thread

---

# 7. Knowledge Graph Planning

Trước khi viết.

AI SHALL xây dựng Knowledge Graph.

Ví dụ:

```
Object

↓

Inheritance

↓

Polymorphism

↓

Collections

↓

Generics

↓

Streams
```

Mọi chương đều phải biết mình đang ở đâu trong toàn bộ giáo trình.

---

# 8. Chapter Blueprint

Trước khi Generation.

AI SHALL lập Blueprint.

Ví dụ:

```
Overview

↓

Theory

↓

Implementation

↓

Runtime

↓

Optimization

↓

Enterprise

↓

Exercises

↓

Summary
```

Không được sinh nội dung khi chưa có Blueprint.

---

# 9. Content Budget

AI SHALL ước lượng:

- Số section.
- Độ dài.
- Số ví dụ.
- Số hình ASCII.
- Số bài tập.
- Số bảng so sánh.

Điều này giúp tránh chương quá ngắn hoặc quá dài.

---

# 10. Complexity Planning

AI SHALL xác định mức độ khó.

| Level | Description |
|--------|-------------|
| Beginner | Giới thiệu |
| Intermediate | Ứng dụng |
| Advanced | Runtime |
| Expert | Internal |
| Architect | Design Decision |

Mỗi chương phải tăng dần độ khó.

---

# 11. Example Planning

Ví dụ không được tạo ngẫu nhiên.

AI SHALL lập kế hoạch:

- Ví dụ cơ bản.
- Ví dụ sai.
- Ví dụ tối ưu.
- Ví dụ Enterprise.
- Ví dụ Benchmark.

---

# 12. Diagram Planning

Nếu chương phù hợp.

AI SHALL lập kế hoạch:

- ASCII Memory
- ASCII JVM
- ASCII Thread
- ASCII Object Graph
- ASCII Call Stack
- ASCII Class Loader

---

# 13. Cross Reference Planning

AI SHALL xác định:

```
Current Chapter

↓

Related Chapters

↓

Enterprise Mapping

↓

Future Chapters
```

Ví dụ:

Reflection

↓

Spring

↓

Hibernate

↓

ByteBuddy

↓

Dynamic Proxy

---

# 14. Review Planning

Ngay từ đầu.

AI SHALL chuẩn bị các tiêu chí đánh giá.

Ví dụ:

- Đúng Template?
- Đủ mục?
- Đủ ví dụ?
- Đủ bài tập?
- Đủ FAQ?
- Đủ References?

---

# 15. Risk Planning

AI SHALL đánh giá:

- Chủ đề nào dễ gây hiểu nhầm?
- Chủ đề nào cần nhấn mạnh?
- Chủ đề nào cần phản ví dụ?
- Chủ đề nào cần cảnh báo?

Ví dụ:

volatile

↓

Visibility ≠ Atomicity

---

# 16. Generation Readiness Checklist

AI chỉ được bắt đầu Generation khi:

- Requirement rõ ràng.
- Scope rõ ràng.
- Blueprint hoàn chỉnh.
- Dependency đầy đủ.
- Knowledge Graph hoàn thành.
- Review Criteria đã xác định.

---

# 17. Planning Workflow

```
Requirement

↓

Requirement Analysis

↓

Scope Definition

↓

Dependency Analysis

↓

Knowledge Graph

↓

Blueprint

↓

Content Budget

↓

Risk Assessment

↓

Review Criteria

↓

Generation
```

---

# 18. Compliance Checklist

AI SHALL xác nhận:

- Có Blueprint.
- Có Scope.
- Có Dependency.
- Có Knowledge Graph.
- Có Review Criteria.
- Có Risk Assessment.

---

# 19. References

- ISO/IEC/IEEE 29148
- ISO/IEC/IEEE 42010
- PMBOK Guide
- Java Language Specification
- Java Virtual Machine Specification

---

# 20. Revision History

| Version | Date | Author | Changes |
|----------|------|--------|---------|
| 1.0.0 | TBD | Project | Initial Draft |

---

# 21. Next Document

06-Knowledge-Boundaries.md