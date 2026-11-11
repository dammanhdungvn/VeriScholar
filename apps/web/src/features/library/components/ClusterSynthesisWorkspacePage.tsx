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
  ArrowUpDown,
  ExternalLink,
} from "lucide-react";
import { AcademicMarkdownRenderer } from "@/components/shared/AcademicMarkdownRenderer";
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

type SortField =
  | "paper_title"
  | "year"
  | "core_mechanism"
  | "primary_advantage"
  | "major_limitation";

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

  const [sortField, setSortField] = useState<SortField | null>(null);
  const [sortDirection, setSortDirection] = useState<"asc" | "desc">("asc");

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

  const activeTopic = synthesis?.topic_name || "Không gian Tổng hợp Cụm";
  const activeClusterId = synthesis?.cluster_id || clusterId || "";

  // Extract clean summary excerpt for Card A
  const narrativeIntro = useMemo(() => {
    if (!synthesis?.synthesis_narrative_markdown) return "";
    const cleanLines = synthesis.synthesis_narrative_markdown
      .split("\n")
      .map((l) => l.trim())
      .filter((l) => l.length > 0 && !l.startsWith("#"));
    return cleanLines.slice(0, 3).join(" ");
  }, [synthesis?.synthesis_narrative_markdown]);

  // Distinct breakthroughs for Card B
  const topBreakthroughs = useMemo(() => {
    if (!synthesis?.trade_off_matrix) return [];
    const advantages = synthesis.trade_off_matrix
      .map((item) => item.primary_advantage)
      .filter(Boolean);
    return Array.from(new Set(advantages)).slice(0, 4);
  }, [synthesis?.trade_off_matrix]);

  // Bottlenecks & frontiers for Card C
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

  // Sorting handler
  const handleSort = (field: SortField) => {
    if (sortField === field) {
      setSortDirection((prev) => (prev === "asc" ? "desc" : "asc"));
    } else {
      setSortField(field);
      setSortDirection("asc");
    }
  };

  // Filtered & Sorted Matrix rows
  const sortedAndFilteredMatrix = useMemo(() => {
    if (!synthesis?.trade_off_matrix) return [];
    let list = synthesis.trade_off_matrix;

    if (searchFilter.trim()) {
      const q = searchFilter.toLowerCase();
      list = list.filter(
        (item) =>
          (item.paper_title || "").toLowerCase().includes(q) ||
          (item.core_mechanism || "").toLowerCase().includes(q) ||
          (item.primary_advantage || "").toLowerCase().includes(q) ||
          (item.major_limitation || "").toLowerCase().includes(q)
      );
    }

    if (!sortField) return list;

    return [...list].sort((a, b) => {
      const valA = a[sortField];
      const valB = b[sortField];
      if (valA === valB) return 0;
      if (valA === null || valA === undefined) return 1;
      if (valB === null || valB === undefined) return -1;
      const comp =
        typeof valA === "number" && typeof valB === "number"
          ? valA - valB
          : String(valA).localeCompare(String(valB));
      return sortDirection === "asc" ? comp : -comp;
    });
  }, [synthesis?.trade_off_matrix, searchFilter, sortField, sortDirection]);

  // Match paper with user documents in library
  const resolveDoc = (title: string) => {
    if (!userDocs || userDocs.length === 0 || !title?.trim()) return null;
    const clean = title.trim().toLowerCase();
    return userDocs.find((d) => {
      const docTitle = d.title?.trim().toLowerCase();
      if (!docTitle) return false;
      return (
        docTitle === clean ||
        clean.includes(docTitle) ||
        docTitle.includes(clean)
      );
    });
  };

  // Copy full academic synthesis markdown
  const handleCopySynthesis = async () => {
    if (!synthesis) return;
    let md = `# Tổng hợp Học thuật: ${activeTopic}\n\n`;
    md += `**Mã Cụm:** ${activeClusterId}\n\n`;
    md += `${synthesis.synthesis_narrative_markdown || ""}\n\n`;

    if (synthesis.trade_off_matrix?.length) {
      md += `## Ma trận Đối sánh Cơ chế Kỹ thuật\n\n`;
      md += `| Tên bài báo | Năm | Cơ chế cốt lõi | Ưu thế vượt trội | Hạn chế chính |\n`;
      md += `| --- | --- | --- | --- | --- |\n`;
      for (const row of synthesis.trade_off_matrix) {
        md += `| ${row.paper_title} | ${row.year ?? ""} | ${row.core_mechanism} | ${row.primary_advantage} | ${row.major_limitation} |\n`;
      }
      md += `\n`;
    }

    if (synthesis.open_frontiers?.length) {
      md += `## Gợi ý Hướng Nghiên cứu & Đề tài Tiềm năng\n\n`;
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
      "Tên bài báo",
      "Năm",
      "Cơ chế cốt lõi",
      "Ưu thế vượt trội",
      "Hạn chế chính",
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
    const cleanFilename = `${activeTopic.toLowerCase().replace(/[^a-z0-9]+/g, "-")}-ma-tran-doi-sanh.csv`;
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
        prompt: `Khám phá hướng nghiên cứu: "${frontierText}" trong phạm vi ${activeTopic}. Xây dựng câu hỏi nghiên cứu, giả thuyết lý thuyết và phương pháp thực nghiệm.`,
      },
    });
  };

  // Fallback: Cluster not found
  if (notFound) {
    return (
      <div className="min-h-screen bg-[#0f0e0d] text-[#f4f1ea] flex flex-col items-center justify-center p-6 text-center space-y-4">
        <div className="w-14 h-14 rounded-2xl bg-amber-500/10 border border-amber-500/20 flex items-center justify-center text-amber-400">
          <Compass className="w-7 h-7" />
        </div>
        <h1 className="text-xl font-serif font-bold text-zinc-100">
          Không tìm thấy cụm nghiên cứu trong thư viện hiện tại
        </h1>
        <p className="text-xs text-zinc-400 max-w-md leading-relaxed">
          Không thể tìm thấy cụm nghiên cứu #{clusterId} từ đồ thị tri thức của bạn. Cụm có thể đã được cập nhật hoặc tái cấu trúc trong quá trình phân tích.
        </p>
        <button
          type="button"
          onClick={() => navigate("/graph")}
          className="px-4 py-2 rounded-lg bg-[#c15f3e] hover:bg-[#a94f32] text-white text-xs font-semibold flex items-center gap-2 transition-colors cursor-pointer shadow-lg shadow-[#c15f3e]/20"
        >
          <ArrowLeft className="w-4 h-4" />
          <span>Quay lại Bản đồ Đồ thị</span>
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
          Đang tải tổng hợp cụm & ma trận đối sánh...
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
          Không thể tải không gian tổng hợp cụm nghiên cứu
        </h2>
        <div className="flex items-center gap-3">
          <button
            type="button"
            onClick={() => window.location.reload()}
            className="px-3.5 py-1.5 rounded-lg bg-zinc-800 hover:bg-zinc-700 text-zinc-200 text-xs font-medium border border-zinc-700 transition-colors cursor-pointer"
          >
            Thử lại
          </button>
          <button
            type="button"
            onClick={() => navigate("/graph")}
            className="px-3.5 py-1.5 rounded-lg bg-[#c15f3e] hover:bg-[#a94f32] text-white text-xs font-medium transition-colors cursor-pointer"
          >
            Quay lại Bản đồ Đồ thị
          </button>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-[#0f0e0d] text-[#f4f1ea] flex flex-col font-sans select-text">
      {/* 1. Header Toolbar & Breadcrumb */}
      <header className="sticky top-0 z-20 px-6 py-4 border-b border-white/5 bg-[#141210]/95 backdrop-blur-md flex flex-wrap items-center justify-between gap-4">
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
              Bản đồ Tri thức
            </button>
            <span>/</span>
            <button
              type="button"
              onClick={() => navigate("/graph")}
              className="hover:text-zinc-200 transition-colors cursor-pointer"
            >
              Các Cụm Nghiên cứu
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
              Cụm #{activeClusterId}
            </span>
          </div>
        </div>

        {/* Global Actions */}
        <div className="flex items-center gap-2 shrink-0">
          <button
            type="button"
            onClick={() => navigate("/graph")}
            aria-label="Quay lại Bản đồ Đồ thị"
            className="px-3.5 py-1.5 rounded-lg border border-white/10 bg-zinc-800/60 hover:bg-zinc-700/80 text-zinc-200 hover:text-white text-xs font-medium flex items-center gap-1.5 transition-colors cursor-pointer"
          >
            <ArrowLeft className="w-3.5 h-3.5" />
            <span>Quay lại Bản đồ Đồ thị</span>
          </button>

          <button
            type="button"
            onClick={handleCopySynthesis}
            aria-label="Sao chép Báo cáo Tổng hợp"
            className={cn(
              "px-3.5 py-1.5 rounded-lg border text-xs font-medium flex items-center gap-1.5 transition-colors cursor-pointer",
              copiedSynthesis
                ? "bg-emerald-950/50 border-emerald-500/50 text-emerald-300"
                : "bg-zinc-800/60 hover:bg-zinc-700/80 border-white/10 text-zinc-200 hover:text-white"
            )}
          >
            {copiedSynthesis ? (
              <>
                <Check className="w-3.5 h-3.5 text-emerald-400" />
                <span>Đã sao chép!</span>
              </>
            ) : (
              <>
                <Copy className="w-3.5 h-3.5 text-zinc-400" />
                <span>Sao chép Báo cáo Tổng hợp</span>
              </>
            )}
          </button>

          <button
            type="button"
            onClick={handleExportCsv}
            aria-label="Xuất dữ liệu CSV"
            className="px-3.5 py-1.5 rounded-lg border border-[#c15f3e]/40 bg-[#c15f3e]/15 hover:bg-[#c15f3e]/25 text-[#f59e0b] hover:text-[#fbbf24] text-xs font-medium flex items-center gap-1.5 transition-colors cursor-pointer"
          >
            <Download className="w-3.5 h-3.5" />
            <span>Xuất dữ liệu CSV</span>
          </button>
        </div>
      </header>

      {/* 2. Main Scrollable Container */}
      <main className="flex-1 p-6 max-w-7xl w-full mx-auto space-y-10">
        {/* Section 1: 5-Second Executive Summary */}
        <section aria-label="ĐÚC KẾT CỐT LÕI CỦA CỤM" className="space-y-4">
          <div className="flex items-center justify-between gap-3">
            <div className="flex items-center gap-2 text-zinc-400 font-mono text-xs uppercase tracking-wider">
              <Sparkles className="w-3.5 h-3.5 text-[#f59e0b]" />
              <span className="font-semibold text-zinc-300">ĐÚC KẾT CỐT LÕI CỦA CỤM</span>
            </div>
            <button
              type="button"
              onClick={() => setShowFullNarrative((prev) => !prev)}
              className="text-xs text-[#f59e0b] hover:text-[#fbbf24] flex items-center gap-1 font-medium transition-colors cursor-pointer"
            >
              <BookOpen className="w-3.5 h-3.5" />
              <span>
                {showFullNarrative
                  ? "Thu gọn Luận điểm Tổng hợp"
                  : "Xem Toàn Văn Luận Điểm Tổng Hợp"}
              </span>
              {showFullNarrative ? (
                <ChevronUp className="w-3.5 h-3.5" />
              ) : (
                <ChevronDown className="w-3.5 h-3.5" />
              )}
            </button>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-5">
            {/* Card A: Phạm vi & Mô thức nghiên cứu */}
            <div className="p-6 rounded-2xl border border-white/5 bg-[#161412]/80 backdrop-blur-sm shadow-sm flex flex-col justify-between space-y-4 hover:border-white/10 transition-all">
              <div className="space-y-2.5">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-mono uppercase tracking-wider text-zinc-400 flex items-center gap-1.5">
                    <Layers className="w-3.5 h-3.5 text-[#c15f3e]" />
                    Phạm vi & Mô thức nghiên cứu
                  </span>
                  <span className="px-2 py-0.5 rounded text-[11px] font-mono text-zinc-300 bg-stone-800/80 border border-stone-700/50">
                    {synthesis.trade_off_matrix?.length || 0} Bài báo
                  </span>
                </div>
                <h3 className="text-base font-serif font-bold text-[#f4f1ea] leading-snug">
                  {activeTopic}
                </h3>
                <p className="text-xs text-zinc-300 leading-relaxed line-clamp-4">
                  {narrativeIntro ||
                    "Văn hiến nền tảng và đồng thuận kiến trúc kết nối các công trình nghiên cứu cốt lõi trong phả hệ khoa học này."}
                </p>
              </div>
            </div>

            {/* Card B: Những Đột phá Cốt lõi */}
            <div className="p-6 rounded-2xl border border-white/5 bg-[#161412]/80 backdrop-blur-sm shadow-sm flex flex-col justify-between space-y-4 hover:border-white/10 transition-all">
              <div className="space-y-2.5">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-mono uppercase tracking-wider text-emerald-400 flex items-center gap-1.5">
                    <Zap className="w-3.5 h-3.5" />
                    Những Đột phá Cốt lõi
                  </span>
                  <span className="text-xs font-mono text-zinc-500">
                    {topBreakthroughs.length} Đã ghi nhận
                  </span>
                </div>
                <ul className="space-y-2.5">
                  {topBreakthroughs.length > 0 ? (
                    topBreakthroughs.map((adv, idx) => (
                      <li key={idx} className="text-xs text-zinc-200 flex items-start gap-2.5">
                        <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 mt-1.5 shrink-0" />
                        <span className="leading-relaxed">{adv}</span>
                      </li>
                    ))
                  ) : (
                    <li className="text-xs text-zinc-500 italic py-1">
                      Chưa ghi nhận ưu thế vượt trội riêng biệt.
                    </li>
                  )}
                </ul>
              </div>
            </div>

            {/* Card C: Điểm nghẽn & Thách thức Mở */}
            <div className="p-6 rounded-2xl border border-white/5 bg-[#161412]/80 backdrop-blur-sm shadow-sm flex flex-col justify-between space-y-4 hover:border-white/10 transition-all">
              <div className="space-y-2.5">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-mono uppercase tracking-wider text-amber-400 flex items-center gap-1.5">
                    <AlertTriangle className="w-3.5 h-3.5" />
                    Điểm nghẽn & Thách thức Mở
                  </span>
                  <span className="text-xs font-mono text-zinc-500">
                    {topBottlenecks.length} Thách thức then chốt
                  </span>
                </div>
                <ul className="space-y-2.5">
                  {topBottlenecks.length > 0 ? (
                    topBottlenecks.map((bot, idx) => (
                      <li key={idx} className="text-xs text-zinc-200 flex items-start gap-2.5">
                        <span className="w-1.5 h-1.5 rounded-full bg-amber-400 mt-1.5 shrink-0" />
                        <span className="leading-relaxed">{bot}</span>
                      </li>
                    ))
                  ) : (
                    <li className="text-xs text-zinc-500 italic py-1">
                      Chưa ghi nhận hạn chế nào.
                    </li>
                  )}
                </ul>
              </div>
            </div>
          </div>

          {/* Collapsible Full Narrative Thesis */}
          {showFullNarrative && (
            <div className="p-6 sm:p-8 rounded-2xl border border-white/5 bg-[#141210] space-y-4 animate-in fade-in duration-200 shadow-lg">
              <div className="flex items-center gap-2 pb-3 border-b border-stone-800/40 text-zinc-300 font-serif font-semibold text-sm">
                <BookOpen className="w-4 h-4 text-[#f59e0b]" />
                <span>Toàn văn Luận điểm Tổng hợp Sống</span>
              </div>
              <div className="text-xs sm:text-sm text-zinc-200 leading-relaxed prose prose-invert max-w-none">
                <AcademicMarkdownRenderer
                  content={synthesis.synthesis_narrative_markdown || ""}
                />
              </div>
            </div>
          )}
        </section>

        {/* Section 2: Full-Width Comparative Synthesis Matrix */}
        <section aria-label="MA TRẬN ĐỐI SÁNH CƠ CHẾ KỸ THUẬT" className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="space-y-0.5">
              <div className="flex items-center gap-2 text-zinc-400 font-mono text-xs uppercase tracking-wider">
                <TableIcon className="w-3.5 h-3.5 text-[#f59e0b]" />
                <span className="font-semibold text-zinc-300">
                  MA TRẬN ĐỐI SÁNH CƠ CHẾ KỸ THUẬT
                </span>
              </div>
              <p className="text-xs text-zinc-400">
                Đối sánh {synthesis.trade_off_matrix?.length || 0} bài báo theo phương pháp giải quyết, điểm mạnh và giới hạn kỹ thuật.
              </p>
            </div>

            {/* Quick search input */}
            <div className="relative w-full sm:w-72">
              <Search className="w-3.5 h-3.5 absolute left-3 top-1/2 -translate-y-1/2 text-zinc-400" />
              <input
                type="text"
                value={searchFilter}
                onChange={(e) => setSearchFilter(e.target.value)}
                placeholder="Tìm kiếm cơ chế, bài báo hoặc tác giả..."
                className="w-full pl-8 pr-3 py-1.5 rounded-lg bg-[#181614] border border-white/10 text-xs text-zinc-200 placeholder-zinc-500 focus:outline-none focus:border-[#c15f3e] transition-colors"
              />
            </div>
          </div>

          {/* Airy & Spacious Comparative Matrix Table */}
          {sortedAndFilteredMatrix.length === 0 ? (
            <div className="p-8 text-center text-xs text-zinc-400 font-sans italic border border-white/5 rounded-2xl bg-[#141210]/60">
              Chưa có dữ liệu đối chiếu cơ chế cho cụm nghiên cứu này.
            </div>
          ) : (
            <div className="w-full overflow-x-auto border border-white/5 rounded-2xl bg-[#141210]/60 shadow-sm font-sans backdrop-blur-sm">
              <table className="w-full text-left text-xs border-collapse">
                <thead>
                  <tr className="border-b border-stone-800/40 bg-[#181614]/80 text-zinc-400 font-mono text-xs uppercase tracking-wider">
                    <th className="py-3 px-4 font-semibold">
                      <button
                        type="button"
                        onClick={() => handleSort("paper_title")}
                        className="flex items-center gap-1.5 hover:text-zinc-200 transition-colors cursor-pointer"
                      >
                        <span>Tên bài báo</span>
                        <ArrowUpDown className="w-3 h-3 opacity-60" />
                      </button>
                    </th>
                    <th className="py-3 px-3 font-semibold text-center w-20">
                      <button
                        type="button"
                        onClick={() => handleSort("year")}
                        className="flex items-center justify-center gap-1 w-full hover:text-zinc-200 transition-colors cursor-pointer"
                      >
                        <span>Năm</span>
                        <ArrowUpDown className="w-3 h-3 opacity-60" />
                      </button>
                    </th>
                    <th className="py-3 px-4 font-semibold">
                      <button
                        type="button"
                        onClick={() => handleSort("core_mechanism")}
                        className="flex items-center gap-1.5 hover:text-zinc-200 transition-colors cursor-pointer"
                      >
                        <span>Cơ chế cốt lõi</span>
                        <ArrowUpDown className="w-3 h-3 opacity-60" />
                      </button>
                    </th>
                    <th className="py-3 px-4 font-semibold text-emerald-400">
                      <button
                        type="button"
                        onClick={() => handleSort("primary_advantage")}
                        className="flex items-center gap-1.5 hover:text-emerald-300 transition-colors cursor-pointer"
                      >
                        <span>Ưu thế vượt trội</span>
                        <ArrowUpDown className="w-3 h-3 opacity-60" />
                      </button>
                    </th>
                    <th className="py-3 px-4 font-semibold text-amber-400">
                      <button
                        type="button"
                        onClick={() => handleSort("major_limitation")}
                        className="flex items-center gap-1.5 hover:text-amber-300 transition-colors cursor-pointer"
                      >
                        <span>Hạn chế chính</span>
                        <ArrowUpDown className="w-3 h-3 opacity-60" />
                      </button>
                    </th>
                    <th className="py-3 px-4 font-semibold text-zinc-400 min-w-[140px] text-right">
                      Thao tác
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-stone-800/40">
                  {sortedAndFilteredMatrix.map((row, idx) => {
                    const matchedDoc = resolveDoc(row.paper_title);

                    return (
                      <tr
                        key={`${row.paper_title}-${idx}`}
                        className="hover:bg-stone-800/20 transition-colors group"
                      >
                        <td className="py-3.5 px-4 font-medium text-zinc-200">
                          <span className="font-serif text-zinc-100">{row.paper_title}</span>
                        </td>
                        <td className="py-3.5 px-3 text-center text-zinc-400 font-mono text-xs">
                          {row.year ? (
                            <span className="px-2 py-0.5 rounded bg-stone-800/80 border border-stone-700/50">
                              {row.year}
                            </span>
                          ) : (
                            "-"
                          )}
                        </td>
                        <td className="py-3.5 px-4 text-zinc-300 leading-relaxed">
                          {row.core_mechanism}
                        </td>
                        <td className="py-3.5 px-4 text-emerald-300 leading-relaxed">
                          <span className="inline-block px-2.5 py-1 rounded bg-emerald-950/40 text-emerald-300 border border-emerald-500/25 text-xs font-medium">
                            {row.primary_advantage}
                          </span>
                        </td>
                        <td className="py-3.5 px-4 text-amber-300 leading-relaxed">
                          <span className="inline-block px-2.5 py-1 rounded bg-amber-950/40 text-amber-300 border border-amber-500/25 text-xs font-medium">
                            {row.major_limitation}
                          </span>
                        </td>
                        <td className="py-3.5 px-4 text-right">
                          <div className="flex items-center justify-end gap-1.5">
                            {matchedDoc ? (
                              <button
                                type="button"
                                onClick={() => {
                                  if (matchedDoc.session_id) {
                                    navigate(`/reading/${matchedDoc.session_id}`);
                                  } else {
                                    navigate(`/reading?documentId=${matchedDoc.id}`);
                                  }
                                }}
                                className="px-2.5 py-1 rounded bg-zinc-800/80 hover:bg-zinc-700 text-zinc-200 text-xs font-medium transition-colors cursor-pointer"
                              >
                                Đọc bài
                              </button>
                            ) : null}
                            <button
                              type="button"
                              onClick={() => {
                                navigate("/graph", {
                                  state: { spotlightTitle: row.paper_title },
                                });
                              }}
                              className="px-2.5 py-1 rounded bg-stone-800/60 hover:bg-stone-700 text-zinc-300 text-xs font-medium transition-colors cursor-pointer"
                            >
                              Đồ thị
                            </button>
                            <button
                              type="button"
                              onClick={() => {
                                window.open(
                                  `/search?q=${encodeURIComponent(row.paper_title)}`,
                                  "_blank"
                                );
                              }}
                              title="Tìm kiếm bên ngoài"
                              className="p-1 rounded text-zinc-400 hover:text-zinc-200 transition-colors cursor-pointer"
                            >
                              <ExternalLink className="w-3.5 h-3.5" />
                            </button>
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </section>

        {/* Section 3: Open Research Frontiers */}
        {synthesis.open_frontiers && synthesis.open_frontiers.length > 0 && (
          <section aria-label="GỢI Ý HƯỚNG NGHIÊN CỨU & ĐỀ TÀI TIỀM NĂNG" className="space-y-4">
            <div className="space-y-0.5">
              <div className="flex items-center gap-2 text-zinc-400 font-mono text-xs uppercase tracking-wider">
                <Compass className="w-3.5 h-3.5 text-amber-400" />
                <span className="font-semibold text-zinc-300">
                  GỢI Ý HƯỚNG NGHIÊN CỨU & ĐỀ TÀI TIỀM NĂNG ({synthesis.open_frontiers.length})
                </span>
              </div>
              <p className="text-xs text-zinc-400">
                Các khoảng trống khoa học được phát hiện qua đối chiếu phả hệ, phù hợp để phát triển đề tài luận văn hoặc bài báo mới.
              </p>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
              {synthesis.open_frontiers.map((frontier, idx) => (
                <div
                  key={idx}
                  className="p-6 rounded-2xl border border-amber-500/15 bg-amber-950/10 shadow-sm flex flex-col justify-between space-y-4 hover:border-amber-500/30 transition-all backdrop-blur-sm"
                >
                  <div className="space-y-2.5">
                    <div className="flex items-center justify-between">
                      <span className="text-[11px] font-mono text-amber-400/90 uppercase tracking-wider font-semibold">
                        Hướng nghiên cứu #{idx + 1}
                      </span>
                    </div>
                    <p className="text-xs sm:text-sm text-zinc-200 leading-relaxed font-sans">
                      {frontier}
                    </p>
                  </div>

                  <div className="flex items-center justify-end gap-2.5 pt-3 border-t border-amber-500/15">
                    <button
                      type="button"
                      onClick={() => handleCopyFrontier(frontier, idx)}
                      aria-label="Sao chép"
                      className="px-3 py-1.5 rounded-lg bg-zinc-800/80 hover:bg-zinc-700 border border-white/10 text-zinc-300 text-xs font-medium flex items-center gap-1.5 transition-colors cursor-pointer"
                    >
                      {copiedFrontierIdx === idx ? (
                        <>
                          <Check className="w-3.5 h-3.5 text-emerald-400" />
                          <span>Đã sao chép!</span>
                        </>
                      ) : (
                        <>
                          <Copy className="w-3.5 h-3.5 text-zinc-400" />
                          <span>Sao chép</span>
                        </>
                      )}
                    </button>

                    <button
                      type="button"
                      onClick={() => handleDraftExploration(frontier)}
                      aria-label="Bắt đầu viết đề cương ↗"
                      className="px-3 py-1.5 rounded-lg bg-[#c15f3e] hover:bg-[#a94f32] text-white text-xs font-medium flex items-center gap-1.5 transition-colors cursor-pointer shadow-sm shadow-[#c15f3e]/20"
                    >
                      <FileEdit className="w-3.5 h-3.5" />
                      <span>Bắt đầu viết đề cương ↗</span>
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
