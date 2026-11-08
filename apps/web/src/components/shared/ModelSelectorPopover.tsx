import { useEffect, useRef } from "react";
import {
  Check,
  Moon,
  Globe,
  Sun,
  Sparkles,
  type LucideIcon,
} from "lucide-react";
import { useDashboardStore } from "@/features/dashboard/stores/useDashboardStore";

export interface FlagshipModelOption {
  id: string;
  name: string;
  badge: string;
  description: string;
  pricing: string; // e.g. "$0.1 / $0.5 MTok"
  contextWindow: string; // "1.05M"
  cutoff: string;
  reasoningEfforts: string[];
  badgeColorClass: string;
  icon: LucideIcon;
}

// Backward-compatibility alias
export type OpenAIModelOption = FlagshipModelOption;
export type OpenAIModelId = string;

export const FLAGSHIP_MODELS: FlagshipModelOption[] = [
  {
    id: "gpt-6-luna",
    name: "GPT-6 Luna",
    badge: "Default • Efficient",
    description: "Our most efficient model for focused, high-volume tasks.",
    pricing: "$0.1 / $0.5 MTok",
    contextWindow: "1.05M",
    cutoff: "May 18, 2026",
    reasoningEfforts: ["none", "low", "medium", "high", "xhigh", "max"],
    badgeColorClass: "text-emerald-400 bg-emerald-400/10 border-emerald-400/25",
    icon: Moon,
  },
  {
    id: "gpt-6.1-terra",
    name: "GPT-6.1 Terra",
    badge: "Writing & Visual",
    description: "A fast, efficient model for visual reasoning, precise computer use, and clear, natural writing.",
    pricing: "$1 / $5 MTok",
    contextWindow: "1.05M",
    cutoff: "Jun 1, 2026",
    reasoningEfforts: ["none", "low", "medium", "high", "xhigh", "max"],
    badgeColorClass: "text-teal-400 bg-teal-400/10 border-teal-400/25",
    icon: Globe,
  },
  {
    id: "gpt-6.1-sol",
    name: "GPT-6.1 Sol",
    badge: "Near-Astra",
    description: "Near-Astra performance for complex work at a lower cost.",
    pricing: "$2 / $10 MTok",
    contextWindow: "1.05M",
    cutoff: "Apr 30, 2026",
    reasoningEfforts: ["low", "medium", "high", "xhigh", "max"],
    badgeColorClass: "text-amber-400 bg-amber-400/10 border-amber-400/25",
    icon: Sun,
  },
  {
    id: "gpt-6-astra",
    name: "GPT-6 Astra",
    badge: "Flagship Frontier",
    description: "Our most capable model for the most demanding work.",
    pricing: "$10 / $50 MTok",
    contextWindow: "1.05M",
    cutoff: "Apr 30, 2026",
    reasoningEfforts: ["low", "medium", "high", "xhigh", "max"],
    badgeColorClass: "text-purple-400 bg-purple-400/10 border-purple-400/25",
    icon: Sparkles,
  },
];

export const PRIMARY_MODELS = FLAGSHIP_MODELS;
export const SECONDARY_MODELS: FlagshipModelOption[] = [];
export const ALL_OPENAI_MODELS = FLAGSHIP_MODELS;

export function getModelDisplayName(modelId: string): string {
  const match = FLAGSHIP_MODELS.find((m) => m.id === modelId);
  if (match) return match.name;
  if (modelId === "gpt-6-luna") return "GPT-6 Luna";
  if (modelId === "gpt-6.1-terra") return "GPT-6.1 Terra";
  if (modelId === "gpt-6.1-sol") return "GPT-6.1 Sol";
  if (modelId === "gpt-6-astra") return "GPT-6 Astra";
  return modelId;
}

export interface ModelSelectorPopoverProps {
  isOpen: boolean;
  onClose: () => void;
  selectedModel?: string;
  onSelectModel?: (modelId: string) => void;
  align?: "left" | "right" | "center";
  position?: "top" | "bottom";
  className?: string;
}

export function ModelSelectorPopover({
  isOpen,
  onClose,
  selectedModel: controlledSelectedModel,
  onSelectModel,
  align = "right",
  position = "top",
  className = "",
}: ModelSelectorPopoverProps) {
  const popoverRef = useRef<HTMLDivElement>(null);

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

  const posClass = position === "bottom" ? "top-full mt-2" : "bottom-full mb-3";

  return (
    <div
      ref={popoverRef}
      role="dialog"
      aria-label="Chọn mô hình AI"
      data-testid="model-selector-popover"
      className={`absolute ${posClass} ${alignClass} z-50 w-80 max-w-[min(320px,calc(100vw-24px))] max-h-[min(480px,calc(100vh-140px))] overflow-y-auto scrollbar-thin p-2.5 rounded-2xl bg-[#212120] text-white border border-[#38342e] shadow-[0_12px_36px_rgba(0,0,0,0.5)] select-none animate-in fade-in zoom-in-95 duration-150 ${className}`}
    >
      {/* Header */}
      <div className="px-2.5 py-1.5 mb-1.5 flex items-center justify-between border-b border-white/5">
        <span className="text-xs font-semibold text-zinc-300 tracking-wider uppercase">
          Mô hình OpenAI Flagship
        </span>
        <span className="text-[10px] text-zinc-500 font-mono">v6 / Flagship</span>
      </div>

      {/* Model List */}
      <div className="space-y-1">
        {FLAGSHIP_MODELS.map((model) => {
          const isSelected = activeModel === model.id;
          const Icon = model.icon;
          return (
            <button
              key={model.id}
              type="button"
              data-testid={`model-option-${model.id}`}
              onClick={() => handleSelect(model.id)}
              title={`${model.name} (${model.badge}) • Ctx: ${model.contextWindow} • Pricing: ${model.pricing} • Cutoff: ${model.cutoff}`}
              className={`w-full flex items-start justify-between p-2.5 rounded-xl text-left transition-colors cursor-pointer group ${
                isSelected
                  ? "bg-white/10 text-white font-medium"
                  : "text-zinc-300 hover:bg-white/5 hover:text-white"
              }`}
            >
              <div className="flex items-start gap-2.5 min-w-0 flex-1">
                <Icon
                  className={`w-4 h-4 mt-0.5 shrink-0 transition-colors ${
                    isSelected ? "text-sky-400" : "text-zinc-500 group-hover:text-zinc-300"
                  }`}
                />
                <div className="truncate flex-1">
                  <div className="text-xs font-medium leading-none flex items-center gap-1.5">
                    <span>{model.name}</span>
                    {isSelected && (
                      <Check className="w-3.5 h-3.5 text-sky-400 stroke-[2.5]" />
                    )}
                  </div>
                  <div className="text-[10px] text-zinc-400 truncate mt-1">
                    {model.description}
                  </div>
                  <div className="text-[9px] text-zinc-500 font-mono mt-0.5 flex items-center gap-2">
                    <span>{model.contextWindow} ctx</span>
                    <span>•</span>
                    <span>{model.pricing}</span>
                  </div>
                </div>
              </div>
              <span
                className={`text-[10px] px-1.5 py-0.5 rounded-md border font-medium shrink-0 ml-2 mt-0.5 ${model.badgeColorClass}`}
              >
                {model.badge}
              </span>
            </button>
          );
        })}
      </div>
    </div>
  );
}
