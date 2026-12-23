"use client";

import React, { useEffect, useRef, useState } from "react";
import Link from "next/link";
import {
  AlertTriangle,
  Calendar,
  Camera,
  CheckCircle2,
  Clock,
  Info,
  MessageSquare,
  RotateCcw,
  ScanLine,
  Upload,
} from "lucide-react";
import { toast } from "sonner";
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
import { formatClinicalDate } from "@/lib/clinical";

interface SkinAnalysisResult {
  condition: string;
  confidence: number;
  severity: "Low" | "Medium" | "High" | string;
  recommendation: string;
}

interface SkinHistoryRecord {
  _id?: string;
  image_url?: string;
  created_at?: string;
  analysis: SkinAnalysisResult | string;
}

function getSeverityBadgeVariant(severity?: string) {
  const s = (severity || "").toLowerCase();
  if (s === "high") return "danger" as const;
  if (s === "medium") return "warning" as const;
  return "success" as const;
}

function formatConfidence(value: number): string {
  if (isNaN(value)) return "—";
  const pct = value <= 1 && value > 0 ? value * 100 : value;
  return `${pct.toFixed(1).replace(/\.0$/, "")}%`;
}

function normalizeConfidencePercent(value: number): number {
  if (isNaN(value)) return 0;
  const pct = value <= 1 && value > 0 ? value * 100 : value;
  return Math.min(100, Math.max(0, pct));
}

async function optimizeSkinUpload(file: File): Promise<File> {
  if (file.size <= 450_000) return file;
  return new Promise((resolve) => {
    const img = new Image();
    const url = URL.createObjectURL(file);
    img.onload = () => {
      URL.revokeObjectURL(url);
      const maxDim = 1600;
      const scale = Math.min(1, maxDim / Math.max(img.width, img.height));
      if (scale >= 1 && file.size <= 900_000) {
        resolve(file);
        return;
      }
      const canvas = document.createElement("canvas");
      canvas.width = Math.max(1, Math.round(img.width * scale));
      canvas.height = Math.max(1, Math.round(img.height * scale));
      const ctx = canvas.getContext("2d");
      if (!ctx) {
        resolve(file);
        return;
      }
      ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
      canvas.toBlob(
        (blob) => {
          if (blob && blob.size < file.size) {
            resolve(new File([blob], file.name.replace(/\.[^.]+$/, ".jpg"), { type: "image/jpeg" }));
          } else {
            resolve(file);
          }
        },
        "image/jpeg",
        0.86
      );
    };
    img.onerror = () => {
      URL.revokeObjectURL(url);
      resolve(file);
    };
    img.src = url;
  });
}

