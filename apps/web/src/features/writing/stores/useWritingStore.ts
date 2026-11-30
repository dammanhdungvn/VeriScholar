import { create } from "zustand";
import type {
  Draft,
  WorkspaceMode,
  CompileDraftResponse,
  WorkspaceFileNode,
} from "../types";
import { draftsApi } from "../api/draftsApi";
import { normalizeWorkspaceTree } from "../lib/workspaceTreeUtils";
import {
  appendQueuedQuote,
  type QueuedQuoteItem,
} from "@/components/shared/chat/QuoteChipsBar";

interface WritingState {
  activeDraftId?: string;
  activeThreadId: string | null;
  draft: Draft | null;
  editorContent: string;
  editorBibContent: string;
  activeFile: string;
  openFiles: string[];
  workspaceFiles: WorkspaceFileNode[];
  fileContents: Record<string, string>;
  dirtyFiles: Record<string, boolean>;
  diskModifiedFiles: Record<string, boolean>;
  pendingScrollTarget: { path: string; line: number; nonce: number } | null;
  activeHighlightBox: {
    page: number;
    x: number;
    y: number;
    width: number;
    height: number;
  } | null;
  executionBadges: string[];
  editorTitle: string;
  workspaceMode: WorkspaceMode;
  isDirty: boolean;
  isSaving: boolean;
  isCompiling: boolean;
  lastCompileResult: CompileDraftResponse | null;
  activeBoundingBoxes: number[][]; // [[x0, y0, x1, y1, page], ...]
  activePage: number;
  previewPdfBlobUrl: string | null;
  assistantPrompt: string;
  queuedQuotes: QueuedQuoteItem[];
  isAssisting: boolean;
  selectionRange: { start: number; end: number } | null;
  isAssetModalOpen: boolean;
  assetModalTargetDir: string;
  assetsVersion: number;
  isFileTreeOpen: boolean;
  activeSidebarTab: "files" | "outline";
  mobileActiveTab: "editor" | "preview" | "assistant";

  // Actions
  toggleFileTree: () => void;
  setFileTreeOpen: (open: boolean) => void;
  setActiveSidebarTab: (tab: "files" | "outline") => void;
  setMobileActiveTab: (tab: "editor" | "preview" | "assistant") => void;
  bumpAssetsVersion: () => void;
  setActiveThreadId: (threadId: string | null) => void;
  setDraft: (draft: Draft, options?: { preserveThreadId?: string | null }) => void;
  syncDraftVersion: (version?: number) => void;
  setEditorContent: (content: string) => void;
  setEditorBibContent: (bibContent: string) => void;
  setActiveFile: (file: string) => void;
  openFile: (file: string) => void;
  closeFile: (file: string) => void;
  setWorkspaceFiles: (files: WorkspaceFileNode[]) => void;
  fetchWorkspaceFiles: (draftId?: string) => Promise<void>;
  openWorkspaceFile: (path: string, line?: number) => Promise<void>;
  closeWorkspaceTab: (path: string) => void;
  setWorkspaceFileContent: (path: string, content: string) => void;
  reloadWorkspaceFileFromDisk: (draftId: string, path: string) => Promise<void>;
  keepLocalWorkspaceFile: (path: string) => void;
  deleteWorkspaceFile: (path: string) => void;
  renameWorkspaceFile: (oldPath: string, newPath: string) => void;
  applyWorkspaceSync: (
    draftIdOrSync:
      | string
      | {
          created_files?: string[];
          updated_files?: string[];
          deleted_files?: string[];
        },
    maybeSync?: {
      created_files?: string[];
      updated_files?: string[];
      deleted_files?: string[];
    }
  ) => Promise<void>;
  clearPendingScrollTarget: () => void;
  setActiveHighlightBox: (
    box: {
      page: number;
      x: number;
      y: number;
      width: number;
      height: number;
    } | null
  ) => void;
  setExecutionBadges: (badges: string[]) => void;
  addExecutionBadge: (badge: string) => void;
  setEditorTitle: (title: string) => void;
  setWorkspaceMode: (mode: WorkspaceMode) => void;
  setActiveBoundingBoxes: (boxes: number[][], page?: number) => void;
  setCompileResult: (result: CompileDraftResponse | null) => void;
  setPreviewPdfBlobUrl: (url: string | null) => void;
  setSaving: (saving: boolean) => void;
  setCompiling: (compiling: boolean) => void;
  setAssistantPrompt: (prompt: string) => void;
  addQueuedQuote: (
    quote: Omit<QueuedQuoteItem, "id"> & { id?: string }
  ) => void;
  removeQueuedQuote: (id: string) => void;
  clearQueuedQuotes: () => void;
  setSelectionRange: (range: { start: number; end: number } | null) => void;
  setAssisting: (assisting: boolean) => void;
  openAssetModal: (targetDir?: string) => void;
  closeAssetModal: () => void;
  markSaved: (updatedDraft: Draft) => void;
  reset: () => void;
}

