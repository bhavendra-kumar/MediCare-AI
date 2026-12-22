"use client";

import React, { useState, useRef, useEffect, useCallback } from "react";
import {
  AlertTriangle,
  Bot,
  CheckCircle2,
  FileText,
  Globe,
  History,
  Image as ImageIcon,
  Mic,
  MicOff,
  Paperclip,
  Plus,
  Send,
  ShieldAlert,
  Trash2,
  User,
  X,
} from "lucide-react";
import { toast } from "sonner";
import api from "@/services/api";
import { useAuth } from "@/context/AuthContext";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Avatar, AvatarFallback } from "@/components/ui/avatar";
import { ConfirmAlertDialog } from "@/components/ui/alert-dialog";
import {
  SUPPORTED_LANGUAGES,
  getStoredLanguage,
  hasExplicitLanguagePreference,
  setStoredLanguage,
} from "@/lib/clinical";
import { cn } from "@/lib/utils";
import type { ReportRecord } from "@/components/reports/ReportsList";

interface SpeechRecognitionEvent {
  resultIndex: number;
  results: {
    length: number;
    [index: number]: {
      isFinal: boolean;
      [index: number]: {
        transcript: string;
      };
    };
  };
}

interface SpeechRecognitionConstructor {
  new (): SpeechRecognition;
}

interface SpeechRecognition extends EventTarget {
  continuous: boolean;
  interimResults: boolean;
  lang: string;
  onstart: () => void;
  onresult: (event: SpeechRecognitionEvent) => void;
  onerror: (event: Event) => void;
  onend: () => void;
  start: () => void;
  stop: () => void;
}

interface Attachment {
  id: string;
  type: "file" | "image";
  name: string;
  url?: string;
  textContent?: string;
}

interface Message {
  id: string;
  role: "user" | "ai";
  content: string;
  timestamp: string;
  attachments?: Attachment[];
  reportContextName?: string;
}

interface ChatThread {
  id: string;
  title: string;
  updatedAt: string;
  messages: Message[];
}

const SUGGESTED_PROMPTS = [
  "I have had a mild headache and fatigue for two days. What should I monitor?",
  "Can you explain common blood panel markers like LDL, HDL, and HbA1c?",
  "What symptoms suggest I should book an urgent doctor consultation?",
  "How can I prepare questions for my upcoming cardiology check-up?",
];

function renderFormattedMessage(content: string) {
  const paragraphs = content.split("\n");
  return (
    <div className="space-y-2 text-sm leading-relaxed">
      {paragraphs.map((rawLine, idx) => {
        const line = rawLine.trim();
        if (!line) return null;

        const isCritical = line.startsWith("CRITICAL:");
        const isUrgent = line.startsWith("URGENT:");
        const isDisclaimer = line.startsWith("IMPORTANT:");

        if (isCritical || isUrgent) {
          return (
            <div
              key={idx}
              className={cn(
                "rounded-lg border p-3 text-xs font-medium flex items-start gap-2",
                isCritical
                  ? "border-rose-200 bg-rose-50 text-rose-900 dark:border-rose-900/60 dark:bg-rose-950/40 dark:text-rose-200"
                  : "border-amber-200 bg-amber-50 text-amber-900 dark:border-amber-900/60 dark:bg-amber-950/40 dark:text-amber-200"
              )}
            >
              <ShieldAlert className="h-4 w-4 shrink-0 mt-0.5" />
              <span>{line}</span>
            </div>
          );
        }

        if (isDisclaimer) {
          return (
            <p
              key={idx}
              className="pt-2 border-t border-slate-200/80 dark:border-slate-700/80 text-[11px] text-slate-500 dark:text-slate-400"
            >
              {line}
            </p>
          );
        }

        const isBullet = /^[*\-•]\s+/.test(line);
        const cleanText = isBullet ? line.replace(/^[*\-•]\s+/, "") : line;
        const parts = cleanText.split(/(\*\*[^*]+\*\*)/g);
        const formatted = parts.map((part, pIdx) => {
          const boldMatch = part.match(/^\*\*([^*]+)\*\*$/);
          if (boldMatch) {
            return (
              <strong
                key={pIdx}
                className="font-semibold text-slate-900 dark:text-white"
              >
                {boldMatch[1]}
              </strong>
            );
          }
          return <React.Fragment key={pIdx}>{part}</React.Fragment>;
        });

        if (isBullet) {
          return (
            <div key={idx} className="flex items-start gap-2 pl-1">
              <span className="mt-2 h-1.5 w-1.5 rounded-full bg-[#2563EB] dark:bg-blue-400 shrink-0" />
              <span>{formatted}</span>
            </div>
          );
        }

        return <p key={idx}>{formatted}</p>;
      })}
    </div>
  );
}

