# Backend Problems and Solutions Curriculum

Document ID: BPS-CUR-001

Version: 1.1.0

Status: Draft

Depends On

- Curriculum-Design.md
- Quality-and-Generation-Rules.md

---

# 1. Purpose

Backend Problems and Solutions Curriculum định nghĩa cấu trúc tổng thể của bộ giáo trình Backend được sinh ra bởi hệ thống.

Document này xác định:

- Phạm vi các vấn đề backend, thiết kế hệ thống, thiết kế CSDL, và vận hành.
- Thứ tự học
- Cấu trúc module và chapter
- Quy tắc sinh nội dung

Mục tiêu:

Xây dựng một giáo trình Backend Engineering từ thiết kế requirements đến vận hành production, giúp người học:

- Có tư duy thiết kế hệ thống và cơ sở dữ liệu dựa trên yêu cầu thực tế.
- Nhận biết và xử lý các vấn đề, anti-patterns phổ biến trong mọi layer của backend.

---

# 2. Chapter Generation Rules

Có 2 quy tắc sinh (Generation Rules) riêng biệt tùy thuộc vào loại Chapter.

## Rule A: Dành cho nhóm "Database Design by Requirements"

Các chapter trong nhóm "Database Design by Requirements" phải được sinh theo quy trình 12 bước:

1. **Phân tích yêu cầu nghiệp vụ**: Đưa ra bài toán thực tế.
2. **Xác định Entity và Relationship**: Liệt kê các thực thể và mối quan hệ.
3. **Thiết kế ERD**: Sơ đồ thực thể liên kết.
4. **Chuẩn hóa (1NF → 3NF/BCNF nếu cần)**: Áp dụng chuẩn hóa.
5. **Xác định khóa chính, khóa ngoại**: Quyết định loại khóa (UUID, BigInt, Composite).
6. **Thiết kế index**: Tối ưu hóa truy vấn.
7. **Thiết kế transaction**: Đảm bảo tính toàn vẹn dữ liệu.
8. **Thiết kế cache**: Chiến lược caching phù hợp.
9. **Thiết kế phân vùng hoặc sharding (nếu cần)**: Cho dữ liệu lớn.
10. **Các lỗi thiết kế thường gặp**: Những anti-pattern phổ biến.
11. **Các phương án thay thế và trade-off**: So sánh các hướng tiếp cận.
12. **Triển khai bằng PostgreSQL (DDL + dữ liệu mẫu)**: Code SQL thực tế.

## Rule B: Dành cho các nhóm "Problems & Solutions" còn lại

Các chapter xử lý sự cố và anti-pattern được sinh theo CẤU TRÚC BẮT BUỘC SAU (Scientific & Problem-Solving Approach):

1. **Problem Context**: Mô tả bối cảnh.
2. **Problematic Code / Config**: Code hoặc cấu hình gây ra vấn đề.
3. **Root Cause Analysis**: Phân tích nguyên nhân khoa học dưới hệ thống/framework.
4. **Proposed Solutions**: Đề xuất các giải pháp khả thi.
5. **Solution Implementation**: Code/Cấu hình giải quyết - cho từng giải pháp.
6. **Trade-offs**: Phân tích Ưu/Nhược điểm của các giải pháp.
7. **Best Practices**: Khuyến nghị thực hành chuẩn.

---

# 3. Module Overview

## Phần 1 - Architecture & Design

01-Monolith-to-Microservices-Migration-Issues.md
02-Service-Coupling-Problems.md
03-Data-Inconsistency-Across-Services.md
04-Single-Point-of-Failure.md
05-Choosing-Monolith-vs-Microservices.md
06-Bounded-Context-Identification.md
07-Domain-Driven-Design-Common-Mistakes.md
08-Improper-Service-Boundaries.md
09-Synchronous-vs-Asynchronous-Communication.md
10-Shared-Database-Anti-Pattern.md
11-Distributed-Transaction-Tradeoffs.md
12-API-Gateway-vs-BFF.md
13-CQRS-When-and-When-Not.md
14-Event-Sourcing-Tradeoffs.md
15-Designing-for-High-Availability.md
16-Scalability-Patterns.md
17-Multi-Tenant-Architecture.md
18-Idempotency-Design.md
19-Consistency-vs-Availability.md
20-Architecture-Decision-Records.md

---

## Phần 2 - Database Design by Requirements

*(Sinh theo Rule A: 12 bước)*

01-Design-Database-From-E-Commerce-Requirements.md
02-Design-Database-From-Banking-Requirements.md
03-Design-Database-From-Booking-System-Requirements.md
04-Design-Database-From-Chat-System-Requirements.md
05-Design-Database-From-CMS-Requirements.md
06-Design-Database-From-IoT-Requirements.md
07-Design-Database-From-SaaS-Multi-Tenant-Requirements.md
08-Design-Database-From-Inventory-Requirements.md
09-Design-Database-From-ERP-Requirements.md
10-Design-Database-From-HRM-Requirements.md

