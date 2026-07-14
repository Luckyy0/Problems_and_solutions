# Architecture

Document ID: BPSBGS-PRJ-005

Version: 1.0.0

Status: Draft

Depends On

- README.md
- Governance.md
- Glossary.md
- Vision.md
- Goals.md
- Scope.md

---

# 1. Purpose

Tài liệu này mô tả kiến trúc tổng thể (Architecture) của Backend Problems Book Generation Specification (BPSBGS).

Architecture xác định:

- Các thành phần của hệ thống.
- Trách nhiệm của từng thành phần.
- Luồng dữ liệu.
- Quan hệ phụ thuộc.
- Quy tắc giao tiếp giữa các thành phần.

Architecture không mô tả chi tiết implementation.

Các implementation cụ thể sẽ được mô tả trong các tài liệu tương ứng.

---

# 2. Architectural Goals

Kiến trúc của BPSBGS phải đáp ứng các mục tiêu sau:

- Modular
- Layered
- Extensible
- Maintainable
- Testable
- Traceable
- Reusable
- Technology Independent

---

# 3. Architectural Principles

Toàn bộ kiến trúc phải tuân thủ các nguyên tắc sau.

## Separation of Concerns

Mỗi module chỉ chịu trách nhiệm cho một nhóm chức năng.

Ví dụ:

Book Specification

↓

Chỉ mô tả nội dung sách.

Không mô tả Prompt.

---

## Single Source of Truth

Một thông tin chỉ được định nghĩa tại một nơi.

Ví dụ:

Danh sách chương

↓

Book Specification

Prompt Engine chỉ tham chiếu.

---

## Layered Architecture

Các tầng chỉ được phụ thuộc theo chiều từ trên xuống.

Không được phụ thuộc ngược.

---

## Loose Coupling

Các module giao tiếp thông qua contract.

Không phụ thuộc implementation.

---

## High Cohesion

Các thành phần cùng module phải có mục đích liên quan chặt chẽ.

---

# 4. System Context (C4 Level 1)

```

Author

↓

BPSBGS Specification

↓

MASTER PROMPT

↓

Large Language Model

↓

Generated Markdown

↓

Backend Problems Book

↓

Reader

```

Vai trò của BPSBGS là cầu nối giữa người thiết kế giáo trình và AI.

---

# 5. Container Architecture (C4 Level 2)

```

+------------------------------------------------+

| BPSBGS |

| |

| +--------------------+ |

| Governance | |

| +--------------------+ |

| |

| +--------------------+ |

| Knowledge Model | |

| +--------------------+ |

| |

| +--------------------+ |

| Book Specification | |

| +--------------------+ |

| |

| +--------------------+ |

| Prompt Engine | |

| +--------------------+ |

| |

| +--------------------+ |

| Quality Engine | |

| +--------------------+ |

| |

| +--------------------+ |

| Output Specification | |

| +--------------------+ |

+------------------------------------------------+

↓

MASTER-PROMPT.md

↓

Large Language Model

↓

Markdown Chapters

```

---

# 6. Core Components

## 6.1 Governance

Chịu trách nhiệm:

- Global Rules
- Versioning
- Compliance
- Requirement Priority

---

## 6.2 Knowledge Model

Định nghĩa:

- Taxonomy
- Learning Graph
- Dependency Graph
- Difficulty Model
- Learning Objectives

Knowledge Model không chứa Prompt.

---

## 6.3 Book Specification

Định nghĩa:

- Danh sách chương
- Metadata
- Blueprint
- Chapter Categories

---

## 6.4 Prompt Engine

Định nghĩa cách AI sinh nội dung.

Bao gồm:

- AI Role
- Prompt Rules
- Generation Lifecycle
- Writing Standards

---

## 6.5 Quality Engine

Kiểm tra:

- Template
- References
- Structure
- Completeness
- Consistency

---

## 6.6 Output Specification

Định nghĩa:

- Markdown Format
- Naming Convention
- Folder Structure
- File Lifecycle

