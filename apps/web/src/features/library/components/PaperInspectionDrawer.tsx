import { useMemo } from "react";
import {
  X,
  BookOpen,
  Sparkles,
  ExternalLink,
  GitFork,
  ArrowUpRight,
  ArrowDownLeft,
  Calendar,
  Layers,
} from "lucide-react";
import type { LibraryGraphNode, LibraryGraphEdge } from "../types";
import { AcademicMarkdownRenderer } from "@/components/shared/AcademicMarkdownRenderer";
import { MathRenderer } from "@/components/shared/MathRenderer";
import { cn } from "@/lib/utils";

export interface PaperInspectionDrawerProps {
  isOpen: boolean;
  node: LibraryGraphNode | null;
  allNodes?: LibraryGraphNode[];
  allEdges?: LibraryGraphEdge[];
  onClose: () => void;
  onOpenReader?: (docId: string) => void;
  onAskAI?: (prompt: string) => void;
  onSelectNode?: (nodeId: string) => void;
  onViewWiki?: (node: LibraryGraphNode) => void;
}

interface FormulaItem {
  name: string;
  latex?: string;
  prerequisites?: string[];
  bottleneck_solved?: string;
}

interface BenchmarkItem {
  dataset: string;
  metric: string;
  score: string | number;
  unit?: string;
}

