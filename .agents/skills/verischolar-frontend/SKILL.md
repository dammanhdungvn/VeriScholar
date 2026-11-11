---
name: verischolar-frontend
description: Quy chuẩn phát triển giao diện nghiên cứu khoa học VeriScholar trên React 19, Tailwind CSS, Zustand, PDF Canvas Viewer và SSE.
---

# VeriScholar Frontend Development Guidelines

Tài liệu này là cẩm nang bắt buộc khi phát triển giao diện người dùng web (`apps/web`).

---

## 1. Kiến Trúc & Quản Lý Trạng Thái (Zustand Stores)
* Sử dụng Zustand stores phân theo miền nghiệp vụ trong `src/features/<feature>/stores/`:
  * `useAuthStore`: Token xác thực, thông tin học giả hiện tại, quyền hạn.
  * `useSessionStore`: Phiên đọc sâu, danh sách tin nhắn turn-by-turn, streaming state.
  * `useDraftStore`: Bản thảo LaTeX, lịch sử undo/redo, trạng thái biên dịch E2B.
* **Nguyên tắc Re-render:** Luôn dùng selector cụ thể khi lấy state từ store để tránh re-render toàn component:
  ```typescript
  // ĐÚNG:
  const activeDocId = useSessionStore((state) => state.activeDocumentId);
  // TRÁNH:
  const { activeDocumentId } = useSessionStore();
  ```

---

## 2. Trình Xem PDF Canvas & Lớp Bounding Box (PdfCanvasViewer)
* **Tọa độ chuẩn hóa:** Bounding Box trả về từ backend là mảng 4 phần tử `[x0, y0, x1, y1]` theo tỷ lệ phần trăm (0.0 đến 1.0) so với kích thước gốc của trang PDF.
* **Quy đổi tọa độ:** Lớp phủ canvas highlight phải nhân tọa độ phần trăm với chiều rộng/chiều cao render thực tế của viewport:
  ```typescript
  const screenX = bbox[0] * viewportWidth;
  const screenY = bbox[1] * viewportHeight;
  const screenW = (bbox[2] - bbox[0]) * viewportWidth;
  const screenH = (bbox[3] - bbox[1]) * viewportHeight;
  ```
* **Màu sắc highlight chuẩn:**
  * Bbox đoạn trích dẫn (Citation): Vàng bán trong suốt (`rgba(251, 191, 36, 0.3)` kèm viền `rgba(245, 158, 11, 0.8)`).
  * Bbox hình vẽ/bảng biểu (Figure/Table): Xanh lam bán trong suốt (`rgba(59, 130, 246, 0.3)`).

---

## 3. Luồng Stream SSE Không Bộ Đệm (Unbuffered SSE)
* Bắt buộc dùng `@microsoft/fetch-event-source` thay cho `EventSource` nguyên bản để hỗ trợ gửi HTTP header tùy chỉnh (`Authorization: Bearer <token>` và `X-Trace-ID: <trace_id>`):
  ```typescript
  import { fetchEventSource } from '@microsoft/fetch-event-source';

  await fetchEventSource(`/api/v1/sessions/${sessionId}/stream`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      'Authorization': `Bearer ${token}`,
      'X-Trace-ID': traceId,
    },
    body: JSON.stringify({ query: userMessage }),
    onmessage(ev) {
      const data = JSON.parse(ev.data);
      if (data.type === 'delta') {
        appendToken(data.text);
      }
    },
    onerror(err) {
      console.error('SSE Error:', err);
    }
  });
  ```

---

## 4. Hiển Thị Công Thức Toán Học (KaTeX)
* Mọi công thức inline đặt trong `$ ... $`, công thức khối (display math) đặt trong `$$ ... $$`.
* Sử dụng `AcademicMarkdownRenderer` tích hợp `rehype-katex` và `remark-math`.

---

