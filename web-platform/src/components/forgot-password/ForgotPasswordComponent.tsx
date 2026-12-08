"use client";

import React from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import * as z from "zod";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  ArrowLeft,
  CheckCircle2,
  Eye,
  EyeOff,
  KeyRound,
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
import { cn } from "@/lib/utils";

const emailSchema = z.object({
  email: z.string().email({ message: "Invalid email address" }),
});

const otpSchema = z.object({
  otp: z
    .string()
    .length(6, { message: "OTP must be exactly 6 digits" })
    .regex(/^\d+$/, "Must contain only numbers"),
});

const passwordSchema = z
  .object({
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
  })
  .refine((data) => data.password === data.confirmPassword, {
    message: "Passwords don't match",
    path: ["confirmPassword"],
  });

type Step = "email" | "otp" | "password";

const stepConfig = {
  email: {
    step: 1,
    icon: Mail,
    title: "Reset your password",
    description:
      "Enter your email address and we will send a 6-digit verification code.",
  },
  otp: {
    step: 2,
    icon: ShieldCheck,
    title: "Verify your email",
    description: "Enter the 6-digit code sent to your email address.",
  },
  password: {
    step: 3,
    icon: KeyRound,
    title: "Set a new password",
    description: "Create a strong new password for your MediCare AI account.",
  },
};

