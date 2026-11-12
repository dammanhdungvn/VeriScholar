# Frontend UI/UX Refinement & Cosmic Galaxy Integration Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Deliver a unified "Cosmic Knowledge Galaxy" experience across the frontend, refining the Knowledge Graph (header pill, consolidated controls, galaxy twinkle animation, outlier cohesion, dynamic legend), polishing Paper Projects (removing word count, fixing typography, adding cosmic background), and upgrading My Library (vibrant icons, cosmic background), all passing 100% of verification gates.

**Architecture:** Integrate the existing `DashboardAmbientBackground` into `/library` and `/writing` overview pages while maintaining translucent `backdrop-blur` surface isolation to protect table and card content. Enhance `KnowledgeGraphCanvas` HTML5 Canvas rendering loop with deterministic starry twinkle pulses and constrained force simulation physics.

**Tech Stack:** React 19, Tailwind CSS, Canvas 2D / d3-force, Lucide icons, Vitest, Testing Library.

**Spec:** [`docs/superpowers/specs/2026-11-12-frontend-ui-ux-galaxy-cosmic-refinements-design.md`](../specs/2026-11-12-frontend-ui-ux-galaxy-cosmic-refinements-design.md)

## Global Constraints
- Pass all 4 Verification Gates with 100% exit code 0:
  1. `uv run ruff check . && uv run ruff format --check .`
  2. `uv run pytest`
  3. `npm --prefix apps/web run test`
  4. `npm --prefix apps/web run build`
- All button controls and navigation labels must remain in standard English.
- Absolute markdown links forbidden in documentation (use relative markdown links only).
- Background ambient animations must stay strictly behind content (`pointer-events-none z-0`), never interfering with text selection or click handlers.

## Review Focus
1. Knowledge Graph Assistant state: verify `isAssistantOpen` defaults to `false` on initial mount, expanding only when clicked or explicitly triggered.
2. Cytoscape Canvas performance: verify idle galaxy twinkle animation uses lightweight math without causing memory leaks, frame drops, or excessive CPU cycles.
3. Content legibility: verify cosmic background in `/library` and `/writing` does not bleed through tables or cards, maintaining WCAG AA contrast.
4. Force simulation bounds: verify nodes with few edges remain within view without flying thousands of pixels out of frame.
5. Component unit tests: verify all existing mock interactions in `WikiGraphWorkspaceView`, `KnowledgeGraphCanvas`, `LibraryWorkspaceView`, and `PaperProjectsShelf` pass.

---

### Task 1: Knowledge Graph Header, Controls Consolidation & Accurate Legend

**Files:**
- Modify: `apps/web/src/features/wiki/components/WikiGraphWorkspaceView.tsx`
- Modify: `apps/web/src/features/library/components/KnowledgeGraphCanvas.tsx`
- Test: `apps/web/src/features/wiki/__tests__/WikiGraphWorkspaceView.test.tsx`
- Test: `apps/web/src/features/library/__tests__/KnowledgeGraphCanvas.test.tsx`

**Interfaces:**
- Consumes: `rawNodes` and `rawEdges` from graph query.
- Produces: Header with `Knowledge Graph` badge pill, single AI Assistant toggle (default collapsed), single reset button, and context-aware bottom-left legend.

- [ ] **Step 1: Write/Update the failing test**

In `apps/web/src/features/wiki/__tests__/WikiGraphWorkspaceView.test.tsx`:
1. Assert that header displays a `Knowledge Graph` badge with node count.
2. Assert that AI Graph Assistant is closed by default on page load.
3. Assert that header does not have a duplicate reload button.
In `apps/web/src/features/library/__tests__/KnowledgeGraphCanvas.test.tsx`:
1. Assert legend shows community-clustered paper info when no node is selected, and prior/descendant info when spotlight is active.

- [ ] **Step 2: Run test to verify failure**

Run: `npm --prefix apps/web run test -- apps/web/src/features/wiki/__tests__/WikiGraphWorkspaceView.test.tsx`

- [ ] **Step 3: Implement Header and Legend Enhancements**

1. In `apps/web/src/features/wiki/components/WikiGraphWorkspaceView.tsx`:
   - Add `Knowledge Graph` badge pill next to the scope selector in the header toolbar:
     ```tsx
     <div className="flex items-center gap-2 px-3 py-1 rounded-xl bg-[#c15f3e]/10 text-[#c15f3e] dark:text-[#dc8d73] font-semibold text-xs border border-[#c15f3e]/20">
       <Network className="w-3.5 h-3.5" />
       <span>Knowledge Graph</span>
       <span className="font-mono text-3xs opacity-80">({rawNodes.length})</span>
     </div>
     ```
   - Change `const [isAssistantOpen, setIsAssistantOpen] = useState(false);` (default to closed).
   - Remove duplicate header `RefreshCw` button. Keep only the `AI Graph Assistant` button in the top right.
