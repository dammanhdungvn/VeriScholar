import React, { useState, useRef, useEffect, type KeyboardEvent } from "react";
import { ArrowUp, Loader2, ChevronDown, Brain } from "lucide-react";
import {
  ModelSelectorPopover,
  getModelDisplayName,
  type OpenAIModelId,
} from "@/components/shared/ModelSelectorPopover";
import { ReasoningPopover } from "@/features/dashboard/components/ReasoningPopover";
import { useDashboardStore } from "@/features/dashboard/stores/useDashboardStore";
import { cn } from "@/lib/utils";

export interface UnifiedAssistantComposerProps {
  value: string;
  onChange: (val: string) => void;
  onSend: (text?: string) => void;
  isGenerating?: boolean;
  onStopGeneration?: () => void;
  placeholder?: string;
  quickActionsSlot?: React.ReactNode;
  leftToolbarSlot?: React.ReactNode;
  showModelSelector?: boolean;
  showReasoning?: boolean;
  selectedModel?: OpenAIModelId;
  onSelectModel?: (model: OpenAIModelId) => void;
  popoverAlign?: "left" | "right" | "center";
  sendAriaLabel?: string;
  sendTitle?: string;
  disabled?: boolean;
  className?: string;
  inputTestId?: string;
}

export function UnifiedAssistantComposer({
  value,
  onChange,
  onSend,
  isGenerating = false,
  onStopGeneration,
  placeholder = "Tôi có thể giúp gì cho bạn hôm nay?",
  quickActionsSlot,
  leftToolbarSlot,
  showModelSelector = true,
  showReasoning = true,
  selectedModel: controlledModel,
  onSelectModel,
  popoverAlign = "right",
  sendAriaLabel = "Gửi yêu cầu",
  sendTitle,
  disabled = false,
  className,
  inputTestId,
}: UnifiedAssistantComposerProps) {
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const [isModelSelectorOpen, setIsModelSelectorOpen] = useState(false);
  const [isReasoningOpen, setIsReasoningOpen] = useState(false);

  const storeModel = useDashboardStore((s) => s.selectedModel);
  const reasoningEffort = useDashboardStore((s) => s.reasoningEffort);
  const setStoreModel = useDashboardStore((s) => s.setSelectedModel);

  const activeModel: OpenAIModelId = (controlledModel || storeModel) as OpenAIModelId;

  // Auto-resize textarea height
  useEffect(() => {
    if (textareaRef.current) {
      textareaRef.current.style.height = "auto";
      textareaRef.current.style.height = `${Math.min(textareaRef.current.scrollHeight, 220)}px`;
    }
  }, [value]);

  const handleKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSend();
    }
  };

  const handleSend = () => {
    if (isGenerating) {
      onStopGeneration?.();
      return;
    }
    const trimmed = value.trim();
    if (!trimmed || disabled) return;
    onSend(trimmed);
  };

  const handleSelectModel = (modelId: OpenAIModelId) => {
    if (onSelectModel) {
      onSelectModel(modelId);
    } else {
      setStoreModel(modelId);
    }
    setIsModelSelectorOpen(false);
  };

  const hasText = value.trim().length > 0;
  const canSend = hasText && !disabled && !isGenerating;

  return (
    <div className={cn("w-full max-w-3xl md:max-w-4xl mx-auto px-4 select-text relative", className)}>
      {/* Quick Action Chips above pill container */}
      {quickActionsSlot && <div className="mb-2 relative z-20">{quickActionsSlot}</div>}

      {/* Main Rounded-3xl Pill Container */}
      <div
        data-testid="chat-input-pill-container"
        className="transition-all duration-200 relative rounded-3xl shadow-[0_4px_24px_rgba(0,0,0,0.05)] dark:shadow-[0_8px_32px_rgba(0,0,0,0.45)] border bg-[#fbf9f5] dark:bg-[#212120] border-[#e5dfd4] dark:border-[#38342e] focus-within:border-coral-500/50 dark:focus-within:border-[#cc785c]/60 focus-within:ring-3 focus-within:ring-coral-500/10 dark:focus-within:ring-[#cc785c]/15"
      >
        {/* Text Area Input */}
        <div className="px-4 pt-3.5 pb-1">
          <textarea
            ref={textareaRef}
            data-testid={inputTestId}
            value={value}
            onChange={(e) => onChange(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder={placeholder}
            disabled={disabled}
            rows={1}
            className="w-full bg-transparent text-ink dark:text-[#f5f3ed] placeholder-muted/70 dark:placeholder-zinc-500 text-sm sm:text-base focus:outline-none resize-none min-h-[44px] max-h-[220px] leading-relaxed font-anthropic-sans"
          />
        </div>

        {/* Bottom Controls Strip */}
        <div className="flex items-center justify-between px-3 pb-2.5 pt-0.5">
          {/* Left Slot */}
          <div className="flex items-center gap-1.5">{leftToolbarSlot || <div />}</div>

          {/* Right Slot: Model Selector, Reasoning Popover, Send/Stop */}
          <div className="flex items-center gap-1.5 sm:gap-2 relative">
            {showModelSelector && (
              <div className="relative">
                <button
                  type="button"
                  data-testid="model-selector-btn"
                  onClick={() => {
                    setIsModelSelectorOpen((prev) => !prev);
                    setIsReasoningOpen(false);
                  }}
                  aria-label={`Chọn mô hình AI (hiện tại: ${activeModel})`}
                  className="h-8 px-2.5 rounded-full flex items-center gap-1 text-xs font-medium bg-black/[0.04] dark:bg-white/[0.05] text-muted dark:text-zinc-300 hover:bg-black/[0.08] dark:hover:bg-white/[0.08] hover:text-ink dark:hover:text-white transition-colors cursor-pointer"
                >
                  <span data-testid="model-selector-label" className="max-w-[100px] truncate">
                    {getModelDisplayName(activeModel)}
                  </span>
                  <ChevronDown className="w-3 h-3 opacity-60" />
                </button>
                <ModelSelectorPopover
                  isOpen={isModelSelectorOpen}
                  onClose={() => setIsModelSelectorOpen(false)}
                  align={popoverAlign}
                  activeModel={activeModel}
                  onSelectModel={handleSelectModel}
                />
              </div>
            )}

            {showReasoning && (
              <div className="relative">
                <button
                  type="button"
                  data-testid="toggle-reasoning-btn"
                  onClick={() => {
                    setIsReasoningOpen((prev) => !prev);
                    setIsModelSelectorOpen(false);
                  }}
                  aria-label={`Cài đặt mức độ suy luận (${getModelDisplayName(activeModel)})`}
                  className={`w-8 h-8 rounded-full flex items-center justify-center transition-all cursor-pointer relative ${
                    reasoningEffort !== "light" && reasoningEffort !== "off"
                      ? "bg-sky-500/15 dark:bg-sky-400/20 text-sky-600 dark:text-sky-300 ring-1 ring-sky-400/40 shadow-2xs"
                      : "bg-black/[0.04] dark:bg-white/[0.05] text-muted dark:text-zinc-500 hover:bg-black/[0.08] dark:hover:bg-white/[0.08]"
                  }`}
                >
                  <Brain
                    className={`w-4 h-4 transition-transform ${
                      reasoningEffort !== "light" && reasoningEffort !== "off"
                        ? "text-sky-600 dark:text-sky-400 scale-105"
                        : "text-muted dark:text-zinc-500"
                    }`}
                  />
                  {reasoningEffort !== "light" && reasoningEffort !== "off" && (
                    <span className="absolute -top-0.5 -right-0.5 w-2 h-2 rounded-full bg-sky-500 dark:bg-sky-400 ring-2 ring-white dark:ring-[#212120]" />
                  )}
                  <span className="sr-only">Suy luận Socratic</span>
                </button>
                <ReasoningPopover
                  isOpen={isReasoningOpen}
                  onClose={() => setIsReasoningOpen(false)}
                  align={popoverAlign}
                />
              </div>
            )}

            {/* Circular Send / Stop Button */}
            <button
              type="button"
              data-testid="send-msg-btn"
              onClick={handleSend}
              disabled={!canSend && !isGenerating}
              aria-label={sendAriaLabel || (isGenerating ? "Đang xử lý..." : "Gửi yêu cầu")}
              title={
                sendTitle ||
                (isGenerating
                  ? "Đang xử lý..."
                  : canSend
                  ? `${sendAriaLabel} (Enter)`
                  : "Nhập nội dung để gửi")
              }
              className={cn(
                "w-8 h-8 rounded-full flex items-center justify-center transition-all duration-200",
                isGenerating
                  ? "bg-ink dark:bg-white text-white dark:text-black cursor-wait opacity-80"
                  : canSend
                  ? "bg-ink dark:bg-white text-white dark:text-black shadow-sm hover:scale-105 active:scale-95 cursor-pointer font-bold"
                  : "bg-black/10 dark:bg-white/10 text-muted/40 dark:text-zinc-600 cursor-not-allowed"
              )}
            >
              {isGenerating ? (
                <Loader2 className="w-4 h-4 animate-spin stroke-[2.5]" data-testid="send-spinner" />
              ) : (
                <ArrowUp className="w-4 h-4 stroke-[2.5]" />
              )}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
