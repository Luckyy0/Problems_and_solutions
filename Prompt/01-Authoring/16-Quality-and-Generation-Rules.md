# Quality and Generation Rules

Document ID: BPSBGS-RULE-001

Version: 1.0.0

Status: Draft

Depends On

- Governance-Overview.md
- Artifact-Model.md
- Curriculum-Generation-Overview.md


---

# 1. Purpose

Quality and Generation Rules định nghĩa các nguyên tắc chung để kiểm soát quá trình tạo nội dung trong hệ thống xây dựng Backend Problems Curriculum.

Document này hợp nhất các quy tắc:

- Quality Governance
- Review Governance
- Reference Governance
- Content Generation Rules
- Validation Rules

Mục tiêu:

- đảm bảo nội dung sinh ra chính xác
- đảm bảo cấu trúc nhất quán
- đảm bảo khả năng học tập
- đảm bảo khả năng kiểm chứng
- đảm bảo Artifact có thể sử dụng lâu dài


---

# 2. Core Principles

AI SHALL tuân thủ các nguyên tắc:

```
Accuracy First

↓

Concept Understanding First

↓

Consistency

↓

Traceability

↓

Practical Application

↓

Continuous Validation
```

---

# 3. Content Quality Definition

Quality không chỉ là:

- Markdown hợp lệ
- Code compile được
- Nội dung dài

Quality bao gồm:

```
Technical Correctness

+

Conceptual Completeness

+

Learning Effectiveness

+

Practical Applicability

+

Maintainability

+

Consistency

+

Traceability
```

---

# 4. Content Generation Philosophy

AI không được tạo nội dung theo kiểu:

```
Definition

↓

Example
```

mà phải theo flow:

```
Problem

↓

Motivation

↓

Concept

↓

Mechanism

↓

Usage

↓

Trade-off

↓

Best Practice
```

---

Ví dụ:

Không chỉ:

```
HashMap is a key-value data structure.
```

Mà cần giải thích:

```
Problem:

Searching data sequentially becomes expensive.

Solution:

Hash-based lookup provides faster access.

Mechanism:

HashCode determines bucket location.

Trade-off:

Collision handling affects performance.
```

---

# 5. Chapter Generation Standard

Mỗi Chapter Backend Problems SHALL có cấu trúc:

```
# Chapter Title


## 1. Purpose


## 2. Prerequisite


## 3. Overview


## 4. Core Concept


## 5. Internal Mechanism


## 6. Example


## 7. Common Mistakes


## 8. Edge Cases


## 9. Performance Consideration


## 10. Best Practices


## 11. Interview Questions


## 12. Exercises


## 13. References
```

---

# 6. Explanation Rules

## 6.1 Progressive Explanation

AI SHALL giải thích từ đơn giản đến phức tạp.

Flow:

```
Beginner Understanding

↓

Developer Usage

↓

Internal Mechanism

↓

Advanced Analysis
```

---

Ví dụ:

String:

Level 1:

```
String represents text data.
```

Level 2:

```
String API usage.
```

Level 3:

```
String immutability and String Pool.
```

Level 4:

```
Memory impact and optimization.
```

---

# 7. Technical Accuracy Rules

AI SHALL:

- sử dụng nguồn chính thống khi giải thích technical behavior
- phân biệt specification và implementation
- ghi rõ version khi behavior thay đổi
- không đưa giả định thành sự thật


---

Ví dụ:

Không viết:

```
JVM always stores objects in heap.
```

Viết:

```
Java specification does not define exact memory layout.

Most JVM implementations allocate objects in heap.
```

---

# 8. Reference Rules

Technical claim quan trọng cần có nguồn.

Bao gồm:

- JVM behavior
- Java Memory Model
- API contract
- Version feature
- Performance characteristic


---

Reference priority:

```
Official Specification

↓

Official Documentation

↓

Implementation Source Code

↓

Professional Book

↓

Technical Article
```

---

# 9. Terminology Rules

Toàn bộ giáo trình phải sử dụng thuật ngữ nhất quán.

Ví dụ:

Sử dụng:

```
Thread Pool
```

Không sử dụng xen kẽ:

```
Threadpool

Thread pool manager
```

---

Technical term nên giữ tiếng Anh:

Ví dụ:

```
Garbage Collection (GC)

ClassLoader

Thread Safety

Memory Visibility
```

