# Pure Paper Epistemic Graph & Canvas Clutter Cleanout Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Clean up Knowledge Graph Canvas (`/graph`) by eliminating cluttered overlapping edge text labels, removing the sparse/disconnected "Methods & Concepts" filter, and removing the non-functional "Show/Hide Benchmarks" toggle, establishing a clean, 60fps, high-contrast Paper-to-Paper Epistemic Graph.

**Architecture:** Refactor `KnowledgeGraphCanvas.tsx` to stop painting textual definitions/reasons onto canvas edges at `(midX, midY - 6)`. Simplify `ENTITY_TYPE_FILTERS` and remove the dead `showBenchmarks` toggle from the canvas header. Update `subgraphBuilder.ts` to stop generating artificial bridge edges with Vietnamese strings. Update Vitest test suites to lock in the clean, uncluttered paper-centric experience.

**Tech Stack:** React 19, TypeScript, HTML5 Canvas 2D, D3-Force, Tailwind CSS v4, Vitest.

**Spec:** [`docs/superpowers/specs/2026-11-10-cognitive-graphrag-synthesis-design.md`](../specs/2026-11-10-cognitive-graphrag-synthesis-design.md)

## Global Constraints
- Canonical Models: `gpt-6-luna`, `gpt-6.1-terra`, `gpt-6.1-sol`, `gpt-6-astra`.
- Zero Vietnamese on frontend UI (English academic terms only; Vietnamese in chat responses only).
- Keep header height `h-14` matching `/search` and `/reading`.
- All 4 Verification Gates must pass with 100% exit code 0.

## Review Focus
1. Canvas edge drawing must not render tiny, overlapping text strings (`ctx.fillText`) directly over short edges.
2. Clicking nodes must preserve the 3-Second Technical Delta Drawer opening and Ego-Graph Spotlight without navigation away.
3. Filter chips should only present real, meaningful entity views (`All`, `Papers`) and Community dropdown.
4. Edge tooltip or hover states must not display Vietnamese strings like `"Chung công thức/khái niệm..."`.
5. Vitest tests for `KnowledgeGraphCanvas` and `subgraphBuilder` must be updated to match the streamlined interface without regressions.

---

### Task 1: Streamline `subgraphBuilder.ts` & Remove Clutter Bridge Edges

**Files:**
- Modify: `apps/web/src/features/library/utils/subgraphBuilder.ts`
- Test: `apps/web/src/features/library/__tests__/subgraphBuilder.test.ts`

- [ ] **Step 1: Write failing/updated unit tests in `subgraphBuilder.test.ts`**
  - Update tests to assert that `subgraphBuilder` produces clean academic paper subgraphs without generating Vietnamese `bridgeReason` strings.
  - Simplify count metrics to focus on Papers and direct relations.
- [ ] **Step 2: Run Vitest to observe failures**
  - Run `npm --prefix apps/web run test -- src/features/library/__tests__/subgraphBuilder.test.ts`
- [ ] **Step 3: Update `subgraphBuilder.ts`**
  - Remove Vietnamese bridge labels (`"Chung công thức/khái niệm..."`, `"Cầu nối"`).
  - Deprecate `showBenchmarks` and benchmark counts cleanly.
- [ ] **Step 4: Run Vitest to verify all tests pass**
  - Run `npm --prefix apps/web run test -- src/features/library/__tests__/subgraphBuilder.test.ts`
- [ ] **Step 5: Git commit task 1**
  - `git commit -m "refactor(web): clean up subgraphBuilder removing clutter bridge reasons"`

---

### Task 2: Remove Edge Text Clutter & Dead Controls from `KnowledgeGraphCanvas.tsx`

**Files:**
- Modify: `apps/web/src/features/library/components/KnowledgeGraphCanvas.tsx`
- Test: `apps/web/src/features/library/__tests__/KnowledgeGraphCanvas.test.tsx`

- [ ] **Step 1: Update `KnowledgeGraphCanvas.test.tsx`**
  - Update tests checking for entity filter buttons: expect `All` and `Papers`, expect no `Methods & Concepts`, expect no `Show Benchmarks` button.
  - Assert that floating legend cleanly reflects Paper and Epistemic relations.
- [ ] **Step 2: Run Vitest to confirm failure**
  - Run `npm --prefix apps/web run test -- src/features/library/__tests__/KnowledgeGraphCanvas.test.tsx`
- [ ] **Step 3: Refactor `KnowledgeGraphCanvas.tsx`**
  - Remove `ctx.fillText(link.bridgeReason || link.label || link.relation...)` across all edge rendering paths (`isAncestorEdge`, `isDescendantEdge`, `isEdgeSpotlighted`, `isLinkActive`). Edges become clean, aesthetic glowing lines.
  - Remove `ENTITY_TYPE_FILTERS` entry for `Method`.
  - Remove `showBenchmarks` state and the entire `Opt-in Benchmark Toggle` button from the header toolbar.
  - Remove Vietnamese `bridgeReason` rendering from the floating edge tooltip (or keep clean uppercase relation badge: `EXTENDS`, `CHALLENGES`, etc.).
  - Update bottom-left legend to clean Paper and Epistemic Relation palette.
- [ ] **Step 4: Run Vitest to confirm tests pass**
  - Run `npm --prefix apps/web run test -- src/features/library/__tests__/KnowledgeGraphCanvas.test.tsx`
- [ ] **Step 5: Git commit task 2**
  - `git commit -m "feat(web): eliminate edge text clutter and remove dead benchmark and concept filters"`

---

### Task 3: Full Verification Gates & VPS Deployment Check

**Files:**
- All modified files

- [ ] **Step 1: Run Gate 1 (Ruff Python)**
  - `uv run ruff check . && uv run ruff format --check .`
- [ ] **Step 2: Run Gate 2 (Pytest 703 tests)**
  - `uv run pytest`
- [ ] **Step 3: Run Gate 3 (Vitest 443+ tests)**
  - `npm --prefix apps/web run test`
- [ ] **Step 4: Run Gate 4 (Production build)**
  - `npm --prefix apps/web run build`
- [ ] **Step 5: Run VPS Sync Protocol**
  - `bash scripts/deploy_to_vps.sh --fast`
