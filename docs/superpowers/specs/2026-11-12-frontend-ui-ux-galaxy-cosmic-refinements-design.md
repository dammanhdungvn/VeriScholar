# Frontend UI/UX Refinement & Cosmic Galaxy Integration Design Doc

## 1. Intent & Purpose
Refine the VeriScholar frontend to deliver a cohesive, breathtaking "Cosmic Knowledge Galaxy" experience while eliminating visual clutter, ugly fonts, duplicate controls, and illegible elements. The application should feel alive, intuitive, and distraction-free, with seamless continuity between the Workspace landing page, My Library, Paper Projects, and the Knowledge Graph.

---

## 2. Goals, Non-Goals & Anti-Goals

### Goals
1. **Knowledge Graph (`/graph`):**
   - Provide a prominent `Knowledge Graph` badge pill in the header toolbar, matching the design pattern of `My Library` and `Paper Projects`.
   - Ensure exactly **1 AI Graph Assistant trigger button** in the top-right header; default state on page load is **collapsed (`isAssistantOpen = false`)**.
   - Consolidate to **1 Reset View / Re-center button** on the canvas navigation dock (remove the duplicate reload button from the header toolbar).
   - Accurately update the bottom-left node legend to reflect actual node coloring (Papers & Louvain Community Clusters during normal view; Focus Paper, Prior Works, and Successors during Ego Spotlight).
   - Constrain outlier node dispersion using balanced force-simulation bounds (`forceManyBody().distanceMax()`, `forceX`, `forceY`) so nodes cluster organically like a galactic stellar system.
   - Elevate the `101 nodes • 178 edges` indicator into a distinct, high-contrast, elegant pill badge.
   - Introduce subtle idle node breathing / twinkle glow animations to the canvas render loop, giving nodes the alive feel of twinkling stars in a cosmic galaxy.
2. **Typography & Paper Projects (`/writing`):**
   - Completely eradicate the clunky monospace/condensed font from the "Phạm vi Làm việc" dropdown header and relative time indicators (`2d ago`) across cards, replacing them with refined Anthropic Sans / Inter typography.
   - Remove the word count display (e.g., `~199 words`) from Paper Projects shelf cards.
3. **Vibrant Iconography in My Library (`/library`):**
   - Upgrade the `My Library` header icon badge from dull monochrome stone to brand-accent terracotta (`#c15f3e`).
   - Upgrade document icons in the library table list from plain gray `text-muted` icons to colorful, styled scholarly document badges.
4. **Cosmic Ambient Background Continuity:**
   - Integrate `DashboardAmbientBackground` into the overview pages (`/library` and `/writing` Paper Projects shelf) identically to `/dashboard`.
   - Maintain strict content legibility: table lists and cards must sit on translucent/solid surfaces (`backdrop-blur-md bg-white/90 dark:bg-[#1c1b18]/90`), with background animations staying strictly behind content (`z-0`, `pointer-events-none`).
   - In `/graph`, keep the Cytoscape canvas as the deep space background without conflicting particle noise.

### Non-Goals
- Modifying backend APIs, SQL schemas, or GraphRAG query algorithms.
- Altering the LaTeX editing engine or deep reading PDF canvas logic.

### Anti-Goals
- Background particles obscuring text, table rows, or interactive buttons.
- Slowing down canvas frame rate or causing high CPU/GPU usage with excessive physics calculations.

---

## 3. Approaches Considered & Selected

### Approach A: Flat & Static (Rejected)
Keep backgrounds completely black/flat, without animation or stellar motifs.
*Why dropped:* Leaves the app visually dry, fails the user's desire for a lively, galaxy-like experience, and creates jarring discontinuity with the `/dashboard` hero screen.

### Approach B: Cosmic Knowledge Galaxy (Selected)
- Unified cosmic ambient background with subtle stars and meteors across `/dashboard`, `/library`, and `/writing` shelf.
- Deep Space canvas on `/graph` where the scholarly nodes themselves twinkle and breathe like stars in a celestial network.
- Card and table layers wrapped in clean backdrop-blur surfaces to guarantee 100% legibility.

---

## 4. Component-Level Specifications