const DEFAULT_LATEX_CONTENT = `\\documentclass{article}
\\usepackage{amsmath}
\\usepackage{graphicx}

\\title{VeriScholar Academic Paper}
\\author{Research Team}
\\date{\\today}

\\begin{document}

\\maketitle

\\begin{abstract}
This paper presents a grounded study on verified academic claims and reproducible literature synthesis.
\\end{abstract}

\\section{Introduction}
Recent developments in transformer architectures have advanced natural language understanding.
As demonstrated by \\cite{vaswani2017attention}, the self-attention mechanism enables fast sequence modeling.

\\section{Related Work}
Previous methods relied heavily on recurrent networks, which suffered from sequential computation bottlenecks.

\\section{Methodology}
We evaluate factual consistency through Search-Augmented Factuality Evaluation (SAFE).

\\section{Conclusion}
Verifiable evidence grounding improves research synthesis fidelity.

\\bibliographystyle{plain}
\\bibliography{references}

\\end{document}
`;

const DEFAULT_BIB_CONTENT = `@article{vaswani2017attention,
  title={Attention is all you need},
  author={Vaswani, Ashish and Shazeer, Noam and Parmar, Niki and Uszkoreit, Jakob and Jones, Llion and Gomez, Aidan N and Kaiser, {\\L}ukasz and Polosukhin, Illia},
  journal={Advances in Neural Information Processing Systems},
  volume={30},
  year={2017}
}
`;

let scrollNonce = 0;

