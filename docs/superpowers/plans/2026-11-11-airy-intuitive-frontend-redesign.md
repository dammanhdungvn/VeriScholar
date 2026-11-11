# Airy & Intuitive Frontend Redesign Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Overhaul the VeriScholar frontend UI/UX across Wiki, Cluster, Graph Canvas, and Paper Delta Drawer into an airy, borderless, human-intuitive editorial research workspace with 100% Vietnamese localization and zero developer jargon.

**Architecture:** De-clutter screens by replacing cramped side-panels with dedicated full-screen/new-tab workspaces (`/graph/clusters/:clusterId`), introduce 5-second executive summary snapshots, eliminate all internal developer jargon (`Bento Grid`, `Elicit Pattern`, `1-Hop Ego Graph`, `Epistemic Lineage`, `Technical Delta`), and apply an airy editorial design system with soft borders and generous spacing in both light and dark themes.

**Tech Stack:** React 18, TypeScript, Tailwind CSS, Lucide React, Vitest, React Testing Library.

**Spec:** `docs/superpowers/specs/2026-11-11-airy-intuitive-frontend-redesign-design.md`

## Global Constraints

- 100% Vietnamese localization for all primary labels, buttons, navigation pills, headers, and status messages.
- Zero developer jargon: completely eliminate user-facing strings `Bento Grid`, `(Elicit Pattern)`, `1-Hop Ego Graph`, `Epistemic Lineage`, and `Technical Delta`.
- Preserve standard international CS/AI technical keywords in English: *Transformer*, *Attention*, *LoRA*, *RAG*, *KV-Cache*, *PyTorch*, *arXiv*.
- Open Cluster Synthesis (`/graph/clusters/:clusterId`) in a new browser tab (`window.open(..., '_blank')`) from all graph triggers; retire `SynthesisDossierPane` as an in-graph side drawer.
- Avoid graph squishing: prevent simultaneous opening of multiple wide side-panels on `/graph` by closing/minimizing the AI assistant when a paper node drawer is active.
- Preserve 100% test pass rate across all Vitest suites (465+ tests), Pytest suites (734 tests), and Vite production build.

## Review Focus

1. Text localization breakages: Vitest assertions expecting legacy English strings like `Back to Knowledge Graph`, `Export CSV`, `Inherited Foundation`, `Breakthrough Delta`, `TECHNICAL DELTA`.
2. New Tab navigation reliability: Verifying `window.open('/graph/clusters/' + clusterId, '_blank')` is called instead of in-canvas drawer state mutation.
3. Canvas resizing / clutter: Ensuring the graph canvas is not sandwiched when a paper drawer is open, and that closing the drawer restores canvas prominence.
4. Empty and fallback state handling: When cluster or paper has 0 recorded breakthroughs or 0 citations, verifying Vietnamese placeholder messages render gracefully without layout breaking.
5. Dual theme visual harmony: Ensuring text contrast and border subtleness render cleanly in both dark (`dark:`) and light mode without hardcoded contrasting clashes.

---

### Task 1: Redesign `ClusterSynthesisWorkspacePage` (Spacious Layout, Zero Jargon, 100% Tiếng Việt)

**Files:**
- Modify: `apps/web/src/features/library/pages/ClusterSynthesisWorkspacePage.tsx`
- Test: `apps/web/src/features/library/__tests__/ClusterSynthesisWorkspacePage.test.tsx`

**Interfaces:**
- Consumes: `libraryApi.getClusterSynthesis`, `ClusterSynthesisResponse`
- Produces: Localized, spacious full-screen Cluster Synthesis Workspace with 5-second Executive Snapshot, Trade-off Matrix, and Open Research Frontiers.

