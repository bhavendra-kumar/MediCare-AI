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
  FileText,
  Loader2,
  Lock,
  Mail,
  ShieldCheck,
  Stethoscope,
  User,
} from "lucide-react";
import { toast } from "sonner";
import api from "@/services/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { BrandLogo } from "@/components/ui/brand-logo";
import { GoogleAuthButton } from "@/components/auth/GoogleAuthButton";

const registerSchema = z
  .object({
    fullName: z
      .string()
      .min(2, { message: "Name must be at least 2 characters" }),
    email: z.string().email({ message: "Invalid email address" }),
    password: z
      .string()
      .min(8, { message: "Password must be at least 8 characters" })
      .regex(/[A-Z]/, { message: "Must contain at least one uppercase letter" })
      .regex(/[a-z]/, { message: "Must contain at least one lowercase letter" })
      .regex(/[0-9]/, { message: "Must contain at least one number" })
      .regex(/[^A-Za-z0-9]/, {
        message: "Must contain at least one special character",
      }),
    confirmPassword: z.string(),
    acceptTerms: z.boolean().refine((val) => val === true, {
      message: "You must accept the terms and privacy policy",
    }),
  })
  .refine((data) => data.password === data.confirmPassword, {
    message: "Passwords don't match",
    path: ["confirmPassword"],
  });

type RegisterFormValues = z.infer<typeof registerSchema>;

const perks = [
  {
    icon: FileText,
    title: "Structured Lab Insights",
    desc: "Upload PDFs or lab images for plain-language explanations.",
  },
  {
    icon: Stethoscope,
    title: "Specialist Booking",
    desc: "Schedule online consultations across preferred languages.",
  },
  {
    icon: ShieldCheck,
    title: "Encrypted & Private",
    desc: "Protected records designed around patient trust.",
  },
];

