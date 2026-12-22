import React, { useMemo } from "react";
import {
  Activity,
  AlertCircle,
  Brain,
  CheckCircle2,
  ListChecks,
  ShieldAlert,
  TrendingUp,
} from "lucide-react";
import {
  ClinicalCategory,
  ExtractedIndicator,
  parseReportAnalysis,
} from "@/lib/clinical";
import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";

function renderInlineBold(text: string) {
  const parts = text.split(/(\*\*[^*]+\*\*)/g);
  return parts.map((part, idx) => {
    const match = part.match(/^\*\*([^*]+)\*\*$/);
    if (match) {
      return (
        <strong
          key={idx}
          className="font-semibold text-slate-900 dark:text-slate-100"
        >
          {match[1]}
        </strong>
      );
    }
    return <React.Fragment key={idx}>{part}</React.Fragment>;
  });
}

function getCategoryStyle(category: ClinicalCategory) {
  switch (category) {
    case "summary":
      return {
        icon: Brain,
        badge: "teal" as const,
        border: "border-[#CBD5E1] dark:border-slate-800",
        bg: "bg-white dark:bg-slate-900",
        iconColor: "text-[#4F46E5] dark:text-indigo-400",
        dotColor: "bg-[#2563EB]",
      };
    case "abnormal":
      return {
        icon: AlertCircle,
        badge: "warning" as const,
        border: "border-amber-200/80 dark:border-amber-900/60",
        bg: "bg-amber-50/40 dark:bg-amber-950/20",
        iconColor: "text-amber-700 dark:text-amber-400",
        dotColor: "bg-amber-500",
      };
    case "normal":
      return {
        icon: CheckCircle2,
        badge: "success" as const,
        border: "border-emerald-200/80 dark:border-emerald-900/60",
        bg: "bg-emerald-50/40 dark:bg-emerald-950/20",
        iconColor: "text-emerald-700 dark:text-emerald-400",
        dotColor: "bg-emerald-500",
      };
    case "risks":
      return {
        icon: ShieldAlert,
        badge: "danger" as const,
        border: "border-rose-200/80 dark:border-rose-900/60",
        bg: "bg-rose-50/40 dark:bg-rose-950/20",
        iconColor: "text-rose-700 dark:text-rose-400",
        dotColor: "bg-rose-500",
      };
    case "recommendations":
      return {
        icon: TrendingUp,
        badge: "success" as const,
        border: "border-[#CBD5E1] dark:border-slate-800 border-t-4 border-t-[#10B981]",
        bg: "bg-white dark:bg-slate-900",
        iconColor: "text-[#10B981] dark:text-emerald-400",
        dotColor: "bg-[#10B981]",
      };
    case "metrics":
      return {
        icon: Activity,
        badge: "default" as const,
        border: "border-slate-200 dark:border-slate-800",
        bg: "bg-slate-50/70 dark:bg-slate-900/70",
        iconColor: "text-slate-700 dark:text-slate-300",
        dotColor: "bg-slate-500",
      };
    default:
      return {
        icon: ListChecks,
        badge: "default" as const,
        border: "border-slate-200 dark:border-slate-800",
        bg: "bg-white dark:bg-slate-900",
        iconColor: "text-slate-600 dark:text-slate-400",
        dotColor: "bg-slate-400",
      };
  }
}

export function IndicatorList({
  indicators,
}: {
  indicators: ExtractedIndicator[];
}) {
  if (indicators.length === 0) return null;

  return (
    <div className="space-y-2">
      <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
        Highlighted Clinical Indicators
      </h4>
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
        {indicators.map((item, idx) => (
          <div
            key={idx}
            className={cn(
              "rounded-lg border p-3 flex items-start justify-between gap-3",
              item.status === "abnormal"
                ? "border-amber-200/90 bg-amber-50/50 dark:border-amber-900/50 dark:bg-amber-950/20"
                : item.status === "normal"
                ? "border-emerald-200/90 bg-emerald-50/50 dark:border-emerald-900/50 dark:bg-emerald-950/20"
                : "border-slate-200 bg-slate-50/60 dark:border-slate-800 dark:bg-slate-900/60"
            )}
          >
            <div className="min-w-0">
              <p className="text-xs font-semibold text-slate-900 dark:text-slate-100 truncate">
                {item.label}
              </p>
              <p className="mt-0.5 text-xs text-slate-600 dark:text-slate-400 line-clamp-2">
                {item.detail}
              </p>
            </div>
            <Badge
              variant={
                item.status === "abnormal"
                  ? "warning"
                  : item.status === "normal"
                  ? "success"
                  : "default"
              }
              className="shrink-0"
            >
              {item.status === "abnormal"
                ? "Flagged"
                : item.status === "normal"
                ? "Normal"
                : "Note"}
            </Badge>
          </div>
        ))}
      </div>
    </div>
  );
}

export function AnalysisContent({ text }: { text: string }) {
  const groups = useMemo(() => parseReportAnalysis(text), [text]);

  if (groups.length === 0) {
    return (
      <div className="rounded-lg border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-900/50 p-4">
        <p className="text-sm leading-relaxed text-slate-700 dark:text-slate-300 whitespace-pre-wrap">
          {text || "No analysis details returned."}
        </p>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      {groups.map((group, gIdx) => {
        const style = getCategoryStyle(group.category);
        const Icon = style.icon;
        return (
          <div
            key={`${group.title}-${gIdx}`}
            className={cn("rounded-xl border p-4 space-y-3", style.border, style.bg)}
          >
            <div className="flex items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <Icon className={cn("h-4 w-4 shrink-0", style.iconColor)} />
                <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-800 dark:text-slate-200">
                  {group.title}
                </h4>
              </div>
              {group.category === "abnormal" && (
                <Badge variant="warning">Needs Attention</Badge>
              )}
              {group.category === "normal" && (
                <Badge variant="success">Within Range</Badge>
              )}
            </div>

            <div className="space-y-2.5">
              {group.blocks.map((block, bIdx) => {
                if (block.type === "paragraph") {
                  return (
                    <p
                      key={bIdx}
                      className="text-sm leading-relaxed text-slate-700 dark:text-slate-300"
                    >
                      {renderInlineBold(block.text || "")}
                    </p>
                  );
                }
                if (block.type === "bullets" && block.items) {
                  return (
                    <ul key={bIdx} className="space-y-1.5">
                      {block.items.map((item, iIdx) => (
                        <li
                          key={iIdx}
                          className="flex items-start gap-2.5 text-sm leading-relaxed text-slate-700 dark:text-slate-300"
                        >
                          <span
                            className={cn(
                              "mt-2 h-1.5 w-1.5 rounded-full shrink-0",
                              style.dotColor
                            )}
                          />
                          <span>{renderInlineBold(item)}</span>
                        </li>
                      ))}
                    </ul>
                  );
                }
                if (block.type === "numbered" && block.items) {
                  return (
                    <ol key={bIdx} className="space-y-2">
                      {block.items.map((item, iIdx) => (
                        <li
                          key={iIdx}
                          className="flex items-start gap-2.5 text-sm leading-relaxed text-slate-700 dark:text-slate-300"
                        >
                          <span className="mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 text-[11px] font-semibold text-slate-700 dark:text-slate-200 tabular-nums">
                            {iIdx + 1}
                          </span>
                          <span>{renderInlineBold(item)}</span>
                        </li>
                      ))}
                    </ol>
                  );
                }
                return null;
              })}
            </div>
          </div>
        );
      })}
    </div>
  );
}