- [ ] **Step 1: Update failing Vitest tests for `ClusterSynthesisWorkspacePage` with new Vietnamese strings**
Update `apps/web/src/features/library/__tests__/ClusterSynthesisWorkspacePage.test.tsx` to assert:
- Breadcrumb: `Bản đồ Tri thức` / `Các Cụm Nghiên cứu`
- Back button: `Quay lại Bản đồ Đồ thị` (instead of `Back to Knowledge Graph`)
- Actions: `Sao chép Báo cáo Tổng hợp` (instead of `Copy Academic Synthesis`), `Xuất dữ liệu CSV` (instead of `Export CSV`)
- Section 1 Header: `ĐÚC KẾT CỐT LÕI CỦA CỤM` (instead of `EXECUTIVE SUMMARY BENTO GRID`)
- Cards: `Phạm vi & Mô thức nghiên cứu`, `Những Đột phá Cốt lõi`, `Điểm nghẽn & Thách thức Mở`
- Section 2 Header: `MA TRẬN ĐỐI SÁNH CƠ CHẾ KỸ THUẬT` (instead of `COMPARATIVE SYNTHESIS MATRIX (ELICIT PATTERN)`)
- Section 3 Header: `GỢI Ý HƯỚNG NGHIÊN CỨU & ĐỀ TÀI TIỀM NĂNG` (instead of `OPEN RESEARCH FRONTIERS & THESIS OPPORTUNITIES`)
- Search placeholder: `Tìm kiếm cơ chế, bài báo hoặc tác giả...`

- [ ] **Step 2: Run test to verify it fails**
Run: `npm --prefix apps/web test apps/web/src/features/library/__tests__/ClusterSynthesisWorkspacePage.test.tsx -- --run`
Expected: FAIL on missing legacy strings.

- [ ] **Step 3: Implement UI redesign and localization in `ClusterSynthesisWorkspacePage.tsx`**
- Replace legacy English text and developer jargon with the approved Vietnamese copy.
- Increase padding in the comparative matrix rows (`py-3.5`), soften border colors (`border-white/5` / `border-stone-800/40`), and add clean hover states.
- Localize table column headers: `Tên bài báo`, `Năm`, `Cơ chế cốt lõi`, `Ưu thế vượt trội`, `Hạn chế chính`.
- Localize empty state messages: `Chưa ghi nhận ưu thế vượt trội riêng biệt`, `Chưa có dữ liệu đối chiếu cơ chế cho cụm nghiên cứu này.`
- Localize action buttons on frontier cards: `Sao chép`, `Bắt đầu viết đề cương ↗`.

- [ ] **Step 4: Run test to verify it passes**
Run: `npm --prefix apps/web test apps/web/src/features/library/__tests__/ClusterSynthesisWorkspacePage.test.tsx -- --run`
Expected: PASS

- [ ] **Step 5: Commit**
```bash
git add apps/web/src/features/library/pages/ClusterSynthesisWorkspacePage.tsx apps/web/src/features/library/__tests__/ClusterSynthesisWorkspacePage.test.tsx
git commit -m "feat(cluster): redesign cluster synthesis workspace with airy layout and full vietnamese localization"
```

---

### Task 2: Redesign `PaperDeltaDrawer` (Natural Academic Vietnamese, Single-Drawer Focus & New Tab Trigger)

**Files:**
- Modify: `apps/web/src/features/library/components/PaperDeltaDrawer.tsx`
- Test: `apps/web/src/features/library/__tests__/PaperDeltaDrawer.test.tsx`

**Interfaces:**
- Consumes: `TechnicalDeltaResponse`, `onOpenDossier: (clusterId: string) => void`
- Produces: Natural Vietnamese academic paper drawer with 3 core breakthrough cards and direct `window.open` trigger for cluster synthesis.

- [ ] **Step 1: Update failing Vitest tests for `PaperDeltaDrawer`**
Update `apps/web/src/features/library/__tests__/PaperDeltaDrawer.test.tsx` to assert:
- Header badge: `3 ĐỘT PHÁ BẢN CHẤT` (instead of `TECHNICAL DELTA`)
- Trích dẫn badge: `trích dẫn` (instead of `citations`)
- Card 1: `NỀN TẢNG KẾ THỪA` (instead of `INHERITED FOUNDATION`)
- Card 2: `ĐỘT PHÁ CỐT LÕI` (instead of `BREAKTHROUGH DELTA`)
- Card 3: `ĐIỂM NGHẼN CHƯA GIẢI QUYẾT` (instead of `UNSOLVED VULNERABILITY`)
- Lineage header: `PHẢ HỆ HỌC THUẬT LIÊN QUAN` (instead of `1-HOP EPISTEMIC LINEAGE`)
- Lineage groups: `CÔNG TRÌNH KẾ THỪA` (instead of `DESCENDANTS (SUCCESSORS)`), `CÔNG TRÌNH TIỀN ĐỀ` (instead of `ANCESTORS (PREREQUISITES)`)
- Bottom actions: `Đọc bài báo ->`, `Mở phòng viết ->`, `Mở Hồ sơ Cụm Tri thức ↗` (instead of `Synthesize Cluster Dossier ->`)
- Clicking `Mở Hồ sơ Cụm Tri thức ↗` triggers `onOpenDossier`.