export function ForgotPasswordComponent() {
  const router = useRouter();
  const { login } = useAuth();
  const [step, setStep] = React.useState<Step>("email");
  const [isLoading, setIsLoading] = React.useState(false);
  const [userEmail, setUserEmail] = React.useState("");
  const [showPassword, setShowPassword] = React.useState(false);
  const [showConfirmPassword, setShowConfirmPassword] = React.useState(false);

  const emailForm = useForm<z.infer<typeof emailSchema>>({
    resolver: zodResolver(emailSchema),
  });
  const otpForm = useForm<z.infer<typeof otpSchema>>({
    resolver: zodResolver(otpSchema),
  });
  const passwordForm = useForm<z.infer<typeof passwordSchema>>({
    resolver: zodResolver(passwordSchema),
  });

  const onEmailSubmit = async (data: z.infer<typeof emailSchema>) => {
    setIsLoading(true);
    try {
      const response = await fetch("/api/otp/send", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email: data.email }),
      });
      const resData = await response.json();
      if (!response.ok) throw new Error(resData.error || "Failed to send OTP");
      setUserEmail(data.email);
      setStep("otp");
      toast.success("Verification code sent to your email");
    } catch (err) {
      toast.error(
        err instanceof Error
          ? err.message
          : "Failed to send OTP. Please try again."
      );
    } finally {
      setIsLoading(false);
    }
  };

  const onOtpSubmit = async (data: z.infer<typeof otpSchema>) => {
    setIsLoading(true);
    try {
      const response = await fetch("/api/otp/verify", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email: userEmail, otp: data.otp }),
      });
      const resData = await response.json();
      if (!response.ok) throw new Error(resData.error || "Invalid OTP");
      setStep("password");
      toast.success("Code verified");
    } catch (err) {
      toast.error(
        err instanceof Error ? err.message : "Invalid OTP. Please try again."
      );
    } finally {
      setIsLoading(false);
    }
  };

  const onPasswordSubmit = async (data: z.infer<typeof passwordSchema>) => {
    setIsLoading(true);
    try {
      const response = await api.post("/auth/reset-password", {
        email: userEmail,
        password: data.password,
      });
      if (response.data && !response.data.success) {
        throw new Error(response.data.message || "Failed to reset password");
      }
      const loginResponse = await api.post("/auth/login", {
        email: userEmail,
        password: data.password,
      });
      if (loginResponse.data && !loginResponse.data.success) {
        throw new Error(loginResponse.data.message || "Auto-login failed");
      }
      login(loginResponse.data.token, loginResponse.data.user);
      toast.success("Password reset successfully");
      router.push("/dashboard");
    } catch (err) {
      toast.error(
        err instanceof Error
          ? err.message
          : "Failed to reset password. Please try again."
      );
    } finally {
      setIsLoading(false);
    }
  };

  const current = stepConfig[step];

  return (
    <div className="flex min-h-dvh w-full bg-[#f8fafc] dark:bg-[#090e17]">
      {/* Left Brand Panel */}
      <div className="hidden lg:flex lg:w-[46%] bg-[#0f172a] text-white flex-col justify-between p-12 border-r border-slate-800">
        <div>
          <Link href="/" className="inline-block focus:outline-none">
            <BrandLogo inverted size="lg" />
          </Link>
        </div>

        <div className="max-w-md space-y-6">
          <h2 className="text-3xl font-semibold tracking-tight leading-snug text-white">
            Account security &amp; identity verification
          </h2>
          <p className="text-sm leading-relaxed text-slate-300">
            We verify your email address via a time-limited 6-digit code before
            allowing any credential changes.
          </p>

          <div className="space-y-3 pt-2">
            {(["email", "otp", "password"] as Step[]).map((s, i) => {
              const config = stepConfig[s];
              const Icon = config.icon;
              const isCompleted = current.step > i + 1;
              const isCurrent = step === s;
              return (
                <div
                  key={s}
                  className={cn(
                    "flex items-center gap-3 rounded-xl border p-3.5 transition-colors",
                    isCurrent
                      ? "border-teal-500/50 bg-slate-900"
                      : isCompleted
                      ? "border-slate-800 bg-slate-900/40 opacity-80"
                      : "border-slate-800/60 bg-transparent opacity-50"
                  )}
                >
                  <div
                    className={cn(
                      "flex h-8 w-8 items-center justify-center rounded-lg shrink-0",
                      isCompleted
                        ? "bg-emerald-500/20 text-emerald-400"
                        : isCurrent
                        ? "bg-teal-500/20 text-teal-300"
                        : "bg-slate-800 text-slate-400"
                    )}
                  >
                    {isCompleted ? (
                      <CheckCircle2 className="h-4 w-4" />
                    ) : (
                      <Icon className="h-4 w-4" />
                    )}
                  </div>
                  <div>
                    <p className="text-xs font-semibold text-white">
                      Step {i + 1}
                    </p>
                    <p className="text-xs text-slate-400">{config.title}</p>
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        <p className="text-xs text-slate-400">
          Verification codes expire automatically after 5 minutes.
        </p>
      </div>

      {/* Right Form Panel */}
      <div className="flex flex-1 flex-col justify-center px-6 py-10 sm:px-12 bg-white dark:bg-[#090e17]">
        <div className="mx-auto w-full max-w-100 space-y-7">
          <div className="flex items-center justify-between">
            <Link
              href="/login"
              className="inline-flex items-center gap-1.5 text-xs font-medium text-slate-500 hover:text-slate-900 dark:text-slate-400 dark:hover:text-slate-100 transition-colors"
            >
              <ArrowLeft className="h-3.5 w-3.5" />
              Back to sign in
            </Link>
            <div className="lg:hidden">
              <BrandLogo size="sm" />
            </div>
          </div>

          <div>
            <div className="flex items-center gap-1.5 mb-3">
              {[1, 2, 3].map((n) => (
                <div
                  key={n}
                  className={cn(
                    "h-1.5 rounded-full transition-all",
                    n === current.step
                      ? "w-8 bg-teal-600"
                      : n < current.step
                      ? "w-4 bg-emerald-500"
                      : "w-4 bg-slate-200 dark:bg-slate-800"
                  )}
                />
              ))}
            </div>
            <h1 className="text-2xl font-semibold tracking-tight text-slate-900 dark:text-slate-50">
              {current.title}
            </h1>
            <p className="mt-1.5 text-sm text-slate-500 dark:text-slate-400">
              {current.description}
            </p>
          </div>

          {step === "email" && (
            <form
              onSubmit={emailForm.handleSubmit(onEmailSubmit)}
              className="space-y-4"
            >
              <div className="space-y-1.5">
                <Label htmlFor="reset-email">Email address</Label>
                <div className="relative">
                  <Mail className="absolute left-3.5 top-1/2 -translate-y-1/2 h-4 w-4 text-slate-400 pointer-events-none" />
                  <Input
                    id="reset-email"
                    type="email"
                    autoComplete="email"
                    placeholder="you@example.com"
                    className="pl-10"
                    {...emailForm.register("email")}
                  />
                </div>
                {emailForm.formState.errors.email && (
                  <p className="text-xs text-rose-600">
                    {emailForm.formState.errors.email.message}
                  </p>
                )}
              </div>
              <Button
                type="submit"
                variant="primary"
                disabled={isLoading}
                className="w-full h-10"
              >
                {isLoading ? (
                  <>
                    <Loader2 className="h-4 w-4 animate-spin" />
                    Sending code...
                  </>
                ) : (
                  "Send Verification Code"
                )}
              </Button>
            </form>
          )}

          {step === "otp" && (
            <form
              onSubmit={otpForm.handleSubmit(onOtpSubmit)}
              className="space-y-4"
            >
              <div className="rounded-lg border border-teal-200 dark:border-teal-900 bg-teal-50/60 dark:bg-teal-950/30 px-3.5 py-2.5 text-xs text-teal-900 dark:text-teal-200">
                Verification code sent to <strong>{userEmail}</strong>
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="otp">6-digit code</Label>
                <Input
                  id="otp"
                  type="text"
                  inputMode="numeric"
                  maxLength={6}
                  placeholder="000000"
                  className="h-12 text-center text-xl font-semibold tracking-[0.45em] font-mono"
                  {...otpForm.register("otp")}
                />
                {otpForm.formState.errors.otp && (
                  <p className="text-xs text-rose-600">
                    {otpForm.formState.errors.otp.message}
                  </p>
                )}
              </div>
              <Button
                type="submit"
                variant="primary"
                disabled={isLoading}
                className="w-full h-10"
              >
                {isLoading ? (
                  <>
                    <Loader2 className="h-4 w-4 animate-spin" />
                    Verifying...
                  </>
                ) : (
                  "Verify Code"
                )}
              </Button>
              <button
                type="button"
                className="w-full text-xs font-medium text-slate-500 hover:text-teal-700 cursor-pointer"
                onClick={() => {
                  setStep("email");
                  otpForm.reset();
                }}
              >
                Use a different email address
              </button>
            </form>
          )}

          {step === "password" && (
            <form
              onSubmit={passwordForm.handleSubmit(onPasswordSubmit)}
              className="space-y-4"
            >
              <div className="space-y-1.5">
                <Label htmlFor="newPassword">New password</Label>
                <div className="relative">
                  <Lock className="absolute left-3.5 top-1/2 -translate-y-1/2 h-4 w-4 text-slate-400 pointer-events-none" />
                  <Input
                    id="newPassword"
                    type={showPassword ? "text" : "password"}
                    autoComplete="new-password"
                    placeholder="••••••••"
                    className="pl-10 pr-10"
                    {...passwordForm.register("password")}
                  />
                  <button
                    type="button"
                    onClick={() => setShowPassword(!showPassword)}
                    className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600 cursor-pointer"
                  >
                    {showPassword ? (
                      <EyeOff className="h-4 w-4" />
                    ) : (
                      <Eye className="h-4 w-4" />
                    )}
                  </button>
                </div>
                {passwordForm.formState.errors.password && (
                  <p className="text-xs text-rose-600">
                    {passwordForm.formState.errors.password.message}
                  </p>
                )}
              </div>

              <div className="space-y-1.5">
                <Label htmlFor="confirmPassword">Confirm new password</Label>
                <div className="relative">
                  <Lock className="absolute left-3.5 top-1/2 -translate-y-1/2 h-4 w-4 text-slate-400 pointer-events-none" />
                  <Input
                    id="confirmPassword"
                    type={showConfirmPassword ? "text" : "password"}
                    autoComplete="new-password"
                    placeholder="••••••••"
                    className="pl-10 pr-10"
                    {...passwordForm.register("confirmPassword")}
                  />
                  <button
                    type="button"
                    onClick={() =>
                      setShowConfirmPassword(!showConfirmPassword)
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
                {passwordForm.formState.errors.confirmPassword && (
                  <p className="text-xs text-rose-600">
                    {passwordForm.formState.errors.confirmPassword.message}
                  </p>
                )}
              </div>

              <Button
                type="submit"
                variant="primary"
                disabled={isLoading}
                className="w-full h-10"
              >
                {isLoading ? (
                  <>
                    <Loader2 className="h-4 w-4 animate-spin" />
                    Resetting password...
                  </>
                ) : (
                  "Reset Password"
                )}
              </Button>
            </form>
          )}
        </div>
      </div>
    </div>
  );
}
