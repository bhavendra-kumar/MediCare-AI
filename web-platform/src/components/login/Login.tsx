"use client";

import React from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import * as z from "zod";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { getSafeRedirectPath } from "@/lib/utils";
import {
  ArrowLeft,
  CheckCircle2,
  Eye,
  EyeOff,
  Loader2,
  Lock,
  Mail,
  ShieldCheck,
} from "lucide-react";
import { toast } from "sonner";
import api from "@/services/api";
import { useAuth } from "@/context/AuthContext";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { BrandLogo } from "@/components/ui/brand-logo";
import { GoogleAuthButton } from "@/components/auth/GoogleAuthButton";

const loginSchema = z.object({
  email: z.string().email({ message: "Invalid email address" }),
  password: z.string().min(1, { message: "Password is required" }),
});

type LoginFormValues = z.infer<typeof loginSchema>;

const clinicalHighlights = [
  "Personalized health score and longitudinal overview",
  "Plain-language explanations for uploaded lab reports",
  "24/7 AI medical assistant with safety triage",
  "Online specialist scheduling and visit reminders",
];

export function LoginComponent() {
  const { login } = useAuth();
  const router = useRouter();
  const searchParams = useSearchParams();
  const redirectTo = getSafeRedirectPath(searchParams.get("next"));
  const [isLoading, setIsLoading] = React.useState(false);
  const [showPassword, setShowPassword] = React.useState(false);

  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useForm<LoginFormValues>({
    resolver: zodResolver(loginSchema),
  });

  const onSubmit = async (data: LoginFormValues) => {
    setIsLoading(true);
    try {
      const response = await api.post("/auth/login", {
        email: data.email,
        password: data.password,
      });

      if (response.data && response.data.success) {
        login(response.data.token, response.data.user);
        toast.success("Successfully signed in");
        router.push(redirectTo);
      } else {
        toast.error(
          response.data.message || "Invalid credentials. Please try again."
        );
      }
    } catch (err) {
      const error = err as { response?: { data?: { message?: string } } };
      toast.error(
        error.response?.data?.message ||
          "Invalid credentials. Please try again."
      );
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div className="flex min-h-dvh w-full dashboard-canvas">
      {/* Left Brand Panel */}
      <div className="hidden lg:flex lg:w-[46%] bg-[#0F172A] text-white flex-col justify-between p-12 border-r border-slate-800">
        <div>
          <Link href="/" className="inline-block focus:outline-none">
            <BrandLogo inverted size="lg" />
          </Link>
        </div>

        <div className="max-w-md space-y-6">
          <div className="ios-glass-sidebar-active inline-flex items-center gap-2 rounded-full px-3.5 py-1 text-xs font-medium text-[#93C5FD]">
            <ShieldCheck className="h-3.5 w-3.5 text-[#60A5FA]" />
            Secure Patient Portal
          </div>

          <h2 className="font-display text-3xl font-bold tracking-tight leading-snug text-white">
            Clear clinical guidance, organized in one calm workspace.
          </h2>

          <p className="text-sm leading-relaxed text-slate-300">
            Review medical reports, check symptoms responsibly with AI, and
            manage specialist consultations from a single trusted platform.
          </p>

          <ul className="space-y-3 pt-2">
            {clinicalHighlights.map((item) => (
              <li
                key={item}
                className="flex items-start gap-3 text-sm text-slate-200"
              >
                <CheckCircle2 className="h-4 w-4 text-[#10B981] shrink-0 mt-0.5" />
                <span>{item}</span>
              </li>
            ))}
          </ul>
        </div>

        <p className="text-xs text-slate-400">
          Informational support only — always verify clinical decisions with a
          licensed physician.
        </p>
      </div>

      {/* Right Form Panel */}
      <div className="flex flex-1 flex-col justify-center px-5 py-10 sm:px-10 dashboard-canvas">
        <div className="dashboard-card mx-auto w-full max-w-108 p-7 sm:p-8 space-y-7">
          <div className="flex items-center justify-between">
            <Link
              href="/"
              className="inline-flex items-center gap-1.5 text-xs font-medium text-[#64748B] hover:text-[#111827] dark:text-slate-400 dark:hover:text-slate-100 transition-colors"
            >
              <ArrowLeft className="h-3.5 w-3.5" />
              Back to home
            </Link>
            <div className="lg:hidden">
              <BrandLogo size="sm" />
            </div>
          </div>

          <div>
            <h1 className="font-display text-2xl font-bold tracking-tight text-[#111827] dark:text-slate-50">
              Sign in to your account
            </h1>
            <p className="mt-1.5 text-sm text-[#64748B] dark:text-slate-400">
              Access your health dashboard, reports, and consultations.
            </p>
          </div>

          <div className="space-y-4">
            <GoogleAuthButton
              mode="login"
              disabled={isLoading}
              redirectTo={redirectTo}
            />

            <div className="relative flex items-center py-1">
              <div className="grow border-t border-slate-200/80 dark:border-slate-800" />
              <span className="mx-3 shrink text-xs font-medium uppercase tracking-wider text-slate-400">
                or continue with email
              </span>
              <div className="grow border-t border-slate-200/80 dark:border-slate-800" />
            </div>
          </div>

          <form className="space-y-4" onSubmit={handleSubmit(onSubmit)}>
            <div className="space-y-1.5">
              <Label htmlFor="email">Email address</Label>
              <div className="relative">
                <Mail className="absolute left-3.5 top-1/2 -translate-y-1/2 h-4 w-4 text-slate-400 pointer-events-none" />
                <Input
                  id="email"
                  type="email"
                  autoComplete="email"
                  placeholder="you@example.com"
                  className={`pl-10 ${
                    errors.email
                      ? "border-rose-400 focus-visible:border-rose-500 focus-visible:ring-rose-500/15"
                      : ""
                  }`}
                  {...register("email")}
                />
              </div>
              {errors.email && (
                <p className="text-xs text-rose-600">{errors.email.message}</p>
              )}
            </div>

            <div className="space-y-1.5">
              <div className="flex items-center justify-between">
                <Label htmlFor="password">Password</Label>
                <Link
                  href="/forgot-password"
                  className="text-xs font-medium text-[#2563EB] hover:text-[#1D4ED8] dark:text-blue-400"
                >
                  Forgot password?
                </Link>
              </div>
              <div className="relative">
                <Lock className="absolute left-3.5 top-1/2 -translate-y-1/2 h-4 w-4 text-slate-400 pointer-events-none" />
                <Input
                  id="password"
                  type={showPassword ? "text" : "password"}
                  autoComplete="current-password"
                  placeholder="••••••••"
                  className={`pl-10 pr-10 ${
                    errors.password
                      ? "border-rose-400 focus-visible:border-rose-500 focus-visible:ring-rose-500/15"
                      : ""
                  }`}
                  {...register("password")}
                />
                <button
                  type="button"
                  onClick={() => setShowPassword(!showPassword)}
                  aria-label={showPassword ? "Hide password" : "Show password"}
                  className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600 cursor-pointer"
                >
                  {showPassword ? (
                    <EyeOff className="h-4 w-4" />
                  ) : (
                    <Eye className="h-4 w-4" />
                  )}
                </button>
              </div>
              {errors.password && (
                <p className="text-xs text-rose-600">
                  {errors.password.message}
                </p>
              )}
            </div>

            <Button
              type="submit"
              variant="primary"
              disabled={isLoading}
              className="w-full h-10 mt-2"
            >
              {isLoading ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  Signing in...
                </>
              ) : (
                "Sign in"
              )}
            </Button>
          </form>

          <p className="text-center text-sm text-[#64748B] dark:text-slate-400 pt-3 border-t border-slate-200/80 dark:border-slate-800">
            Don&apos;t have an account?{" "}
            <Link
              href={
                redirectTo !== "/dashboard"
                  ? `/register?next=${encodeURIComponent(redirectTo)}`
                  : "/register"
              }
              className="font-semibold text-[#2563EB] hover:text-[#1D4ED8] dark:text-blue-400"
            >
              Create account
            </Link>
          </p>
        </div>
      </div>
    </div>
  );
}
