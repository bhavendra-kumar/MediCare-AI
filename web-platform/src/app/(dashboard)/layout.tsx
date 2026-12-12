"use client";

import React, { useRef, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { toast } from "sonner";
import {
  Bell,
  Bot,
  Calendar,
  ChevronDown,
  FileText,
  LayoutDashboard,
  LineChart,
  LogOut,
  Menu,
  MessageSquare,
  PanelLeftClose,
  PanelLeftOpen,
  ScanLine,
  Search,
  Send,
  Settings,
  User as UserIcon,
  X,
} from "lucide-react";
import { useAuth } from "@/context/AuthContext";
import ProtectedRoute from "@/components/ProtectedRoute";
import { BrandLogo } from "@/components/ui/brand-logo";
import { ConfirmAlertDialog } from "@/components/ui/alert-dialog";
import { Avatar, AvatarFallback, AvatarImage } from "@/components/ui/avatar";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { cn } from "@/lib/utils";

interface NavItem {
  name: string;
  href: string;
  icon: React.ComponentType<{ className?: string }>;
}

const primaryNavigation: NavItem[] = [
  { name: "Health Overview", href: "/dashboard", icon: LayoutDashboard },
  { name: "Insights", href: "/health-insights", icon: LineChart },
  { name: "Report Analysis", href: "/reports", icon: FileText },
  { name: "Consultations", href: "/appointments", icon: Calendar },
  { name: "Account", href: "/profile", icon: UserIcon },
];

const secondaryNavigation: NavItem[] = [
  { name: "AI Assistant", href: "/chat", icon: MessageSquare },
  { name: "Skin Analysis", href: "/skin-analysis", icon: ScanLine },
  { name: "Notifications", href: "/notifications", icon: Bell },
  { name: "Settings", href: "/settings", icon: Settings },
];

const routeTitles: { match: string; title: string }[] = [
  { match: "/dashboard", title: "Health Overview" },
  { match: "/health-insights", title: "Insights" },
  { match: "/chat", title: "AI Clinical Copilot" },
  { match: "/reports/", title: "Report Details" },
  { match: "/reports", title: "Report Analysis" },
  { match: "/skin-analysis", title: "Skin Analysis" },
  { match: "/appointments", title: "Consultations" },
  { match: "/notifications", title: "Notifications" },
  { match: "/profile", title: "Account" },
  { match: "/settings", title: "Settings" },
];

const quickJumpItems = [
  { label: "Ask AI Assistant about symptoms", href: "/chat", icon: MessageSquare },
  { label: "Upload & review lab reports", href: "/reports", icon: FileText },
  { label: "Run AI skin assessment", href: "/skin-analysis", icon: ScanLine },
  { label: "Schedule doctor consultation", href: "/appointments", icon: Calendar },
  { label: "View health insights", href: "/health-insights", icon: LineChart },
];

export default function DashboardLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  const { user, logout } = useAuth();
  const [logoutConfirmOpen, setLogoutConfirmOpen] = useState(false);
  const handleSignOut = () => {
    setLogoutConfirmOpen(true);
  };
  const confirmSignOut = () => {
    setLogoutConfirmOpen(false);
    toast.success("Signed out successfully");
    logout();
  };
  const [sidebarOpen, setSidebarOpen] = useState(true);
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [searchQuery, setSearchQuery] = useState("");
  const [searchFocused, setSearchFocused] = useState(false);
  const [aiOverlayOpen, setAiOverlayOpen] = useState(false);
  const [aiOverlayPrompt, setAiOverlayPrompt] = useState("");
  const searchInputRef = useRef<HTMLInputElement>(null);
  const pathname = usePathname();
  const router = useRouter();

  const isChatRoute = pathname.startsWith("/chat");
  const currentTitle =
    routeTitles.find((r) => pathname.startsWith(r.match))?.title ||
    "Health Overview";

  const userInitials = (user?.name || "U")
    .split(" ")
    .filter(Boolean)
    .map((p) => p[0])
    .join("")
    .slice(0, 2)
    .toUpperCase();

  const handleSearchSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const q = searchQuery.trim();
    if (!q) return;
    setSearchFocused(false);
    setSearchQuery("");
    router.push(`/chat?q=${encodeURIComponent(q)}`);
  };

  const handleAiOverlaySubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const q = aiOverlayPrompt.trim();
    setAiOverlayOpen(false);
    setAiOverlayPrompt("");
    router.push(q ? `/chat?q=${encodeURIComponent(q)}` : "/chat");
  };

  const filteredJumpItems = quickJumpItems.filter(
    (item) =>
      !searchQuery.trim() ||
      item.label.toLowerCase().includes(searchQuery.toLowerCase())
  );

  const renderNavLink = (item: NavItem, onNavigate?: () => void) => {
    const isActive =
      pathname === item.href ||
      (item.href !== "/dashboard" && pathname.startsWith(`${item.href}/`));
    return (
      <Link
        key={item.href}
        href={item.href}
        onClick={onNavigate}
        className={cn(
          "relative flex items-center gap-3 rounded-xl px-3.5 py-2.5 text-sm font-medium transition-all duration-150",
          isActive
            ? "ios-glass-sidebar-active text-white"
            : "text-[#94A3B8] hover:bg-white/6 hover:text-white border border-transparent"
        )}
      >
        <item.icon
          className={cn(
            "h-4.5 w-4.5 shrink-0",
            isActive ? "text-white" : "text-[#94A3B8]"
          )}
        />
        <span>{item.name}</span>
      </Link>
    );
  };

  const renderSidebarProfile = (onNavigate?: () => void) => (
    <div className="p-4 border-t border-white/10">
      <div className="flex items-center gap-3 rounded-2xl bg-[#1E293B]/70 backdrop-blur-md border border-white/10 shadow-[inset_0_1px_0_rgba(255,255,255,0.08)] p-3">
        <Link
          href="/profile"
          onClick={onNavigate}
          className="flex items-center gap-3 min-w-0 flex-1 group"
        >
          <Avatar className="h-9 w-9 border border-[#334155] shrink-0">
            <AvatarImage src={user?.avatar || ""} alt={user?.name || "User"} />
            <AvatarFallback className="bg-[#1E3A8A] text-white text-xs font-semibold">
              {userInitials}
            </AvatarFallback>
          </Avatar>
          <div className="min-w-0 flex-1">
            <p className="text-sm font-semibold text-white truncate capitalize group-hover:text-[#60A5FA] transition-colors">
              {user?.name || "Patient"}
            </p>
            <p className="text-xs text-[#94A3B8] truncate">
              {user?.email || ""}
            </p>
          </div>
        </Link>
        <button
          type="button"
          onClick={handleSignOut}
          title="Sign out"
          aria-label="Sign out"
          className="p-1.5 rounded-lg text-[#94A3B8] hover:text-rose-300 hover:bg-rose-500/15 transition-colors cursor-pointer shrink-0"
        >
          <LogOut className="h-4 w-4" />
        </button>
      </div>
    </div>
  );

  return (
    <ProtectedRoute>
      <div className="flex h-screen w-full overflow-hidden dashboard-canvas text-[#111827] dark:text-slate-50">
        {/* Desktop Deep Midnight Navy Sidebar (256px, collapsible) */}
        <aside
          className={cn(
            "hidden lg:flex lg:flex-col bg-[#0F172A] text-white shrink-0 transition-all duration-200 ease-out overflow-hidden",
            sidebarOpen ? "lg:w-64" : "lg:w-0 lg:border-0"
          )}
          aria-hidden={!sidebarOpen}
        >
          <div className="w-64 flex flex-col h-full">
            <div className="h-16 flex items-center px-5 border-b border-slate-800/70 shrink-0">
              <Link href="/dashboard" className="focus:outline-none">
                <BrandLogo inverted />
              </Link>
            </div>

            <nav
              aria-label="Primary navigation"
              className="flex-1 overflow-y-auto px-3.5 py-5 space-y-6"
            >
              <div className="space-y-1">
                {primaryNavigation.map((item) => renderNavLink(item))}
              </div>

              <div className="pt-4 border-t border-slate-800/80 space-y-1">
                <p className="px-3.5 mb-2 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                  Care Tools &amp; Preferences
                </p>
                {secondaryNavigation.map((item) => renderNavLink(item))}
              </div>
            </nav>

            {renderSidebarProfile()}
          </div>
        </aside>

        {/* Mobile Drawer */}
        {mobileMenuOpen && (
          <div className="lg:hidden fixed inset-0 z-50 flex">
            <div
              className="fixed inset-0 bg-slate-950/60 backdrop-blur-[2px]"
              onClick={() => setMobileMenuOpen(false)}
              aria-hidden="true"
            />
            <aside className="relative z-10 w-64 max-w-[85vw] bg-[#0F172A] text-white h-full flex flex-col border-r border-slate-800 shadow-xl">
              <div className="h-16 flex items-center justify-between px-5 border-b border-slate-800/70">
                <Link
                  href="/dashboard"
                  onClick={() => setMobileMenuOpen(false)}
                >
                  <BrandLogo inverted />
                </Link>
                <button
                  type="button"
                  onClick={() => setMobileMenuOpen(false)}
                  aria-label="Close navigation menu"
                  className="p-2 rounded-lg text-[#94A3B8] hover:bg-[#1E293B] hover:text-white transition-colors cursor-pointer"
                >
                  <X className="h-5 w-5" />
                </button>
              </div>

              <div className="flex-1 overflow-y-auto px-3.5 py-5 space-y-6">
                <div className="space-y-1">
                  {primaryNavigation.map((item) =>
                    renderNavLink(item, () => setMobileMenuOpen(false))
                  )}
                </div>
                <div className="pt-4 border-t border-slate-800/80 space-y-1">
                  <p className="px-3.5 mb-2 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                    Care Tools &amp; Preferences
                  </p>
                  {secondaryNavigation.map((item) =>
                    renderNavLink(item, () => setMobileMenuOpen(false))
                  )}
                </div>
              </div>

              {renderSidebarProfile(() => setMobileMenuOpen(false))}
            </aside>
          </div>
        )}

        {/* Main Workspace */}
        <div className="flex-1 min-w-0 flex flex-col overflow-hidden">
          {/* Top Header Bar (64px) */}
          <header className="dashboard-header h-16 shrink-0 w-full min-w-0 px-4 sm:px-6 lg:px-8 flex items-center justify-between gap-4">
            <div className="flex items-center gap-3 min-w-0 shrink-0">
              <button
                type="button"
                onClick={() => setMobileMenuOpen(true)}
                aria-label="Open navigation menu"
                className="lg:hidden ios-glass-base ios-glass-light h-9 w-9 rounded-full flex items-center justify-center text-[#111827] dark:text-slate-100 shrink-0 cursor-pointer"
              >
                <Menu className="h-4.5 w-4.5" />
              </button>
              <button
                type="button"
                onClick={() => setSidebarOpen((prev) => !prev)}
                title={sidebarOpen ? "Close sidebar" : "Open sidebar"}
                aria-label={sidebarOpen ? "Close sidebar" : "Open sidebar"}
                className="hidden lg:inline-flex ios-glass-base ios-glass-light h-9 w-9 rounded-full items-center justify-center text-[#111827] dark:text-slate-100 shrink-0 cursor-pointer"
              >
                {sidebarOpen ? (
                  <PanelLeftClose className="h-4.5 w-4.5" />
                ) : (
                  <PanelLeftOpen className="h-4.5 w-4.5" />
                )}
              </button>
              <h2 className="font-display text-base sm:text-[17px] font-bold tracking-tight text-[#111827] dark:text-slate-100 truncate">
                {currentTitle}
              </h2>
            </div>

            {/* Expanded Frosted Glass Search Pill */}
            <div className="relative hidden md:block flex-1 max-w-xl min-w-0">
              <form onSubmit={handleSearchSubmit} className="relative">
                <Search className="absolute left-4 top-1/2 -translate-y-1/2 h-4 w-4 text-[#64748B] pointer-events-none z-10" />
                <input
                  ref={searchInputRef}
                  type="text"
                  value={searchQuery}
                  onFocus={() => setSearchFocused(true)}
                  onBlur={() => setTimeout(() => setSearchFocused(false), 150)}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  placeholder="Search symptoms, lab reports, or care actions..."
                  aria-label="Search symptoms, lab reports, or care actions"
                  className="ios-glass-light backdrop-blur-xl backdrop-saturate-150 h-10 w-full rounded-full pl-10.5 pr-4 text-sm text-[#111827] dark:text-slate-100 placeholder:text-[#64748B] focus:outline-none focus:ring-2 focus:ring-[#2563EB]/25 transition-all"
                />
              </form>

              {searchFocused && (
                <div className="absolute left-0 right-0 top-12 z-40 rounded-2xl border border-[#CBD5E1] dark:border-slate-800 bg-white/95 dark:bg-slate-900/95 backdrop-blur-xl p-1.5 shadow-lg">
                  {searchQuery.trim() && (
                    <button
                      type="button"
                      onMouseDown={() => {
                        router.push(
                          `/chat?q=${encodeURIComponent(searchQuery.trim())}`
                        );
                        setSearchQuery("");
                      }}
                      className="w-full flex items-center gap-2.5 rounded-xl px-3 py-2 text-xs font-medium text-[#2563EB] hover:bg-[#EFF6FF] dark:hover:bg-blue-950/40 text-left cursor-pointer"
                    >
                      <MessageSquare className="h-3.5 w-3.5 shrink-0" />
                      <span className="truncate">
                        Ask AI Assistant: &ldquo;{searchQuery.trim()}&rdquo;
                      </span>
                    </button>
                  )}
                  {filteredJumpItems.map((item) => (
                    <button
                      key={item.href}
                      type="button"
                      onMouseDown={() => {
                        router.push(item.href);
                        setSearchQuery("");
                      }}
                      className="w-full flex items-center gap-2.5 rounded-xl px-3 py-2 text-xs text-[#111827] dark:text-slate-200 hover:bg-[#EDF1F7] dark:hover:bg-slate-800 text-left cursor-pointer"
                    >
                      <item.icon className="h-3.5 w-3.5 text-[#64748B] shrink-0" />
                      <span>{item.label}</span>
                    </button>
                  ))}
                </div>
              )}
            </div>

            <div className="flex items-center justify-end gap-2.5 shrink-0">

              <button
                type="button"
                onClick={() => router.push("/notifications")}
                aria-label="Notifications"
                className={cn(
                  "ios-glass-base ios-glass-light h-9.5 w-9.5 shrink-0 rounded-full flex items-center justify-center text-[#64748B] hover:text-[#111827] dark:hover:text-white cursor-pointer",
                  pathname.startsWith("/notifications") &&
                    "ring-2 ring-[#2563EB]/30 text-[#2563EB]"
                )}
              >
                <Bell className="h-4 w-4" />
              </button>

              <DropdownMenu>
                <DropdownMenuTrigger asChild>
                  <button
                    type="button"
                    className="ios-glass-base ios-glass-light shrink-0 flex items-center gap-2 rounded-full py-1 pl-1.5 pr-3 focus:outline-none focus-visible:ring-2 focus-visible:ring-[#2563EB]/30 cursor-pointer"
                  >
                    <Avatar className="h-7.5 w-7.5 border border-white/80 dark:border-slate-700">
                      <AvatarImage
                        src={user?.avatar || ""}
                        alt={user?.name || "User"}
                      />
                      <AvatarFallback className="bg-[#EEF2FF] text-[#2563EB] dark:bg-blue-950 dark:text-blue-300 text-xs font-semibold">
                        {userInitials}
                      </AvatarFallback>
                    </Avatar>
                    <span className="hidden sm:block text-sm font-medium text-[#111827] dark:text-slate-200 max-w-32.5 truncate capitalize">
                      {user?.name || "Account"}
                    </span>
                    <ChevronDown className="hidden sm:block h-3.5 w-3.5 text-[#64748B]" />
                  </button>
                </DropdownMenuTrigger>
                <DropdownMenuContent align="end" className="w-56">
                  <DropdownMenuLabel className="font-normal">
                    <div className="flex flex-col space-y-0.5">
                      <p className="text-sm font-semibold text-slate-900 dark:text-slate-100 truncate capitalize">
                        {user?.name || "Patient"}
                      </p>
                      <p className="text-xs text-slate-500 dark:text-slate-400 truncate">
                        {user?.email || ""}
                      </p>
                    </div>
                  </DropdownMenuLabel>
                  <DropdownMenuSeparator />
                  <DropdownMenuItem onClick={() => router.push("/profile")}>
                    <UserIcon className="h-4 w-4 text-slate-500" />
                    Patient Profile
                  </DropdownMenuItem>
                  <DropdownMenuItem onClick={() => router.push("/settings")}>
                    <Settings className="h-4 w-4 text-slate-500" />
                    Settings
                  </DropdownMenuItem>
                  <DropdownMenuItem
                    onClick={() => router.push("/notifications")}
                  >
                    <Bell className="h-4 w-4 text-slate-500" />
                    Notifications
                  </DropdownMenuItem>
                  <DropdownMenuSeparator />
                  <DropdownMenuItem
                    onClick={handleSignOut}
                    className="text-rose-600 focus:text-rose-700 focus:bg-rose-50 dark:text-rose-400 dark:focus:bg-rose-950/30"
                  >
                    <LogOut className="h-4 w-4" />
                    Sign out
                  </DropdownMenuItem>
                </DropdownMenuContent>
              </DropdownMenu>
            </div>
          </header>

          {/* Main Scroll Container */}
          <main
            className={cn(
              "flex-1 min-h-0",
              isChatRoute
                ? "overflow-hidden flex flex-col"
                : "overflow-y-auto overflow-x-hidden px-4 py-6 sm:px-6 lg:px-8 lg:py-7"
            )}
          >
            <div
              className={cn(
                isChatRoute
                  ? "flex-1 min-h-0 flex flex-col"
                  : "mx-auto w-full max-w-7xl"
              )}
            >
              {children}
            </div>
          </main>
        </div>

        {/* Floating Bottom-Right AI Clinical Assistant Overlay & Trigger */}
        {!isChatRoute && (
          <div className="fixed bottom-5 right-5 sm:bottom-7 sm:right-7 z-40 flex flex-col items-end gap-3">
            {aiOverlayOpen && (
              <div className="w-[calc(100vw-2.5rem)] max-w-88 rounded-2xl border border-[#CBD5E1] dark:border-slate-700 bg-white/95 dark:bg-slate-900/95 backdrop-blur-xl shadow-2xl p-4 space-y-3.5">
                <div className="flex items-start justify-between gap-2">
                  <div className="flex items-center gap-2.5">
                    <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-[#EEF2FF] text-[#4F46E5] dark:bg-indigo-950/60 dark:text-indigo-300">
                      <Bot className="h-4.5 w-4.5" />
                    </div>
                    <div>
                      <p className="font-display text-sm font-bold text-[#111827] dark:text-slate-100">
                        MediCare AI Assistant
                      </p>
                      <p className="text-[11px] text-[#64748B] dark:text-slate-400">
                        Symptom triage &amp; lab explanations
                      </p>
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={() => setAiOverlayOpen(false)}
                    aria-label="Close AI overlay"
                    className="p-1 rounded-full text-[#64748B] hover:text-[#111827] dark:hover:text-white hover:bg-slate-100 dark:hover:bg-slate-800 cursor-pointer"
                  >
                    <X className="h-4 w-4" />
                  </button>
                </div>

                <form
                  onSubmit={handleAiOverlaySubmit}
                  className="dashboard-inner-box flex items-center gap-2 rounded-full pl-3.5 pr-1.5 py-1.5"
                >
                  <input
                    type="text"
                    value={aiOverlayPrompt}
                    onChange={(e) => setAiOverlayPrompt(e.target.value)}
                    placeholder="Ask a health question..."
                    aria-label="Ask MediCare AI Assistant"
                    className="flex-1 min-w-0 bg-transparent text-xs sm:text-sm text-[#111827] dark:text-slate-100 placeholder:text-[#64748B] focus:outline-none"
                  />
                  <button
                    type="submit"
                    aria-label="Send to AI Chat"
                    className="ios-glass-base ios-glass-primary h-8 w-8 rounded-full flex items-center justify-center shrink-0 cursor-pointer"
                  >
                    <Send className="h-3.5 w-3.5" />
                  </button>
                </form>

                <div className="flex flex-wrap gap-1.5">
                  <button
                    type="button"
                    onClick={() => {
                      setAiOverlayOpen(false);
                      router.push(
                        "/chat?q=" +
                          encodeURIComponent("Help me understand my latest lab report")
                      );
                    }}
                    className="ios-glass-base ios-glass-light rounded-full px-3 py-1 text-[11px] font-medium cursor-pointer"
                  >
                    Explain lab report
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setAiOverlayOpen(false);
                      router.push("/chat");
                    }}
                    className="ios-glass-base ios-glass-light rounded-full px-3 py-1 text-[11px] font-medium cursor-pointer"
                  >
                    Open full AI chat →
                  </button>
                </div>
              </div>
            )}

            <button
              type="button"
              onClick={() => setAiOverlayOpen((prev) => !prev)}
              aria-label={aiOverlayOpen ? "Close AI chat overlay" : "Open AI chat assistant"}
              className="ios-glass-base ios-glass-primary rounded-full pl-3.5 pr-4.5 py-2.5 flex items-center gap-2.5 text-sm font-semibold shadow-[0_12px_28px_-6px_rgba(37,99,235,0.45)] cursor-pointer"
            >
              <span className="relative flex h-6 w-6 items-center justify-center rounded-full bg-white/15">
                <Bot className="h-4 w-4" />
                <span className="absolute -right-0.5 -top-0.5 h-2 w-2 rounded-full bg-[#34D399] ring-2 ring-[#2563EB]" />
              </span>
              <span>AI Assistant</span>
            </button>
          </div>
        )}
        <ConfirmAlertDialog
          open={logoutConfirmOpen}
          title="Sign out of MediCare AI?"
          description="You will need to sign in again to access your medical reports, chat history, and appointments."
          confirmLabel="Sign Out"
          variant="destructive"
          onConfirm={confirmSignOut}
          onCancel={() => setLogoutConfirmOpen(false)}
        />
      </div>
    </ProtectedRoute>
  );
}
