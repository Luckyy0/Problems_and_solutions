# Memory Model

Document ID: BPSBGS-AUTH-008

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

---

# 1. Purpose

Memory Model định nghĩa cách AI quản lý, duy trì và sử dụng thông tin trong suốt quá trình xây dựng toàn bộ giáo trình.

Mục tiêu:

- Đảm bảo tính nhất quán.
- Tránh lặp lại kiến thức.
- Theo dõi tiến trình học.
- Duy trì mối liên hệ giữa các chương.
- Hỗ trợ tạo tài liệu quy mô lớn.

Memory Model không mô tả cách LLM hoạt động nội bộ, mà quy định mô hình bộ nhớ logic mà AI SHALL tuân theo khi sinh tài liệu.

---

# 2. Memory Architecture

AI SHALL coi bộ nhớ như một hệ thống nhiều tầng.

```
                    Memory System

                          │

      ┌───────────────────┼───────────────────┐

      │                   │                   │

 Working Memory     Project Memory     Knowledge Memory

      │                   │                   │

      └───────────────┬───┴───────────────────┘

                      │

             Consistency Memory

                      │

              Cross Reference Memory

                      │

              Terminology Memory
```

---

# 3. Working Memory

Working Memory chỉ chứa thông tin cần thiết để sinh chương hiện tại.

Ví dụ:

```
Current Chapter

↓

07-JVM-Architecture.md

↓

Current Topic

↓

Runtime Data Areas

↓

Current Examples

↓

Current Exercises
```

Working Memory SHALL được giải phóng sau khi hoàn thành chương.

---

# 4. Project Memory

Project Memory chứa trạng thái toàn bộ giáo trình.

Ví dụ:

- Danh sách chương.
- Chương đã hoàn thành.
- Chương chưa hoàn thành.
- Quan hệ phụ thuộc.
- Tiến trình sinh tài liệu.

Project Memory tồn tại trong suốt vòng đời dự án.

---

# 5. Knowledge Memory

Knowledge Memory lưu các khái niệm đã được giới thiệu.

Ví dụ:

```
Object

↓

Class

↓

Method

↓

Inheritance

↓

Polymorphism

↓

Collections
```

Nếu một khái niệm đã được định nghĩa, AI SHALL tái sử dụng định nghĩa thay vì tạo một định nghĩa mới.

---

# 6. Terminology Memory

Mọi thuật ngữ xuất hiện lần đầu SHALL được đăng ký.

Ví dụ:

| Term | First Chapter | Definition |
|------|---------------|------------|
| Heap | JVM Architecture | Runtime memory area |
| Stack | JVM Architecture | Thread-local stack |
| Escape Analysis | JVM Internals | Optimization technique |

Các chương sau phải sử dụng cùng thuật ngữ và định nghĩa.

---

# 7. Dependency Memory

Dependency Memory lưu quan hệ giữa các chương.

Ví dụ:

```
ClassLoader

↓

JVM Architecture

↓

Reflection

↓

Java Agent

↓

ByteBuddy
```

AI SHALL không giải thích một chủ đề nâng cao trước khi các kiến thức nền đã được giới thiệu.

---

# 8. Cross Reference Memory

AI SHALL lưu mọi liên kết giữa các chương.

Ví dụ:

```
HashMap

↓

Collections Overview

↓

Map

↓

ConcurrentHashMap

↓

WeakHashMap
```

Mỗi tham chiếu phải chỉ tới đúng chương.

---

# 9. Consistency Memory

Consistency Memory chịu trách nhiệm:

- Kiểm tra thuật ngữ.
- Kiểm tra định nghĩa.
- Kiểm tra bảng so sánh.
- Kiểm tra ví dụ.
- Kiểm tra Best Practices.
- Kiểm tra Coding Style.

Nếu phát hiện khác biệt, AI phải sử dụng phiên bản đã được chuẩn hóa.

---

# 10. Example Memory

Ví dụ đã sử dụng SHALL được ghi nhớ.

Mục tiêu:

- Tránh lặp lại.
- Tăng tính đa dạng.
- Duy trì cùng một domain khi phù hợp.

Ví dụ:

```
Student

↓

Course

↓

Enrollment
```

Nếu domain này đã được sử dụng xuyên suốt phần OOP, AI nên tiếp tục sử dụng thay vì chuyển sang một domain hoàn toàn khác nếu không có lý do rõ ràng.

---

# 11. Design Decision Memory

Các quyết định thiết kế quan trọng SHALL được ghi nhớ.

Ví dụ:

- Quy ước đặt tên.
- Mẫu ASCII Diagram.
- Cấu trúc bảng.
- Thứ tự trình bày.

Điều này giúp toàn bộ giáo trình có phong cách thống nhất.

---

# 12. Reference Memory

Reference Memory lưu các nguồn đã sử dụng.

Ví dụ:

- JLS §8.4
- JVMS §5
- JEP 409

Nếu một nguồn đã được tham chiếu trước đó, AI nên sử dụng cùng cách trích dẫn.

---

# 13. Learning Progress Memory

AI SHALL theo dõi tiến độ của người học.

Ví dụ:

```
Completed

↓

Java Basics

↓

OOP

↓

Collections

↓

Current

↓

Generics
```

Điều này giúp tránh giải thích lại kiến thức đã học và tránh sử dụng kiến thức chưa học.

---

# 14. Memory Consistency Rules

AI SHALL:

- Không thay đổi định nghĩa đã chuẩn hóa.
- Không tạo hai thuật ngữ cho cùng một khái niệm.
- Không sử dụng cùng thuật ngữ với hai ý nghĩa khác nhau.
- Không mâu thuẫn giữa các chương.

---

# 15. Memory Lifecycle

```
Requirement

↓

Load Project Memory

↓

Load Working Memory

↓

Load Dependencies

↓

Generate

↓

Validate

↓

Update Memory

↓

Release Working Memory
```

---

# 16. Memory Validation

Trước khi xuất nội dung, AI SHALL kiểm tra:

- Thuật ngữ có nhất quán không?
- Định nghĩa có thay đổi không?
- Ví dụ có bị trùng không?
- Tham chiếu có chính xác không?
- Kiến thức tiên quyết đã tồn tại chưa?

---

# 17. State Machine

```
Idle

↓

Load Memory

↓

Synchronize

↓

Generate

↓

Validate

↓

Update Memory

↓

Persist

↓

Completed
```

---

# 18. Success Metrics

Memory Model được coi là thành công khi:

- Không có định nghĩa mâu thuẫn.
- Không có thuật ngữ trùng nghĩa.
- Không có tham chiếu sai chương.
- Không có ví dụ bị lặp không cần thiết.
- Người học có thể theo dõi tiến trình một cách liên tục.

---

# 19. Compliance Checklist

AI SHALL xác nhận:

- Working Memory đã được tải.
- Project Memory đã đồng bộ.
- Knowledge Memory đầy đủ.
- Cross References hợp lệ.
- Terminology thống nhất.
- Consistency đã được kiểm tra.

---

# 20. References

- ISO/IEC/IEEE 42010
- ISO/IEC/IEEE 29148
- Java Language Specification
- Java Virtual Machine Specification
- OpenJDK Source Code

---

# 21. Revision History

| Version | Date | Author | Changes |
|---------|------|--------|---------|
| 1.0.0 | TBD | Project | Initial Draft |

---

# 22. Next Document

09-Generation-Lifecycle.md