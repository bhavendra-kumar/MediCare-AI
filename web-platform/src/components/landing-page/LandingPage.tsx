"use client";

import React from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  ArrowRight,
  Check,
  FileText,
  FolderLock,
  KeyRound,
  Lock,
  MessageSquare,
  ScanLine,
  Server,
  ShieldCheck,
  Sparkles,
  UploadCloud,
  X,
} from "lucide-react";
import { useAuth } from "@/context/AuthContext";
import { Button } from "@/components/ui/button";
import { GoogleAuthButton } from "@/components/auth/GoogleAuthButton";
import { ReportWorkflowShowcase } from "@/components/landing-page/ReportWorkflowShowcase";

interface GatedAction {
  href: string;
  title: string;
  subtitle: string;
}

const REPORT_ACTION: GatedAction = {
  href: "/reports",
  title: "Sign in to analyze your medical report",
  subtitle:
    "Your medical documents are private. Sign in to keep uploaded reports encrypted and accessible only under your account.",
};

const SKIN_ACTION: GatedAction = {
  href: "/skin-analysis",
  title: "Sign in to explore skin analysis",
  subtitle:
    "Sign in before uploading a skin photo so your images and assessment notes remain private to your account.",
};

const LANGUAGES = [
  { native: "English", english: "English", sample: "Clear report summary" },
  { native: "हिन्दी", english: "Hindi", sample: "सरल भाषा में रिपोर्ट" },
  { native: "తెలుగు", english: "Telugu", sample: "సులభమైన ఆరోగ్య వివరణ" },
  { native: "தமிழ்", english: "Tamil", sample: "எளிய மருத்துவ விளக்கம்" },
  { native: "മലയാളം", english: "Malayalam", sample: "ലളിതമായ ആരോഗ്യ വിവരണം" },
  { native: "ಕನ್ನಡ", english: "Kannada", sample: "ಸರಳ ಆರೋಗ್ಯ ವಿವರಣೆ" },
  { native: "বাংলা", english: "Bengali", sample: "সহজ ভাষায় রিপোর্ট ব্যাখ্যা" },
  { native: "मराठी", english: "Marathi", sample: "सोप्या भाषेत आरोग्य माहिती" },
] as const;

const FEATURES = [
  {
    title: "AI Medical Report Analysis",
    description:
      "Upload medical reports and receive simple explanations of test results, abnormal values, and relevant next steps.",
    icon: FileText,
    href: "/reports",
    ctaLabel: "Open Report Analysis",
    gateTitle: REPORT_ACTION.title,
    gateSubtitle: REPORT_ACTION.subtitle,
  },
  {
    title: "AI Skin Analysis",
    description:
      "Upload a skin image and receive understandable AI observations, possible explanations, and appropriate precautions.",
    icon: ScanLine,
    href: "/skin-analysis",
    ctaLabel: "Open Skin Analysis",
    gateTitle: SKIN_ACTION.title,
    gateSubtitle: SKIN_ACTION.subtitle,
  },
  {
    title: "Multilingual AI Assistant",
    description:
      "Ask healthcare-related questions and receive helpful explanations in your preferred language.",
    icon: MessageSquare,
    href: "/chat",
    ctaLabel: "Open AI Assistant",
    gateTitle: "Sign in to chat with MediCare AI",
    gateSubtitle:
      "Sign in to ask questions in your preferred language with context from your private reports.",
  },
  {
    title: "Personal Health Information",
    description:
      "Access your uploaded reports and previous analysis through your private account.",
    icon: FolderLock,
    href: "/dashboard",
    ctaLabel: "Open Health Workspace",
    gateTitle: "Sign in to access your health workspace",
    gateSubtitle:
      "Your uploaded reports, skin checks, and past summaries are organized privately inside your account.",
  },
] as const;

const STEPS = [
  {
    number: "01",
    title: "Upload",
    description: "Upload your medical report or skin image.",
    icon: UploadCloud,
  },
  {
    number: "02",
    title: "Understand",
    description:
      "AI analyzes the information and explains it in simple language.",
    icon: Sparkles,
  },
  {
    number: "03",
    title: "Take the Next Step",
    description:
      "Understand relevant precautions and when professional medical advice may be needed.",
    icon: ArrowRight,
  },
] as const;

