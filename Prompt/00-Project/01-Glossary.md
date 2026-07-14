# Glossary

Version: 1.0.0

Status: Draft

Depends On:

- README.md

---

# 1. Purpose

Tài liệu này định nghĩa các thuật ngữ được sử dụng xuyên suốt Backend Problems Book Generation Specification (BPSBGS).

Mục tiêu là đảm bảo mọi thuật ngữ đều có ý nghĩa thống nhất trong toàn bộ Specification.

Nếu một thuật ngữ được định nghĩa tại đây thì mọi tài liệu khác SHALL sử dụng đúng định nghĩa này.

---

# 2. General Terms

## Specification

Một tập hợp các quy tắc, yêu cầu và tiêu chuẩn dùng để mô tả cách hệ thống phải hoạt động.

Specification không phải là implementation.

---

## Requirement

Một yêu cầu bắt buộc mà hệ thống phải tuân thủ.

Các Requirement sử dụng từ khóa RFC 2119:

- MUST
- MUST NOT
- SHALL
- SHALL NOT
- SHOULD
- SHOULD NOT
- MAY

---

## Standard

Một tập hợp các quy tắc nhằm đảm bảo tính nhất quán.

Ví dụ:

- Markdown Standard
- Writing Standard
- Code Standard

---

## Rule

Một quy định cụ thể.

Rule có thể là:

- Mandatory Rule
- Recommended Rule
- Optional Rule

---

## Template

Một cấu trúc chuẩn dùng để tạo tài liệu.

Template chỉ định bố cục, không chỉ định nội dung.

---

## Blueprint

Một bản mô tả chi tiết cho một thực thể.

Ví dụ:

Chapter Blueprint định nghĩa:

- mục tiêu
- độ khó
- nội dung bắt buộc
- độ sâu
- metadata

Blueprint không chứa nội dung bài học.

---

## Artifact

Một sản phẩm được sinh ra trong quá trình xây dựng.

Ví dụ:

- MASTER-PROMPT.md
- 067-HashMap.md
- Java-Core.pdf

---

# 3. Book Terms

## Book

Toàn bộ giáo trình Backend Problems được sinh từ Specification.

---

## Part

Một nhóm các chương có cùng chủ đề.

Ví dụ:

- Java Foundation
- Collections
- JVM

---

## Chapter

Đơn vị học tập nhỏ nhất.

Một Chapter tương ứng đúng một file Markdown.

---

## Section

Một phần bên trong Chapter.

Ví dụ:

- Overview
- Core Theory
- Practice
- Enterprise
- Assessment

---

## Knowledge Graph

Mạng lưới thể hiện quan hệ giữa các chương.

Ví dụ:

Object

↓

equals()

↓

hashCode()

↓

HashMap

Knowledge Graph giúp AI hiểu phụ thuộc kiến thức thay vì chỉ đọc danh sách chương.

---

## Learning Objective

Mô tả người học cần đạt được điều gì sau khi hoàn thành chương.

Learning Objective phải đo lường được.

---

# 4. AI Terms

## Prompt Engine

Tập hợp các quy tắc điều khiển cách AI sinh nội dung.

Prompt Engine không chứa kiến thức Java.

Prompt Engine chỉ định cách viết.

---

## Master Prompt

Prompt cuối cùng được sinh từ Specification.

Master Prompt là đầu vào của Large Language Model.

---

## Generation

Quá trình AI tạo tài liệu.

---

## Hallucination

Thông tin không được xác nhận bởi nguồn chính thức nhưng được AI trình bày như sự thật.

Hallucination MUST được tránh.

---

# 5. Technical Terms

## Specification

Java Language Specification (JLS)

Đặc tả chính thức của ngôn ngữ Java.

---

## JVMS

Java Virtual Machine Specification.

Đặc tả JVM.

---

## OpenJDK

Triển khai mã nguồn mở phổ biến nhất của Java.

OpenJDK không đồng nghĩa với Java Specification.

---

## HotSpot

Một JVM implementation của OpenJDK.

---

## Vendor-specific JVM

Các JVM không thuộc OpenJDK.

Ví dụ:

- GraalVM
- Eclipse OpenJ9

---

# 6. Educational Terms

## Example

Đoạn mã hoặc tình huống minh họa cho một khái niệm.

---

## Exercise

Bài tập giúp người học thực hành.

---

## Lab

Một hoạt động thực hành có mục tiêu cụ thể.

---

## Challenge Project

Mini project yêu cầu người học kết hợp nhiều kiến thức trong chương.

---

## Case Study

Một ví dụ thực tế từ hệ thống Enterprise.

---

# 7. Requirement Keywords

Tài liệu sử dụng từ khóa theo RFC 2119.

## MUST

Bắt buộc.

Không được vi phạm.

---

## MUST NOT

Nghiêm cấm.

---

## SHALL

Yêu cầu chính thức.

---

## SHOULD

Khuyến nghị mạnh.

Chỉ được bỏ qua nếu có lý do hợp lý.

---

## MAY

Tùy chọn.

---

# 8. Naming Convention

Mọi tài liệu trong Specification SHALL sử dụng cùng cách đặt tên.

Ví dụ:

Chapter

Part

Section

Blueprint

Artifact

Knowledge Graph

Không được sử dụng nhiều tên khác nhau cho cùng một khái niệm.

---

# 9. Next Document

02-Vision.md