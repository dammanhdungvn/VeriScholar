# VeriScholar Frontend Agent Rules (`apps/web`)

> Áp dụng cho mọi tác vụ trong `apps/web/`. Đọc kèm [`PRODUCT_NORTH_STAR.md`](../../docs/PRODUCT_NORTH_STAR.md) & [`HANDOFF.md`](../../docs/HANDOFF.md).

## Ràng buộc Bất biến Frontend
1. **Đồng bộ Vỏ UI 3 Trợ Lý AI (`/reading`, `/graph`, `/writing`):**
   * Dùng chung ngôn ngữ Header + nút `✕` đóng/thu gọn thành bong bóng nổi (FAB) + [`ModelSelectorPopover`](src/components/shared/ModelSelectorPopover.tsx) + `ReasoningPopover` + `AcademicMarkdownRenderer` (KaTeX `$ ... $`, `$$ ... $$`).
   * **Cấm tuyệt đối:** Quảng bá `gpt-4o`, `gpt-4o-mini` hay model ngoài 4 model Flagship GPT-6 (`gpt-6-luna` [Default], `gpt-6.1-terra`, `gpt-6.1-sol`, `gpt-6-astra`).
   * Bảo đảm `ModelSelectorPopover` không bị cắt mép viewport (`align="left"` hoặc `"right"` phù hợp theo vị trí panel).
   * Giữ bền vững trạng thái/lịch sử chat khi chuyển route hoặc thu gọn panel.
2. **Tối giản 80/20 & Zero Engineering Brag:** Không hiển thị thuật toán mã hóa (`AES-256`, `HMAC`), chuẩn (`ISO 32000-1`), cơ chế nội bộ (`Zero-Retention`, `UUID`), hay mã màu `#hex` trên UI (kiểm tra tự động bởi `test_no_engineering_brag_or_forbidden_copy_in_frontend`).
3. **Unbuffered SSE & Zustand Selectors:** Dùng `@microsoft/fetch-event-source` kèm `Authorization` & `X-Trace-ID`; luôn chọn từng field qua selector Zustand để tránh re-render thừa.