- [ ] **Step 2: Run test to verify it fails**
Run: `npm --prefix apps/web test apps/web/src/features/library/__tests__/PaperDeltaDrawer.test.tsx -- --run`
Expected: FAIL on missing legacy strings.

- [ ] **Step 3: Implement localization and airy card styling in `PaperDeltaDrawer.tsx`**
- Replace all English badges and developer labels with the approved Vietnamese academic terminology.
- Update sub-labels: `Mô hình cơ sở / Lý thuyết nền` (for baseline), `Sai biệt kiến trúc cốt lõi` (for deviation), `Hạn chế còn mở` (for limitation).
- Update button `Synthesize Cluster Dossier ->` to `Mở Hồ sơ Cụm Tri thức ↗`.
- Soften card backgrounds and borders to match the borderless dark design tokens.

- [ ] **Step 4: Run test to verify it passes**
Run: `npm --prefix apps/web test apps/web/src/features/library/__tests__/PaperDeltaDrawer.test.tsx -- --run`
Expected: PASS

- [ ] **Step 5: Commit**
```bash
git add apps/web/src/features/library/components/PaperDeltaDrawer.tsx apps/web/src/features/library/__tests__/PaperDeltaDrawer.test.tsx
git commit -m "feat(drawer): localize paper delta drawer to vietnamese academic prose and soften styling"
```

---

### Task 3: Redesign `PaperLineageDossier` and `MiniEgoGraph` (Airy Editorial Header, Elegant Breadcrumb Flow & Vietnamese Copy)

**Files:**
- Modify: `apps/web/src/features/wiki/components/PaperLineageDossier.tsx`
- Modify: `apps/web/src/features/wiki/components/MiniEgoGraph.tsx`
- Test: `apps/web/src/features/wiki/__tests__/PaperLineageDossier.test.tsx`

**Interfaces:**
- Consumes: `WikiPageItem`, `allPages?: WikiPageItem[]`
- Produces: Clean editorial reader header with horizontal evolution breadcrumb and auto-collapsing connection network.

- [ ] **Step 1: Update failing Vitest tests in `PaperLineageDossier.test.tsx`**
Update `apps/web/src/features/wiki/__tests__/PaperLineageDossier.test.tsx` to assert:
- Replacement of `KNOWLEDGE EVOLUTION LINEAGE` with clean academic breadcrumb flow (`Kế thừa từ`, `Bài viết trọng tâm`, `Công trình phát triển tiếp`).
- Replacement of `Key Insights` with `Điểm Đột Phá Nổi Bật`.
- Replacement of `1-Hop Ego Graph` with `Mạng Lưới Liên Kết Nhanh`.
- Replacement of `View in Graph` with `Xem trên Đồ thị`.
- Replacement of `Expand 1-Hop Graph` / `Collapse 1-Hop Graph` with `Mở rộng mạng lưới` / `Thu gọn mạng lưới`.

- [ ] **Step 2: Run test to verify it fails**
Run: `npm --prefix apps/web test apps/web/src/features/wiki/__tests__/PaperLineageDossier.test.tsx -- --run`
Expected: FAIL on missing legacy strings.

- [ ] **Step 3: Implement redesign in `PaperLineageDossier.tsx` and `MiniEgoGraph.tsx`**
- In `PaperLineageDossier.tsx`:
  - Replace the heavy dark boxed ribbon with an elegant, soft horizontal progression line:
    `Gốc nghiên cứu` ➔ `Trọng tâm: [Tiêu đề]` ➔ `Kế thừa: [Danh sách]`
  - If 0 prerequisites or 0 successors, show subtle minimal indicators rather than loud boxed badges.
  - Replace `Key Insights` with `Điểm Đột Phá Nổi Bật`.
  - Localize action buttons: `Xem trên Đồ thị` (View in Graph), `Đối chiếu Bài báo` (Compare Paper).
