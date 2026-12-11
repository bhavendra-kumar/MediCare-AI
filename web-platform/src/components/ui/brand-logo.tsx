import React from "react";
import Image from "next/image";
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
      ? "h-7 w-7 rounded-lg p-0.5"
      : size === "lg"
      ? "h-11 w-11 rounded-xl p-1"
      : "h-9 w-9 rounded-xl p-0.5";

  const textSize =
    size === "sm" ? "text-[15px]" : size === "lg" ? "text-[22px]" : "text-[18px]";

  const aiPillSize =
    size === "sm"
      ? "text-[9px] px-1.5 py-0.5"
      : size === "lg"
      ? "text-[12px] px-2 py-0.5"
      : "text-[10px] px-1.5 py-0.5";

  return (
    <div className={cn("inline-flex items-center gap-2.5", className)}>
      <span
        className={cn(
          "relative inline-flex items-center justify-center shrink-0 overflow-hidden",
          inverted
            ? "bg-white/95 border border-white/25 shadow-[inset_0_1px_0_rgba(255,255,255,1),0_2px_8px_rgba(0,0,0,0.22)]"
            : "bg-white border border-slate-200/80 shadow-2xs",
          boxSize
        )}
      >
        <Image
          src="/logo.png"
          alt="MediCare AI logo"
          width={44}
          height={44}
          unoptimized
          className="h-full w-full object-contain"
          priority
        />
      </span>
      {showText && (
        <span
          className={cn(
            "inline-flex items-center gap-1.5 font-display font-extrabold tracking-tight leading-none",
            textSize,
            inverted
              ? "text-white drop-shadow-[0_1px_10px_rgba(96,165,250,0.3)]"
              : "text-[#0F172A] dark:text-slate-50"
          )}
        >
          <span>MediCare</span>
          <span
            className={cn(
              "inline-flex items-center justify-center rounded-md font-extrabold uppercase tracking-wider leading-none",
              aiPillSize,
              inverted
                ? "bg-[#2563EB] text-white border border-[#60A5FA]/50 shadow-[0_0_12px_rgba(37,99,235,0.55)]"
                : "bg-[#2563EB] text-white shadow-[0_2px_8px_rgba(37,99,235,0.3)]"
            )}
          >
            AI
          </span>
        </span>
      )}
    </div>
  );
}