export function PaperInspectionDrawer({
  isOpen,
  node,
  allNodes = [],
  allEdges = [],
  onClose,
  onOpenReader,
  onAskAI,
  onSelectNode,
  onViewWiki,
}: PaperInspectionDrawerProps) {
  // 1. Derive connected citation genealogy and prerequisites
  const { priorWorks, derivativeWorks, prerequisites, connectedConcepts } = useMemo(() => {
    if (!node) {
      return { priorWorks: [], derivativeWorks: [], prerequisites: [], connectedConcepts: [] };
    }
    const nodeMap = new Map(allNodes.map((n) => [n.id, n]));
    const prior: LibraryGraphNode[] = [];
    const derivative: LibraryGraphNode[] = [];
    const prereqs: LibraryGraphNode[] = [];
    const concepts: LibraryGraphNode[] = [];

    allEdges.forEach((edge) => {
      const isSource = edge.source === node.id;
      const isTarget = edge.target === node.id;
      if (!isSource && !isTarget) return;

      const otherId = isSource ? edge.target : edge.source;
      const other = nodeMap.get(otherId);
      if (!other) return;

      const relationUpper = (edge.relation || "").toUpperCase();

      if (relationUpper === "REQUIRES") {
        if (isSource) {
          if (!prereqs.some((p) => p.id === other.id)) prereqs.push(other);
        }
      } else if (relationUpper === "CITES" || relationUpper === "CITATIONS") {
        if (isSource) {
          if (other.type === "Paper" && !prior.some((p) => p.id === other.id)) {
            prior.push(other);
          }
        } else {
          if (other.type === "Paper" && !derivative.some((d) => d.id === other.id)) {
            derivative.push(other);
          }
        }
      } else if (other.type === "Paper") {
        if (isSource) {
          if (!prior.some((p) => p.id === other.id)) prior.push(other);
        } else {
          if (!derivative.some((d) => d.id === other.id)) derivative.push(other);
        }
      } else if (
        other.type !== "Formula" &&
        other.type !== "Dataset" &&
        other.type !== "MetricResult"
      ) {
        if (!concepts.some((c) => c.id === other.id)) {
          concepts.push(other);
        }
      }
    });

    return {
      priorWorks: prior,
      derivativeWorks: derivative,
      prerequisites: prereqs,
      connectedConcepts: concepts,
    };
  }, [node, allNodes, allEdges]);

  // 2. Extract formulas from node metadata or adjacent Formula nodes
  const formulas = useMemo<FormulaItem[]>(() => {
    if (!node) return [];
    const list: FormulaItem[] = [];

    const rawFormulas = node.formulas || (node.metadata?.formulas as FormulaItem[]) || [];
    if (Array.isArray(rawFormulas)) {
      rawFormulas.forEach((f) => {
        if (f && (f.name || f.latex)) {
          list.push(f);
        }
      });
    }

    const nodeMap = new Map(allNodes.map((n) => [n.id, n]));
    allEdges.forEach((edge) => {
      if (edge.source === node.id || edge.target === node.id) {
        const otherId = edge.source === node.id ? edge.target : edge.source;
        const otherNode = nodeMap.get(otherId);
        if (otherNode && otherNode.type === "Formula") {
          if (Array.isArray(otherNode.formulas) && otherNode.formulas.length > 0) {
            otherNode.formulas.forEach((f) => {
              if (!list.some((existing) => existing.name === f.name || existing.latex === f.latex)) {
                list.push(f);
              }
            });
          } else if (!list.some((existing) => existing.name === otherNode.label)) {
            list.push({
              name: otherNode.label,
              latex:
                (otherNode.metadata?.latex as string) ||
                (otherNode.metadata?.formula as string) ||
                otherNode.label,
            });
          }
        }
      }
    });

    return list;
  }, [node, allNodes, allEdges]);

  // 3. Extract benchmarks from node metadata or adjacent Dataset/Metric nodes
  const benchmarks = useMemo<BenchmarkItem[]>(() => {
    if (!node) return [];
    const list: BenchmarkItem[] = [];

    const rawList = node.benchmarks || (node.metadata?.benchmarks as any[]) || [];
    if (Array.isArray(rawList)) {
      rawList.forEach((b) => {
        if (b) {
          list.push({
            dataset: b.dataset || b.dataset_name || "Dataset",
            metric: b.metric || b.metric_name || "Metric",
            score: b.value ?? b.score ?? "-",
            unit: b.unit,
          });
        }
      });
    }

    const nodeMap = new Map(allNodes.map((n) => [n.id, n]));
    allEdges.forEach((edge) => {
      if (edge.source === node.id || edge.target === node.id) {
        const otherId = edge.source === node.id ? edge.target : edge.source;
        const other = nodeMap.get(otherId);
        if (other && (other.type === "Dataset" || other.type === "MetricResult")) {
          const dsName = other.type === "Dataset" ? other.label : (other.metadata?.dataset as string) || "Dataset";
          const metricName = other.type === "MetricResult" ? other.label : (other.metadata?.metric as string) || "Metric";
          const scoreVal =
            (other.metadata?.score as string | number) ??
            (other.metadata?.value as string | number) ??
            other.label;
          if (!list.some((existing) => existing.dataset === dsName && existing.metric === metricName)) {
            list.push({
              dataset: dsName,
              metric: metricName,
              score: scoreVal,
            });
          }
        }
      }
    });

    return list;
  }, [node, allNodes, allEdges]);

  if (!isOpen || !node) {
    return null;
  }

  const year = node.metadata?.publication_year;
  const abstract = node.metadata?.abstract || "Không có tóm tắt cho thực thể này.";
  const citations = node.citation_count ?? node.degree ?? 0;

  return (
    <div
      data-testid="paper-inspection-drawer"
      className="absolute inset-0 z-30 flex flex-col bg-[#fdfcf9] dark:bg-[#1a1916] border-l border-[#e8e4dc] dark:border-[#2e2b26] shadow-xl animate-in slide-in-from-right duration-200 overflow-hidden"
    >
      {/* 1. Header Bar */}
      <div className="h-12 px-4 border-b border-[#ece8df] dark:border-[#282622] flex items-center justify-between shrink-0 bg-[#f8f6f0] dark:bg-[#1f1d1a]">
        <div className="flex items-center gap-2 overflow-hidden">
          <span className="text-xs font-semibold text-ink dark:text-zinc-100 font-anthropic-serif">
            Chi tiết Thực thể / Khái niệm
          </span>
          <span className="px-2 py-0.5 rounded text-[10px] font-sans font-medium uppercase tracking-wider bg-[#e8e4dc] dark:bg-[#2e2b26] text-ink dark:text-zinc-300">
            {node.type}
          </span>
          {node.community_label && (
            <span className="text-xs text-[#c15f3e] font-medium truncate max-w-[180px]">
              {node.community_label}
            </span>
          )}
        </div>
        <button
          type="button"
          onClick={onClose}
          aria-label="Close inspection drawer"
          className="p-1 rounded-md text-muted hover:text-ink dark:text-zinc-400 dark:hover:text-zinc-200 hover:bg-black/5 dark:hover:bg-white/5 transition-colors cursor-pointer"
        >
          <X className="w-4 h-4" />
        </button>
      </div>

      {/* 2. Scrollable Body */}
      <div className="flex-1 overflow-y-auto p-4 space-y-4 text-xs select-text">
        {/* Title */}
        <div>
          <h3 className="text-sm font-semibold font-anthropic-serif text-ink dark:text-zinc-100 leading-snug">
            {node.label}
          </h3>
          <div className="flex flex-wrap items-center gap-3 mt-2 text-muted dark:text-zinc-400 text-[11px]">
            {year && (
              <div className="flex items-center gap-1">
                <Calendar className="w-3 h-3" />
                <span>{year}</span>
              </div>
            )}
            <div className="flex items-center gap-1 font-sans tabular-nums">
              <GitFork className="w-3 h-3" />
              <span>{citations} citations</span>
            </div>
          </div>
        </div>

        {/* Abstract */}
        <div className="space-y-1.5 pt-2 border-t border-[#ece8df] dark:border-[#282622]">
          <span className="text-[11px] font-medium font-anthropic-serif text-ink-muted dark:text-zinc-400">
            Tóm tắt & Tổng quan
          </span>
          <div className="p-3 rounded-xl bg-[#f5f2eb] dark:bg-[#23211d] text-ink dark:text-zinc-200 text-xs leading-relaxed max-h-48 overflow-y-auto">
            <AcademicMarkdownRenderer content={abstract} />
          </div>
        </div>

        {/* Core Formulas Section */}
        {formulas.length > 0 && (
          <div className="space-y-2 pt-2 border-t border-[#ece8df] dark:border-[#282622]" data-testid="formula-section">
            <span className="text-[11px] font-medium text-ink-muted dark:text-zinc-400 flex items-center gap-1.5">
              <span className="text-[#0891b2] font-serif font-bold text-sm">∑</span>
              <span>Công thức cốt lõi ({formulas.length})</span>
            </span>
            <div className="space-y-2">
              {formulas.map((f, idx) => (
                <div
                  key={idx}
                  className="p-2.5 rounded-lg bg-white dark:bg-[#201e1a] border border-[#e8e4dc] dark:border-[#2e2b26] space-y-1.5 shadow-2xs"
                >
                  <div className="flex items-center justify-between text-[11px] font-medium text-ink dark:text-zinc-200">
                    <span>{f.name}</span>
                    {f.bottleneck_solved && (
                      <span className="text-[10px] text-amber-600 dark:text-amber-400 bg-amber-500/10 px-1.5 py-0.5 rounded">
                        {f.bottleneck_solved}
                      </span>
                    )}
                  </div>
                  <div className="math-renderer overflow-x-auto py-1 px-2 rounded bg-[#f5f2eb] dark:bg-[#181715] text-ink dark:text-zinc-100">
                    <MathRenderer math={f.latex || f.name} block />
                  </div>
                  {f.prerequisites && f.prerequisites.length > 0 && (
                    <div className="text-[10px] text-muted dark:text-zinc-400 flex items-center gap-1 flex-wrap">
                      <span>Tiền đề:</span>
                      {f.prerequisites.map((p, pIdx) => (
                        <span
                          key={pIdx}
                          className="px-1.5 py-0.2 rounded bg-[#ece8df] dark:bg-[#282622] text-ink dark:text-zinc-300 font-sans"
                        >
                          {p}
                        </span>
                      ))}
                    </div>
                  )}
                </div>
              ))}
            </div>
          </div>
        )}

        {/* Experimental Benchmark Results Table */}
        {benchmarks.length > 0 && (
          <div className="space-y-2 pt-2 border-t border-[#ece8df] dark:border-[#282622]" data-testid="benchmark-section">
            <span className="text-[11px] font-medium text-ink-muted dark:text-zinc-400 flex items-center gap-1.5">
              <span className="text-amber-600 dark:text-amber-500 font-serif font-bold text-sm">📊</span>
              <span>Bảng Kết quả Thực nghiệm ({benchmarks.length})</span>
            </span>
            <div className="rounded-lg border border-[#e8e4dc] dark:border-[#2e2b26] overflow-hidden bg-white dark:bg-[#201e1a]">
              <table className="w-full text-left text-[11px] border-collapse">
                <thead>
                  <tr className="bg-[#f5f2eb] dark:bg-[#262420] text-muted dark:text-zinc-400 border-b border-[#e8e4dc] dark:border-[#2e2b26]">
                    <th className="py-1.5 px-2.5 font-medium">Dataset</th>
                    <th className="py-1.5 px-2.5 font-medium">Metric</th>
                    <th className="py-1.5 px-2.5 font-medium text-right">Score</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#ece8df] dark:divide-[#282622]">
                  {benchmarks.map((b, idx) => (
                    <tr key={idx} className="hover:bg-[#faf8f4] dark:hover:bg-[#25231f]">
                      <td className="py-1.5 px-2.5 text-ink dark:text-zinc-200 font-medium">{b.dataset}</td>
                      <td className="py-1.5 px-2.5 text-muted dark:text-zinc-400 font-sans text-[10px]">{b.metric}</td>
                      <td className="py-1.5 px-2.5 text-right font-sans tabular-nums font-semibold text-[#c15f3e] dark:text-amber-500">
                        {b.score}
                        {b.unit ? ` ${b.unit}` : ""}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}

        {/* Citation Genealogy & Technical Prerequisites */}
        <div className="space-y-3 pt-2 border-t border-[#ece8df] dark:border-[#282622]" data-testid="genealogy-section">
          <div className="flex items-center gap-1.5 text-[11px] font-semibold text-ink-muted dark:text-zinc-400">
            <GitFork className="w-3.5 h-3.5 text-[#4f46e5]" />
            <span>Phả hệ trích dẫn & Tiền đề</span>
          </div>

          {/* Technical Prerequisites (REQUIRES) */}
          {prerequisites.length > 0 && (
            <div className="space-y-1">
              <span className="text-[10px] font-medium text-amber-600 dark:text-amber-400 flex items-center gap-1">
                <span>Tiền đề kỹ thuật (REQUIRES) ({prerequisites.length})</span>
              </span>
              <div className="space-y-1">
                {prerequisites.map((p) => (
                  <button
                    key={p.id}
                    type="button"
                    onClick={() => onSelectNode?.(p.id)}
                    className="w-full text-left p-1.5 rounded-lg bg-white dark:bg-[#201e1a] border border-[#e8e4dc] dark:border-[#2e2b26] hover:border-amber-500 transition-colors flex items-center justify-between group cursor-pointer"
                  >
                    <span className="truncate pr-2 font-medium text-ink dark:text-zinc-200">
                      {p.label}
                    </span>
                    <span className="text-[10px] text-muted font-sans">{p.type}</span>
                  </button>
                ))}
              </div>
            </div>
          )}

          {/* Prior Works Cited */}
          {priorWorks.length > 0 && (
            <div className="space-y-1">
              <span className="text-[10px] font-medium text-emerald-600 dark:text-emerald-400 flex items-center gap-1">
                <ArrowDownLeft className="w-3 h-3 text-[#059669]" />
                <span>Công trình trích dẫn trước ({priorWorks.length})</span>
              </span>
              <div className="space-y-1">
                {priorWorks.map((p) => (
                  <button
                    key={p.id}
                    type="button"
                    onClick={() => onSelectNode?.(p.id)}
                    className="w-full text-left p-1.5 rounded-lg bg-white dark:bg-[#201e1a] border border-[#e8e4dc] dark:border-[#2e2b26] hover:border-[#c15f3e] transition-colors flex items-center justify-between group cursor-pointer"
                  >
                    <span className="truncate pr-2 font-medium text-ink dark:text-zinc-200">
                      {p.label}
                    </span>
                    <ExternalLink className="w-3 h-3 text-muted group-hover:text-[#c15f3e] shrink-0" />
                  </button>
                ))}
              </div>
            </div>
          )}

          {/* Derivative Citations */}
          {derivativeWorks.length > 0 && (
            <div className="space-y-1">
              <span className="text-[10px] font-medium text-indigo-600 dark:text-indigo-400 flex items-center gap-1">
                <ArrowUpRight className="w-3 h-3 text-[#4f46e5]" />
                <span>Trích dẫn phái sinh ({derivativeWorks.length})</span>
              </span>
              <div className="space-y-1">
                {derivativeWorks.map((d) => (
                  <button
                    key={d.id}
                    type="button"
                    onClick={() => onSelectNode?.(d.id)}
                    className="w-full text-left p-1.5 rounded-lg bg-white dark:bg-[#201e1a] border border-[#e8e4dc] dark:border-[#2e2b26] hover:border-[#c15f3e] transition-colors flex items-center justify-between group cursor-pointer"
                  >
                    <span className="truncate pr-2 font-medium text-ink dark:text-zinc-200">
                      {d.label}
                    </span>
                    <ExternalLink className="w-3 h-3 text-muted group-hover:text-[#c15f3e] shrink-0" />
                  </button>
                ))}
              </div>
            </div>
          )}

          {prerequisites.length === 0 && priorWorks.length === 0 && derivativeWorks.length === 0 && (
            <div className="text-[11px] text-muted italic p-2 rounded bg-[#f5f2eb] dark:bg-[#23211d]">
              Chưa ghi nhận liên kết trích dẫn hoặc tiền đề trực tiếp trong thư viện.
            </div>
          )}
        </div>

        {/* Connected Concepts */}
        {connectedConcepts.length > 0 && (
          <div className="space-y-1.5 pt-2 border-t border-[#ece8df] dark:border-[#282622]">
            <span className="text-[11px] font-medium text-ink-muted dark:text-zinc-400 flex items-center gap-1">
              <Layers className="w-3 h-3 text-[#d97706]" />
              <span>Liên kết liên quan ({connectedConcepts.length})</span>
            </span>
            <div className="flex flex-wrap gap-1.5">
              {connectedConcepts.map((c) => (
                <span
                  key={c.id}
                  className="px-2 py-0.5 rounded-md text-[11px] bg-white dark:bg-[#201e1a] border border-[#e8e4dc] dark:border-[#2e2b26] text-ink dark:text-zinc-300"
                >
                  {c.label}
                </span>
              ))}
            </div>
          </div>
        )}
      </div>

      {/* 3. Action Bar */}
      <div className="p-3 border-t border-[#ece8df] dark:border-[#282622] bg-[#f8f6f0] dark:bg-[#1a1916] flex items-center gap-2 shrink-0">
        {(node.type === "Paper" || Boolean(node.metadata?.paper_id || node.metadata?.document_id)) && (
          <button
            type="button"
            onClick={() => {
              const docId =
                (node.metadata?.paper_id as string) ||
                (node.metadata?.document_id as string) ||
                node.id;
              onOpenReader?.(docId);
            }}
            className="flex-1 h-8 px-3 rounded-lg bg-[#c15f3e] hover:bg-[#a84f32] text-white font-medium text-xs flex items-center justify-center gap-1.5 shadow-xs transition-colors cursor-pointer"
          >
            <BookOpen className="w-3.5 h-3.5" />
            <span>Open in Reader</span>
          </button>
        )}

        {onViewWiki && (
          <button
            type="button"
            onClick={() => onViewWiki(node)}
            className="h-8 px-2.5 rounded-lg border border-[#e2dcd2] dark:border-[#33302b] bg-white dark:bg-[#201e1a] text-ink dark:text-zinc-200 hover:bg-[#f5f2eb] dark:hover:bg-[#282622] font-medium text-xs flex items-center justify-center gap-1.5 shadow-xs transition-colors cursor-pointer"
            title="Mở trong Wiki"
          >
            <BookOpen className="w-3.5 h-3.5 text-[#c15f3e]" />
            <span className="hidden sm:inline">Wiki ↗</span>
          </button>
        )}

        <button
          type="button"
          onClick={() => {
            const isPaperNode =
              node.type === "Paper" ||
              Boolean(node.metadata?.paper_id || node.metadata?.document_id);
            onAskAI?.(
              isPaperNode
                ? `Phân tích chi tiết đóng góp, phương pháp luận và các kết quả cốt lõi của bài báo "${node.label}".`
                : `Phân tích vai trò, cách ứng dụng và tài liệu liên quan đến thực thể "${node.label}" (${node.type || "Khái niệm"}).`
            );
          }}
          className={cn(
            "h-8 px-3 rounded-lg border border-[#e2dcd2] dark:border-[#33302b] bg-white dark:bg-[#201e1a] text-ink dark:text-zinc-200 hover:bg-[#f5f2eb] dark:hover:bg-[#282622] font-medium text-xs flex items-center justify-center gap-1.5 shadow-xs transition-colors cursor-pointer",
            node.type !== "Paper" &&
              !node.metadata?.paper_id &&
              !node.metadata?.document_id &&
              "flex-1"
          )}
          title="Hỏi AI về bài báo này"
        >
          <Sparkles className="w-3.5 h-3.5 text-[#c15f3e]" />
          <span>Ask AI About Paper</span>
        </button>
      </div>
    </div>
  );
}
