# Thiết Kế Kiến Trúc UI/UX: Không Gian Học Thuật Thoáng Đãng, Trực Quan & Bản Địa Hóa 100% Tiếng Việt (Airy & Intuitive Editorial Research Workspace)

- **Trạng thái**: Bản thảo thiết kế chờ phê duyệt (Draft for Approval)
- **Ngày lập**: 2026-11-11
- **Phạm vi**: Toàn bộ hệ thống giao diện người dùng (Frontend Web) của VeriScholar: Cụm nghiên cứu (Cluster), Bách khoa toàn thư tri thức (Wiki), Ngăn kéo chi tiết bài báo (Paper Delta Drawer), Bản đồ tri thức (Graph Canvas), và Hệ thống ngôn ngữ / Design System.

---

## 1. Bối cảnh & Mục tiêu (Intent & The Why)

### 1.1. Nỗi đau của Người dùng Hiện tại
Qua đánh giá thực tế và phản hồi của người dùng:
1. **Cảm giác chật chội, tù túng (Visual Claustrophobia)**:
   - Các màn hình Wiki và Cluster bị chia cắt bởi quá nhiều khung hộp (border-heavy), thẻ bài dính sát nhau, mật độ chữ quá dày, cỡ chữ quá nhỏ (`text-[10px]`, `text-[11px]`), thiếu khoảng thở thị giác (negative space).
   - Phần phân tích Cụm (Cluster Dossier) khi mở từ Graph bị ép vào nửa màn hình (drawer), bóp nghẹt cả đồ thị lẫn bảng ma trận so sánh.
2. **Quá tải nhận thức & Lộ thuật ngữ nội bộ (Developer Jargon Leakage)**:
   - Giao diện đang hiển thị trực tiếp các từ ngữ lập trình nội bộ như `Bento Grid`, `Elicit Pattern`, `1-Hop Ego Graph`, `Epistemic Lineage`, `Technical Delta`. Người dùng thông thường hoặc nghiên cứu sinh mới không hiểu những khái niệm này, tạo rào cản nhận thức lớn và làm sản phẩm trở nên xa lạ, khó dùng.
3. **Chưa bản địa hóa 100% tiếng Việt**:
   - Rất nhiều nhãn, nút bấm, và đề mục vẫn hiển thị tiếng Anh xen lẫn tiếng Việt (`Inherited Foundation`, `Breakthrough Delta`, `Unsolved Vulnerability`, `Open in Reader`, `Expand 1-Hop Graph`, `Untitled Academic Paper`), làm mất đi tính đồng bộ và chuyên nghiệp của một sản phẩm học thuật chuẩn mực.

### 1.2. Kim chỉ nam Thiết kế (Design North Star)
> **"Thoáng mắt, trực quan và ai nhìn vào cũng hiểu ngay giá trị trong 5 giây đầu tiên mà không cần tài liệu hướng dẫn."**

Lấy cảm hứng từ 4 sản phẩm hàng đầu thế giới:
- **Elicit.com**: Ma trận đối sánh phương pháp (Synthesis Table) dạng bảng phẳng, thoáng rộng, click xem trích dẫn đối soát mượt mà.
- **Consensus.app**: Khối đúc kết 5 giây (Executive Snapshot) và ngôn ngữ bình dân, trong sáng, loại bỏ 100% jargon kỹ thuật.
- **Connected Papers**: Đồ thị không gian mở toàn màn hình, thanh bên trượt tinh tế.
- **Obsidian Publish / Notion**: Trải nghiệm đọc xuất bản (Editorial Reading) với cột đơn căn giữa (`max-w-4xl`), khoảng đệm thoải mái, font serif học thuật sang trọng.

---

## 2. Mục Tiêu, Phi Mục Tiêu & Chống Mục Tiêu (Goals, Non-Goals, Anti-Goals)

