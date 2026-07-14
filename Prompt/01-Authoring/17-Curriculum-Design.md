# Curriculum Design

Document ID: BPSBGS-CUR-002

Version: 1.0.0

Status: Draft

Depends On

- Curriculum-Generation-Overview.md
- Quality-and-Generation-Rules.md
- Knowledge-Architecture.md


---

# 1. Purpose

Curriculum Design định nghĩa cách xây dựng cấu trúc giáo trình Backend Problems từ mục tiêu học tập đến hệ thống Chapter hoàn chỉnh.

Document này quy định:

- cách phân chia kiến thức
- cách xây dựng roadmap
- cách xác định dependency
- cách xác định độ sâu
- cách tổ chức Module và Chapter
- cách đảm bảo quá trình học có logic


Mục tiêu:

Biến một tập hợp kiến thức Java rời rạc thành một chương trình học có hệ thống.

---

# 2. Curriculum Design Principles

Curriculum SHALL tuân thủ:

```
Foundation First

↓

Dependency Driven

↓

Progressive Complexity

↓

Concept Before Framework

↓

Theory + Practice

↓

Internal Understanding
```

---

# 3. Curriculum Hierarchy

Giáo trình được tổ chức theo cấu trúc:

```
Curriculum

↓

Module

↓

Chapter

↓

Section

↓

Concept

↓

Example

↓

Exercise
```

---

Ví dụ:

```
Backend Problems Curriculum

↓

Concurrency Module

↓

Thread Chapter

↓

Thread Lifecycle Section

↓

Thread State Concept

↓

Example

↓

Exercise
```

---

# 4. Learning Objective Definition

Mỗi Module phải xác định rõ:

```
Objective

+

Expected Knowledge

+

Expected Skill

+

Evaluation Criteria
```

---

Ví dụ:

Module:

```
Java Collections Framework
```

---

Objective:

```
Understand Java collection architecture
and select appropriate collection types.
```

---

Expected Knowledge:

```
Collection Interface

List

Set

Map

Iterator

Hashing Mechanism
```

---

Expected Skill:

```
Choose suitable collection

Analyze performance

Avoid common mistakes
```

---

Evaluation:

```
Explain collection behavior

Implement collection usage

Analyze trade-off
```

---

# 5. Knowledge Dependency Model

Curriculum được xây dựng dựa trên dependency graph.

Không sắp xếp theo:

- độ phổ biến
- độ dễ cảm nhận
- thứ tự ngẫu nhiên


---

Model:

```
Prerequisite

↓

Basic Concept

↓

Advanced Concept

↓

Production Application
```

---

Ví dụ:

Concurrency:

```
Java Basic

↓

OOP

↓

Memory Model

↓

Thread

↓

Synchronization

↓

Executor Framework

↓

Concurrent Design
```

---

# 6. Dependency Rules

## 6.1 No Missing Prerequisite

Không được sử dụng concept khi chưa có nền tảng.

Sai:

```
CompletableFuture
```

trước:

```
Thread

Executor

Future
```

---

Đúng:

```
Thread

↓

Runnable

↓

ExecutorService

↓

Future

↓

CompletableFuture
```

---

# 6.2 No Circular Dependency

Không tạo dependency vòng:

```
A requires B

B requires A
```

---

# 6.3 Fundamental Before Abstraction

Luôn học:

```
Low Level Concept

↓

High Level API
```

---

Ví dụ:

Đúng:

```
Thread

↓

Thread Pool

↓

Executor Framework

↓

CompletableFuture
```

---

# 7. Learning Path Design

Backend Problems Curriculum được chia thành các Phase:

```
Phase 1

Java Foundation


↓

Phase 2

Object Oriented Programming


↓

Phase 3

Java Runtime Understanding


↓

Phase 4

Core Libraries


↓

Phase 5

Advanced Java


↓

Phase 6

Production Knowledge
```

---

# 8. Backend Problems Learning Roadmap

## Phase 1 - Java Foundation

Mục tiêu:

Hiểu nền tảng ngôn ngữ.

Bao gồm:

