import { create } from "zustand";

export interface WikiGraphState {
  activeThreadId: string | null;
  pendingAssistantPrompt: string | null;
  selectedFolderId: string | null;
  includeSubfolders: boolean;
  activeWikiSlug: string | null;
  selectedNodeId: string | null;
  setActiveThreadId: (threadId: string | null) => void;
  setPendingAssistantPrompt: (prompt: string | null) => void;
  setSelectedFolderId: (folderId: string | null) => void;
  setIncludeSubfolders: (includeSubfolders: boolean) => void;
  setActiveWikiSlug: (slug: string | null) => void;
  setSelectedNodeId: (nodeId: string | null) => void;
  reset: () => void;
}

export const useWikiGraphStore = create<WikiGraphState>((set) => ({
  activeThreadId: null,
  pendingAssistantPrompt: null,
  selectedFolderId: null,
  includeSubfolders: true,
  activeWikiSlug: null,
  selectedNodeId: null,

  setActiveThreadId: (activeThreadId) => set({ activeThreadId }),
  setPendingAssistantPrompt: (pendingAssistantPrompt) => set({ pendingAssistantPrompt }),
  setSelectedFolderId: (selectedFolderId) =>
    set({
      selectedFolderId,
      activeWikiSlug: null,
      selectedNodeId: null,
    }),
  setIncludeSubfolders: (includeSubfolders) => set({ includeSubfolders }),
  setActiveWikiSlug: (activeWikiSlug) => set({ activeWikiSlug }),
  setSelectedNodeId: (selectedNodeId) => set({ selectedNodeId }),
  reset: () =>
    set({
      activeThreadId: null,
      pendingAssistantPrompt: null,
      selectedFolderId: null,
      includeSubfolders: true,
      activeWikiSlug: null,
      selectedNodeId: null,
    }),
}));