### 2.1. Mục tiêu (Goals)
1. **Trải nghiệm Toàn màn hình & Tách Tab Độc lập (Ý 1 của Người dùng)**:
   - Ngừng sử dụng ngăn kéo trượt nửa màn hình `SynthesisDossierPane` trên `/graph` vốn gây chật chội và bóp nghẹt đồ thị.
   - Mọi hành động mở Cluster Dossier từ `/graph` (nút `[Hồ sơ Cụm học thuật]` trên thanh công cụ, nút `[Mở Hồ sơ Cụm Tri thức ↗]` trong ngăn kéo bài báo, hoặc banner cụm trên đồ thị) đều mở trực tiếp sang một Tab trình duyệt mới (`window.open(..., '_blank')`) với URL độc lập `/graph/clusters/:clusterId`.
   - Trang `/graph/clusters/:clusterId` là một Workspace toàn màn hình thoáng đạt, không bị bóp nghẹt bởi đồ thị.
   - Khi người dùng click chọn bài báo trên `/graph` làm `PaperDeltaDrawer` trượt ra, thanh bên `AI Graph Assistant` sẽ tự động nhường không gian (thu gọn hoặc cho phép đóng mở linh hoạt), tránh tình trạng có tới 3 cột dọc cùng hiển thị bóp nghẹt đồ thị ở giữa (như ảnh chụp thực tế màn hình).
2. **Khối Đúc kết 5 Giây (5-Second Executive Snapshot)**:
   - Đầu mỗi trang Cụm (Cluster) và trang Bài báo (Wiki / Drawer), bố trí một khối tóm tắt siêu cô đọng: *Đồng thuận lớn nhất là gì? Điểm khác biệt mấu chốt là gì?* Giúp người dùng nắm trọn linh hồn bài viết ngay lập tức mà không cần đọc văn bản dài.
   - Tại trang Cụm: Hiển thị 3 thẻ đúc kết (Phạm vi & Mô thức, Đột phá Cốt lõi, Điểm nghẽn & Thách thức).
   - Tại Drawer Bài báo: Hiển thị 3 trục đột phá (Nền tảng Kế thừa, Đột phá Cốt lõi, Điểm nghẽn Chưa giải quyết).
3. **Dọn sạch 100% Jargon Lập trình viên & Chuyển ngữ Tiếng Việt Tự nhiên**:
   - Loại bỏ vĩnh viễn các chuỗi text lộ tên cấu trúc kỹ thuật: `Bento Grid`, `Elicit Pattern`, `1-Hop Ego Graph`, `Epistemic Lineage`, `Technical Delta`.
   - Bản địa hóa toàn bộ nhãn giao diện sang tiếng Việt học thuật chuẩn mực, tự nhiên, dễ hiểu (bảo lưu các thuật ngữ kỹ thuật quốc tế như *Transformer*, *Attention*, *LoRA*, *RAG*, *KV-Cache*).
4. **Kiến trúc Giao diện Không Khung Viền & Giữ Hỗ trợ Sáng/Tối (Dual Theme Airy Design)**:
   - Dỡ bỏ các đường viền dày thô (`border-[#282522]`), thay bằng nền phân cấp chuyển màu siêu nhẹ (`bg-[#121110]`, `bg-[#181614]` cho dark mode và `bg-[#fbf9f5]`, `bg-[#f4efe6]` cho light mode) và viền mờ tối giản (`border-white/5` hoặc `border-zinc-800/40` ở dark mode, `border-[#e8e4dc]/60` ở light mode).
   - Tăng padding và khoảng cách dòng thêm 30–40%, tăng cỡ chữ tối thiểu lên `text-xs` (12px) hoặc `text-sm` (14px), đảm bảo đọc lâu không mỏi mắt.
5. **Giữ nguyên 100% Tính toàn vẹn Dữ liệu & Kiểm thử**:
   - Đảm bảo 100% các bài test (734 pytests, 465 vitests) và Vite build luôn pass hoàn toàn.

