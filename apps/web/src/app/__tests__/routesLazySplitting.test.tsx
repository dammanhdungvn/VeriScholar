import { Suspense, isValidElement } from "react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, waitFor } from "@testing-library/react";
import { MemoryRouter, useRoutes, type RouteObject } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { appRoutes } from "@/app/routes";
import { draftsApi } from "@/features/writing/api/draftsApi";
import routesSource from "../routes.tsx?raw";
import writingPageSource from "../../features/writing/components/WritingPage.tsx?raw";
import writingHeaderBarSource from "../../features/writing/components/WritingHeaderBar.tsx?raw";
import writingWorkspaceSource from "../../features/writing/components/WritingWorkspace.tsx?raw";
import writingSidebarSource from "../../features/writing/components/WritingSidebar.tsx?raw";
import writingEditorPaneSource from "../../features/writing/components/WritingEditorPane.tsx?raw";
import writingAssistantPaneSource from "../../features/writing/components/WritingAssistantPane.tsx?raw";
import writingPreviewPaneSource from "../../features/writing/components/WritingPreviewPane.tsx?raw";

vi.mock("@/features/dashboard/components/DashboardAmbientBackground", () => ({
  DashboardAmbientBackground: () => <div data-testid="mock-ambient-bg" />,
}));

vi.mock("@/features/reader/components/PdfCanvasViewer", () => ({
  PdfCanvasViewer: () => <div data-testid="mock-pdf-canvas-viewer" />,
}));

vi.mock("@/features/reader/components/AbstractOnlyViewer", () => ({
  AbstractOnlyViewer: () => <div data-testid="mock-abstract-only-viewer" />,
}));

vi.mock("@/features/graph/components/KnowledgeGraphWorkspaceView", () => ({
  KnowledgeGraphWorkspaceView: () => <div data-testid="mock-graph-view" />,
  WikiGraphWorkspaceView: () => <div data-testid="mock-graph-view" />,
}));

function AppRoutesHarness() {
  return useRoutes(appRoutes);
}

function createTestQueryClient() {
  return new QueryClient({
    defaultOptions: {
      queries: { retry: false },
    },
  });
}

function findRouteByPath(routes: RouteObject[], targetPath: string): RouteObject | undefined {
  for (const route of routes) {
    if (route.path === targetPath) {
      return route;
    }
    if (route.children) {
      const found = findRouteByPath(route.children, targetPath);
      if (found) return found;
    }
  }
  return undefined;
}

const LAZY_SYMBOL = Symbol.for("react.lazy");

const HEAVY_ROUTE_PATHS = [
  "/dashboard",
  "/reading/:sessionId",
  "/writing",
  "/writing/:draftId",
  "/graph",
  "/notes",
  "/library",
  "/search",
  "/discovery",
  "/sessions",
  "/profile",
  "/settings",
];

const CONCRETE_ROUTE_URLS = [
  "/dashboard",
  "/reading/sess-test-1",
  "/writing",
  "/writing/draft-test-1",
  "/graph",
  "/notes",
  "/library",
  "/discovery",
  "/sessions",
  "/profile",
  "/settings",
];

const WRITING_COMPONENT_SOURCES: Array<{ filename: string; source: string }> = [
  { filename: "WritingPage.tsx", source: writingPageSource },
  { filename: "WritingHeaderBar.tsx", source: writingHeaderBarSource },
  { filename: "WritingWorkspace.tsx", source: writingWorkspaceSource },
  { filename: "WritingSidebar.tsx", source: writingSidebarSource },
  { filename: "WritingEditorPane.tsx", source: writingEditorPaneSource },
  { filename: "WritingAssistantPane.tsx", source: writingAssistantPaneSource },
  { filename: "WritingPreviewPane.tsx", source: writingPreviewPaneSource },
];

describe("Route lazy splitting & atomic useWritingStore selectors", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.spyOn(draftsApi, "getDraft").mockResolvedValue({
      id: "draft-test-1",
      title: "Test Draft",
      content: "\\documentclass{article}",
      bib_content: "",
      format: "latex",
      version: 1,
      created_at: "2026-11-23T00:00:00Z",
      updated_at: "2026-11-23T00:00:00Z",
    } as never);
    vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue(null);
  });

  it("does not statically import heavy workspace pages at the top level of routes.tsx", () => {
    const staticHeavyPages = [
      "DashboardPage",
      "WritingPage",
      "ProfilePage",
      "SettingsPage",
      "LibraryPage",
      "DiscoveryPage",
      "KnowledgeGraphPage",
      "SessionsManagerPage",
      "NotesHubPage",
    ];

    for (const pageName of staticHeavyPages) {
      const staticImportRegex = new RegExp(`^import\\s+.*\\b${pageName}\\b.*from\\s+`, "m");
      expect(staticImportRegex.test(routesSource)).toBe(false);
    }

    expect(routesSource).toMatch(/\blazy\s*\(/);
    expect(routesSource).toMatch(/\bSuspense\b/);
  });

  it("wraps every heavy workspace route in Suspense around a React.lazy component", () => {
    for (const routePath of HEAVY_ROUTE_PATHS) {
      const route = findRouteByPath(appRoutes, routePath);
      expect(route, `Expected route ${routePath} to exist`).toBeDefined();
      expect(isValidElement(route?.element)).toBe(true);

      const element = route!.element as React.ReactElement<{ children?: React.ReactNode }>;
      expect(element.type, `Route ${routePath} should be wrapped in Suspense`).toBe(Suspense);

      const innerChild = element.props.children;
      expect(
        isValidElement(innerChild),
        `Route ${routePath} Suspense child should be a React element`
      ).toBe(true);
      const lazyType = (innerChild as React.ReactElement).type as { $$typeof?: symbol };
      expect(lazyType.$$typeof, `Route ${routePath} child should be React.lazy`).toBe(LAZY_SYMBOL);
    }
  });

  it("renders Landing route / without suspending or pulling heavy workspace routes", () => {
    const landingRoute = findRouteByPath(appRoutes, "/");
    expect(landingRoute).toBeDefined();
    expect(isValidElement(landingRoute?.element)).toBe(true);
    const landingType = (landingRoute!.element as React.ReactElement).type as { $$typeof?: symbol };
    expect(landingType.$$typeof).not.toBe(LAZY_SYMBOL);

    render(
      <QueryClientProvider client={createTestQueryClient()}>
        <MemoryRouter initialEntries={["/"]}>
          <AppRoutesHarness />
        </MemoryRouter>
      </QueryClientProvider>
    );

    expect(document.body.textContent?.length).toBeGreaterThan(0);
  });

  it("resolves all heavy workspace routes through Suspense inside MemoryRouter without throwing", async () => {
    for (const url of CONCRETE_ROUTE_URLS) {
      const { unmount } = render(
        <QueryClientProvider client={createTestQueryClient()}>
          <MemoryRouter initialEntries={[url]}>
            <AppRoutesHarness />
          </MemoryRouter>
        </QueryClientProvider>
      );

      await waitFor(() => {
        expect(document.body.innerHTML).not.toBe("");
      });
      unmount();
    }
  });

  it("migrates all 7 Writing components away from un-sliced useWritingStore() calls", () => {
    for (const { filename, source } of WRITING_COMPONENT_SOURCES) {
      expect(
        /useWritingStore\(\s*\)/.test(source),
        `${filename} still contains an un-sliced useWritingStore() call`
      ).toBe(false);
      expect(
        source.includes("useShallow"),
        `${filename} should import and use useShallow from zustand/react/shallow`
      ).toBe(true);
    }
  });
});
