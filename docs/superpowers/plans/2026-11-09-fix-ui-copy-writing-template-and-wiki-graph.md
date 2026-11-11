# UI Copy Cleanup, Writing Starter Template & Wiki Graph Category Dropdown Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Clean up verbose marketing slogans in `/writing` shelf header, eradicate all residual Vietnamese copy and secondary provider tags on `/search`, replace the 106-line mock article in `/writing` with a clean welcoming LaTeX starter snippet, upgrade Wiki Graph categories to a sleek dropdown selector with frontmatter sanitization, and enforce these standards mechanically via boundary tests and `.agents/AGENTS.md`.

**Architecture:** Frontend views (`DiscoveryPage`, `ScholarlyResultCard`, `PaperProjectsShelf`, `WikiGraphWorkspaceView`, `PaperLineageDossier`) are refactored to conform strictly to Radical Minimalism and International English copy standards. `AcademicMarkdownRenderer` and `PaperLineageDossier` strip raw frontmatter/pseudo-YAML headers to eliminate content noise. `test_architecture_boundary.py` in pytest receives mechanical string bans preventing regressions.

**Tech Stack:** React 19, TypeScript, Tailwind CSS, Vitest, Pytest, FastAPI.

**Spec:** [docs/PRODUCT_NORTH_STAR.md](../../PRODUCT_NORTH_STAR.md) and [.agents/AGENTS.md](../../../.agents/AGENTS.md) (Zero-Tag Auto-Learn, Radical Minimalism).

## Global Constraints

- 4 Official Models Only: `gpt-6-luna` (default), `gpt-6.1-terra`, `gpt-6.1-sol`, `gpt-6-astra`.
- English Academic UI: 100% English UI copy on all user-facing pages; zero slogans, zero verbose storytelling phrases.
- Radical Minimalism: No marketing taglines ("Overleaf-grade...", "Trợ lý Socratic AI..."), no cluttered button rows where a dropdown suffices.
- Zero DB Junk: Never create unprompted chat sessions or dummy entities on view load.
- 4 Verification Gates must pass with 100% exit code 0 on completion.

## Review Focus

1. Mechanical Regression Prevention: Ensure `test_architecture_boundary.py` scans `apps/web/src` for banned marketing strings and Vietnamese headings so they can never be re-introduced.
2. Frontmatter Leakage: Ensure `AcademicMarkdownRenderer` and `PaperLineageDossier` cleanly strip YAML frontmatter (`--- ... ---` and raw `title: ... slug: ... source_document_id: ...`) without swallowing actual paper markdown text.
3. Dropdown Accessibility & State: Ensure the wiki category `<select>` correctly reflects and updates `wikiSubTab` (`all`, `paper`, `formula`, `gaps`) and plays nice with screen readers and keyboard navigation.
4. Writing Starter Template: Ensure the new default LaTeX template in `academicTemplate.ts` compiles cleanly without missing package errors.
5. Search Page Transitions: Verify that entering search queries, clearing search, and toggling filter pills on `/search` works smoothly without visual flicker or broken layout.

---

### Task 1: Slogan Removal & Complete English Minimalist Overhaul on `/search` and `/writing` Shelf Header

**Files:**
- Modify: `apps/web/src/features/writing/components/PaperProjectsShelf.tsx`
- Modify: `apps/web/src/features/discovery/components/DiscoveryPage.tsx`
- Modify: `apps/web/src/features/discovery/components/ScholarlyResultCard.tsx`
- Modify: `apps/web/src/features/discovery/__tests__/DiscoveryPage.test.tsx`
- Modify: `apps/web/src/features/discovery/__tests__/ScholarlyResultCard.test.tsx`
- Modify: `apps/api/tests/test_architecture_boundary.py`
- Modify: `.agents/AGENTS.md`

**Interfaces:**
- Consumes: `DiscoveryPageProps`, `ScholarlyPaper`, `banned_ui_terms` in `test_architecture_boundary.py`.
- Produces: Clean, slogan-free header in `PaperProjectsShelf.tsx`, pure English academic interface in `DiscoveryPage.tsx` and `ScholarlyResultCard.tsx`.

- [ ] **Step 1: Write the failing boundary test enforcing zero marketing slogans and zero Vietnamese on `/search` and `/writing`**

In `apps/api/tests/test_architecture_boundary.py`, update `test_no_engineering_brag_or_forbidden_copy_in_frontend`:
Add to `banned_ui_terms`:
```python
        "Overleaf-grade",
        "Truy vấn dữ liệu mở",
        "arXiv • Semantic Scholar • Exa",
        "BÀI BÁO TIÊU BIỂU",
        "Kho tài liệu mở",
        "Chưa rõ tác giả",
        "Tra cứu bài báo khoa học",
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest apps/api/tests/test_architecture_boundary.py -k "test_no_engineering_brag_or_forbidden_copy_in_frontend" -v`
Expected: FAIL with violations detected in `PaperProjectsShelf.tsx` and `DiscoveryPage.tsx`.

