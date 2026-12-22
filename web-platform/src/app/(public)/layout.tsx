"use client";

import React from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { Menu, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { BrandLogo } from "@/components/ui/brand-logo";
import { useAuth } from "@/context/AuthContext";
import { cn } from "@/lib/utils";

const publicNavLinks = [
  { label: "Features", href: "/#features" },
  { label: "About", href: "/about" },
  { label: "Contact", href: "/contact" },
];

export default function PublicLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  const [mobileMenuOpen, setMobileMenuOpen] = React.useState(false);
  const pathname = usePathname();
  const { isAuthenticated } = useAuth();

  const isAuthPage = ["/login", "/register", "/forgot-password"].includes(
    pathname
  );

  if (isAuthPage) {
    return (
      <div className="min-h-dvh dashboard-canvas flex flex-col">
        {children}
      </div>
    );
  }

  return (
    <div className="min-h-dvh dashboard-canvas text-[#111827] dark:text-slate-50 flex flex-col">
      {/* Header */}
      <header className="sticky top-0 z-40 w-full border-b border-[#cbd5e1] dark:border-slate-800/80 bg-[#edf1f7]/90 dark:bg-[#090e17]/90 backdrop-blur-md">
        <div className="mx-auto flex h-16 max-w-6xl items-center justify-between px-4 sm:px-6 lg:px-8">
          <div className="flex items-center gap-10">
            <Link
              href="/"
              className="focus:outline-none focus-visible:ring-2 focus-visible:ring-[#2563EB]/40 rounded-lg"
            >
              <BrandLogo />
            </Link>

            <nav
              aria-label="Public navigation"
              className="hidden md:flex items-center gap-7"
            >
              {publicNavLinks.map((item) => {
                const active = pathname === item.href;
                return (
                  <Link
                    key={item.href}
                    href={item.href}
                    className={cn(
                      "text-[13.5px] font-medium tracking-[-0.01em] transition-colors py-1",
                      active
                        ? "text-[#111827] dark:text-white font-semibold"
                        : "text-[#64748B] hover:text-[#111827] dark:text-slate-400 dark:hover:text-slate-100"
                    )}
                  >
                    {item.label}
                  </Link>
                );
              })}
            </nav>
          </div>

          <div className="hidden md:flex items-center gap-2.5">
            {isAuthenticated ? (
              <Button asChild size="sm" className="rounded-lg">
                <Link href="/dashboard">Open Dashboard</Link>
              </Button>
            ) : (
              <>
                <Button asChild variant="ghost" size="sm" className="rounded-lg">
                  <Link href="/login">Sign in</Link>
                </Button>
                <Button asChild size="sm" variant="primary" className="rounded-lg">
                  <Link href="/register">Get started</Link>
                </Button>
              </>
            )}
          </div>

          <div className="md:hidden">
            <Button
              variant="ghost"
              size="icon"
              onClick={() => setMobileMenuOpen(true)}
              aria-label="Open navigation menu"
              aria-expanded={mobileMenuOpen}
              className="rounded-lg"
            >
              <Menu className="h-5 w-5" />
            </Button>
          </div>
        </div>
      </header>

      {/* Mobile Drawer */}
      {mobileMenuOpen && (
        <div className="md:hidden fixed inset-0 z-50 flex justify-end">
          <div
            className="fixed inset-0 bg-slate-900/40"
            onClick={() => setMobileMenuOpen(false)}
          />
          <div className="relative z-10 w-72 max-w-[85vw] bg-white dark:bg-[#0f172a] h-full p-6 flex flex-col border-l border-slate-200 dark:border-slate-800">
            <div className="flex items-center justify-between pb-6 border-b border-slate-100 dark:border-slate-800">
              <BrandLogo />
              <Button
                variant="ghost"
                size="icon"
                onClick={() => setMobileMenuOpen(false)}
                aria-label="Close navigation menu"
              >
                <X className="h-5 w-5" />
              </Button>
            </div>

            <div className="py-6 flex flex-col gap-2">
              {publicNavLinks.map((item) => (
                <Link
                  key={item.href}
                  href={item.href}
                  onClick={() => setMobileMenuOpen(false)}
                  className="rounded-lg px-3 py-2.5 text-sm font-medium text-slate-700 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800"
                >
                  {item.label}
                </Link>
              ))}
            </div>

            <div className="mt-auto pt-6 border-t border-slate-100 dark:border-slate-800 flex flex-col gap-2.5">
              {isAuthenticated ? (
                <Button asChild className="w-full">
                  <Link href="/dashboard" onClick={() => setMobileMenuOpen(false)}>
                    Open Dashboard
                  </Link>
                </Button>
              ) : (
                <>
                  <Button asChild variant="outline" className="w-full">
                    <Link href="/login" onClick={() => setMobileMenuOpen(false)}>
                      Sign in
                    </Link>
                  </Button>
                  <Button asChild variant="primary" className="w-full">
                    <Link href="/register" onClick={() => setMobileMenuOpen(false)}>
                      Get started
                    </Link>
                  </Button>
                </>
              )}
            </div>
          </div>
        </div>
      )}

      {/* Main Content */}
      <main className="flex-1 w-full">{children}</main>

      {/* Footer */}
      <footer className="border-t border-slate-200/90 dark:border-slate-800 bg-white dark:bg-[#0b1120]">
        <div className="mx-auto max-w-6xl px-4 sm:px-6 lg:px-8 py-12 sm:py-14">
          <div className="grid grid-cols-1 md:grid-cols-12 gap-10 pb-10 border-b border-slate-200/80 dark:border-slate-800/80">
            <div className="md:col-span-6 space-y-3.5">
              <BrandLogo />
              <p className="text-sm text-slate-600 dark:text-slate-400 max-w-sm leading-relaxed">
                Patient-first clinical intelligence for understanding medical
                reports, reviewing skin concerns, and asking health questions in
                clear, everyday language.
              </p>
              <p className="text-xs text-slate-400 dark:text-slate-500 max-w-md leading-relaxed">
                For informational support only — not a substitute for
                professional medical diagnosis or treatment.
              </p>
            </div>

            <div className="md:col-span-3">
              <h3 className="text-xs font-semibold uppercase tracking-wider text-[#111827] dark:text-slate-200 mb-3.5">
                Features
              </h3>
              <ul className="space-y-2.5 text-sm text-slate-600 dark:text-slate-400">
                <li>
                  <Link href="/reports" className="hover:text-[#111827] dark:hover:text-white transition-colors">
                    AI Report Analysis
                  </Link>
                </li>
                <li>
                  <Link href="/skin-analysis" className="hover:text-[#111827] dark:hover:text-white transition-colors">
                    AI Skin Analysis
                  </Link>
                </li>
                <li>
                  <Link href="/chat" className="hover:text-[#111827] dark:hover:text-white transition-colors">
                    Multilingual Assistant
                  </Link>
                </li>
                <li>
                  <Link href="/appointments" className="hover:text-[#111827] dark:hover:text-white transition-colors">
                    Doctor Consultations
                  </Link>
                </li>
              </ul>
            </div>

            <div className="md:col-span-3">
              <h3 className="text-xs font-semibold uppercase tracking-wider text-[#111827] dark:text-slate-200 mb-3.5">
                Resources
              </h3>
              <ul className="space-y-2.5 text-sm text-slate-600 dark:text-slate-400">
                <li>
                  <Link href="/about" className="hover:text-[#111827] dark:hover:text-white transition-colors">
                    About MediCare AI
                  </Link>
                </li>
                <li>
                  <Link href="/privacy" className="hover:text-[#111827] dark:hover:text-white transition-colors">
                    Privacy Policy
                  </Link>
                </li>
                <li>
                  <Link href="/terms" className="hover:text-[#111827] dark:hover:text-white transition-colors">
                    Terms of Service
                  </Link>
                </li>
                <li>
                  <Link href="/contact" className="hover:text-[#111827] dark:hover:text-white transition-colors">
                    Contact
                  </Link>
                </li>
              </ul>
            </div>
          </div>

          <div className="pt-6 flex flex-col sm:flex-row items-center justify-between gap-4 text-xs text-slate-500 dark:text-slate-400">
            <p>&copy; {new Date().getFullYear()} MediCare AI. All rights reserved.</p>
            <div className="flex items-center gap-6">
              <Link href="/privacy" className="hover:text-slate-900 dark:hover:text-slate-200 transition-colors">
                Privacy Policy
              </Link>
              <Link href="/terms" className="hover:text-slate-900 dark:hover:text-slate-200 transition-colors">
                Terms of Service
              </Link>
              <Link href="/contact" className="hover:text-slate-900 dark:hover:text-slate-200 transition-colors">
                Contact
              </Link>
            </div>
          </div>
        </div>
      </footer>
    </div>
  );
}