### 4.1 Knowledge Graph Workspace (`WikiGraphWorkspaceView.tsx`)
1. **Header Toolbar Structure:**
   - Left side:
     - Badge: `<div className="flex items-center gap-2 px-3 py-1 rounded-xl bg-[#c15f3e]/10 text-[#c15f3e] dark:text-[#dc8d73] font-semibold text-xs border border-[#c15f3e]/20"><Network className="w-3.5 h-3.5" /><span>Knowledge Graph</span><span className="font-mono text-3xs opacity-80">({rawNodes.length})</span></div>`
     - Followed by the Workspace Scope Pill ("Toàn bộ Thư viện").
   - Right side:
     - Single button: `AI Graph Assistant` (with `Sparkles` icon, toggling `isAssistantOpen`).
     - Remove duplicate header `RefreshCw` reload button.
2. **Initial State:**
   - `const [isAssistantOpen, setIsAssistantOpen] = useState(false);` (defaults to closed).
3. **Dropdown Header Typography:**
   - Replace `text-3xs font-semibold uppercase tracking-wider text-muted dark:text-zinc-500 font-sans` with `text-xs font-medium text-muted dark:text-zinc-400 font-sans` (normal case, no forced monospace uppercase).

### 4.2 Knowledge Graph Canvas (`KnowledgeGraphCanvas.tsx`)
1. **Simulation Force Calibration:**
   - Adjust `forceManyBody().strength(-200).distanceMax(600)`.
   - Add gentle positioning pull: `forceX(width / 2).strength(0.04)` and `forceY(height / 2).strength(0.04)`.
   - Prevents isolated nodes from flying thousands of pixels out of view.
2. **Idle Galaxy Twinkle Animation:**
   - In `renderFrame`, calculate a deterministic sine-wave pulse based on `timestamp` and node coordinates: `const pulse = Math.sin(now * 1.8 + n.x * 0.04 + n.y * 0.04) * 0.5 + 0.5;`
   - Render a gentle ambient glow halo around idle nodes: `ctx.arc(n.x, n.y, n.radius + 1.2 + pulse * 2.2, ...);` with `0.15 + pulse * 0.12` alpha.
3. **Graph Metrics Badge (`101 nodes • 178 edges`):**
   - Elevate from faded text to a crisp floating badge with `bg-white/80 dark:bg-[#201e1a]/80 backdrop-blur-md border border-[#e2dcd2] dark:border-[#33302b] px-2.5 py-1 rounded-lg text-xs font-medium text-ink dark:text-zinc-200 shadow-2xs`.
4. **Bottom-Left Node Legend:**
   - When no node is selected:
     - `● Paper (Community Clustered)`
     - `— Citation Connection`
   - When ego spotlight is active:
     - `● Focus Paper (Amber)`
     - `● Prior Works (Cites - Sky Blue)`
     - `● Successors (Cited by - Teal)`

### 4.3 Paper Projects Shelf (`PaperProjectsShelf.tsx`)
1. **Word Count Removal:**
   - Delete `~{wordCount.toLocaleString()} words` from line 255.
2. **Relative Time Typography:**
   - Change `text-3xs text-muted dark:text-zinc-500 font-sans` to clean `text-xs text-muted dark:text-zinc-400 font-sans font-normal`.
3. **Cosmic Background Integration:**
   - Mount `<DashboardAmbientBackground isHero={true} />` at the root of `PaperProjectsShelf.tsx` inside a `relative min-h-screen overflow-hidden` wrapper.
   - Ensure the card grid has `relative z-10` and cards have `backdrop-blur-md bg-white/95 dark:bg-[#1c1b18]/90`.

### 4.4 My Library View (`LibraryWorkspaceView.tsx`)
1. **Header Icon Badge:**
   - Style with terracotta brand color: `bg-[#c15f3e]/15 dark:bg-[#c15f3e]/25 text-[#c15f3e] dark:text-[#dc8d73] border border-[#c15f3e]/30 shadow-2xs`.
2. **Document Table List Icons:**
   - Render document icon inside a stylish colored badge: `w-6 h-6 rounded-md bg-[#c15f3e]/10 dark:bg-[#c15f3e]/20 text-[#c15f3e] dark:text-[#dc8d73] flex items-center justify-center shrink-0`.
3. **Cosmic Background Integration:**
   - Mount `<DashboardAmbientBackground isHero={true} />` at the root of `LibraryWorkspaceView.tsx`.
   - Wrap the main library container and table in `relative z-10 backdrop-blur-md bg-white/90 dark:bg-[#1c1b18]/90`.

---

## 5. Verification & Quality Gates
1. **Gate 1:** `uv run ruff check . && uv run ruff format --check .` (0 errors).
2. **Gate 2:** `uv run pytest` (100% passed).
3. **Gate 3:** `npm --prefix apps/web run test` (All frontend unit tests pass).
4. **Gate 4:** `npm --prefix apps/web run build` (Production Vite build green).
