import React, {
  useState,
  useRef,
  useEffect,
  type KeyboardEvent,
  type ChangeEvent,
  type ClipboardEvent,
  type DragEvent,
} from "react";
import {
  ArrowUp,
  Loader2,
  ChevronDown,
  Brain,
  Sparkles,
  X,
  Plus,
} from "lucide-react";
import {
  ModelSelectorPopover,
  getModelDisplayName,
} from "@/components/shared/ModelSelectorPopover";
import { ReasoningPopover } from "@/features/dashboard/components/ReasoningPopover";
import { useDashboardStore } from "@/features/dashboard/stores/useDashboardStore";
import {
  IMAGE_ACCEPT_ATTRIBUTE,
  appendStagedImages,
  extractImageFilesFromClipboard,
  isValidImageFile,
} from "@/features/attachments/api/attachmentsApi";
import {
  ComposerCommandMenu,
  extractMentionsFromText,
  type ComposerSkillItem,
  type ComposerMentionItem,
} from "./ComposerCommandMenu";
import { QuoteChipsBar, type QueuedQuoteItem } from "./QuoteChipsBar";
import { AttachmentChipsBar } from "./AttachmentChipsBar";
import { cn } from "@/lib/utils";

export interface UnifiedAssistantComposerProps {
  value: string;
  onChange: (val: string) => void;
  onSend: (
    text?: string,
    options?: {
      activeSkill?: string | null;
      mentions?: string[];
      quotes?: QueuedQuoteItem[];
      images?: File[];
    }
  ) => void;
  isGenerating?: boolean;
  onStopGeneration?: () => void;
  placeholder?: string;
  quickActionsSlot?: React.ReactNode;
  leftToolbarSlot?: React.ReactNode;
  showModelSelector?: boolean;
  showReasoning?: boolean;
  selectedModel?: string;
  onSelectModel?: (model: string) => void;
  popoverAlign?: "left" | "right" | "center";
  sendAriaLabel?: string;
  sendTitle?: string;
  disabled?: boolean;
  className?: string;
  inputTestId?: string;
  focusTrigger?: number;

  // Slash commands & mentions (Task 10)
  skills?: ComposerSkillItem[];
  workspacePaths?: ComposerMentionItem[];
  activeSkill?: string | null;
  onSelectSkill?: (skill: string | null) => void;
  mentions?: string[];
  onChangeMentions?: (mentions: string[]) => void;

  // Multi-quote inline queueing
  queuedQuotes?: QueuedQuoteItem[];
  onRemoveQuote?: (id: string) => void;
  onQuoteClick?: (quote: QueuedQuoteItem) => void;

  // Vision image/formula attachments
  stagedImages?: File[];
  onChangeImages?: (files: File[]) => void;
}

