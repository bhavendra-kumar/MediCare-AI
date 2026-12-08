"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import {
  Activity,
  ArrowRight,
  Calendar,
  CheckCircle2,
  FileText,
  Info,
  ScanLine,
  ShieldCheck,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import api from "@/services/api";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { EmptyState } from "@/components/ui/empty-state";
import { IndicatorList } from "@/components/reports/AnalysisContent";
import {
  extractIndicatorsFromAnalysis,
  formatClinicalDate,
} from "@/lib/clinical";
import type { ReportRecord } from "@/components/reports/ReportsList";

interface InsightsData {
  score: number;
  status: string;
  recommendations: string[];
}

interface DashboardData {
  health_score: number;
  reports_count: number;
  appointments_count: number;
  skin_analysis_count: number;
  timeline: { type: string; title: string; date: string }[];
}

export function HealthInsights() {
  const [insights, setInsights] = useState<InsightsData | null>(null);
  const [dashboard, setDashboard] = useState<DashboardData | null>(null);
  const [reports, setReports] = useState<ReportRecord[]>([]);
  const [isLoading, setIsLoading] = useState(true);

  useEffect(() => {
    let active = true;

    const load = async () => {
      const [insRes, dashRes, repRes] = await Promise.allSettled([
        api.get("/health-insights/"),
        api.get("/dashboard/health-score"),
        api.get("/reports/history?page=1&limit=10"),
      ]);

      if (!active) return;

      if (insRes.status === "fulfilled" && insRes.value.data?.success) {
        setInsights(insRes.value.data.data);
      }
      if (dashRes.status === "fulfilled" && dashRes.value.data?.success) {
        setDashboard(dashRes.value.data.data);
      }
      if (repRes.status === "fulfilled" && repRes.value.data?.success) {
        setReports(repRes.value.data.data ?? []);
      }

      setIsLoading(false);
    };

    load();
    return () => {
      active = false;
    };
  }, []);

  const score = dashboard?.health_score ?? insights?.score ?? null;
  const status =
    insights?.status ||
    (score === null
      ? "Unavailable"
      : score >= 85
      ? "Good"
      : score >= 70
      ? "Moderate"
      : "Attention Needed");

  const activityData = [
    {
      category: "Reports",
      count: dashboard?.reports_count ?? reports.length,
      color: "#2563EB",
    },
    {
      category: "Skin Scans",
      count: dashboard?.skin_analysis_count ?? 0,
      color: "#059669",
    },
    {
      category: "Visits",
      count: dashboard?.appointments_count ?? 0,
      color: "#4F46E5",
    },
  ];

  const recentIndicators = reports
    .slice(0, 3)
    .flatMap((r) => extractIndicatorsFromAnalysis(r.analysis))
    .slice(0, 6);

  return (
    <div className="space-y-6 pb-10">
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-[#111c32] dark:text-slate-50">
            Health Insights
          </h1>
          <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
            Longitudinal overview of your health index, recorded indicators, and
            preventive wellness recommendations.
          </p>
        </div>
        <Button
          asChild
          size="sm"
          className="bg-[#0f766e] hover:bg-[#0d9488] text-white"
        >
          <Link href="/chat">
            Discuss trends with AI <ArrowRight className="h-3.5 w-3.5" />
          </Link>
        </Button>
      </div>

      {/* Top Summary Grid */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* Deep Teal Score Hero Card */}
        <div className="lg:col-span-5 rounded-2xl bg-[#0f4c52] dark:bg-[#0d3b40] text-white p-6 shadow-sm border border-teal-800/40 flex flex-col justify-between gap-5">
          <div className="flex items-start justify-between gap-3">
            <div>
              <p className="text-xs font-semibold uppercase tracking-wider text-teal-200">
                Composite Health Score
              </p>
              <p className="mt-1 text-xs text-teal-100/80">
                Calculated from analyzed reports &amp; skin checks
              </p>
            </div>
            <Badge className="bg-white/15 text-white border-white/20">
              {status}
            </Badge>
          </div>

          {isLoading ? (
            <Skeleton className="h-20 w-full bg-white/10" />
          ) : (
            <div className="space-y-3">
              <div className="flex items-baseline gap-2">
                <span className="text-5xl font-bold tracking-tight text-white tabular-nums">
                  {score !== null ? score : "—"}
                </span>
                {score !== null && (
                  <span className="text-sm text-teal-200 tabular-nums">
                    / 100
                  </span>
                )}
              </div>

              <div className="h-2 w-full rounded-full bg-white/15 overflow-hidden">
                <div
                  className="h-full rounded-full bg-teal-300 transition-all duration-500"
                  style={{
                    width: `${Math.min(100, Math.max(0, score ?? 0))}%`,
                  }}
                />
              </div>
            </div>
          )}

          <div className="grid grid-cols-3 gap-2.5 pt-2 border-t border-white/15 text-center">
            <div className="rounded-xl bg-white/10 p-2.5">
              <p className="text-lg font-bold text-white tabular-nums">
                {dashboard?.reports_count ?? reports.length}
              </p>
              <p className="text-[11px] text-teal-100">Reports</p>
            </div>
            <div className="rounded-xl bg-white/10 p-2.5">
              <p className="text-lg font-bold text-white tabular-nums">
                {dashboard?.skin_analysis_count ?? 0}
              </p>
              <p className="text-[11px] text-teal-100">Skin Checks</p>
            </div>
            <div className="rounded-xl bg-white/10 p-2.5">
              <p className="text-lg font-bold text-white tabular-nums">
                {dashboard?.appointments_count ?? 0}
              </p>
              <p className="text-[11px] text-teal-100">Visits</p>
            </div>
          </div>
        </div>

        {/* Recorded Health Activity Chart */}
        <Card className="lg:col-span-7 bg-white dark:bg-slate-900 border-slate-200/90 dark:border-slate-800 shadow-xs">
          <CardHeader className="pb-3 border-b border-slate-100 dark:border-slate-800">
            <CardTitle className="text-[#111c32] dark:text-slate-100">
              Care Activity Breakdown
            </CardTitle>
            <CardDescription>
              Distribution of records and consultations tracked in MediCare AI
            </CardDescription>
          </CardHeader>
          <CardContent className="pt-5">
            {isLoading ? (
              <Skeleton className="h-52 w-full" />
            ) : (
              <div className="h-56 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart
                    data={activityData}
                    margin={{ top: 8, right: 16, left: -16, bottom: 0 }}
                  >
                    <CartesianGrid
                      strokeDasharray="3 3"
                      vertical={false}
                      stroke="#e2e8f0"
                    />
                    <XAxis
                      dataKey="category"
                      tick={{ fontSize: 12, fill: "#64748b" }}
                      axisLine={false}
                      tickLine={false}
                    />
                    <YAxis
                      allowDecimals={false}
                      tick={{ fontSize: 12, fill: "#64748b" }}
                      axisLine={false}
                      tickLine={false}
                    />
                    <Tooltip
                      cursor={{ fill: "rgba(13, 148, 136, 0.06)" }}
                      contentStyle={{
                        borderRadius: "8px",
                        border: "1px solid #e2e8f0",
                        fontSize: "12px",
                      }}
                    />
                    <Bar
                      dataKey="count"
                      name="Records"
                      radius={[6, 6, 0, 0]}
                      barSize={44}
                    >
                      {activityData.map((entry) => (
                        <Cell key={entry.category} fill={entry.color} />
                      ))}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </div>
            )}
          </CardContent>
        </Card>
      </div>

      {/* Recommendations & Extracted Indicators */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        <Card className="lg:col-span-5 border-teal-200/80 dark:border-teal-900/50 bg-[#f0fdfa] dark:bg-teal-950/25 shadow-xs">
          <CardHeader className="pb-3 border-b border-teal-200/60 dark:border-teal-900/50">
            <CardTitle className="text-[#111c32] dark:text-slate-100">
              Preventive Recommendations
            </CardTitle>
            <CardDescription className="text-teal-950/65 dark:text-teal-200/70">
              Daily habits and clinical follow-up suggestions
            </CardDescription>
          </CardHeader>
          <CardContent className="pt-4 space-y-3">
            {isLoading ? (
              <div className="space-y-2.5">
                <Skeleton className="h-11 w-full bg-teal-100" />
                <Skeleton className="h-11 w-full bg-teal-100" />
                <Skeleton className="h-11 w-full bg-teal-100" />
              </div>
            ) : !insights?.recommendations ||
              insights.recommendations.length === 0 ? (
              <EmptyState
                icon={Info}
                title="No recommendations available"
                description="Upload reports or complete assessments to populate tailored guidance."
              />
            ) : (
              <ul className="space-y-2.5">
                {insights.recommendations.map((rec, i) => (
                  <li
                    key={i}
                    className="flex items-start gap-2.5 rounded-xl border border-teal-200/70 dark:border-teal-800/60 bg-white dark:bg-slate-900 p-3 text-sm text-slate-700 dark:text-slate-200 shadow-2xs"
                  >
                    <CheckCircle2 className="h-4 w-4 text-teal-600 dark:text-teal-400 shrink-0 mt-0.5" />
                    <span>{rec}</span>
                  </li>
                ))}
              </ul>
            )}
            <div className="pt-2 flex items-center gap-2 text-xs text-teal-900/70 dark:text-teal-300/70">
              <ShieldCheck className="h-4 w-4 text-teal-700 dark:text-teal-400 shrink-0" />
              Always confirm care changes with your healthcare provider.
            </div>
          </CardContent>
        </Card>

        <Card className="lg:col-span-7 bg-white dark:bg-slate-900 border-slate-200/90 dark:border-slate-800 shadow-xs">
          <CardHeader className="pb-3 border-b border-slate-100 dark:border-slate-800">
            <div className="flex items-center justify-between">
              <CardTitle className="text-[#111c32] dark:text-slate-100">
                Indicators from Recent Reports
              </CardTitle>
              <Link
                href="/reports"
                className="text-xs font-semibold text-blue-700 hover:underline dark:text-blue-400"
              >
                All reports →
              </Link>
            </div>
            <CardDescription>
              Normal and flagged findings extracted directly from your analyzed
              documents
            </CardDescription>
          </CardHeader>
          <CardContent className="pt-4">
            {isLoading ? (
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <Skeleton className="h-16 w-full" />
                <Skeleton className="h-16 w-full" />
              </div>
            ) : recentIndicators.length === 0 ? (
              <EmptyState
                icon={FileText}
                title="No report indicators extracted yet"
                description="Upload a lab panel in Medical Reports to view normal and abnormal values here."
                action={
                  <Button size="sm" variant="outline" asChild>
                    <Link href="/reports">Go to Medical Reports</Link>
                  </Button>
                }
              />
            ) : (
              <IndicatorList indicators={recentIndicators} />
            )}
          </CardContent>
        </Card>
      </div>

      {/* Activity Timeline */}
      <Card className="bg-white dark:bg-slate-900 border-slate-200/90 dark:border-slate-800 shadow-xs">
        <CardHeader className="pb-3 border-b border-slate-100 dark:border-slate-800">
          <CardTitle className="flex items-center gap-2 text-[#111c32] dark:text-slate-100">
            <Activity className="h-4 w-4 text-teal-600 dark:text-teal-400" />
            Recent Health Events
          </CardTitle>
          <CardDescription>
            Chronological log of analyzed documents, skin screenings, and visits
          </CardDescription>
        </CardHeader>
        <CardContent className="pt-4">
          {isLoading ? (
            <Skeleton className="h-24 w-full" />
          ) : !dashboard?.timeline || dashboard.timeline.length === 0 ? (
            <EmptyState
              icon={Activity}
              title="No recorded timeline events"
              description="As you upload reports, perform skin checks, or book consultations, your timeline will appear here."
            />
          ) : (
            <div className="divide-y divide-slate-100 dark:divide-slate-800">
              {dashboard.timeline.map((event, idx) => {
                const Icon =
                  event.type === "report"
                    ? FileText
                    : event.type === "skin"
                    ? ScanLine
                    : Calendar;
                const badgeClass =
                  event.type === "report"
                    ? "bg-blue-50 text-blue-700 dark:bg-blue-950/60 dark:text-blue-300"
                    : event.type === "skin"
                    ? "bg-emerald-50 text-emerald-700 dark:bg-emerald-950/60 dark:text-emerald-300"
                    : "bg-indigo-50 text-indigo-700 dark:bg-indigo-950/60 dark:text-indigo-300";

                return (
                  <div
                    key={idx}
                    className="py-3 first:pt-1 last:pb-1 flex items-center justify-between gap-4"
                  >
                    <div className="flex items-center gap-3 min-w-0">
                      <div
                        className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-lg ${badgeClass}`}
                      >
                        <Icon className="h-4 w-4" />
                      </div>
                      <p className="text-sm font-medium text-[#111c32] dark:text-slate-100 truncate">
                        {event.title}
                      </p>
                    </div>
                    <span className="text-xs text-slate-400 shrink-0 tabular-nums">
                      {formatClinicalDate(event.date)}
                    </span>
                  </div>
                );
              })}
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
