"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  Activity,
  ArrowRight,
  Calendar,
  CheckCircle2,
  Clock,
  FileText,
  LineChart,
  Plus,
  ScanLine,
  Send,
  ShieldCheck,
  Sparkles,
  Trash2,
  Upload,
  Video,
} from "lucide-react";
import { toast } from "sonner";
import api from "@/services/api";
import { useAuth } from "@/context/AuthContext";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import {
  extractIndicatorsFromAnalysis,
  formatClinicalDate,
  getTimeGreeting,
  stripMarkdownPreview,
} from "@/lib/clinical";

interface Appointment {
  _id?: string;
  doctor: string;
  date: string;
  time: string;
}

interface Report {
  filename: string;
  file_url: string;
  analysis: string;
  created_at: string;
}

interface TimelineEvent {
  type: "report" | "skin" | "appointment" | string;
  title: string;
  date: string;
}

interface DashboardSummary {
  health_score: number;
  reports_count: number;
  appointments_count: number;
  skin_analysis_count: number;
  timeline: TimelineEvent[];
}

interface HealthInsightsSummary {
  score: number;
  status: string;
  recommendations: string[];
}

function SemiCircularGauge({
  score,
  statusLabel,
}: {
  score: number | null;
  statusLabel: string;
}) {
  const pct = score !== null ? Math.min(100, Math.max(0, score)) : 0;
  const radius = 58;
  const arcLength = Math.PI * radius;
  const dashOffset = arcLength - (pct / 100) * arcLength;

  return (
    <div className="flex flex-col items-center">
      <div className="relative w-44 h-24 flex items-end justify-center">
        <svg
          viewBox="0 0 150 86"
          className="w-full h-full overflow-visible"
          aria-hidden="true"
        >
          {/* Outer Track */}
          <path
            d="M 17 75 A 58 58 0 0 1 133 75"
            fill="none"
            stroke="#E6E8EC"
            strokeWidth="10"
            strokeLinecap="round"
            className="dark:stroke-slate-800"
          />
          {/* Inner Subtle Lavender-Blue Accent Arc */}
          <path
            d="M 29 75 A 46 46 0 0 1 121 75"
            fill="none"
            stroke="#C7D2FE"
            strokeWidth="6"
            strokeLinecap="round"
            className="dark:stroke-indigo-900/60"
          />
          {/* Active Emerald Progress Arc */}
          <path
            d="M 17 75 A 58 58 0 0 1 133 75"
            fill="none"
            stroke="#10B981"
            strokeWidth="10"
            strokeLinecap="round"
            strokeDasharray={arcLength}
            strokeDashoffset={score !== null ? dashOffset : arcLength}
            className="transition-all duration-700 ease-out"
          />
        </svg>

        <div className="absolute bottom-1 flex flex-col items-center text-center">
          <span className="font-display text-[32px] leading-none font-bold text-[#111827] dark:text-white tabular-nums">
            {score !== null ? score : "—"}
          </span>
          <span className="mt-1 text-[11px] font-medium text-[#10B981] dark:text-emerald-400">
            {statusLabel}
          </span>
        </div>
      </div>

      {/* Mini Sparkline Trend */}
      <svg
        viewBox="0 0 180 28"
        className="w-full h-7 mt-2"
        preserveAspectRatio="none"
        aria-hidden="true"
      >
        <defs>
          <linearGradient id="sparkFill" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#10B981" stopOpacity="0.2" />
            <stop offset="100%" stopColor="#10B981" stopOpacity="0" />
          </linearGradient>
        </defs>
        <path
          d="M 0 24 Q 25 22 45 18 T 90 14 T 135 8 T 180 6 L 180 28 L 0 28 Z"
          fill="url(#sparkFill)"
        />
        <path
          d="M 0 24 Q 25 22 45 18 T 90 14 T 135 8 T 180 6"
          fill="none"
          stroke="#10B981"
          strokeWidth="2"
          strokeLinecap="round"
        />
      </svg>
    </div>
  );
}

