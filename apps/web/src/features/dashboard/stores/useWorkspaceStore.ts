import { create } from "zustand";
import type { BoundingBox } from "@/types/api";
import {
  appendQueuedQuote,
  formatReadingQuoteSourceLabel,
  type QueuedQuoteItem,
} from "@/components/shared/chat/QuoteChipsBar";

export type IngestionDocumentStatus =
  | "idle"
  | "uploading"
  | "validating"
  | "parsing"
  | "completed"
  | "error";

export type WorkspaceRightTab = "chat" | "notes" | "summary" | "structure" | "references";

export type ZenMode = "none" | "pdf" | "workspace";

export interface ActiveContextChip {
  text: string;
  pageNumber: number;
  bbox?: BoundingBox | null;
  documentTitle?: string;
  documentId?: string | null;
}

export interface WorkspaceState {
  // Trạng thái phiên
  activeSessionId: string | null;
  isStandby: boolean;

  // Trạng thái tài liệu
  activeDocumentId: string | null;
  documentTitle: string | null;
  documentStatus: IngestionDocumentStatus;
  uploadProgress: number;
  statusStage: string | null;
  errorMessage: string | null;

  // Trạng thái tab điều khiển bên phải
  activeRightTab: WorkspaceRightTab;

  // Module 1 Deep Reader Workspace Layout & Focus Modes
  splitRatio: number; // 35 - 65, default 50
  zenMode: ZenMode;
  activeContextChip: ActiveContextChip | null;
  queuedQuotes: QueuedQuoteItem[];

  // Actions
  initNewStandbyChat: () => void;
  setSession: (sessionId: string | null) => void;
  setDocument: (documentId: string | null, title?: string | null) => void;
  setStatus: (
    status: IngestionDocumentStatus,
    progress: number,
    stage?: string | null
  ) => void;
  setError: (message: string | null) => void;
  setActiveRightTab: (tab: WorkspaceRightTab) => void;
  setSplitRatio: (ratio: number) => void;
  setZenMode: (mode: ZenMode) => void;
  setActiveContextChip: (chip: ActiveContextChip | null) => void;
  addQueuedQuote: (
    quote: Omit<QueuedQuoteItem, "id"> & { id?: string; documentTitle?: string }
  ) => void;
  removeQueuedQuote: (id: string) => void;
  clearQueuedQuotes: () => void;
  resetWorkspace: () => void;
}

const initialState = {
  activeSessionId: null,
  isStandby: true,
  activeDocumentId: null,
  documentTitle: null,
  documentStatus: "idle" as IngestionDocumentStatus,
  uploadProgress: 0,
  statusStage: null,
  errorMessage: null,
  activeRightTab: "chat" as WorkspaceRightTab,
  splitRatio: 50,
  zenMode: "none" as ZenMode,
  activeContextChip: null as ActiveContextChip | null,
  queuedQuotes: [] as QueuedQuoteItem[],
};

function toActiveContextChip(
  quote: QueuedQuoteItem | undefined,
  explicitDocTitle?: string | null
): ActiveContextChip | null {
  if (!quote) return null;
  const fallbackTitle = quote.sourceLabel.split(" · p.")[0]?.trim() || undefined;
  return {
    text: quote.text,
    pageNumber: quote.pageNumber ?? 1,
    bbox: quote.bbox ?? null,
    documentTitle: explicitDocTitle ?? fallbackTitle,
    documentId: quote.documentId ?? null,
  };
}

export const MIN_SPLIT_RATIO = 35;
export const MAX_SPLIT_RATIO = 65;
export const DEFAULT_SPLIT_RATIO = 50;
export const MIN_PDF_PANEL_WIDTH_PX = 320;
export const MIN_CHAT_PANEL_WIDTH_PX = 320;

export const useWorkspaceStore = create<WorkspaceState>((set) => ({
  ...initialState,

  initNewStandbyChat: () =>
    set({
      ...initialState,
    }),

  setSession: (activeSessionId) => set({ activeSessionId }),

  setDocument: (activeDocumentId, documentTitle = null) =>
    set({ activeDocumentId, documentTitle }),

  setStatus: (documentStatus, uploadProgress, statusStage = null) =>
    set((state) => ({
      documentStatus,
      uploadProgress,
      statusStage: statusStage ?? state.statusStage,
      isStandby: documentStatus === "completed" ? false : state.isStandby,
    })),

  setError: (errorMessage) =>
    set({
      documentStatus: "error",
      errorMessage,
    }),

  setActiveRightTab: (activeRightTab) => set({ activeRightTab }),

  setSplitRatio: (splitRatio) =>
    set({
      splitRatio: Math.max(
        MIN_SPLIT_RATIO,
        Math.min(MAX_SPLIT_RATIO, Math.round(splitRatio * 10) / 10)
      ),
    }),

  setZenMode: (zenMode) => set({ zenMode }),

  setActiveContextChip: (activeContextChip) =>
    set(() => {
      if (!activeContextChip) {
        return { activeContextChip: null, queuedQuotes: [] };
      }
      const converted: QueuedQuoteItem = {
        id: `quote-ctx-${Date.now()}`,
        text: activeContextChip.text,
        sourceLabel: formatReadingQuoteSourceLabel(
          activeContextChip.documentTitle,
          activeContextChip.pageNumber
        ),
        documentId: activeContextChip.documentId ?? null,
        pageNumber: activeContextChip.pageNumber,
        bbox: activeContextChip.bbox ?? null,
      };
      return {
        activeContextChip,
        queuedQuotes: [converted],
      };
    }),

  addQueuedQuote: (quote) =>
    set((state) => {
      const { documentTitle: explicitTitle, ...quoteFields } = quote;
      const nextQuotes = appendQueuedQuote(state.queuedQuotes, quoteFields);
      const isFirstQuote = state.queuedQuotes.length === 0 && nextQuotes.length > 0;
      const nextActiveChip = isFirstQuote
        ? toActiveContextChip(nextQuotes[0], explicitTitle)
        : state.activeContextChip ?? toActiveContextChip(nextQuotes[0], explicitTitle);
      return {
        queuedQuotes: nextQuotes,
        activeContextChip: nextActiveChip,
      };
    }),

  removeQueuedQuote: (id) =>
    set((state) => {
      const nextQuotes = state.queuedQuotes.filter((q) => q.id !== id);
      const removedFirst =
        state.queuedQuotes.length > 0 && state.queuedQuotes[0].id === id;
      const nextActiveChip =
        nextQuotes.length === 0
          ? null
          : removedFirst || !state.activeContextChip
          ? toActiveContextChip(nextQuotes[0])
          : state.activeContextChip;
      return {
        queuedQuotes: nextQuotes,
        activeContextChip: nextActiveChip,
      };
    }),

  clearQueuedQuotes: () =>
    set({
      queuedQuotes: [],
      activeContextChip: null,
    }),

  resetWorkspace: () =>
    set({
      ...initialState,
    }),
}));

if (typeof window !== "undefined") {
  (window as unknown as { __workspaceStore: typeof useWorkspaceStore }).__workspaceStore =
    useWorkspaceStore;
}
