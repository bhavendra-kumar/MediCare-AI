"use client";

import React from "react";
import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import {
  CheckCircle2,
  FileText,
  Globe,
  Loader2,
  Lock,
  Sparkles,
  UploadCloud,
} from "lucide-react";

type StageId = "upload" | "analyze" | "explain" | "multilingual";

const STAGES: { id: StageId; label: string; durationMs: number }[] = [
  { id: "upload", label: "Upload", durationMs: 2800 },
  { id: "analyze", label: "Analyze", durationMs: 2800 },
  { id: "explain", label: "Explain", durationMs: 3600 },
  { id: "multilingual", label: "Languages", durationMs: 5600 },
];

const BIOMARKERS = [
  {
    name: "Hemoglobin",
    value: "10.8 g/dL",
    reference: "Ref: 13.5 – 17.5 g/dL",
    status: "Needs Attention",
    dotClass: "bg-rose-500",
    badgeClass:
      "text-rose-700 bg-rose-50 border-rose-200/80 dark:text-rose-300 dark:bg-rose-950/50 dark:border-rose-800/60",
  },
  {
    name: "WBC Count",
    value: "7.4 × 10³/µL",
    reference: "Ref: 4.0 – 11.0 × 10³/µL",
    status: "Looking Normal",
    dotClass: "bg-emerald-500",
    badgeClass:
      "text-emerald-700 bg-emerald-50 border-emerald-200/80 dark:text-emerald-300 dark:bg-emerald-950/50 dark:border-emerald-800/60",
  },
  {
    name: "Vitamin D",
    value: "21 ng/mL",
    reference: "Ref: 30 – 100 ng/mL",
    status: "Needs Review",
    dotClass: "bg-amber-500",
    badgeClass:
      "text-amber-800 bg-amber-50 border-amber-200/80 dark:text-amber-300 dark:bg-amber-950/50 dark:border-amber-800/60",
  },
] as const;

const MULTILINGUAL_SAMPLES = [
  {
    code: "hi",
    name: "हिन्दी · Hindi",
    explanation:
      "हीमोग्लोबिन (10.8 g/dL) सामान्य सीमा से कम है। इससे कभी-कभी थकान या कमजोरी महसूस हो सकती है।",
    solution:
      "आयरन व विटामिन जांच और संतुलित आहार के लिए अपने डॉक्टर से सलाह लें।",
  },
  {
    code: "te",
    name: "తెలుగు · Telugu",
    explanation:
      "హిమోగ్లోబిన్ (10.8 g/dL) సాధారణ పరిధి కంటే తక్కువగా ఉంది. దీనివల్ల అలసట లేదా నీరసం అనిపించవచ్చు.",
    solution:
      "తదుపరి పరీక్షలు మరియు సరైన ఆహార సూచనల కోసం డాక్టర్‌ను సంప్రదించండి.",
  },
  {
    code: "ta",
    name: "தமிழ் · Tamil",
    explanation:
      "ஹீமோகுளோபின் (10.8 g/dL) இயல்பான அளவை விட குறைவாக உள்ளது. இது சோர்வை ஏற்படுத்தலாம்.",
    solution:
      "இரும்புச்சத்து பரிசோதனை மற்றும் ஆலோசனைக்காக மருத்துவரை அணுகவும்.",
  },
  {
    code: "en",
    name: "English",
    explanation:
      "Your hemoglobin (10.8 g/dL) is below the reference range, which can sometimes be linked to tiredness or low energy.",
    solution:
      "Share this summary with a doctor to review iron or vitamin follow-up steps.",
  },
] as const;

