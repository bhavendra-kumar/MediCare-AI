import axios from "axios";
import { getStoredLanguage, hasExplicitLanguagePreference } from "@/lib/clinical";

// Next.js public env var (replaces import.meta.env.VITE_API_URL)
const baseURL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

const api = axios.create({
  baseURL,
  headers: {
    "Content-Type": "application/json",
  },
});

// Request interceptor for API calls
api.interceptors.request.use(
  (config) => {
    const token = localStorage.getItem("token");
    if (token) {
      config.headers.Authorization = `Bearer ${token}`;
    }
    try {
      const rawUser = localStorage.getItem("user");
      const userEmail = rawUser ? JSON.parse(rawUser)?.email : undefined;
      if (hasExplicitLanguagePreference(userEmail)) {
        config.headers["X-User-Language"] = getStoredLanguage(userEmail);
      }
    } catch {
      if (hasExplicitLanguagePreference()) {
        config.headers["X-User-Language"] = getStoredLanguage();
      }
    }
    return config;
  },
  (error) => {
    return Promise.reject(error);
  }
);

// Response interceptor for API calls
api.interceptors.response.use(
  (response) => {
    return response;
  },
  async (error) => {
    const originalRequest = error.config;
    if (error.response?.status === 401 && !originalRequest._retry) {
      // Auto logout on 401
      localStorage.removeItem("token");
      localStorage.removeItem("user");
      window.dispatchEvent(new Event("auth-unauthorized"));
    }
    return Promise.reject(error);
  }
);

export default api;