---

## Phần 3 - Database (PostgreSQL)

### Database Design
01-Designing-Database-From-Business-Requirements.md
02-One-to-One-vs-One-to-Many-vs-Many-to-Many.md
03-Choosing-Normalization-vs-Denormalization.md
04-Designing-Order-Management-Database.md
05-Designing-Authentication-Database.md
06-Designing-Inventory-Database.md
07-Designing-Payment-Database.md
08-Designing-Notification-Database.md
09-Designing-Audit-Log-Database.md
10-Designing-Multi-Tenant-Database.md
11-Designing-Versioned-Entities.md
12-Designing-Soft-Delete.md
13-Designing-History-Tables.md
14-Designing-Event-Tables.md
15-Designing-Outbox-Table.md
16-Designing-High-Write-Tables.md
17-Choosing-UUID-vs-BIGINT.md
18-Choosing-Natural-Key-vs-Surrogate-Key.md
19-Designing-Composite-Primary-Key.md
20-Designing-Partitioned-Tables.md
21-Designing-Sharding-Strategy.md

### Query Design
22-Choosing-JOIN-vs-Subquery.md
23-Choosing-Offset-vs-Keyset-Pagination.md
24-Designing-Efficient-Indexes.md
25-Covering-Indexes.md
26-Partial-Indexes.md
27-GIN-vs-GiST-Indexes.md
28-BRIN-Indexes.md
29-Execution-Plan-Analysis.md
30-Batch-Update-Strategies.md
31-Bulk-Insert-Optimization.md

### Transaction
32-Lost-Update-Problem.md
33-Phantom-Read.md
34-Dirty-Read.md
35-Repeatable-Read.md
36-Optimistic-vs-Pessimistic-Locking.md

### Existing Problems
37-N-Plus-1-Query-Problem.md
38-Connection-Pool-Exhaustion.md
39-Slow-Queries-and-Missing-Indexes.md
40-Deadlocks-in-Transactions.md
41-Large-Data-Pagination-Issues.md

---

## Phần 4 - MongoDB

01-Unbounded-Document-Growth.md
02-Poor-Sharding-Key-Selection.md
03-Memory-Exhaustion-Due-To-Missing-Indexes.md
04-Data-Duplication-Anomalies.md
05-Schema-Design-for-MongoDB.md
06-Embedding-vs-Referencing.md
07-Bucket-Pattern.md
08-Subset-Pattern.md
09-Attribute-Pattern.md
10-Outlier-Pattern.md
11-Time-Series-Collections.md
12-TTL-Collections.md
13-Designing-Sharding-Key.md
14-Aggregation-Pipeline-Optimization.md

---

## Phần 5 - Java Core

01-Memory-Leaks-in-Java.md
02-Thread-Deadlocks-and-Race-Conditions.md
03-Improper-Exception-Handling.md
04-OutOfMemoryError-Metaspace.md
05-High-CPU-Usage-Loop.md
06-Mutable-Key-in-HashMap.md
07-ConcurrentModificationException.md
08-Equals-and-HashCode-Pitfalls.md
09-Improper-ThreadPool-Configuration.md
10-CompletableFuture-Common-Mistakes.md
11-ForkJoinPool-Starvation.md
12-Volatile-Misuse.md
13-Synchronized-Bottlenecks.md
14-Reflection-Performance.md
15-Memory-Visibility-Problems.md
16-False-Sharing.md
17-GC-Pause-Diagnosis.md
18-ClassLoader-Leaks.md
19-ThreadLocal-Memory-Leak.md

---

## Phần 6 - Spring Boot Ecosystem

01-Circular-Dependencies.md
02-Improper-Transaction-Boundaries.md
03-Fat-Controllers-and-Services.md
04-Bean-Scope-Misuse.md
05-Slow-Application-Startup.md
06-LazyInitializationException.md
07-Open-Session-In-View.md
08-Improper-Bean-Lifecycle.md
09-Transactional-Self-Invocation.md
10-Proxy-Not-Working.md
11-Async-Transaction-Loss.md
12-Improper-Validation.md
13-Configuration-Properties-Misuse.md
14-Improper-Exception-Handling-Spring.md
15-Improper-RestController-Design.md
16-Blocking-Code-In-Reactive.md
17-Spring-Context-Memory-Leak.md

---

## Phần 7 - JPA & Hibernate

