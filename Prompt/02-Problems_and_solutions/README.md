# Backend Problems and Solutions Curriculum

Document ID: BPS-CUR-README-001

Version: 1.0.0

Status: Draft

Depends On

- 18-Backend-Problems-Curriculum.md

---

# 1. Introduction

Backend Problems and Solutions Curriculum là bộ giáo trình chuyên sâu về các vấn đề thường gặp trong quá trình xây dựng và phát triển hệ thống backend phân tán, tập trung vào:

- Kiến trúc Microservices
- Spring Boot Ecosystem
- PostgreSQL
- Redis
- MongoDB
- Nginx
- Kafka
- RabbitMQ

Mục tiêu không chỉ là:

```
Learn How to Use a Tool
```

mà là:

```
Understand the Problem
↓
Analyze the Root Cause
↓
Design the Solution
↓
Implement Best Practices
↓
Build Production-Ready Applications
```

---

# 2. Learning Objective

Sau khi hoàn thành toàn bộ Curriculum, người học có khả năng:

## Problem Solving Skill

- Nhận biết các anti-patterns và code gây lỗi.
- Hiểu nguyên nhân sâu xa của các vấn đề phổ biến.
- Đưa ra được giải pháp tối ưu nhất.

## Architecture Understanding

- Thiết kế cơ sở dữ liệu tối ưu cho PostgreSQL và MongoDB.
- Áp dụng Caching với Redis để giảm tải database.
- Sử dụng Message Brokers (Kafka, RabbitMQ) để giao tiếp bất đồng bộ.
- Triển khai API Gateway và Load Balancing với Nginx.

## Engineering Skill

- Phân tích performance bottlenecks trong Spring Boot.
- Xử lý các vấn đề về concurrency, distributed transactions.
- Thiết kế code maintainable, scalable trong Microservices.

---

# 3. Learning Path

Curriculum được tổ chức theo:

```
Architecture & Design
↓
Database Issues (SQL & NoSQL)
↓
Advanced Java Core Issues
↓
Spring Boot Ecosystem Problems
↓
Caching Strategy (Redis)
↓
Message Brokers (Kafka, RabbitMQ)
↓
Gateway & Load Balancing (Nginx)
↓
Microservices Patterns
```

---

# 4. Curriculum Structure

```
Backend-Problems-Curriculum
│
├── README.md
│
├── 01-Architecture-and-Design
│
├── 02-Database-PostgreSQL
│
├── 03-Database-MongoDB
│
├── 04-Advanced-Java-Core
│
├── 05-Spring-Boot-Ecosystem
│
├── 06-Redis-Caching
│
├── 07-Kafka-Event-Streaming
│
├── 08-RabbitMQ-Messaging
│
├── 09-Nginx-Gateway
│
└── 10-Microservices-Patterns
```

---

# 5. Chapter Standard

Mỗi Chapter tuân thủ chuẩn trình bày khoa học:

```
Problem Context (Bối cảnh Vấn đề)
↓
Problematic Code (Code gây ra lỗi)
↓
Root Cause Analysis (Phân tích nguyên nhân)
↓
Proposed Solutions (Đề xuất các giải pháp)
↓
Solution Implementation (Code giải quyết vấn đề)
↓
Trade-offs (Đánh giá ưu nhược điểm)
↓
Best Practice (Khuyến nghị)
```

---

# 6. Knowledge Depth Model

## Level 1 - Basic Anti-patterns
Biết các sai lầm cơ bản.
Ví dụ: N+1 Query Problem.

## Level 2 - Advanced Bottlenecks
Hiểu các vấn đề hiệu suất nâng cao.
Ví dụ: Connection Pool Exhaustion.

## Level 3 - Architectural Issues
Phân tích thiết kế hệ thống.
Ví dụ: Distributed Transaction Failures (Saga/2PC).

---

# 7. Technology Scope

Curriculum tập trung:

```
Java 21
Spring Boot 3.x
PostgreSQL 16
Redis 7
MongoDB 7
Kafka 3.x
RabbitMQ 3.x
Nginx
```

---

# 8. Revision History

| Version | Date | Author | Changes |
|----------|------|--------|---------|
|1.0.0|TBD|Project|Initial Draft for Backend Problems & Solutions|