import React from "react";
import { Sparkles } from "lucide-react";
import { cn } from "@/lib/utils";
import { ContextualRecentChats, type RecentChatItem } from "./ContextualRecentChats";

export interface PromptHint {
  label: string;
  prompt: string;
}

export const DEFAULT_ASSISTANT_PROMPTS: PromptHint[] = [
  {
    label: "Tóm tắt paper",
    prompt: "Hãy tóm tắt ngắn gọn và toàn diện nội dung bài báo này (mục tiêu, phương pháp chính và kết luận).",
  },
  {
    label: "Đóng góp chính",
    prompt: "Những đóng góp và điểm mới cốt lõi (key contributions) của nghiên cứu này là gì?",
  },
  {
    label: "Phương pháp & Kiến trúc",
    prompt: "Giải thích chi tiết phương pháp nghiên cứu và kiến trúc mô hình được đề xuất trong bài báo.",
  },
  {
    label: "Hạn chế & Thách thức",
    prompt: "Những hạn chế và thách thức chính của nghiên cứu này là gì, và các tác giả gợi ý hướng phát triển ra sao?",
  },
];

export interface UnifiedAssistantEmptyStateProps {
  title?: string;
  subtitle?: string;
  prompts?: PromptHint[];
  onSelectPrompt: (prompt: string) => void;
  recentChats?: RecentChatItem[];
  activeChatId?: string | null;
  maxRecentChats?: number;
  onSelectRecentChat?: (id: string) => void;
  icon?: React.ReactNode;
  className?: string;
  testId?: string;
}

export function UnifiedAssistantEmptyState({
  title = "Socratic Assistant sẵn sàng đối thoại",
  subtitle = "Đặt câu hỏi nghiên cứu hoặc chọn gợi ý để đối thoại phản biện.",
  prompts = DEFAULT_ASSISTANT_PROMPTS,
  onSelectPrompt,
  recentChats,
  activeChatId,
  maxRecentChats = 3,
  onSelectRecentChat,
  icon,
  className,
  testId = "chat-empty-state",
}: UnifiedAssistantEmptyStateProps) {
  return (
    <div
      data-testid={testId}
      className={cn(
        "flex-1 flex flex-col items-center justify-center text-center py-12 px-4 select-none space-y-4 max-w-lg mx-auto my-auto animate-in fade-in duration-200",
        className
      )}
    >
      <div className="w-12 h-12 rounded-2xl bg-coral-500/10 text-coral-600 dark:text-coral-400 flex items-center justify-center border border-coral-500/20 shadow-xs">
        {icon || <Sparkles className="w-6 h-6" />}
      </div>

      <div className="space-y-1.5">
        <h3 className="font-serif font-semibold text-base text-ink dark:text-zinc-100">
          {title}
        </h3>
        {subtitle && (
          <p className="text-xs text-muted dark:text-zinc-400 leading-relaxed font-sans max-w-md mx-auto">
            {subtitle}
          </p>
        )}
      </div>

      {prompts.length > 0 && (
        <div className="w-full pt-3 grid grid-cols-1 sm:grid-cols-2 gap-2 text-left relative z-20 pointer-events-auto">
          {prompts.map((item, idx) => (
            <button
              key={idx}
              type="button"
              data-testid={`empty-hint-chip-${idx}`}
              onClick={() => onSelectPrompt(item.prompt)}
              className="flex items-center gap-2 p-3 rounded-xl border border-[#e5dfd4] dark:border-[#38332c] bg-white dark:bg-[#201e1a] hover:border-coral-500/60 hover:bg-coral-500/5 transition-all cursor-pointer shadow-2xs text-left group active:scale-95 select-none"
            >
              <Sparkles className="w-3.5 h-3.5 text-coral-600 dark:text-coral-400 shrink-0" />
              <span className="text-xs font-semibold text-ink dark:text-zinc-200 group-hover:text-coral-600 dark:group-hover:text-coral-400">
                {item.label}
              </span>
            </button>
          ))}
        </div>
      )}

      {recentChats && onSelectRecentChat && (
        <ContextualRecentChats
          items={recentChats}
          activeChatId={activeChatId}
          maxItems={maxRecentChats}
          onSelect={onSelectRecentChat}
        />
      )}
    </div>
  );
}