export function SkinAnalysisFeature() {
  const [imagePreview, setImagePreview] = useState<string | null>(null);
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [isAnalyzing, setIsAnalyzing] = useState(false);
  const [result, setResult] = useState<SkinAnalysisResult | null>(null);
  const [history, setHistory] = useState<SkinHistoryRecord[]>([]);
  const [isLoadingHistory, setIsLoadingHistory] = useState(true);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const pollTimerRef = useRef<number | null>(null);
  const isSubmittingRef = useRef(false);
  const isMountedRef = useRef(true);

  const fetchHistory = async () => {
    try {
      const res = await api.get("/skin/history");
      if (isMountedRef.current && res.data?.success) {
        setHistory(res.data.data ?? []);
      }
    } catch {
      // Non-blocking if history fails
    } finally {
      if (isMountedRef.current) setIsLoadingHistory(false);
    }
  };

  useEffect(() => {
    isMountedRef.current = true;
    const initHistory = async () => {
      try {
        const res = await api.get("/skin/history");
        if (isMountedRef.current && res.data?.success) {
          setHistory(res.data.data ?? []);
        }
      } catch {
        // Non-blocking if history fails
      } finally {
        if (isMountedRef.current) setIsLoadingHistory(false);
      }
    };
    initHistory();
    return () => {
      isMountedRef.current = false;
      if (pollTimerRef.current !== null) {
        window.clearTimeout(pollTimerRef.current);
      }
    };
  }, []);

  const handleFile = (file: File) => {
    const allowed = ["image/jpeg", "image/png", "image/webp"];
    if (!allowed.includes(file.type)) {
      toast.error("Please select a valid image file (JPG, PNG, WebP).");
      return;
    }
    if (file.size === 0) {
      toast.error("Selected image file is empty.");
      return;
    }
    if (file.size > 10 * 1024 * 1024) {
      toast.error("Image must be smaller than 10 MB.");
      return;
    }
    setSelectedFile(file);
    const reader = new FileReader();
    reader.onloadend = () => {
      setImagePreview(reader.result as string);
      setResult(null);
    };
    reader.readAsDataURL(file);
  };

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (file) handleFile(file);
  };

  const handleReset = () => {
    setSelectedFile(null);
    setImagePreview(null);
    setResult(null);
    if (fileInputRef.current) fileInputRef.current.value = "";
  };

  const analyzeImage = async () => {
    if (!selectedFile || isSubmittingRef.current) return;
    isSubmittingRef.current = true;
    setIsAnalyzing(true);
    try {
      const optimizedFile = await optimizeSkinUpload(selectedFile);
      const formData = new FormData();
      formData.append("file", optimizedFile);

      const response = await api.post("/skin/analyze-async", formData, {
        headers: {
          "Content-Type": "multipart/form-data",
        },
      });

      if (!response.data?.success) {
        throw new Error(response.data?.message || "Failed to queue skin analysis.");
      }

      const applyResult = (analysisData: SkinAnalysisResult) => {
        if (!isMountedRef.current) return;
        setResult(analysisData);
        toast.success("Skin analysis completed");
        void fetchHistory();
      };

      if (response.data.status === "completed" && response.data.result?.analysis) {
        applyResult(response.data.result.analysis);
        return;
      }

      const jobId: string | undefined = response.data.job_id;
      if (!jobId) {
        throw new Error("Missing background job identifier.");
      }

      const startedAt = Date.now();
      const maxWaitMs = 120_000;
      let consecutiveErrors = 0;

      const pollJob = async (): Promise<void> => {
        if (!isMountedRef.current) return;
        if (Date.now() - startedAt > maxWaitMs) {
          throw new Error("Skin analysis timed out. Please check your history shortly.");
        }
        let job: {
          status?: string;
          result?: { analysis?: SkinAnalysisResult };
          error_message?: string;
        } | undefined;
        try {
          const statusRes = await api.get(`/skin/jobs/${encodeURIComponent(jobId)}`);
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
            pollTimerRef.current = window.setTimeout(() => {
              pollTimerRef.current = null;
              pollJob().then(resolve).catch(reject);
            }, 1500 * consecutiveErrors);
          });
          return;
        }

        if (!isMountedRef.current) return;
        if (!job) {
          throw new Error("Unable to check skin analysis status.");
        }
        if (job.status === "completed" && job.result?.analysis) {
          applyResult(job.result.analysis);
          return;
        }
        if (job.status === "failed") {
          throw new Error(job.error_message || "Failed to analyze image.");
        }

        const nextDelayMs = Date.now() - startedAt < 10_000 ? 900 : 1800;
        await new Promise<void>((resolve, reject) => {
          if (!isMountedRef.current) return resolve();
          pollTimerRef.current = window.setTimeout(() => {
            pollTimerRef.current = null;
            pollJob().then(resolve).catch(reject);
          }, nextDelayMs);
        });
      };

      await pollJob();
    } catch (error) {
      if (isMountedRef.current) {
        const err = error as { response?: { data?: { detail?: string; message?: string } } };
        toast.error(
          err.response?.data?.message ||
            err.response?.data?.detail ||
            (error instanceof Error ? error.message : "An error occurred during skin analysis.")
        );
      }
    } finally {
      isSubmittingRef.current = false;
      if (isMountedRef.current) setIsAnalyzing(false);
    }
  };

  return (
    <div className="max-w-5xl mx-auto space-y-6 pb-10">
      {/* Header */}
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-slate-900 dark:text-slate-50">
          Skin Analysis
        </h1>
        <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">
          Upload a clear, well-lit photograph of a skin concern for preliminary
          AI visual screening and care recommendations.
        </p>
      </div>

      {/* Main Two-Column Screening Workspace */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* Upload & Preview */}
        <Card className="lg:col-span-5">
          <CardHeader className="pb-4 border-b border-slate-100 dark:border-slate-800">
            <CardTitle>Image Capture</CardTitle>
            <CardDescription>
              Select a close-up photo in natural lighting
            </CardDescription>
          </CardHeader>
          <CardContent className="pt-5 space-y-4">
            <div
              onDragOver={(e) => e.preventDefault()}
              onDrop={(e) => {
                e.preventDefault();
                const file = e.dataTransfer.files?.[0];
                if (file) handleFile(file);
              }}
              className="relative aspect-square w-full overflow-hidden rounded-xl border-2 border-dashed border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-950/60 flex items-center justify-center"
            >
              {imagePreview ? (
                <>
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  <img
                    src={imagePreview}
                    alt="Selected skin image preview"
                    className="object-cover w-full h-full"
                  />
                </>
              ) : (
                <div className="p-6 text-center space-y-3">
                  <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-full bg-[#EEF2FF] text-[#4F46E5] dark:bg-indigo-950/60 dark:text-indigo-300">
                    <Camera className="h-6 w-6" />
                  </div>
                  <div>
                    <p className="text-sm font-medium text-slate-900 dark:text-slate-100">
                      Upload skin photograph
                    </p>
                    <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
                      Click or drag an image (JPG, PNG, WebP)
                    </p>
                  </div>
                </div>
              )}

              <input
                ref={fileInputRef}
                type="file"
                accept="image/*"
                className="absolute inset-0 w-full h-full opacity-0 cursor-pointer"
                onChange={handleFileChange}
                aria-label="Upload skin image"
              />
            </div>

            {selectedFile && (
              <div className="flex items-center justify-between text-xs text-slate-500 dark:text-slate-400 px-1">
                <span className="truncate max-w-50">
                  {selectedFile.name}
                </span>
                <button
                  type="button"
                  onClick={handleReset}
                  className="inline-flex items-center gap-1 font-medium text-slate-600 hover:text-slate-900 dark:text-slate-400 dark:hover:text-slate-100 cursor-pointer"
                >
                  <RotateCcw className="h-3 w-3" />
                  Clear
                </button>
              </div>
            )}

            <div className="flex gap-2.5">
              <Button
                type="button"
                variant="outline"
                className="flex-1"
                onClick={() => fileInputRef.current?.click()}
                disabled={isAnalyzing}
              >
                <Upload className="h-4 w-4" />
                {imagePreview ? "Change Photo" : "Choose Photo"}
              </Button>
              <Button
                type="button"
                className="flex-1"
                onClick={analyzeImage}
                disabled={!imagePreview || isAnalyzing}
              >
                <ScanLine className="h-4 w-4" />
                {isAnalyzing ? "Analyzing..." : "Analyze"}
              </Button>
            </div>
          </CardContent>
        </Card>

        {/* Results / Loading / Guidance */}
        <div className="lg:col-span-7 flex flex-col">
          {isAnalyzing ? (
            <Card className="flex-1">
              <CardHeader className="border-b border-slate-100 dark:border-slate-800">
                <CardTitle className="flex items-center gap-2">
                  <span className="h-4 w-4 rounded-full border-2 border-[#2563EB] border-t-transparent animate-spin" />
                  Evaluating Visual Features
                </CardTitle>
                <CardDescription>
                  Comparing surface patterns and generating safe guidance...
                </CardDescription>
              </CardHeader>
              <CardContent className="pt-6 space-y-4">
                <Skeleton className="h-8 w-2/3" />
                <div className="grid grid-cols-2 gap-4">
                  <Skeleton className="h-20 w-full" />
                  <Skeleton className="h-20 w-full" />
                </div>
                <Skeleton className="h-28 w-full" />
              </CardContent>
            </Card>
          ) : result ? (
            <Card className="flex-1 flex flex-col">
              <CardHeader className="pb-4 border-b border-slate-100 dark:border-slate-800">
                <div className="flex items-center justify-between gap-2">
                  <CardTitle className="flex items-center gap-2">
                    <CheckCircle2 className="h-5 w-5 text-emerald-600 dark:text-emerald-400" />
                    Screening Results
                  </CardTitle>
                  <Badge variant={getSeverityBadgeVariant(result.severity)}>
                    Severity: {result.severity}
                  </Badge>
                </div>
                <CardDescription>
                  Preliminary AI visual observation based on your uploaded photo
                </CardDescription>
              </CardHeader>

              <CardContent className="pt-5 space-y-5 flex-1 flex flex-col justify-between">
                <div className="space-y-5">
                  <div>
                    <p className="text-xs font-medium uppercase tracking-wider text-slate-400">
                      Observed Pattern
                    </p>
                    <h2 className="mt-1 text-xl font-semibold text-slate-900 dark:text-slate-50">
                      {result.condition}
                    </h2>
                  </div>

                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                    <div className="dashboard-inner-box p-4">
                      <div className="flex items-center justify-between text-xs text-[#64748B] dark:text-slate-400">
                        <span>Model Confidence</span>
                        <span className="font-semibold text-[#111827] dark:text-slate-100 tabular-nums">
                          {formatConfidence(result.confidence)}
                        </span>
                      </div>
                      <div className="mt-2.5 h-1.5 w-full rounded-full bg-slate-200 dark:bg-slate-800 overflow-hidden">
                        <div
                          className="h-full rounded-full bg-[#10B981]"
                          style={{
                            width: `${normalizeConfidencePercent(
                              result.confidence
                            )}%`,
                          }}
                        />
                      </div>
                    </div>

                    <div className="dashboard-inner-box p-4 flex flex-col justify-center">
                      <span className="text-xs text-[#64748B] dark:text-slate-400">
                        Assessed Severity
                      </span>
                      <span className="mt-1 text-base font-semibold text-[#111827] dark:text-slate-100">
                        {result.severity}
                      </span>
                    </div>
                  </div>

                  <div>
                    <p className="text-xs font-medium uppercase tracking-wider text-[#64748B] mb-2">
                      Clinical Recommendations
                    </p>
                    <div className="dashboard-inner-box border-l-4 border-l-[#10B981] p-4 text-sm leading-relaxed text-[#111827] dark:text-slate-300">
                      {result.recommendation}
                    </div>
                  </div>
                </div>

                <div className="pt-4 border-t border-slate-100 dark:border-slate-800 flex flex-wrap gap-2.5">
                  <Button variant="outline" size="sm" asChild>
                    <Link href="/appointments">
                      <Calendar className="h-3.5 w-3.5" />
                      Book Dermatologist
                    </Link>
                  </Button>
                  <Button variant="ghost" size="sm" asChild>
                    <Link href="/chat">
                      <MessageSquare className="h-3.5 w-3.5" />
                      Discuss with AI Assistant
                    </Link>
                  </Button>
                </div>
              </CardContent>
            </Card>
          ) : (
            <Card className="flex-1 flex flex-col justify-center">
              <CardContent className="p-8 text-center space-y-4">
                <div className="mx-auto flex h-11 w-11 items-center justify-center rounded-lg border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-800 text-slate-500">
                  <Info className="h-5 w-5" />
                </div>
                <div className="space-y-1.5 max-w-md mx-auto">
                  <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
                    Awaiting Image Upload
                  </h2>
                  <p className="text-sm text-slate-500 dark:text-slate-400 leading-relaxed">
                    Select a clear image and click Analyze to view preliminary
                    findings, confidence metrics, and next-step recommendations.
                  </p>
                </div>
                <div className="pt-2 grid grid-cols-1 sm:grid-cols-3 gap-2.5 max-w-lg mx-auto text-left">
                  {[
                    "Use bright, even natural light",
                    "Keep the affected area in sharp focus",
                    "Avoid heavy shadows or filters",
                  ].map((tip) => (
                    <div
                      key={tip}
                      className="rounded-lg border border-slate-200/80 dark:border-slate-800 bg-slate-50/70 dark:bg-slate-900/60 p-3 text-xs text-slate-600 dark:text-slate-400"
                    >
                      {tip}
                    </div>
                  ))}
                </div>
              </CardContent>
            </Card>
          )}
        </div>
      </div>

      {/* Medical Disclaimer */}
      <div className="rounded-xl border border-amber-200/80 dark:border-amber-900/50 bg-amber-50/60 dark:bg-amber-950/20 px-4 py-3 flex items-start gap-3">
        <AlertTriangle className="h-4 w-4 text-amber-700 dark:text-amber-400 shrink-0 mt-0.5" />
        <p className="text-xs sm:text-sm text-amber-900 dark:text-amber-200/90 leading-relaxed">
          <strong>Medical Disclaimer:</strong> Skin analysis provides
          informational screening insights only and is not a substitute for an
          in-person dermatological evaluation or clinical diagnosis.
        </p>
      </div>

      {/* Previous Analysis History */}
      <Card>
        <CardHeader className="pb-4 border-b border-slate-100 dark:border-slate-800">
          <CardTitle>Previous Skin Assessments</CardTitle>
          <CardDescription>
            Historical screening records saved to your account
          </CardDescription>
        </CardHeader>
        <CardContent className="pt-4">
          {isLoadingHistory ? (
            <div className="space-y-3">
              <Skeleton className="h-16 w-full" />
              <Skeleton className="h-16 w-full" />
            </div>
          ) : history.length === 0 ? (
            <EmptyState
              icon={ScanLine}
              title="No previous skin assessments"
              description="Completed skin evaluations will be listed here for longitudinal reference."
            />
          ) : (
            <div className="divide-y divide-slate-100 dark:divide-slate-800">
              {history.map((item, idx) => {
                const parsed: SkinAnalysisResult =
                  typeof item.analysis === "string"
                    ? {
                        condition: "Recorded Observation",
                        confidence: 0,
                        severity: "Medium",
                        recommendation: item.analysis,
                      }
                    : item.analysis;

                return (
                  <div
                    key={item._id || idx}
                    className="py-4 first:pt-1 last:pb-1 flex flex-col sm:flex-row sm:items-start justify-between gap-3"
                  >
                    <div className="space-y-1 min-w-0">
                      <div className="flex items-center gap-2 flex-wrap">
                        <p className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                          {parsed.condition}
                        </p>
                        <Badge variant={getSeverityBadgeVariant(parsed.severity)}>
                          {parsed.severity}
                        </Badge>
                        {parsed.confidence > 0 && (
                          <span className="text-xs text-slate-500 dark:text-slate-400 tabular-nums">
                            {formatConfidence(parsed.confidence)} confidence
                          </span>
                        )}
                      </div>
                      <p className="text-xs sm:text-sm text-slate-600 dark:text-slate-400 leading-relaxed">
                        {parsed.recommendation}
                      </p>
                    </div>
                    {item.created_at && (
                      <span className="text-xs text-slate-400 shrink-0 inline-flex items-center gap-1 tabular-nums">
                        <Clock className="h-3 w-3" />
                        {formatClinicalDate(item.created_at)}
                      </span>
                    )}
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
