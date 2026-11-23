import {
  useState,
  useRef,
  useEffect,
  useMemo,
  type KeyboardEvent,
  type ChangeEvent,
  type ClipboardEvent,
} from "react";
import {
  Plus,
  Mic,
  ArrowUp,
  X,
  Brain,
  Loader2,
  FileText,
  ChevronDown,
  ImagePlus,
} from "lucide-react";
import { useDashboardStore } from "../stores/useDashboardStore";
import type { ActiveContextChip } from "../stores/useWorkspaceStore";
import {
  AttachmentChipsBar,
  QuoteChipsBar,
  formatReadingQuoteSourceLabel,
  type QueuedQuoteItem,
} from "@/components/shared/chat";
import {
  IMAGE_ACCEPT_ATTRIBUTE,
  appendStagedImages,
  extractImageFilesFromClipboard,
  isValidImageFile,
} from "@/features/attachments/api/attachmentsApi";
import { ReasoningPopover } from "./ReasoningPopover";
import { ModelSelectorPopover, getModelDisplayName } from "@/components/shared/ModelSelectorPopover";
import { cn } from "@/lib/utils";

export interface DashboardChatInputBoxProps {
  inputText: string;
  onChangeText: (text: string) => void;
  onSend: (
    text?: string,
    options?: { quotes?: QueuedQuoteItem[]; images?: File[] }
  ) => void;
  onSendWithFiles?: (text: string, files: File[]) => void;
  isGenerating?: boolean;
  onUploadFile?: (file: File) => void;
  contextChip?: ActiveContextChip | null;
  onRemoveContextChip?: () => void;
  onContextChipClick?: (chip: ActiveContextChip) => void;
  queuedQuotes?: QueuedQuoteItem[];
  onRemoveQuote?: (id: string) => void;
  onClearQuotes?: () => void;
  onQuoteClick?: (quote: QueuedQuoteItem) => void;
  placeholder?: string;
  showReasoning?: boolean;
  mode?: "search" | "chat";
  focusTrigger?: number;
}

function formatFileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export function DashboardChatInputBox({
  inputText,
  onChangeText,
  onSend,
  onSendWithFiles,
  isGenerating = false,
  onUploadFile,
  contextChip = null,
  onRemoveContextChip,
  onContextChipClick,
  queuedQuotes,
  onRemoveQuote,
  onClearQuotes,
  onQuoteClick,
  placeholder,
  showReasoning = true,
  mode = "chat",
  focusTrigger,
}: DashboardChatInputBoxProps) {
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const imageInputRef = useRef<HTMLInputElement>(null);
  const prevQuotesCountRef = useRef(0);

  const [isPopoverOpen, setIsPopoverOpen] = useState(false);
  const [isModelSelectorOpen, setIsModelSelectorOpen] = useState(false);
  const [stagedFiles, setStagedFiles] = useState<File[]>([]);
  const [stagedImages, setStagedImages] = useState<File[]>([]);
  const [isDragOver, setIsDragOver] = useState(false);

  const setVoiceModalOpen = useDashboardStore((s) => s.setVoiceModalOpen);
  const reasoningEffort = useDashboardStore((s) => s.reasoningEffort);
  const selectedModel = useDashboardStore((s) => s.selectedModel);

  const effectiveQuotes: QueuedQuoteItem[] = useMemo(() => {
    if (queuedQuotes && queuedQuotes.length > 0) {
      return queuedQuotes;
    }
    if (contextChip) {
      return [
        {
          id: "active-context-chip",
          text: contextChip.text,
          sourceLabel: formatReadingQuoteSourceLabel(
            contextChip.documentTitle,
            contextChip.pageNumber
          ),
          documentId: contextChip.documentId ?? null,
          pageNumber: contextChip.pageNumber,
          bbox: contextChip.bbox ?? null,
        },
      ];
    }
    return [];
  }, [queuedQuotes, contextChip]);

  // Auto-resize textarea height up to 240px
  useEffect(() => {
    if (textareaRef.current) {
      textareaRef.current.style.height = "auto";
      textareaRef.current.style.height = `${Math.min(textareaRef.current.scrollHeight, 240)}px`;
    }
  }, [inputText]);

  // Zero-click auto-focus when quote chips are attached
  useEffect(() => {
    const count = effectiveQuotes.length;
    if (count > prevQuotesCountRef.current && textareaRef.current) {
      textareaRef.current.focus();
    }
    prevQuotesCountRef.current = count;
  }, [effectiveQuotes.length]);

  // Programmatic focus trigger (e.g. fill-only follow-up chip click)
  useEffect(() => {
    if (focusTrigger && focusTrigger > 0 && textareaRef.current) {
      textareaRef.current.focus();
    }
  }, [focusTrigger]);

  const handleDragOver = (e: React.DragEvent<HTMLDivElement>) => {
    if (mode === "search") return;
    e.preventDefault();
    e.stopPropagation();
    setIsDragOver(true);
  };

  const handleDragLeave = (e: React.DragEvent<HTMLDivElement>) => {
    if (mode === "search") return;
    e.preventDefault();
    e.stopPropagation();
    setIsDragOver(false);
  };

  const stageMixedFiles = (incoming: File[]) => {
    const pdfFiles = incoming.filter(
      (f) => f.name.toLowerCase().endsWith(".pdf") || f.type === "application/pdf"
    );
    const imageFiles = incoming.filter(isValidImageFile);
    if (pdfFiles.length > 0) {
      setStagedFiles((prev) => [...prev, ...pdfFiles].slice(0, 5));
    }
    if (imageFiles.length > 0) {
      setStagedImages((prev) => appendStagedImages(prev, imageFiles));
    }
  };

  const handleDrop = (e: React.DragEvent<HTMLDivElement>) => {
    if (mode === "search") return;
    e.preventDefault();
    e.stopPropagation();
    setIsDragOver(false);

    if (e.dataTransfer.files && e.dataTransfer.files.length > 0) {
      stageMixedFiles(Array.from(e.dataTransfer.files));
    }
  };

  const handleFileChange = (e: ChangeEvent<HTMLInputElement>) => {
    if (e.target.files && e.target.files.length > 0) {
      stageMixedFiles(Array.from(e.target.files));
    }
    e.target.value = "";
  };

  const handleImageFileChange = (e: ChangeEvent<HTMLInputElement>) => {
    if (e.target.files && e.target.files.length > 0) {
      setStagedImages((prev) =>
        appendStagedImages(prev, Array.from(e.target.files!))
      );
    }
    e.target.value = "";
  };

  const handleTextareaPaste = (e: ClipboardEvent<HTMLTextAreaElement>) => {
    if (mode === "search") return;
    const pastedImages = extractImageFilesFromClipboard(e.clipboardData);
    if (pastedImages.length > 0) {
      setStagedImages((prev) => appendStagedImages(prev, pastedImages));
      const plainText = e.clipboardData?.getData?.("text/plain") || "";
      if (!plainText) {
        e.preventDefault();
      }
    }
  };

  const handleRemoveStagedFile = (index: number) => {
    setStagedFiles((prev) => prev.filter((_, i) => i !== index));
  };

  const handleRemoveStagedImage = (index: number) => {
    setStagedImages((prev) => prev.filter((_, i) => i !== index));
  };

  const handleSendMessage = () => {
    if (isGenerating) return;

    const currentText = (textareaRef.current?.value ?? inputText).trim();

    if (stagedFiles.length > 0) {
      if (onSendWithFiles) {
        onSendWithFiles(currentText, stagedFiles);
      } else if (onUploadFile) {
        stagedFiles.forEach(onUploadFile);
        if (currentText) {
          onSend(currentText);
        }
      }
      setStagedFiles([]);
      onChangeText("");
      return;
    }

    if (effectiveQuotes.length > 0 || stagedImages.length > 0) {
      const textToSend =
        currentText ||
        (effectiveQuotes.length > 0
          ? effectiveQuotes.length === 1
            ? "Explain this quoted passage in detail."
            : "Explain these quoted passages in detail."
          : "Analyze this uploaded image or formula.");

      onSend(textToSend, {
        ...(effectiveQuotes.length > 0 ? { quotes: effectiveQuotes } : {}),
        ...(stagedImages.length > 0 ? { images: stagedImages } : {}),
      });
      setStagedImages([]);
      onChangeText("");
      onClearQuotes?.();
      onRemoveContextChip?.();
    } else if (currentText) {
      onSend(currentText);
      onChangeText("");
    }
  };

  const handleKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSendMessage();
    }
  };

  const handleReasoningButtonClick = () => {
    setIsPopoverOpen((prev) => !prev);
    setIsModelSelectorOpen(false);
  };

  const hasText = inputText.trim().length > 0;
  const hasFiles = stagedFiles.length > 0;
  const hasImages = stagedImages.length > 0;
  const hasQuotes = effectiveQuotes.length > 0;
  const canSend = (hasText || hasFiles || hasQuotes || hasImages) && !isGenerating;

  return (
    <div className="w-full max-w-3xl md:max-w-4xl mx-auto px-4 select-text relative">
      {/* Main Unified ChatGPT-style Chat Pill Box with Direct Drag & Drop */}
      <div
        data-testid="chat-input-pill-container"
        onDragOver={handleDragOver}
        onDragLeave={handleDragLeave}
        onDrop={handleDrop}
        className={cn(
          "transition-all duration-200 relative rounded-3xl shadow-[0_4px_24px_rgba(0,0,0,0.05)] dark:shadow-[0_8px_32px_rgba(0,0,0,0.45)] border",
          isDragOver
            ? "border-[#cc785c] ring-3 ring-[#cc785c]/25 bg-[#cc785c]/5 dark:bg-[#cc785c]/10"
            : "bg-[#fbf9f5] dark:bg-[#212120] border-[#e5dfd4] dark:border-[#38342e] focus-within:border-coral-500/50 dark:focus-within:border-[#cc785c]/60 focus-within:ring-3 focus-within:ring-coral-500/10 dark:focus-within:ring-[#cc785c]/15"
        )}
      >
        {/* Staged File Attachments (Rule Item 10) */}
        {stagedFiles.length > 0 && (
          <div
            data-testid="staged-files-container"
            className="px-4 pt-3 pb-0 flex flex-wrap gap-2 items-center"
          >
            {stagedFiles.map((file, idx) => (
              <div
                key={`${file.name}-${idx}`}
                data-testid="staged-file-chip"
                className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-xl bg-[#ede8df] dark:bg-[#2a2723] border border-[#ded8cd] dark:border-[#3a3630] text-xs text-ink dark:text-zinc-200 animate-in fade-in zoom-in-95 duration-100"
              >
                <FileText className="w-3.5 h-3.5 text-[#cc785c] shrink-0" />
                <span className="font-medium max-w-[160px] truncate" title={file.name}>
                  {file.name}
                </span>
                <span className="text-3xs text-muted dark:text-zinc-400 font-sans tabular-nums">
                  ({formatFileSize(file.size)})
                </span>
                <button
                  type="button"
                  onClick={() => handleRemoveStagedFile(idx)}
                  aria-label={`Xóa tệp ${file.name}`}
                  title="Gỡ tệp này"
                  className="p-0.5 rounded-full hover:bg-black/10 dark:hover:bg-white/10 text-muted hover:text-ink dark:hover:text-zinc-100 transition-colors cursor-pointer"
                >
                  <X className="w-3 h-3" />
                </button>
              </div>
            ))}
          </div>
        )}
        {/* Staged Image / Formula Chips Bar */}
        <AttachmentChipsBar
          variant="composer"
          stagedImages={stagedImages}
          onRemoveImage={handleRemoveStagedImage}
        />

        {/* Queued Quote Chips Bar */}
        {effectiveQuotes.length > 0 && (
          <QuoteChipsBar
            quotes={effectiveQuotes}
            variant="composer"
            onRemoveQuote={(id) => {
              if (queuedQuotes && queuedQuotes.length > 0) {
                onRemoveQuote?.(id);
              } else {
                onRemoveContextChip?.();
              }
            }}
            onQuoteClick={(quote) => {
              if (onQuoteClick) {
                onQuoteClick(quote);
              } else if (contextChip && onContextChipClick) {
                onContextChipClick(contextChip);
              }
            }}
          />
        )}

        {/* Text Input Area */}
        <div className="px-4 pt-3.5 pb-1">
          <textarea
            ref={textareaRef}
            value={inputText}
            onChange={(e) => onChangeText(e.target.value)}
            onKeyDown={handleKeyDown}
            onPaste={handleTextareaPaste}
            placeholder={
              placeholder ||
              (hasQuotes
                ? "Ask about these quotes..."
                : "How can I help you?")
            }
            rows={1}
            className="w-full bg-transparent text-ink dark:text-[#f5f3ed] placeholder-muted/70 dark:placeholder-zinc-500 text-sm sm:text-base focus:outline-none resize-none min-h-[44px] max-h-[220px] leading-relaxed font-anthropic-sans"
          />
        </div>

        {/* Bottom Controls Toolbar Strip */}
        <div className="flex items-center justify-between px-3 pb-2.5 pt-0.5">
          {/* Left Controls: + Attachment icon (Hidden in search mode, Rule Item 5) */}
          {mode !== "search" ? (
            <div className="flex items-center gap-1.5">
              <input
                ref={fileInputRef}
                type="file"
                multiple
                accept=".pdf,application/pdf,image/png,image/jpeg,image/webp,.png,.jpg,.jpeg,.webp"
                className="hidden"
                aria-label="Đính kèm bài báo PDF"
                onChange={handleFileChange}
              />
              <button
                type="button"
                onClick={() => fileInputRef.current?.click()}
                title="Đính kèm bài báo PDF hoặc tác vụ (+ Do anything)"
                className="w-8 h-8 rounded-full flex items-center justify-center text-muted hover:text-ink dark:text-zinc-400 dark:hover:text-zinc-100 hover:bg-black/5 dark:hover:bg-white/10 transition-colors cursor-pointer"
              >
                <Plus className="w-4 h-4" />
                <span className="sr-only">+ Do anything</span>
              </button>
              <input
                ref={imageInputRef}
                data-testid="composer-image-input"
                type="file"
                multiple
                accept={IMAGE_ACCEPT_ATTRIBUTE}
                className="hidden"
                aria-label="Attach image or formula"
                onChange={handleImageFileChange}
              />
              <button
                type="button"
                data-testid="attach-image-btn"
                aria-label="Attach image or formula"
                title="Attach image or formula"
                onClick={() => imageInputRef.current?.click()}
                className="w-8 h-8 rounded-full flex items-center justify-center text-muted hover:text-ink dark:text-zinc-400 dark:hover:text-zinc-100 hover:bg-black/5 dark:hover:bg-white/10 transition-colors cursor-pointer"
              >
                <ImagePlus className="w-4 h-4" />
              </button>
            </div>
          ) : (
            <div />
          )}

          {/* Right Controls: Model Selector, Reasoning Brain Icon, Mic, Send Button */}
          <div className="flex items-center gap-1.5 sm:gap-2 relative">
            {/* Dynamic OpenAI Model Selector (media_1794028235986_c6a5c9ed.png) */}
            {mode !== "search" && (
              <div className="relative">
                <button
                  type="button"
                  onClick={() => {
                    setIsModelSelectorOpen((prev) => !prev);
                    setIsPopoverOpen(false);
                  }}
                  data-testid="model-selector-btn"
                  aria-label={`Chọn mô hình AI (hiện tại: ${selectedModel})`}
                  className="h-8 px-2.5 rounded-full flex items-center gap-1 text-xs font-medium bg-black/[0.04] dark:bg-white/[0.05] text-muted dark:text-zinc-300 hover:bg-black/[0.08] dark:hover:bg-white/[0.08] hover:text-ink dark:hover:text-white transition-colors cursor-pointer"
                >
                  <span data-testid="model-selector-label" className="max-w-[100px] truncate">
                    {getModelDisplayName(selectedModel)}
                  </span>
                  <ChevronDown className="w-3 h-3 opacity-60" />
                </button>
                <ModelSelectorPopover
                  isOpen={isModelSelectorOpen}
                  onClose={() => setIsModelSelectorOpen(false)}
                />
              </div>
            )}

            {showReasoning && (
              <>
                <ReasoningPopover
                  isOpen={isPopoverOpen}
                  onClose={() => setIsPopoverOpen(false)}
                />

                {/* Socratic Reasoning Button with Brain Icon (Pure icon without text) */}
                <button
                  type="button"
                  onClick={handleReasoningButtonClick}
                  data-testid="toggle-reasoning-btn"
                  aria-label={`Cài đặt mức độ suy luận (${getModelDisplayName(selectedModel)})`}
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
              </>
            )}

            {/* Voice Input Mic (Hidden in search mode, Rule Item 5) */}
            {mode !== "search" && (
              <button
                type="button"
                onClick={() => setVoiceModalOpen(true)}
                title="Nhập bằng giọng nói"
                className="w-8 h-8 rounded-full flex items-center justify-center text-muted hover:text-ink dark:text-zinc-400 dark:hover:text-zinc-100 hover:bg-black/5 dark:hover:bg-white/10 transition-colors cursor-pointer"
              >
                <Mic className="w-4 h-4" />
              </button>
            )}

            {/* Circular Upward Arrow Send Button (ChatGPT/Codex Style) */}
            <button
              type="button"
              onClick={handleSendMessage}
              disabled={!canSend}
              aria-label={isGenerating ? "Đang xử lý..." : "Gửi câu hỏi"}
              title={
                isGenerating
                  ? "Đang xử lý..."
                  : canSend
                    ? "Gửi câu hỏi (Enter)"
                    : "Nhập câu hỏi để gửi"
              }
              className={`w-8 h-8 rounded-full flex items-center justify-center transition-all duration-200 ${
                isGenerating
                  ? "bg-ink dark:bg-white text-white dark:text-black cursor-wait opacity-80"
                  : canSend
                    ? "bg-ink dark:bg-white text-white dark:text-black shadow-sm hover:scale-105 active:scale-95 cursor-pointer font-bold"
                    : "bg-black/10 dark:bg-white/10 text-muted/40 dark:text-zinc-600 cursor-not-allowed"
              }`}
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
