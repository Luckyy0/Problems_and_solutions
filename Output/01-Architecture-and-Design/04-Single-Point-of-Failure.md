# Chapter 04: Single Point of Failure (Điểm lỗi đơn lẻ)

## 1. Problem Context (Bối cảnh Vấn đề)
Trong thiết kế hệ thống phân tán và kiến trúc microservices, Single Point of Failure (SPOF - Điểm lỗi đơn lẻ) là một thành phần mà khi nó ngừng hoạt động, toàn bộ hệ thống sẽ sụp đổ. Vấn đề này thường xảy ra khi các nhà phát triển triển khai hệ thống mà thiếu sự dự phòng (redundancy) ở các tầng như Load Balancer, API Gateway, Database hoặc Cache. Khi lưu lượng truy cập tăng vọt (spike traffic) hoặc có sự cố phần cứng/mạng, thành phần duy nhất này quá tải hoặc sập nguồn, dẫn đến việc người dùng không thể truy cập dịch vụ (downtime).

## 2. Problematic Code/Config
Dưới đây là một cấu hình `docker-compose.yml` minh họa cho kiến trúc có chứa SPOF. Trong đó, hệ thống chỉ phụ thuộc vào một instance duy nhất của cơ sở dữ liệu PostgreSQL và một API Gateway duy nhất.

```yaml
version: '3.8'
services:
  api-gateway:
    image: nginx:latest
    ports:
      - "80:80"
    # Nginx đóng vai trò là API Gateway duy nhất - SPOF tại tầng mạng
  
  backend-service:
    image: my-backend:1.0
    environment:
      - SPRING_DATASOURCE_URL=jdbc:postgresql://postgres-db:5432/ecommerce
      - SPRING_REDIS_HOST=redis-cache
    # Chỉ có một instance duy nhất xử lý logic - SPOF tại tầng ứng dụng

  postgres-db:
    image: postgres:13
    environment:
      - POSTGRES_USER=admin
      - POSTGRES_PASSWORD=secret
    # Không có cơ chế Replication/High Availability - SPOF tại tầng dữ liệu
```

## 3. Root Cause Analysis
- **Thiếu sự dự phòng (Lack of Redundancy)**: Khi một instance duy nhất chịu trách nhiệm toàn bộ xử lý, bất kỳ sự cố nào từ OOM (Out of Memory), CPU spike, đến crash tiến trình đều khiến dịch vụ bị gián đoạn hoàn toàn.
- **Không có cơ chế failover tự động**: Khi `postgres-db` hoặc `api-gateway` sập, không có một bản sao chép (replica) nào sẵn sàng để tự động tiếp quản (take over) lưu lượng.
- **Sự cố mạng hoặc phần cứng**: Ở môi trường cloud hoặc on-premise, lỗi từ phần cứng vật lý (ổ cứng hỏng, mất điện) tại node chứa SPOF sẽ kéo theo thảm họa toàn hệ thống.

## 4. Proposed Solutions
Để loại bỏ SPOF, chúng ta cần triển khai nguyên tắc "Redundancy" (Dự phòng) và "High Availability" (Sẵn sàng cao) trên tất cả các tầng:
1. **Tầng Load Balancer / API Gateway**: Sử dụng nhiều Load Balancer theo cơ chế Active-Passive (ví dụ với Keepalived và Virtual IP) hoặc sử dụng các dịch vụ Managed Load Balancer của Cloud Provider (AWS ALB, NGINX Plus).
2. **Tầng Application**: Triển khai đa node (multi-node) sau Load Balancer, kết hợp với Auto-scaling dựa trên tải (CPU/Memory).
3. **Tầng Database/Cache**: Triển khai Database Replication (Master-Slave/Primary-Replica), sử dụng Redis Cluster hoặc Redis Sentinel để đảm bảo tính khả dụng của Cache.
4. **Cơ chế Fallback & Circuit Breaker**: Tại ứng dụng, áp dụng mẫu thiết kế Circuit Breaker (vd: Resilience4j) để tránh phản ứng dây chuyền (cascading failures).

