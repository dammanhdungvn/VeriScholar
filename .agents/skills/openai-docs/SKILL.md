---
name: openai-docs
description: "Tra cứu tài liệu chính thức của OpenAI (developers.openai.com, platform.openai.com) qua Docs MCP server để nắm vững API, Responses API, Chat Completions, parameters, model limits và prompt guidelines mà không bị ảo giác (hallucination)."
---

# OpenAI Docs Skill (Hỗ trợ tra cứu tài liệu OpenAI chính xác)

Kỹ năng này kết nối trực tiếp với OpenAI Docs MCP server (`https://developers.openai.com/mcp`) để tra cứu thông tin chính xác, cập nhật nhất về OpenAI API, mô hình (models), cấu hình tham số (parameters) và hướng dẫn kỹ thuật.

## Nguyên Tắc Vận Hành
1. **Luôn ưu tiên MCP Docs:** Khi làm việc với OpenAI API (Responses API, Chat Completions, function tools, reasoning effort), luôn truy xuất tài liệu qua Docs MCP server trước khi viết code để tránh hallucination về tham số hoặc cú pháp.
2. **Quy trình 2 bước chuẩn:**
   - Bước 1: Gọi `search_openai_docs` với truy vấn ngắn gọn (2-6 từ khóa cốt lõi).
   - Bước 2: Gọi `fetch_openai_doc` với URL trả về để lấy toàn bộ nội dung markdown và code sample chuẩn mực.
3. **Đối chiếu OpenAPI Spec:** Đối với các câu hỏi về schema, required fields hoặc HTTP endpoint, sử dụng `get_openapi_spec` hoặc `list_api_endpoints`.

## Công Cụ MCP Khả Dụng
- `search_openai_docs`: Tìm kiếm toàn diện trên các trang tài liệu chính thức.
- `fetch_openai_doc`: Tải tài liệu định dạng Markdown chính xác kèm code examples.
- `list_openai_docs`: Duyệt danh mục tài liệu khi chưa xác định từ khóa cụ thể.
- `list_api_endpoints`: Liệt kê tất cả REST API endpoints từ OpenAPI specification.
- `get_openapi_spec`: Lấy chi tiết OpenAPI schema và mẫu request/response cho từng endpoint.