## 5. Quy Chuẩn Ngôn Từ & Bố Cục Tối Giản 80/20 (Product-Grade Radical Minimalism)
* **Tuyệt đối cấm "khoe công nghệ kỹ thuật" & văn mẫu:** Người dùng không quan tâm đến tên chuẩn kỹ thuật (ISO 32000-1, RFC), thuật toán mã hóa (AES-256-GCM, HMAC), mã màu kỹ thuật (`#hex`), hay cơ chế nội bộ (RAM Zero-Retention, Token TTL, UUID, Trace ID). Bảo mật và trích dẫn chuẩn xác là điều đương nhiên sản phẩm phải đảm bảo.
* **Nguyên tắc 80/20 - Ít chữ nhất có thể:**
  * Tiêu đề trang gãy gọn (Ví dụ: `Cài đặt`, không slogan hay subtitle).
  * Loại bỏ hoàn toàn danh xưng thừa ("Nhà nghiên cứu Khoa học", "Nhà Nghiên Cứu", v.v.) và các huy hiệu chức danh cạnh tên.
  * Huy hiệu cồng kềnh $\rightarrow$ Icon tích xanh nhỏ gọn (`CheckCircle2`) nằm ngay bên cạnh họ và tên người dùng.
  * Tùy chọn giao diện $\rightarrow$ 3 nút sạch (`Sáng`, `Tối`, `Tự động`) với duy nhất 1 icon Lucide (không lặp emoji như `☀️` kèm `<Sun />`), tuyệt đối không show mã màu (`#181715`) hay câu thuyết minh dài dòng.
  * Icon thay thế chữ một cách tinh tế: Khi icon đủ nghĩa (có tooltip/accessible label), ưu tiên icon để giữ không gian tĩnh lặng, không lạm dụng làm thô giao diện.
* **Bảng chuyển đổi chuẩn mực:**
  * ❌ `Học giả đã xác thực (ISO 32000-1 / DOI Ready)` / `<span ...>Đã xác thực</span>` / `Nhà nghiên cứu Khoa học` $\rightarrow$ ✅ `<CheckCircle2 className="w-4 h-4 text-emerald-500 shrink-0" />` cạnh tên.
  * ❌ `Két sắt Khóa AI Cá nhân (BYOK AES-256-GCM Vault)` $\rightarrow$ ✅ `Khóa API cá nhân`.
  * ❌ `Chế độ Hiển thị & Bảng màu Học thuật` / `Obsidian đen ấm (#181715)` / 2 icon trùng (`<Sun />` + `☀️`) $\rightarrow$ ✅ `Tùy chọn giao diện` / 3 nút `<Sun /> Sáng`, `<Moon /> Tối`, `<Monitor /> Tự động`.
  * ❌ `Quy trình Zero-Retention Cascade Purge` $\rightarrow$ ✅ `Xóa tài liệu và dữ liệu liên quan`.
  * ❌ `Phiên làm việc hiện tại (Active Session) • Thời hạn 30 ngày` / `• Đang hoạt động` $\rightarrow$ ✅ `Thiết bị này`.

---

## 6. Xử Lý Sự Kiện SSE Đồng Bộ OCC & Thư Viện Tài Liệu
* **Đồng bộ OCC khi nhận SSE `done` event:**
  * Payload của sự kiện `done` chứa `version` mới nhất và `previous_snapshot`.
  * Store `useDraftStore` lập tức cập nhật `version` vào state hiện tại nhằm tránh xung đột phiên bản (OCC Conflict HTTP 409) cho các thao tác gõ hoặc chat tiếp theo.
  * Đồng thời kích hoạt quy trình làm mới bản xem trước PDF (`triggerCompile`) tự động.
* **Tài liệu thư viện & Thư mục:**
  * Schema `DocumentListItem` cung cấp trường `folder_id`, `is_starred`, và `starred_at`.
  * Giao diện cập nhật phản hồi lạc quan (Optimistic UI) khi người dùng đánh dấu sao hoặc chuyển thư mục, trong khi backend tự động kích hoạt bóc tách tri thức đồ thị (Graph Extraction) ở chế độ nền.

---

## 7. Tuyến Đường Ngữ Nghĩa & Trải Nghiệm Tìm Kiếm Tập Trung
* **Tuyến đường Định danh Ngữ nghĩa (Dedicated Semantic Routes):**
  * `/reading/:sessionId`: Đường dẫn trực tiếp cho phiên đọc sâu tài liệu khoa học, kích hoạt theo dõi `loadedSessionIdRef` tại `DashboardContainer` để tải phiên mượt mà không gây vòng lặp render.
  * `/search`: Không gian tìm kiếm bài báo tập trung (`DiscoveryPage`), hỗ trợ đồng bộ từ khóa với URLSearchParams `?q=...` và bộ lọc bình duyệt `is_peer_reviewed_only`.
