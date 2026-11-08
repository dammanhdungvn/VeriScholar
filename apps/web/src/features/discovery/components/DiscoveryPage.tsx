import { useState, useMemo, useEffect, useCallback } from "react";
import { useNavigate, useLocation } from "react-router-dom";
import {
  Search,
  Compass,
  Upload,
  Loader2,
  Sparkles,
  AlertCircle,
  BookOpen,
  ArrowRight,
  CheckCircle2,
  X,
  Layers,
} from "lucide-react";
import { DashboardTaskbar } from "@/features/dashboard/components/DashboardTaskbar";
import { MobileDashboardHeader } from "@/features/dashboard/components/MobileDashboardHeader";
import { useDashboardStore } from "@/features/dashboard/stores/useDashboardStore";
import { useDashboardSessions } from "@/features/dashboard/hooks/useDashboardSessions";
import { discoveryApi, type ScholarlyPaper } from "../api/discoveryApi";
import { ScholarlyResultCard } from "./ScholarlyResultCard";
import { ScholarlySkeletonList } from "./ScholarlySkeletonList";
import { DocumentUploadModal } from "@/features/documents/components/DocumentUploadModal";
import { compareScholarlyPriority } from "../lib/scholarlyRanking";

const SUGGESTED_TOPICS = [
  "Direct Preference Optimization",
  "Transformer language models",
  "Retrieval Augmented Generation",
  "Deep Learning in Bioinformatics",
  "Diffusion Models",
  "State Space Models Mamba",
];

interface LandmarkPaper extends ScholarlyPaper {
  tag: string;
  oneLineSummary: string;
}

const LANDMARK_PAPERS: LandmarkPaper[] = [
  {
    title: "Attention Is All You Need",
    authors: ["Ashish Vaswani", "Noam Shazeer", "Niki Parmar", "Jakob Uszkoreit"],
    publication_year: 2017,
    venue: "NeurIPS 2017",
    arxiv_id: "1706.03762",
    doi: "10.48550/arXiv.1706.03762",
    access_status: "open_access_pdf",
    is_peer_reviewed: true,
    pdf_url: "https://arxiv.org/pdf/1706.03762.pdf",
    tag: "Architecture • Transformer",
    oneLineSummary: "Đề xuất kiến trúc Transformer thay thế hoàn toàn mạng tuần tự RNN/LSTM bằng cơ chế tự chú ý (Self-Attention).",
    abstract: "The dominant sequence transduction models are based on complex recurrent or convolutional neural networks. We propose the Transformer, a model architecture eschewing recurrence and entirely relying on an attention mechanism.",
  },
  {
    title: "Direct Preference Optimization: Your Language Model is Secretly a Reward Model",
    authors: ["Rafael Rafailov", "Archit Sharma", "Eric Mitchell", "Stefano Ermon"],
    publication_year: 2023,
    venue: "NeurIPS 2023",
    arxiv_id: "2305.18290",
    doi: "10.48550/arXiv.2305.18290",
    access_status: "open_access_pdf",
    is_peer_reviewed: true,
    pdf_url: "https://arxiv.org/pdf/2305.18290.pdf",
    tag: "Alignment • RLHF",
    oneLineSummary: "Căn chỉnh mô hình ngôn ngữ trực tiếp bằng cross-entropy loss từ dữ liệu sở thích, loại bỏ sự phức tạp của Reward Model.",
    abstract: "While reinforcement learning from human feedback (RLHF) has achieved impressive performance, it is complex and unstable. We propose Direct Preference Optimization (DPO), which implicitly optimizes the reward function with a simple cross-entropy loss.",
  },
  {
    title: "Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks",
    authors: ["Patrick Lewis", "Ethan Perez", "Aleksandra Piktus", "Fabio Petroni"],
    publication_year: 2020,
    venue: "NeurIPS 2020",
    arxiv_id: "2005.11401",
    doi: "10.48550/arXiv.2005.11401",
    access_status: "open_access_pdf",
    is_peer_reviewed: true,
    pdf_url: "https://arxiv.org/pdf/2005.11401.pdf",
    tag: "GraphRAG • Knowledge",
    oneLineSummary: "Kết hợp bộ nhớ tham số của LLM với bộ nhớ phi tham số qua cơ chế truy xuất dữ liệu ngoài để giảm ảo giác.",
    abstract: "Large pre-trained language models store factual knowledge in their parameters. We explore general-purpose fine-tuning recipes for retrieval-augmented generation (RAG) models which combine pre-trained parametric and non-parametric memory.",
  },
  {
    title: "Deep Residual Learning for Image Recognition",
    authors: ["Kaiming He", "Xiangyu Zhang", "Shaoqing Ren", "Jian Sun"],
    publication_year: 2016,
    venue: "CVPR 2016",
    arxiv_id: "1512.03385",
    doi: "10.48550/arXiv.1512.03385",
    access_status: "open_access_pdf",
    is_peer_reviewed: true,
    pdf_url: "https://arxiv.org/pdf/1512.03385.pdf",
    tag: "Vision • Deep Learning",
    oneLineSummary: "Đột phá kiến trúc mạng nơ-ron cực sâu hàng trăm tầng nhờ kỹ thuật kết nối tắt Residual (Skip Connections).",
    abstract: "Deeper neural networks are more difficult to train. We present a residual learning framework to ease the training of networks that are substantially deeper than those used previously.",
  },
];

