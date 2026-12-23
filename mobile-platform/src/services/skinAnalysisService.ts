import api from "./apiClient";
import { JobPollOptions, pollAnalysisJob } from "./reportService";

export const analyzeSkin = async (
  formData: FormData,
  options: JobPollOptions = {}
) => {
  const response = await api.post("/skin/analyze-async", formData, {
    headers: { "Content-Type": "multipart/form-data" },
    timeout: 60_000,
    signal: options.signal,
  });

  const payload = response.data;
  if (!payload?.success) {
    throw new Error(payload?.message || "Failed to queue skin analysis.");
  }

  if (payload.status === "completed" && payload.result) {
    return payload.result;
  }

  const jobId: string | undefined = payload.job_id;
  if (!jobId) {
    throw new Error("Missing background job identifier.");
  }

  options.onProgress?.(payload.status || "queued", payload.progress_step, payload.progress_pct);
  return pollAnalysisJob(`/skin/jobs/${encodeURIComponent(jobId)}`, options);
};