```
Java Ecosystem

JDK

JRE

JVM

Compilation

Syntax

Variable

Data Type

Control Flow
```

---

## Phase 2 - Object Oriented Programming

Mục tiêu:

Hiểu mô hình lập trình hướng đối tượng.

Bao gồm:

```
Class

Object

Encapsulation

Inheritance

Polymorphism

Abstraction

Interface

Composition
```

---

## Phase 3 - Java Runtime Understanding

Mục tiêu:

Hiểu Java hoạt động bên trong.

Bao gồm:

```
JVM Architecture

Class Loading

Bytecode

Memory Area

Garbage Collection
```

---

## Phase 4 - Core Libraries

Mục tiêu:

Sử dụng thành thạo Java API.

Bao gồm:

```
String

Wrapper Class

Collections

Exception

Date Time

IO
```

---

## Phase 5 - Advanced Java

Mục tiêu:

Hiểu các tính năng nâng cao.

Bao gồm:

```
Generics

Lambda

Stream API

Reflection

Annotation

Module System
```

---

## Phase 6 - Production Knowledge

Mục tiêu:

Áp dụng Java trong hệ thống thực tế.

Bao gồm:

```
Concurrency

Performance

Memory Optimization

Debugging

JVM Tuning
```

---

# 9. Difficulty Model

Mỗi Chapter được phân loại:

```
Level 1

Foundation


Level 2

Practical Usage


Level 3

Internal Mechanism


Level 4

Advanced Analysis


Level 5

Production Engineering
```

---

# 10. Depth Selection Rule

Không phải mọi concept cần cùng độ sâu.

AI SHALL đánh giá:

```
Importance

+

Frequency

+

Complexity

+

Production Impact
```

---

Ví dụ:

## HashMap

Depth:

```
Level 5
```

Vì:

- sử dụng nhiều
- ảnh hưởng performance
- liên quan concurrency


---

## Scanner

Depth:

```
Level 1-2
```

Vì:

- API đơn giản
- ít dùng production

---

# 11. Chapter Design Standard

Mỗi Chapter phải có:

```
Purpose

↓

Prerequisite

↓

Concept

↓

Internal Mechanism

↓

Example

↓

Common Mistakes

↓

Edge Cases

↓

Performance

↓

Best Practices

↓

Interview Questions

↓

Exercises

↓

References
```

---

# 12. Module Example

Module:

```
Collections Framework
```

Structure:

```
Collections Framework

├── Overview

├── Collection Interface

├── List

│   ├── ArrayList

│   └── LinkedList


├── Set

│   ├── HashSet

│   └── TreeSet


├── Map

│   ├── HashMap

│   └── ConcurrentHashMap


└── Performance Analysis
```

---

# 13. Curriculum Completeness

Một Backend Problems Curriculum hoàn chỉnh phải bao phủ:

```
Language

+

OOP

+

Runtime

+

Memory

+

Core API

+

Collections

+

Exception

+

Functional Programming

+

IO/NIO

+

Concurrency

+

Performance

+

Modern Java
```

---

# 14. Curriculum Anti-Patterns

## 14.1 Random Topic Ordering

Sai:

```
Lambda

↓

JVM

↓

Class
```

---

## 14.2 Framework First

Sai:

```
Spring Boot

↓

Backend Problems
```

---

## 14.3 API Only Learning

Sai:

```
Learn Method

↓

Copy Usage
```

---

Đúng:

```
Understand Concept

↓

Understand Mechanism

↓

Apply

↓

Analyze Trade-off
```

---

# 15. Curriculum Validation Checklist

AI SHALL verify:

```
✓ Objective defined

✓ Dependency correct

✓ Learning path logical

✓ Difficulty assigned

✓ Chapter order reasonable

✓ No missing prerequisite

✓ Coverage complete
```

---

# 16. References

- Bloom's Taxonomy
- Software Engineering Curriculum Guidelines
- Java SE Documentation
- Effective Java - Joshua Bloch


---

# 17. Revision History

| Version | Date | Author | Changes |
|----------|------|--------|---------|
|1.0.0|TBD|Project|Initial Draft|