2. In `apps/web/src/features/library/components/KnowledgeGraphCanvas.tsx`:
   - Update the bottom-left legend:
     - When `!egoSpotlight.selectedNodeId`:
       - `● Paper (Community Clustered)`
       - `— Citation Connection`
     - When `egoSpotlight.selectedNodeId` is active:
       - `● Focus Paper` (`#ea580c`)
       - `● Prior Works (Cites)` (`#38bdf8`)
       - `● Successors (Cited by)` (`#2dd4bf`)

- [ ] **Step 4: Run tests and verify they pass**

Run: `npm --prefix apps/web run test -- apps/web/src/features/wiki/ apps/web/src/features/library/`

- [ ] **Step 5: Commit**

```bash
git add apps/web/src/features/wiki/ apps/web/src/features/library/
git commit -m "feat(graph): add header badge pill, consolidate controls, and update dynamic legend"
```

---

### Task 2: Galaxy Force Simulation Bounds & Idle Node Twinkle Pulse

**Files:**
- Modify: `apps/web/src/features/library/components/KnowledgeGraphCanvas.tsx`
- Test: `apps/web/src/features/library/__tests__/KnowledgeGraphCanvas.test.tsx`

**Interfaces:**
- Consumes: Canvas `d3-force` simulation and 2D canvas context.
- Produces: Visually coherent node distribution and subtle celestial breathing halo.

- [ ] **Step 1: Write/Update the failing test**

In `apps/web/src/features/library/__tests__/KnowledgeGraphCanvas.test.tsx`, add test asserting node/edge count badge (`nodes • edges`) is present with prominent badge styling.

- [ ] **Step 2: Run test to verify failure**

Run: `npm --prefix apps/web run test -- apps/web/src/features/library/__tests__/KnowledgeGraphCanvas.test.tsx`

- [ ] **Step 3: Implement Galaxy Force Bounds & Twinkle Glow**

1. In `apps/web/src/features/library/components/KnowledgeGraphCanvas.tsx`:
   - In `forceSimulation` setup:
     - Add `forceManyBody().strength(-200).distanceMax(600)`.
     - Add `forceX(width / 2).strength(0.04)` and `forceY(height / 2).strength(0.04)`.
   - In `renderFrame`:
     - Calculate deterministic sine-wave pulse for idle unselected nodes:
       ```ts
       const now = performance.now() * 0.001;
       const pulse = Math.sin(now * 1.8 + n.x * 0.04 + n.y * 0.04) * 0.5 + 0.5;
       ```
     - For unselected connected nodes, render a soft celestial twinkle halo:
       ```ts
       ctx.beginPath();
       ctx.arc(n.x, n.y, n.radius + 1.2 + pulse * 2.2, 0, 2 * Math.PI);
       ctx.fillStyle = `${nodeColor}${Math.floor((0.15 + pulse * 0.12) * 255).toString(16).padStart(2, "0")}`;
       ctx.fill();
       ```
   - In the top-right filter toolbar of the canvas:
     - Style the node/edge metrics badge (`{nodeCount} nodes • {edgeCount} edges`) as a crisp floating badge:
       ```tsx
       <span className="px-2.5 py-1 rounded-lg bg-white/80 dark:bg-[#201e1a]/80 backdrop-blur-md border border-[#e2dcd2] dark:border-[#33302b] text-xs font-medium text-ink dark:text-zinc-200 shadow-2xs font-sans">
         {filteredSubgraph.nodes.length} nodes • {filteredSubgraph.links.length} edges
       </span>
       ```

- [ ] **Step 4: Run tests and verify they pass**

Run: `npm --prefix apps/web run test -- apps/web/src/features/library/__tests__/KnowledgeGraphCanvas.test.tsx`

- [ ] **Step 5: Commit**

```bash
git add apps/web/src/features/library/components/KnowledgeGraphCanvas.tsx apps/web/src/features/library/__tests__/KnowledgeGraphCanvas.test.tsx
git commit -m "feat(graph): add celestial galaxy idle twinkle and bound force simulation"
```

---

### Task 3: Paper Projects Shelf Typography, Word Count Removal & Cosmic Background

**Files:**
- Modify: `apps/web/src/features/writing/components/PaperProjectsShelf.tsx`
- Modify: `apps/web/src/features/wiki/components/WikiGraphWorkspaceView.tsx` (dropdown typography)
- Test: `apps/web/src/features/writing/__tests__/PaperProjectsShelf.test.tsx`

**Interfaces:**
- Consumes: `DashboardAmbientBackground`.
- Produces: Clean Paper Projects shelf without word count, with Anthropic Sans relative time, and with cosmic background.

- [ ] **Step 1: Write/Update the failing test**

In `apps/web/src/features/writing/__tests__/PaperProjectsShelf.test.tsx`:
1. Assert that words count (e.g. `words`) is NOT rendered on paper cards.
2. Assert that `DashboardAmbientBackground` or its container exists in the background.

