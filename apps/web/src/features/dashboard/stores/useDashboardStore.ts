import { create } from "zustand";
import type { SidebarState, AppMode, BoundingBox } from "@/types/dashboard";

export type ReasoningEffortLevel =
  | "light"
  | "medium"
  | "high"
  | "extra_high"
  | "off"
  | "low";

export type ChatScopeMode = "multi_paper" | "single_paper";

interface DashboardState {
  sidebarState: SidebarState;
  appMode: AppMode;
  activeSessionId?: string;
  activeReadingThreadId: string | null;
  activeBbox: BoundingBox | null;
  activeLineQuads: BoundingBox[] | null;
  isUploadModalOpen: boolean;
  isVoiceModalOpen: boolean;
  isReasoningEnabled: boolean;
  reasoningEffort: ReasoningEffortLevel;
  selectedModel: string;
  chatScopeMode: ChatScopeMode;

  // Actions
  toggleReasoning: () => void;
  setReasoningEnabled: (enabled: boolean) => void;
  setReasoningEffort: (effort: ReasoningEffortLevel) => void;
  resetReasoningEffort: () => void;
  setSelectedModel: (model: string) => void;
  setChatScopeMode: (mode: ChatScopeMode) => void;
  toggleSidebar: () => void;
  setSidebarState: (state: SidebarState) => void;
  setAppMode: (mode: AppMode) => void;
  setActiveSessionId: (id?: string) => void;
  setActiveReadingThreadId: (threadId: string | null) => void;
  setActiveBbox: (bbox: BoundingBox | null, lineQuads?: BoundingBox[] | null) => void;
  setUploadModalOpen: (open: boolean) => void;
  setVoiceModalOpen: (open: boolean) => void;
  reset: () => void;
}

export const TASKBAR_STATE_STORAGE_KEY = "verischolar_taskbar_state";

export function getStoredSidebarState(): SidebarState {
  if (typeof window === "undefined") {
    return "collapsed";
  }
  try {
    const saved = localStorage.getItem(TASKBAR_STATE_STORAGE_KEY);
    if (saved === "expanded" || saved === "collapsed") {
      return saved;
    }
  } catch {
    // Ignore storage read issues in test/private browsing
  }
  return "collapsed";
}

function persistSidebarState(state: SidebarState) {
  if (typeof window === "undefined") return;
  try {
    localStorage.setItem(TASKBAR_STATE_STORAGE_KEY, state);
  } catch {
    // Ignore storage write issues
  }
}

export const useDashboardStore = create<DashboardState>((set) => ({
  sidebarState: getStoredSidebarState(),
  appMode: "chat",
  activeSessionId: undefined,
  activeReadingThreadId: null,
  activeBbox: null,
  activeLineQuads: null,
  isUploadModalOpen: false,
  isVoiceModalOpen: false,
  isReasoningEnabled: false,
  reasoningEffort: "light",
  selectedModel: "gpt-6-luna",
  chatScopeMode: "multi_paper",

  toggleReasoning: () =>
    set((state) => {
      const isOff = state.reasoningEffort === "light" || state.reasoningEffort === "off";
      const nextEffort: ReasoningEffortLevel = isOff ? "high" : "light";
      return {
        reasoningEffort: nextEffort,
        isReasoningEnabled: !isOff,
      };
    }),

  setReasoningEnabled: (isReasoningEnabled) =>
    set({
      isReasoningEnabled,
      reasoningEffort: isReasoningEnabled ? "high" : "light",
    }),

  setReasoningEffort: (reasoningEffort) =>
    set({
      reasoningEffort,
      isReasoningEnabled: reasoningEffort !== "light" && reasoningEffort !== "off",
    }),

  resetReasoningEffort: () =>
    set({
      reasoningEffort: "light",
      isReasoningEnabled: false,
    }),

  setSelectedModel: (selectedModel) =>
    set((state) => {
      const isReasoningRequired =
        selectedModel === "gpt-6.1-sol" || selectedModel === "gpt-6-astra";
      if (isReasoningRequired && !state.isReasoningEnabled) {
        return {
          selectedModel,
          isReasoningEnabled: true,
          reasoningEffort: "medium",
        };
      }
      return { selectedModel };
    }),

  setChatScopeMode: (chatScopeMode) => set({ chatScopeMode }),

  toggleSidebar: () =>
    set((state) => {
      const nextState: SidebarState = state.sidebarState === "collapsed" ? "expanded" : "collapsed";
      persistSidebarState(nextState);
      return { sidebarState: nextState };
    }),

  setSidebarState: (sidebarState) => {
    persistSidebarState(sidebarState);
    set({ sidebarState });
  },
  setAppMode: (appMode) => set({ appMode }),
  setActiveSessionId: (activeSessionId) => set({ activeSessionId }),
  setActiveReadingThreadId: (activeReadingThreadId) => set({ activeReadingThreadId }),
  setActiveBbox: (activeBbox, activeLineQuads = null) =>
    set({
      activeBbox,
      activeLineQuads: activeBbox ? (activeLineQuads ?? null) : null,
    }),
  setUploadModalOpen: (isUploadModalOpen) => set({ isUploadModalOpen }),
  setVoiceModalOpen: (isVoiceModalOpen) => set({ isVoiceModalOpen }),

  reset: () =>
    set({
      sidebarState: getStoredSidebarState(),
      appMode: "chat",
      activeSessionId: undefined,
      activeReadingThreadId: null,
      activeBbox: null,
      activeLineQuads: null,
      isUploadModalOpen: false,
      isVoiceModalOpen: false,
      isReasoningEnabled: false,
      reasoningEffort: "light",
      selectedModel: "gpt-6-luna",
      chatScopeMode: "multi_paper",
    })
}));

if (typeof window !== "undefined") {
  (window as unknown as { __dashboardStore: typeof useDashboardStore }).__dashboardStore = useDashboardStore;
}