- [ ] **Step 3: Implement clean English copy and remove slogans**

1. In `apps/web/src/features/writing/components/PaperProjectsShelf.tsx`:
   - Remove lines 144-146 containing `<p className="text-xs text-muted dark:text-zinc-400 max-w-xl">Overleaf-grade LaTeX writing studio...</p>`.
   - Keep header clean: icon + `Paper Projects` title.
2. In `apps/web/src/features/discovery/components/DiscoveryPage.tsx`:
   - Header: Change `"Khám phá"` to `"Discovery"`. Remove `<p>arXiv • Semantic Scholar • Exa</p>`. Change `"Tải lên PDF"` to `"Upload PDF"`. Change `"Đặt lại"` to `"Reset"`.
   - Hero Section: Change badge `"Kho tài liệu mở"` to `"Open Access Literature"`. Change title `"Tra cứu bài báo khoa học"` to `"Search Academic Literature"`. Remove subtitle `"Truy vấn dữ liệu mở từ arXiv và Semantic Scholar với trợ lý Socratic AI."`.
   - Search input: Change placeholder to `"Keywords, title, DOI, or arXiv ID..."`.
   - Button: Change `"Đang tìm..."` / `"Tìm kiếm"` to `"Searching..."` / `"Search"`.
   - Filter pills: `"Lọc:"` -> `"Filter:"`, `"Tất cả"` -> `"All"`, `"Đã bình duyệt"` -> `"Peer-Reviewed"`.
   - Suggestion label: `"Gợi ý:"` -> `"Suggested:"`.
   - Featured section: Change `"BÀI BÁO TIÊU BIỂU"` to `"Featured Papers"`.
   - Featured paper cards: Translate summary descriptions into concise English. Change `"Đọc sâu →"` to `"Read →"` and `"Liên quan"` to `"Citations"`.
   - Search results: Change `kết quả` to `results`, `Độ phù hợp cao nhất` to `Most Relevant`.
3. In `apps/web/src/features/discovery/components/ScholarlyResultCard.tsx`:
   - `formatScholarlyAuthors`: `"Chưa rõ tác giả"` -> `"Unknown authors"`, `"và cộng sự"` -> `"et al."`.
   - Buttons: `"Đọc sâu"` -> `"Deep Read"`, `"Xem tóm tắt"` -> `"View Abstract"`, `"Đang mở..."` -> `"Opening..."`, `"Thu gọn"` -> `"Collapse"`, `"Xem thêm tóm tắt"` -> `"Read full abstract"`.
4. Update `apps/web/src/features/discovery/__tests__/DiscoveryPage.test.tsx` and `ScholarlyResultCard.test.tsx` to assert on the new English strings.
5. In `.agents/AGENTS.md`: Add explicit rule in Section 2 banning marketing copy and unapproved Vietnamese strings.

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest apps/api/tests/test_architecture_boundary.py -k "test_no_engineering_brag_or_forbidden_copy_in_frontend" -v`
Expected: PASS
Run: `npm --prefix apps/web run test apps/web/src/features/discovery/__tests__/DiscoveryPage.test.tsx`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add apps/web/src/features/writing/components/PaperProjectsShelf.tsx apps/web/src/features/discovery/components/DiscoveryPage.tsx apps/web/src/features/discovery/components/ScholarlyResultCard.tsx apps/web/src/features/discovery/__tests__/DiscoveryPage.test.tsx apps/web/src/features/discovery/__tests__/ScholarlyResultCard.test.tsx apps/api/tests/test_architecture_boundary.py .agents/AGENTS.md
git commit -m "fix(discovery,writing): remove marketing slogans, replace residual vietnamese with clean english"
```

---

### Task 2: Clean Minimalist Welcoming LaTeX Template for `/writing`

**Files:**
- Modify: `apps/web/src/features/writing/constants/academicTemplate.ts`
- Modify: `apps/web/src/features/writing/components/PaperProjectsShelf.tsx`
- Create/Modify: `apps/web/src/features/writing/__tests__/academicTemplate.test.ts`

**Interfaces:**
- Consumes: `STANDARD_ACADEMIC_LATEX_TEMPLATE`.
- Produces: Clean, standard 16-line English starter LaTeX template without mock Vietnamese research text.

- [ ] **Step 1: Write the failing unit test for academic template**