---

# 7. Component Architecture (C4 Level 3)

## Prompt Engine

```

Prompt Engine

│

├── Role Manager

├── Rule Engine

├── Template Engine

├── Markdown Generator

├── Validation Adapter

└── Output Controller

```

### Role Manager

Quản lý vai trò của AI.

---

### Rule Engine

Quản lý toàn bộ Requirement.

---

### Template Engine

Sinh Chapter Template.

---

### Validation Adapter

Kiểm tra Prompt trước khi sinh.

---

### Output Controller

Điều khiển quá trình sinh từng chương.

---

# 8. Knowledge Flow

```

Book Specification

↓

Knowledge Model

↓

Prompt Engine

↓

MASTER PROMPT

↓

LLM

↓

Markdown

↓

Review

↓

Publish

```

---

# 9. Dependency Graph

```

Governance

↓

Knowledge Model

↓

Book Specification

↓

Prompt Engine

↓

Quality Engine

↓

Output

```

Không được phép phụ thuộc ngược.

---

# 10. Data Model

```

Book

├── Parts

│ ├── Chapters

│ │ ├── Metadata

│ │ ├── Learning Objectives

│ │ ├── Sections

│ │ ├── References

│ │ ├── Exercises

│ │ ├── Labs

│ │ └── Knowledge Graph

```

---

# 11. Generation Pipeline

```

Specification

↓

Validation

↓

Prompt Generation

↓

AI Generation

↓

Quality Check

↓

Markdown Review

↓

Publish

```

---

# 12. Extension Points

Kiến trúc hỗ trợ mở rộng ở các điểm sau.

## Knowledge Model

Có thể thêm:

- Spring
- Kafka
- Redis
- Kubernetes

---

## Prompt Engine

Có thể thay đổi:

- AI Role
- Prompt Strategy

---

## Book Specification

Có thể thay:

Backend Problems

↓

Spring Framework

↓

Kafka

↓

System Design

---

## Output

Có thể mở rộng:

- PDF
- HTML
- EPUB
- DOCX

---

# 13. Architectural Constraints

- Không module nào được ghi đè Governance.
- Prompt Engine không được sửa Book Specification.
- Knowledge Model không được chứa Prompt.
- Output không được thay đổi Metadata.

---

# 14. Quality Attributes

| Attribute | Target |
|------------|--------|
| Modularity | High |
| Maintainability | High |
| Scalability | High |
| Extensibility | High |
| Traceability | High |
| Reusability | High |
| Testability | High |

---

# 15. Architectural Decision Records (ADR)

Các quyết định kiến trúc quan trọng sẽ được lưu dưới dạng ADR.

Ví dụ:

ADR-001

Tách Prompt Engine khỏi Book Specification.

---

ADR-002

Áp dụng Knowledge Graph thay vì danh sách tuyến tính.

---

ADR-003

Sử dụng Chapter Blueprint để mô tả metadata.

---

ADR-004

Sinh từng chương thay vì sinh toàn bộ sách.

---

# 16. Traceability

| Requirement | Module |
|-------------|--------|
| Generation | Prompt Engine |
| Knowledge | Knowledge Model |
| Structure | Book Specification |
| Validation | Quality Engine |
| Output | Output Specification |

---

# 17. Future Architecture

Kiến trúc được thiết kế để hỗ trợ:

- Multi-language Generation
- Multi-Book Generation
- AI Model Independent
- Version-aware Prompt Generation
- Automated Quality Validation
- Knowledge Graph Visualization

---

# 18. References

- ISO/IEC/IEEE 42010 – Architecture Description
- ISO/IEC/IEEE 29148 – Requirements Engineering
- C4 Model
- Domain-Driven Design
- Clean Architecture
- RFC 2119

---

# 19. Revision History

| Version | Date | Author | Changes |
|----------|------|--------|---------|
| 1.0.0 | TBD | Project | Initial Draft |

---

# 20. Next Document

06-Roadmap.md