- [ ] **Step 2: Run test to verify failure**

Run: `npm --prefix apps/web run test -- apps/web/src/features/writing/__tests__/PaperProjectsShelf.test.tsx`

- [ ] **Step 3: Implement Typography & Background Fixes**

1. In `apps/web/src/features/writing/components/PaperProjectsShelf.tsx`:
   - Remove `~{wordCount.toLocaleString()} words` from line 255.
   - Update relative time className from `text-3xs text-muted dark:text-zinc-500 font-sans` to `text-xs text-muted dark:text-zinc-400 font-sans font-normal`.
   - Wrap the main shelf in `relative min-h-screen overflow-hidden bg-[#fbf9f5] dark:bg-[#181715]`.
   - Import and render `<DashboardAmbientBackground isHero={true} />` at the root with `relative z-10` on the content container.
   - Update paper card background styling to `backdrop-blur-md bg-white/95 dark:bg-[#1c1b18]/90`.
2. In `apps/web/src/features/wiki/components/WikiGraphWorkspaceView.tsx`:
   - Replace the scope dropdown header `text-3xs font-semibold uppercase tracking-wider text-muted dark:text-zinc-500 font-sans` with `text-xs font-medium text-muted dark:text-zinc-400 font-sans` (natural casing).

- [ ] **Step 4: Run tests and verify they pass**

Run: `npm --prefix apps/web run test -- apps/web/src/features/writing/`

- [ ] **Step 5: Commit**

```bash
git add apps/web/src/features/writing/ apps/web/src/features/wiki/
git commit -m "feat(writing): remove word count, refine typography, and add cosmic ambient background"
```

---

### Task 4: My Library Vibrant Icons & Cosmic Background Integration

**Files:**
- Modify: `apps/web/src/features/library/components/LibraryWorkspaceView.tsx`
- Test: `apps/web/src/features/library/__tests__/LibraryWorkspaceView.test.tsx`

**Interfaces:**
- Consumes: `DashboardAmbientBackground`.
- Produces: My Library page with terracotta header icon, colorful table document badges, and cosmic ambient background.

- [ ] **Step 1: Write/Update the failing test**

In `apps/web/src/features/library/__tests__/LibraryWorkspaceView.test.tsx`, assert that document items render a colored document badge and the library container has the ambient background.

- [ ] **Step 2: Run test to verify failure**

Run: `npm --prefix apps/web run test -- apps/web/src/features/library/__tests__/LibraryWorkspaceView.test.tsx`

- [ ] **Step 3: Implement Library Icon Colors & Cosmic Background**

1. In `apps/web/src/features/library/components/LibraryWorkspaceView.tsx`:
   - Import `DashboardAmbientBackground` from `@/features/dashboard/components/DashboardAmbientBackground`.
   - Mount `<DashboardAmbientBackground isHero={true} />` inside the root workspace container.
   - Wrap header, filter ribbon, and main body in `relative z-10` with `backdrop-blur-md bg-[#fdfcf9]/95 dark:bg-[#1c1b18]/90`.
   - In header bar, change the `Library` icon wrapper from `bg-stone-500/10 text-stone-700` to `bg-[#c15f3e]/15 dark:bg-[#c15f3e]/25 text-[#c15f3e] dark:text-[#dc8d73] border border-[#c15f3e]/30 shadow-2xs`.
   - In the document table list view, replace plain `<FileText className="w-4 h-4 text-muted shrink-0 mt-0.5" />` with:
     ```tsx
     <div className="w-6 h-6 rounded-md bg-[#c15f3e]/10 dark:bg-[#c15f3e]/20 text-[#c15f3e] dark:text-[#dc8d73] flex items-center justify-center shrink-0">
       <FileText className="w-3.5 h-3.5 stroke-[2]" />
     </div>
     ```

- [ ] **Step 4: Run tests and verify they pass**

Run: `npm --prefix apps/web run test -- apps/web/src/features/library/`

- [ ] **Step 5: Commit**

```bash
git add apps/web/src/features/library/
git commit -m "feat(library): add terracotta header badge, colorful table icons, and cosmic background"
```

---

### Task 5: Architectural Documentation Sync & 4 Verification Gates

**Files:**
- Modify: `docs/HANDOFF.md`
- Verify: All 4 Verification Gates

- [ ] **Step 1: Synchronize Handoff & Documentation**

Update `docs/HANDOFF.md` to record the completion of the Frontend UI/UX Cosmic Galaxy Refinements.

- [ ] **Step 2: Run all 4 Verification Gates**

Run:
```bash
uv run ruff check . && uv run ruff format --check .
uv run pytest
npm --prefix apps/web run test
npm --prefix apps/web run build
```
Verify all 4 gates pass with 100% exit code 0.

- [ ] **Step 3: Commit and Push**

```bash
git add docs/
git commit -m "docs: synchronize handoff after frontend cosmic galaxy refinements"
git push origin main
```
