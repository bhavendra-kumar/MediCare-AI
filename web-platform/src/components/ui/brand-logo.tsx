import React from "react";
import { cn } from "@/lib/utils";

export function BrandLogo({
  className,
  showText = true,
  inverted = false,
  size = "default",
}: {
  className?: string;
  showText?: boolean;
  inverted?: boolean;
  size?: "sm" | "default" | "lg";
}) {
  const boxSize =
    size === "sm"
      ? "h-7 w-7 rounded-lg"
      : size === "lg"
      ? "h-10 w-10 rounded-xl"
      : "h-9 w-9 rounded-xl";

  const iconSize =
    size === "sm" ? "h-4 w-4" : size === "lg" ? "h-5 w-5" : "h-4.5 w-4.5";

  const textSize =
    size === "sm" ? "text-sm" : size === "lg" ? "text-xl" : "text-[17px]";

  return (
    <div className={cn("inline-flex items-center gap-2.5", className)}>
      <span
        className={cn(
          "relative inline-flex items-center justify-center shrink-0 bg-linear-to-br from-[#2563EB] to-[#10B981] text-white shadow-xs",
          boxSize
        )}
      >
        <svg
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth="2.2"
          strokeLinecap="round"
          strokeLinejoin="round"
          className={iconSize}
          aria-hidden="true"
        >
          <path d="M12 5v14M5 12h14" />
          <path d="M3 12h4l2-4 4 8 2-4h6" strokeOpacity="0.45" strokeWidth="1.5" />
        </svg>
      </span>
      {showText && (
        <span
          className={cn(
            "font-display font-bold tracking-tight leading-none",
            textSize,
            inverted ? "text-white" : "text-[#111827] dark:text-slate-50"
          )}
        >
          MediCare{" "}
          <span
            className={cn(
              "font-bold",
              inverted ? "text-[#60A5FA]" : "text-[#2563EB] dark:text-blue-400"
            )}
          >
            AI
          </span>
        </span>
      )}
    </div>
  );
}