In `apps/web/src/features/writing/__tests__/academicTemplate.test.ts`:
```typescript
import { describe, it, expect } from "vitest";
import { STANDARD_ACADEMIC_LATEX_TEMPLATE } from "../constants/academicTemplate";

describe("Academic LaTeX Template", () => {
  it("provides a clean, welcoming starter template without mock text", () => {
    expect(STANDARD_ACADEMIC_LATEX_TEMPLATE).toContain("\\documentclass");
    expect(STANDARD_ACADEMIC_LATEX_TEMPLATE).toContain("\\title{Untitled Academic Paper}");
    expect(STANDARD_ACADEMIC_LATEX_TEMPLATE).toContain("Welcome to your research workspace");
    // Ensure no legacy Vietnamese mock text
    expect(STANDARD_ACADEMIC_LATEX_TEMPLATE).not.toContain("KIẾN TRÚC MÔ HÌNH");
    expect(STANDARD_ACADEMIC_LATEX_TEMPLATE).not.toContain("Học giả VeriScholar");
  });
});
```

- [ ] **Step 2: Run test to verify it fails**

Run: `npm --prefix apps/web run test apps/web/src/features/writing/__tests__/academicTemplate.test.ts`
Expected: FAIL

- [ ] **Step 3: Update `academicTemplate.ts`**

In `apps/web/src/features/writing/constants/academicTemplate.ts`:
Replace the 106-line Vietnamese mock paper with:
```latex
\documentclass[11pt,a4paper]{article}
\usepackage[utf8]{inputenc}
\usepackage{amsmath,amsfonts,amssymb}
\usepackage{booktabs}
\usepackage{hyperref}

\title{Untitled Academic Paper}
\author{Author Name}
\date{\today}

\begin{document}

\maketitle

\section{Introduction}
Welcome to your research workspace. Draft your manuscript or ask AI Co-Author to outline sections, format tables, or review literature.

\end{document}
```

- [ ] **Step 4: Run test to verify it passes**

