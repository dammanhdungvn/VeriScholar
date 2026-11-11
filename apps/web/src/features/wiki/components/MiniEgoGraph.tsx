import { useState } from "react";
import { ChevronDown, ChevronUp, Network } from "lucide-react";
import { cn } from "@/lib/utils";
import type { WikiPageItem } from "@/features/library/types";

export interface MiniEgoGraphProps {
  activePage: WikiPageItem;
  allPages?: WikiPageItem[];
  onSelectSlug?: (slug: string) => void;
  onOpenOnGraph?: (page: WikiPageItem) => void;
  className?: string;
  initialOpen?: boolean;
}

export function MiniEgoGraph({
  activePage,
  allPages = [],
  onSelectSlug,
  onOpenOnGraph,
  className,
  initialOpen = false,
}: MiniEgoGraphProps) {
  const meta = activePage.yaml_metadata || {};
  const prereqSlugs = (meta.prerequisite_slugs as string[]) || [];
  const derivSlugs = (meta.derivative_slugs as string[]) || [];
  const formulas = (meta.formulas as Array<{ name: string; slug?: string; latex?: string }>) || [];

  const totalConnections = prereqSlugs.length + derivSlugs.length + formulas.length;
  // When connection count is 0, keep collapsed by default to eliminate visual clutter
  const [isOpen, setIsOpen] = useState(totalConnections > 0 ? initialOpen : false);

  // Helper to resolve title from slug
  const resolveTitle = (slug: string) => {
    const found = allPages.find((p) => p.slug === slug);
    return found ? found.title : slug;
  };

  const centerTitle = activePage.title;

  return (
    <div
      data-testid="mini-ego-graph"
      className={cn(
        "rounded-2xl border border-[#e8e4dc] dark:border-[#2e2b26] bg-[#fbf9f5] dark:bg-[#1a1916]/80 overflow-hidden transition-all shadow-2xs",
        className
      )}
    >
      {/* Header bar with toggle */}
      <div className="px-4 py-2.5 flex items-center justify-between gap-3 bg-[#f6f2ea]/80 dark:bg-[#201e1a]/80 border-b border-[#e8e4dc] dark:border-[#2a2824]">
        <div className="flex items-center gap-2 flex-wrap">
          <Network className="w-4 h-4 text-[#c15f3e]" />
          <span className="text-xs font-semibold text-ink dark:text-zinc-200">
            1-Hop Ego Graph
          </span>
          <span className="text-[10px] text-muted font-mono">
            ({prereqSlugs.length} prerequisites · {derivSlugs.length} successors · {formulas.length} formulas)
          </span>
        </div>

        <div className="flex items-center gap-2 shrink-0">
          {onOpenOnGraph && (
            <button
              type="button"
              onClick={() => onOpenOnGraph(activePage)}
              className="text-[11px] text-[#c15f3e] hover:underline font-medium cursor-pointer"
              title="View in Knowledge Graph"
            >
              View in Graph
            </button>
          )}

          <button
            type="button"
            onClick={() => setIsOpen((prev) => !prev)}
            aria-expanded={isOpen}
            className="px-2.5 py-1 rounded-lg bg-white dark:bg-[#181715] border border-[#e2dcd2] dark:border-[#322f2a] text-xs font-medium text-ink dark:text-zinc-200 hover:bg-[#ede7dd] dark:hover:bg-[#262420] transition-colors flex items-center gap-1 cursor-pointer shadow-2xs"
          >
            <span>{isOpen ? "Collapse 1-Hop Graph" : "Expand 1-Hop Graph"}</span>
            {isOpen ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
          </button>
        </div>
      </div>

      {/* Collapsible SVG body */}
      {isOpen && (
        <div className="p-4 flex flex-col items-center justify-center overflow-x-auto">
          <svg
            data-testid="mini-ego-graph-svg"
            viewBox="0 0 640 240"
            className="w-full max-w-2xl h-auto select-none"
            style={{ minWidth: 480 }}
          >
            <defs>
              <marker
                id="ego-arrow"
                viewBox="0 0 10 10"
                refX="6"
                refY="5"
                markerWidth="6"
                markerHeight="6"
                orient="auto-start-reverse"
              >
                <path d="M 0 1 L 8 5 L 0 9 z" fill="#c15f3e" opacity="0.8" />
              </marker>
              <marker
                id="ego-arrow-gray"
                viewBox="0 0 10 10"
                refX="6"
                refY="5"
                markerWidth="6"
                markerHeight="6"
                orient="auto-start-reverse"
              >
                <path d="M 0 1 L 8 5 L 0 9 z" fill="#a19d95" opacity="0.8" />
              </marker>
            </defs>

            {/* --- EDGES --- */}
            {/* Prereq to Center */}
            {prereqSlugs.map((slug, idx) => {
              const yPos = 50 + idx * 45;
              return (
                <path
                  key={`edge-prereq-${slug}-${idx}`}
                  d={`M 170 ${yPos} C 240 ${yPos}, 240 100, 275 100`}
                  fill="none"
                  stroke="#c15f3e"
                  strokeWidth="1.5"
                  strokeDasharray="4 2"
                  markerEnd="url(#ego-arrow)"
                />
              );
            })}

            {/* Center to Derivative */}
            {derivSlugs.map((slug, idx) => {
              const yPos = 45 + idx * 45;
              return (
                <path
                  key={`edge-deriv-${slug}-${idx}`}
                  d={`M 395 100 C 430 100, 430 ${yPos}, 480 ${yPos}`}
                  fill="none"
                  stroke="#c15f3e"
                  strokeWidth="1.5"
                  markerEnd="url(#ego-arrow)"
                />
              );
            })}

            {/* Center to Formula below */}
            {formulas.map((_, idx) => {
              const xPos = 240 + idx * 160;
              return (
                <path
                  key={`edge-formula-${idx}`}
                  d={`M 335 125 L ${xPos} 185`}
                  fill="none"
                  stroke="#a19d95"
                  strokeWidth="1.2"
                  strokeDasharray="3 3"
                  markerEnd="url(#ego-arrow-gray)"
                />
              );
            })}

            {/* --- NODES --- */}
            {/* 1. Prerequisites (Left) */}
            <text x="30" y="24" className="text-[10px] font-mono uppercase fill-muted font-semibold tracking-wider">
              Tiền đề lý thuyết (REQUIRES)
            </text>
            {prereqSlugs.length === 0 ? (
              <text x="50" y="60" className="text-[11px] fill-zinc-400 font-serif italic">
                (Không có tiền đề ghi nhận)
              </text>
            ) : (
              prereqSlugs.map((slug, idx) => {
                const yPos = 35 + idx * 45;
                const title = resolveTitle(slug);
                return (
                  <g
                    key={`node-prereq-${slug}`}
                    role="button"
                    tabIndex={0}
                    onClick={() => onSelectSlug?.(slug)}
                    onKeyDown={(e) => {
                      if (e.key === "Enter" || e.key === " ") {
                        e.preventDefault();
                        onSelectSlug?.(slug);
                      }
                    }}
                    className="cursor-pointer group"
                  >
                    <rect
                      x="20"
                      y={yPos}
                      width="150"
                      height="32"
                      rx="6"
                      className="fill-white dark:fill-[#252320] stroke-[#e2dcd2] dark:stroke-[#3a3731] group-hover:stroke-[#c15f3e] transition-colors"
                    />
                    <text
                      x="30"
                      y={yPos + 20}
                      className="text-[11px] font-medium fill-ink dark:fill-zinc-100 group-hover:fill-[#c15f3e] transition-colors"
                    >
                      {title.length > 20 ? title.substring(0, 19) + "…" : title}
                    </text>
                  </g>
                );
              })
            )}

            {/* 2. Active Center Paper */}
            <g
              role="button"
              tabIndex={0}
              onClick={() => onOpenOnGraph?.(activePage)}
              onKeyDown={(e) => {
                if (e.key === "Enter" || e.key === " ") {
                  e.preventDefault();
                  onOpenOnGraph?.(activePage);
                }
              }}
              className="cursor-pointer"
            >
              <rect
                x="250"
                y="75"
                width="160"
                height="50"
                rx="8"
                className="fill-[#c15f3e]/10 stroke-[#c15f3e] stroke-2"
              />
              <text
                x="330"
                y="96"
                textAnchor="middle"
                className="text-[12px] font-bold fill-[#c15f3e]"
              >
                {centerTitle.length > 22 ? centerTitle.substring(0, 21) + "…" : centerTitle}
              </text>
              <text
                x="330"
                y="114"
                textAnchor="middle"
                className="text-[10px] font-mono fill-muted"
              >
                {activePage.slug}
              </text>
            </g>

            {/* 3. Derivatives (Right) */}
            <text x="490" y="24" className="text-[10px] font-mono uppercase fill-muted font-semibold tracking-wider">
              Công trình kế thừa (DERIVES_FROM)
            </text>
            {derivSlugs.length === 0 ? (
              <text x="490" y="60" className="text-[11px] fill-zinc-400 font-serif italic">
                (Chưa có công trình kế thừa)
              </text>
            ) : (
              derivSlugs.map((slug, idx) => {
                const yPos = 30 + idx * 45;
                const title = resolveTitle(slug);
                return (
                  <g
                    key={`node-deriv-${slug}`}
                    role="button"
                    tabIndex={0}
                    onClick={() => onSelectSlug?.(slug)}
                    onKeyDown={(e) => {
                      if (e.key === "Enter" || e.key === " ") {
                        e.preventDefault();
                        onSelectSlug?.(slug);
                      }
                    }}
                    className="cursor-pointer group"
                  >
                    <rect
                      x="480"
                      y={yPos}
                      width="150"
                      height="32"
                      rx="6"
                      className="fill-white dark:fill-[#252320] stroke-[#e2dcd2] dark:stroke-[#3a3731] group-hover:stroke-[#c15f3e] transition-colors"
                    />
                    <text
                      x="490"
                      y={yPos + 20}
                      className="text-[11px] font-medium fill-ink dark:fill-zinc-100 group-hover:fill-[#c15f3e] transition-colors"
                    >
                      {title.length > 20 ? title.substring(0, 19) + "…" : title}
                    </text>
                  </g>
                );
              })
            )}

            {/* 4. Formulas / Attached Concepts (Bottom) */}
            {formulas.map((f, idx) => {
              const xPos = 160 + idx * 170;
              const fName = f.name || "Formula";
              return (
                <g
                  key={`node-formula-${idx}`}
                  role="button"
                  tabIndex={0}
                  onClick={() => f.slug && onSelectSlug?.(f.slug)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter" || e.key === " ") {
                      e.preventDefault();
                      if (f.slug) onSelectSlug?.(f.slug);
                    }
                  }}
                  className="cursor-pointer group"
                >
                  <rect
                    x={xPos}
                    y="185"
                    width="155"
                    height="30"
                    rx="6"
                    className="fill-[#f5f1e9] dark:fill-[#23211e] stroke-[#e2dcd2] dark:stroke-[#322f2a] group-hover:stroke-[#c15f3e] transition-colors"
                  />
                  <text
                    x={xPos + 10}
                    y="204"
                    className="text-[10px] font-medium font-mono fill-ink dark:fill-zinc-200 group-hover:fill-[#c15f3e] transition-colors"
                  >
                    📐 {fName.length > 18 ? fName.substring(0, 17) + "…" : fName}
                  </text>
                </g>
              );
            })}
          </svg>
        </div>
      )}
    </div>
  );
}
