import { useEffect, useRef } from "react";
import {
  Brain,
  FileText,
  Bug,
  ShieldCheck,
  Eye,
  PlusCircle,
  Sparkles,
  Folder,
  FileCode,
  File,
} from "lucide-react";
import { cn } from "@/lib/utils";

export interface ComposerSkillItem {
  name: string;
  command: string;
  description: string;
  category: string;
  source?: string;
}

export interface ComposerMentionItem {
  path: string;
  isDir: boolean;
}

export const DEFAULT_COMPOSER_SKILLS: ComposerSkillItem[] = [
  {
    name: "brainstorming",
    command: "/brainstorming",
    description: "Explore ideas, angles, and counterarguments before writing",
    category: "workflow",
  },
  {
    name: "writing-plans",
    command: "/writing-plans",
    description: "Structure research sections, milestones, and proofs step-by-step",
    category: "workflow",
  },
  {
    name: "systematic-debugging",
    command: "/systematic-debugging",
    description: "Diagnose LaTeX compilation errors, broken refs, and bad macros",
    category: "workflow",
  },
  {
    name: "verification",
    command: "/verification",
    description: "Verify claims, theorem consistency, equations, and tables",
    category: "workflow",
  },
  {
    name: "review",
    command: "/review",
    description: "Perform peer-review pass for clarity, rigor, and scholarly style",
    category: "workflow",
  },
  {
    name: "create-skill",
    command: "/create-skill",
    description: "Author a new workspace skill in .agents/skills/ for your paper",
    category: "workflow",
  },
];

export function extractMentionsFromText(text: string): string[] {
  if (!text) return [];
  const regex = /(?:^|\s)@([a-zA-Z0-9_\-\./]+)/g;
  const matches: string[] = [];
  let m: RegExpExecArray | null;
  while ((m = regex.exec(text)) !== null) {
    let clean = m[1].trim();
    // Strip trailing punctuation like comma or period if at end of word/sentence
    clean = clean.replace(/[,\.]$/, "");
    if (clean && !matches.includes(clean)) {
      matches.push(clean);
    }
  }
  return matches;
}

export interface ComposerCommandMenuProps {
  type: "skill" | "mention";
  skills?: ComposerSkillItem[];
  workspacePaths?: ComposerMentionItem[];
  filterQuery: string;
  selectedIndex: number;
  onSelectSkill: (skill: ComposerSkillItem) => void;
  onSelectMention: (mention: ComposerMentionItem) => void;
  onHoverIndex?: (index: number) => void;
  className?: string;
}

