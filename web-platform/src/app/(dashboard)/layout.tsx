"use client";

import React, { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  Bell,
  Calendar,
  ChevronDown,
  FileText,
  LayoutDashboard,
  LineChart,
  LogOut,
  Menu,
  MessageSquare,
  ScanLine,
  Search,
  Settings,
  User as UserIcon,
  X,
} from "lucide-react";
import { useAuth } from "@/context/AuthContext";
import ProtectedRoute from "@/components/ProtectedRoute";
import { BrandLogo } from "@/components/ui/brand-logo";
import { Button } from "@/components/ui/button";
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
  { name: "Records", href: "/reports", icon: FileText },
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
  { match: "/reports", title: "Records" },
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
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [searchQuery, setSearchQuery] = useState("");
  const [searchFocused, setSearchFocused] = useState(false);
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

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        searchInputRef.current?.focus();
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  const handleSearchSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const q = searchQuery.trim();
    if (!q) return;
    setSearchFocused(false);
    setSearchQuery("");
    router.push(`/chat?q=${encodeURIComponent(q)}`);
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
            ? "bg-[#1E3A8A] text-white shadow-[inset_3px_0_12px_-4px_rgba(96,165,250,0.75)]"
            : "text-[#94A3B8] hover:bg-[#1E293B] hover:text-white"
        )}
      >
        {isActive && (
          <span
            aria-hidden="true"
            className="absolute left-0 top-1.5 bottom-1.5 w-1 rounded-r-full bg-[#60A5FA] shadow-[0_0_8px_#60A5FA]"
          />
        )}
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
    <div className="p-4 border-t border-slate-800/80">
      <div className="flex items-center gap-3 rounded-xl bg-[#1E293B] border border-[#334155] p-3">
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
          onClick={logout}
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
      <div className="h-dvh w-full bg-[#F6F7F9] dark:bg-[#090e17] text-[#111827] dark:text-slate-50 flex overflow-hidden">
        {/* Desktop Deep Midnight Navy Sidebar (260px) */}
        <aside className="hidden lg:flex lg:w-65 lg:flex-col bg-[#0F172A] text-white shrink-0">
          <div className="h-16 flex items-center px-5 border-b border-slate-800/70">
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
        </aside>

        {/* Mobile Drawer */}
        {mobileMenuOpen && (
          <div className="lg:hidden fixed inset-0 z-50 flex">
            <div
              className="fixed inset-0 bg-slate-950/60 backdrop-blur-[2px]"
              onClick={() => setMobileMenuOpen(false)}
              aria-hidden="true"
            />
            <aside className="relative z-10 w-65 max-w-[85vw] bg-[#0F172A] text-white h-full flex flex-col border-r border-slate-800 shadow-xl">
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
        <div className="flex-1 flex flex-col min-w-0 overflow-hidden">
          {/* Top Header Bar (64px) */}
          <header className="h-16 shrink-0 bg-[#F6F7F9]/95 dark:bg-[#0f172a]/95 border-b border-[#E6E8EC] dark:border-slate-800/80 px-4 sm:px-6 lg:px-8 flex items-center justify-between gap-4">
            <div className="flex items-center gap-3 min-w-0">
              <Button
                variant="ghost"
                size="icon"
                className="lg:hidden shrink-0"
                onClick={() => setMobileMenuOpen(true)}
                aria-label="Open navigation menu"
              >
                <Menu className="h-5 w-5" />
              </Button>
              <h2 className="font-display text-base font-semibold text-[#111827] dark:text-slate-100 truncate">
                {currentTitle}
              </h2>
            </div>

            <div className="flex items-center gap-2.5 sm:gap-3 shrink-0">
              {/* Command Search Input */}
              <div className="relative hidden md:block w-72 lg:w-80">
                <form onSubmit={handleSearchSubmit}>
                  <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-[#64748B] pointer-events-none" />
                  <input
                    ref={searchInputRef}
                    type="text"
                    value={searchQuery}
                    onFocus={() => setSearchFocused(true)}
                    onBlur={() => setTimeout(() => setSearchFocused(false), 150)}
                    onChange={(e) => setSearchQuery(e.target.value)}
                    placeholder="Search symptoms, lab reports..."
                    aria-label="Search symptoms or lab reports"
                    className="h-9 w-full rounded-xl border border-[#E6E8EC] dark:border-slate-800 bg-white dark:bg-slate-900 pl-9 pr-16 text-xs sm:text-sm text-[#111827] dark:text-slate-100 placeholder:text-[#64748B] focus:outline-none focus:border-[#2563EB] focus:ring-2 focus:ring-[#2563EB]/15 transition-all"
                  />
                  <kbd className="pointer-events-none absolute right-2.5 top-1/2 -translate-y-1/2 rounded-md border border-[#E6E8EC] dark:border-slate-700 bg-[#F6F7F9] dark:bg-slate-800 px-1.5 py-0.5 text-[10px] font-medium text-[#64748B] dark:text-slate-400">
                    Cmd+K
                  </kbd>
                </form>

                {searchFocused && (
                  <div className="absolute left-0 right-0 top-11 z-40 rounded-xl border border-[#E6E8EC] dark:border-slate-800 bg-white dark:bg-slate-900 p-1.5 shadow-lg">
                    {searchQuery.trim() && (
                      <button
                        type="button"
                        onMouseDown={() => {
                          router.push(
                            `/chat?q=${encodeURIComponent(searchQuery.trim())}`
                          );
                          setSearchQuery("");
                        }}
                        className="w-full flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-xs font-medium text-[#2563EB] hover:bg-[#EFF6FF] dark:hover:bg-blue-950/40 text-left cursor-pointer"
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
                        className="w-full flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-xs text-[#111827] dark:text-slate-200 hover:bg-[#F6F7F9] dark:hover:bg-slate-800 text-left cursor-pointer"
                      >
                        <item.icon className="h-3.5 w-3.5 text-[#64748B] shrink-0" />
                        <span>{item.label}</span>
                      </button>
                    ))}
                  </div>
                )}
              </div>

              <button
                type="button"
                onClick={() => router.push("/notifications")}
                aria-label="Notifications"
                className={cn(
                  "h-9 w-9 rounded-xl border border-[#E6E8EC] dark:border-slate-800 bg-white dark:bg-slate-900 flex items-center justify-center text-[#64748B] hover:text-[#111827] dark:hover:text-white transition-colors cursor-pointer",
                  pathname.startsWith("/notifications") &&
                    "border-[#2563EB]/40 text-[#2563EB]"
                )}
              >
                <Bell className="h-4 w-4" />
              </button>

              <DropdownMenu>
                <DropdownMenuTrigger asChild>
                  <button
                    type="button"
                    className="flex items-center gap-2 rounded-xl py-1 px-2 hover:bg-white dark:hover:bg-slate-800/80 transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-[#2563EB]/30 cursor-pointer"
                  >
                    <Avatar className="h-8 w-8 border border-[#E6E8EC] dark:border-slate-700">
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
                    onClick={logout}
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
                : "overflow-y-auto px-4 py-6 sm:px-6 lg:px-8 lg:py-7"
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
      </div>
    </ProtectedRoute>
  );
}
