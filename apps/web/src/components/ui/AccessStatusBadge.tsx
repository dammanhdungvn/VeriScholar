import * as React from "react";
import { cn } from "@/lib/utils";

export type AccessStatus =
  | "open_access_pdf"
  | "abstract_only"
  | "in_session"
  | "unverified"
  | "paywalled"
  | "peer_reviewed";

interface StatusConfig {
  label: string;
  containerClass: string;
  dotClass: string;
  defaultTitle: string;
}

const STATUS_CONFIGS: Record<AccessStatus, StatusConfig> = {
  open_access_pdf: {
    label: "OPEN ACCESS",
    containerClass:
      "bg-emerald-500/10 text-emerald-700 dark:text-emerald-400 border-emerald-500/20",
    dotClass: "bg-emerald-500",
    defaultTitle: "Open Access full-text PDF available",
  },
  abstract_only: {
    label: "ABSTRACT ONLY",
    containerClass:
      "bg-zinc-500/10 text-zinc-700 dark:text-zinc-400 border-zinc-500/20",
    dotClass: "bg-zinc-400",
    defaultTitle: "Abstract only available",
  },
  in_session: {
    label: "IN SESSION",
    containerClass:
      "bg-indigo-500/10 text-indigo-700 dark:text-indigo-400 border-indigo-500/20",
    dotClass: "bg-indigo-500",
    defaultTitle: "Document currently included in active reading session",
  },
  unverified: {
    label: "UNVERIFIED",
    containerClass:
      "bg-slate-500/10 text-slate-700 dark:text-slate-400 border-slate-500/20",
    dotClass: "bg-slate-400",
    defaultTitle: "Unverified access status",
  },
  paywalled: {
    label: "PAYWALLED",
    containerClass:
      "bg-amber-500/10 text-amber-700 dark:text-amber-400 border-amber-500/20",
    dotClass: "bg-amber-500",
    defaultTitle: "Publisher paywalled publication",
  },
  peer_reviewed: {
    label: "PEER REVIEWED",
    containerClass:
      "bg-purple-500/10 text-purple-700 dark:text-purple-400 border-purple-500/20",
    dotClass: "bg-purple-500",
    defaultTitle: "Peer-reviewed research publication",
  },
};

export interface AccessStatusBadgeProps
  extends React.HTMLAttributes<HTMLSpanElement> {
  status: AccessStatus;
  size?: "sm" | "md";
  "data-testid"?: string;
}

export function AccessStatusBadge({
  status,
  size = "md",
  className,
  title,
  "data-testid": dataTestId,
  ...props
}: AccessStatusBadgeProps) {
  const config = STATUS_CONFIGS[status] ?? STATUS_CONFIGS.unverified;
  const sizeClasses =
    size === "sm"
      ? "text-[10px] px-2 py-0.5 gap-1"
      : "text-[11px] px-2.5 py-0.5 gap-1.5";

  const resolvedTestId =
    dataTestId ??
    (status === "peer_reviewed" ? "peer-reviewed-badge" : `${status}-badge`);

  return (
    <span
      data-testid={resolvedTestId}
      title={title ?? config.defaultTitle}
      className={cn(
        "inline-flex items-center rounded-full font-medium border select-none transition-colors",
        sizeClasses,
        config.containerClass,
        className
      )}
      {...props}
    >
      <span className={cn("w-1.5 h-1.5 rounded-full shrink-0", config.dotClass)} />
      <span>{config.label}</span>
    </span>
  );
}