01-Entity-Design-Mistakes.md
02-Lazy-vs-Eager-Fetch.md
03-Cascade-Misuse.md
04-OrphanRemoval.md
05-Entity-Equals-HashCode.md
06-DTO-vs-Entity.md
07-Bidirectional-Relationship.md
08-Flush-Behavior.md
09-Persistence-Context.md
10-Dirty-Checking.md
11-Optimistic-Locking-JPA.md
12-Batch-Fetching.md
13-Second-Level-Cache.md
14-Specification-Performance.md
15-Native-Query-vs-JPQL.md

---

## Phần 8 - Redis Caching

01-Cache-Penetration.md
02-Cache-Breakdown-Stampede.md
03-Cache-Avalanche.md
04-Data-Inconsistency-Between-DB-and-Cache.md
05-Redis-Memory-OOM.md
06-Distributed-Lock.md
07-Cache-Aside.md
08-Write-Through.md
09-Write-Behind.md
10-Read-Through.md
11-Hot-Key-Problem.md
12-Big-Key-Problem.md
13-Cache-Warming.md
14-TTL-Design.md
15-Bloom-Filter.md

---

## Phần 9 - Kafka Event Streaming

01-Message-Loss-in-Kafka.md
02-Duplicate-Message-Processing.md
03-Consumer-Lag-and-Slow-Processing.md
04-Partition-Imbalance.md
05-Poison-Pill-Messages.md
06-Exactly-Once-Semantics.md
07-Outbox-Pattern.md
08-Ordering-Guarantee.md
09-Idempotent-Consumer.md
10-Consumer-Rebalance.md
11-Retry-Strategies.md
12-Dead-Letter-Topic.md
13-Schema-Evolution.md
14-Kafka-Transaction.md

---

## Phần 10 - RabbitMQ Messaging

01-Queue-Buildup-and-Memory-Alarms.md
02-Unroutable-Messages.md
03-Network-Partition-Split-Brain.md
04-Consumer-Prefetch-Bottlenecks.md
05-Publisher-Confirm.md
06-Consumer-Ack.md
07-Retry-Queue.md
08-Dead-Letter-Exchange.md
09-Delayed-Messages.md
10-Quorum-Queue.md

---

## Phần 11 - Spring Security

01-JWT-Token-Expiration.md
02-Refresh-Token.md
03-Token-Revocation.md
04-RBAC-vs-ABAC.md
05-OAuth2-Authorization-Code.md
06-OIDC.md
07-Keycloak-Integration.md
08-Session-vs-JWT.md
09-Password-Storage.md
10-CSRF.md
11-CORS.md
12-Security-Headers.md

---

## Phần 12 - REST API

01-REST-API-Versioning.md
02-Error-Response-Design.md
03-Pagination-Design.md
04-Idempotency.md
05-Rate-Limiting.md
06-Optimistic-Concurrency.md
07-Long-Running-Operations.md
08-Multipart-Upload.md

---

## Phần 13 - Nginx Gateway

01-502-Bad-Gateway-Errors.md
02-File-Descriptor-Exhaustion.md
03-Uneven-Load-Balancing.md
04-Rate-Limiting-Misconfigurations.md

---

## Phần 14 - Docker

01-Dockerfile-Best-Practice.md
02-Layer-Caching.md
03-Image-Size.md
04-Container-Memory-Limits.md
05-Health-Check-Docker.md
06-Graceful-Shutdown.md

---

## Phần 15 - Kubernetes

01-CrashLoopBackOff.md
02-OOMKilled.md
03-Readiness-vs-Liveness.md
04-ConfigMap-vs-Secret.md
05-Rolling-Update.md
06-Horizontal-Pod-Autoscaler.md

---

## Phần 16 - Observability

01-Distributed-Tracing.md
02-Structured-Logging.md
03-Correlation-ID.md
04-OpenTelemetry.md
05-Prometheus.md
06-Grafana.md
07-Health-Checks.md

---

## Phần 17 - Production

01-High-CPU.md
02-Memory-Leak-Production.md
03-GC-Pause.md
04-Connection-Pool-Exhausted.md
05-Redis-Timeout.md
06-Kafka-Lag.md
07-Disk-Full.md
08-Incident-Response.md
09-Runbook.md

---

# 4. Reference Policy

Nguồn tham khảo ưu tiên:

- Official Documentation (Spring, PostgreSQL, Redis, Kafka, MongoDB, K8s, Docker)
- High Scalability Articles
- Design Data-Intensive Applications (Martin Kleppmann)
- Microservices Patterns (Chris Richardson)
- Domain-Driven Design (Eric Evans)

---

# 5. Revision History

| Version | Date | Author | Changes |
|----------|------|--------|---------|
|1.1.0|TBD|Project|Expanded extensively with DB Design by Requirements, Security, K8s, Docker, JPA, and Observability.|
