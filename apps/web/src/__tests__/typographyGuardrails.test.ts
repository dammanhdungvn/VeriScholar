import { describe, it, expect } from "vitest";

interface NodeFsLike {
  readFileSync(path: string, encoding: "utf8"): string;
}

interface NodePathLike {
  join(...paths: string[]): string;
}

function readIndexCss(): string {
  const proc = (
    globalThis as unknown as {
      process?: {
        cwd?: () => string;
        getBuiltinModule?: (id: string) => unknown;
      };
    }
  ).process;
  const fsMod = proc?.getBuiltinModule?.("node:fs") as NodeFsLike | undefined;
  const pathMod = proc?.getBuiltinModule?.("node:path") as NodePathLike | undefined;
  if (!fsMod || !pathMod || !proc?.cwd) {
    throw new Error("node:fs and node:path builtin modules are required to run typography guardrails");
  }
  return fsMod.readFileSync(pathMod.join(proc.cwd(), "src", "index.css"), "utf8");
}

const rawSources = import.meta.glob<string>("../{components,features}/**/*.tsx", {
  query: "?raw",
  import: "default",
  eager: true,
});

function readWebSrc(relPath: string): string {
  const key = `../${relPath}`;
  const content = rawSources[key];
  if (typeof content !== "string") {
    throw new Error(`Missing source file in import.meta.glob: ${key}`);
  }
  return content;
}

describe("Typography Guardrails", () => {
  it("defines --text-2xs and --text-3xs micro-type tokens in index.css @theme", () => {
    const css = readIndexCss();
    const themeMatch = css.match(/@theme\s*\{[\s\S]*?\n\}/);
    expect(themeMatch).not.toBeNull();
    const themeBlock = themeMatch![0];
    expect(themeBlock).toContain("--text-2xs: 0.6875rem;");
    expect(themeBlock).toContain("--text-2xs--line-height: 1rem;");
    expect(themeBlock).toContain("--text-3xs: 0.625rem;");
    expect(themeBlock).toContain("--text-3xs--line-height: 0.875rem;");
  });

  it("forbids font-mono in shared chat chrome, navigation, and workspace UI chrome", () => {
    const guardedFiles = [
      "components/shared/chat/WorkspaceThreadSwitcher.tsx",
      "components/shared/chat/UnifiedAssistantMessageList.tsx",
      "components/shared/chat/UnifiedAssistantComposer.tsx",
      "components/shared/chat/ComposerCommandMenu.tsx",
      "components/shared/chat/FeedbackModal.tsx",
      "components/shared/chat/QuoteChipsBar.tsx",
      "components/shared/chat/AttachmentChipsBar.tsx",
      "features/graph/components/KnowledgeGraphWorkspaceView.tsx",
      "features/graph/components/PaperComparisonModal.tsx",
      "features/library/components/FolderCard.tsx",
      "features/library/components/FolderTreeView.tsx",
      "features/library/components/LibraryWorkspaceView.tsx",
      "features/library/components/KnowledgeSubgraphViewer.tsx",
      "features/library/components/LibraryGraphSidebar.tsx",
      "features/library/components/GraphRagAssistantFab.tsx",
      "features/library/components/PaperInspectionDrawer.tsx",
      "features/library/components/PaperDeltaDrawer.tsx",
      "features/notes/components/NoteCard.tsx",
      "features/notes/components/NotesPanelContainer.tsx",
      "features/notes/components/NotesHubPage.tsx",
      "features/notes/components/CreateNoteDialog.tsx",
      "features/reader/components/ViewportControls.tsx",
      "features/reader/components/ViewportOverflowMenu.tsx",
      "features/reader/components/PdfThumbnailSidebar.tsx",
      "features/reader/components/PdfCanvasViewer.tsx",
      "features/reader/components/DocumentChunksSheet.tsx",
      "features/reader/components/DocumentStructureSheet.tsx",
      "features/sessions/components/SessionsManagerPage.tsx",
      "features/sessions/components/SessionSettingsModal.tsx",
      "features/sessions/components/AddDocumentModal.tsx",
      "features/documents/components/DocumentLibraryModal.tsx",
      "features/documents/components/DocumentUploadModal.tsx",
      "features/documents/components/ParseConfigModal.tsx",
      "features/writing/components/PaperProjectsShelf.tsx",
      "features/writing/components/WritingSidebar.tsx",
      "features/writing/components/WritingPreviewPane.tsx",
      "features/discovery/components/DiscoveryPage.tsx",
      "features/dashboard/components/DashboardChatInputBox.tsx",
      "features/dashboard/components/DashboardChatStreamView.tsx",
      "features/dashboard/components/DocumentGroundedSummaryCard.tsx",
    ];
    for (const rel of guardedFiles) {
      const content = readWebSrc(rel);
      expect(content, `${rel} must not use font-mono on UI chrome`).not.toMatch(/\bfont-mono\b/);
    }
  });

  it("keeps font-mono strictly on code/terminal/editor primitives, not UI badges", () => {
    const markdownRenderer = readWebSrc("components/shared/AcademicMarkdownRenderer.tsx");
    const badgeSnippet =
      markdownRenderer.match(/data-testid="popover-page-badge"[\s\S]{0,200}/)?.[0] ?? "";
    expect(badgeSnippet.length).toBeGreaterThan(0);
    expect(badgeSnippet).toContain("popover-page-badge");
    expect(badgeSnippet).not.toMatch(/\bfont-mono\b/);

    const timeline = readWebSrc("components/shared/chat/ExecutionTimeline.tsx");
    const exploreStart = timeline.indexOf("const renderExploreItem");
    const exploreEnd = timeline.indexOf("\n  return (", exploreStart);
    expect(exploreStart).toBeGreaterThan(-1);
    expect(exploreEnd).toBeGreaterThan(exploreStart);
    const exploreBlock = timeline.slice(exploreStart, exploreEnd);
    expect(exploreBlock).toContain("item.matches_count");
    expect(exploreBlock).not.toMatch(/\bfont-mono\b/);

    const editorPane = readWebSrc("features/writing/components/WritingEditorPane.tsx");
    const tabSnippet = editorPane.match(/data-testid=\{tabTestId\}[\s\S]{0,250}/)?.[0] ?? "";
    expect(tabSnippet).toContain("tabTestId");
    expect(tabSnippet).not.toMatch(/\bfont-mono\b/);

    const imageViewerSnippet =
      editorPane.match(/data-testid="image-asset-viewer"[\s\S]{0,300}/)?.[0] ?? "";
    expect(imageViewerSnippet).toContain("image-asset-viewer");
    expect(imageViewerSnippet).not.toMatch(/\bfont-mono\b/);

    const binaryNoticeSnippet =
      editorPane.match(/data-testid="binary-asset-notice"[\s\S]{0,350}/)?.[0] ?? "";
    expect(binaryNoticeSnippet).toContain("binary-asset-notice");
    expect(binaryNoticeSnippet).not.toMatch(/\bfont-mono\b/);
  });
});