Run: `npm --prefix apps/web run test apps/web/src/features/writing/__tests__/academicTemplate.test.ts`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add apps/web/src/features/writing/constants/academicTemplate.ts apps/web/src/features/writing/__tests__/academicTemplate.test.ts
git commit -m "refactor(writing): replace verbose mock article with clean welcoming starter template"
```

---

### Task 3: Wiki Graph Category Dropdown Selector & Frontmatter Sanitization

**Files:**
- Modify: `apps/web/src/features/wiki/components/WikiGraphWorkspaceView.tsx`
- Modify: `apps/web/src/features/wiki/components/PaperLineageDossier.tsx`
- Modify: `apps/web/src/components/shared/AcademicMarkdownRenderer.tsx`
- Modify: `apps/web/src/features/wiki/__tests__/WikiGraphWorkspaceView.test.tsx`

**Interfaces:**
- Consumes: `wikiSubTab`, `setWikiSubTab`, `markdownContent`.
- Produces: Compact category dropdown (`<select data-testid="wiki-category-select">`), sanitized markdown output with zero leaking YAML headers, and 100% English lineage dossier labels.

- [ ] **Step 1: Write the failing tests for category dropdown and frontmatter stripping**

In `apps/web/src/features/wiki/__tests__/WikiGraphWorkspaceView.test.tsx`:
Update assertions to check for `<select data-testid="wiki-category-select">` with options:
- `All Pages ({count})`
- `Papers ({count})`
- `Formulas & Concepts ({count})`
- `Research Gaps`

In `apps/web/src/components/shared/__tests__/AcademicMarkdownRenderer.test.tsx`:
Add test verifying frontmatter is stripped:
```tsx
it("strips YAML frontmatter and raw metadata keys before rendering", () => {
  const markdownWithFrontmatter = `title: Untitled Academic Paper
slug: untitled-academic-paper
source_document_id: 209c090e-e9b4-4c52-b483-9c40509dcc23

# Real Title
This is the actual article content.
`;
  render(<AcademicMarkdownRenderer content={markdownWithFrontmatter} />);
  expect(screen.getByText("Real Title")).toBeInTheDocument();
  expect(screen.queryByText(/source_document_id:/i)).not.toBeInTheDocument();
});
```

- [ ] **Step 2: Run test to verify it fails**

Run: `npm --prefix apps/web run test apps/web/src/components/shared/__tests__/AcademicMarkdownRenderer.test.tsx -k "strips YAML frontmatter"`
Expected: FAIL

- [ ] **Step 3: Implement category dropdown selector & frontmatter sanitization**

1. In `apps/web/src/features/wiki/components/WikiGraphWorkspaceView.tsx`:
   - Replace the horizontal button group (lines 642-688) with a compact dropdown selector:
     ```tsx
     <div className="flex items-center gap-2">
       <span className="text-xs text-muted font-medium font-sans">Category:</span>
       <select
         data-testid="wiki-category-select"
         value={wikiSubTab}
         onChange={(e) => setWikiSubTab(e.target.value as any)}
         className="h-7 px-2.5 rounded-lg border border-[#e2dcd2] dark:border-[#322f2a] bg-white dark:bg-[#201e1a] text-xs font-medium text-ink dark:text-zinc-200 outline-none focus:border-[#c15f3e] shadow-2xs font-sans cursor-pointer"
       >
         <option value="all">All Pages ({allPagesCount})</option>
         <option value="paper">Papers ({paperPagesCount})</option>
         <option value="formula">Formulas & Concepts ({formulaPagesCount})</option>
         <option value="gaps">Research Gaps</option>
       </select>
     </div>
     ```
2. In `apps/web/src/components/shared/AcademicMarkdownRenderer.tsx`:
   - In `normalizeMathAndDelimiters(content: string)`:
     Strip standard YAML frontmatter `^---\s*[\s\S]*?---\s*`.
     Strip raw key-value headers: `^(?:title:\s*.*\n|slug:\s*.*\n|source_document_id:\s*.*\n)+` (case-insensitive).
3. In `apps/web/src/features/wiki/components/PaperLineageDossier.tsx`:
   - Sanitize `markdownContent` using the same frontmatter stripper.
   - Replace Vietnamese labels with English:
     - `DÒNG THỜI GIAN & PHẢ HỆ TIẾN HÓA (KNOWLEDGE EVOLUTION)` -> `Knowledge Evolution Lineage`
     - `TIỀN ĐỀ:` -> `Prerequisite:`
     - `TRỌNG TÂM:` -> `Focus:`
     - `KẾ THỪA:` -> `Successor:`
     - `Sơ đồ phả hệ 1-hop (Mini Ego-Graph)` -> `1-Hop Ego Graph`
     - `Mở rộng sơ đồ 1-hop` -> `Expand 1-Hop Graph`
     - `Mở trên Graph` -> `View in Graph`
     - `So sánh trực tiếp` -> `Compare Paper`
     - `Chú giải biến số (Variable Legend):` -> `Variable Legend:`
     - `Hỏi AI giải thích bước tiền đề` -> `Ask AI About Prerequisite`
     - `Bảng Kết quả Thực nghiệm (Benchmarks Table)` -> `Experimental Benchmarks`
     - `Tập dữ liệu (Dataset)` -> `Dataset`
     - `Chỉ số (Metric)` -> `Metric`
     - `Điểm số (Score)` -> `Score`
     - `trích dẫn` -> `citations`

- [ ] **Step 4: Run test to verify it passes**

Run: `npm --prefix apps/web run test apps/web/src/features/wiki/__tests__/WikiGraphWorkspaceView.test.tsx`
Run: `npm --prefix apps/web run test apps/web/src/components/shared/__tests__/AcademicMarkdownRenderer.test.tsx`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add apps/web/src/features/wiki/components/WikiGraphWorkspaceView.tsx apps/web/src/features/wiki/components/PaperLineageDossier.tsx apps/web/src/components/shared/AcademicMarkdownRenderer.tsx apps/web/src/features/wiki/__tests__/WikiGraphWorkspaceView.test.tsx apps/web/src/components/shared/__tests__/AcademicMarkdownRenderer.test.tsx
git commit -m "feat(wiki): add category dropdown selector, sanitize frontmatter, and translate lineage dossier to english"
```

---

### Task 4: Four Verification Gates, Documentation & Fast VPS Sync

**Files:**
- Modify: `docs/HANDOFF.md`

**Interfaces:**
- Consumes: All updated codebase files.
- Produces: 100% passing tests across all 4 gates, updated handoff documentation, and live fast VPS synchronization.

- [ ] **Step 1: Run Gate 1 (Ruff Linter & Formatter)**

Run: `uv run ruff check . && uv run ruff format --check .`
Expected: 0 errors, 100% clean.

- [ ] **Step 2: Run Gate 2 (pytest Backend & Boundary Tests)**

Run: `uv run pytest`
Expected: All backend tests pass.

- [ ] **Step 3: Run Gate 3 (Vitest Frontend Tests)**

Run: `npm --prefix apps/web run test`
Expected: All test suites pass.

- [ ] **Step 4: Run Gate 4 (Vite Production Build)**

Run: `npm --prefix apps/web run build`
Expected: Build succeeds with 0 errors.

- [ ] **Step 5: Update `docs/HANDOFF.md` and commit**

```bash
git add docs/HANDOFF.md
git commit -m "docs: record ui copy cleanup, writing template, and wiki graph dropdown in handoff"
bash scripts/deploy_to_vps.sh --fast
```
