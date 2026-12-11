import * as React from "react";
import { cn } from "@/lib/utils";

const TypographyH1 = React.forwardRef<
  HTMLHeadingElement,
  React.HTMLAttributes<HTMLHeadingElement>
>(({ className, children, ...props }, ref) => {
  return (
    <h1
      ref={ref}
      className={cn(
        "text-2xl sm:text-3xl font-semibold tracking-tight text-slate-900 dark:text-slate-50",
        className
      )}
      {...props}
    >
      {children}
    </h1>
  );
});
TypographyH1.displayName = "TypographyH1";

const TypographyH2 = React.forwardRef<
  HTMLHeadingElement,
  React.HTMLAttributes<HTMLHeadingElement>
>(({ className, children, ...props }, ref) => {
  return (
    <h2
      ref={ref}
      className={cn(
        "text-lg sm:text-xl font-semibold tracking-tight text-slate-900 dark:text-slate-50",
        className
      )}
      {...props}
    >
      {children}
    </h2>
  );
});
TypographyH2.displayName = "TypographyH2";

const TypographyH3 = React.forwardRef<
  HTMLHeadingElement,
  React.HTMLAttributes<HTMLHeadingElement>
>(({ className, children, ...props }, ref) => {
  return (
    <h3
      ref={ref}
      className={cn(
        "text-base font-semibold tracking-tight text-slate-900 dark:text-slate-50",
        className
      )}
      {...props}
    >
      {children}
    </h3>
  );
});
TypographyH3.displayName = "TypographyH3";

const TypographyH4 = React.forwardRef<
  HTMLHeadingElement,
  React.HTMLAttributes<HTMLHeadingElement>
>(({ className, children, ...props }, ref) => {
  return (
    <h4
      ref={ref}
      className={cn(
        "text-sm font-semibold tracking-tight text-slate-900 dark:text-slate-50",
        className
      )}
      {...props}
    >
      {children}
    </h4>
  );
});
TypographyH4.displayName = "TypographyH4";

const TypographyP = React.forwardRef<
  HTMLParagraphElement,
  React.HTMLAttributes<HTMLParagraphElement>
>(({ className, children, ...props }, ref) => {
  return (
    <p
      ref={ref}
      className={cn(
        "text-sm leading-relaxed text-slate-600 dark:text-slate-400",
        className
      )}
      {...props}
    >
      {children}
    </p>
  );
});
TypographyP.displayName = "TypographyP";

const TypographyBlockquote = React.forwardRef<
  HTMLQuoteElement,
  React.HTMLAttributes<HTMLQuoteElement>
>(({ className, children, ...props }, ref) => {
  return (
    <blockquote
      ref={ref}
      className={cn("mt-4 border-l-2 border-[#2563EB] pl-4 italic text-[#64748B] dark:text-slate-300", className)}
      {...props}
    >
      {children}
    </blockquote>
  );
});
TypographyBlockquote.displayName = "TypographyBlockquote";

const TypographyList = React.forwardRef<
  HTMLUListElement,
  React.HTMLAttributes<HTMLUListElement>
>(({ className, children, ...props }, ref) => {
  return (
    <ul ref={ref} className={cn("my-4 ml-5 list-disc space-y-1.5", className)} {...props}>
      {children}
    </ul>
  );
});
TypographyList.displayName = "TypographyList";

const TypographyInlineCode = React.forwardRef<
  HTMLElement,
  React.HTMLAttributes<HTMLElement>
>(({ className, children, ...props }, ref) => {
  return (
    <code
      ref={ref}
      className={cn(
        "relative rounded bg-slate-100 dark:bg-slate-800 px-1.5 py-0.5 font-mono text-xs font-medium text-slate-800 dark:text-slate-200",
        className
      )}
      {...props}
    >
      {children}
    </code>
  );
});
TypographyInlineCode.displayName = "TypographyInlineCode";

const TypographyLead = React.forwardRef<
  HTMLParagraphElement,
  React.HTMLAttributes<HTMLParagraphElement>
>(({ className, children, ...props }, ref) => {
  return (
    <p
      ref={ref}
      className={cn("text-base sm:text-lg text-slate-600 dark:text-slate-300 leading-relaxed", className)}
      {...props}
    >
      {children}
    </p>
  );
});
TypographyLead.displayName = "TypographyLead";

const TypographyLarge = React.forwardRef<
  HTMLDivElement,
  React.HTMLAttributes<HTMLDivElement>
>(({ className, children, ...props }, ref) => {
  return (
    <div ref={ref} className={cn("text-base font-semibold text-slate-900 dark:text-slate-50", className)} {...props}>
      {children}
    </div>
  );
});
TypographyLarge.displayName = "TypographyLarge";

const TypographySmall = React.forwardRef<
  HTMLElement,
  React.HTMLAttributes<HTMLElement>
>(({ className, children, ...props }, ref) => {
  return (
    <small ref={ref} className={cn("text-xs leading-snug font-medium", className)} {...props}>
      {children}
    </small>
  );
});
TypographySmall.displayName = "TypographySmall";

const TypographyMuted = React.forwardRef<
  HTMLParagraphElement,
  React.HTMLAttributes<HTMLParagraphElement>
>(({ className, children, ...props }, ref) => {
  return (
    <p ref={ref} className={cn("text-xs text-slate-500 dark:text-slate-400", className)} {...props}>
      {children}
    </p>
  );
});
TypographyMuted.displayName = "TypographyMuted";

export {
  TypographyH1,
  TypographyH2,
  TypographyH3,
  TypographyH4,
  TypographyP,
  TypographyBlockquote,
  TypographyList,
  TypographyInlineCode,
  TypographyLead,
  TypographyLarge,
  TypographySmall,
  TypographyMuted,
};
