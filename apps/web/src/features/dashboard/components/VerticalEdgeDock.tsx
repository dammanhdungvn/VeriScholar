import { Info, NotebookPen, Sparkles } from "lucide-react";
import { cn } from "@/lib/utils";

export type EdgeDockPanel = "none" | "info" | "notes" | "chat";

export interface VerticalEdgeDockProps {
  activePanel: EdgeDockPanel;
  notesCount?: number;
  onToggleInfo: () => void;
  onToggleNotes: () => void;
  onToggleAssistant: () => void;
  className?: string;
}

export function VerticalEdgeDock({
  activePanel,
  notesCount = 0,
  onToggleInfo,
  onToggleNotes,
  onToggleAssistant,
  className,
}: VerticalEdgeDockProps) {
  const isInfoActive = activePanel === "info";
  const isNotesActive = activePanel === "notes";
  const isChatActive = activePanel === "chat";

  return (
    <aside
      data-testid="vertical-edge-dock"
      aria-label="Reading workspace tools"
      className={cn(
        "fixed bottom-5 right-5 z-40 flex flex-col items-center gap-2.5 select-none",
        className
      )}
    >
      {/* 1. Paper Info / Overview */}
      <button
        type="button"
        data-testid="edge-dock-info-btn"
        onClick={onToggleInfo}
        aria-label="Paper Info"
        aria-pressed={isInfoActive}
        title="Paper Info"
        className={cn(
          "relative w-10 h-10 rounded-full flex items-center justify-center border shadow-md backdrop-blur-md transition-all duration-150 cursor-pointer hover:scale-105 active:scale-95",
          "bg-white/95 dark:bg-[#22201d]/95 border-[#e2dcd1] dark:border-[#38332c]",
          isInfoActive
            ? "ring-2 ring-[#cc785c] ring-offset-2 ring-offset-[#faf9f5] dark:ring-offset-[#181715] text-[#cc785c]"
            : "text-ink-muted dark:text-zinc-300 hover:text-ink dark:hover:text-zinc-100 hover:bg-[#f6f2eb] dark:hover:bg-[#2c2924]"
        )}
      >
        <Info className="w-4 h-4" />
      </button>

      {/* 2. Notes & Highlights */}
      <button
        type="button"
        data-testid="edge-dock-notes-btn"
        onClick={onToggleNotes}
        aria-label="Notes"
        aria-pressed={isNotesActive}
        title="Notes"
        className={cn(
          "relative w-10 h-10 rounded-full flex items-center justify-center border shadow-md backdrop-blur-md transition-all duration-150 cursor-pointer hover:scale-105 active:scale-95",
          "bg-white/95 dark:bg-[#22201d]/95 border-[#e2dcd1] dark:border-[#38332c]",
          isNotesActive
            ? "ring-2 ring-[#cc785c] ring-offset-2 ring-offset-[#faf9f5] dark:ring-offset-[#181715] text-[#cc785c]"
            : "text-ink-muted dark:text-zinc-300 hover:text-ink dark:hover:text-zinc-100 hover:bg-[#f6f2eb] dark:hover:bg-[#2c2924]"
        )}
      >
        <NotebookPen className="w-4 h-4" />
        {notesCount > 0 && (
          <span
            data-testid="edge-dock-notes-count"
            className="absolute -top-1 -right-1 min-w-[18px] h-[18px] px-1 rounded-full bg-[#cc785c] text-white text-[10px] font-sans tabular-nums font-semibold leading-none flex items-center justify-center shadow-sm"
          >
            {notesCount > 99 ? "99+" : notesCount}
          </span>
        )}
      </button>

      {/* 3. AI Assistant (Terracotta Accent) */}
      <button
        type="button"
        data-testid="edge-dock-assistant-btn"
        onClick={onToggleAssistant}
        aria-label="Assistant"
        aria-pressed={isChatActive}
        title="Assistant"
        className={cn(
          "relative w-10 h-10 rounded-full flex items-center justify-center shadow-lg transition-all duration-150 cursor-pointer hover:scale-105 active:scale-95",
          "bg-[#cc785c] hover:bg-[#b8674d] text-white border border-[#be6a4f]",
          isChatActive &&
            "ring-2 ring-[#cc785c] ring-offset-2 ring-offset-[#faf9f5] dark:ring-offset-[#181715]"
        )}
      >
        <Sparkles className="w-4 h-4" />
      </button>
    </aside>
  );
}
