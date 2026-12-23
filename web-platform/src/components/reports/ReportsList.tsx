"use client";

import React, { useState, useCallback, useRef, useEffect, useMemo } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Clock,
  ExternalLink,
  FileSearch,
  FileText,
  Info,
  MessageSquare,
  Search,
  Trash2,
  Upload,
  X,
} from "lucide-react";
import { toast } from "sonner";
import api, { openPrivateFile } from "@/services/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { EmptyState } from "@/components/ui/empty-state";
import { ConfirmAlertDialog } from "@/components/ui/alert-dialog";
import {
  AnalysisContent,
  IndicatorList,
} from "@/components/reports/AnalysisContent";
import {
  extractIndicatorsFromAnalysis,
  formatClinicalDate,
  stripMarkdownPreview,
} from "@/lib/clinical";

export interface ReportRecord {
  filename: string;
  file_url: string;
  analysis: string;
  created_at: string;
  processing_status?: "complete" | "partial" | string;
}

type ScanPhase = "idle" | "scanning" | "done";

function ScanModal({
  filename,
  phase,
  progressStep,
  analysis,
  fileUrl,
  onClose,
  onOpenDetails,
}: {
  filename: string;
  phase: ScanPhase;
  progressStep: string;
  analysis: string;
  fileUrl: string;
  onClose: () => void;
  onOpenDetails: () => void;
}) {
  const isScanning = phase === "scanning";
  const indicators = !isScanning
    ? extractIndicatorsFromAnalysis(analysis)
    : [];
  const stepOrder = ["queued", "extracting_text", "analyzing_ai", "saving", "completed"];
  const currentIdx = Math.max(0, stepOrder.indexOf(progressStep));
  const uploadDone = currentIdx >= 1;
  const ocrDone = currentIdx >= 2;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 backdrop-blur-[2px] p-4"
      role="dialog"
      aria-modal="true"
    >
      <div
        className={`w-full rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 shadow-xl overflow-hidden transition-all ${
          isScanning ? "max-w-md p-8" : "max-w-3xl"
        }`}
      >
        {isScanning ? (
          <div className="flex flex-col items-center text-center space-y-5">
            <div className="flex h-14 w-14 items-center justify-center rounded-full bg-[#EEF2FF] text-[#4F46E5] dark:bg-indigo-950/60 dark:text-indigo-300 border border-[#C7D2FE] dark:border-indigo-900">
              <FileSearch className="h-7 w-7 animate-pulse" />
            </div>

            <div>
              <h2 className="font-display text-lg font-semibold text-[#111827] dark:text-slate-100">
                Analyzing Medical Report
              </h2>
              <p className="mt-1 text-sm text-[#64748B] dark:text-slate-400 truncate max-w-xs">
                {filename}
              </p>
            </div>

            <div className="dashboard-inner-box w-full space-y-2.5 text-left p-4">
              <div className="flex items-center gap-2.5 text-xs font-medium text-[#64748B] dark:text-slate-300">
                {uploadDone ? (
                  <CheckCircle2 className="h-4 w-4 text-[#10B981] shrink-0" />
                ) : (
                  <span className="h-4 w-4 rounded-full border-2 border-[#2563EB] border-t-transparent animate-spin shrink-0" />
                )}
                Uploading document securely
              </div>
              <div className="flex items-center gap-2.5 text-xs font-medium text-[#64748B] dark:text-slate-300">
                {ocrDone ? (
                  <CheckCircle2 className="h-4 w-4 text-[#10B981] shrink-0" />
                ) : uploadDone ? (
                  <span className="h-4 w-4 rounded-full border-2 border-[#2563EB] border-t-transparent animate-spin shrink-0" />
                ) : (
                  <Clock className="h-4 w-4 text-slate-400 shrink-0" />
                )}
                Extracting clinical text via OCR
              </div>
              <div className="flex items-center gap-2.5 text-xs font-medium text-[#111827] dark:text-slate-100">
                {ocrDone ? (
                  <span className="h-4 w-4 rounded-full border-2 border-[#2563EB] border-t-transparent animate-spin shrink-0" />
                ) : (
                  <Clock className="h-4 w-4 text-slate-400 shrink-0" />
                )}
                Structuring findings &amp; plain-language summary...
              </div>
            </div>
          </div>
        ) : (
          <div className="flex flex-col max-h-[85dvh]">
            <div className="flex items-center justify-between px-6 py-4 border-b border-slate-200 dark:border-slate-800 bg-slate-50/70 dark:bg-slate-950/40">
              <div className="min-w-0">
                <div className="flex items-center gap-2">
                  <Badge variant="success">Analysis Complete</Badge>
                  <span className="text-xs text-slate-400">Saved to Records</span>
                </div>
                <h2 className="mt-1 text-base font-semibold text-slate-900 dark:text-slate-100 truncate">
                  {filename}
                </h2>
              </div>
              <Button
                variant="ghost"
                size="icon"
                onClick={onClose}
                aria-label="Close modal"
              >
                <X className="h-4 w-4" />
              </Button>
            </div>

            <div className="flex-1 overflow-y-auto p-6 space-y-5">
              <div className="flex items-start gap-2.5 rounded-lg border border-amber-200/80 dark:border-amber-900/50 bg-amber-50/60 dark:bg-amber-950/20 px-3.5 py-2.5 text-xs text-amber-800 dark:text-amber-300">
                <Info className="h-4 w-4 shrink-0 mt-0.5" />
                <span>
                  AI-generated clinical explanation for informational support.
                  Review results with your healthcare provider.
                </span>
              </div>

              {indicators.length > 0 && (
                <IndicatorList indicators={indicators} />
              )}

              <AnalysisContent text={analysis} />
            </div>

            <div className="px-6 py-4 border-t border-slate-200 dark:border-slate-800 bg-slate-50/60 dark:bg-slate-950/40 flex flex-wrap items-center justify-between gap-3">
              <div className="flex items-center gap-3">
                {fileUrl && (
                  <button
                    type="button"
                    onClick={() => {
                      void openPrivateFile(fileUrl).catch(() =>
                        toast.error("Could not open original file.")
                      );
                    }}
                    className="inline-flex items-center gap-1.5 text-xs font-semibold text-[#2563EB] hover:text-[#1D4ED8] dark:text-blue-400 cursor-pointer"
                  >
                    <ExternalLink className="h-3.5 w-3.5" />
                    View original file
                  </button>
                )}
              </div>
              <div className="flex items-center gap-2.5">
                <Button variant="outline" size="sm" onClick={onOpenDetails}>
                  Open full page
                </Button>
                <Button size="sm" onClick={onClose}>
                  Done
                </Button>
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

const ReportRow = React.memo(function ReportRow({
  report,
  onDelete,
}: {
  report: ReportRecord;
  onDelete: (filename: string) => void;
}) {
  const [expanded, setExpanded] = useState(false);
  const indicators = useMemo(
    () => extractIndicatorsFromAnalysis(report.analysis),
    [report.analysis]
  );
  const flaggedCount = useMemo(
    () => indicators.filter((i) => i.status === "abnormal").length,
    [indicators]
  );
  const previewText = useMemo(
    () => stripMarkdownPreview(report.analysis),
    [report.analysis]
  );

  return (
    <Card className="overflow-hidden transition-colors hover:border-slate-300 dark:hover:border-slate-700">
      <div
        className="p-4 sm:p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-4 cursor-pointer"
        onClick={() => setExpanded((v) => !v)}
      >
        <div className="flex items-start gap-3.5 min-w-0">
          <div className="mt-0.5 flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-[#EEF2FF] text-[#4F46E5] dark:bg-indigo-950/60 dark:text-indigo-300">
            <FileText className="h-5 w-5" />
          </div>
          <div className="min-w-0">
            <div className="flex items-center gap-2 flex-wrap">
              <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100 truncate">
                {report.filename}
              </h3>
              <Badge variant={report.processing_status === "partial" ? "warning" : "success"}>
                {report.processing_status === "partial" ? "Partial" : "Analyzed"}
              </Badge>
              {flaggedCount > 0 && (
                <Badge variant="warning">
                  {flaggedCount} Flagged {flaggedCount === 1 ? "Item" : "Items"}
                </Badge>
              )}
            </div>
            <div className="mt-1 flex items-center gap-2 text-xs text-slate-400 tabular-nums">
              <Clock className="h-3 w-3" />
              <span>{formatClinicalDate(report.created_at)}</span>
            </div>
            {!expanded && (
              <p className="mt-1.5 text-xs sm:text-sm text-slate-600 dark:text-slate-400 line-clamp-1">
                {previewText}
              </p>
            )}
          </div>
        </div>

        <div
          className="flex items-center gap-2 shrink-0 pl-13 sm:pl-0"
          onClick={(e) => e.stopPropagation()}
        >
          <Button variant="outline" size="sm" asChild>
            <Link href={`/reports/${encodeURIComponent(report.filename)}`}>
              Full Report
            </Link>
          </Button>
          <Button variant="ghost" size="sm" asChild>
            <Link href={`/chat?report=${encodeURIComponent(report.filename)}`}>
              <MessageSquare className="h-3.5 w-3.5" />
              Ask AI
            </Link>
          </Button>
          <button
            type="button"
            onClick={() => onDelete(report.filename)}
            className="p-2 rounded-lg text-slate-400 hover:text-rose-600 hover:bg-rose-50 dark:hover:bg-rose-950/30 transition-colors cursor-pointer"
            title="Delete report"
            aria-label={`Delete ${report.filename}`}
          >
            <Trash2 className="h-4 w-4" />
          </button>
          <button
            type="button"
            onClick={() => setExpanded((v) => !v)}
            className="p-2 rounded-lg text-slate-400 hover:text-slate-700 hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors cursor-pointer"
            aria-label={expanded ? "Collapse summary" : "Expand summary"}
          >
            {expanded ? (
              <ChevronUp className="h-4 w-4" />
            ) : (
              <ChevronDown className="h-4 w-4" />
            )}
          </button>
        </div>
      </div>

      {expanded && (
        <div className="border-t border-slate-100 dark:border-slate-800 px-5 py-5 bg-slate-50/40 dark:bg-slate-950/30 space-y-4">
          {indicators.length > 0 && <IndicatorList indicators={indicators} />}

          <AnalysisContent text={report.analysis} />

          <div className="flex flex-wrap items-center justify-between gap-3 pt-2 border-t border-slate-200/70 dark:border-slate-800">
            <div className="flex items-center gap-4">
              {report.file_url && (
                <button
                  type="button"
                  onClick={() => {
                    void openPrivateFile(report.file_url).catch(() =>
                      toast.error("Could not open original document.")
                    );
                  }}
                  className="inline-flex items-center gap-1.5 text-xs font-semibold text-[#2563EB] hover:text-[#1D4ED8] dark:text-blue-400 cursor-pointer"
                >
                  <ExternalLink className="h-3.5 w-3.5" />
                  View original document
                </button>
              )}
            </div>
            <Button size="sm" variant="outline" asChild>
              <Link href={`/reports/${encodeURIComponent(report.filename)}`}>
                Open printable view &amp; PDF export
              </Link>
            </Button>
          </div>
        </div>
      )}
    </Card>
  );
});

export function ReportsList() {
  const router = useRouter();
  const [reports, setReports] = useState<ReportRecord[]>([]);
  const [isLoadingHistory, setIsLoadingHistory] = useState(true);
  const [searchTerm, setSearchTerm] = useState("");
  const [scanPhase, setScanPhase] = useState<ScanPhase>("idle");
  const [scanProgressStep, setScanProgressStep] = useState<string>("queued");
  const [scanFilename, setScanFilename] = useState("");
  const [scanAnalysis, setScanAnalysis] = useState("");
  const [scanFileUrl, setScanFileUrl] = useState("");
  const [isDragging, setIsDragging] = useState(false);
  const [deleteTarget, setDeleteTarget] = useState<string | null>(null);
  const [isDeleting, setIsDeleting] = useState(false);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const activeJobPollRef = useRef<number | null>(null);
  const isSubmittingRef = useRef(false);
  const isMountedRef = useRef(true);

  useEffect(() => {
    isMountedRef.current = true;
    return () => {
      isMountedRef.current = false;
      if (activeJobPollRef.current !== null) {
        window.clearTimeout(activeJobPollRef.current);
      }
    };
  }, []);

  useEffect(() => {
    const fetchHistory = async () => {
      try {
        const res = await api.get("/reports/history?page=1&limit=50");
        if (res.data?.success) {
          setReports(res.data.data ?? []);
        }
      } catch {
        toast.error("Could not load report history.");
      } finally {
        setIsLoadingHistory(false);
      }
    };
    fetchHistory();
  }, []);

  const handleDeleteReport = useCallback((filename: string) => {
    setDeleteTarget(filename);
  }, []);

  const confirmDeleteReport = async () => {
    if (!deleteTarget) return;
    setIsDeleting(true);
    try {
      const res = await api.delete(`/reports/${encodeURIComponent(deleteTarget)}`);
      if (res.data?.success) {
        toast.success("Report deleted");
        setReports((prev) => prev.filter((r) => r.filename !== deleteTarget));
      } else {
        toast.error(res.data?.message || "Failed to delete report");
      }
    } catch {
      toast.error("Failed to delete report");
    } finally {
      setIsDeleting(false);
      setDeleteTarget(null);
    }
  };

  const handleFile = useCallback(async (file: File) => {
    if (isSubmittingRef.current) {
      toast.info("A report is already being analyzed. Please wait for it to finish.");
      return;
    }
    const allowed = [
      "application/pdf",
      "image/jpeg",
      "image/png",
      "image/webp",
    ];
    if (!allowed.includes(file.type)) {
      toast.error("Only PDF, JPG, PNG, or WebP files are supported.");
      return;
    }
    if (file.size === 0) {
      toast.error("Selected file is empty.");
      return;
    }
    if (file.size > 20 * 1024 * 1024) {
      toast.error("File must be smaller than 20 MB.");
      return;
    }

    isSubmittingRef.current = true;
    setScanFilename(file.name);
    setScanProgressStep("queued");
    setScanAnalysis("");
    setScanFileUrl("");
    setScanPhase("scanning");

    const applyCompletedResult = (resultData: {
      filename?: string;
      file_url?: string;
      analysis?: string;
      processing_status?: string;
      deduplicated?: boolean;
    }) => {
      if (!isMountedRef.current) return;
      const newReport: ReportRecord = {
        filename: resultData.filename ?? file.name,
        file_url: resultData.file_url ?? "",
        analysis: resultData.analysis ?? "",
        processing_status: resultData.processing_status ?? "complete",
        created_at: new Date().toISOString(),
      };
      setReports((prev) => {
        const filteredPrev = prev.filter((r) => r.filename !== newReport.filename);
        return [newReport, ...filteredPrev];
      });
      setScanFilename(newReport.filename);
      setScanAnalysis(newReport.analysis);
      setScanFileUrl(newReport.file_url);
      setScanProgressStep("completed");
      setScanPhase("done");
      toast.success(
        newReport.processing_status === "partial"
          ? "Report partially analyzed — review skipped pages inside"
          : resultData.deduplicated
            ? "Loaded existing analysis for this identical report"
            : "Report analyzed and saved"
      );
    };

    try {
      const formData = new FormData();
      formData.append("file", file);

      const res = await api.post("/reports/analyze-async", formData, {
        headers: { "Content-Type": "multipart/form-data" },
      });

      if (!res.data?.success) {
        throw new Error(res.data?.message ?? "Analysis failed. Please try again.");
      }

      if (res.data.status === "completed" && res.data.result) {
        applyCompletedResult(res.data.result);
        return;
      }

      const jobId: string | undefined = res.data.job_id;
      if (!jobId) {
        throw new Error("Missing background job identifier.");
      }

      const startedAt = Date.now();
      const maxWaitMs = 150_000;
      let consecutiveErrors = 0;

      const pollJob = async (): Promise<void> => {
        if (!isMountedRef.current) return;
        if (Date.now() - startedAt > maxWaitMs) {
          throw new Error("Report analysis is taking longer than expected. Please check your reports list shortly.");
        }
        let job: {
          status?: string;
          progress_step?: string;
          result?: {
            filename?: string;
            file_url?: string;
            analysis?: string;
            processing_status?: string;
            deduplicated?: boolean;
          };
          error_message?: string;
        } | undefined;
        try {
          const statusRes = await api.get(`/reports/jobs/${encodeURIComponent(jobId)}`);
          job = statusRes.data?.data;
          consecutiveErrors = 0;
        } catch (pollErr: unknown) {
          const status = (pollErr as { response?: { status?: number } })?.response?.status;
          const isTransient = !status || status >= 500 || status === 429;
          consecutiveErrors += 1;
          if (!isTransient || consecutiveErrors > 3) {
            throw pollErr;
          }
          await new Promise<void>((resolve, reject) => {
            if (!isMountedRef.current) return resolve();
            activeJobPollRef.current = window.setTimeout(() => {
              activeJobPollRef.current = null;
              pollJob().then(resolve).catch(reject);
            }, 1500 * consecutiveErrors);
          });
          return;
        }

        if (!isMountedRef.current) return;
        if (!job) {
          throw new Error("Unable to check report analysis status.");
        }
        if (job.progress_step) {
          setScanProgressStep(job.progress_step);
        }
        if (job.status === "completed" && job.result) {
          applyCompletedResult(job.result);
          return;
        }
        if (job.status === "failed") {
          throw new Error(job.error_message || "Failed to analyze report.");
        }

        const elapsed = Date.now() - startedAt;
        const nextDelayMs = elapsed < 10_000 ? 900 : 1800;
        await new Promise<void>((resolve, reject) => {
          if (!isMountedRef.current) return resolve();
          activeJobPollRef.current = window.setTimeout(() => {
            activeJobPollRef.current = null;
            pollJob().then(resolve).catch(reject);
          }, nextDelayMs);
        });
      };

      await pollJob();
    } catch (err: unknown) {
      if (isMountedRef.current) {
        const axiosErr = err as { response?: { data?: { detail?: string; message?: string } } };
        const msg =
          axiosErr?.response?.data?.message ||
          axiosErr?.response?.data?.detail ||
          (err instanceof Error ? err.message : "Failed to analyze report.");
        toast.error(msg);
        setScanPhase("idle");
        setScanFilename("");
      }
    } finally {
      isSubmittingRef.current = false;
      if (fileInputRef.current) fileInputRef.current.value = "";
    }
  }, []);

  const closeScanModal = () => {
    setScanPhase("idle");
    setScanFilename("");
    setScanAnalysis("");
    setScanFileUrl("");
  };

  const indexedReports = useMemo(
    () =>
      reports.map((report) => ({
        report,
        searchText: `${report.filename}\n${report.analysis ?? ""}`.toLowerCase(),
      })),
    [reports]
  );

  const filtered = useMemo(() => {
    const query = searchTerm.trim().toLowerCase();
    if (!query) return reports;
    return indexedReports
      .filter((entry) => entry.searchText.includes(query))
      .map((entry) => entry.report);
  }, [reports, indexedReports, searchTerm]);

  return (
    <div className="space-y-6 pb-8">
      {scanPhase !== "idle" && (
        <ScanModal
          filename={scanFilename}
          phase={scanPhase}
          progressStep={scanProgressStep}
          analysis={scanAnalysis}
          fileUrl={scanFileUrl}
          onClose={closeScanModal}
          onOpenDetails={() => {
            const target = scanFilename;
            closeScanModal();
            router.push(`/reports/${encodeURIComponent(target)}`);
          }}
        />
      )}

      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-slate-900 dark:text-slate-50">
            Medical Reports
          </h1>
          <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">
            Upload lab results or diagnostic files for structured AI
            explanations and clinical indicator highlights.
          </p>
        </div>
        <Button
          onClick={() => fileInputRef.current?.click()}
          disabled={scanPhase !== "idle"}
        >
          <Upload className="h-4 w-4" />
          Upload Report
        </Button>
      </div>

      {/* Upload Dropzone */}
      <Card>
        <CardContent className="p-0">
          <div
            onDragOver={(e) => {
              e.preventDefault();
              setIsDragging(true);
            }}
            onDragLeave={() => setIsDragging(false)}
            onDrop={(e) => {
              e.preventDefault();
              setIsDragging(false);
              const file = e.dataTransfer.files?.[0];
              if (file) handleFile(file);
            }}
            onClick={() => fileInputRef.current?.click()}
            className={`rounded-xl border-2 border-dashed p-8 sm:p-10 flex flex-col items-center justify-center text-center cursor-pointer transition-colors ${
              isDragging
                ? "border-[#2563EB] bg-[#EFF6FF] dark:bg-blue-950/20"
                : "border-[#CBD5E1] bg-[#F1F5F9]/60 dark:border-slate-800 hover:border-[#2563EB]/60 hover:bg-[#EFF6FF]/40 dark:hover:bg-slate-800/30"
            }`}
          >
            <div className="mb-3 flex h-11 w-11 items-center justify-center rounded-full bg-[#EEF2FF] text-[#4F46E5] dark:bg-indigo-950/60 dark:text-indigo-300">
              <Upload className="h-5 w-5" />
            </div>
            <p className="text-sm font-semibold text-slate-900 dark:text-slate-100">
              {isDragging
                ? "Drop file to analyze"
                : "Click to upload or drag and drop"}
            </p>
            <p className="mt-1 text-xs text-slate-500 dark:text-slate-400 max-w-md">
              Supports PDF documents and JPG, PNG, or WebP scans up to 20 MB.
            </p>
            <input
              ref={fileInputRef}
              type="file"
              accept=".pdf,image/jpeg,image/png,image/webp"
              className="hidden"
              onChange={(e) => {
                const file = e.target.files?.[0];
                if (file) handleFile(file);
              }}
            />
          </div>
        </CardContent>
      </Card>

      {/* Search & Count */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div className="relative flex-1 max-w-md">
          <Search className="absolute left-3.5 top-1/2 -translate-y-1/2 h-4 w-4 text-slate-400" />
          <Input
            placeholder="Search by report name or finding..."
            className="pl-10"
            value={searchTerm}
            onChange={(e) => setSearchTerm(e.target.value)}
          />
          {searchTerm && (
            <button
              type="button"
              onClick={() => setSearchTerm("")}
              className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600 cursor-pointer"
              aria-label="Clear search"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          )}
        </div>
        <span className="text-xs font-medium text-slate-500 dark:text-slate-400 tabular-nums">
          {filtered.length} {filtered.length === 1 ? "report" : "reports"}
        </span>
      </div>

      {/* History List */}
      {isLoadingHistory ? (
        <div className="space-y-3">
          <Skeleton className="h-24 w-full" />
          <Skeleton className="h-24 w-full" />
          <Skeleton className="h-24 w-full" />
        </div>
      ) : filtered.length === 0 ? (
        <EmptyState
          icon={FileText}
          title={
            searchTerm
              ? "No matching reports found"
              : "No medical reports uploaded yet"
          }
          description={
            searchTerm
              ? "Try a different keyword or clear the search filter."
              : "Upload your first lab result or diagnostic scan above to start tracking your health records."
          }
          action={
            searchTerm ? (
              <Button
                variant="outline"
                size="sm"
                onClick={() => setSearchTerm("")}
              >
                Clear search
              </Button>
            ) : (
              <Button
                size="sm"
                onClick={() => fileInputRef.current?.click()}
              >
                <Upload className="h-3.5 w-3.5" />
                Upload report
              </Button>
            )
          }
        />
      ) : (
        <div className="space-y-3">
          {filtered.map((report, idx) => (
            <ReportRow
              key={`${report.filename}-${idx}`}
              report={report}
              onDelete={handleDeleteReport}
            />
          ))}
        </div>
      )}

      <ConfirmAlertDialog
        open={deleteTarget !== null}
        title="Delete medical report?"
        description={
          deleteTarget
            ? `Are you sure you want to permanently delete "${deleteTarget}" and its AI analysis?`
            : ""
        }
        confirmLabel="Delete Report"
        variant="destructive"
        isLoading={isDeleting}
        onConfirm={confirmDeleteReport}
        onCancel={() => setDeleteTarget(null)}
      />
    </div>
  );
}