export function ReportWorkflowShowcase() {
  const prefersReducedMotion = useReducedMotion();
  const [stageIndex, setStageIndex] = React.useState(0);
  const [langIndex, setLangIndex] = React.useState(0);

  const currentStage = STAGES[stageIndex];

  // Continuous stage loop
  React.useEffect(() => {
    if (prefersReducedMotion) return;
    const timer = window.setTimeout(() => {
      setStageIndex((prev) => (prev + 1) % STAGES.length);
    }, currentStage.durationMs);
    return () => window.clearTimeout(timer);
  }, [stageIndex, currentStage.durationMs, prefersReducedMotion]);

  // Sub-cycle through languages during the multilingual stage
  React.useEffect(() => {
    if (prefersReducedMotion || currentStage.id !== "multilingual") return;
    const interval = window.setInterval(() => {
      setLangIndex((prev) => (prev + 1) % MULTILINGUAL_SAMPLES.length);
    }, 1400);
    return () => window.clearInterval(interval);
  }, [currentStage.id, prefersReducedMotion]);

  const activeLang = MULTILINGUAL_SAMPLES[langIndex];

  return (
    <div className="dashboard-card overflow-hidden">
      {/* Top Bar + Step Indicator */}
      <div className="flex flex-wrap items-center justify-between gap-2.5 px-5 py-3.5 border-b border-[#cbd5e1]/80 dark:border-slate-800/80 bg-[#f1f5f9] dark:bg-slate-900/70">
        <div className="flex items-center gap-2.5">
          <div className="flex h-7 w-7 items-center justify-center rounded-lg bg-[#2563EB]/12 text-[#2563EB] dark:bg-blue-500/15 dark:text-blue-400">
            <FileText className="h-3.5 w-3.5" />
          </div>
          <div>
            <p className="text-xs font-semibold text-[#0F172A] dark:text-slate-100 leading-tight">
              MediCare AI Preview
            </p>
            <p className="text-[11px] text-[#475569] dark:text-slate-400 leading-tight">
              Automated workflow illustration
            </p>
          </div>
        </div>

        <div
          className="flex items-center gap-1 rounded-lg border border-[#cbd5e1] dark:border-slate-800 bg-white dark:bg-slate-900 p-1"
          aria-label="Workflow preview stages"
        >
          {STAGES.map((stage, idx) => {
            const active = idx === stageIndex;
            return (
              <button
                key={stage.id}
                type="button"
                onClick={() => {
                  setStageIndex(idx);
                  if (stage.id === "multilingual") {
                    setLangIndex(0);
                  }
                }}
                className={`rounded-md px-2 py-1 text-[11px] font-medium transition-colors cursor-pointer ${
                  active
                    ? "bg-[#2563EB] text-white"
                    : "text-[#475569] hover:text-[#0F172A] dark:text-slate-400 dark:hover:text-slate-200"
                }`}
              >
                {stage.label}
              </button>
            );
          })}
        </div>
      </div>

      {/* Animated Stage Body (Fixed Height to Prevent Layout Shift) */}
      <div className="p-5 min-h-80 flex flex-col justify-center">
        <AnimatePresence mode="wait">
          {currentStage.id === "upload" && (
            <motion.div
              key="upload"
              initial={prefersReducedMotion ? false : { opacity: 0, y: 8 }}
              animate={{ opacity: 1, y: 0 }}
              exit={prefersReducedMotion ? undefined : { opacity: 0, y: -8 }}
              transition={{ duration: 0.28, ease: "easeOut" }}
              className="space-y-4"
            >
              <div className="rounded-xl border border-dashed border-[#2563EB]/55 bg-[#f1f5f9] dark:bg-slate-900/60 p-5 text-center space-y-3">
                <div className="mx-auto flex h-11 w-11 items-center justify-center rounded-xl bg-[#2563EB]/12 text-[#2563EB] dark:bg-blue-500/15 dark:text-blue-400">
                  <UploadCloud className="h-5 w-5" />
                </div>
                <div>
                  <p className="text-sm font-semibold text-[#0F172A] dark:text-slate-100">
                    Uploading medical report
                  </p>
                  <p className="text-xs text-[#475569] dark:text-slate-400 mt-0.5">
                    PDF lab panels, diagnostic scans, or skin photos
                  </p>
                </div>
              </div>

              <motion.div
                initial={prefersReducedMotion ? false : { opacity: 0, y: 10 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ delay: 0.15, duration: 0.3 }}
                className="rounded-xl border border-[#cbd5e1] dark:border-slate-800 bg-[#f8fafc] dark:bg-slate-900/70 p-4 space-y-3"
              >
                <div className="flex items-center justify-between gap-3">
                  <div className="flex items-center gap-2.5 min-w-0">
                    <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-white dark:bg-slate-800 border border-[#cbd5e1] dark:border-slate-700 text-[#2563EB] dark:text-blue-400">
                      <FileText className="h-4 w-4" />
                    </div>
                    <div className="min-w-0">
                      <p className="text-xs font-semibold text-[#0F172A] dark:text-slate-100 truncate">
                        CBC_Blood_Report.pdf
                      </p>
                      <p className="text-[11px] text-[#475569] dark:text-slate-400">
                        1.4 MB · Private account upload
                      </p>
                    </div>
                  </div>
                  <span className="inline-flex items-center gap-1 text-[11px] font-semibold text-[#059669] dark:text-emerald-400">
                    <Lock className="h-3 w-3" />
                    Secured
                  </span>
                </div>

                <div className="h-1.5 w-full rounded-full bg-slate-200 dark:bg-slate-800 overflow-hidden">
                  <motion.div
                    initial={{ width: "12%" }}
                    animate={{ width: "100%" }}
                    transition={{
                      duration: prefersReducedMotion ? 0 : 2.1,
                      ease: "easeInOut",
                    }}
                    className="h-full rounded-full bg-[#2563EB]"
                  />
                </div>
              </motion.div>
            </motion.div>
          )}

          {currentStage.id === "analyze" && (
            <motion.div
              key="analyze"
              initial={prefersReducedMotion ? false : { opacity: 0, y: 8 }}
              animate={{ opacity: 1, y: 0 }}
              exit={prefersReducedMotion ? undefined : { opacity: 0, y: -8 }}
              transition={{ duration: 0.28, ease: "easeOut" }}
              className="space-y-4"
            >
              <div className="rounded-xl border border-[#cbd5e1] dark:border-slate-800 bg-[#f1f5f9] dark:bg-slate-900/60 p-4 space-y-3">
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2">
                    <Loader2 className="h-4 w-4 text-[#2563EB] animate-spin" />
                    <span className="text-xs font-semibold text-[#0F172A] dark:text-slate-100">
                      AI is analyzing your report...
                    </span>
                  </div>
                  <span className="text-[11px] font-mono text-[#475569] dark:text-slate-400">
                    OCR + Clinical AI
                  </span>
                </div>

                <div className="space-y-2 pt-1">
                  {[
                    "Reading lab test names, values & units",
                    "Comparing against reference ranges",
                    "Preparing plain-language explanation & next steps",
                  ].map((stepText, idx) => (
                    <motion.div
                      key={stepText}
                      initial={
                        prefersReducedMotion ? false : { opacity: 0, x: -6 }
                      }
                      animate={{ opacity: 1, x: 0 }}
                      transition={{ delay: idx * 0.35, duration: 0.25 }}
                      className="flex items-center gap-2 text-xs text-[#334155] dark:text-slate-300"
                    >
                      <CheckCircle2 className="h-3.5 w-3.5 text-[#10B981] shrink-0" />
                      <span>{stepText}</span>
                    </motion.div>
                  ))}
                </div>
              </div>

              <div className="grid grid-cols-3 gap-2.5">
                {BIOMARKERS.map((marker, idx) => (
                  <motion.div
                    key={marker.name}
                    initial={
                      prefersReducedMotion ? false : { opacity: 0, y: 6 }
                    }
                    animate={{ opacity: 1, y: 0 }}
                    transition={{ delay: 0.4 + idx * 0.2, duration: 0.25 }}
                    className="rounded-xl border border-[#cbd5e1] dark:border-slate-800 bg-[#f8fafc] dark:bg-slate-900/60 p-3 space-y-1"
                  >
                    <p className="text-[11px] text-[#475569] dark:text-slate-400 truncate">
                      {marker.name}
                    </p>
                    <p className="font-mono text-xs font-semibold text-[#0F172A] dark:text-slate-100">
                      {marker.value}
                    </p>
                    <span
                      className={`inline-block h-1.5 w-6 rounded-full ${marker.dotClass}`}
                    />
                  </motion.div>
                ))}
              </div>
            </motion.div>
          )}

          {currentStage.id === "explain" && (
            <motion.div
              key="explain"
              initial={prefersReducedMotion ? false : { opacity: 0, y: 8 }}
              animate={{ opacity: 1, y: 0 }}
              exit={prefersReducedMotion ? undefined : { opacity: 0, y: -8 }}
              transition={{ duration: 0.28, ease: "easeOut" }}
              className="space-y-2.5"
            >
              {BIOMARKERS.map((marker) => (
                <div
                  key={marker.name}
                  className="flex items-center justify-between gap-3 rounded-xl border border-[#cbd5e1] dark:border-slate-800 bg-[#f1f5f9] dark:bg-slate-900/50 px-3.5 py-2.5"
                >
                  <div className="min-w-0">
                    <div className="flex items-baseline gap-2 flex-wrap">
                      <span className="text-xs sm:text-sm font-semibold text-[#0F172A] dark:text-slate-100">
                        {marker.name}
                      </span>
                      <span className="font-mono text-xs font-medium text-[#1E293B] dark:text-slate-300">
                        {marker.value}
                      </span>
                    </div>
                    <p className="text-[11px] text-[#475569] dark:text-slate-400">
                      {marker.reference}
                    </p>
                  </div>

                  <span
                    className={`inline-flex items-center gap-1.5 rounded-md border px-2 py-0.5 text-[11px] font-semibold whitespace-nowrap ${marker.badgeClass}`}
                  >
                    <span
                      className={`h-1.5 w-1.5 rounded-full ${marker.dotClass}`}
                    />
                    {marker.status}
                  </span>
                </div>
              ))}

              <div className="rounded-xl border border-[#cbd5e1] dark:border-slate-800 bg-[#f8fafc] dark:bg-slate-900/70 p-3.5 space-y-1.5">
                <div className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-[#2563EB] dark:text-blue-400">
                  <Sparkles className="h-3.5 w-3.5" />
                  Explanation &amp; Next Step
                </div>
                <p className="text-xs text-[#334155] dark:text-slate-300 leading-relaxed">
                  &ldquo;Your hemoglobin level is below the provided reference
                  range. This can sometimes be associated with tiredness or
                  weakness.&rdquo;
                </p>
                <p className="text-[11px] font-medium text-[#0F172A] dark:text-slate-200 pt-0.5">
                  Next step: Share with a doctor to discuss iron or vitamin
                  follow-up testing.
                </p>
              </div>
            </motion.div>
          )}

          {currentStage.id === "multilingual" && (
            <motion.div
              key="multilingual"
              initial={prefersReducedMotion ? false : { opacity: 0, y: 8 }}
              animate={{ opacity: 1, y: 0 }}
              exit={prefersReducedMotion ? undefined : { opacity: 0, y: -8 }}
              transition={{ duration: 0.28, ease: "easeOut" }}
              className="space-y-4"
            >
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <Globe className="h-4 w-4 text-[#2563EB] dark:text-blue-400" />
                  <span className="text-xs font-semibold text-[#0F172A] dark:text-slate-100">
                    Multilingual Explanations &amp; Guidance
                  </span>
                </div>
                <span className="text-[11px] text-[#64748B] dark:text-slate-400">
                  8 languages supported
                </span>
              </div>

              <div className="flex flex-wrap gap-1.5">
                {MULTILINGUAL_SAMPLES.map((item, idx) => {
                  const selected = idx === langIndex;
                  return (
                    <button
                      key={item.code}
                      type="button"
                      onClick={() => setLangIndex(idx)}
                      className={`rounded-md border px-2.5 py-1 text-[11px] font-medium transition-colors cursor-pointer ${
                        selected
                          ? "border-[#2563EB] bg-[#EEF2FF] text-[#2563EB] dark:bg-blue-950/60 dark:text-blue-300 dark:border-blue-500/60"
                          : "border-[#cbd5e1] dark:border-slate-800 bg-[#f1f5f9] dark:bg-slate-900/50 text-[#475569] dark:text-slate-400"
                      }`}
                    >
                      {item.name}
                    </button>
                  );
                })}
              </div>

              <AnimatePresence mode="wait">
                <motion.div
                  key={activeLang.code}
                  initial={prefersReducedMotion ? false : { opacity: 0, y: 4 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={prefersReducedMotion ? undefined : { opacity: 0, y: -4 }}
                  transition={{ duration: 0.2 }}
                  className="rounded-xl border border-[#cbd5e1] dark:border-slate-800 bg-[#f1f5f9] dark:bg-slate-900/60 p-4 space-y-3 min-h-42 flex flex-col justify-between"
                >
                  <div className="space-y-1.5">
                    <p className="text-[11px] font-semibold uppercase tracking-wider text-[#2563EB] dark:text-blue-400">
                      AI Explanation ({activeLang.name})
                    </p>
                    <p className="text-xs sm:text-[13px] text-[#0F172A] dark:text-slate-100 leading-relaxed">
                      {activeLang.explanation}
                    </p>
                  </div>

                  <div className="rounded-lg bg-white dark:bg-slate-900 border border-[#cbd5e1] dark:border-slate-800 px-3 py-2.5">
                    <p className="text-[11px] font-semibold text-[#059669] dark:text-emerald-400">
                      Suggested Next Step
                    </p>
                    <p className="text-xs text-[#334155] dark:text-slate-300 mt-0.5 leading-relaxed">
                      {activeLang.solution}
                    </p>
                  </div>
                </motion.div>
              </AnimatePresence>
            </motion.div>
          )}
        </AnimatePresence>
      </div>

      {/* Bottom Disclaimer Bar */}
      <div className="px-5 py-3 border-t border-[#cbd5e1]/80 dark:border-slate-800/80 bg-[#f1f5f9] dark:bg-slate-900/50 flex items-center justify-between gap-2 text-[11px] text-[#475569] dark:text-slate-400">
        <span>
          Sample values for illustration only — not a medical diagnosis.
        </span>
        <span className="hidden sm:inline font-medium text-[#475569] dark:text-slate-300">
          Consult a doctor for medical advice
        </span>
      </div>
    </div>
  );
}
