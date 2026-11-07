import { useEffect, useRef, useState } from "react";
import {
  Check,
  ChevronDown,
  ChevronUp,
  Sparkles,
  Zap,
  Brain,
  Cpu,
  Layers,
  Clock,
} from "lucide-react";
import { useDashboardStore } from "@/features/dashboard/stores/useDashboardStore";

export interface OpenAIModelOption {
  id: string;
  name: string;
  badge: string;
  description: string;
  badgeColorClass: string;
  icon: typeof Sparkles;
  isSecondary?: boolean;
}

export const PRIMARY_MODELS: OpenAIModelOption[] = [
  {
    id: "gpt-4o-mini",
    name: "GPT-4o mini",
    badge: "Fast",
    description: "Nhanh, thông minh và tiết kiệm cho tác vụ hàng ngày",
    badgeColorClass: "text-emerald-400 bg-emerald-400/10 border-emerald-400/25",
    icon: Zap,
  },
  {
    id: "gpt-4o",
    name: "GPT-4o",
    badge: "Flagship",
    description: "Mô hình đa phương thức hàng đầu cho nghiên cứu chuyên sâu",
    badgeColorClass: "text-sky-400 bg-sky-400/10 border-sky-400/25",
    icon: Sparkles,
  },
  {
    id: "o3-mini",
    name: "o3-mini",
    badge: "Reasoning",
    description: "Mô hình suy luận tốc độ cao cho khoa học và lập trình",
    badgeColorClass: "text-purple-400 bg-purple-400/10 border-purple-400/25",
    icon: Brain,
  },
  {
    id: "o1",
    name: "o1",
    badge: "Deep Think",
    description: "Suy luận đa tầng chuyên sâu cho các bài toán học thuật khó",
    badgeColorClass: "text-indigo-400 bg-indigo-400/10 border-indigo-400/25",
    icon: Cpu,
  },
];

export const SECONDARY_MODELS: OpenAIModelOption[] = [
  {
    id: "gpt-4.1",
    name: "GPT-4.1",
    badge: "New",
    description: "Thế hệ mô hình flagship mới với ngữ cảnh siêu dài",
    badgeColorClass: "text-amber-400 bg-amber-400/10 border-amber-400/25",
    icon: Layers,
    isSecondary: true,
  },
  {
    id: "gpt-4.1-mini",
    name: "GPT-4.1 mini",
    badge: "Balanced",
    description: "Cân bằng tối ưu giữa hiệu năng và độ nhạy bén",
    badgeColorClass: "text-teal-400 bg-teal-400/10 border-teal-400/25",
    icon: Zap,
    isSecondary: true,
  },
  {
    id: "o1-mini",
    name: "o1-mini",
    badge: "STEM",
    description: "Mô hình suy luận tinh gọn chuyên biệt cho toán và kỹ thuật",
    badgeColorClass: "text-cyan-400 bg-cyan-400/10 border-cyan-400/25",
    icon: Brain,
    isSecondary: true,
  },
  {
    id: "gpt-4-turbo",
    name: "GPT-4 Turbo",
    badge: "Legacy",
    description: "Phiên bản kinh điển ổn định cho các dự án dài hạn",
    badgeColorClass: "text-zinc-400 bg-zinc-400/10 border-zinc-500/25",
    icon: Clock,
    isSecondary: true,
  },
];

export const ALL_OPENAI_MODELS: OpenAIModelOption[] = [
  ...PRIMARY_MODELS,
  ...SECONDARY_MODELS,
];

export function getModelDisplayName(modelId: string): string {
  const match = ALL_OPENAI_MODELS.find((m) => m.id === modelId);
  return match?.name ?? modelId;
}

export interface ModelSelectorPopoverProps {
  isOpen: boolean;
  onClose: () => void;
  selectedModel?: string;
  onSelectModel?: (modelId: string) => void;
  align?: "left" | "right" | "center";
  className?: string;
}

