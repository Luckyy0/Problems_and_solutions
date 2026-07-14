# Governance

Version: 1.0.0

Status: Draft

Depends On:

- README.md

---

# 1. Purpose

Tài liệu này định nghĩa các nguyên tắc quản trị (Governance) của Backend Problems Book Generation Specification (BPSBGS).

Mục tiêu của Governance là đảm bảo mọi tài liệu trong Specification được diễn giải theo cùng một cách, có cùng mức độ ưu tiên và tuân thủ cùng một bộ quy tắc.

Governance không định nghĩa nội dung Java.

Governance định nghĩa cách toàn bộ Specification phải được hiểu, áp dụng, mở rộng và bảo trì.

---

# 2. Scope

Governance áp dụng cho:

- Tất cả tài liệu Specification.
- Tất cả Prompt được sinh ra.
- Tất cả Chapter Blueprint.
- Tất cả Markdown được tạo.
- Tất cả phiên bản của BPSBGS.

Không có tài liệu nào được phép nằm ngoài phạm vi Governance.

---

# 3. Normative Language

BPSBGS sử dụng các từ khóa chuẩn hóa để thể hiện mức độ bắt buộc của từng yêu cầu.

## MUST

Yêu cầu bắt buộc tuyệt đối.

Không được phép vi phạm.

Nếu vi phạm thì tài liệu được xem là không tuân thủ Specification.

Ví dụ:

- Every chapter MUST contain a Metadata section.
- Every code sample MUST compile successfully.

---

## MUST NOT

Hành vi bị cấm.

Ví dụ:

- The model MUST NOT invent Java language features.
- The model MUST NOT contradict the Java Language Specification.

---

## SHALL

Một yêu cầu chính thức của Specification.

Trong BPSBGS, SHALL được xem tương đương MUST, nhưng thường dùng để mô tả hành vi của hệ thống thay vì hành động cụ thể.

Ví dụ:

- The Prompt Engine SHALL generate exactly one Markdown file per iteration.

---

## SHALL NOT

Một hành vi chính thức bị cấm.

---

## SHOULD

Khuyến nghị mạnh.

Có thể không thực hiện nếu có lý do hợp lệ và được giải thích rõ.

Ví dụ:

- Examples SHOULD use realistic enterprise scenarios.

---

## SHOULD NOT

Khuyến nghị tránh thực hiện.

Chỉ áp dụng khi có lý do đặc biệt.

---

## MAY

Tùy chọn.

Không ảnh hưởng đến tính hợp lệ của tài liệu.

Ví dụ:

- ASCII diagrams MAY be replaced by Mermaid diagrams when appropriate.

---

# 4. Rule Categories

Mọi quy tắc trong Specification phải thuộc đúng một trong các nhóm sau.

## Mandatory Rules

Quy tắc bắt buộc.

Không được bỏ qua.

---

## Recommended Rules

Quy tắc khuyến nghị.

Nên tuân thủ trong hầu hết các trường hợp.

---

## Optional Rules

Quy tắc tùy chọn.

Áp dụng khi phù hợp.

---

# 5. Priority of Documents

Khi có xung đột giữa các tài liệu, thứ tự ưu tiên như sau:

1. Governance
2. Global Rules
3. Chapter Template
4. Chapter Blueprint
5. Writing Standards
6. Technical Standards
7. Quality Rules
8. Chapter Content

Một tài liệu có mức ưu tiên thấp hơn không được phép ghi đè tài liệu có mức ưu tiên cao hơn.

---

# 6. Conflict Resolution

Nếu hai yêu cầu mâu thuẫn:

1. Áp dụng tài liệu có mức ưu tiên cao hơn.
2. Nếu cùng mức ưu tiên, áp dụng phiên bản mới hơn.
3. Nếu vẫn mâu thuẫn, phải tạo Issue và cập nhật Specification.

Không được tự ý lựa chọn theo cảm tính.

---

# 7. Version Compatibility

BPSBGS áp dụng Semantic Versioning.

- Major: Thay đổi không tương thích.
- Minor: Thêm tính năng hoặc mở rộng.
- Patch: Sửa lỗi, làm rõ tài liệu.

Mọi tài liệu phải ghi rõ phiên bản mà chúng tuân thủ.

---

# 8. Change Management

Mọi thay đổi đối với Specification phải:

- Có mục đích rõ ràng.
- Không phá vỡ các tài liệu hiện có nếu không cần thiết.
- Được cập nhật đồng bộ ở các tài liệu liên quan.
- Được phản ánh trong Version History.

---

# 9. Compliance

Một tài liệu được xem là "Compliant" nếu:

- Tuân thủ Governance.
- Tuân thủ Global Rules.
- Tuân thủ Template.
- Không vi phạm Mandatory Rules.

Nếu vi phạm bất kỳ Mandatory Rule nào thì tài liệu phải được xem là "Non-Compliant".

---

# 10. Exception Policy

Nếu một quy tắc không thể áp dụng:

- Phải ghi rõ lý do.
- Phải chỉ ra quy tắc nào bị ảnh hưởng.
- Không được âm thầm bỏ qua.

Ví dụ:

"Concurrency Analysis không áp dụng cho chương History of Java vì chương này không đề cập đến hành vi thực thi."

---

# 11. Design Philosophy

Mọi quyết định trong Specification phải tuân theo các nguyên tắc:

- Accuracy over Brevity
- Specification over Opinion
- Understanding over Memorization
- Consistency over Creativity
- Enterprise over Toy Examples
- Extensibility over Convenience

---

# 12. Governance Checklist

Trước khi phát hành một tài liệu, cần kiểm tra:

- Có tuân thủ các Requirement Keywords.
- Có sử dụng đúng thuật ngữ trong Glossary.
- Có ghi rõ Version.
- Có khai báo Dependencies.
- Có tuân thủ cấu trúc chuẩn.

Nếu bất kỳ mục nào không đạt, tài liệu chưa được phép phát hành.

---

# 13. Next Document

02-Vision.md