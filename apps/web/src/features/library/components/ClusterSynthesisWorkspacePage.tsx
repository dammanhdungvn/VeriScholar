import { useState, useEffect, useMemo } from "react";
import { useParams, useNavigate } from "react-router-dom";
import {
  ArrowLeft,
  Copy,
  Check,
  Download,
  Sparkles,
  BookOpen,
  ChevronDown,
  ChevronUp,
  Zap,
  AlertTriangle,
  Compass,
  Search,
  Loader2,
  Table as TableIcon,
  Layers,
  FileEdit,
} from "lucide-react";
import { AcademicMarkdownRenderer } from "@/components/shared/AcademicMarkdownRenderer";
import { TradeOffMatrixTable } from "./SynthesisDossierPane";
import { libraryApi } from "../api/libraryApi";
import type {
  ClusterSynthesisResponse,
  LibraryGraphResponseData,
} from "../types";
import { cn } from "@/lib/utils";

export interface ClusterSynthesisWorkspacePageProps {
  initialGraph?: LibraryGraphResponseData | null;
  initialSynthesis?: ClusterSynthesisResponse | null;
}

export function ClusterSynthesisWorkspacePage({
  initialGraph,
  initialSynthesis,
}: ClusterSynthesisWorkspacePageProps = {}) {
  const { clusterId } = useParams<{ clusterId: string }>();
  const navigate = useNavigate();

  const [_graphData, setGraphData] = useState<LibraryGraphResponseData | null>(
    initialGraph ?? null
  );
  const [synthesis, setSynthesis] = useState<ClusterSynthesisResponse | null>(
    initialSynthesis ?? null
  );
  const [userDocs, setUserDocs] = useState<any[]>([]);
  const [isLoading, setIsLoading] = useState(!initialSynthesis);
  const [isError, setIsError] = useState(false);
  const [notFound, setNotFound] = useState(false);

  const [copiedSynthesis, setCopiedSynthesis] = useState(false);
  const [copiedFrontierIdx, setCopiedFrontierIdx] = useState<number | null>(null);
  const [showFullNarrative, setShowFullNarrative] = useState(false);
  const [searchFilter, setSearchFilter] = useState("");

  // Cold-load resolution
  useEffect(() => {
    if (initialSynthesis) {
      setSynthesis(initialSynthesis);
      setIsLoading(false);
      return;
    }

    if (!clusterId) {
      setNotFound(true);
      setIsLoading(false);
      return;
    }

    let isMounted = true;
    setIsLoading(true);
    setIsError(false);
    setNotFound(false);

    async function loadWorkspace() {
      try {
        const [graphRes, docsRes] = await Promise.all([
          libraryApi.getGraph(),
          libraryApi.getDocuments().catch(() => []),
        ]);

        if (!isMounted) return;
        setGraphData(graphRes);
        setUserDocs(Array.isArray(docsRes) ? docsRes : []);

        const community = graphRes?.communities?.find(
          (c) => String(c.id) === String(clusterId) || c.label === clusterId
        );

        if (!community) {
          setNotFound(true);
          setIsLoading(false);
          return;
        }

        const synthesisRes = await libraryApi.getClusterSynthesis({
          cluster_id: String(community.id),
          topic_name: community.label,
          document_ids: community.node_ids || [],
        });

        if (!isMounted) return;
        setSynthesis(synthesisRes);
      } catch (err) {
        console.error("Failed to resolve cluster synthesis workspace:", err);
        if (isMounted) setIsError(true);
      } finally {
        if (isMounted) setIsLoading(false);
      }
    }

    loadWorkspace();

    return () => {
      isMounted = false;
    };
  }, [clusterId, initialSynthesis]);

  const activeTopic = synthesis?.topic_name || "Cluster Synthesis Workspace";
  const activeClusterId = synthesis?.cluster_id || clusterId || "";

  // Extract clean summary excerpt for Bento Card A
  const narrativeIntro = useMemo(() => {
    if (!synthesis?.synthesis_narrative_markdown) return "";
    const cleanLines = synthesis.synthesis_narrative_markdown
      .split("\n")
      .map((l) => l.trim())
      .filter((l) => l.length > 0 && !l.startsWith("#"));
    return cleanLines.slice(0, 3).join(" ");
  }, [synthesis?.synthesis_narrative_markdown]);

  // Distinct breakthroughs for Bento Card B
  const topBreakthroughs = useMemo(() => {
    if (!synthesis?.trade_off_matrix) return [];
    const advantages = synthesis.trade_off_matrix
      .map((item) => item.primary_advantage)
      .filter(Boolean);
    return Array.from(new Set(advantages)).slice(0, 4);
  }, [synthesis?.trade_off_matrix]);

  // Bottlenecks & frontiers for Bento Card C
  const topBottlenecks = useMemo(() => {
    const list: string[] = [];
    if (synthesis?.trade_off_matrix) {
      const limitations = synthesis.trade_off_matrix
        .map((item) => item.major_limitation)
        .filter(Boolean);
      list.push(...Array.from(new Set(limitations)).slice(0, 2));
    }
    if (synthesis?.open_frontiers && synthesis.open_frontiers.length > 0) {
      list.push(synthesis.open_frontiers[0]);
    }
    return list;
  }, [synthesis?.trade_off_matrix, synthesis?.open_frontiers]);

  // Filtered Matrix rows
  const filteredMatrix = useMemo(() => {
    if (!synthesis?.trade_off_matrix) return [];
    if (!searchFilter.trim()) return synthesis.trade_off_matrix;
    const q = searchFilter.toLowerCase();
    return synthesis.trade_off_matrix.filter(
      (item) =>
        item.paper_title.toLowerCase().includes(q) ||
        item.core_mechanism.toLowerCase().includes(q) ||
        item.primary_advantage.toLowerCase().includes(q) ||
        item.major_limitation.toLowerCase().includes(q)
    );
  }, [synthesis?.trade_off_matrix, searchFilter]);

  // Copy full academic synthesis markdown
  const handleCopySynthesis = async () => {
    if (!synthesis) return;
    let md = `# Academic Synthesis: ${activeTopic}\n\n`;
    md += `**Cluster ID:** ${activeClusterId}\n\n`;
    md += `${synthesis.synthesis_narrative_markdown || ""}\n\n`;

    if (synthesis.trade_off_matrix?.length) {
      md += `## Comparative Synthesis Matrix\n\n`;
      md += `| Paper Title | Year | Core Mechanism | Primary Advantage | Major Limitation |\n`;
      md += `| --- | --- | --- | --- | --- |\n`;
      for (const row of synthesis.trade_off_matrix) {
        md += `| ${row.paper_title} | ${row.year ?? ""} | ${row.core_mechanism} | ${row.primary_advantage} | ${row.major_limitation} |\n`;
      }
      md += `\n`;
    }

    if (synthesis.open_frontiers?.length) {
      md += `## Open Research Frontiers\n\n`;
      for (const frontier of synthesis.open_frontiers) {
        md += `- ${frontier}\n`;
      }
      md += `\n`;
    }

    try {
      if (navigator?.clipboard?.writeText) {
        await navigator.clipboard.writeText(md.trim());
      }
      setCopiedSynthesis(true);
      setTimeout(() => setCopiedSynthesis(false), 2000);
    } catch (err) {
      console.warn("Failed to copy synthesis markdown:", err);
    }
  };

  // Export RFC 4180 compliant CSV
  const handleExportCsv = () => {
    if (!synthesis?.trade_off_matrix?.length) return;
    const headers = [
      "Paper Title",
      "Year",
      "Core Mechanism",
      "Primary Advantage",
      "Major Limitation",
    ];
    const rows = synthesis.trade_off_matrix.map((row) => [
      row.paper_title,
      row.year ?? "",
      row.core_mechanism,
      row.primary_advantage,
      row.major_limitation,
    ]);

    const allRows = [headers, ...rows];
    // RFC 4180: double-quote escaping and CRLF line breaks
    const csvContent = allRows
      .map((r) =>
        r.map((cell) => `"${String(cell ?? "").replace(/"/g, '""')}"`).join(",")
      )
      .join("\r\n");

    const blob = new Blob([csvContent], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.setAttribute("href", url);
    const cleanFilename = `${activeTopic.toLowerCase().replace(/[^a-z0-9]+/g, "-")}-trade-off-matrix.csv`;
    link.setAttribute("download", cleanFilename);
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    URL.revokeObjectURL(url);
  };

  // Copy individual frontier
  const handleCopyFrontier = async (frontierText: string, idx: number) => {
    try {
      if (navigator?.clipboard?.writeText) {
        await navigator.clipboard.writeText(frontierText);
      }
      setCopiedFrontierIdx(idx);
      setTimeout(() => setCopiedFrontierIdx(null), 2000);
    } catch (err) {
      console.warn("Failed to copy frontier:", err);
    }
  };

  // Draft exploration in writing studio
  const handleDraftExploration = (frontierText: string) => {
    navigate("/writing", {
      state: {
        topic: frontierText,
        prompt: `Explore research frontier: "${frontierText}" within the domain of ${activeTopic}. Formulate problem statement, theoretical hypotheses, and empirical methodology.`,
      },
    });
  };

  // Fallback: Cluster not found
  if (notFound) {
    return (
      <div className="min-h-screen bg-[#0f0e0d] text-[#f4f1ea] flex flex-col items-center justify-center p-6 text-center space-y-4">
        <div className="w-14 h-14 rounded-2xl bg-amber-500/10 border border-amber-500/30 flex items-center justify-center text-amber-400">
          <Compass className="w-7 h-7" />
        </div>
        <h1 className="text-xl font-serif font-bold text-zinc-100">
          Cluster not found in current library
        </h1>
        <p className="text-xs text-zinc-400 max-w-md leading-relaxed">
          The requested cluster ID #{clusterId} could not be resolved from your library&apos;s
          knowledge graph communities. It may have been updated or pruned during graph re-clustering.
        </p>
        <button
          type="button"
          onClick={() => navigate("/graph")}
          className="px-4 py-2 rounded-lg bg-[#c15f3e] hover:bg-[#a94f32] text-white text-xs font-semibold flex items-center gap-2 transition-colors cursor-pointer shadow-lg shadow-[#c15f3e]/20"
        >
          <ArrowLeft className="w-4 h-4" />
          <span>Back to Knowledge Graph</span>
        </button>
      </div>
    );
  }

  // Loading state
  if (isLoading) {
    return (
      <div className="min-h-screen bg-[#0f0e0d] text-[#f4f1ea] flex flex-col items-center justify-center p-6 space-y-3">
        <Loader2 className="w-8 h-8 animate-spin text-[#c15f3e]" />
        <p className="text-xs font-mono text-zinc-400">
          Resolving cluster synthesis & comparative matrix...
        </p>
      </div>
    );
  }

  // Error state
  if (isError || !synthesis) {
    return (
      <div className="min-h-screen bg-[#0f0e0d] text-[#f4f1ea] flex flex-col items-center justify-center p-6 text-center space-y-4">
        <div className="w-12 h-12 rounded-xl bg-red-950/40 border border-red-500/30 flex items-center justify-center text-red-400">
          <AlertTriangle className="w-6 h-6" />
        </div>
        <h2 className="text-lg font-serif font-bold text-red-200">
          Failed to load cluster synthesis workspace
        </h2>
        <div className="flex items-center gap-3">
          <button
            type="button"
            onClick={() => window.location.reload()}
            className="px-3.5 py-1.5 rounded-lg bg-zinc-800 hover:bg-zinc-700 text-zinc-200 text-xs font-medium border border-zinc-700 transition-colors cursor-pointer"
          >
            Retry
          </button>
          <button
            type="button"
            onClick={() => navigate("/graph")}
            className="px-3.5 py-1.5 rounded-lg bg-[#c15f3e] hover:bg-[#a94f32] text-white text-xs font-medium transition-colors cursor-pointer"
          >
            Back to Knowledge Graph
          </button>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-[#0f0e0d] text-[#f4f1ea] flex flex-col font-sans select-text">
      {/* 1. Header Toolbar & Breadcrumb */}
      <header className="sticky top-0 z-20 px-6 py-4 border-b border-[#282522] bg-[#141210]/95 backdrop-blur-md flex flex-wrap items-center justify-between gap-4">
        {/* Breadcrumb Navigation */}
        <div className="space-y-1">
          <nav
            aria-label="Breadcrumb"
            className="flex items-center gap-2 text-xs font-mono text-zinc-400"
          >
            <button
              type="button"
              onClick={() => navigate("/graph")}
              className="hover:text-zinc-200 transition-colors cursor-pointer"
            >
              Knowledge Graph
            </button>
            <span>/</span>
            <button
              type="button"
              onClick={() => navigate("/graph")}
              className="hover:text-zinc-200 transition-colors cursor-pointer"
            >
              Clusters
            </button>
            <span>/</span>
            <span className="text-zinc-200 font-semibold truncate max-w-[280px] sm:max-w-[420px]">
              {activeTopic}
            </span>
          </nav>

          <div className="flex items-center gap-2.5">
            <h1 className="text-xl sm:text-2xl font-serif font-bold text-[#f4f1ea] tracking-tight">
              {activeTopic}
            </h1>
            <span className="px-2 py-0.5 rounded text-[10px] font-mono font-semibold bg-[#d97706]/15 text-[#f59e0b] border border-[#d97706]/30 uppercase tracking-wider">
              Cluster #{activeClusterId}
            </span>
          </div>
        </div>

        {/* Global Actions */}
        <div className="flex items-center gap-2 shrink-0">
          <button
            type="button"
            onClick={() => navigate("/graph")}
            aria-label="Back to Knowledge Graph"
            className="px-3 py-1.5 rounded-lg border border-zinc-700 bg-zinc-800/80 hover:bg-zinc-700 text-zinc-200 hover:text-white text-xs font-medium flex items-center gap-1.5 transition-colors cursor-pointer"
          >
            <ArrowLeft className="w-3.5 h-3.5" />
            <span>Back to Knowledge Graph</span>
          </button>

          <button
            type="button"
            onClick={handleCopySynthesis}
            aria-label="Copy Academic Synthesis"
            className={cn(
              "px-3 py-1.5 rounded-lg border text-xs font-medium flex items-center gap-1.5 transition-colors cursor-pointer",
              copiedSynthesis
                ? "bg-emerald-950/50 border-emerald-500/50 text-emerald-300"
                : "bg-zinc-800/80 hover:bg-zinc-700 border-zinc-700 text-zinc-200 hover:text-white"
            )}
          >
            {copiedSynthesis ? (
              <>
                <Check className="w-3.5 h-3.5 text-emerald-400" />
                <span>Copied!</span>
              </>
            ) : (
              <>
                <Copy className="w-3.5 h-3.5 text-zinc-400" />
                <span>Copy Academic Synthesis</span>
              </>
            )}
          </button>

          <button
            type="button"
            onClick={handleExportCsv}
            aria-label="Export CSV"
            className="px-3 py-1.5 rounded-lg border border-[#c15f3e]/40 bg-[#c15f3e]/15 hover:bg-[#c15f3e]/25 text-[#f59e0b] hover:text-[#fbbf24] text-xs font-medium flex items-center gap-1.5 transition-colors cursor-pointer"
          >
            <Download className="w-3.5 h-3.5" />
            <span>Export CSV</span>
          </button>
        </div>
      </header>

      {/* 2. Main Scrollable Container */}
      <main className="flex-1 p-6 max-w-7xl w-full mx-auto space-y-8">
        {/* Section 1: Hero Executive Summary Bento Grid */}
        <section aria-label="Executive Summary Bento Grid" className="space-y-4">
          <div className="flex items-center justify-between gap-3">
            <div className="flex items-center gap-2 text-zinc-400 font-mono text-xs uppercase tracking-wider">
              <Sparkles className="w-3.5 h-3.5 text-[#f59e0b]" />
              <span className="font-semibold text-zinc-300">Executive Summary Bento Grid</span>
            </div>
            <button
              type="button"
              onClick={() => setShowFullNarrative((prev) => !prev)}
              className="text-xs text-[#f59e0b] hover:text-[#fbbf24] flex items-center gap-1 font-medium transition-colors cursor-pointer"
            >
              <BookOpen className="w-3.5 h-3.5" />
              <span>{showFullNarrative ? "Hide Narrative Thesis" : "Read Full Narrative Thesis"}</span>
              {showFullNarrative ? (
                <ChevronUp className="w-3.5 h-3.5" />
              ) : (
                <ChevronDown className="w-3.5 h-3.5" />
              )}
            </button>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            {/* Card A: Paradigm & Scope */}
            <div className="p-5 rounded-2xl border border-[#282522] bg-[#161412] shadow-sm flex flex-col justify-between space-y-3">
              <div className="space-y-2">
                <div className="flex items-center justify-between">
                  <span className="text-[11px] font-mono uppercase tracking-wider text-zinc-400 flex items-center gap-1.5">
                    <Layers className="w-3.5 h-3.5 text-[#c15f3e]" />
                    Paradigm & Scope
                  </span>
                  <span className="px-2 py-0.5 rounded text-[10px] font-mono text-zinc-300 bg-zinc-800 border border-zinc-700">
                    {synthesis.trade_off_matrix?.length || 0} Papers
                  </span>
                </div>
                <h3 className="text-base font-serif font-bold text-[#f4f1ea] leading-snug">
                  {activeTopic}
                </h3>
                <p className="text-xs text-zinc-300 leading-relaxed line-clamp-4">
                  {narrativeIntro ||
                    "Grounding literature and architectural consensus uniting foundational research papers in this scientific lineage."}
                </p>
              </div>
            </div>

            {/* Card B: Primary Breakthroughs */}
            <div className="p-5 rounded-2xl border border-[#282522] bg-[#161412] shadow-sm flex flex-col justify-between space-y-3">
              <div className="space-y-2.5">
                <div className="flex items-center justify-between">
                  <span className="text-[11px] font-mono uppercase tracking-wider text-emerald-400 flex items-center gap-1.5">
                    <Zap className="w-3.5 h-3.5" />
                    Primary Breakthroughs
                  </span>
                  <span className="text-[11px] font-mono text-zinc-500">
                    {topBreakthroughs.length} Recorded
                  </span>
                </div>
                <ul className="space-y-2">
                  {topBreakthroughs.length > 0 ? (
                    topBreakthroughs.map((adv, idx) => (
                      <li key={idx} className="text-xs text-zinc-200 flex items-start gap-2">
                        <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 mt-1.5 shrink-0" />
                        <span className="leading-snug">{adv}</span>
                      </li>
                    ))
                  ) : (
                    <li className="text-xs text-zinc-500 italic">
                      No distinct advantages recorded.
                    </li>
                  )}
                </ul>
              </div>
            </div>

            {/* Card C: Critical Bottlenecks & Frontiers */}
            <div className="p-5 rounded-2xl border border-[#282522] bg-[#161412] shadow-sm flex flex-col justify-between space-y-3">
              <div className="space-y-2.5">
                <div className="flex items-center justify-between">
                  <span className="text-[11px] font-mono uppercase tracking-wider text-amber-400 flex items-center gap-1.5">
                    <AlertTriangle className="w-3.5 h-3.5" />
                    Bottlenecks & Frontiers
                  </span>
                  <span className="text-[11px] font-mono text-zinc-500">
                    {topBottlenecks.length} Key Challenges
                  </span>
                </div>
                <ul className="space-y-2">
                  {topBottlenecks.length > 0 ? (
                    topBottlenecks.map((bot, idx) => (
                      <li key={idx} className="text-xs text-zinc-200 flex items-start gap-2">
                        <span className="w-1.5 h-1.5 rounded-full bg-amber-400 mt-1.5 shrink-0" />
                        <span className="leading-snug">{bot}</span>
                      </li>
                    ))
                  ) : (
                    <li className="text-xs text-zinc-500 italic">
                      No limitations recorded.
                    </li>
                  )}
                </ul>
              </div>
            </div>
          </div>

          {/* Collapsible Full Narrative Thesis */}
          {showFullNarrative && (
            <div className="p-6 rounded-2xl border border-[#282522] bg-[#141210] space-y-3 animate-in fade-in duration-200">
              <div className="flex items-center gap-2 pb-3 border-b border-[#24211e] text-zinc-300 font-serif font-semibold text-sm">
                <BookOpen className="w-4 h-4 text-[#f59e0b]" />
                <span>Full Living Narrative Thesis</span>
              </div>
              <div className="text-xs text-zinc-200 leading-relaxed prose prose-invert max-w-none">
                <AcademicMarkdownRenderer
                  content={synthesis.synthesis_narrative_markdown || ""}
                />
              </div>
            </div>
          )}
        </section>

        {/* Section 2: Full-Width Comparative Synthesis Matrix */}
        <section aria-label="Comparative Matrix Section" className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="space-y-0.5">
              <div className="flex items-center gap-2 text-zinc-400 font-mono text-xs uppercase tracking-wider">
                <TableIcon className="w-3.5 h-3.5 text-[#f59e0b]" />
                <span className="font-semibold text-zinc-300">
                  Comparative Synthesis Matrix (Elicit Pattern)
                </span>
              </div>
              <p className="text-xs text-zinc-400">
                Comparing {synthesis.trade_off_matrix?.length || 0} papers across core mechanisms,
                primary advantages, and major limitations.
              </p>
            </div>

            {/* Quick search input */}
            <div className="relative w-full sm:w-64">
              <Search className="w-3.5 h-3.5 absolute left-3 top-1/2 -translate-y-1/2 text-zinc-400" />
              <input
                type="text"
                value={searchFilter}
                onChange={(e) => setSearchFilter(e.target.value)}
                placeholder="Filter mechanisms or papers..."
                className="w-full pl-8 pr-3 py-1.5 rounded-lg bg-[#181614] border border-[#282522] text-xs text-zinc-200 placeholder-zinc-500 focus:outline-none focus:border-[#c15f3e] transition-colors"
              />
            </div>
          </div>

          <TradeOffMatrixTable
            matrix={filteredMatrix}
            isFullWidth={true}
            userDocuments={userDocs}
            onReadPaper={(docId, sessionId) => {
              if (sessionId) {
                navigate(`/reading/${sessionId}`);
              } else {
                navigate(`/reading?documentId=${docId}`);
              }
            }}
            onViewInGraph={(paperTitle) => {
              navigate("/graph", { state: { spotlightTitle: paperTitle } });
            }}
            onDiscover={(paperTitle) => {
              window.open(`/search?q=${encodeURIComponent(paperTitle)}`, "_blank");
            }}
          />
        </section>

        {/* Section 3: Open Research Frontiers */}
        {synthesis.open_frontiers && synthesis.open_frontiers.length > 0 && (
          <section aria-label="Open Research Frontiers" className="space-y-4">
            <div className="space-y-0.5">
              <div className="flex items-center gap-2 text-zinc-400 font-mono text-xs uppercase tracking-wider">
                <Compass className="w-3.5 h-3.5 text-amber-400" />
                <span className="font-semibold text-zinc-300">
                  Open Research Frontiers & Thesis Opportunities ({synthesis.open_frontiers.length})
                </span>
              </div>
              <p className="text-xs text-zinc-400">
                Unresolved scientific gaps identified across literature lineage, suitable for novel
                exploration or thesis direction.
              </p>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              {synthesis.open_frontiers.map((frontier, idx) => (
                <div
                  key={idx}
                  className="p-5 rounded-2xl border border-amber-500/20 bg-amber-950/10 shadow-sm flex flex-col justify-between space-y-4 hover:border-amber-500/35 transition-colors"
                >
                  <div className="space-y-2">
                    <div className="flex items-center justify-between">
                      <span className="text-[10px] font-mono text-amber-400/80 uppercase tracking-wider">
                        Frontier #{idx + 1}
                      </span>
                    </div>
                    <p className="text-xs sm:text-sm text-zinc-200 leading-relaxed font-sans">
                      {frontier}
                    </p>
                  </div>

                  <div className="flex items-center justify-end gap-2 pt-2 border-t border-amber-500/15">
                    <button
                      type="button"
                      onClick={() => handleCopyFrontier(frontier, idx)}
                      aria-label="Copy frontier"
                      className="px-2.5 py-1 rounded-lg bg-zinc-800/80 hover:bg-zinc-700 border border-zinc-700 text-zinc-300 text-xs font-medium flex items-center gap-1.5 transition-colors cursor-pointer"
                    >
                      {copiedFrontierIdx === idx ? (
                        <>
                          <Check className="w-3 h-3 text-emerald-400" />
                          <span>Copied!</span>
                        </>
                      ) : (
                        <>
                          <Copy className="w-3 h-3 text-zinc-400" />
                          <span>Copy</span>
                        </>
                      )}
                    </button>

                    <button
                      type="button"
                      onClick={() => handleDraftExploration(frontier)}
                      aria-label="Draft Exploration"
                      className="px-2.5 py-1 rounded-lg bg-[#c15f3e] hover:bg-[#a94f32] text-white text-xs font-medium flex items-center gap-1.5 transition-colors cursor-pointer shadow-sm shadow-[#c15f3e]/20"
                    >
                      <FileEdit className="w-3 h-3" />
                      <span>Draft Exploration</span>
                    </button>
                  </div>
                </div>
              ))}
            </div>
          </section>
        )}
      </main>
    </div>
  );
}