export function Dashboard() {
  const router = useRouter();
  const { user } = useAuth();

  const [summary, setSummary] = useState<DashboardSummary | null>(null);
  const [insights, setInsights] = useState<HealthInsightsSummary | null>(null);
  const [reports, setReports] = useState<Report[]>([]);
  const [appointments, setAppointments] = useState<Appointment[]>([]);
  const [skinCount, setSkinCount] = useState<number>(0);
  const [isLoading, setIsLoading] = useState(true);
  const [deletingAptId, setDeletingAptId] = useState<string | null>(null);
  const [copilotInput, setCopilotInput] = useState("");

  useEffect(() => {
    let active = true;

    const loadDashboard = async () => {
      const [scoreRes, reportsRes, aptRes, insightsRes, skinRes] =
        await Promise.allSettled([
          api.get("/dashboard/health-score"),
          api.get("/reports/history?page=1&limit=4"),
          api.get("/appointments/"),
          api.get("/health-insights/"),
          api.get("/skin/history"),
        ]);

      if (!active) return;

      if (scoreRes.status === "fulfilled" && scoreRes.value.data?.success) {
        setSummary(scoreRes.value.data.data);
      }
      if (reportsRes.status === "fulfilled" && reportsRes.value.data?.success) {
        setReports(reportsRes.value.data.data ?? []);
      }
      if (aptRes.status === "fulfilled" && aptRes.value.data?.success) {
        setAppointments(aptRes.value.data.data ?? []);
      }
      if (
        insightsRes.status === "fulfilled" &&
        insightsRes.value.data?.success
      ) {
        setInsights(insightsRes.value.data.data);
      }
      if (skinRes.status === "fulfilled" && skinRes.value.data?.success) {
        setSkinCount((skinRes.value.data.data ?? []).length);
      }

      setIsLoading(false);
    };

    loadDashboard();
    return () => {
      active = false;
    };
  }, []);

  const handleDeleteAppointment = async (appointmentId: string) => {
    setDeletingAptId(appointmentId);
    try {
      const res = await api.delete(`/appointments/${appointmentId}`);
      if (res.data?.success) {
        toast.success("Appointment cancelled");
        setAppointments((prev) =>
          prev.filter((a) => a._id !== appointmentId)
        );
        setSummary((prev) =>
          prev
            ? {
                ...prev,
                appointments_count: Math.max(0, prev.appointments_count - 1),
              }
            : prev
        );
      } else {
        toast.error(res.data?.message || "Failed to cancel appointment");
      }
    } catch {
      toast.error("Failed to cancel appointment");
    } finally {
      setDeletingAptId(null);
    }
  };

  const handleCopilotSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const q = copilotInput.trim();
    if (!q) {
      router.push("/chat");
      return;
    }
    router.push(`/chat?q=${encodeURIComponent(q)}`);
  };

  const rawFirst = user?.name?.trim().split(" ")[0] || "there";
  const firstName =
    rawFirst === "there"
      ? "there"
      : rawFirst.charAt(0).toUpperCase() + rawFirst.slice(1);

  const todayLabel = new Date().toLocaleDateString("en-US", {
    weekday: "long",
    month: "long",
    day: "numeric",
  });

  const healthScore = summary?.health_score ?? insights?.score ?? null;
  const totalReports = summary?.reports_count ?? reports.length;
  const totalAppointments = summary?.appointments_count ?? appointments.length;
  const totalSkinChecks = summary?.skin_analysis_count ?? skinCount;

  const gaugeStatusLabel =
    healthScore === null
      ? "Calculating"
      : healthScore >= 85
      ? "Optimal Baseline"
      : healthScore >= 70
      ? "Good"
      : "Needs Review";

  const recommendations = insights?.recommendations ?? [];

  return (
    <div className="space-y-6 pb-8">
      {/* Welcome & Action Row */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <h1 className="font-display text-[28px] sm:text-3xl font-bold tracking-tight text-[#111827] dark:text-slate-50 leading-tight">
            {getTimeGreeting()}, {firstName}
          </h1>
          <p className="mt-1 text-[13px] sm:text-sm text-[#64748B] dark:text-slate-400">
            {todayLabel} • Personal Health Workspace
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-3 shrink-0">
          <Button
            asChild
            className="rounded-xl bg-[#2563EB] hover:bg-[#1D4ED8] text-white font-semibold px-4 h-10 shadow-xs"
          >
            <Link href="/reports">
              <Plus className="h-4 w-4" />
              Upload Lab Report
            </Link>
          </Button>
          <Button
            asChild
            variant="outline"
            className="rounded-xl bg-white border-[#E6E8EC] text-[#111827] hover:bg-slate-50 font-semibold px-4 h-10 dark:bg-slate-900 dark:border-slate-800 dark:text-slate-100"
          >
            <Link href="/chat">Ask AI Assistant</Link>
          </Button>
        </div>
      </div>

      {/* Row 1 — 4-Column Bento Grid */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-5">
        {/* 1. Health Readiness Score */}
        <Link
          href="/health-insights"
          className="group rounded-2xl bg-white dark:bg-slate-900 border border-[#E6E8EC] dark:border-slate-800 p-5 shadow-[0_1px_3px_rgba(15,23,42,0.04)] hover:border-[#2563EB]/40 transition-all flex flex-col justify-between"
        >
          <div className="flex items-center justify-between mb-2">
            <h3 className="font-display text-[15px] font-semibold text-[#111827] dark:text-slate-100">
              Health Readiness Score
            </h3>
          </div>
          {isLoading ? (
            <Skeleton className="h-28 w-full my-2" />
          ) : (
            <SemiCircularGauge
              score={healthScore}
              statusLabel={gaugeStatusLabel}
            />
          )}
        </Link>

        {/* 2. Medical Reports */}
        <Link
          href="/reports"
          className="group rounded-2xl bg-white dark:bg-slate-900 border border-[#E6E8EC] dark:border-slate-800 p-5 shadow-[0_1px_3px_rgba(15,23,42,0.04)] hover:border-[#2563EB]/40 transition-all flex flex-col justify-between gap-4"
        >
          <div className="flex h-10 w-10 items-center justify-center rounded-full bg-[#EEF2FF] text-[#4F46E5] dark:bg-indigo-950/60 dark:text-indigo-300">
            <FileText className="h-4.5 w-4.5" />
          </div>

          <div>
            <h3 className="font-display text-[15px] font-semibold text-[#111827] dark:text-slate-100">
              Medical Reports
            </h3>
            {isLoading ? (
              <Skeleton className="h-9 w-16 mt-1.5" />
            ) : (
              <p className="mt-1 font-display text-[32px] leading-tight font-bold text-[#111827] dark:text-white tabular-nums">
                ({totalReports})
              </p>
            )}
            <p className="mt-1.5 text-[13px] text-[#64748B] dark:text-slate-400 leading-snug">
              {reports[0]
                ? `Latest report: ${formatClinicalDate(reports[0].created_at)}`
                : "Upload PDF or lab scan to track biomarkers."}
            </p>
          </div>
        </Link>

        {/* 3. Scheduled Visits */}
        <Link
          href="/appointments"
          className="group rounded-2xl bg-white dark:bg-slate-900 border border-[#E6E8EC] dark:border-slate-800 p-5 shadow-[0_1px_3px_rgba(15,23,42,0.04)] hover:border-[#2563EB]/40 transition-all flex flex-col justify-between gap-4"
        >
          <div className="flex h-10 w-10 items-center justify-center rounded-full bg-[#EEF2FF] text-[#4F46E5] dark:bg-indigo-950/60 dark:text-indigo-300">
            <Calendar className="h-4.5 w-4.5" />
          </div>

          <div>
            <h3 className="font-display text-[15px] font-semibold text-[#111827] dark:text-slate-100">
              Scheduled Visits
            </h3>
            {isLoading ? (
              <Skeleton className="h-9 w-16 mt-1.5" />
            ) : (
              <p className="mt-1 font-display text-[32px] leading-tight font-bold text-[#111827] dark:text-white tabular-nums">
                ({totalAppointments})
              </p>
            )}
            <p className="mt-1.5 text-[13px] text-[#64748B] dark:text-slate-400 leading-snug truncate">
              {appointments[0]
                ? `Next: ${appointments[0].doctor}`
                : "No upcoming clinical consultations."}
            </p>
          </div>
        </Link>

        {/* 4. Skin Assessments */}
        <Link
          href="/skin-analysis"
          className="group rounded-2xl bg-white dark:bg-slate-900 border border-[#E6E8EC] dark:border-slate-800 p-5 shadow-[0_1px_3px_rgba(15,23,42,0.04)] hover:border-[#2563EB]/40 transition-all flex flex-col justify-between gap-4"
        >
          <div className="flex h-10 w-10 items-center justify-center rounded-full bg-[#EEF2FF] text-[#4F46E5] dark:bg-indigo-950/60 dark:text-indigo-300">
            <ScanLine className="h-4.5 w-4.5" />
          </div>

          <div>
            <h3 className="font-display text-[15px] font-semibold text-[#111827] dark:text-slate-100">
              Skin Assessments
            </h3>
            {isLoading ? (
              <Skeleton className="h-9 w-16 mt-1.5" />
            ) : (
              <p className="mt-1 font-display text-[32px] leading-tight font-bold text-[#111827] dark:text-white tabular-nums">
                ({totalSkinChecks})
              </p>
            )}
            <p className="mt-1.5 text-[13px] text-[#64748B] dark:text-slate-400 leading-snug">
              {totalSkinChecks > 0
                ? "Preliminary visual screening history saved."
                : "Run a preliminary AI photo screening."}
            </p>
          </div>
        </Link>
      </div>

      {/* Row 2 — 2-Column Asymmetric Bento Grid */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        {/* MediCare AI Clinical Copilot (lg:col-span-7) */}
        <div
          className="lg:col-span-7 rounded-2xl border border-[#DBEAFE] dark:border-blue-900/50 p-6 shadow-[0_1px_3px_rgba(15,23,42,0.04)] flex flex-col justify-between gap-5"
          style={{
            background:
              "radial-gradient(120% 110% at 85% 20%, #F5F3FF 0%, #EFF6FF 48%, #FFFFFF 100%)",
          }}
        >
          <div className="space-y-1.5">
            <div className="flex items-center gap-2">
              <Sparkles className="h-4 w-4 text-[#2563EB]" />
              <h3 className="font-display text-[16px] font-semibold text-[#111827]">
                MediCare AI Clinical Copilot
              </h3>
            </div>
            <p className="text-[13px] sm:text-sm text-[#64748B] leading-relaxed max-w-xl">
              Guided symptom triage, lab report explanations, and multilingual
              support in English, Hindi, Telugu, or Tamil.
            </p>
          </div>

          <div className="space-y-3">
            <form
              onSubmit={handleCopilotSubmit}
              className="flex items-center gap-2 rounded-xl border border-[#E6E8EC] bg-white px-3.5 py-2 shadow-2xs focus-within:border-[#2563EB] focus-within:ring-2 focus-within:ring-[#2563EB]/15 transition-all"
            >
              <input
                type="text"
                value={copilotInput}
                onChange={(e) => setCopilotInput(e.target.value)}
                placeholder="Ask about symptoms, lab findings, or speak in English, Hindi, Telugu, or Tamil..."
                aria-label="Ask MediCare AI Clinical Copilot"
                className="flex-1 min-w-0 bg-transparent text-sm text-[#111827] placeholder:text-[#64748B] focus:outline-none"
              />
              <button
                type="submit"
                aria-label="Send to AI Assistant"
                className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-[#2563EB] text-white hover:bg-[#1D4ED8] transition-colors cursor-pointer"
              >
                <Send className="h-3.5 w-3.5" />
              </button>
            </form>

            <div className="flex flex-wrap items-center gap-2">
              <button
                type="button"
                onClick={() => router.push("/reports")}
                className="rounded-full border border-[#E6E8EC] bg-white/95 px-3.5 py-1.5 text-xs font-medium text-[#111827] hover:border-[#2563EB]/50 hover:bg-[#EFF6FF] transition-colors cursor-pointer"
              >
                Analyze recent lab report
              </button>
              <button
                type="button"
                onClick={() => router.push("/skin-analysis")}
                className="rounded-full border border-[#E6E8EC] bg-white/95 px-3.5 py-1.5 text-xs font-medium text-[#111827] hover:border-[#2563EB]/50 hover:bg-[#EFF6FF] transition-colors cursor-pointer"
              >
                Check skin symptom
              </button>
              <button
                type="button"
                onClick={() => router.push("/chat")}
                className="rounded-full border border-[#E6E8EC] bg-white/95 px-3.5 py-1.5 text-xs font-medium text-[#111827] hover:border-[#2563EB]/50 hover:bg-[#EFF6FF] transition-colors cursor-pointer"
              >
                Start triage chat
              </button>
            </div>
          </div>
        </div>

        {/* Quick Care Actions (lg:col-span-5) */}
        <div className="lg:col-span-5 rounded-2xl bg-white dark:bg-slate-900 border border-[#E6E8EC] dark:border-slate-800 p-6 shadow-[0_1px_3px_rgba(15,23,42,0.04)] flex flex-col justify-between gap-4">
          <h3 className="font-display text-[15px] font-semibold text-[#111827] dark:text-slate-100">
            Quick Care Actions
          </h3>

          <div className="space-y-2.5">
            {[
              {
                label: "Upload Lab PDF",
                href: "/reports",
                icon: FileText,
              },
              {
                label: "AI Skin Scan",
                href: "/skin-analysis",
                icon: ScanLine,
              },
              {
                label: "Book Consultation",
                href: "/appointments",
                icon: Calendar,
              },
            ].map((action) => (
              <Link
                key={action.href}
                href={action.href}
                className="group flex items-center justify-between rounded-xl border border-[#E6E8EC] dark:border-slate-800 bg-white dark:bg-slate-950/40 px-4 py-3 hover:border-[#2563EB]/40 hover:bg-[#F6F7F9] dark:hover:bg-slate-800/70 transition-all"
              >
                <div className="flex items-center gap-3 min-w-0">
                  <action.icon className="h-4.5 w-4.5 text-[#111827] dark:text-slate-300 shrink-0" />
                  <span className="text-sm font-medium text-[#111827] dark:text-slate-100 truncate">
                    {action.label}
                  </span>
                </div>
                <span className="text-xs font-semibold text-[#111827] dark:text-slate-300 group-hover:text-[#2563EB] inline-flex items-center gap-1 shrink-0 transition-colors">
                  Start <ArrowRight className="h-3.5 w-3.5" />
                </span>
              </Link>
            ))}
          </div>
        </div>
      </div>

      {/* Row 3 — Clinical Records, Consultations & Preventive Insights */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        {/* Left 7 cols: Recent Medical Reports + Upcoming Appointments */}
        <div className="lg:col-span-7 space-y-5">
          {/* Recent Medical Reports */}
          <div className="rounded-2xl bg-white dark:bg-slate-900 border border-[#E6E8EC] dark:border-slate-800 p-6 shadow-[0_1px_3px_rgba(15,23,42,0.04)] space-y-4">
            <div className="flex items-center justify-between gap-3">
              <div>
                <h3 className="font-display text-[15px] font-semibold text-[#111827] dark:text-slate-100">
                  Recent Medical Reports
                </h3>
                <p className="text-xs text-[#64748B] dark:text-slate-400 mt-0.5">
                  Analyzed lab results and AI-extracted markers
                </p>
              </div>
              <Button variant="outline" size="sm" asChild className="rounded-lg border-[#E6E8EC]">
                <Link href="/reports">
                  View all <ArrowRight className="h-3.5 w-3.5" />
                </Link>
              </Button>
            </div>

            {isLoading ? (
              <div className="space-y-3">
                <Skeleton className="h-16 w-full" />
                <Skeleton className="h-16 w-full" />
              </div>
            ) : reports.length === 0 ? (
              <div className="rounded-xl border border-dashed border-[#E6E8EC] dark:border-slate-800 bg-[#F6F7F9] dark:bg-slate-950/40 p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
                <div className="flex items-start gap-3">
                  <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-[#EEF2FF] text-[#4F46E5]">
                    <FileText className="h-4 w-4" />
                  </div>
                  <div>
                    <p className="text-sm font-semibold text-[#111827] dark:text-slate-100">
                      No medical reports uploaded yet
                    </p>
                    <p className="mt-0.5 text-xs text-[#64748B] dark:text-slate-400">
                      Upload a PDF or image lab panel to highlight normal and
                      flagged values.
                    </p>
                  </div>
                </div>
                <Button
                  size="sm"
                  asChild
                  className="bg-[#2563EB] hover:bg-[#1D4ED8] text-white shrink-0"
                >
                  <Link href="/reports">
                    <Upload className="h-3.5 w-3.5" />
                    Upload Report
                  </Link>
                </Button>
              </div>
            ) : (
              <div className="space-y-2.5">
                {reports.slice(0, 3).map((report, idx) => {
                  const indicators = extractIndicatorsFromAnalysis(
                    report.analysis
                  );
                  const flaggedCount = indicators.filter(
                    (i) => i.status === "abnormal"
                  ).length;

                  return (
                    <div
                      key={`${report.filename}-${idx}`}
                      className="rounded-xl border border-[#E6E8EC] dark:border-slate-800 bg-[#F6F7F9]/60 dark:bg-slate-950/40 p-3.5 flex flex-col sm:flex-row sm:items-center justify-between gap-3"
                    >
                      <div className="flex items-start gap-3 min-w-0">
                        <div className="mt-0.5 flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-[#EEF2FF] text-[#4F46E5]">
                          <FileText className="h-4 w-4" />
                        </div>
                        <div className="min-w-0">
                          <div className="flex items-center gap-2 flex-wrap">
                            <p className="text-sm font-semibold text-[#111827] dark:text-slate-100 truncate">
                              {report.filename}
                            </p>
                            <Badge variant="success">Analyzed</Badge>
                            {flaggedCount > 0 && (
                              <Badge variant="warning">
                                {flaggedCount} Flagged
                              </Badge>
                            )}
                          </div>
                          <p className="mt-0.5 text-xs text-[#64748B] dark:text-slate-400 line-clamp-1">
                            {stripMarkdownPreview(report.analysis)}
                          </p>
                        </div>
                      </div>

                      <div className="flex items-center gap-2 shrink-0 pl-12 sm:pl-0">
                        <span className="text-xs text-[#64748B] tabular-nums">
                          {formatClinicalDate(report.created_at)}
                        </span>
                        <Button
                          variant="outline"
                          size="sm"
                          onClick={() =>
                            router.push(
                              `/reports/${encodeURIComponent(report.filename)}`
                            )
                          }
                        >
                          Review
                        </Button>
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </div>

          {/* Upcoming Appointments */}
          <div className="rounded-2xl bg-white dark:bg-slate-900 border border-[#E6E8EC] dark:border-slate-800 p-6 shadow-[0_1px_3px_rgba(15,23,42,0.04)] space-y-4">
            <div className="flex items-center justify-between gap-3">
              <div>
                <h3 className="font-display text-[15px] font-semibold text-[#111827] dark:text-slate-100">
                  Upcoming Appointments
                </h3>
                <p className="text-xs text-[#64748B] dark:text-slate-400 mt-0.5">
                  Scheduled online doctor consultations
                </p>
              </div>
              <Button variant="outline" size="sm" asChild className="rounded-lg border-[#E6E8EC]">
                <Link href="/appointments">
                  <Plus className="h-3.5 w-3.5" />
                  Schedule
                </Link>
              </Button>
            </div>

            {isLoading ? (
              <Skeleton className="h-16 w-full" />
            ) : appointments.length === 0 ? (
              <div className="rounded-xl border border-dashed border-[#E6E8EC] dark:border-slate-800 bg-[#F6F7F9] dark:bg-slate-950/40 p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
                <div className="flex items-start gap-3">
                  <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-[#EEF2FF] text-[#4F46E5]">
                    <Calendar className="h-4 w-4" />
                  </div>
                  <div>
                    <p className="text-sm font-semibold text-[#111827] dark:text-slate-100">
                      No consultations scheduled
                    </p>
                    <p className="mt-0.5 text-xs text-[#64748B] dark:text-slate-400">
                      Choose a specialist and preferred language to book a
                      visit.
                    </p>
                  </div>
                </div>
                <Button
                  size="sm"
                  variant="outline"
                  asChild
                  className="shrink-0"
                >
                  <Link href="/appointments">Browse Doctors</Link>
                </Button>
              </div>
            ) : (
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                {appointments.slice(0, 4).map((apt, idx) => (
                  <div
                    key={apt._id || `${apt.doctor}-${idx}`}
                    className="rounded-xl border border-[#E6E8EC] dark:border-slate-800 bg-[#F6F7F9]/60 dark:bg-slate-950/40 p-4 flex items-start justify-between gap-3"
                  >
                    <div className="min-w-0">
                      <Badge variant="teal" className="mb-2">
                        <Video className="h-3 w-3" /> Online
                      </Badge>
                      <p className="text-sm font-semibold text-[#111827] dark:text-slate-100 truncate">
                        {apt.doctor}
                      </p>
                      <div className="mt-1.5 flex items-center gap-3 text-xs text-[#64748B] tabular-nums">
                        <span className="inline-flex items-center gap-1">
                          <Calendar className="h-3.5 w-3.5 text-[#4F46E5]" />
                          {apt.date}
                        </span>
                        <span className="inline-flex items-center gap-1">
                          <Clock className="h-3.5 w-3.5 text-[#4F46E5]" />
                          {apt.time}
                        </span>
                      </div>
                    </div>

                    {apt._id && (
                      <button
                        type="button"
                        onClick={() => handleDeleteAppointment(apt._id!)}
                        disabled={deletingAptId === apt._id}
                        title="Cancel appointment"
                        aria-label={`Cancel appointment with ${apt.doctor}`}
                        className="p-1.5 rounded-lg text-slate-400 hover:text-rose-600 hover:bg-rose-50 dark:hover:bg-rose-950/30 transition-colors cursor-pointer disabled:opacity-50"
                      >
                        <Trash2 className="h-4 w-4" />
                      </button>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>

        {/* Right 5 cols: Preventive Insights + Activity Timeline */}
        <div className="lg:col-span-5 space-y-5">
          <div className="rounded-2xl bg-white dark:bg-slate-900 border border-[#E6E8EC] dark:border-slate-800 p-6 shadow-[0_1px_3px_rgba(15,23,42,0.04)] space-y-4">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2">
                <LineChart className="h-4 w-4 text-[#10B981]" />
                <h3 className="font-display text-[15px] font-semibold text-[#111827] dark:text-slate-100">
                  Health Insights
                </h3>
              </div>
              <Link
                href="/health-insights"
                className="text-xs font-semibold text-[#2563EB] hover:underline"
              >
                Details →
              </Link>
            </div>

            {isLoading ? (
              <div className="space-y-2.5">
                <Skeleton className="h-10 w-full" />
                <Skeleton className="h-10 w-full" />
              </div>
            ) : recommendations.length === 0 ? (
              <p className="text-xs text-[#64748B]">
                Recommendations will appear as your profile updates.
              </p>
            ) : (
              <ul className="space-y-2">
                {recommendations.map((rec, i) => (
                  <li
                    key={i}
                    className="flex items-start gap-2.5 rounded-xl border border-[#E6E8EC] dark:border-slate-800 bg-[#F6F7F9]/70 dark:bg-slate-950/40 p-3 text-xs sm:text-sm text-[#111827] dark:text-slate-200"
                  >
                    <CheckCircle2 className="h-4 w-4 text-[#10B981] shrink-0 mt-0.5" />
                    <span>{rec}</span>
                  </li>
                ))}
              </ul>
            )}

            <div className="pt-2 border-t border-[#E6E8EC] dark:border-slate-800 flex items-center gap-2 text-[11px] text-[#64748B]">
              <ShieldCheck className="h-3.5 w-3.5 text-[#10B981] shrink-0" />
              Informational wellness guidance — not a clinical diagnosis.
            </div>
          </div>

          <div className="rounded-2xl bg-white dark:bg-slate-900 border border-[#E6E8EC] dark:border-slate-800 p-6 shadow-[0_1px_3px_rgba(15,23,42,0.04)] space-y-4">
            <div className="flex items-center gap-2">
              <Activity className="h-4 w-4 text-[#2563EB]" />
              <h3 className="font-display text-[15px] font-semibold text-[#111827] dark:text-slate-100">
                Recent Health Activity
              </h3>
            </div>

            {isLoading ? (
              <Skeleton className="h-20 w-full" />
            ) : !summary?.timeline || summary.timeline.length === 0 ? (
              <p className="text-xs text-[#64748B] py-3 text-center">
                No recent activity recorded yet.
              </p>
            ) : (
              <ol className="relative border-l border-[#E6E8EC] dark:border-slate-800 ml-2 space-y-3.5">
                {summary.timeline.slice(0, 5).map((item, idx) => (
                  <li key={idx} className="pl-4 relative">
                    <span className="absolute -left-1.25 top-1.5 h-2.5 w-2.5 rounded-full border-2 border-white dark:border-slate-900 bg-[#2563EB]" />
                    <p className="text-xs font-medium text-[#111827] dark:text-slate-100">
                      {item.title}
                    </p>
                    <p className="text-[11px] text-[#64748B] mt-0.5 tabular-nums">
                      {formatClinicalDate(item.date)}
                    </p>
                  </li>
                ))}
              </ol>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