### 2.2. Phi mục tiêu (Non-Goals)
- Không thay đổi cấu trúc cơ sở dữ liệu backend PostgreSQL (`schema`), chỉ thay đổi logic hiển thị frontend và các nhãn văn bản.
- Không thay đổi thuật toán phân cụm đồ thị (Graph Clustering algorithm) hay công thức tính toán.
- Không xóa bỏ các tính năng hiện có (như xuất CSV, sao chép tổng hợp, vẽ ego graph, lọc theo thư mục) mà chỉ tái cấu trúc cách chúng hiển thị để dễ chịu hơn.

### 2.3. Chống mục tiêu (Anti-Goals - Điều tuyệt đối tránh)
- **Không nhồi nhét chữ**: Không đưa các đoạn văn dài hàng trăm chữ vào các thẻ nhỏ khiến giao diện trông như một bức tường chữ nghẹt thở.
- **Không giữ lại bất kỳ từ ngữ tiếng Anh nào trên các nhãn điều hướng và nút bấm chính**: Tránh tình trạng giao diện "nửa nạc nửa mỡ".
- **Không để giao diện bị co thắt thành 3-4 cột cùng lúc trên màn hình nhỏ**: Khi một panel mở ra, các phần tử còn lại phải tự động nhường không gian hoặc hiển thị ở chế độ toàn trang.

---

## 3. Các Phương Án Cân Nhắc & Lựa Chọn Kiến Trúc (Approaches)

### Phương án 1: Tinh chỉnh Cục bộ (Iterative Polish)
- Giữ nguyên bố cục chia 3 cột hiện tại.
- Chỉ dịch các nhãn tiếng Anh sang tiếng Việt và xóa bỏ các chuỗi text lộ tên pattern (`Bento Grid`, `Elicit Pattern`).
- *Đánh đổi*: Triển khai rất nhanh (~30 phút), nhưng không giải quyết được gốc rễ vấn đề "chật chội, gò bó" của người dùng. Trên màn hình laptop 13-14 inch, giao diện vẫn bị bóp nghẹt.

### Phương án 2: Tái cấu trúc Đơn cột Toàn diện (Strict Single-Column Editorial)
- Biến toàn bộ trang Wiki và Cluster thành một trang đọc dạng Notion đơn cột duy nhất, ẩn toàn bộ đồ thị và bảng so sánh vào các trang phụ.
- *Đánh đổi*: Cực kỳ thoáng mắt khi đọc văn bản, nhưng làm mất đi sức mạnh so sánh đối chiếu đa chiều của Ma trận (Trade-off Matrix) và làm yếu đi tính năng Đồ thị tri thức (Graph).

### Phương án 3 (Phương án Tối ưu được Lựa chọn - The Hybrid Elite Editorial Workspace):
- **Kết hợp tinh hoa của cả 2 phương án**:
  1. **Ở trang Cụm (Cluster)**: Bố cục không gian rộng rãi (Spacious Workspace) theo chuẩn Elicit: Khối Đúc kết 5 giây ở đầu trang, tiếp theo là Ma trận đối sánh (Trade-off Matrix) trải rộng với viền siêu mờ, và các thẻ Gợi ý Đề tài Mới được mở rộng không gian. Hỗ trợ nút mở tab mới từ đồ thị để tận dụng đa màn hình.
  2. **Ở trang Bách khoa Tri thức (Wiki)**: Cột đọc chính giữa được định dạng Editorial Reader chuẩn mực (`max-w-4xl`), căn giữa màn hình với khoảng đệm thoải mái. Widget đồ thị liên kết thu nhỏ (Mini Ego Graph) được đưa vào dạng ngăn gập tinh tế (collapsible accordion), không còn án ngữ to lớn ở đầu trang.
  3. **Ở Ngăn kéo Đồ thị (Node Drawer)**: Dọn sạch 100% tiếng Anh, chuyển ngữ thành ngôn ngữ tự nhiên: *3 Đột phá Bản chất*, *Kế thừa từ đâu?*, *Đột phá làm được gì?*, *Hạn chế cốt tử còn bỏ ngỏ*, *Phả hệ nghiên cứu liên quan*.

---