- In `MiniEgoGraph.tsx`:
  - Change header title to `Mạng Lưới Liên Kết Nhanh`.
  - Change toggle button text to `Mở rộng mạng lưới` / `Thu gọn mạng lưới`.
  - Format connection summary in Vietnamese: `({prereqs} tiền đề · {successors} kế thừa · {formulas} công thức)`.
  - When connection count is 0, keep collapsed by default to eliminate visual clutter.

- [ ] **Step 4: Run test to verify it passes**
Run: `npm --prefix apps/web test apps/web/src/features/wiki/__tests__/PaperLineageDossier.test.tsx -- --run`
Expected: PASS

- [ ] **Step 5: Commit**
```bash
git add apps/web/src/features/wiki/components/PaperLineageDossier.tsx apps/web/src/features/wiki/components/MiniEgoGraph.tsx apps/web/src/features/wiki/__tests__/PaperLineageDossier.test.tsx
git commit -m "feat(wiki): replace rigid lineage boxes with elegant breadcrumbs and clean ego network"
```

---

### Task 4: Overhaul `WikiGraphWorkspaceView` (De-clutter Graph Canvas, Retire In-Canvas Cluster Drawer, Vietnamese Wiki Navigation)

**Files:**
- Modify: `apps/web/src/features/wiki/components/WikiGraphWorkspaceView.tsx`
- Test: `apps/web/src/features/wiki/__tests__/WikiGraphWorkspaceView.test.tsx`

**Interfaces:**
- Consumes: Graph canvas, Wiki pages, Research gaps API
- Produces: De-cluttered graph canvas that opens cluster dossiers in a new tab (`window.open`), automatically collapses the AI assistant when a paper drawer opens, and offers 100% Vietnamese navigation.

- [ ] **Step 1: Update failing Vitest tests in `WikiGraphWorkspaceView.test.tsx`**
Update `apps/web/src/features/wiki/__tests__/WikiGraphWorkspaceView.test.tsx` to assert:
- Top toolbar pills: `Đồ thị Tri thức` (Knowledge Graph), `Bách khoa Wiki` (Wiki Graph), `Toàn bộ Thư viện` (All Library Papers), `Bao gồm thư mục con` (Include subfolders), `Biên soạn Wiki từ Thư viện` (Compile Wiki from Library), `Trợ lý AI Đồ thị` (AI Graph Assistant).
- Cluster action button: `Hồ sơ Cụm học thuật ↗` (Cluster Dossier) opens `/graph/clusters/:clusterId` in a new tab (`window.open`).
- Wiki category dropdown: `Tất cả tài liệu`, `Bài báo khoa học`, `Công thức & Khái niệm`, `Khoảng trống Nghiên cứu`.
- Research Gaps tab labels: `Ma trận Khoảng trống Nghiên cứu`, `Điểm nghẽn Kỹ thuật & Chân trời Chưa giải quyết`, `bài báo đã phân tích`, `Thách thức & Điểm nghẽn Cốt tử`.

- [ ] **Step 2: Run test to verify it fails**
Run: `npm --prefix apps/web test apps/web/src/features/wiki/__tests__/WikiGraphWorkspaceView.test.tsx -- --run`
Expected: FAIL on missing legacy strings.

- [ ] **Step 3: Implement de-cluttering & localization in `WikiGraphWorkspaceView.tsx`**
- Replace the in-canvas `SynthesisDossierPane` slide drawer with direct navigation: when clicking `handleOpenDossierForPaper` or top toolbar "Hồ sơ Cụm học thuật ↗", call `window.open('/graph/clusters/' + clusterId, '_blank')`.
- Remove `SynthesisDossierPane` component rendering from the canvas DOM to completely eliminate drawer-in-drawer canvas squishing.
- In `handleSelectNode` / `setSelectedNode`: When a paper node is selected and `PaperDeltaDrawer` opens, if screen width is standard (< 1600px), automatically set `isAssistantOpen(false)` so the graph canvas retains full breathing space.
- Localize top header toolbar pills and buttons into Vietnamese.
- Localize category dropdown options and search placeholder (`Tìm kiếm bài viết wiki...`).
- Localize Research Gaps synthesis matrix tab into Vietnamese.

