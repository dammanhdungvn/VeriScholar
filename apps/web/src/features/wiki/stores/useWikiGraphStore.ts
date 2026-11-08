import { create } from "zustand";

export interface WikiGraphState {
  activeThreadId: string | null;
  pendingAssistantPrompt: string | null;
  setActiveThreadId: (threadId: string | null) => void;
  setPendingAssistantPrompt: (prompt: string | null) => void;
  reset: () => void;
}

export const useWikiGraphStore = create<WikiGraphState>((set) => ({
  activeThreadId: null,
  pendingAssistantPrompt: null,

  setActiveThreadId: (activeThreadId) => set({ activeThreadId }),
  setPendingAssistantPrompt: (pendingAssistantPrompt) => set({ pendingAssistantPrompt }),
  reset: () => set({ activeThreadId: null, pendingAssistantPrompt: null }),
}));
