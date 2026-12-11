"use client";

import React, { useEffect } from "react";
import { useRouter } from "next/navigation";
import { useAuth } from "@/context/AuthContext";
import { BrandLogo } from "@/components/ui/brand-logo";

export default function ProtectedRoute({
  children,
}: {
  children: React.ReactNode;
}) {
  const { isAuthenticated, isLoading } = useAuth();
  const router = useRouter();

  useEffect(() => {
    if (!isLoading && !isAuthenticated) {
      router.push("/login");
    }
  }, [isAuthenticated, isLoading, router]);

  if (isLoading || !isAuthenticated) {
    return (
      <div className="min-h-dvh w-full dashboard-canvas flex flex-col items-center justify-center gap-4">
        <BrandLogo size="lg" />
        <div className="flex items-center gap-2 text-xs font-medium text-[#64748B] dark:text-slate-400">
          <span className="h-3.5 w-3.5 rounded-full border-2 border-[#2563EB] border-t-transparent animate-spin" />
          Verifying secure session...
        </div>
      </div>
    );
  }

  return <>{children}</>;
}