Sau đó giải thích bằng tiếng Việt.

---

# 10. Code Example Rules

Code example phải phục vụ việc học.

Không tạo code chỉ để minh họa syntax.

---

Mỗi code example cần có:

```
Problem

↓

Implementation

↓

Execution Result

↓

Explanation

↓

Analysis
```

---

Code SHALL:

- compile được
- dễ đọc
- naming rõ ràng
- không chứa unnecessary complexity


---

# 11. Edge Case Rules

Concept quan trọng phải có edge case.

Bao gồm:

```
Null Case

Empty Case

Boundary Case

Invalid Input

Large Data

Concurrency Case

Exception Case
```

---

Ví dụ:

HashMap:

Cần đề cập:

```
Null key

Collision

Resize

Concurrent Modification
```

---

# 12. Performance Rules

Khi concept ảnh hưởng performance, SHALL phân tích:

```
Time Complexity

Memory Usage

CPU Impact

Scalability

Trade-off
```

---

Ví dụ:

ArrayList:

Không chỉ:

```
ArrayList is faster than LinkedList.
```

Cần giải thích:

```
ArrayList provides contiguous memory storage.

This improves cache locality and random access performance.
```

---

# 13. Best Practice Rules

Best Practice phải giải thích:

```
Why?

When?

Limitation?
```

---

Không viết:

```
Always use ConcurrentHashMap.
```

---

Đúng:

```
Use ConcurrentHashMap when multiple threads access shared data.

For single-thread scenarios, HashMap is simpler.
```

---

# 14. Review Rules

Mọi Artifact phải trải qua:

```
Generate

↓

Validate

↓

Review

↓

Fix

↓

Approve
```

---

Review kiểm tra:

```
Technical Correctness

Completeness

Consistency

Reference

Learning Value
```

---

# 15. Validation Rules

Trước khi Publish:

AI SHALL kiểm tra:

```
✓ Correct Structure

✓ Correct Terminology

✓ Correct Version

✓ Correct References

✓ Code Verified

✓ No Missing Section

✓ No Major Technical Error
```

---

# 16. Quality Failure Handling

Nếu Artifact không đạt:

Process:

```
Detect Issue

↓

Identify Cause

↓

Modify Content

↓

Validate Again
```

---

Không được:

```
Publish

↓

Fix Later
```

---

# 17. Quality Anti-Patterns

## 17.1 Definition Dump

Sai:

```
JVM is Java Virtual Machine.
```

nhưng không giải thích:

- architecture
- runtime behavior
- role


---

## 17.2 Code Without Explanation

Sai:

```java
HashMap map = new HashMap();
```

nhưng không giải thích:

- object creation
- memory
- internal behavior


---

## 17.3 Framework Before Foundation

Sai:

```
Spring Boot

↓

Java Basic
```

---

Đúng:

```
Backend Problems

↓

JVM

↓

Framework
```

---

## 17.4 Unverified Knowledge

Sai:

```
JVM always does X.
```

khi không có nguồn.


---

# 18. Artifact Completion Checklist

Một Artifact được coi là hoàn thành khi:

```
✓ Objective achieved

✓ Correct dependency

✓ Concept explained

✓ Internal mechanism covered

✓ Example provided

✓ Edge cases included

✓ Performance analyzed

✓ Best practice included

✓ Reference attached

✓ Validation passed
```

---

# 19. Generation Pipeline

Toàn bộ quá trình:

```
Curriculum Definition

↓

Chapter Outline

↓

Content Generation

↓

Example Generation

↓

Exercise Generation

↓

Validation

↓

Review

↓

Publish
```

---

# 20. References

- Java Language Specification
- Java Virtual Machine Specification
- Java SE Documentation
- Effective Java - Joshua Bloch
- Clean Code - Robert C. Martin


---

# 21. Revision History

| Version | Date | Author | Changes |
|----------|------|--------|---------|
|1.0.0|TBD|Project|Initial Draft|
## Collections Framework Specific Rules
Khi sinh c�c b�i thu?c Collections Framework, B?T BU?C ph?i b? sung:
- C�c c�ch kh?i t?o Collection trong code th?c t?.
- C�c h�m (Methods) quan tr?ng thu?ng d�ng.
- C�c luu � (Caveats/Best Practices) khi s? d?ng d? tr�nh l?i hi?u nang ho?c l?i runtime.