export function ChatInterface() {
  const { user } = useAuth();
  const storageKey = `medicare_chat_threads_${user?.email || "guest"}`;

  const [threads, setThreads] = useState<ChatThread[]>([]);
  const [activeThreadId, setActiveThreadId] = useState<string | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState<string>(() => {
    if (typeof window !== "undefined") {
      return localStorage.getItem("chat_draft_message") || "";
    }
    return "";
  });
  const [language, setLanguage] = useState<string>(() =>
    getStoredLanguage(user?.email)
  );
  const [isLoading, setIsLoading] = useState(false);
  const [isRecording, setIsRecording] = useState(false);
  const [attachments, setAttachments] = useState<Attachment[]>([]);
  const [reports, setReports] = useState<ReportRecord[]>([]);
  const [selectedReport, setSelectedReport] = useState<ReportRecord | null>(
    null
  );
  const [showReportPicker, setShowReportPicker] = useState(false);
  const [mobileHistoryOpen, setMobileHistoryOpen] = useState(false);

  const messagesEndRef = useRef<HTMLDivElement>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const imageInputRef = useRef<HTMLInputElement>(null);
  const recognitionRef = useRef<SpeechRecognition | null>(null);

  // Hydrate saved local chat threads and prefill ?q= query param if present
  useEffect(() => {
    const timer = setTimeout(() => {
      const searchParams =
        typeof window !== "undefined"
          ? new URLSearchParams(window.location.search)
          : null;
      const qParam = searchParams?.get("q")?.trim();
      const reportParam = searchParams?.get("report");

      try {
        const raw = localStorage.getItem(storageKey);
        if (raw) {
          const parsed: ChatThread[] = JSON.parse(raw);
          setThreads(parsed);
          if (parsed.length > 0 && !qParam && !reportParam) {
            setActiveThreadId(parsed[0].id);
            setMessages(parsed[0].messages);
          }
        }
      } catch {
        // Ignore malformed local storage
      }

      if (qParam) {
        setActiveThreadId(null);
        setMessages([]);
        setInput(qParam);
      }
    }, 0);
    return () => clearTimeout(timer);
  }, [storageKey]);

  const selectReportWithDetails = useCallback(async (rep: ReportRecord | null) => {
    if (!rep) {
      setSelectedReport(null);
      return;
    }
    if (rep.analysis) {
      setSelectedReport(rep);
      return;
    }
    setSelectedReport(rep);
    try {
      const itemRes = await api.get(`/reports/item/${encodeURIComponent(rep.filename)}`);
      if (itemRes.data?.success && itemRes.data.data) {
        const fullRep: ReportRecord = itemRes.data.data;
        setSelectedReport(fullRep);
        setReports((prev) => prev.map((r) => (r.filename === fullRep.filename ? fullRep : r)));
      }
    } catch {
      // Keep filename reference if full fetch fails
    }
  }, []);

  // Fetch user's medical reports for optional clinical context (lightweight summary first)
  useEffect(() => {
    const loadReports = async () => {
      try {
        const res = await api.get("/reports/history?page=1&limit=20&summary_only=true");
        if (res.data?.success) {
          const list: ReportRecord[] = res.data.data ?? [];
          setReports(list);

          if (typeof window !== "undefined") {
            const reportParam = new URLSearchParams(window.location.search).get(
              "report"
            );
            if (reportParam) {
              const matched = list.find(
                (r) => r.filename === decodeURIComponent(reportParam)
              );
              if (matched) {
                void selectReportWithDetails(matched);
                setActiveThreadId(null);
                setMessages([]);
              }
            }
          }
        }
      } catch {
        // Optional context; silently ignore if reports endpoint unavailable
      }
    };
    loadReports();
  }, [selectReportWithDetails]);

  useEffect(() => {
    localStorage.setItem("chat_draft_message", input);
  }, [input]);

  const persistThreads = useCallback(
    (nextThreads: ChatThread[]) => {
      setThreads(nextThreads);
      try {
        localStorage.setItem(storageKey, JSON.stringify(nextThreads.slice(0, 20)));
      } catch {
        // Ignore quota errors
      }
    },
    [storageKey]
  );

  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  };

  useEffect(() => {
    scrollToBottom();
  }, [messages, isLoading]);

  const [pendingLanguage, setPendingLanguage] = useState<{
    code: string;
    label: string;
  } | null>(null);
  const [deleteThreadId, setDeleteThreadId] = useState<string | null>(null);

  const handleLanguageChange = (nextLang: string) => {
    if (nextLang === language) return;
    const label =
      SUPPORTED_LANGUAGES.find((l) => l.code === nextLang)?.label || nextLang;
    setPendingLanguage({ code: nextLang, label });
  };

  const confirmLanguageChange = () => {
    if (!pendingLanguage) return;
    const { code, label } = pendingLanguage;
    setLanguage(code);
    setStoredLanguage(code, user?.email);
    setPendingLanguage(null);
    api.post("/auth/update-language", {
      language: code,
      email: user?.email || undefined,
    })
      .then(() => {
        toast.success(`Assistant language saved (${label})`);
      })
      .catch(() => {
        toast.success(`Assistant language set to ${label} locally`);
      });
  };

  const handleNewChat = () => {
    setActiveThreadId(null);
    setMessages([]);
    setAttachments([]);
    setMobileHistoryOpen(false);
  };

  const handleSelectThread = (thread: ChatThread) => {
    setActiveThreadId(thread.id);
    setMessages(thread.messages);
    setMobileHistoryOpen(false);
  };

  const handleDeleteThread = (id: string, e: React.MouseEvent) => {
    e.stopPropagation();
    setDeleteThreadId(id);
  };

  const confirmDeleteThread = () => {
    if (!deleteThreadId) return;
    const updated = threads.filter((t) => t.id !== deleteThreadId);
    persistThreads(updated);
    if (activeThreadId === deleteThreadId) {
      setActiveThreadId(null);
      setMessages([]);
    }
    setDeleteThreadId(null);
    toast.success("Conversation deleted");
  };

  const toggleRecording = () => {
    if (isRecording) {
      recognitionRef.current?.stop();
      setIsRecording(false);
      return;
    }

    if (
      !("webkitSpeechRecognition" in window || "SpeechRecognition" in window)
    ) {
      toast.error("Speech recognition is not supported in this browser.");
      return;
    }

    const SpeechRecognition =
      (
        window as unknown as {
          SpeechRecognition: SpeechRecognitionConstructor;
        }
      ).SpeechRecognition ||
      (
        window as unknown as {
          webkitSpeechRecognition: SpeechRecognitionConstructor;
        }
      ).webkitSpeechRecognition;

    const recognition = new SpeechRecognition();
    recognitionRef.current = recognition;
    recognition.continuous = false;
    recognition.interimResults = true;
    const voiceLangMap: Record<string, string> = {
      en: "en-US",
      hi: "hi-IN",
      te: "te-IN",
      ta: "ta-IN",
      ml: "ml-IN",
      kn: "kn-IN",
      bn: "bn-IN",
      mr: "mr-IN",
    };
    recognition.lang = voiceLangMap[language] || "en-US";
    recognition.onstart = () => setIsRecording(true);

    let startTranscript = input;
    if (startTranscript && !startTranscript.endsWith(" ")) {
      startTranscript += " ";
    }

    recognition.onresult = (event: SpeechRecognitionEvent) => {
      let interimTranscript = "";
      for (let i = event.resultIndex; i < event.results.length; ++i) {
        if (event.results[i].isFinal) {
          startTranscript += event.results[i][0].transcript + " ";
          setInput(startTranscript);
        } else {
          interimTranscript += event.results[i][0].transcript;
          setInput(startTranscript + interimTranscript);
        }
      }
    };

    recognition.onerror = () => setIsRecording(false);
    recognition.onend = () => setIsRecording(false);
    recognition.start();
  };

  const handleFileUpload = (
    e: React.ChangeEvent<HTMLInputElement>,
    type: "file" | "image"
  ) => {
    const file = e.target.files?.[0];
    if (!file) return;

    const baseAttachment: Attachment = {
      id: Date.now().toString(),
      type,
      name: file.name,
      url: type === "image" ? URL.createObjectURL(file) : undefined,
    };

    if (type === "file" && file.type === "text/plain") {
      const reader = new FileReader();
      reader.onload = () => {
        setAttachments((prev) => [
          ...prev,
          {
            ...baseAttachment,
            textContent:
              typeof reader.result === "string"
                ? reader.result.slice(0, 2000)
                : undefined,
          },
        ]);
      };
      reader.readAsText(file);
    } else {
      setAttachments((prev) => [...prev, baseAttachment]);
    }
    e.target.value = "";
  };

  const removeAttachment = (id: string) => {
    setAttachments((prev) => prev.filter((a) => a.id !== id));
  };

  const sendMessage = async (overrideText?: string) => {
    const messageContent = (overrideText ?? input).trim();
    if (!messageContent && attachments.length === 0) return;

    const displayContent =
      messageContent ||
      `Shared ${attachments.map((a) => a.name).join(", ")}`;

    const userMessage: Message = {
      id: Date.now().toString(),
      role: "user",
      content: displayContent,
      timestamp: new Date().toLocaleTimeString([], {
        hour: "2-digit",
        minute: "2-digit",
      }),
      attachments: attachments.length > 0 ? [...attachments] : undefined,
      reportContextName: selectedReport?.filename,
    };

    const nextMessages = [...messages, userMessage];
    setMessages(nextMessages);
    if (!overrideText) setInput("");
    const currentAttachments = [...attachments];
    setAttachments([]);
    setIsLoading(true);

    // Build payload message preserving backend /ai/chat contract
    let payloadMessage = messageContent || "Please review the attached file details.";
    const textAttachmentNotes = currentAttachments
      .filter((a) => a.textContent)
      .map((a) => `[Attached Text - ${a.name}]:\n${a.textContent}`)
      .join("\n\n");

    const contextSections: string[] = [];
    if (selectedReport?.analysis) {
      contextSections.push(
        `[Medical Report Context - ${selectedReport.filename}]:\n${selectedReport.analysis.slice(
          0,
          2500
        )}`
      );
    }
    if (textAttachmentNotes) {
      contextSections.push(textAttachmentNotes);
    } else if (currentAttachments.length > 0 && !selectedReport) {
      contextSections.push(
        `[User attached files: ${currentAttachments
          .map((a) => a.name)
          .join(", ")}. Note: if this is an image or PDF report needing OCR extraction, recommend using the Medical Reports or Skin Analysis tool.]`
      );
    }

    if (contextSections.length > 0) {
      payloadMessage = `${contextSections.join("\n\n")}\n\nPatient Question:\n${payloadMessage}`;
    }

    const threadId = activeThreadId || `thread_${Date.now()}`;
    const threadTitle =
      messages.length === 0
        ? displayContent.slice(0, 42) + (displayContent.length > 42 ? "…" : "")
        : threads.find((t) => t.id === threadId)?.title ||
          displayContent.slice(0, 42);

    try {
      const response = await api.post("/ai/chat", {
        user_id: user?.email || user?.id || "demo-user",
        message: payloadMessage,
        ...(hasExplicitLanguagePreference(user?.email) ? { language } : {}),
      });

      if (response.data && response.data.success) {
        const aiMessage: Message = {
          id: (Date.now() + 1).toString(),
          role: "ai",
          content: response.data.response,
          timestamp: new Date().toLocaleTimeString([], {
            hour: "2-digit",
            minute: "2-digit",
          }),
        };

        const updatedMessages = [...nextMessages, aiMessage];
        setMessages(updatedMessages);
        setActiveThreadId(threadId);

        const updatedThreads = [
          {
            id: threadId,
            title: threadTitle,
            updatedAt: new Date().toISOString(),
            messages: updatedMessages,
          },
          ...threads.filter((t) => t.id !== threadId),
        ];
        persistThreads(updatedThreads);
      } else {
        toast.error("Failed to get response from AI Assistant.");
      }
    } catch (error) {
      const err = error as { response?: { data?: { detail?: string } } };
      toast.error(
        err.response?.data?.detail ||
          "Could not reach the AI Medical Assistant. Please try again."
      );
    } finally {
      setIsLoading(false);
    }
  };

  const handleFormSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    sendMessage();
  };

  const threadListContent = (
    <div className="flex flex-col h-full">
      <div className="p-3.5 border-b border-slate-200 dark:border-slate-800">
        <Button
          onClick={handleNewChat}
          variant="outline"
          className="w-full justify-start"
          size="sm"
        >
          <Plus className="h-4 w-4 text-[#2563EB] dark:text-blue-400" />
          New Conversation
        </Button>
      </div>

      <div className="flex-1 overflow-y-auto p-3 space-y-1">
        <p className="px-2 py-1 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
          Conversations
        </p>
        {threads.length === 0 ? (
          <p className="px-2 py-4 text-xs text-slate-500 dark:text-slate-400 leading-relaxed">
            Your conversation threads appear here as you chat with MediCare AI.
          </p>
        ) : (
          threads.map((thread) => {
            const isActive = thread.id === activeThreadId;
            return (
              <div
                key={thread.id}
                onClick={() => handleSelectThread(thread)}
                className={cn(
                  "group flex items-center justify-between gap-2 rounded-xl px-3 py-2 text-xs font-medium cursor-pointer transition-colors",
                  isActive
                    ? "bg-[#EFF6FF] text-[#1D4ED8] border border-[#BFDBFE] dark:bg-blue-950/60 dark:text-blue-200 dark:border-blue-800/60"
                    : "text-[#64748B] hover:bg-[#F1F5F9] hover:text-[#111827] dark:text-slate-400 dark:hover:bg-slate-800/70"
                )}
              >
                <span className="truncate flex-1">{thread.title}</span>
                <button
                  type="button"
                  onClick={(e) => handleDeleteThread(thread.id, e)}
                  className="opacity-0 group-hover:opacity-100 p-1 rounded text-slate-400 hover:text-rose-600 transition-opacity cursor-pointer"
                  aria-label="Delete conversation"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
            );
          })
        )}
      </div>
    </div>
  );

  return (
    <div className="flex flex-1 min-h-0 w-full dashboard-canvas relative">
      {/* Desktop Conversation Sidebar */}
      <aside className="hidden md:flex md:w-64 lg:w-72 flex-col border-r border-[#CBD5E1] dark:border-slate-800 bg-white dark:bg-[#0f172a] shrink-0">
        {threadListContent}
      </aside>

      {/* Mobile History Sheet */}
      {mobileHistoryOpen && (
        <div className="md:hidden fixed inset-0 z-50 flex">
          <div
            className="fixed inset-0 bg-slate-900/40"
            onClick={() => setMobileHistoryOpen(false)}
          />
          <aside className="relative z-10 w-72 max-w-[85vw] bg-white dark:bg-[#0f172a] h-full border-r border-slate-200 dark:border-slate-800 flex flex-col">
            <div className="h-14 flex items-center justify-between px-4 border-b border-slate-200 dark:border-slate-800">
              <span className="text-sm font-semibold">Chat History</span>
              <Button
                variant="ghost"
                size="icon"
                onClick={() => setMobileHistoryOpen(false)}
              >
                <X className="h-4 w-4" />
              </Button>
            </div>
            <div className="flex-1 overflow-hidden">{threadListContent}</div>
          </aside>
        </div>
      )}

      {/* Main Conversation Area */}
      <div className="flex-1 flex flex-col min-w-0 min-h-0">
        {/* Chat Sub-header */}
        <div className="h-14 shrink-0 border-b border-[#CBD5E1] dark:border-slate-800 bg-white/95 dark:bg-[#0f172a] px-4 sm:px-6 flex items-center justify-between gap-3">
          <div className="flex items-center gap-3 min-w-0">
            <Button
              variant="ghost"
              size="icon"
              className="md:hidden shrink-0"
              onClick={() => setMobileHistoryOpen(true)}
              aria-label="Open chat history"
            >
              <History className="h-4 w-4" />
            </Button>
            <div className="flex h-8.5 w-8.5 shrink-0 items-center justify-center rounded-full bg-[#EEF2FF] text-[#4F46E5] dark:bg-indigo-950/60 dark:text-indigo-300">
              <Bot className="h-4 w-4" />
            </div>
            <div className="min-w-0">
              <div className="flex items-center gap-2">
                <h1 className="font-display text-sm font-semibold text-[#111827] dark:text-slate-100 truncate">
                  MediCare AI Assistant
                </h1>
                <span className="inline-flex items-center gap-1 text-[11px] font-medium text-[#059669] dark:text-emerald-400">
                  <span className="h-1.5 w-1.5 rounded-full bg-[#10B981]" />
                  Ready
                </span>
              </div>
              <p className="text-[11px] text-[#64748B] dark:text-slate-400 truncate">
                Powered by Gemini medical guidance &amp; safety triage
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2 shrink-0">
            <div className="hidden sm:flex items-center gap-1.5 rounded-full border border-[#CBD5E1] dark:border-slate-800 bg-[#F1F5F9] dark:bg-slate-900 px-3 py-1">
              <Globe className="h-3.5 w-3.5 text-slate-400" />
              <select
                aria-label="Assistant language"
                value={language}
                onChange={(e) => handleLanguageChange(e.target.value)}
                className="bg-transparent text-xs font-medium text-slate-700 dark:text-slate-200 focus:outline-none cursor-pointer"
              >
                {SUPPORTED_LANGUAGES.map((l) => (
                  <option
                    key={l.code}
                    value={l.code}
                    className="bg-white dark:bg-slate-900"
                  >
                    {l.label}
                  </option>
                ))}
              </select>
            </div>
            <Button
              variant="outline"
              size="sm"
              className="md:hidden"
              onClick={handleNewChat}
            >
              <Plus className="h-3.5 w-3.5" />
              New
            </Button>
          </div>
        </div>

        {/* Messages Scroll Pane */}
        <div className="flex-1 overflow-y-auto px-4 py-6 sm:px-6 lg:px-10">
          <div className="mx-auto max-w-3xl space-y-6">
            {messages.length === 0 ? (
              <div className="py-8 sm:py-12 space-y-8">
                <div className="text-center max-w-lg mx-auto space-y-3">
                  <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-full bg-[#EEF2FF] text-[#4F46E5] dark:bg-indigo-950/60 dark:text-indigo-300 border border-[#C7D2FE] dark:border-indigo-800">
                    <Bot className="h-6 w-6" />
                  </div>
                  <h2 className="font-display text-xl font-bold tracking-tight text-[#111827] dark:text-slate-100">
                    How can I help with your health today?
                  </h2>
                  <p className="text-sm text-[#64748B] dark:text-slate-400 leading-relaxed">
                    Describe symptoms, ask about terminology in your lab
                    reports, or attach a report from your history for context.
                  </p>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  {SUGGESTED_PROMPTS.map((prompt, i) => (
                    <button
                      key={i}
                      type="button"
                      onClick={() => setInput(prompt)}
                      className="dashboard-card text-left p-4 text-xs sm:text-sm text-[#111827] dark:text-slate-200 hover:border-[#2563EB]/60 transition-all cursor-pointer"
                    >
                      {prompt}
                    </button>
                  ))}
                </div>
              </div>
            ) : (
              messages.map((msg) => {
                const isUser = msg.role === "user";
                return (
                  <div
                    key={msg.id}
                    className={cn(
                      "flex gap-3 sm:gap-4",
                      isUser ? "flex-row-reverse" : "flex-row"
                    )}
                  >
                    <Avatar className="h-8 w-8 shrink-0 border border-slate-200 dark:border-slate-800 mt-0.5">
                      {isUser ? (
                        <AvatarFallback className="bg-slate-100 text-slate-700 dark:bg-slate-800 dark:text-slate-300">
                          <User className="h-4 w-4" />
                        </AvatarFallback>
                      ) : (
                        <AvatarFallback className="bg-[#EEF2FF] text-[#4F46E5] dark:bg-indigo-950 dark:text-indigo-300">
                          <Bot className="h-4 w-4" />
                        </AvatarFallback>
                      )}
                    </Avatar>

                    <div
                      className={cn(
                        "flex flex-col gap-1.5 max-w-[85%] sm:max-w-[78%]",
                        isUser ? "items-end" : "items-start"
                      )}
                    >
                      {msg.reportContextName && (
                        <Badge variant="teal" className="text-[11px]">
                          <FileText className="h-3 w-3" />
                          Report context: {msg.reportContextName}
                        </Badge>
                      )}

                      {msg.attachments && msg.attachments.length > 0 && (
                        <div className="flex flex-wrap gap-2 justify-end">
                          {msg.attachments.map((att) => (
                            <div
                              key={att.id}
                              className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 overflow-hidden max-w-48"
                            >
                              {att.type === "image" && att.url ? (
                                <>
                                  {/* eslint-disable-next-line @next/next/no-img-element */}
                                  <img
                                    src={att.url}
                                    alt={att.name}
                                    className="w-full h-auto max-h-32 object-cover"
                                  />
                                </>
                              ) : (
                                <div className="flex items-center gap-2 px-3 py-2 text-xs text-slate-700 dark:text-slate-300">
                                  <FileText className="h-4 w-4 text-[#2563EB] shrink-0" />
                                  <span className="truncate">{att.name}</span>
                                </div>
                              )}
                            </div>
                          ))}
                        </div>
                      )}

                      <div
                        className={cn(
                          "rounded-2xl px-4 py-3",
                          isUser
                            ? "bg-[#0F172A] text-white dark:bg-[#2563EB] rounded-tr-sm shadow-xs"
                            : "dashboard-card text-[#111827] dark:text-slate-200 rounded-tl-sm"
                        )}
                      >
                        {isUser ? (
                          <p className="text-sm leading-relaxed whitespace-pre-wrap">
                            {msg.content}
                          </p>
                        ) : (
                          renderFormattedMessage(msg.content)
                        )}
                      </div>

                      <span className="text-[10px] text-slate-400 px-1 tabular-nums">
                        {msg.timestamp}
                      </span>
                    </div>
                  </div>
                );
              })
            )}

            {isLoading && (
              <div className="flex gap-3 sm:gap-4">
                <Avatar className="h-8 w-8 shrink-0 border border-[#CBD5E1] dark:border-slate-800">
                  <AvatarFallback className="bg-[#EEF2FF] text-[#4F46E5] dark:bg-indigo-950 dark:text-indigo-300">
                    <Bot className="h-4 w-4" />
                  </AvatarFallback>
                </Avatar>
                <div className="dashboard-card rounded-tl-sm px-4 py-3 flex items-center gap-2.5 text-xs text-[#64748B]">
                  <span className="h-3.5 w-3.5 rounded-full border-2 border-[#2563EB] border-t-transparent animate-spin" />
                  Reviewing symptoms and clinical guidance...
                </div>
              </div>
            )}

            <div ref={messagesEndRef} />
          </div>
        </div>

        {/* Input Composer */}
        <div className="shrink-0 border-t border-[#CBD5E1] dark:border-slate-800 bg-white/95 dark:bg-[#0f172a] px-4 py-3 sm:px-6">
          <div className="mx-auto max-w-3xl space-y-2.5">
            {/* Context & Attachment Bar */}
            {(selectedReport || attachments.length > 0 || showReportPicker) && (
              <div className="space-y-2">
                {showReportPicker && (
                  <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-900 p-3 space-y-2">
                    <div className="flex items-center justify-between">
                      <span className="text-xs font-semibold text-slate-700 dark:text-slate-300">
                        Select a medical report to include as context
                      </span>
                      <button
                        type="button"
                        onClick={() => setShowReportPicker(false)}
                        className="text-slate-400 hover:text-slate-600 cursor-pointer"
                      >
                        <X className="h-4 w-4" />
                      </button>
                    </div>
                    {reports.length === 0 ? (
                      <p className="text-xs text-slate-500">
                        No analyzed reports found in your history yet.
                      </p>
                    ) : (
                      <div className="flex flex-wrap gap-1.5 max-h-28 overflow-y-auto">
                        {reports.map((rep, idx) => {
                          const active =
                            selectedReport?.filename === rep.filename;
                          return (
                            <button
                              key={`${rep.filename}-${idx}`}
                              type="button"
                              onClick={() => {
                                void selectReportWithDetails(active ? null : rep);
                                setShowReportPicker(false);
                              }}
                              className={cn(
                                "inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-xs font-medium cursor-pointer",
                                active
                                  ? "ios-glass-base ios-glass-primary"
                                  : "ios-glass-base ios-glass-light"
                              )}
                            >
                              <FileText className="h-3 w-3" />
                              <span className="max-w-45 truncate">
                                {rep.filename}
                              </span>
                              {active && <CheckCircle2 className="h-3 w-3" />}
                            </button>
                          );
                        })}
                      </div>
                    )}
                  </div>
                )}

                {(selectedReport || attachments.length > 0) && (
                  <div className="flex flex-wrap items-center gap-2">
                    {selectedReport && (
                      <span className="inline-flex items-center gap-1.5 rounded-full border border-[#BFDBFE] dark:border-blue-800 bg-[#EFF6FF] dark:bg-blue-950/60 px-3 py-1 text-xs font-medium text-[#1D4ED8] dark:text-blue-300">
                        <FileText className="h-3.5 w-3.5" />
                        Context: {selectedReport.filename}
                        <button
                          type="button"
                          onClick={() => setSelectedReport(null)}
                          className="ml-1 hover:text-[#111827] cursor-pointer"
                          aria-label="Remove report context"
                        >
                          <X className="h-3 w-3" />
                        </button>
                      </span>
                    )}

                    {attachments.map((att) => (
                      <span
                        key={att.id}
                        className="inline-flex items-center gap-1.5 rounded-full border border-[#CBD5E1] dark:border-slate-700 bg-[#F1F5F9] dark:bg-slate-800 px-3 py-1 text-xs text-[#111827] dark:text-slate-300"
                      >
                        {att.type === "image" ? (
                          <ImageIcon className="h-3.5 w-3.5 text-[#4F46E5]" />
                        ) : (
                          <FileText className="h-3.5 w-3.5 text-[#4F46E5]" />
                        )}
                        <span className="max-w-40 truncate">
                          {att.name}
                        </span>
                        <button
                          type="button"
                          onClick={() => removeAttachment(att.id)}
                          className="ml-1 text-slate-400 hover:text-rose-600 cursor-pointer"
                          aria-label={`Remove ${att.name}`}
                        >
                          <X className="h-3 w-3" />
                        </button>
                      </span>
                    ))}
                  </div>
                )}
              </div>
            )}

            <form
              onSubmit={handleFormSubmit}
              className="dashboard-inner-box flex items-end gap-2 p-2 focus-within:border-[#2563EB] focus-within:ring-2 focus-within:ring-[#2563EB]/20 transition-all"
            >
              <input
                type="file"
                ref={fileInputRef}
                className="hidden"
                onChange={(e) => handleFileUpload(e, "file")}
                accept=".pdf,.doc,.docx,.txt"
              />
              <input
                type="file"
                ref={imageInputRef}
                className="hidden"
                onChange={(e) => handleFileUpload(e, "image")}
                accept="image/*"
              />

              <div className="flex items-center gap-0.5 shrink-0">
                <Button
                  type="button"
                  variant="ghost"
                  size="icon"
                  onClick={() => setShowReportPicker((v) => !v)}
                  title="Attach analyzed report context"
                  aria-label="Attach analyzed report context"
                  className={cn(
                    "h-9 w-9",
                    (showReportPicker || selectedReport) &&
                      "text-[#2563EB] bg-[#EFF6FF] dark:bg-blue-950/60 dark:text-blue-400"
                  )}
                >
                  <FileText className="h-4 w-4" />
                </Button>
                <Button
                  type="button"
                  variant="ghost"
                  size="icon"
                  onClick={() => fileInputRef.current?.click()}
                  title="Attach document"
                  aria-label="Attach document"
                  className="h-9 w-9"
                >
                  <Paperclip className="h-4 w-4" />
                </Button>
                <Button
                  type="button"
                  variant="ghost"
                  size="icon"
                  onClick={() => imageInputRef.current?.click()}
                  title="Upload image"
                  aria-label="Upload image"
                  className="h-9 w-9"
                >
                  <ImageIcon className="h-4 w-4" />
                </Button>
              </div>

              <input
                type="text"
                value={input}
                onChange={(e) => setInput(e.target.value)}
                placeholder={
                  isRecording
                    ? "Listening..."
                    : "Describe symptoms or ask about your report..."
                }
                disabled={isLoading}
                className="flex-1 min-w-0 bg-transparent px-2 py-2 text-sm text-slate-900 dark:text-slate-100 placeholder:text-slate-400 focus:outline-none"
              />

              <div className="flex items-center gap-1 shrink-0">
                <Button
                  type="button"
                  variant="ghost"
                  size="icon"
                  onClick={toggleRecording}
                  title={isRecording ? "Stop recording" : "Voice input"}
                  aria-label={isRecording ? "Stop recording" : "Voice input"}
                  className={cn(
                    "h-9 w-9",
                    isRecording &&
                      "bg-rose-50 text-rose-600 hover:bg-rose-100 dark:bg-rose-950/50 dark:text-rose-400"
                  )}
                >
                  {isRecording ? (
                    <MicOff className="h-4 w-4" />
                  ) : (
                    <Mic className="h-4 w-4" />
                  )}
                </Button>

                <Button
                  type="submit"
                  size="icon"
                  disabled={
                    isLoading || (!input.trim() && attachments.length === 0)
                  }
                  aria-label="Send message"
                  className="h-9 w-9"
                >
                  <Send className="h-4 w-4" />
                </Button>
              </div>
            </form>

            <div className="flex items-center justify-center gap-1.5 text-[11px] text-slate-400 dark:text-slate-500">
              <AlertTriangle className="h-3 w-3 shrink-0" />
              <span>
                For informational guidance only. Seek immediate emergency care
                for severe or life-threatening symptoms.
              </span>
            </div>
          </div>
        </div>
      </div>

      <ConfirmAlertDialog
        open={deleteThreadId !== null}
        title="Delete conversation?"
        description="Are you sure you want to delete this conversation thread from your chat history?"
        confirmLabel="Delete Conversation"
        variant="destructive"
        onConfirm={confirmDeleteThread}
        onCancel={() => setDeleteThreadId(null)}
      />

      <ConfirmAlertDialog
        open={pendingLanguage !== null}
        title="Save assistant language?"
        description={
          pendingLanguage
            ? `Switch AI assistant language to ${pendingLanguage.label}?`
            : ""
        }
        confirmLabel="Save Language"
        onConfirm={confirmLanguageChange}
        onCancel={() => setPendingLanguage(null)}
      />
    </div>
  );
}
