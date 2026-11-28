# VeriScholar Frontend Agent Rules (`apps/web`)

> Áp dụng cho mọi tác vụ trong `apps/web/`. Đọc kèm [`PRODUCT_NORTH_STAR.md`](../../docs/PRODUCT_NORTH_STAR.md) & [`HANDOFF.md`](../../docs/HANDOFF.md).

## Ràng buộc Bất biến Frontend
1. **Đồng bộ Vỏ UI 3 Trợ Lý AI (`/reading`, `/graph`, `/writing`):**
   * Dùng chung ngôn ngữ Header + nút `✕` đóng/thu gọn + [`ModelSelectorPopover`](src/components/shared/ModelSelectorPopover.tsx) + `ReasoningPopover` + `AcademicMarkdownRenderer` (KaTeX `$ ... $`, `$$ ... $$`). Riêng `/writing` và `/graph` bật/tắt AI panel từ nút trên Header Bar (không dùng FAB nổi ở góc dưới phải) để góc PDF preview và canvas không bị che khuất.
   * **Cấm tuyệt đối:** Quảng bá `gpt-4o`, `gpt-4o-mini` hay model ngoài 4 model Flagship GPT-6 (`gpt-6-luna` [Default], `gpt-6.1-terra`, `gpt-6.1-sol`, `gpt-6-astra`).
   * Bảo đảm `ModelSelectorPopover` không bị cắt mép viewport (`align="left"` hoặc `"right"` phù hợp theo vị trí panel).
   * Giữ bền vững trạng thái/lịch sử chat khi chuyển route hoặc thu gọn panel.
2. **Tối giản 80/20 & Zero Engineering Brag:** Không hiển thị thuật toán mã hóa (`AES-256`, `HMAC`), chuẩn (`ISO 32000-1`), cơ chế nội bộ (`Zero-Retention`, `UUID`), hay mã màu `#hex` trên UI (kiểm tra tự động bởi `test_no_engineering_brag_or_forbidden_copy_in_frontend`). Cấm văn mẫu mô tả kể lể dài dòng $\rightarrow$ Phải dùng keyword học thuật chuyên nghiệp súc tích (ví dụ thay "Truy vấn dữ liệu mở từ arXiv..." bằng "ArXiv & Semantic Scholar Index").
3. **Unbuffered SSE & Zustand Selectors:** Dùng `@microsoft/fetch-event-source` kèm `Authorization` & `X-Trace-ID`; luôn chọn từng field qua selector Zustand để tránh re-render thừa.
4. **100% English Academic Interface:** Cấm dùng tiếng Việt trên toàn bộ giao diện người dùng Frontend (Cấm "Bài báo", "Khám phá", "Thư viện", "Cuộc hội thoại" $\rightarrow$ Phải dùng "Papers", "Discovery", "Library", "Sessions", "Research Gaps").
5. **Chatbot Standby & Bỏ Dropdown Session Lồng Nhau:** Cấm nhét dropdown "Cuộc hội thoại" vào bên trong header chatbot `/graph` và `/writing` (toàn bộ session đã được quản lý tập trung ở Taskbar `Recents`). Mọi lần mở trang đều vào Standby Mode, chỉ tạo session chính thức khi user gửi tin nhắn đầu tiên (Zero DB Junk).
6. **Bảo Tồn Bản Thảo `/writing` & Overleaf Parity:** Cấm tự ý ghi đè code template mẫu lên draft khi người dùng tải lại trang; quản lý kho bài viết độc lập qua Projects Shelf với tự động lưu ngầm vào PostgreSQL.
7. **Quy Chuẩn Typography Sắc Nét:** **Cấm tuyệt đối** gán `font-mono` cho tiêu đề UI, nhãn điều hướng, dropdown (`CHAT HISTORY`), badges, tags, search inputs, error banners hay nút bấm (`AnthropicMono@400.woff2` chỉ có weight `400`, ghép `font-semibold` sẽ gây faux-bold vỡ nét). Phải dùng `font-sans` (`font-sans tabular-nums` cho bộ đếm/số trang/timestamp) và micro-type tokens `text-2xs` (`0.6875rem`) / `text-3xs` (`0.625rem`) trong `@theme` của `src/index.css`. Chỉ giữ `font-mono` cho LaTeX/CodeMirror editor (`WritingEditorPane.tsx`), Markdown `<code>`/`<pre>`, source Mermaid, BibTeX/DOI/arXiv, mã OTP, raw JSON/bbox `<pre>`, và compile logs.