* **Hiển thị Kết Quả Tìm Kiếm (`ScholarlyResultCard`):**
  * Làm nổi bật nhãn `Bình duyệt (Peer-Reviewed)` cho các bài báo xuất bản từ tạp chí/hội nghị uy tín.
  * Phân biệt rõ liên kết `PDF Mở (Open Access)` so với `Chỉ có Tóm tắt (Abstract Only)`, cho phép học giả đọc nhanh hoặc nhập trực tiếp bài báo vào kho thư viện cá nhân.

---

## 8. Popover Chọn 4 Mô Hình Chính Thức, Vỏ UI Thống Nhất & Khối Lập Luận
* **Menu Chọn Mô Hình Chính Thức (`ModelSelectorPopover`):**
  * Chỉ hiển thị **đúng 4 mô hình Flagship GPT-6**: `gpt-6-luna` **(Mặc định toàn hệ thống)**, `gpt-6.1-terra`, `gpt-6.1-sol`, `gpt-6-astra`. **Tuyệt đối cấm** thêm lại `gpt-4o`, `gpt-4o-mini`, `Claude` hay danh sách phụ cũ lên giao diện.
  * Tích hợp popover cấu hình mức độ suy luận `ReasoningPopover` (`none`/`off`, `low`, `medium`, `high`, `xhigh`, `max`) và kiểm soát hướng căn lề (`align="left" | "right"`) để không bị cắt mép viewport ở thanh sidebar hẹp (`/writing`, `/graph`).
* **Đồng Bộ Vỏ Giao Diện 3 Trợ Lý (`/reading`, `/graph`, `/writing`):**
  * Ba khung trợ lý dùng chung Header nhất quán, nút `✕` thu gọn thành bong bóng nổi (FAB), `ModelSelectorPopover`, `ReasoningPopover`, và `AcademicMarkdownRenderer` (KaTeX) nhưng gọi đúng API & trạng thái chuyên biệt từng workspace và giữ bền vững lịch sử chat.
* **Khối Lập Luận Socratic (`SocraticThinkingBlock`):**
  * Tiếp nhận dòng sự kiện SSE `thought` hoặc `reasoning` và kết xuất giao diện suy luận dạng gập mở (ví dụ: `GPT-6 Luna • medium`), hỗ trợ học giả theo dõi trực quan từng mắt xích phân tích trước khi nhận câu trả lời cuối cùng.

---

## 9. Không Gian Đồ Thị Tri Thức Thuần Khiết (Knowledge Graph Workspace)
* **Kiến trúc giao diện `/graph`:** Không gian làm việc thuần đồ thị tri thức (`Knowledge Graph Workspace`), tích hợp Cytoscape.js canvas trực quan, bộ lọc danh mục (`Papers`, `Concepts`, `Methods`) và thanh tìm kiếm thực thể.
* **Động cơ 3 Giây Trích Xuất Delta Kỹ Thuật (`PaperDeltaDrawer`):**
  * Khi học giả nhấp chọn một node bài báo trên canvas, drawer tự động mở hiển thị 3 thẻ nhận thức cốt lõi: Nền tảng kế thừa (*Inherited Foundation*), Đột phá kỹ thuật (*Breakthrough Delta*), và Điểm nghẽn chưa giải quyết (*Unsolved Bottleneck*) cùng 1-hop lineage; không tự động redirect sang `/reading`.
* **Trực quan hóa Chiếu đèn Ego-Graph (Spotlight Canvas):**
  * Hỗ trợ hiệu ứng ánh sáng trực quan (Blue = Ancestor/Outbound, Teal = Descendant/Inbound, làm mờ 85% các node ngoại vi).
* **Trợ Lý Đồ Thị Socratic (`AI Graph Assistant`):**
  * Khung chat Socratic phân tích mối quan hệ nhân quả và kiến trúc xuyên bài, đồng bộ luồng camera spotlight trên canvas thông qua tool `spotlight_canvas_subgraph`.
* **Loại bỏ Hoàn toàn Thành phần Cũ:** Graph Wiki, Cluster Synthesis Dossier và Bibliometrics modal đã bị thanh lọc triệt để khỏi giao diện.


