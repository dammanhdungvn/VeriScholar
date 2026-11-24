import { act, render, screen, within } from "@testing-library/react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { WritingSidebar } from "../components/WritingSidebar";
import { useWritingStore } from "../stores/useWritingStore";
import type { WorkspaceFileNode } from "../types";

vi.mock("../api/draftsApi", () => ({
  draftsApi: {
    listAssets: vi.fn().mockResolvedValue({ items: [], total: 0 }),
    listWorkspaceFiles: vi.fn(),
    getWorkspaceFileContent: vi.fn(),
    getWorkspaceRawBlob: vi.fn(),
    saveWorkspaceFileContent: vi.fn(),
    createWorkspaceFolder: vi.fn(),
    renameWorkspaceEntry: vi.fn(),
    deleteWorkspaceEntry: vi.fn(),
    copyWorkspaceEntry: vi.fn(),
    uploadWorkspaceFile: vi.fn(),
  },
}));

describe("WritingSidebarTreeAlignment", () => {
  const workspaceFiles: WorkspaceFileNode[] = [
    {
      path: "images",
      name: "images",
      type: "directory",
      children: [
        {
          path: "images/main.cpp",
          name: "main.cpp",
          type: "file",
          size: 128,
          is_text: true,
        },
      ],
    },
    {
      path: "main.tex",
      name: "main.tex",
      type: "file",
      size: 256,
      is_text: true,
    },
    {
      path: "references.bib",
      name: "references.bib",
      type: "file",
      size: 64,
      is_text: true,
    },
  ];

  beforeEach(() => {
    vi.clearAllMocks();
    useWritingStore.getState().reset();
    useWritingStore.setState({
      activeDraftId: "draft-align-1",
      workspaceFiles,
      activeSidebarTab: "files",
      isFileTreeOpen: true,
    });
  });

  it("aligns sibling root file icons with sibling root folder icons using a w-3 chevron gutter spacer while indenting folder children", async () => {
    await act(async () => {
      render(<WritingSidebar />);
    });

    // 1. Root folder row renders a w-3 chevron immediately before its w-3.5 folder icon
    const imagesFolderRow = screen.getByTestId("repo-folder-images");
    const folderButton = imagesFolderRow.querySelector("button");
    expect(folderButton).not.toBeNull();
    expect(folderButton).toHaveClass("pl-2", "gap-1.5");

    const folderButtonChildren = Array.from(folderButton!.children);
    const chevronIcon = folderButtonChildren[0];
    const folderIcon = folderButtonChildren[1];
    expect(chevronIcon?.tagName.toLowerCase()).toBe("svg");
    expect(chevronIcon).toHaveClass("w-3", "shrink-0");
    expect(folderIcon?.tagName.toLowerCase()).toBe("svg");
    expect(folderIcon).toHaveClass("w-3.5", "shrink-0");

    // 2. Sibling root files each render [data-testid="file-chevron-spacer"] (w-3 shrink-0)
    // immediately before their file icon, matching folder gutter alignment
    for (const testId of ["file-main-tex", "file-references-bib"] as const) {
      const fileRow = screen.getByTestId(testId);
      expect(fileRow).toHaveClass("pl-2", "gap-1.5");

      const spacer = within(fileRow).getByTestId("file-chevron-spacer");
      expect(spacer).toHaveClass("w-3", "shrink-0");
      expect(spacer).toHaveAttribute("aria-hidden", "true");

      // Spacer must be first child, immediately followed by the file icon SVG
      expect(fileRow.firstElementChild).toBe(spacer);
      const nextEl = spacer.nextElementSibling;
      expect(nextEl?.tagName.toLowerCase()).toBe("svg");
      expect(nextEl).toHaveClass("w-3.5", "shrink-0");
    }

    // 3. Child images/main.cpp lives inside the indented folder subtree container (ml-[14px])
    // and also renders its own chevron gutter spacer before its file icon
    const folderChildrenContainer = screen.getByTestId("folder-children-images");
    expect(folderChildrenContainer).toHaveClass("ml-[14px]");

    const childFileRow = within(folderChildrenContainer).getByTestId("file-images-main-cpp");
    const childSpacer = within(childFileRow).getByTestId("file-chevron-spacer");
    expect(childSpacer).toHaveClass("w-3", "shrink-0");
    expect(childSpacer).toHaveAttribute("aria-hidden", "true");
    expect(childFileRow.firstElementChild).toBe(childSpacer);
    expect(childSpacer.nextElementSibling?.tagName.toLowerCase()).toBe("svg");
  });
});