export function ModelSelectorPopover({
  isOpen,
  onClose,
  selectedModel: controlledSelectedModel,
  onSelectModel,
  align = "right",
  className = "",
}: ModelSelectorPopoverProps) {
  const popoverRef = useRef<HTMLDivElement>(null);
  const [showSecondary, setShowSecondary] = useState(false);

  const storeSelectedModel = useDashboardStore((s) => s.selectedModel);
  const setSelectedModel = useDashboardStore((s) => s.setSelectedModel);

  const activeModel = controlledSelectedModel ?? storeSelectedModel;

  // Close on Escape or click outside
  useEffect(() => {
    if (!isOpen) return;

    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        onClose();
      }
    };

    const handleClickOutside = (e: MouseEvent) => {
      if (
        popoverRef.current &&
        !popoverRef.current.contains(e.target as Node)
      ) {
        onClose();
      }
    };

    document.addEventListener("keydown", handleKeyDown);
    document.addEventListener("mousedown", handleClickOutside);

    return () => {
      document.removeEventListener("keydown", handleKeyDown);
      document.removeEventListener("mousedown", handleClickOutside);
    };
  }, [isOpen, onClose]);

  if (!isOpen) return null;

  const handleSelect = (modelId: string) => {
    if (onSelectModel) {
      onSelectModel(modelId);
    } else if (setSelectedModel) {
      setSelectedModel(modelId);
    }
    onClose();
  };

  const alignClass =
    align === "left"
      ? "left-0"
      : align === "center"
      ? "left-1/2 -translate-x-1/2"
      : "right-0";

  return (
    <div
      ref={popoverRef}
      role="dialog"
      aria-label="Chọn mô hình AI"
      data-testid="model-selector-popover"
      className={`absolute bottom-full mb-3 ${alignClass} z-50 w-72 p-2.5 rounded-2xl bg-[#212120] text-white border border-[#38342e] shadow-[0_12px_36px_rgba(0,0,0,0.5)] select-none animate-in fade-in zoom-in-95 duration-150 ${className}`}
    >
      {/* Header */}
      <div className="px-2.5 py-1.5 mb-1 flex items-center justify-between border-b border-white/5">
        <span className="text-xs font-semibold text-zinc-300 tracking-wider uppercase">
          Mô hình OpenAI
        </span>
        <span className="text-[10px] text-zinc-500 font-mono">v1 / GPT</span>
      </div>

      {/* Primary Model List */}
      <div className="space-y-1">
        {PRIMARY_MODELS.map((model) => {
          const isSelected = activeModel === model.id;
          const Icon = model.icon;
          return (
            <button
              key={model.id}
              type="button"
              data-testid={`model-option-${model.id}`}
              onClick={() => handleSelect(model.id)}
              className={`w-full flex items-center justify-between px-2.5 py-2 rounded-xl text-left transition-colors cursor-pointer group ${
                isSelected
                  ? "bg-white/10 text-white font-medium"
                  : "text-zinc-300 hover:bg-white/5 hover:text-white"
              }`}
            >
              <div className="flex items-center gap-2.5 min-w-0">
                <Icon
                  className={`w-4 h-4 shrink-0 transition-colors ${
                    isSelected ? "text-sky-400" : "text-zinc-500 group-hover:text-zinc-300"
                  }`}
                />
                <div className="truncate">
                  <div className="text-xs font-medium leading-none flex items-center gap-1.5">
                    <span>{model.name}</span>
                    {isSelected && (
                      <Check className="w-3.5 h-3.5 text-sky-400 stroke-[2.5]" />
                    )}
                  </div>
                  <div className="text-[10px] text-zinc-400 truncate mt-0.5 max-w-[150px]">
                    {model.description}
                  </div>
                </div>
              </div>
              <span
                className={`text-[10px] px-1.5 py-0.5 rounded-md border font-medium shrink-0 ml-1.5 ${model.badgeColorClass}`}
              >
                {model.badge}
              </span>
            </button>
          );
        })}
      </div>

      {/* Secondary Models (Expandable) */}
      {showSecondary && (
        <div className="mt-1 pt-1 border-t border-white/5 space-y-1 animate-in fade-in slide-in-from-top-1 duration-150">
          {SECONDARY_MODELS.map((model) => {
            const isSelected = activeModel === model.id;
            const Icon = model.icon;
            return (
              <button
                key={model.id}
                type="button"
                data-testid={`model-option-${model.id}`}
                onClick={() => handleSelect(model.id)}
                className={`w-full flex items-center justify-between px-2.5 py-2 rounded-xl text-left transition-colors cursor-pointer group ${
                  isSelected
                    ? "bg-white/10 text-white font-medium"
                    : "text-zinc-300 hover:bg-white/5 hover:text-white"
                }`}
              >
                <div className="flex items-center gap-2.5 min-w-0">
                  <Icon
                    className={`w-4 h-4 shrink-0 transition-colors ${
                      isSelected ? "text-sky-400" : "text-zinc-500 group-hover:text-zinc-300"
                    }`}
                  />
                  <div className="truncate">
                    <div className="text-xs font-medium leading-none flex items-center gap-1.5">
                      <span>{model.name}</span>
                      {isSelected && (
                        <Check className="w-3.5 h-3.5 text-sky-400 stroke-[2.5]" />
                      )}
                    </div>
                    <div className="text-[10px] text-zinc-400 truncate mt-0.5 max-w-[150px]">
                      {model.description}
                    </div>
                  </div>
                </div>
                <span
                  className={`text-[10px] px-1.5 py-0.5 rounded-md border font-medium shrink-0 ml-1.5 ${model.badgeColorClass}`}
                >
                  {model.badge}
                </span>
              </button>
            );
          })}
        </div>
      )}

      {/* Expand / Collapse Button ("Xem thêm" / "More models") */}
      <div className="mt-1 pt-1 border-t border-white/5">
        <button
          type="button"
          data-testid="toggle-more-models-btn"
          onClick={() => setShowSecondary((prev) => !prev)}
          className="w-full flex items-center justify-center gap-1 py-1.5 text-[11px] text-zinc-400 hover:text-white hover:bg-white/5 rounded-lg transition-colors cursor-pointer"
        >
          <span>
            {showSecondary ? "Thu gọn (Less)" : "Xem thêm (More models)"}
          </span>
          {showSecondary ? (
            <ChevronUp className="w-3 h-3 opacity-70" />
          ) : (
            <ChevronDown className="w-3 h-3 opacity-70" />
          )}
        </button>
      </div>
    </div>
  );
}
