"use client";

import React, { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import {
  ArrowLeft,
  Calendar,
  Download,
  ExternalLink,
  FileText,
  Info,
  Loader2,
  MessageSquare,
} from "lucide-react";
import { toast } from "sonner";
import api, { openPrivateFile } from "@/services/api";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { EmptyState } from "@/components/ui/empty-state";
import {
  AnalysisContent,
  IndicatorList,
} from "@/components/reports/AnalysisContent";
import {
  extractIndicatorsFromAnalysis,
  formatClinicalDate,
} from "@/lib/clinical";
import type { ReportRecord } from "@/components/reports/ReportsList";

export function ReportDetails() {
  const params = useParams();
  const rawId = (params?.id as string) || "";
  const decodedId = decodeURIComponent(rawId);
  const router = useRouter();
  const reportRef = useRef<HTMLDivElement>(null);

  const [report, setReport] = useState<ReportRecord | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [isExporting, setIsExporting] = useState(false);

  useEffect(() => {
    let active = true;
    const fetchReport = async () => {
      try {
        try {
          const itemRes = await api.get(
            `/reports/item/${encodeURIComponent(decodedId)}`
          );
          if (active && itemRes.data?.success && itemRes.data.data) {
            setReport(itemRes.data.data);
            return;
          }
        } catch {
          // Fall back to history lookup only if legacy numeric index route was used
          if (/^\d+$/.test(decodedId)) {
            const res = await api.get("/reports/history?page=1&limit=20");
            if (active && res.data?.success) {
              const list: ReportRecord[] = res.data.data ?? [];
              const found = list.find((_, idx) => String(idx) === decodedId) || null;
              setReport(found);
            }
          }
        }
      } catch {
        if (active) toast.error("Could not load report details.");
      } finally {
        if (active) setIsLoading(false);
      }
    };
    fetchReport();
    return () => {
      active = false;
    };
  }, [decodedId]);

  const handleExportPDF = async () => {
    if (!report) return;
    setIsExporting(true);
    try {
      const [{ default: html2canvas }, { jsPDF }] = await Promise.all([
        import("html2canvas"),
        import("jspdf"),
      ]);
      const pdf = new jsPDF({
        orientation: "portrait",
        unit: "mm",
        format: "a4",
      });

      if (reportRef.current) {
        try {
          const canvas = await html2canvas(reportRef.current, {
            scale: 2,
            useCORS: true,
            logging: false,
            backgroundColor: "#ffffff",
            onclone: (doc) => {
              // Ensure deterministic light print palette so html2canvas handles CSS cleanly
              doc.documentElement.classList.remove("dark");
            },
          });
          const imgData = canvas.toDataURL("image/png");
          const pdfWidth = pdf.internal.pageSize.getWidth();
          const pdfHeight = (canvas.height * pdfWidth) / canvas.width;
          pdf.addImage(imgData, "PNG", 0, 0, pdfWidth, pdfHeight);
          pdf.save(`MediCare_Report_${report.filename}.pdf`);
          toast.success("PDF downloaded");
          return;
        } catch {
          // Fall back to structured text PDF if CSS color parser fails in html2canvas
        }
      }

      pdf.setFontSize(16);
      pdf.text(`MediCare AI — Medical Report Summary`, 14, 18);
      pdf.setFontSize(11);
      pdf.text(`Document: ${report.filename}`, 14, 26);
      pdf.text(`Date: ${formatClinicalDate(report.created_at)}`, 14, 32);
      const lines = pdf.splitTextToSize(
        report.analysis.replace(/\*\*/g, ""),
        180
      );
      pdf.setFontSize(10);
      pdf.text(lines, 14, 42);
      pdf.save(`MediCare_Report_${report.filename}.pdf`);
      toast.success("PDF downloaded");
    } catch {
      toast.error("Failed to generate PDF");
    } finally {
      setIsExporting(false);
    }
  };

  if (isLoading) {
    return (
      <div className="max-w-4xl mx-auto space-y-6 pb-8">
        <Skeleton className="h-12 w-72" />
        <Skeleton className="h-48 w-full" />
        <Skeleton className="h-64 w-full" />
      </div>
    );
  }

  if (!report) {
    return (
      <div className="max-w-3xl mx-auto py-8">
        <EmptyState
          icon={FileText}
          title="Report not found"
          description="We could not locate this medical report in your records. It may have been deleted."
          action={
            <Button onClick={() => router.push("/reports")}>
              <ArrowLeft className="h-4 w-4" />
              Back to Medical Reports
            </Button>
          }
        />
      </div>
    );
  }

  const indicators = extractIndicatorsFromAnalysis(report.analysis);

  return (
    <div className="max-w-4xl mx-auto space-y-6 pb-10">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div className="flex items-start gap-3 min-w-0">
          <Button
            variant="outline"
            size="icon"
            onClick={() => router.push("/reports")}
            aria-label="Back to reports"
            className="shrink-0 mt-0.5"
          >
            <ArrowLeft className="h-4 w-4" />
          </Button>
          <div className="min-w-0">
            <div className="flex items-center gap-2 flex-wrap">
              <h1 className="text-xl sm:text-2xl font-semibold tracking-tight text-slate-900 dark:text-slate-50 truncate">
                {report.filename}
              </h1>
              <Badge variant={report.processing_status === "partial" ? "warning" : "success"}>
                {report.processing_status === "partial" ? "Partial" : "Analyzed"}
              </Badge>
            </div>
            <p className="mt-1 text-xs text-slate-500 dark:text-slate-400 flex items-center gap-2 tabular-nums">
              <Calendar className="h-3.5 w-3.5" />
              Uploaded {formatClinicalDate(report.created_at)}
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2.5 shrink-0">
          <Button variant="outline" size="sm" asChild>
            <Link href={`/chat?report=${encodeURIComponent(report.filename)}`}>
              <MessageSquare className="h-3.5 w-3.5" />
              Ask AI About Report
            </Link>
          </Button>
          {report.file_url && (
            <Button
              variant="outline"
              size="sm"
              onClick={() => {
                void openPrivateFile(report.file_url).catch(() =>
                  toast.error("Could not open original file.")
                );
              }}
            >
              <ExternalLink className="h-3.5 w-3.5" />
              Original File
            </Button>
          )}
          <Button
            size="sm"
            onClick={handleExportPDF}
            disabled={isExporting}
          >
            {isExporting ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
            ) : (
              <Download className="h-3.5 w-3.5" />
            )}
            {isExporting ? "Exporting..." : "Download PDF"}
          </Button>
        </div>
      </div>

      {/* Printable Clinical Report Sheet */}
      <div ref={reportRef} className="space-y-6">
        <div className="flex items-start gap-2.5 rounded-xl border border-amber-200/80 dark:border-amber-900/50 bg-amber-50/60 dark:bg-amber-950/20 px-4 py-3 text-xs text-amber-800 dark:text-amber-300">
          <Info className="h-4 w-4 shrink-0 mt-0.5" />
          <span>
            This summary was generated from the text extracted from your uploaded
            document. Always review official laboratory ranges and clinical
            interpretations with a licensed physician.
          </span>
        </div>

        {indicators.length > 0 && (
          <Card>
            <CardHeader className="pb-3 border-b border-slate-100 dark:border-slate-800">
              <CardTitle>Medical Indicators Highlighted</CardTitle>
            </CardHeader>
            <CardContent className="pt-4">
              <IndicatorList indicators={indicators} />
            </CardContent>
          </Card>
        )}

        <Card>
          <CardHeader className="pb-3 border-b border-slate-100 dark:border-slate-800">
            <CardTitle>Structured AI Explanation</CardTitle>
          </CardHeader>
          <CardContent className="pt-5">
            <AnalysisContent text={report.analysis} />
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