## 4. Đặc Tả Chi Tiết Từng Màn Hình Cải Tiến (Detailed Specifications)

### 4.1. Màn hình Cụm Nghiên cứu (`ClusterSynthesisWorkspacePage.tsx`)
1. **Header & Điều hướng**:
   - Breadcrumb: `Bản đồ Tri thức / Các Cụm Nghiên cứu / [Tên Cụm]`
   - Tiêu đề chính: `[Tên Cụm]` (font serif trang nhã `text-2xl`) kèm huy hiệu `Cụm #[ID]`.
   - Nút hành động:
     - `[Quay lại Bản đồ Đồ thị]` (thay vì *Back to Knowledge Graph*)
     - `[Sao chép Báo cáo Tổng hợp]` (thay vì *Copy Academic Synthesis*)
     - `[Xuất dữ liệu CSV]` (thay vì *Export CSV*)
2. **Khối 1: Đúc kết 5 Giây (5-Second Executive Snapshot)**:
   - Thay thế tiêu đề `Executive Summary Bento Grid` thành: **"Đúc kết Cốt lõi của Cụm Nghiên cứu"**.
   - Thẻ A: **Chủ đề & Phạm vi** (thay cho *Paradigm & Scope*) - Nêu rõ số lượng bài báo và đồng thuận kiến trúc nền tảng.
   - Thẻ B: **Những Đột phá Hàng đầu** (thay cho *Primary Breakthroughs*) - Điểm danh các bước tiến kỹ thuật then chốt với dấu chấm tròn ngọc lục bảo.
   - Thẻ C: **Điểm nghẽn & Thách thức Mở** (thay cho *Bottlenecks & Frontiers*) - Nêu rõ giới hạn kỹ thuật lớn nhất chưa được giải quyết.
   - Nút xem toàn văn bài luận học thuật: `[Xem Toàn Văn Luận Điểm Tổng Hợp]` (thay cho *Read Full Narrative Thesis*).
3. **Khối 2: Ma trận Đối sánh Các Phương pháp (Spacious Comparative Matrix)**:
   - Xóa bỏ hoàn toàn cụm từ `(Elicit Pattern)`. Tiêu đề mới: **"Ma trận Đối sánh Đánh đổi Giữa Các Phương Pháp"**.
   - Bảng so sánh được tăng chiều cao các dòng (`py-3.5`), viền kẻ phân cách siêu mảnh (`border-zinc-800/40`), có hiệu ứng hover dòng nhẹ nhàng (`hover:bg-zinc-800/30`).
   - Tiêu đề cột: `Tên bài báo`, `Năm`, `Cơ chế cốt lõi`, `Ưu thế vượt trội`, `Hạn chế chính`.
4. **Khối 3: Gợi ý Đề tài Luận văn & Cơ hội Nghiên cứu (Open Research Frontiers)**:
   - Tiêu đề: **"Gợi Ý Hướng Nghiên Cứu & Đề Tài Tiềm Năng"** kèm ghi chú: *"Các khoảng trống khoa học được phát hiện qua đối chiếu phả hệ, phù hợp để phát triển đề tài luận văn hoặc bài báo mới."*
   - Mỗi thẻ gợi ý đề tài được thiết kế dạng card mềm mại với khoảng thở lớn:
     - Nút `[Sao chép nội dung]` (Copy)
     - Nút `[Bắt đầu viết đề cương ↗]` (Draft Exploration - chuyển hướng sang `/writing`).

### 4.2. Màn hình Chi tiết Node trên Bản đồ (`PaperDeltaDrawer.tsx`)
Khi người dùng click vào một node trên `/graph`, ngăn kéo trượt ra với ngôn ngữ 100% tiếng Việt thân thiện:
1. **Huy hiệu & Tiêu đề**:
   - Tag: `3 ĐỘT PHÁ BẢN CHẤT` (kèm năm và số trích dẫn).
   - Tên bài báo (font serif lớn, đậm).
   - Danh sách tác giả tiếng Việt/Anh chuẩn mực.
