import { create } from "zustand";

export interface KnowledgeGraphState {
  activeThreadId: string | null;
  pendingAssistantPrompt: string | null;
  selectedFolderId: string | null;
  includeSubfolders: boolean;
  selectedNodeId: string | null;
  setActiveThreadId: (threadId: string | null) => void;
  setPendingAssistantPrompt: (prompt: string | null) => void;
  setSelectedFolderId: (folderId: string | null) => void;
  setIncludeSubfolders: (includeSubfolders: boolean) => void;
  setSelectedNodeId: (nodeId: string | null) => void;
  reset: () => void;
}

export type WikiGraphState = KnowledgeGraphState;

export const useKnowledgeGraphStore = create<KnowledgeGraphState>((set) => ({
  activeThreadId: null,
  pendingAssistantPrompt: null,
  selectedFolderId: null,
  includeSubfolders: false,
  selectedNodeId: null,

  setActiveThreadId: (activeThreadId) => set({ activeThreadId }),
  setPendingAssistantPrompt: (pendingAssistantPrompt) => set({ pendingAssistantPrompt }),
  setSelectedFolderId: (selectedFolderId) =>
    set({
      selectedFolderId,
      selectedNodeId: null,
    }),
  setIncludeSubfolders: (includeSubfolders) => set({ includeSubfolders }),
  setSelectedNodeId: (selectedNodeId) => set({ selectedNodeId }),
  reset: () =>
    set({
      activeThreadId: null,
      pendingAssistantPrompt: null,
      selectedFolderId: null,
      includeSubfolders: false,
      selectedNodeId: null,
    }),
}));

export const useWikiGraphStore = useKnowledgeGraphStore;