- [ ] **Step 4: Run test to verify it passes**
Run: `npm --prefix apps/web test apps/web/src/features/wiki/__tests__/WikiGraphWorkspaceView.test.tsx -- --run`
Expected: PASS

- [ ] **Step 5: Commit**
```bash
git add apps/web/src/features/wiki/components/WikiGraphWorkspaceView.tsx apps/web/src/features/wiki/__tests__/WikiGraphWorkspaceView.test.tsx
git commit -m "feat(graph): open cluster dossiers in new tab, de-clutter sidebars, and localize wiki navigation"
```

---

### Task 5: Localize `PaperInspectionDrawer` and `KnowledgeGraphCanvas` Controls

**Files:**
- Modify: `apps/web/src/features/library/components/PaperInspectionDrawer.tsx`
- Modify: `apps/web/src/features/library/components/KnowledgeGraphCanvas.tsx`
- Test: `apps/web/src/features/library/__tests__/PaperInspectionDrawer.test.tsx`
- Test: `apps/web/src/features/library/__tests__/KnowledgeGraphCanvas.test.tsx`

**Interfaces:**
- Consumes: Entity/concept nodes, canvas graph visualizer
- Produces: 100% Vietnamese non-paper inspection drawer and graph canvas controls.

- [ ] **Step 1: Update failing Vitest tests in `PaperInspectionDrawer.test.tsx` & `KnowledgeGraphCanvas.test.tsx`**
Update assertions to match new Vietnamese labels:
- `PaperInspectionDrawer`: `Chi tiết Thực thể / Khái niệm`, `Mở bài báo`, `Xem trên Wiki`, `Liên kết liên quan`.
- `KnowledgeGraphCanvas`: `Lọc nút theo tên...`, `Tiêu điểm:`, `Đặt lại`, `Bài báo`, `Tất cả Cụm cộng đồng`.
- Verify cluster banner button opens cluster synthesis in new tab (`window.open`).

- [ ] **Step 2: Run test to verify it fails**
Run: `npm --prefix apps/web test apps/web/src/features/library/__tests__/KnowledgeGraphCanvas.test.tsx -- --run`
Expected: FAIL on missing legacy strings.

- [ ] **Step 3: Implement localization in `PaperInspectionDrawer.tsx` and `KnowledgeGraphCanvas.tsx`**
- Localize `PaperInspectionDrawer.tsx` header, badges, and action buttons.
- Localize `KnowledgeGraphCanvas.tsx` search input, legend filters, spotlight pill, and cluster action banner.
- Ensure clicking the cluster banner button invokes `window.open('/graph/clusters/' + clusterId, '_blank')`.

- [ ] **Step 4: Run test to verify it passes**
Run: `npm --prefix apps/web test apps/web/src/features/library/__tests__/KnowledgeGraphCanvas.test.tsx apps/web/src/features/library/__tests__/PaperInspectionDrawer.test.tsx -- --run`
Expected: PASS

- [ ] **Step 5: Commit**
```bash
git add apps/web/src/features/library/components/PaperInspectionDrawer.tsx apps/web/src/features/library/components/KnowledgeGraphCanvas.tsx apps/web/src/features/library/__tests__/PaperInspectionDrawer.test.tsx apps/web/src/features/library/__tests__/KnowledgeGraphCanvas.test.tsx
git commit -m "feat(canvas): localize inspection drawer and graph canvas controls to vietnamese"
```

---

### Task 6: Full Verification, Quality Gates & Code Review

**Files:**
- None (verification across all touched features)

**Interfaces:**
- Consumes: Entire frontend codebase & backend test suites
- Produces: Green quality gates across all 4 verification levels.

- [ ] **Step 1: Run full Vitest suite**
Run: `npm --prefix apps/web test -- --run`
Expected: 100% PASS (465+ tests).

- [ ] **Step 2: Run production Vite build**
Run: `npm --prefix apps/web run build`
Expected: Exit code 0, 0 TypeScript errors, clean bundle generated.

- [ ] **Step 3: Run backend Python lint & tests**
Run: `ruff check .` && `pytest`
Expected: 0 lint errors, 734 tests passed.

- [ ] **Step 4: Dispatch whole-branch review via `requesting-code-review`**
Run broad review across all changes to confirm spec compliance, visual spacing harmony, and zero regressions.