const PRIVACY_PILLARS = [
  {
    title: "Authenticated User Accounts",
    description:
      "Access your workspace with email/password or Google Sign-In backed by server-verified credentials.",
    icon: KeyRound,
  },
  {
    title: "Private Report Access",
    description:
      "Uploaded lab reports, skin scans, and conversation history are scoped directly to your authenticated account.",
    icon: Lock,
  },
  {
    title: "Secure API Communication",
    description:
      "Every protected request is verified with signed JWT authentication tokens and server-side validation.",
    icon: Server,
  },
  {
    title: "Protected User Data",
    description:
      "Built-in safety triage cues and clear non-diagnostic boundaries keep informational guidance transparent.",
    icon: ShieldCheck,
  },
] as const;

export function LandingPage() {
  const { isAuthenticated } = useAuth();
  const router = useRouter();
  const [pendingAction, setPendingAction] = React.useState<GatedAction | null>(
    null
  );

  React.useEffect(() => {
    if (!pendingAction) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setPendingAction(null);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [pendingAction]);

  const handleProtectedAction = (action: GatedAction) => {
    if (isAuthenticated) {
      router.push(action.href);
      return;
    }
    setPendingAction(action);
  };

  return (
    <div className="w-full">
      {/* 1. Hero Section */}
        <section className="border-b border-[#cbd5e1] dark:border-slate-800/80 dashboard-canvas">
          <div className="mx-auto max-w-6xl px-4 sm:px-6 lg:px-8 pt-8 pb-12 sm:pt-10 sm:pb-14 lg:pt-12 lg:pb-16">
            <div className="grid grid-cols-1 lg:grid-cols-12 gap-12 lg:gap-14 items-center">
              {/* Left Column — Editorial Value Proposition */}
              <div className="lg:col-span-6 space-y-6">
                <div className="inline-flex items-center gap-2 text-xs font-semibold uppercase tracking-[0.14em] text-[#2563EB] dark:text-blue-400">
                  <span className="h-1.5 w-1.5 rounded-full bg-[#10B981]" />
                  MediCare AI · Patient Health Platform
                </div>

                <h1 className="font-display text-3xl sm:text-[2.75rem] lg:text-[3.1rem] font-bold tracking-tight text-[#0F172A] dark:text-slate-50 leading-[1.12]">
                  Healthcare you understand, in the language you speak.
                </h1>

                  <p className="text-base sm:text-[17px] text-[#334155] dark:text-slate-300 leading-relaxed max-w-xl">
                    Understand your medical reports, explore skin concerns, and get
                    personalized healthcare explanations with AI in a language that
                    feels natural to you.
                  </p>

                  <div className="flex flex-col sm:flex-row items-stretch sm:items-center gap-3 pt-1">
                    <Button
                      type="button"
                      size="lg"
                      variant="primary"
                      onClick={() => handleProtectedAction(REPORT_ACTION)}
                      className="rounded-xl justify-center px-6"
                    >
                      Analyze Medical Report
                      <ArrowRight className="h-4 w-4" />
                    </Button>

                    <Button
                      type="button"
                      size="lg"
                      variant="outline"
                      onClick={() => handleProtectedAction(SKIN_ACTION)}
                      className="rounded-xl justify-center px-6 bg-white border-[#cbd5e1] text-[#0F172A] hover:bg-slate-50 dark:bg-slate-900 dark:border-slate-700 dark:text-slate-100"
                    >
                      Explore Skin Analysis
                    </Button>
                  </div>

                    <div className="flex flex-wrap items-center gap-x-6 gap-y-2.5 pt-2 text-xs text-[#475569] dark:text-slate-400">
                      <span className="inline-flex items-center gap-1.5">
                        <Check className="h-3.5 w-3.5 text-[#10B981]" />
                        Private authenticated workspace
                      </span>
                      <span className="inline-flex items-center gap-1.5">
                        <Check className="h-3.5 w-3.5 text-[#10B981]" />
                        8 Indian &amp; English languages
                      </span>
                      <span className="inline-flex items-center gap-1.5">
                        <Check className="h-3.5 w-3.5 text-[#10B981]" />
                        Clear medical disclaimers
                      </span>
                    </div>
                  </div>

                  {/* Right Column — Continuous Auto-Animated Workflow Showcase */}
                  <div className="lg:col-span-6">
                    <ReportWorkflowShowcase />
                  </div>
              </div>
            </div>
        </section>

        {/* 2. Multilingual AI Highlight Section */}
          <section className="border-b border-[#cbd5e1] dark:border-slate-800/80 bg-white dark:bg-[#0f172a]">
            <div className="mx-auto max-w-6xl px-4 sm:px-6 lg:px-8 py-16 sm:py-20">
              <div className="grid grid-cols-1 lg:grid-cols-12 gap-10 lg:gap-12 items-start">
                <div className="lg:col-span-5 space-y-4">
                  <p className="text-xs font-semibold uppercase tracking-[0.14em] text-[#2563EB] dark:text-blue-400">
                    Multilingual Healthcare Access
                  </p>
                  <h2 className="font-display text-2xl sm:text-3xl font-bold tracking-tight text-[#0F172A] dark:text-slate-50 leading-snug">
                    Your health. Your language.
                  </h2>
                    <p className="text-sm sm:text-base text-[#334155] dark:text-slate-300 leading-relaxed">
                      Understand medical information in the language you are
                      comfortable with. Switch your preferred language once, and
                      receive report breakdowns, skin observations, and AI assistant
                      answers naturally.
                    </p>
                      <p className="text-xs text-[#475569] dark:text-slate-400 leading-relaxed pt-1">
                        Supports native scripts as well as everyday typed phrasing across
                        8 languages.
                      </p>
                    </div>

                    <div className="lg:col-span-7 grid grid-cols-2 sm:grid-cols-4 gap-3">
                      {LANGUAGES.map((lang) => (
                        <div
                          key={lang.english}
                          className="rounded-xl border border-[#cbd5e1] dark:border-slate-800 bg-[#f1f5f9] dark:bg-slate-900/70 p-4 flex flex-col justify-between gap-2.5 transition-colors hover:border-[#94a3b8] dark:hover:border-slate-700"
                        >
                          <div>
                            <p className="font-display text-base font-bold text-[#0F172A] dark:text-slate-100">
                              {lang.native}
                            </p>
                              <p className="text-xs font-medium text-[#475569] dark:text-slate-400 mt-0.5">
                                {lang.english}
                              </p>
                          </div>
                            <p className="text-[11px] text-[#334155] dark:text-slate-300 leading-snug border-t border-[#cbd5e1]/80 dark:border-slate-800 pt-2">
                              {lang.sample}
                            </p>
                        </div>
                      ))}
                    </div>
                </div>
              </div>
          </section>

          {/* 3. Features Section */}
          <section
            id="features"
            className="dashboard-canvas border-b border-[#cbd5e1] dark:border-slate-800/80"
          >
            <div className="mx-auto max-w-6xl px-4 sm:px-6 lg:px-8 py-16 sm:py-22">
              <div className="max-w-2xl mb-12 space-y-2.5">
                <p className="text-xs font-semibold uppercase tracking-[0.14em] text-[#2563EB] dark:text-blue-400">
                  Core Capabilities
                </p>
                <h2 className="font-display text-2xl sm:text-3xl font-bold tracking-tight text-[#0F172A] dark:text-slate-50">
                  Practical AI tools built around patient clarity
                </h2>
                <p className="text-sm sm:text-base text-[#334155] dark:text-slate-400 leading-relaxed">
                  Every feature works together inside one private account — helping you
                  decode lab panels, inspect skin concerns, and prepare informed
                  questions.
                </p>
              </div>

                        <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
                          {FEATURES.map((feature) => (
              <button
                key={feature.title}
                type="button"
                onClick={() =>
                  handleProtectedAction({
                    href: feature.href,
                    title: feature.gateTitle,
                    subtitle: feature.gateSubtitle,
                  })
                }
                className="dashboard-card group p-6 sm:p-7 text-left transition-all duration-150 hover:border-[#2563EB]/70 flex flex-col justify-between gap-6 cursor-pointer"
              >
                <div className="space-y-3.5">
                  <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-[#eef2ff] dark:bg-slate-800/80 text-[#2563EB] dark:text-blue-400 border border-[#c7d2fe] dark:border-slate-700/70">
                    <feature.icon className="h-5 w-5" />
                  </div>
                  <h3 className="font-display text-lg font-semibold text-[#0F172A] dark:text-slate-100">
                    {feature.title}
                  </h3>
                  <p className="text-sm leading-relaxed text-[#475569] dark:text-slate-400">
                    {feature.description}
                  </p>
                </div>

                        <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-[#2563EB] dark:text-blue-400">
                          {feature.ctaLabel}
                          <ArrowRight className="h-3.5 w-3.5 transition-transform group-hover:translate-x-0.5" />
                        </span>
                      </button>
            ))}
                    </div>
                  </div>
      </section>

              {/* 4. How It Works */}
                <section className="border-b border-[#cbd5e1] dark:border-slate-800/80 bg-white dark:bg-[#0f172a]">
                  <div className="mx-auto max-w-6xl px-4 sm:px-6 lg:px-8 py-16 sm:py-20">
                    <div className="max-w-xl mb-12 space-y-2">
                      <p className="text-xs font-semibold uppercase tracking-[0.14em] text-[#2563EB] dark:text-blue-400">
                        How It Works
                      </p>
                      <h2 className="font-display text-2xl sm:text-3xl font-bold tracking-tight text-[#0F172A] dark:text-slate-50">
                        Clear guidance in three straightforward steps
                      </h2>
                    </div>

                    <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
                      {STEPS.map((step) => (
                        <div
                          key={step.number}
                          className="rounded-2xl border border-[#cbd5e1] dark:border-slate-800 bg-[#f1f5f9] dark:bg-slate-900/70 p-6 space-y-4"
                        >
                          <div className="flex items-center justify-between">
                            <span className="font-mono text-xs font-semibold tracking-wider text-[#2563EB] dark:text-blue-400">
                              {step.number}
                            </span>
                              <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-white dark:bg-slate-800 border border-[#cbd5e1] dark:border-slate-700 text-[#0F172A] dark:text-slate-200">
                                <step.icon className="h-4 w-4" />
                              </div>
                            </div>
                            <div className="space-y-1.5">
                              <h3 className="font-display text-base font-semibold text-[#0F172A] dark:text-slate-100">
                                {step.title}
                              </h3>
                              <p className="text-sm text-[#475569] dark:text-slate-400 leading-relaxed">
                                {step.description}
                              </p>
                            </div>
                          </div>
            ))}
                        </div>
        </div>
                </section>

                {/* 5. Trust & Privacy Section */}
                    <section className="dashboard-canvas">
                      <div className="mx-auto max-w-6xl px-4 sm:px-6 lg:px-8 py-16 sm:py-20">
                        <div className="grid grid-cols-1 lg:grid-cols-12 gap-10 items-start">
                          <div className="lg:col-span-5 space-y-3">
                            <p className="text-xs font-semibold uppercase tracking-[0.14em] text-[#2563EB] dark:text-blue-400">
                              Trust &amp; Privacy
                            </p>
                            <h2 className="font-display text-2xl sm:text-3xl font-bold tracking-tight text-[#0F172A] dark:text-slate-50 leading-snug">
                              Built around private, account-scoped access
                            </h2>
                            <p className="text-sm sm:text-base text-[#334155] dark:text-slate-400 leading-relaxed">
                              Health documents are personal. MediCare AI requires sign-in before
                              uploading reports or skin images so your records stay isolated to
                              your account.
                            </p>
                          </div>

                                  <div className="lg:col-span-7 grid grid-cols-1 sm:grid-cols-2 gap-4">
                                    {PRIVACY_PILLARS.map((item) => (
                <div
                  key={item.title}
                  className="dashboard-card p-5 space-y-2.5"
                >
                  <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-[#eef2ff] dark:bg-slate-800 border border-[#c7d2fe] dark:border-slate-700 text-[#2563EB] dark:text-blue-400">
                    <item.icon className="h-4 w-4" />
                  </div>
                  <h3 className="font-display text-sm font-semibold text-[#0F172A] dark:text-slate-100">
                    {item.title}
                  </h3>
                  <p className="text-xs sm:text-[13px] text-[#475569] dark:text-slate-400 leading-relaxed">
                    {item.description}
                  </p>
                </div>
              ))}
                                </div>
                              </div>
        </div>
                        </section>

                        {/* 6. Final Call to Action */}
                            <section className="dashboard-canvas">
                              <div className="mx-auto max-w-6xl px-4 sm:px-6 lg:px-8 pb-16 sm:pb-20">
                                <div className="rounded-2xl bg-[#0F172A] text-white p-8 sm:p-12 border border-slate-800 flex flex-col md:flex-row md:items-center justify-between gap-6">
                                  <div className="max-w-xl space-y-2.5">
                                    <h2 className="font-display text-2xl sm:text-3xl font-bold tracking-tight">
                                      Understanding your health should never be complicated.
                                    </h2>
                                    <p className="text-sm sm:text-base text-slate-300 leading-relaxed">
                                      Start making sense of your health information with MediCare AI.
                                    </p>
                                  </div>

                                    <div className="shrink-0">
                                      <Button
                                        asChild
                                        size="lg"
                                        variant="primary"
                                        className="rounded-xl px-7"
                                      >
                                        <Link href={isAuthenticated ? "/dashboard" : "/register"}>
                                          {isAuthenticated ? "Open Dashboard" : "Get Started"}
                                          <ArrowRight className="h-4 w-4" />
                                        </Link>
                                      </Button>
                                    </div>
                                  </div>
                                </div>
                            </section>

                            {/* Auth Gate Modal for Unauthenticated Analysis Clicks */}
                            {pendingAction && (
                              <div
                                className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/55 backdrop-blur-xs p-4"
                                role="dialog"
                                aria-modal="true"
                                aria-labelledby="auth-gate-title"
                                aria-describedby="auth-gate-desc"
                                onClick={() => setPendingAction(null)}
                              >
                                <div
                                  className="w-full max-w-md rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-6 sm:p-7 shadow-2xl space-y-5"
                                  onClick={(e) => e.stopPropagation()}
                                >
                                  <div className="flex items-start justify-between gap-3">
                                    <div className="flex items-start gap-3">
                                      <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-slate-100 dark:bg-slate-800 text-[#2563EB] dark:text-blue-400">
                                        <Lock className="h-5 w-5" />
                                      </div>
                                      <div>
                                        <h3
                                          id="auth-gate-title"
                                          className="font-display text-lg font-bold text-[#0F172A] dark:text-slate-100"
                                        >
                                          {pendingAction.title}
                                        </h3>
                                        <p
                                          id="auth-gate-desc"
                                          className="mt-1 text-sm text-[#64748B] dark:text-slate-400 leading-relaxed"
                                        >
                                          {pendingAction.subtitle}
                                        </p>
                                      </div>
                                    </div>

                                    <button
                                      type="button"
                                      onClick={() => setPendingAction(null)}
                                      aria-label="Close sign-in prompt"
                                      className="rounded-lg p-1 text-slate-400 hover:text-slate-600 dark:hover:text-slate-200 cursor-pointer"
                                    >
                                      <X className="h-4 w-4" />
                                    </button>
                                  </div>

                                  <div className="rounded-xl bg-slate-50 dark:bg-slate-800/60 border border-slate-200/80 dark:border-slate-800 p-3.5 space-y-2 text-xs text-[#475569] dark:text-slate-300">
                                    <div className="flex items-center gap-2">
                                      <ShieldCheck className="h-4 w-4 text-[#10B981] shrink-0" />
                                      <span>
                                        Reports and skin images remain scoped to your authenticated
                                        account.
                                      </span>
                                    </div>
                                    <div className="flex items-center gap-2">
                                      <Check className="h-4 w-4 text-[#10B981] shrink-0" />
                                      <span>
                                        You&apos;ll continue directly to the tool right after signing
                                        in.
                                      </span>
                                    </div>
                                  </div>

                                  <div className="space-y-3">
                                    <GoogleAuthButton
                                      mode="login"
                                      redirectTo={pendingAction.href}
                                      onSuccess={() => setPendingAction(null)}
                                    />

                                    <div className="grid grid-cols-2 gap-2.5">
                                      <Button asChild variant="primary" className="w-full rounded-xl">
                                        <Link
                                          href={`/login?next=${encodeURIComponent(
                                            pendingAction.href
                                          )}`}
                                        >
                                          Sign in with Email
                                        </Link>
                                      </Button>
                                      <Button asChild variant="outline" className="w-full rounded-xl">
                                        <Link
                                          href={`/register?next=${encodeURIComponent(
                                            pendingAction.href
                                          )}`}
                                        >
                                          Create Account
                                        </Link>
                                      </Button>
                                    </div>
                                  </div>
                                </div>
                              </div>
                            )}
                          </div>
                          );
}