export function UnifiedAssistantComposer({
  value,
  onChange,
  onSend,
  isGenerating = false,
  onStopGeneration,
  placeholder = "How can I help you?",
  quickActionsSlot,
  leftToolbarSlot,
  showModelSelector = true,
  showReasoning = true,
  selectedModel: controlledModel,
  onSelectModel,
  popoverAlign = "right",
  sendAriaLabel = "Send prompt",
  sendTitle,
  disabled = false,
  className,
  inputTestId,
  focusTrigger,
  skills,
  workspacePaths,
  activeSkill: controlledActiveSkill,
  onSelectSkill,
  mentions: controlledMentions,
  onChangeMentions,
  queuedQuotes,
  onRemoveQuote,
  onQuoteClick,
  stagedImages: controlledImages,
  onChangeImages,
}: UnifiedAssistantComposerProps) {
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const imageInputRef = useRef<HTMLInputElement>(null);
  const [isModelSelectorOpen, setIsModelSelectorOpen] = useState(false);
  const [isReasoningOpen, setIsReasoningOpen] = useState(false);
  const [isDragOver, setIsDragOver] = useState(false);
  const prevQuotesCountRef = useRef(0);

  // Controlled/uncontrolled skill, mentions & images state
  const [internalActiveSkill, setInternalActiveSkill] = useState<string | null>(null);
  const [internalMentions, setInternalMentions] = useState<string[]>([]);
  const [internalStagedImages, setInternalStagedImages] = useState<File[]>([]);

  const currentActiveSkill =
    controlledActiveSkill !== undefined ? controlledActiveSkill : internalActiveSkill;
  const currentMentions =
    controlledMentions !== undefined ? controlledMentions : internalMentions;
  const currentStagedImages =
    controlledImages !== undefined ? controlledImages : internalStagedImages;

  const handleUpdateImages = (
    updater: File[] | ((prev: File[]) => File[])
  ) => {
    const next =
      typeof updater === "function" ? updater(currentStagedImages) : updater;
    if (controlledImages === undefined) {
      setInternalStagedImages(next);
    }
    onChangeImages?.(next);
  };

  const handleImageFileChange = (e: ChangeEvent<HTMLInputElement>) => {
    if (e.target.files && e.target.files.length > 0) {
      const selected = Array.from(e.target.files);
      handleUpdateImages((prev) => appendStagedImages(prev, selected));
    }
    e.target.value = "";
  };

  const handleRemoveStagedImage = (index: number) => {
    handleUpdateImages((prev) => prev.filter((_, i) => i !== index));
  };

  const handleContainerDragOver = (e: DragEvent<HTMLDivElement>) => {
    if (disabled) return;
    if (
      e.dataTransfer?.types?.includes("application/x-verischolar-path") &&
      (!e.dataTransfer.files || e.dataTransfer.files.length === 0)
    ) {
      return;
    }
    e.preventDefault();
    setIsDragOver(true);
  };

  const handleContainerDragLeave = (_e: DragEvent<HTMLDivElement>) => {
    if (disabled) return;
    setIsDragOver(false);
  };

  const handleContainerDrop = (e: DragEvent<HTMLDivElement>) => {
    if (disabled) return;
    setIsDragOver(false);
    const files = e.dataTransfer?.files ? Array.from(e.dataTransfer.files) : [];
    const validImages = files.filter(isValidImageFile);
    if (validImages.length > 0) {
      e.preventDefault();
      e.stopPropagation();
      handleUpdateImages((prev) => appendStagedImages(prev, validImages));
    }
  };

  const handleTextareaPaste = (e: ClipboardEvent<HTMLTextAreaElement>) => {
    if (disabled) return;
    const pastedImages = extractImageFilesFromClipboard(e.clipboardData);
    if (pastedImages.length > 0) {
      handleUpdateImages((prev) => appendStagedImages(prev, pastedImages));
      const plainText = e.clipboardData?.getData?.("text/plain") || "";
      if (!plainText) {
        e.preventDefault();
      }
    }
  };

  const handleUpdateActiveSkill = (skill: string | null) => {
    if (controlledActiveSkill === undefined) {
      setInternalActiveSkill(skill);
    }
    onSelectSkill?.(skill);
  };

  const handleUpdateMentions = (nextMentions: string[]) => {
    if (controlledMentions === undefined) {
      setInternalMentions(nextMentions);
    }
    onChangeMentions?.(nextMentions);
  };

  const [cursorPos, setCursorPos] = useState<number>(value.length);
  const [dismissedKey, setDismissedKey] = useState<string | null>(null);
  const [menuSelectedIndex, setMenuSelectedIndex] = useState<number>(-1);

  // Derive trigger immediately preceding cursor: /(^|\s)(\/|\@)([^\s]*)$/
  const deriveTrigger = (
    text: string,
    currentPos: number,
    el: HTMLTextAreaElement | null
  ) => {
    const hasSkills = Boolean(skills && skills.length > 0);
    const hasPaths = Boolean(workspacePaths && workspacePaths.length > 0);
    if (!hasSkills && !hasPaths) return null;

    const isFocused =
      typeof document !== "undefined" && el
        ? document.activeElement === el
        : false;

    // If focused, respect current cursor position; if unfocused (e.g. test or programmatic edit where selectionStart defaults to 0), use text.length
    const effectivePos = isFocused ? currentPos : text.length;
    const textBefore = text.slice(0, effectivePos);
    const match = textBefore.match(/(^|\s)(\/|\@)([^\s]*)$/);
    if (!match) return null;

    const prefixWhitespace = match[1] || "";
    const triggerChar = match[2]; // '/' or '@'
    const query = match[3] || "";
    const triggerIndex = (match.index ?? 0) + prefixWhitespace.length;

    if (triggerChar === "/" && hasSkills) {
      return { type: "skill" as const, query, triggerIndex };
    }
    if (triggerChar === "@" && hasPaths) {
      return { type: "mention" as const, query, triggerIndex };
    }
    return null;
  };

  const activeTrigger = deriveTrigger(value, cursorPos, textareaRef.current);
  const activeTriggerKey = activeTrigger
    ? `${activeTrigger.type}:${activeTrigger.triggerIndex}:${activeTrigger.query}`
    : null;

  const isMenuOpen = Boolean(activeTrigger && activeTriggerKey !== dismissedKey);

  // Clear dismissedKey whenever trigger becomes null
  useEffect(() => {
    if (!activeTrigger) {
      setDismissedKey(null);
    }
  }, [activeTriggerKey]);

  useEffect(() => {
    setMenuSelectedIndex(-1);
  }, [activeTriggerKey]);

  const updateCursorFromEvent = (
    e: React.SyntheticEvent<HTMLTextAreaElement>
  ) => {
    if (typeof e.currentTarget.selectionStart === "number") {
      setCursorPos(e.currentTarget.selectionStart);
    }
  };

  const handleTextChange = (e: React.ChangeEvent<HTMLTextAreaElement>) => {
    const nextVal = e.target.value;
    const nextPos =
      typeof e.currentTarget.selectionStart === "number"
        ? e.currentTarget.selectionStart
        : nextVal.length;
    setCursorPos(nextPos);
    setDismissedKey(null);
    onChange(nextVal);
  };

  const storeModel = useDashboardStore((s) => s.selectedModel);
  const reasoningEffort = useDashboardStore((s) => s.reasoningEffort);
  const setStoreModel = useDashboardStore((s) => s.setSelectedModel);

  const activeModel: string = controlledModel || storeModel;

  // Auto-resize textarea height
  useEffect(() => {
    if (textareaRef.current) {
      textareaRef.current.style.height = "auto";
      textareaRef.current.style.height = `${Math.min(textareaRef.current.scrollHeight, 220)}px`;
    }
  }, [value]);

  // Programmatic focus trigger (e.g. fill-only follow-up chip click)
  useEffect(() => {
    if (focusTrigger && focusTrigger > 0 && textareaRef.current) {
      textareaRef.current.focus();
    }
  }, [focusTrigger]);

  // Focus textarea when a new quote chip is queued
  useEffect(() => {
    const nextCount = queuedQuotes?.length ?? 0;
    if (nextCount > prevQuotesCountRef.current && textareaRef.current) {
      textareaRef.current.focus();
    }
    prevQuotesCountRef.current = nextCount;
  }, [queuedQuotes?.length]);

  const handleSelectSkillItem = (
    skill: ComposerSkillItem,
    trigger: { query: string; triggerIndex: number }
  ) => {
    handleUpdateActiveSkill(skill.name);
    const prefix = value.slice(0, trigger.triggerIndex);
    const suffix = value.slice(trigger.triggerIndex + 1 + trigger.query.length);
    const nextVal = (prefix + suffix).replace(/^\s+/, "");
    onChange(nextVal);
    setDismissedKey(activeTriggerKey);
    setMenuSelectedIndex(-1);
  };

  const handleSelectMentionItem = (
    mention: ComposerMentionItem,
    trigger: { query: string; triggerIndex: number }
  ) => {
    const cleanPath =
      mention.isDir && !mention.path.endsWith("/") ? `${mention.path}/` : mention.path;
    const nextMentions = currentMentions.includes(cleanPath)
      ? currentMentions
      : [...currentMentions, cleanPath];
    handleUpdateMentions(nextMentions);

    const prefix = value.slice(0, trigger.triggerIndex);
    const suffix = value.slice(trigger.triggerIndex + 1 + trigger.query.length);
    const insertText = `@${cleanPath} `;
    const nextVal = prefix + insertText + suffix;
    onChange(nextVal);
    setDismissedKey(activeTriggerKey);
    setMenuSelectedIndex(-1);
  };

  const handleRemoveSkill = () => {
    handleUpdateActiveSkill(null);
  };

  const handleRemoveMention = (path: string) => {
    const nextMentions = currentMentions.filter((m) => m !== path);
    handleUpdateMentions(nextMentions);
    const escaped = path.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
    const nextVal = value.replace(new RegExp(`@${escaped}\\s*`, "g"), "").trim();
    onChange(nextVal);
  };

  const handleKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (isMenuOpen && activeTrigger) {
      const filteredSkills =
        activeTrigger.type === "skill"
          ? (skills || []).filter(
              (s) =>
                s.command.toLowerCase().includes(activeTrigger.query.toLowerCase()) ||
                s.name.toLowerCase().includes(activeTrigger.query.toLowerCase()) ||
                s.description.toLowerCase().includes(activeTrigger.query.toLowerCase())
            )
          : [];

      const filteredMentions =
        activeTrigger.type === "mention"
          ? (workspacePaths || [])
              .filter((m) =>
                m.path.toLowerCase().includes(activeTrigger.query.toLowerCase())
              )
              .sort((a, b) => {
                if (a.isDir && !b.isDir) return -1;
                if (!a.isDir && b.isDir) return 1;
                return a.path.localeCompare(b.path);
              })
          : [];

      const totalItems =
        activeTrigger.type === "skill" ? filteredSkills.length : filteredMentions.length;

      if (e.key === "ArrowDown") {
        e.preventDefault();
        setMenuSelectedIndex((prev) => {
          if (totalItems === 0) return -1;
          if (prev === -1) return 0;
          return (prev + 1) % totalItems;
        });
        return;
      }

      if (e.key === "ArrowUp") {
        e.preventDefault();
        setMenuSelectedIndex((prev) => {
          if (totalItems === 0) return -1;
          if (prev <= 0) return totalItems - 1;
          return prev - 1;
        });
        return;
      }

      if ((e.key === "Enter" || e.key === "Tab") && !e.shiftKey) {
        if (menuSelectedIndex >= 0 && menuSelectedIndex < totalItems) {
          e.preventDefault();
          if (activeTrigger.type === "skill") {
            const chosen = filteredSkills[menuSelectedIndex];
            if (chosen) {
              handleSelectSkillItem(chosen, activeTrigger);
            }
          } else {
            const chosen = filteredMentions[menuSelectedIndex];
            if (chosen) {
              handleSelectMentionItem(chosen, activeTrigger);
            }
          }
          return;
        }
      }

      if (e.key === "Escape") {
        e.preventDefault();
        setDismissedKey(activeTriggerKey);
        return;
      }
    }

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
    const activeQuotes = queuedQuotes ?? [];
    const hasQuotes = activeQuotes.length > 0;
    const activeImages = currentStagedImages;
    const hasImages = activeImages.length > 0;
    if ((!trimmed && !hasQuotes && !hasImages) || disabled) return;

    // Fallback-parse leading /<valid-command> if activeSkill is not already set
    let effectiveSkill = currentActiveSkill;
    let textToSend =
      trimmed ||
      (hasQuotes
        ? activeQuotes.length === 1
          ? "Explain or review this quoted section."
          : "Explain or review these quoted sections."
        : "Analyze this uploaded image or formula.");

    if (trimmed && !effectiveSkill && skills && skills.length > 0) {
      const slashMatch = trimmed.match(/^\/([a-zA-Z0-9_\-]+)(?:\s+(.*))?$/s);
      if (slashMatch) {
        const cmdName = slashMatch[1].toLowerCase();
        const matchedSkill = skills.find(
          (s) =>
            s.name.toLowerCase() === cmdName ||
            s.command.toLowerCase().replace(/^\//, "") === cmdName
        );
        if (matchedSkill) {
          effectiveSkill = matchedSkill.name;
          textToSend = trimmed;
        }
      }
    }

    // Extract any @path mentions from text
    const extractedMentions = trimmed ? extractMentionsFromText(trimmed) : [];
    const combinedMentions = Array.from(
      new Set([...currentMentions, ...extractedMentions])
    );

    const hasOptions = Boolean(
      effectiveSkill || combinedMentions.length > 0 || hasQuotes || hasImages
    );
    if (hasOptions) {
      onSend(textToSend, {
        activeSkill: effectiveSkill,
        mentions: combinedMentions,
        ...(hasQuotes ? { quotes: activeQuotes } : {}),
        ...(hasImages ? { images: activeImages } : {}),
      });
    } else {
      onSend(textToSend);
    }

    if (controlledActiveSkill === undefined) {
      setInternalActiveSkill(null);
    }
    if (controlledMentions === undefined) {
      setInternalMentions([]);
    }
    if (hasImages) {
      handleUpdateImages([]);
    }
  };

  const handleSelectModel = (modelId: string) => {
    if (onSelectModel) {
      onSelectModel(modelId);
    } else {
      setStoreModel(modelId);
    }
    setIsModelSelectorOpen(false);
  };

  const hasText = value.trim().length > 0;
  const hasQuotes = Boolean(queuedQuotes && queuedQuotes.length > 0);
  const hasImages = currentStagedImages.length > 0;
  const canSend = (hasText || hasQuotes || hasImages) && !disabled && !isGenerating;

  return (
    <div className={cn("w-full max-w-3xl md:max-w-4xl mx-auto px-4 select-text relative", className)}>
      {/* Quick Action Chips above pill container */}
      {quickActionsSlot && <div className="mb-2 relative z-10">{quickActionsSlot}</div>}

      {/* Main Rounded-3xl Pill Container */}
      <div
        data-testid="chat-input-pill-container"
        onDragOver={handleContainerDragOver}
        onDragLeave={handleContainerDragLeave}
        onDrop={handleContainerDrop}
        className={cn(
          "transition-all duration-200 relative z-30 rounded-3xl shadow-[0_4px_24px_rgba(0,0,0,0.05)] dark:shadow-[0_8px_32px_rgba(0,0,0,0.45)] border",
          isDragOver
            ? "border-[#cc785c] ring-3 ring-[#cc785c]/25 bg-[#cc785c]/5 dark:bg-[#cc785c]/10"
            : "bg-[#fbf9f5] dark:bg-[#212120] border-[#e5dfd4] dark:border-[#38342e] focus-within:border-coral-500/50 dark:focus-within:border-[#cc785c]/60 focus-within:ring-3 focus-within:ring-coral-500/10 dark:focus-within:ring-[#cc785c]/15"
        )}
      >
        {/* Floating Command Menu */}
        {isMenuOpen && activeTrigger && (
          <ComposerCommandMenu
            type={activeTrigger.type}
            skills={skills}
            workspacePaths={workspacePaths}
            filterQuery={activeTrigger.query}
            selectedIndex={menuSelectedIndex}
            onSelectSkill={(skill) => {
              handleSelectSkillItem(skill, activeTrigger);
            }}
            onSelectMention={(mention) => {
              handleSelectMentionItem(mention, activeTrigger);
            }}
            onHoverIndex={(idx) => setMenuSelectedIndex(idx)}
          />
        )}

        {/* Staged Image / Formula Chips Bar */}
        <AttachmentChipsBar
          variant="composer"
          stagedImages={currentStagedImages}
          onRemoveImage={handleRemoveStagedImage}
        />

        {/* Queued Quote Chips Bar */}
        <QuoteChipsBar
          quotes={queuedQuotes}
          variant="composer"
          onRemoveQuote={onRemoveQuote}
          onQuoteClick={onQuoteClick}
        />

        {/* Active Pills Bar (Skill and Mentions) */}
        {(currentActiveSkill || (currentMentions && currentMentions.length > 0)) && (
          <div className="flex flex-wrap items-center gap-1.5 px-4 pt-3 pb-0.5">
            {currentActiveSkill && (
              <span
                data-testid="active-skill-chip"
                className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-medium bg-coral-500/15 text-coral-700 dark:text-coral-300 border border-coral-500/30 animate-in fade-in"
              >
                <Sparkles className="w-3 h-3 text-coral-600 dark:text-coral-400" />
                <span>/{currentActiveSkill}</span>
                <button
                  type="button"
                  data-testid="remove-skill-chip"
                  aria-label="Remove skill"
                  onClick={handleRemoveSkill}
                  className="hover:bg-coral-500/20 rounded-full p-0.5 transition-colors cursor-pointer"
                >
                  <X className="w-3 h-3" />
                </button>
              </span>
            )}

            {currentMentions.map((path) => (
              <span
                key={path}
                data-testid={`mention-pill-${path}`}
                className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-medium bg-sky-500/15 text-sky-700 dark:text-sky-300 border border-sky-500/30 animate-in fade-in font-sans text-[11px]"
              >
                <span>@{path}</span>
                <button
                  type="button"
                  data-testid={`remove-mention-${path}`}
                  aria-label={`Remove mention ${path}`}
                  onClick={() => handleRemoveMention(path)}
                  className="hover:bg-sky-500/20 rounded-full p-0.5 transition-colors cursor-pointer font-sans"
                >
                  <X className="w-3 h-3" />
                </button>
              </span>
            ))}
          </div>
        )}

        {/* Text Area Input */}
        <div className="px-4 pt-3.5 pb-1">
          <textarea
            ref={textareaRef}
            data-testid={inputTestId}
            value={value}
            onChange={handleTextChange}
            onClick={updateCursorFromEvent}
            onKeyUp={updateCursorFromEvent}
            onSelect={updateCursorFromEvent}
            onKeyDown={handleKeyDown}
            onPaste={handleTextareaPaste}
            placeholder={placeholder}
            disabled={disabled}
            rows={1}
            className="w-full bg-transparent text-ink dark:text-[#f5f3ed] placeholder-muted/70 dark:placeholder-zinc-500 text-sm sm:text-base focus:outline-none resize-none min-h-[44px] max-h-[220px] leading-relaxed font-anthropic-sans"
          />
        </div>

        {/* Bottom Controls Strip */}
        <div className="flex items-center justify-between px-3 pb-2.5 pt-0.5">
          {/* Left Slot */}
          <div className="flex items-center gap-1.5">
            <input
              ref={imageInputRef}
              data-testid="composer-image-input"
              type="file"
              accept={IMAGE_ACCEPT_ATTRIBUTE}
              multiple
              className="hidden"
              aria-label="Attach image or formula"
              onChange={handleImageFileChange}
            />
            <button
              type="button"
              data-testid="composer-plus-attach-btn"
              aria-label="Attach image or formula"
              title="Attach image or formula (+)"
              disabled={disabled}
              onClick={() => imageInputRef.current?.click()}
              className="w-8 h-8 rounded-full flex items-center justify-center text-muted hover:text-ink dark:text-zinc-400 dark:hover:text-zinc-100 hover:bg-black/5 dark:hover:bg-white/10 transition-colors cursor-pointer disabled:opacity-40 disabled:cursor-not-allowed"
            >
              <Plus className="w-4 h-4" />
            </button>
            {leftToolbarSlot}
          </div>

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
                  aria-label={`Select AI model (current: ${activeModel})`}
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
                  selectedModel={activeModel}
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
                  aria-label={`Configure reasoning (${getModelDisplayName(activeModel)})`}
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
                  <span className="sr-only">Socratic reasoning</span>
                </button>
                <ReasoningPopover
                  isOpen={isReasoningOpen}
                  onClose={() => setIsReasoningOpen(false)}
                  align={popoverAlign === "center" ? "right" : popoverAlign}
                />
              </div>
            )}

            {/* Circular Send / Stop Button */}
            <button
              type="button"
              data-testid="send-msg-btn"
              onClick={handleSend}
              disabled={!canSend && !isGenerating}
              aria-label={isGenerating ? "Processing..." : (sendAriaLabel || "Send prompt")}
              title={
                sendTitle ||
                (isGenerating
                  ? "Processing..."
                  : canSend
                  ? `${sendAriaLabel || "Send prompt"} (Enter)`
                  : "Type a prompt to send")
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