export function RegisterComponent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const redirectTo = getSafeRedirectPath(searchParams.get("next"));
  const [isLoading, setIsLoading] = React.useState(false);
  const [showPassword, setShowPassword] = React.useState(false);
  const [showConfirmPassword, setShowConfirmPassword] = React.useState(false);

  const {
    register,
    handleSubmit,
    formState: { errors, touchedFields },
  } = useForm<RegisterFormValues>({
    resolver: zodResolver(registerSchema),
    mode: "onChange",
  });

  const onSubmit = async (data: RegisterFormValues) => {
    setIsLoading(true);
    try {
      const response = await api.post("/auth/signup", {
        name: data.fullName,
        email: data.email,
        password: data.password,
      });

      if (response.data && response.data.success) {
        toast.success("Account created successfully. Please sign in.");
        router.push(
          redirectTo !== "/dashboard"
            ? `/login?next=${encodeURIComponent(redirectTo)}`
            : "/login"
        );
      } else {
        toast.error(
          response.data.message || "Registration failed. Please try again."
        );
      }
    } catch (err) {
      const error = err as { response?: { data?: { message?: string } } };
      toast.error(
        error.response?.data?.message ||
          "Registration failed. Please try again."
      );
    } finally {
      setIsLoading(false);
    }
  };

  const getFieldBorder = (hasError: boolean, isTouched: boolean) => {
    if (hasError)
      return "border-rose-400 focus-visible:border-rose-500 focus-visible:ring-rose-500/15";
    if (isTouched && !hasError)
      return "border-emerald-500/70 focus-visible:border-emerald-600";
    return "";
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
          <h2 className="font-display text-3xl font-bold tracking-tight leading-snug text-white">
            Start managing your medical records and care with clarity.
          </h2>
          <p className="text-sm leading-relaxed text-slate-300">
            Create your patient account in under a minute to organize lab
            reports, track health insights, and access AI assistance.
          </p>

          <div className="space-y-4 pt-2">
            {perks.map(({ icon: Icon, title, desc }) => (
              <div
                key={title}
                className="flex items-start gap-3.5 rounded-2xl border border-white/10 bg-[#1E293B]/70 backdrop-blur-md p-4"
              >
                <div className="ios-glass-sidebar-active flex h-8 w-8 shrink-0 items-center justify-center rounded-lg text-[#93C5FD]">
                  <Icon className="h-4 w-4" />
                </div>
                <div>
                  <p className="text-sm font-semibold text-white">{title}</p>
                  <p className="text-xs text-slate-400 mt-0.5">{desc}</p>
                </div>
              </div>
            ))}
          </div>
        </div>

        <p className="text-xs text-slate-400">
          Your personal health documents remain under your control.
        </p>
      </div>

      {/* Right Form Panel */}
      <div className="flex flex-1 flex-col justify-center px-5 py-10 sm:px-10 dashboard-canvas overflow-y-auto">
        <div className="dashboard-card mx-auto w-full max-w-md p-7 sm:p-8 space-y-7">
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
              Create your account
            </h1>
            <p className="mt-1.5 text-sm text-[#64748B] dark:text-slate-400">
              Get started with MediCare AI in less than a minute.
            </p>
          </div>

          <div className="space-y-3">
            <GoogleAuthButton
              mode="signup"
              disabled={isLoading}
              redirectTo={redirectTo}
            />
            <p className="text-[11px] text-center text-[#64748B] dark:text-slate-400">
              By continuing with Google, you agree to our{" "}
              <Link href="/terms" className="text-[#2563EB] hover:underline dark:text-blue-400">
                Terms
              </Link>{" "}
              and{" "}
              <Link href="/privacy" className="text-[#2563EB] hover:underline dark:text-blue-400">
                Privacy Policy
              </Link>
              .
            </p>

            <div className="relative flex items-center pt-1">
              <div className="grow border-t border-slate-200/80 dark:border-slate-800" />
              <span className="mx-3 shrink text-xs font-medium uppercase tracking-wider text-slate-400">
                or register with email
              </span>
              <div className="grow border-t border-slate-200/80 dark:border-slate-800" />
            </div>
          </div>

          <form className="space-y-4" onSubmit={handleSubmit(onSubmit)}>
            <div className="space-y-1.5">
              <Label htmlFor="fullName">Full name</Label>
              <div className="relative">
                <User className="absolute left-3.5 top-1/2 -translate-y-1/2 h-4 w-4 text-slate-400 pointer-events-none" />
                <Input
                  id="fullName"
                  type="text"
                  autoComplete="name"
                  placeholder="Alex Morgan"
                  className={`pl-10 pr-9 ${getFieldBorder(
                    !!errors.fullName,
                    !!touchedFields.fullName
                  )}`}
                  {...register("fullName")}
                />
                {!errors.fullName && touchedFields.fullName && (
                  <CheckCircle2 className="absolute right-3 top-1/2 -translate-y-1/2 h-4 w-4 text-emerald-600 pointer-events-none" />
                )}
              </div>
              {errors.fullName && (
                <p className="text-xs text-rose-600">
                  {errors.fullName.message}
                </p>
              )}
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="email">Email address</Label>
              <div className="relative">
                <Mail className="absolute left-3.5 top-1/2 -translate-y-1/2 h-4 w-4 text-slate-400 pointer-events-none" />
                <Input
                  id="email"
                  type="email"
                  autoComplete="email"
                  placeholder="you@example.com"
                  className={`pl-10 pr-9 ${getFieldBorder(
                    !!errors.email,
                    !!touchedFields.email
                  )}`}
                  {...register("email")}
                />
                {!errors.email && touchedFields.email && (
                  <CheckCircle2 className="absolute right-3 top-1/2 -translate-y-1/2 h-4 w-4 text-emerald-600 pointer-events-none" />
                )}
              </div>
              {errors.email && (
                <p className="text-xs text-rose-600">{errors.email.message}</p>
              )}
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="password">Password</Label>
              <div className="relative">
                <Lock className="absolute left-3.5 top-1/2 -translate-y-1/2 h-4 w-4 text-slate-400 pointer-events-none" />
                <Input
                  id="password"
                  type={showPassword ? "text" : "password"}
                  autoComplete="new-password"
                  placeholder="8+ chars, upper, lower, number & symbol"
                  className={`pl-10 pr-10 ${getFieldBorder(
                    !!errors.password,
                    !!touchedFields.password
                  )}`}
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

            <div className="space-y-1.5">
              <Label htmlFor="confirmPassword">Confirm password</Label>
              <div className="relative">
                <Lock className="absolute left-3.5 top-1/2 -translate-y-1/2 h-4 w-4 text-slate-400 pointer-events-none" />
                <Input
                  id="confirmPassword"
                  type={showConfirmPassword ? "text" : "password"}
                  autoComplete="new-password"
                  placeholder="Re-enter your password"
                  className={`pl-10 pr-10 ${getFieldBorder(
                    !!errors.confirmPassword,
                    !!touchedFields.confirmPassword
                  )}`}
                  {...register("confirmPassword")}
                />
                <button
                  type="button"
                  onClick={() => setShowConfirmPassword(!showConfirmPassword)}
                  aria-label={
                    showConfirmPassword ? "Hide password" : "Show password"
                  }
                  className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600 cursor-pointer"
                >
                  {showConfirmPassword ? (
                    <EyeOff className="h-4 w-4" />
                  ) : (
                    <Eye className="h-4 w-4" />
                  )}
                </button>
              </div>
              {errors.confirmPassword && (
                <p className="text-xs text-rose-600">
                  {errors.confirmPassword.message}
                </p>
              )}
            </div>

            <div className="flex items-start gap-2.5 pt-1">
              <input
                id="acceptTerms"
                type="checkbox"
                className="mt-0.5 h-4 w-4 rounded border-[#CBD5E1] text-[#2563EB] focus:ring-[#2563EB]/20 cursor-pointer shrink-0"
                {...register("acceptTerms")}
              />
              <label
                htmlFor="acceptTerms"
                className="text-xs sm:text-sm text-[#64748B] dark:text-slate-400 cursor-pointer leading-snug"
              >
                I agree to the{" "}
                <Link
                  href="/terms"
                  className="font-semibold text-[#2563EB] hover:underline dark:text-blue-400"
                >
                  Terms of Service
                </Link>{" "}
                and{" "}
                <Link
                  href="/privacy"
                  className="font-semibold text-[#2563EB] hover:underline dark:text-blue-400"
                >
                  Privacy Policy
                </Link>
              </label>
            </div>
            {errors.acceptTerms && (
              <p className="text-xs text-rose-600">
                {errors.acceptTerms.message}
              </p>
            )}

            <Button
              type="submit"
              variant="primary"
              disabled={isLoading}
              className="w-full h-10 mt-1"
            >
              {isLoading ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  Creating account...
                </>
              ) : (
                "Create free account"
              )}
            </Button>
          </form>

          <p className="text-center text-sm text-[#64748B] dark:text-slate-400 pt-3 border-t border-slate-200/80 dark:border-slate-800">
            Already have an account?{" "}
            <Link
              href={
                redirectTo !== "/dashboard"
                  ? `/login?next=${encodeURIComponent(redirectTo)}`
                  : "/login"
              }
              className="font-semibold text-[#2563EB] hover:text-[#1D4ED8] dark:text-blue-400"
            >
              Sign in
            </Link>
          </p>
        </div>
      </div>
    </div>
  );
}