export function DiscoveryPage({ hideTaskbar = false }: { hideTaskbar?: boolean } = {}) {
  const navigate = useNavigate();
  const location = useLocation();
  const toggleSidebar = useDashboardStore((s) => s.toggleSidebar);
  const { sessions } = useDashboardSessions();

  const [searchQuery, setSearchQuery] = useState("");
  const [isSearching, setIsSearching] = useState(false);
  const [searchResults, setSearchResults] = useState<ScholarlyPaper[]>([]);
  const [searchError, setSearchError] = useState<string | null>(null);
  const [openingPaperTitle, setOpeningPaperTitle] = useState<string | null>(null);
  const [isUploadModalOpen, setIsUploadModalOpen] = useState(false);
  const [filterMode, setFilterMode] = useState<"all" | "open_access" | "peer_reviewed">("all");

  const sortedResults = useMemo(
    () => [...searchResults].sort(compareScholarlyPriority),
    [searchResults]
  );

  const filteredResults = useMemo(() => {
    if (filterMode === "open_access") {
      return sortedResults.filter((p) => p.access_status === "open_access_pdf");
    }
    if (filterMode === "peer_reviewed") {
      return sortedResults.filter((p) => p.is_peer_reviewed);
    }
    return sortedResults;
  }, [sortedResults, filterMode]);

  const openAccessCount = useMemo(
    () => sortedResults.filter((p) => p.access_status === "open_access_pdf").length,
    [sortedResults]
  );

  const peerReviewedCount = useMemo(
    () => sortedResults.filter((p) => p.is_peer_reviewed).length,
    [sortedResults]
  );

  const handleSearch = useCallback(
    async (queryToSearch?: string) => {
      const q = (queryToSearch ?? searchQuery).trim();
      if (!q) return;

      if (queryToSearch) {
        setSearchQuery(queryToSearch);
      }

      setIsSearching(true);
      setSearchError(null);

      try {
        const results = await discoveryApi.search(q, 10);
        setSearchResults(results);
      } catch (err) {
        setSearchResults([]);
        setSearchError(
          err instanceof Error ? err.message : "Không thể tải kết quả tìm kiếm. Vui lòng thử lại."
        );
      } finally {
        setIsSearching(false);
      }
    },
    [searchQuery]
  );

  useEffect(() => {
    const params = new URLSearchParams(location.search);
    const qParam = params.get("q")?.trim();
    if (qParam) {
      handleSearch(qParam);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [location.search]);

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    handleSearch();
  };

  const handleClearSearch = () => {
    setSearchQuery("");
    setSearchResults([]);
    setSearchError(null);
    setFilterMode("all");
  };

  const handleOpenReading = async (paper: ScholarlyPaper) => {
    try {
      setOpeningPaperTitle(paper.title);
      setSearchError(null);
      const res = await discoveryApi.openReading({
        title: paper.title,
        authors: paper.authors,
        publication_year: paper.publication_year,
        doi: paper.doi,
        arxiv_id: paper.arxiv_id,
        abstract: paper.abstract,
        pdf_url: paper.pdf_url,
      });

      if (res?.session_id) {
        navigate(`/reading/${res.session_id}`);
      }
    } catch (err) {
      setSearchError(
        err instanceof Error
          ? err.message
          : "Không thể khởi tạo phiên đọc từ bài báo này. Vui lòng thử lại."
      );
    } finally {
      setOpeningPaperTitle(null);
    }
  };

  const hasResults = searchResults.length > 0;

  return (
    <div className="h-screen w-full flex bg-[#fdfcf9] dark:bg-[#181715] text-ink dark:text-[#f3f2ef] overflow-hidden select-none">
      {/* 1. Left Navigation Taskbar */}
      {!hideTaskbar && (
        <DashboardTaskbar
          sessions={sessions}
          onSelectSession={(id) => navigate(`/reading/${id}`)}
          onNewSession={() => navigate("/dashboard")}
        />
      )}

      {/* 2. Main Content Area */}
      <main className="flex-1 flex flex-col h-screen overflow-hidden relative">
        <MobileDashboardHeader
          onToggleSidebar={toggleSidebar}
          onNewSession={() => navigate("/dashboard")}
        />

        {/* Top Header */}
        <header className="h-14 px-6 border-b border-[#e8e4dc] dark:border-[#2e2b26] bg-[#fdfcf9] dark:bg-[#1c1b18] flex items-center justify-between shrink-0">
          <div className="flex items-center gap-3">
            <div className="w-8 h-8 rounded-lg bg-coral-500/10 text-coral-600 dark:text-coral-400 flex items-center justify-center">
              <Compass className="w-4 h-4 stroke-[2]" />
            </div>
            <div>
              <h1 className="text-sm font-semibold font-anthropic-serif text-ink dark:text-zinc-100 flex items-center gap-2">
                Khám phá Đề tài & Bài báo
                {hasResults && (
                  <span className="text-[10px] font-mono px-2 py-0.5 rounded-full bg-zinc-100 dark:bg-zinc-800 text-muted dark:text-zinc-400 font-normal">
                    {searchResults.length} kết quả
                  </span>
                )}
              </h1>
              <p className="text-[11px] text-muted dark:text-zinc-400 font-sans">
                {hasResults
                  ? "Danh sách bài báo học thuật đối chiếu đa nguồn (arXiv, Semantic Scholar, Exa)"
                  : "Tìm kiếm bài báo mở và bắt đầu phiên nghiên cứu chỉ với một cú nhấp"}
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2">
            {hasResults && (
              <button
                type="button"
                onClick={handleClearSearch}
                aria-label="Trang khám phá"
                className="h-8 px-2.5 rounded-lg text-xs font-medium border border-[#e2dcd2] dark:border-[#322f2a] bg-white dark:bg-[#252320] text-muted hover:text-ink dark:hover:text-zinc-200 flex items-center gap-1.5 transition-colors cursor-pointer"
                title="Quay lại trang khám phá chính"
              >
                <X className="w-3.5 h-3.5" />
                <span className="hidden sm:inline">Trang khám phá</span>
              </button>
            )}
            <button
              type="button"
              onClick={() => setIsUploadModalOpen(true)}
              className="h-8 px-3 rounded-lg text-xs font-medium border border-hairline bg-white dark:bg-[#252320] text-ink dark:text-zinc-200 hover:border-zinc-400 flex items-center gap-1.5 transition-colors cursor-pointer shadow-2xs"
            >
              <Upload className="w-3.5 h-3.5 text-muted" />
              <span>Tải lên PDF</span>
            </button>
          </div>
        </header>

        {/* Active Search & Filter Header Band (Shown when results exist or while searching) */}
        {(hasResults || isSearching) && (
          <div className="px-6 py-3 border-b border-[#e8e4dc] dark:border-[#2e2b26] bg-[#f8f6f0] dark:bg-[#1a1916] shrink-0 space-y-3">
            <form onSubmit={handleSubmit} className="max-w-4xl mx-auto flex items-center gap-2">
              <div className="flex-1 relative">
                <Search className="w-4 h-4 text-muted absolute left-3.5 top-1/2 -translate-y-1/2" />
                <input
                  type="text"
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter") {
                      e.preventDefault();
                      handleSearch();
                    }
                  }}
                  placeholder="Tìm kiếm bài báo học thuật theo chủ đề, tiêu đề, DOI hoặc arXiv ID..."
                  className="w-full pl-10 pr-4 py-2 rounded-xl bg-white dark:bg-[#22201c] border border-hairline text-xs outline-none focus:border-coral-500 text-ink dark:text-zinc-100 font-sans shadow-xs transition-all"
                />
              </div>
              <button
                type="submit"
                disabled={isSearching || !searchQuery.trim()}
                className="h-9 px-4 rounded-xl text-xs font-medium flex items-center gap-2 bg-ink dark:bg-white text-white dark:text-black hover:opacity-90 disabled:opacity-50 transition-colors cursor-pointer shrink-0 shadow-xs"
              >
                {isSearching ? (
                  <>
                    <Loader2 className="w-3.5 h-3.5 animate-spin" />
                    <span>Đang tìm...</span>
                  </>
                ) : (
                  <>
                    <Search className="w-3.5 h-3.5" />
                    <span>Tìm kiếm</span>
                  </>
                )}
              </button>
            </form>

            {/* Filter Pills */}
            {hasResults && (
              <div className="max-w-4xl mx-auto flex items-center gap-2 pt-0.5 text-xs">
                <span className="text-[11px] text-muted font-medium mr-1">Bộ lọc:</span>
                <button
                  type="button"
                  onClick={() => setFilterMode("all")}
                  className={`px-2.5 py-1 rounded-full text-[11px] font-medium transition-colors cursor-pointer ${
                    filterMode === "all"
                      ? "bg-ink dark:bg-white text-white dark:text-black shadow-2xs"
                      : "bg-white dark:bg-[#24221e] border border-hairline text-muted hover:text-ink dark:hover:text-zinc-200"
                  }`}
                >
                  Tất cả ({sortedResults.length})
                </button>
                <button
                  type="button"
                  onClick={() => setFilterMode("open_access")}
                  className={`px-2.5 py-1 rounded-full text-[11px] font-medium transition-colors cursor-pointer flex items-center gap-1.5 ${
                    filterMode === "open_access"
                      ? "bg-emerald-600 text-white shadow-2xs"
                      : "bg-white dark:bg-[#24221e] border border-hairline text-muted hover:text-ink dark:hover:text-zinc-200"
                  }`}
                >
                  <span className="w-1.5 h-1.5 rounded-full bg-emerald-500" />
                  <span>Open Access PDF ({openAccessCount})</span>
                </button>
                {peerReviewedCount > 0 && (
                  <button
                    type="button"
                    onClick={() => setFilterMode("peer_reviewed")}
                    className={`px-2.5 py-1 rounded-full text-[11px] font-medium transition-colors cursor-pointer flex items-center gap-1.5 ${
                      filterMode === "peer_reviewed"
                        ? "bg-purple-600 text-white shadow-2xs"
                        : "bg-white dark:bg-[#24221e] border border-hairline text-muted hover:text-ink dark:hover:text-zinc-200"
                    }`}
                  >
                    <CheckCircle2 className="w-3 h-3" />
                    <span>Đã bình duyệt ({peerReviewedCount})</span>
                  </button>
                )}
              </div>
            )}
          </div>
        )}

        {/* Main Content Body */}
        <div className="flex-1 overflow-y-auto p-6 scrollbar-thin">
          <div className="max-w-4xl mx-auto">
            {searchError && (
              <div
                role="alert"
                className="mb-6 p-3.5 rounded-xl bg-rose-500/10 border border-rose-500/20 text-rose-600 dark:text-rose-400 text-xs flex items-center gap-2 font-sans"
              >
                <AlertCircle className="w-4 h-4 shrink-0" />
                <span>{searchError}</span>
              </div>
            )}

            {/* 1. Loading State */}
            {isSearching ? (
              <div className="space-y-4">
                <div className="py-4 flex items-center gap-2 text-xs text-muted font-sans">
                  <Loader2 className="w-4 h-4 animate-spin text-coral-600" />
                  <span>Đang truy vấn các cơ sở dữ liệu học thuật mở (arXiv, Semantic Scholar, Exa)...</span>
                </div>
                <ScholarlySkeletonList />
              </div>
            ) : hasResults ? (
              /* 2. Results List View */
              <div className="space-y-4 pb-12">
                <div className="flex items-center justify-between text-xs text-muted">
                  <span>
                    Hiển thị <strong>{filteredResults.length}</strong> bài báo khoa học phù hợp
                  </span>
                  <span className="text-[11px] italic">Sắp xếp theo độ phù hợp học thuật</span>
                </div>
                {filteredResults.map((paper, idx) => (
                  <div
                    key={paper.doi || paper.arxiv_id || `${paper.title}-${idx}`}
                    className="space-y-1.5"
                  >
                    <ScholarlyResultCard
                      paper={paper}
                      onOpenReading={handleOpenReading}
                      isLoading={openingPaperTitle === paper.title}
                    />
                  </div>
                ))}
              </div>
            ) : (
              /* 3. Option 1: Warm Academic Minimalist Hero View (Zero-Query State) */
              <div className="py-6 sm:py-10 flex flex-col items-center">
                {/* Visual Header Pill */}
                <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full text-xs font-medium bg-[#c15f3e]/10 text-[#c15f3e] border border-[#c15f3e]/20 mb-5 shadow-2xs">
                  <Sparkles className="w-3.5 h-3.5" />
                  <span>Khám phá Học thuật & Sàng lọc Đề tài</span>
                </div>

                {/* Hero Title & Subtitle */}
                <h2 className="text-2xl sm:text-3xl font-serif font-bold text-ink dark:text-zinc-100 tracking-tight text-center leading-snug mb-3 max-w-2xl">
                  Khám phá bài báo mở & bắt đầu phiên nghiên cứu
                </h2>
                <p className="text-xs sm:text-sm text-muted dark:text-zinc-400 font-sans text-center max-w-xl leading-relaxed mb-8">
                  Truy vấn hàng triệu bài báo mở trên arXiv & kho tri thức khoa học. Socratic AI đã sẵn sàng hỗ trợ giải phẫu công thức, liên kết đồ thị và kiểm chứng luận điểm.
                </p>

                {/* Big Center Search Bar */}
                <form
                  onSubmit={handleSubmit}
                  className="w-full max-w-2xl relative mb-4"
                >
                  <div className="relative flex items-center rounded-2xl bg-white dark:bg-[#201e1a] border border-[#e2dcd2] dark:border-[#322f2a] shadow-[0_8px_30px_rgba(0,0,0,0.06)] dark:shadow-[0_8px_30px_rgba(0,0,0,0.35)] focus-within:border-[#c15f3e] focus-within:ring-2 focus-within:ring-[#c15f3e]/20 transition-all duration-200">
                    <Search className="w-5 h-5 text-muted ml-4 shrink-0" />
                    <input
                      type="text"
                      value={searchQuery}
                      onChange={(e) => setSearchQuery(e.target.value)}
                      onKeyDown={(e) => {
                        if (e.key === "Enter") {
                          e.preventDefault();
                          handleSearch();
                        }
                      }}
                      placeholder="Tìm kiếm bài báo học thuật theo chủ đề, tiêu đề, DOI hoặc arXiv ID..."
                      className="w-full px-3 py-4 text-xs sm:text-sm bg-transparent outline-none text-ink dark:text-zinc-100 placeholder:text-muted/70 font-sans"
                    />
                    <button
                      type="submit"
                      disabled={!searchQuery.trim()}
                      className="mr-2 px-4 py-2 rounded-xl text-xs font-medium bg-[#1c1b18] dark:bg-[#fdfcf9] text-white dark:text-[#1c1b18] hover:opacity-90 disabled:opacity-40 transition-all cursor-pointer flex items-center gap-1.5 shrink-0 shadow-xs"
                    >
                      <span>Tìm kiếm</span>
                      <ArrowRight className="w-3.5 h-3.5" />
                    </button>
                  </div>
                </form>

                {/* Suggested Research Topics */}
                <div className="w-full max-w-2xl flex items-center justify-center gap-1.5 flex-wrap text-[11px] text-muted mb-12">
                  <span className="font-medium text-zinc-500 dark:text-zinc-400 mr-1 flex items-center gap-1">
                    <Sparkles className="w-3 h-3 text-[#c15f3e]" /> Gợi ý:
                  </span>
                  {SUGGESTED_TOPICS.map((topic) => (
                    <button
                      key={topic}
                      type="button"
                      onClick={() => handleSearch(topic)}
                      className="px-2.5 py-1 rounded-lg bg-white/80 dark:bg-[#22201c] border border-[#e2dcd2] dark:border-[#322f2a] hover:border-[#c15f3e] text-zinc-700 dark:text-zinc-300 transition-colors cursor-pointer font-sans shadow-2xs hover:text-[#c15f3e]"
                    >
                      {topic}
                    </button>
                  ))}
                </div>

                {/* Landmark Papers Grid Showcase */}
                <div className="w-full text-left pt-2 border-t border-[#e8e4dc]/70 dark:border-[#2e2b26]/70">
                  <div className="flex items-center justify-between mb-4">
                    <div className="flex items-center gap-2">
                      <div className="w-5 h-5 rounded bg-coral-500/10 text-coral-600 dark:text-coral-400 flex items-center justify-center">
                        <BookOpen className="w-3 h-3" />
                      </div>
                      <h3 className="text-xs font-semibold uppercase tracking-wider text-ink dark:text-zinc-200">
                        Bài báo Kinh điển Khuyên đọc (Landmark Papers)
                      </h3>
                    </div>
                    <span className="text-[11px] text-muted">
                      Nhấp mở phiên đọc giải phẫu ngay với Socratic AI
                    </span>
                  </div>

                  <div className="grid grid-cols-1 md:grid-cols-2 gap-3.5">
                    {LANDMARK_PAPERS.map((paper) => (
                      <div
                        key={paper.arxiv_id || paper.title}
                        className="p-4 rounded-xl border border-[#e2dcd2] dark:border-[#2e2b26] bg-white dark:bg-[#1f1d1a] hover:border-[#c15f3e]/40 dark:hover:border-[#c15f3e]/40 hover:shadow-sm transition-all duration-200 flex flex-col justify-between gap-3 group"
                      >
                        <div className="space-y-1.5">
                          {/* Tag & Year */}
                          <div className="flex items-center justify-between text-[10.5px]">
                            <span className="inline-flex items-center px-2 py-0.5 rounded-md font-medium bg-[#c15f3e]/10 text-[#c15f3e] dark:text-coral-300 border border-[#c15f3e]/20">
                              {paper.tag}
                            </span>
                            <span className="font-mono text-muted">
                              {paper.venue || paper.publication_year}
                            </span>
                          </div>

                          {/* Paper Title */}
                          <h4 className="text-sm font-serif font-bold text-ink dark:text-zinc-100 group-hover:text-[#c15f3e] transition-colors line-clamp-2 leading-snug">
                            {paper.title}
                          </h4>

                          {/* Authors */}
                          <p className="text-[11px] text-muted line-clamp-1">
                            {paper.authors.join(", ")}
                          </p>

                          {/* One Line Intuition */}
                          <p className="text-xs text-zinc-600 dark:text-zinc-300 leading-relaxed font-sans line-clamp-2 pt-1 border-t border-[#f0ede6] dark:border-[#2a2723]">
                            {paper.oneLineSummary}
                          </p>
                        </div>

                        {/* Action buttons */}
                        <div className="flex items-center justify-between pt-1">
                          <button
                            type="button"
                            onClick={() => handleSearch(paper.title)}
                            className="text-[11px] text-muted hover:text-ink dark:hover:text-zinc-200 font-medium transition-colors cursor-pointer flex items-center gap-1"
                          >
                            <Layers className="w-3 h-3" />
                            <span>Xem liên quan</span>
                          </button>
                          <button
                            type="button"
                            onClick={() => handleOpenReading(paper)}
                            disabled={openingPaperTitle === paper.title}
                            className="px-3 py-1.5 rounded-lg text-xs font-medium bg-[#c15f3e]/10 hover:bg-[#c15f3e] text-[#c15f3e] hover:text-white border border-[#c15f3e]/30 transition-all cursor-pointer flex items-center gap-1.5 shadow-2xs"
                          >
                            {openingPaperTitle === paper.title ? (
                              <>
                                <Loader2 className="w-3 h-3 animate-spin" />
                                <span>Đang mở...</span>
                              </>
                            ) : (
                              <>
                                <span>Mở Đọc Sâu</span>
                                <ArrowRight className="w-3 h-3" />
                              </>
                            )}
                          </button>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            )}
          </div>
        </div>
      </main>

      {/* PDF Upload Modal */}
      <DocumentUploadModal
        isOpen={isUploadModalOpen}
        onClose={() => setIsUploadModalOpen(false)}
        onUploadSuccess={() => {
          navigate("/dashboard");
        }}
      />
    </div>
  );
}
