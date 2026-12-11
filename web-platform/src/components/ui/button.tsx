"use client";

import * as React from "react";
import { Slot } from "@radix-ui/react-slot";
import { cn } from "@/lib/utils";

export interface ButtonProps
  extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  asChild?: boolean;
  variant?:
    | "default"
    | "primary"
    | "destructive"
    | "outline"
    | "secondary"
    | "ghost"
    | "link";
  size?: "default" | "sm" | "lg" | "icon";
}

const Button = React.forwardRef<HTMLButtonElement, ButtonProps>(
  (
    {
      className,
      variant = "default",
      size = "default",
      asChild = false,
      ...props
    },
    ref
  ) => {
    const Comp = asChild ? Slot : "button";

    const variants = {
      default: "ios-glass-base ios-glass-primary rounded-full font-semibold",
      primary: "ios-glass-base ios-glass-primary rounded-full font-semibold",
      destructive:
        "ios-glass-base bg-rose-600/90 hover:bg-rose-700 text-white border border-white/30 rounded-full shadow-[inset_0_1px_0.5px_rgba(255,255,255,0.45),0_8px_18px_-4px_rgba(225,29,72,0.32)]",
      outline: "ios-glass-base ios-glass-light rounded-full font-medium",
      secondary: "ios-glass-base ios-glass-light rounded-full font-medium",
      ghost:
        "rounded-full text-slate-600 hover:bg-slate-200/70 hover:text-[#111827] dark:text-slate-400 dark:hover:bg-slate-800/80 dark:hover:text-slate-100",
      link: "text-[#2563EB] underline-offset-4 hover:underline dark:text-blue-400",
    };

    const sizes = {
      default: "h-10 px-5 py-2 text-sm",
      sm: "h-8.5 px-3.5 text-xs",
      lg: "h-11 px-6 text-sm",
      icon: "h-9 w-9",
    };

    return (
      <Comp
        className={cn(
          "inline-flex items-center justify-center gap-2 whitespace-nowrap font-medium transition-all duration-150 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#2563EB]/30 focus-visible:ring-offset-1 disabled:pointer-events-none disabled:opacity-50 cursor-pointer",
          variants[variant],
          sizes[size],
          className
        )}
        ref={ref}
        {...props}
      />
    );
  }
);
Button.displayName = "Button";

export { Button };
