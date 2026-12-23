export const ENDPOINTS = {

  AUTH: {
    LOGIN: "/auth/login",
    SIGNUP: "/auth/signup",
    PROFILE: "/auth/profile",
  },

  AI: {
    CHAT: "/ai/chat",
  },

  REPORTS: {
    ANALYZE: "/reports/analyze",
    ANALYZE_ASYNC: "/reports/analyze-async",
    JOB_STATUS: (jobId: string) => `/reports/jobs/${encodeURIComponent(jobId)}`,
    HISTORY: "/reports/history",
  },

  SKIN: {
    ANALYZE: "/skin/analyze",
    ANALYZE_ASYNC: "/skin/analyze-async",
    JOB_STATUS: (jobId: string) => `/skin/jobs/${encodeURIComponent(jobId)}`,
    HISTORY: "/skin/history",
  },

  APPOINTMENTS: {
    LIST: "/appointments",
    BOOK: "/appointments/book",
  },

  NOTIFICATIONS: {
    LIST: "/notifications",
  },

  DASHBOARD: {
    HEALTH_SCORE: "/dashboard/health-score",
    TIMELINE: "/dashboard/timeline",
  },
};