2. **3 Trục Đột phá Kỹ thuật**:
   - Thẻ xanh dương: **1. Nền tảng Kế thừa** (*Bài báo trực tiếp kế thừa kiến trúc hoặc lý thuyết nền nào từ quá khứ?*)
   - Thẻ xanh lá mạ: **2. Đột phá Cốt lõi** (*Cải tiến bản chất làm thay đổi thuật toán là gì?*)
   - Thẻ hổ phách: **3. Tử huyệt Chưa giải quyết** (*Điểm nghẽn tính toán, bộ nhớ hoặc lỗ hổng mở còn để lại cho hậu thế là gì?*)
3. **Phả hệ Bài báo Liên quan (Scholarly Lineage)**:
   - Thay thế `1-HOP EPISTEMIC LINEAGE` thành: **"Phả hệ Học thuật Trực tiếp"**.
   - Mục con 1: **Nghiên cứu Tiền đề (Ancestors)**: Các bài báo sinh ra công trình này.
   - Mục con 2: **Nghiên cứu Kế thừa (Successors)**: Các bài báo thế hệ sau phát triển từ công trình này (BERT, GPT, LLaMA...).
4. **Nút Thao tác**:
   - `[Đọc toàn văn PDF]` (Open In Reader)
   - `[Mở Studio Viết]` (Open Studio)
   - `[Mở Phân Tích Cụm trong Tab Mới ↗]` (Mở `/graph/clusters/:clusterId` bằng `window.open`).

### 4.3. Màn hình Bách khoa Toàn thư Tri thức (`WikiGraphWorkspaceView.tsx` & `WikiKnowledgeBasePage.tsx`)
1. **Dọn sạch Khu Vực Đầu Trang (Header Cleansing)**:
   - Xóa bỏ khối thẻ đen cứng nhắc `KNOWLEDGE EVOLUTION LINEAGE: PREREQUISITE: Origin -> FOCUS... -> SUCCESSOR: None`.
   - Thay bằng một breadcrumb tiến trình học thuật mềm mại: `Gốc nghiên cứu` ➔ `Bài viết trọng tâm: [Tên bài]` ➔ `Công trình kế thừa`. Nếu không có tiền đề hoặc kế thừa, hiển thị trạng thái tối giản, không dùng các badge to thô cứng nhắc.
   - Khối `1-Hop Ego Graph` được tinh gọn thành: `[Mạng Lưới Liên Kết Nhanh]` (mặc định đóng, tự động thu gọn khi có 0 liên kết để không làm rối mắt người đọc).
   - Đổi `Key Insights` thành `Điểm Đột Phá Nổi Bật`.
2. **Khung Đọc Bài Viết Chuẩn Xuất Bản (Editorial Reader Layout)**:
   - Giới hạn chiều rộng văn bản ở mức `max-w-4xl` căn giữa màn hình, giúp tầm mắt người đọc không phải đảo từ mép trái sang mép phải màn hình siêu rộng.
   - Khoảng cách giữa các đoạn văn tăng lên (`space-y-6`), kích thước chữ `text-base` (15-16px) với `leading-relaxed` (chiều cao dòng thoáng đãng).
   - Công thức $\LaTeX$ KaTeX được căn giữa với khoảng đệm trên dưới rõ ràng.