## 5. Solution Implementation
Dưới đây là cấu hình hoàn chỉnh cho tầng Database sử dụng cơ chế Replication với **PostgreSQL (Primary-Replica)** và **Redis Sentinel** qua `docker-compose.yml`, kết hợp với tầng API có nhiều instance.

```yaml
version: '3.8'
services:
  haproxy:
    image: haproxy:2.4
    ports:
      - "80:80"
    volumes:
      - ./haproxy.cfg:/usr/local/etc/haproxy/haproxy.cfg:ro
    # HAProxy tự động phân tải giữa nhiều backend instances

  backend-service-1:
    image: my-backend:1.0
    environment: &backend-env
      - SPRING_DATASOURCE_URL=jdbc:postgresql://pg-primary:5432,pg-replica:5432/ecommerce?targetServerType=primary
      - SPRING_REDIS_SENTINEL_NODES=redis-sentinel:26379
      - SPRING_REDIS_SENTINEL_MASTER=mymaster
  
  backend-service-2:
    image: my-backend:1.0
    environment: *backend-env

  pg-primary:
    image: bitnami/postgresql-repmgr:13
    environment:
      - POSTGRESQL_POSTGRES_PASSWORD=adminpassword
      - REPMGR_PRIMARY_HOST=pg-primary
      - REPMGR_PARTNER_NODES=pg-primary,pg-replica
    
  pg-replica:
    image: bitnami/postgresql-repmgr:13
    environment:
      - POSTGRESQL_POSTGRES_PASSWORD=adminpassword
      - REPMGR_PRIMARY_HOST=pg-primary
      - REPMGR_PARTNER_NODES=pg-primary,pg-replica
    depends_on:
      - pg-primary

  redis-master:
    image: bitnami/redis:6.2
    environment:
      - REDIS_REPLICATION_MODE=master
  
  redis-sentinel:
    image: bitnami/redis-sentinel:6.2
    environment:
      - REDIS_MASTER_HOST=redis-master
      - REDIS_MASTER_SET=mymaster
```

## 6. Trade-offs (Ưu/Nhược điểm)

| Tiêu chí | Kiến trúc có SPOF | Kiến trúc High Availability (Loại bỏ SPOF) |
| --- | --- | --- |
| **Chi phí hạ tầng** | Rất thấp (chỉ cần 1 server/instance) | Rất cao (cần tài nguyên dự phòng x2 hoặc x3) |
| **Độ phức tạp vận hành** | Đơn giản, dễ theo dõi log và debug | Phức tạp, cần công cụ giám sát tập trung, tracing |
| **Thời gian Downtime** | Cao (chờ khôi phục thủ công) | Gần như bằng 0 (failover tự động xử lý) |
| **Tính nhất quán dữ liệu** | Dễ dàng (ACID trên 1 node) | Phức tạp (Eventual Consistency, Replication Lag) |

## 7. Best Practices (Thực hành chuẩn)
- **Thiết kế hạ tầng Multi-AZ**: Triển khai các cụm server trên nhiều Availability Zones khác nhau để chống lại các sự cố cấp độ Datacenter.
- **Chaos Engineering**: Thường xuyên giả lập các cuộc tấn công tắt đột ngột các server (sử dụng công cụ như Chaos Monkey) để kiểm chứng khả năng tự phục hồi của hệ thống.
- **Stateless Architecture**: Giữ cho tầng ứng dụng hoàn toàn không lưu trạng thái (stateless), chuyển mọi state xuống tầng Database hoặc Cache để các node dễ dàng mở rộng và thay thế khi chết.
- **Giám sát (Monitoring/Alerting)**: Triển khai Prometheus và Grafana để phát hiện các node không ổn định trước khi chúng sụp đổ hoàn toàn.
