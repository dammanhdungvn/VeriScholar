import { render, waitFor } from "@testing-library/react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { MemoryRouter, Routes, Route } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import mermaid from "mermaid";
import { MermaidRenderer } from "../MermaidRenderer";
import { AppLayout } from "@/features/dashboard/components/AppLayout";

vi.mock("mermaid", () => ({
  default: {
    initialize: vi.fn(),
    render: vi.fn(),
  },
}));

describe("Viewport header lock & Mermaid serial queue / clipping fixes", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    document.querySelectorAll("[id^='dmermaid-svg-']").forEach((el) => el.remove());
  });

  it("serializes concurrent Mermaid renders, removes delayed stray #dmermaid-svg-* nodes from document.body after unmount, and configures concrete fontFamily + overflow-safe flowchart padding", async () => {
    let activeRenders = 0;
    let maxConcurrentRenders = 0;

    vi.mocked(mermaid.render).mockImplementation(async (id: string) => {
      activeRenders += 1;
      maxConcurrentRenders = Math.max(maxConcurrentRenders, activeRenders);

      // Simulate Mermaid creating #d<id> asynchronously AFTER component might have unmounted
      await new Promise((r) => setTimeout(r, 20));
      const stray = document.createElement("div");
      stray.id = `d${id}`;
      stray.textContent = "stray offscreen measurement box";
      document.body.appendChild(stray);

      activeRenders -= 1;
      return {
        svg: `<svg id="${id}" viewBox="0 0 500 300"><g class="node"><foreignObject width="160" height="54"><div>Quyết định truy xuất → sinh → tự đánh giá</div></foreignObject></g></svg>`,
        diagramType: "flowchart",
      };
    });

    const { unmount } = render(
      <div>
        <MermaidRenderer chart={"flowchart TD\n  A[\"RAG\"] --> B[\"Truy xuất → sinh\"]"} />
        <MermaidRenderer chart={"flowchart TD\n  C[\"Self-RAG\"] --> D[\"Quyết định truy xuất → sinh → tự đánh giá\"]"} />
        <MermaidRenderer chart={"flowchart TD\n  E[\"GraphRAG\"] --> F[\"Map: trả lời bộ phận → Reduce: tổng hợp\"]"} />
      </div>
    );

    // Unmount early while async renders are still in flight (reproducing Image 1's bottom-left stray box)
    unmount();

    await waitFor(
      () => {
        expect(mermaid.render).toHaveBeenCalledTimes(3);
        expect(document.querySelectorAll("[id^='dmermaid-svg-']")).toHaveLength(0);
      },
      { timeout: 1500 }
    );

    // Renders must execute serially (max concurrency === 1)
    expect(maxConcurrentRenders).toBe(1);

    // Font family must not use unresolved CSS var(--font-sans) during Mermaid layout measurement
    const initArgs = vi.mocked(mermaid.initialize).mock.calls[0]?.[0] as Record<string, unknown>;
    expect(initArgs).toBeDefined();
    expect(String(initArgs.fontFamily)).not.toContain("var(");
    expect(initArgs.flowchart).toEqual(
      expect.objectContaining({
        htmlLabels: true,
      })
    );
  });

  it("locks AppLayout with fixed inset-0 and overflow-clip so programmatic scrollIntoView or body elements can never push workspace headers off-screen", () => {
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    const { container } = render(
      <QueryClientProvider client={qc}>
        <MemoryRouter initialEntries={["/dashboard"]}>
          <Routes>
            <Route element={<AppLayout />}>
              <Route path="/dashboard" element={<div>Workspace Child</div>} />
            </Route>
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>
    );

    const shell = container.firstElementChild as HTMLElement;
    expect(shell.className).toContain("fixed");
    expect(shell.className).toContain("inset-0");
    expect(shell.className).toContain("overflow-clip");

    const main = shell.querySelector("main") as HTMLElement;
    expect(main.className).toContain("overflow-clip");
  });
});