3. **Thanh Điều hướng & Dropdown Phân Loại (Wiki Navigation)**:
   - Thanh công cụ trên cùng (`WikiGraphWorkspaceView.tsx`):
     - `Knowledge Graph` ➔ `Đồ thị Tri thức`
     - `Wiki Graph (X)` ➔ `Bách khoa Wiki (X)`
     - `All Library Papers` ➔ `Toàn bộ Thư viện`
     - `Include subfolders` ➔ `Bao gồm thư mục con`
     - `Cluster Dossier` ➔ `Hồ sơ Cụm học thuật` (Click mở tab mới `/graph/clusters/:clusterId`)
     - `Compile Wiki from Library` ➔ `Biên soạn Wiki từ Thư viện`
     - `AI Graph Assistant` ➔ `Trợ lý AI Đồ thị`
   - Dropdown danh mục (`wikiSubTab`):
     - `Tất cả tài liệu (X)` (All Pages)
     - `Bài báo khoa học (X)` (Papers)
     - `Công thức & Khái niệm (X)` (Formulas & Concepts)
     - `Khoảng trống Nghiên cứu` (Research Gaps)
   - Thanh tìm kiếm: Placeholder `Tìm kiếm bài viết wiki...`
   - Tab Khoảng trống Nghiên cứu (`gaps`):
     - Chuyển toàn bộ tiêu đề, nhãn trạng thái và khuyến nghị sang tiếng Việt: `Ma trận Khoảng trống Nghiên cứu`, `Điểm nghẽn Kỹ thuật & Chân trời Chưa giải quyết`, `bài báo đã phân tích`, `Thách thức & Điểm nghẽn Cốt tử`, `Đề xuất hướng xử lý:`, `Định hướng Khuyến nghị`.

### 4.4. Giải quyết Vấn đề Chật chội trên `/graph` (Không gian Canvas & Quản lý Drawer)
- **Vấn đề thực tế (Ảnh 4)**: Khi chọn node, cả `PaperDeltaDrawer` và `GraphAssistantPane` cùng mở, chiếm hơn 800px chiều ngang, kẹp canvas đồ thị ở giữa thành một dải hẹp.
- **Giải pháp**:
  - `SynthesisDossierPane` bị gỡ bỏ khỏi chế độ drawer in-graph: khi bấm mở Dossier cụm sẽ mở Tab trình duyệt mới `window.open('/graph/clusters/' + clusterId, '_blank')`.
  - Khi `PaperDeltaDrawer` mở, nếu màn hình có độ rộng thông thường (< 1600px), tự động ẩn hoặc thu gọn `GraphAssistantPane` để dành 100% không gian thoáng cho Canvas + Drawer. Người dùng có thể click mở lại Assistant bất cứ lúc nào qua nút nổi FAB ở góc dưới.

---

## 5. Ràng Buộc Kỹ Thuật & Đảm Bảo Chất Lượng (Constraints & Quality Assurance)

1. **Bảo toàn 100% Tuyến đường (Route Integrity)**:
   - Mọi URL hiện tại (`/graph`, `/graph/clusters/:clusterId`, `/wiki`, `/wiki/:slug`, `/writing`, `/dashboard`) giữ nguyên để không làm gãy bookmark hay liên kết điều hướng.
2. **Bảo toàn Khả năng Tương thích Ngược (Backward Compatibility)**:
   - Mọi API call tới `/api/v1/library/graph` và `/api/v1/library/wiki/*` giữ nguyên schema.
3. **Bộ Cổng Kiểm Duyệt 4 Cấp (4 Verification Gates)**:
   - Gate 1: Ruff linter & formatter (Python backend)
   - Gate 2: Pytest 734 test cases
   - Gate 3: Vitest 465 test cases (cập nhật các mock assertion nếu có test kiểm tra chuỗi UI cũ)
   - Gate 4: Vite production build (0 lỗi TypeScript typecheck, 0 lỗi bundle)

---

## 6. Những Điểm Giao Cho Lập Trình Viên Quyết Định (Left to the Builder)

- Lựa chọn icon tinh tế từ thư viện `lucide-react` để minh họa cho các nhãn tiếng Việt mới (ví dụ: `Compass`, `Sparkles`, `BookOpen`, `GitBranch`, `ArrowUpRight`).
- Tinh chỉnh chính xác giá trị CSS Tailwind padding (`py-4`, `px-6`, `gap-6`) để đạt độ cân đối thị giác hoàn hảo nhất trên cả màn hình Desktop lớn (1920x1080) lẫn màn hình Laptop (1366x768 / 1440x900).
- Xử lý mượt mà trạng thái loading skeleton khi tải dữ liệu trang Cụm.
