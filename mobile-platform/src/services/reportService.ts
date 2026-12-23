import api from "./apiClient";

export interface JobPollOptions {
  pollIntervalMs?: number;
  maxWaitMs?: number;
  onProgress?: (status: string, step?: string, pct?: number) => void;
  signal?: AbortSignal;
}

const DEFAULT_POLL_INTERVAL_MS = 1000;
const DEFAULT_MAX_WAIT_MS = 150_000;
const MAX_TRANSIENT_POLL_ERRORS = 3;

function extractErrorMessage(err: unknown, fallback: string): string {
  const axiosErr = err as {
    response?: { data?: { message?: string; detail?: string } };
    message?: string;
  };
  return (
    axiosErr?.response?.data?.message ||
    axiosErr?.response?.data?.detail ||
    axiosErr?.message ||
    fallback
  );
}

function wait(ms: number, signal?: AbortSignal): Promise<void> {
  return new Promise((resolve, reject) => {
    if (signal?.aborted) {
      reject(new Error("Request cancelled."));
      return;
    }
    const timer = setTimeout(() => {
      signal?.removeEventListener?.("abort", onAbort);
      resolve();
    }, ms);
    const onAbort = () => {
      clearTimeout(timer);
      reject(new Error("Request cancelled."));
    };
    signal?.addEventListener?.("abort", onAbort, { once: true });
  });
}

export async function pollAnalysisJob<T = any>(
  statusPath: string,
  options: JobPollOptions = {}
): Promise<T> {
  const pollIntervalMs = options.pollIntervalMs ?? DEFAULT_POLL_INTERVAL_MS;
  const maxWaitMs = options.maxWaitMs ?? DEFAULT_MAX_WAIT_MS;
  const startedAt = Date.now();
  let consecutiveErrors = 0;

  while (true) {
    if (options.signal?.aborted) {
      throw new Error("Request cancelled.");
    }
    if (Date.now() - startedAt > maxWaitMs) {
      throw new Error("Analysis timed out. Please check your history shortly.");
    }

    let job: any;
    try {
      const statusRes = await api.get(statusPath, { signal: options.signal });
      job = statusRes.data?.data;
      consecutiveErrors = 0;
    } catch (err: unknown) {
      if (options.signal?.aborted) {
        throw new Error("Request cancelled.");
      }
      const status = (err as { response?: { status?: number } })?.response?.status;
      const isTransient = !status || status >= 500 || status === 429;
      consecutiveErrors += 1;
      if (!isTransient || consecutiveErrors > MAX_TRANSIENT_POLL_ERRORS) {
        throw new Error(extractErrorMessage(err, "Failed to check analysis status."));
      }
      await wait(1500 * consecutiveErrors, options.signal);
      continue;
    }

    if (!job) {
      throw new Error("Unable to check analysis status.");
    }

    options.onProgress?.(job.status, job.progress_step, job.progress_pct);

    if (job.status === "completed" && job.result) {
      return job.result as T;
    }
    if (job.status === "failed") {
      throw new Error(job.error_message || "Analysis failed. Please try again.");
    }

    const elapsed = Date.now() - startedAt;
    const delayMs = elapsed < 10_000 ? pollIntervalMs : Math.min(2500, pollIntervalMs * 2);
    await wait(delayMs, options.signal);
  }
}

export const uploadReport = async (
  formData: FormData,
  options: JobPollOptions = {}
) => {
  const response = await api.post("/reports/analyze-async", formData, {
    headers: { "Content-Type": "multipart/form-data" },
    timeout: 60_000,
    signal: options.signal,
  });

  const payload = response.data;
  if (!payload?.success) {
    throw new Error(payload?.message || "Failed to queue report analysis.");
  }

  if (payload.status === "completed" && payload.result) {
    return payload.result;
  }

  const jobId: string | undefined = payload.job_id;
  if (!jobId) {
    throw new Error("Missing background job identifier.");
  }

  options.onProgress?.(payload.status || "queued", payload.progress_step, payload.progress_pct);
  return pollAnalysisJob(`/reports/jobs/${encodeURIComponent(jobId)}`, options);
};