function getSkillIcon(command: string) {
  const cleanCmd = command.toLowerCase().replace(/^\//, "");
  switch (cleanCmd) {
    case "brainstorming":
      return <Brain className="w-4 h-4 text-amber-500 shrink-0" />;
    case "writing-plans":
      return <FileText className="w-4 h-4 text-emerald-500 shrink-0" />;
    case "systematic-debugging":
      return <Bug className="w-4 h-4 text-rose-500 shrink-0" />;
    case "verification":
      return <ShieldCheck className="w-4 h-4 text-sky-500 shrink-0" />;
    case "review":
      return <Eye className="w-4 h-4 text-purple-500 shrink-0" />;
    case "create-skill":
      return <PlusCircle className="w-4 h-4 text-coral-500 shrink-0" />;
    default:
      return <Sparkles className="w-4 h-4 text-coral-500 shrink-0" />;
  }
}

function getMentionIcon(path: string, isDir: boolean) {
  if (isDir) {
    return <Folder className="w-4 h-4 text-amber-500 shrink-0" />;
  }
  if (path.endsWith(".tex") || path.endsWith(".cls") || path.endsWith(".sty")) {
    return <FileCode className="w-4 h-4 text-sky-500 shrink-0" />;
  }
  return <File className="w-4 h-4 text-zinc-500 shrink-0" />;
}

export function ComposerCommandMenu({
  type,
  skills = [],
  workspacePaths = [],
  filterQuery,
  selectedIndex,
  onSelectSkill,
  onSelectMention,
  onHoverIndex,
  className,
}: ComposerCommandMenuProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const selectedItemRef = useRef<HTMLButtonElement>(null);

  const cleanQuery = filterQuery.toLowerCase().trim();

  // Filter skills
  const filteredSkills =
    type === "skill"
      ? skills.filter(
          (s) =>
            s.command.toLowerCase().includes(cleanQuery) ||
            s.name.toLowerCase().includes(cleanQuery) ||
            s.description.toLowerCase().includes(cleanQuery)
        )
      : [];

  // Filter and sort mentions: folders first, then files
  const filteredMentions =
    type === "mention"
      ? workspacePaths
          .filter((m) => m.path.toLowerCase().includes(cleanQuery))
          .sort((a, b) => {
            if (a.isDir && !b.isDir) return -1;
            if (!a.isDir && b.isDir) return 1;
            return a.path.localeCompare(b.path);
          })
      : [];

  const itemsCount =
    type === "skill" ? filteredSkills.length : filteredMentions.length;

  useEffect(() => {
    if (selectedItemRef.current && containerRef.current) {
      selectedItemRef.current.scrollIntoView({
        block: "nearest",
        behavior: "smooth",
      });
    }
  }, [selectedIndex]);

  if (itemsCount === 0) {
    return (
      <div
        data-testid="composer-command-menu"
        className={cn(
          "absolute bottom-full left-0 right-0 mb-2 p-3 rounded-2xl border bg-[#fbf9f5] dark:bg-[#212120] border-[#e5dfd4] dark:border-[#38342e] shadow-lg dark:shadow-2xl z-50 text-xs text-muted dark:text-zinc-400 select-none",
          className
        )}
      >
        No matching {type === "skill" ? "skills" : "files or folders"} found.
      </div>
    );
  }

  return (
    <div
      ref={containerRef}
      data-testid="composer-command-menu"
      className={cn(
        "absolute bottom-full left-0 right-0 mb-2 max-h-64 overflow-y-auto p-1.5 rounded-2xl border bg-[#fbf9f5] dark:bg-[#212120] border-[#e5dfd4] dark:border-[#38342e] shadow-lg dark:shadow-2xl z-50 flex flex-col gap-0.5 select-none font-anthropic-sans",
        className
      )}
    >
      <div className="px-2 py-1 text-[11px] font-semibold text-muted/70 dark:text-zinc-400 uppercase tracking-wider">
        {type === "skill" ? "Available Skills" : "Workspace Files & Folders"}
      </div>

      {type === "skill" &&
        filteredSkills.map((skill, idx) => {
          const isSelected = selectedIndex === idx;
          const cmdKey = skill.command.replace(/^\//, "");
          return (
            <button
              key={skill.command}
              ref={isSelected ? selectedItemRef : null}
              type="button"
              data-testid={`command-item-${cmdKey}`}
              onClick={() => onSelectSkill(skill)}
              onMouseEnter={() => onHoverIndex?.(idx)}
              className={cn(
                "w-full px-2.5 py-2 rounded-xl flex items-center justify-between gap-2.5 text-left transition-colors cursor-pointer text-xs",
                isSelected
                  ? "bg-coral-500/10 text-coral-700 dark:text-coral-300 dark:bg-white/[0.08]"
                  : "text-ink dark:text-zinc-200 hover:bg-black/[0.04] dark:hover:bg-white/[0.04]"
              )}
            >
              <div className="flex items-center gap-2 min-w-0 flex-1">
                {getSkillIcon(skill.command)}
                <span className="font-semibold font-mono text-xs shrink-0 text-ink dark:text-zinc-100">
                  {skill.command}
                </span>
                <span className="text-[11px] text-muted dark:text-zinc-400 truncate min-w-0 flex-1 hidden sm:block">
                  {skill.description}
                </span>
              </div>
              <span className="text-[10px] px-1.5 py-0.5 rounded font-medium bg-black/[0.04] dark:bg-white/[0.06] text-muted dark:text-zinc-400 shrink-0">
                {skill.category}
              </span>
            </button>
          );
        })}

      {type === "mention" &&
        filteredMentions.map((mention, idx) => {
          const isSelected = selectedIndex === idx;
          return (
            <button
              key={mention.path}
              ref={isSelected ? selectedItemRef : null}
              type="button"
              data-testid={`mention-item-${mention.path}`}
              onClick={() => onSelectMention(mention)}
              onMouseEnter={() => onHoverIndex?.(idx)}
              className={cn(
                "w-full px-2.5 py-2 rounded-xl flex items-center justify-between gap-2.5 text-left transition-colors cursor-pointer text-xs",
                isSelected
                  ? "bg-coral-500/10 text-coral-700 dark:text-coral-300 dark:bg-white/[0.08]"
                  : "text-ink dark:text-zinc-200 hover:bg-black/[0.04] dark:hover:bg-white/[0.04]"
              )}
            >
              <div className="flex items-center gap-2 min-w-0 flex-1">
                {getMentionIcon(mention.path, mention.isDir)}
                <span className="font-medium truncate min-w-0 flex-1 text-ink dark:text-zinc-100 font-mono text-[11px]">
                  {mention.path}
                </span>
              </div>
              <span className="text-[10px] px-1.5 py-0.5 rounded font-medium bg-black/[0.04] dark:bg-white/[0.06] text-muted dark:text-zinc-400 shrink-0">
                {mention.isDir ? "Folder" : "File"}
              </span>
            </button>
          );
        })}
    </div>
  );
}