export const useWritingStore = create<WritingState>((set, get) => ({
  activeDraftId: undefined,
  activeThreadId: null,
  draft: null,
  editorContent: DEFAULT_LATEX_CONTENT,
  editorBibContent: DEFAULT_BIB_CONTENT,
  activeFile: "main.tex",
  openFiles: ["main.tex", "references.bib"],
  workspaceFiles: [],
  fileContents: {
    "main.tex": DEFAULT_LATEX_CONTENT,
    "references.bib": DEFAULT_BIB_CONTENT,
  },
  dirtyFiles: {},
  diskModifiedFiles: {},
  pendingScrollTarget: null,
  activeHighlightBox: null,
  executionBadges: [],
  editorTitle: "Untitled Draft",
  workspaceMode: "dual-code",
  isDirty: false,
  isSaving: false,
  isCompiling: false,
  lastCompileResult: null,
  activeBoundingBoxes: [],
  activePage: 1,
  previewPdfBlobUrl: null,
  assistantPrompt: "",
  queuedQuotes: [],
  isAssisting: false,
  selectionRange: null,
  isAssetModalOpen: false,
  assetModalTargetDir: "",
  assetsVersion: 0,
  isFileTreeOpen: true,
  activeSidebarTab: "files",
  mobileActiveTab: "editor",

  bumpAssetsVersion: () =>
    set((state) => ({ assetsVersion: state.assetsVersion + 1 })),

  toggleFileTree: () =>
    set((state) => ({ isFileTreeOpen: !state.isFileTreeOpen })),

  setFileTreeOpen: (isFileTreeOpen) => set({ isFileTreeOpen }),

  setActiveSidebarTab: (activeSidebarTab) => set({ activeSidebarTab }),

  setMobileActiveTab: (mobileActiveTab) => set({ mobileActiveTab }),

  setActiveThreadId: (activeThreadId) => set({ activeThreadId }),

  syncDraftVersion: (version) =>
    set((state) => {
      if (typeof version !== "number" || !state.draft) return {};
      if (state.draft.version === version) return {};
      return {
        draft: {
          ...state.draft,
          version,
        },
      };
    }),

  setDraft: (draft, options) =>
    set((state) => {
      const isDifferentDraft = state.activeDraftId !== draft.id;
      const mainContent = draft.content;
      const bibContent = draft.bib_content || DEFAULT_BIB_CONTENT;
      const nextThreadId =
        options?.preserveThreadId !== undefined
          ? options.preserveThreadId
          : isDifferentDraft
          ? null
          : state.activeThreadId;
      return {
        activeDraftId: draft.id,
        activeThreadId: nextThreadId,
        draft,
        editorContent: mainContent,
        editorBibContent: bibContent,
        fileContents: isDifferentDraft
          ? {
              "main.tex": mainContent,
              "references.bib": bibContent,
            }
          : {
              ...state.fileContents,
              "main.tex": mainContent,
              "references.bib": bibContent,
            },
        workspaceFiles: isDifferentDraft ? [] : state.workspaceFiles,
        activeFile: isDifferentDraft ? "main.tex" : state.activeFile,
        openFiles: isDifferentDraft ? ["main.tex", "references.bib"] : state.openFiles,
        dirtyFiles: isDifferentDraft ? {} : state.dirtyFiles,
        diskModifiedFiles: isDifferentDraft ? {} : state.diskModifiedFiles,
        pendingScrollTarget: isDifferentDraft ? null : state.pendingScrollTarget,
        editorTitle: draft.title,
        activeHighlightBox: null,
        executionBadges: [],
        queuedQuotes: isDifferentDraft ? [] : state.queuedQuotes,
        isDirty: isDifferentDraft ? false : state.isDirty,
      };
    }),

  setEditorContent: (editorContent) =>
    set((state) => ({
      editorContent,
      fileContents: {
        ...state.fileContents,
        "main.tex": editorContent,
      },
      dirtyFiles: {
        ...state.dirtyFiles,
        "main.tex": true,
      },
      isDirty: true,
    })),

  setEditorBibContent: (editorBibContent) =>
    set((state) => ({
      editorBibContent,
      fileContents: {
        ...state.fileContents,
        "references.bib": editorBibContent,
      },
      dirtyFiles: {
        ...state.dirtyFiles,
        "references.bib": true,
      },
      isDirty: true,
    })),

  setActiveFile: (activeFile) => {
    set((state) => ({
      activeFile,
      openFiles: state.openFiles.includes(activeFile)
        ? state.openFiles
        : [...state.openFiles, activeFile],
    }));

    // If file content not cached and draftId exists, fetch it
    const state = get();
    if (
      state.fileContents[activeFile] === undefined &&
      activeFile !== "main.tex" &&
      activeFile !== "references.bib"
    ) {
      const draftId = state.activeDraftId;
      if (draftId && draftsApi.getWorkspaceFileContent) {
        draftsApi
          .getWorkspaceFileContent(draftId, activeFile)
          .then((res) => {
            if (res && res.content !== undefined) {
              set((s) => ({
                fileContents: {
                  ...s.fileContents,
                  [activeFile]: res.content,
                },
              }));
            }
          })
          .catch(() => {});
      }
    }
  },

  openFile: (file) => {
    get().setActiveFile(file);
  },

  closeFile: (file) => {
    get().closeWorkspaceTab(file);
  },

  setWorkspaceFiles: (workspaceFiles) =>
    set({ workspaceFiles: normalizeWorkspaceTree(workspaceFiles) }),

  fetchWorkspaceFiles: async (draftId?: string) => {
    const targetId = draftId || get().activeDraftId;
    if (!targetId || !draftsApi.listWorkspaceFiles) return;
    try {
      const files = await draftsApi.listWorkspaceFiles(targetId);
      if (files) {
        set({ workspaceFiles: normalizeWorkspaceTree(files) });
      }
    } catch {
      // ignore
    }
  },

  openWorkspaceFile: async (path: string, line?: number) => {
    const state = get();
    const nextOpenFiles = state.openFiles.includes(path)
      ? state.openFiles
      : [...state.openFiles, path];

    const pendingScrollTarget =
      line !== undefined
        ? { path, line, nonce: ++scrollNonce }
        : state.pendingScrollTarget;

    set({
      activeFile: path,
      openFiles: nextOpenFiles,
      pendingScrollTarget,
    });

    const isBinaryOrImage =
      /\.(png|jpg|jpeg|webp|gif|svg|pdf|eps|zip|tar|gz|bin|exe|dll|so|dylib|pb|onnx|pt|pth|pkl|h5)$/i.test(
        path
      );

    if (
      !isBinaryOrImage &&
      get().fileContents[path] === undefined &&
      path !== "main.tex" &&
      path !== "references.bib"
    ) {
      const draftId = get().activeDraftId;
      if (draftId && draftsApi.getWorkspaceFileContent) {
        try {
          const fileData = await draftsApi.getWorkspaceFileContent(draftId, path);
          if (fileData && fileData.content !== undefined) {
            set((s) => ({
              fileContents: {
                ...s.fileContents,
                [path]: fileData.content,
              },
            }));
          }
        } catch {
          // ignore
        }
      }
    }
  },

  closeWorkspaceTab: (path: string) => {
    set((state) => {
      const remaining = state.openFiles.filter((f) => f !== path);
      const nextActive =
        state.activeFile === path ? remaining[0] || "main.tex" : state.activeFile;
      return {
        openFiles: remaining.length > 0 ? remaining : ["main.tex"],
        activeFile: nextActive,
      };
    });
  },

  setWorkspaceFileContent: (path: string, content: string) => {
    set((state) => {
      const newDirtyFiles = { ...state.dirtyFiles, [path]: true };
      const updates: Partial<WritingState> = {
        fileContents: {
          ...state.fileContents,
          [path]: content,
        },
        dirtyFiles: newDirtyFiles,
        isDirty: true,
      };
      if (path === "main.tex") {
        updates.editorContent = content;
      } else if (path === "references.bib") {
        updates.editorBibContent = content;
      }
      return updates;
    });
  },

  reloadWorkspaceFileFromDisk: async (draftId: string, path: string) => {
    const targetId = draftId || get().activeDraftId;
    if (!targetId || !draftsApi.getWorkspaceFileContent) return;
    try {
      const res = await draftsApi.getWorkspaceFileContent(targetId, path);
      if (res && res.content !== undefined) {
        set((state) => {
          const nextDirtyFiles = { ...state.dirtyFiles };
          delete nextDirtyFiles[path];
          const nextDiskModified = { ...state.diskModifiedFiles };
          delete nextDiskModified[path];

          const updates: Partial<WritingState> = {
            fileContents: {
              ...state.fileContents,
              [path]: res.content,
            },
            dirtyFiles: nextDirtyFiles,
            diskModifiedFiles: nextDiskModified,
            isDirty: Object.values(nextDirtyFiles).some(Boolean),
          };
          if (path === "main.tex") {
            updates.editorContent = res.content;
          } else if (path === "references.bib") {
            updates.editorBibContent = res.content;
          }
          return updates;
        });
      }
    } catch {
      // ignore
    }
  },

  keepLocalWorkspaceFile: (path: string) => {
    set((state) => {
      const nextDiskModified = { ...state.diskModifiedFiles };
      delete nextDiskModified[path];
      return { diskModifiedFiles: nextDiskModified };
    });
  },

  deleteWorkspaceFile: (path: string) => {
    set((state) => {
      const matchPrefix = path.endsWith("/") ? path : path + "/";
      const matches = (p: string) => p === path || p.startsWith(matchPrefix);

      const nextOpenFiles = state.openFiles.filter((f) => !matches(f));
      const remainingOpen = nextOpenFiles.length > 0 ? nextOpenFiles : ["main.tex"];
      const nextActive = matches(state.activeFile)
        ? remainingOpen[0] || "main.tex"
        : state.activeFile;

      const nextFileContents = { ...state.fileContents };
      const nextDirtyFiles = { ...state.dirtyFiles };
      const nextDiskModified = { ...state.diskModifiedFiles };

      for (const key of Object.keys(state.fileContents)) {
        if (matches(key)) {
          delete nextFileContents[key];
        }
      }
      for (const key of Object.keys(state.dirtyFiles)) {
        if (matches(key)) {
          delete nextDirtyFiles[key];
        }
      }
      for (const key of Object.keys(state.diskModifiedFiles)) {
        if (matches(key)) {
          delete nextDiskModified[key];
        }
      }

      return {
        openFiles: remainingOpen,
        activeFile: nextActive,
        fileContents: nextFileContents,
        dirtyFiles: nextDirtyFiles,
        diskModifiedFiles: nextDiskModified,
        isDirty: Object.values(nextDirtyFiles).some(Boolean),
      };
    });
  },

  renameWorkspaceFile: (oldPath: string, newPath: string) => {
    set((state) => {
      const oldPrefix = oldPath.endsWith("/") ? oldPath : oldPath + "/";
      const newPrefix = newPath.endsWith("/") ? newPath : newPath + "/";
      const matches = (p: string) => p === oldPath || p.startsWith(oldPrefix);
      const remap = (p: string) =>
        p === oldPath ? newPath : newPrefix + p.slice(oldPrefix.length);

      const nextOpenFiles = state.openFiles.map((f) => (matches(f) ? remap(f) : f));
      const nextActive = matches(state.activeFile) ? remap(state.activeFile) : state.activeFile;

      const nextFileContents = { ...state.fileContents };
      const nextDirtyFiles = { ...state.dirtyFiles };
      const nextDiskModified = { ...state.diskModifiedFiles };

      for (const key of Object.keys(state.fileContents)) {
        if (matches(key)) {
          const remapped = remap(key);
          nextFileContents[remapped] = nextFileContents[key];
          delete nextFileContents[key];
        }
      }
      for (const key of Object.keys(state.dirtyFiles)) {
        if (matches(key)) {
          const remapped = remap(key);
          nextDirtyFiles[remapped] = nextDirtyFiles[key];
          delete nextDirtyFiles[key];
        }
      }
      for (const key of Object.keys(state.diskModifiedFiles)) {
        if (matches(key)) {
          const remapped = remap(key);
          nextDiskModified[remapped] = nextDiskModified[key];
          delete nextDiskModified[key];
        }
      }

      const updates: Partial<WritingState> = {
        openFiles: nextOpenFiles,
        activeFile: nextActive,
        fileContents: nextFileContents,
        dirtyFiles: nextDirtyFiles,
        diskModifiedFiles: nextDiskModified,
        isDirty: Object.values(nextDirtyFiles).some(Boolean),
      };
      if (nextFileContents["main.tex"] !== undefined) {
        updates.editorContent = nextFileContents["main.tex"];
      }
      if (nextFileContents["references.bib"] !== undefined) {
        updates.editorBibContent = nextFileContents["references.bib"];
      }
      return updates;
    });
  },

  applyWorkspaceSync: async (
    draftIdOrSync:
      | string
      | {
          created_files?: string[];
          updated_files?: string[];
          deleted_files?: string[];
        },
    maybeSync?: {
      created_files?: string[];
      updated_files?: string[];
      deleted_files?: string[];
    }
  ) => {
    const draftId =
      typeof draftIdOrSync === "string" ? draftIdOrSync : get().activeDraftId;
    const sync =
      (typeof draftIdOrSync === "object" ? draftIdOrSync : maybeSync) || {};
    const { updated_files = [], deleted_files = [] } = sync;

    // Refresh workspace file tree if draftId exists
    if (draftId && draftsApi.listWorkspaceFiles) {
      try {
        const files = await draftsApi.listWorkspaceFiles(draftId);
        if (files) set({ workspaceFiles: normalizeWorkspaceTree(files) });
      } catch {
        // ignore
      }
    }

    // Handle deleted files
    if (deleted_files.length > 0) {
      set((state) => {
        const nextOpenFiles = state.openFiles.filter(
          (f) => !deleted_files.includes(f)
        );
        const remainingOpen = nextOpenFiles.length > 0 ? nextOpenFiles : ["main.tex"];
        const nextActive = deleted_files.includes(state.activeFile)
          ? remainingOpen[0] || "main.tex"
          : state.activeFile;

        const nextFileContents = { ...state.fileContents };
        const nextDirtyFiles = { ...state.dirtyFiles };
        const nextDiskModified = { ...state.diskModifiedFiles };
        for (const delPath of deleted_files) {
          delete nextFileContents[delPath];
          delete nextDirtyFiles[delPath];
          delete nextDiskModified[delPath];
        }

        return {
          openFiles: remainingOpen,
          activeFile: nextActive,
          fileContents: nextFileContents,
          dirtyFiles: nextDirtyFiles,
          diskModifiedFiles: nextDiskModified,
          isDirty: Object.values(nextDirtyFiles).some(Boolean),
        };
      });
    }

    // Handle updated files
    for (const updatedPath of updated_files) {
      const state = get();
      const isFileDirty = Boolean(state.dirtyFiles[updatedPath]);
      if (isFileDirty) {
        // Unsaved local edits: preserve local content and mark diskModifiedFiles = true
        set((s) => ({
          diskModifiedFiles: {
            ...s.diskModifiedFiles,
            [updatedPath]: true,
          },
        }));
      } else {
        // Clean tab: if it's open, reload from disk automatically
        if (
          state.openFiles.includes(updatedPath) &&
          draftId &&
          draftsApi.getWorkspaceFileContent
        ) {
          try {
            const res = await draftsApi.getWorkspaceFileContent(draftId, updatedPath);
            if (res && res.content !== undefined) {
              set((s) => {
                const nextContents = {
                  ...s.fileContents,
                  [updatedPath]: res.content,
                };
                const nextDiskModified = { ...s.diskModifiedFiles };
                delete nextDiskModified[updatedPath];

                const updates: Partial<WritingState> = {
                  fileContents: nextContents,
                  diskModifiedFiles: nextDiskModified,
                };
                if (updatedPath === "main.tex") {
                  updates.editorContent = res.content;
                } else if (updatedPath === "references.bib") {
                  updates.editorBibContent = res.content;
                }
                return updates;
              });
            }
          } catch {
            // ignore
          }
        } else if (!state.openFiles.includes(updatedPath)) {
          // Closed clean file: purge cached content so next openWorkspaceFile fetches fresh disk content
          set((s) => {
            const nextContents = { ...s.fileContents };
            delete nextContents[updatedPath];
            return { fileContents: nextContents };
          });
        }
      }
    }
  },

  clearPendingScrollTarget: () => set({ pendingScrollTarget: null }),

  setActiveHighlightBox: (activeHighlightBox) => set({ activeHighlightBox }),

  setExecutionBadges: (executionBadges) => set({ executionBadges }),

  addExecutionBadge: (badge) =>
    set((state) => ({
      executionBadges: state.executionBadges.includes(badge)
        ? state.executionBadges
        : [...state.executionBadges, badge],
    })),

  setEditorTitle: (editorTitle) =>
    set({
      editorTitle,
      isDirty: true,
    }),

  setWorkspaceMode: (workspaceMode) => set({ workspaceMode }),

  setActiveBoundingBoxes: (activeBoundingBoxes, page) =>
    set((state) => ({
      activeBoundingBoxes,
      activePage: page !== undefined ? page : state.activePage,
    })),

  setCompileResult: (lastCompileResult) => set({ lastCompileResult }),

  setPreviewPdfBlobUrl: (previewPdfBlobUrl) => set({ previewPdfBlobUrl }),

  setSaving: (isSaving) => set({ isSaving }),

  setCompiling: (isCompiling) => set({ isCompiling }),

  setAssistantPrompt: (assistantPrompt) => set({ assistantPrompt }),

  addQueuedQuote: (quote) =>
    set((state) => ({
      queuedQuotes: appendQueuedQuote(state.queuedQuotes, quote),
    })),

  removeQueuedQuote: (id) =>
    set((state) => ({
      queuedQuotes: state.queuedQuotes.filter((q) => q.id !== id),
    })),

  clearQueuedQuotes: () => set({ queuedQuotes: [] }),

  setSelectionRange: (selectionRange) => set({ selectionRange }),

  setAssisting: (isAssisting) => set({ isAssisting }),

  openAssetModal: (targetDir?: string) =>
    set({
      isAssetModalOpen: true,
      assetModalTargetDir: (targetDir ?? "").trim().replace(/^\/+|\/+$/g, ""),
    }),

  closeAssetModal: () => set({ isAssetModalOpen: false, assetModalTargetDir: "" }),

  markSaved: (updatedDraft) =>
    set((state) => {
      const nextDirtyFiles = { ...state.dirtyFiles };

      const currentMain = state.fileContents["main.tex"] ?? state.editorContent;
      const isMainUnchanged = currentMain === updatedDraft.content;
      if (isMainUnchanged) {
        delete nextDirtyFiles["main.tex"];
      }

      const currentBib =
        state.fileContents["references.bib"] ?? state.editorBibContent;
      const updatedBib = updatedDraft.bib_content ?? "";
      const isBibUnchanged = currentBib === updatedBib;
      if (isBibUnchanged) {
        delete nextDirtyFiles["references.bib"];
      }

      const nextFileContents: Record<string, string> = {
        ...state.fileContents,
      };
      if (isMainUnchanged) {
        nextFileContents["main.tex"] = updatedDraft.content;
      }
      const hasRootBib = "references.bib" in state.fileContents;
      if (
        isBibUnchanged &&
        updatedDraft.bib_content !== undefined &&
        updatedDraft.bib_content !== null &&
        (updatedDraft.bib_content !== "" || hasRootBib)
      ) {
        nextFileContents["references.bib"] = updatedDraft.bib_content;
      }

      return {
        draft: updatedDraft,
        activeDraftId: updatedDraft.id,
        editorTitle: updatedDraft.title,
        editorContent: isMainUnchanged ? updatedDraft.content : state.editorContent,
        editorBibContent: isBibUnchanged
          ? (updatedDraft.bib_content ?? state.editorBibContent)
          : state.editorBibContent,
        fileContents: nextFileContents,
        dirtyFiles: nextDirtyFiles,
        isDirty: Object.values(nextDirtyFiles).some(Boolean),
        isSaving: false,
      };
    }),

  reset: () =>
    set({
      activeDraftId: undefined,
      activeThreadId: null,
      draft: null,
      editorContent: DEFAULT_LATEX_CONTENT,
      editorBibContent: DEFAULT_BIB_CONTENT,
      activeFile: "main.tex",
      openFiles: ["main.tex", "references.bib"],
      workspaceFiles: [],
      fileContents: {
        "main.tex": DEFAULT_LATEX_CONTENT,
        "references.bib": DEFAULT_BIB_CONTENT,
      },
      dirtyFiles: {},
      diskModifiedFiles: {},
      pendingScrollTarget: null,
      activeHighlightBox: null,
      executionBadges: [],
      editorTitle: "Untitled Draft",
      workspaceMode: "dual-code",
      isDirty: false,
      isSaving: false,
      isCompiling: false,
      lastCompileResult: null,
      activeBoundingBoxes: [],
      activePage: 1,
      previewPdfBlobUrl: null,
      assistantPrompt: "",
      queuedQuotes: [],
      isAssisting: false,
      selectionRange: null,
      isAssetModalOpen: false,
      assetModalTargetDir: "",
      assetsVersion: 0,
      isFileTreeOpen: true,
      activeSidebarTab: "files",
      mobileActiveTab: "editor",
    }),
}));
