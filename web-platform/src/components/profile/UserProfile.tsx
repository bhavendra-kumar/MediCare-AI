"use client";

import React, { useEffect, useRef, useState } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import * as z from "zod";
import {
  AlertTriangle,
  ArrowLeft,
  Calendar,
  Camera,
  CheckCircle2,
  Droplets,
  FileText,
  HeartPulse,
  KeyRound,
  Loader2,
  Mail,
  MailCheck,
  MapPin,
  Pencil,
  Phone,
  Save,
  ScanLine,
  ShieldAlert,
  ShieldCheck,
  User as UserIcon,
  X,
} from "lucide-react";
import { toast } from "sonner";
import api from "@/services/api";
import { useAuth } from "@/context/AuthContext";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Avatar, AvatarFallback, AvatarImage } from "@/components/ui/avatar";
import { Badge } from "@/components/ui/badge";
import { ConfirmAlertDialog } from "@/components/ui/alert-dialog";
import {
  formatClinicalDate,
  getUserProfileExtras,
  saveUserProfileExtras,
} from "@/lib/clinical";

const profileSchema = z.object({
  fullName: z.string().min(2, "Name must be at least 2 characters"),
  email: z.string().email("Invalid email address"),
  phone: z.string().optional(),
  dateOfBirth: z.string().optional(),
  bloodGroup: z.string().optional(),
  allergies: z.string().optional(),
  emergencyContact: z.string().optional(),
  address: z.string().optional(),
});

type ProfileFormValues = z.infer<typeof profileSchema>;

export function UserProfile() {
  const { user, updateUser } = useAuth();
  const [detailsMode, setDetailsMode] = useState<"view" | "edit" | "save">("view");
  const [pendingValues, setPendingValues] = useState<ProfileFormValues | null>(null);
  const [saveConfirmOpen, setSaveConfirmOpen] = useState(false);
  const [pendingAvatar, setPendingAvatar] = useState<string | null>(null);
  const [savedDetails, setSavedDetails] = useState<ProfileFormValues>({
    fullName: user?.name || "",
    email: user?.email || "",
    phone: "",
    dateOfBirth: "",
    bloodGroup: "",
    allergies: "",
    emergencyContact: "",
    address: "",
  });
  const [isSaving, setIsSaving] = useState(false);
  const [stats, setStats] = useState({
    reports: 0,
    appointments: 0,
    skin: 0,
  });

  // Email verification state
  const [activeEmail, setActiveEmail] = useState(user?.email || "");
  const [isEmailVerified, setIsEmailVerified] = useState(false);
  const [verifiedAt, setVerifiedAt] = useState("");
  const [otpSent, setOtpSent] = useState(false);
  const [otpCode, setOtpCode] = useState("");
  const [isSendingOtp, setIsSendingOtp] = useState(false);
  const [isVerifyingOtp, setIsVerifyingOtp] = useState(false);

  const fileInputRef = useRef<HTMLInputElement>(null);

  const {
    register,
    handleSubmit,
    reset,
    formState: { errors, dirtyFields },
  } = useForm<ProfileFormValues>({
    resolver: zodResolver(profileSchema),
    defaultValues: {
      fullName: user?.name || "",
      email: user?.email || "",
      phone: "",
      dateOfBirth: "",
      bloodGroup: "",
      allergies: "",
      emergencyContact: "",
      address: "",
    },
  });

  useEffect(() => {
    let active = true;

    const hydrate = async () => {
      let profileName = user?.name || "";
      let profileEmail = user?.email || "";

      try {
        const [profileRes, dashRes] = await Promise.allSettled([
          api.get("/auth/profile"),
          api.get("/dashboard/health-score"),
        ]);

        if (!active) return;

        if (
          profileRes.status === "fulfilled" &&
          profileRes.value.data?.success &&
          profileRes.value.data.user
        ) {
          profileName = profileRes.value.data.user.name || profileName;
          profileEmail = profileRes.value.data.user.email || profileEmail;
        }

        if (dashRes.status === "fulfilled" && dashRes.value.data?.success) {
          const d = dashRes.value.data.data;
          setStats({
            reports: d?.reports_count ?? 0,
            appointments: d?.appointments_count ?? 0,
            skin: d?.skin_analysis_count ?? 0,
          });
        }
      } catch {
        // Fallback to local auth user
      }

      if (!active) return;

      const extras = getUserProfileExtras(profileEmail);
      setActiveEmail(profileEmail);
      setIsEmailVerified(Boolean(extras.emailVerified));
      setVerifiedAt(extras.verifiedAt || "");

      const hydratedValues: ProfileFormValues = {
        fullName: profileName,
        email: profileEmail,
        phone: extras.phone,
        dateOfBirth: extras.dateOfBirth,
        bloodGroup: extras.bloodGroup,
        allergies: extras.allergies,
        emergencyContact: extras.emergencyContact,
        address: extras.address,
      };
      setSavedDetails(hydratedValues);
      reset(hydratedValues);
    };

    hydrate();
    return () => {
      active = false;
    };
  }, [user?.email, user?.name, reset]);

  const handlePhotoUpload = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    if (file.size > 2 * 1024 * 1024) {
      toast.error("Image must be smaller than 2 MB.");
      return;
    }
    const reader = new FileReader();
    reader.onloadend = () => {
      setPendingAvatar(reader.result as string);
    };
    reader.readAsDataURL(file);
    e.target.value = "";
  };

  const handleConfirmAvatarSave = async () => {
    if (!pendingAvatar) return;
    const nextAvatar = pendingAvatar;
    updateUser({ avatar: nextAvatar });
    try {
      await api.put("/auth/profile", { avatar: nextAvatar });
    } catch {
      // Local state already updated
    }
    setPendingAvatar(null);
    toast.success("Profile photo saved");
  };

  const handleSendVerificationOtp = async () => {
    const targetEmail = (activeEmail || user?.email || "").trim();
    if (!targetEmail) {
      toast.error("Please enter and save a valid email address first.");
      return;
    }

    setIsSendingOtp(true);
    try {
      const res = await fetch("/api/otp/send", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email: targetEmail, purpose: "verify_email" }),
      });
      const data = await res.json();

      if (!res.ok) {
        toast.error(data.error || "Failed to send verification code");
        return;
      }

      setOtpSent(true);
      setOtpCode("");
      if (data._debugOtp) {
        toast.info(`Verification code (dev mode): ${data._debugOtp}`);
      } else {
        toast.success(`Verification code sent to ${targetEmail}`);
      }
    } catch {
      toast.error("Unable to send verification code right now.");
    } finally {
      setIsSendingOtp(false);
    }
  };

  const handleVerifyEmailOtp = async (e: React.FormEvent) => {
    e.preventDefault();
    const targetEmail = (activeEmail || user?.email || "").trim();
    const cleanedOtp = otpCode.trim();

    if (!cleanedOtp || cleanedOtp.length !== 6) {
      toast.error("Please enter the 6-digit verification code.");
      return;
    }

    setIsVerifyingOtp(true);
    try {
      const res = await fetch("/api/otp/verify", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email: targetEmail, otp: cleanedOtp, purpose: "verify_email" }),
      });
      const data = await res.json();

      if (!res.ok) {
        toast.error(data.error || "Invalid verification code");
        return;
      }

      const timestamp = new Date().toISOString();
      saveUserProfileExtras(targetEmail, {
        emailVerified: true,
        verifiedAt: timestamp,
      });
      setIsEmailVerified(true);
      setVerifiedAt(timestamp);
      setOtpSent(false);
      setOtpCode("");
      toast.success("Email address verified successfully");
    } catch {
      toast.error("Verification failed. Please try again.");
    } finally {
      setIsVerifyingOtp(false);
    }
  };

  const handleReviewBeforeSave = (data: ProfileFormValues) => {
    setPendingValues(data);
    setDetailsMode("save");
  };

  const handleConfirmSave = async () => {
    const data = pendingValues;
    if (!data) return;
    setIsSaving(true);
    try {
      const normalizedEmail = data.email.trim();
      const emailChanged =
        normalizedEmail.toLowerCase() !==
        (activeEmail || user?.email || "").toLowerCase();

      updateUser({
        name: data.fullName,
        email: normalizedEmail,
      });
      try {
        await api.put("/auth/profile", { name: data.fullName.trim() });
      } catch {
        // Local storage backup still succeeds
      }

      const existingExtras = getUserProfileExtras(normalizedEmail);
      const nextVerified = emailChanged
        ? Boolean(existingExtras.emailVerified)
        : isEmailVerified;
      const nextVerifiedAt = emailChanged
        ? existingExtras.verifiedAt || ""
        : verifiedAt;

      saveUserProfileExtras(normalizedEmail, {
        phone: data.phone || "",
        dateOfBirth: data.dateOfBirth || "",
        bloodGroup: data.bloodGroup || "",
        allergies: data.allergies || "",
        emergencyContact: data.emergencyContact || "",
        address: data.address || "",
        emailVerified: nextVerified,
        verifiedAt: nextVerifiedAt,
      });

      setActiveEmail(normalizedEmail);
      setIsEmailVerified(nextVerified);
      setVerifiedAt(nextVerifiedAt);
      if (emailChanged) {
        setOtpSent(false);
        setOtpCode("");
      }

      setSavedDetails(data);
      reset(data);
      setPendingValues(null);
      setSaveConfirmOpen(false);
      setDetailsMode("view");
      toast.success("Patient profile saved");
    } catch {
      toast.error("Failed to update profile");
    } finally {
      setIsSaving(false);
    }
  };

  const handleCancelEdit = () => {
    const emailToRestore = activeEmail || user?.email || "";
    const extras = getUserProfileExtras(emailToRestore);
    reset({
      fullName: user?.name || "",
      email: emailToRestore,
      phone: extras.phone,
      dateOfBirth: extras.dateOfBirth,
      bloodGroup: extras.bloodGroup,
      allergies: extras.allergies,
      emergencyContact: extras.emergencyContact,
      address: extras.address,
    });
    setPendingValues(null);
    setDetailsMode("view");
    toast.info("Profile changes discarded");
  };

  const initials = (user?.name || "U")
    .split(" ")
    .filter(Boolean)
    .map((p) => p[0])
    .join("")
    .slice(0, 2)
    .toUpperCase();

  return (
    <div className="max-w-5xl mx-auto space-y-6 pb-10">
      {/* Page Header */}
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-4">
        <div>
          <h1 className="font-display text-2xl sm:text-3xl font-bold tracking-tight text-[#111827] dark:text-slate-50">
            Patient Profile
          </h1>
          <p className="mt-1 text-sm text-[#64748B] dark:text-slate-400">
            Manage your personal details, verify your email, and keep emergency
            and baseline medical notes up to date.
          </p>
        </div>

        <Badge
          variant={isEmailVerified ? "success" : "warning"}
          className="self-start sm:self-auto py-1 px-3"
        >
          {isEmailVerified ? (
            <>
              <ShieldCheck className="h-3.5 w-3.5" />
              Email Verified
            </>
          ) : (
            <>
              <ShieldAlert className="h-3.5 w-3.5" />
              Email Unverified
            </>
          )}
        </Badge>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* Left Identity & Records Column */}
        <div className="lg:col-span-4 space-y-6">
          {/* Midnight Navy Patient Identity Card */}
          <div className="rounded-2xl bg-[#0F172A] text-white p-6 border border-slate-800 shadow-[0_6px_20px_-4px_rgba(15,23,42,0.28)] flex flex-col items-center text-center">
            <div className="relative mb-4">
              <Avatar className="h-24 w-24 border-2 border-white/20 shadow-lg">
                <AvatarImage
                  src={user?.avatar || ""}
                  alt={user?.name || "User"}
                />
                <AvatarFallback className="text-2xl font-display font-bold bg-[#1E3A8A] text-white">
                  {initials}
                </AvatarFallback>
              </Avatar>
              <input
                ref={fileInputRef}
                type="file"
                accept="image/png,image/jpeg,image/webp"
                className="hidden"
                onChange={handlePhotoUpload}
              />
              <button
                type="button"
                onClick={() => fileInputRef.current?.click()}
                aria-label="Change profile photo"
                className="ios-glass-base ios-glass-primary absolute bottom-0 right-0 flex h-8 w-8 items-center justify-center rounded-full cursor-pointer"
              >
                <Camera className="h-3.5 w-3.5" />
              </button>
            </div>

            <h2 className="font-display text-lg font-bold text-white capitalize">
              {user?.name || "Patient"}
            </h2>
            <p className="text-xs text-slate-300 mt-0.5 truncate max-w-full">
              {activeEmail || user?.email || ""}
            </p>

            <div className="mt-3">
              {isEmailVerified ? (
                <span className="inline-flex items-center gap-1.5 rounded-full bg-[#10B981]/20 border border-[#10B981]/40 px-3 py-1 text-xs font-semibold text-[#34D399]">
                  <CheckCircle2 className="h-3.5 w-3.5" />
                  Verified Account
                </span>
              ) : (
                <span className="inline-flex items-center gap-1.5 rounded-full bg-amber-500/20 border border-amber-400/40 px-3 py-1 text-xs font-semibold text-amber-300">
                  <ShieldAlert className="h-3.5 w-3.5" />
                  Verification Pending
                </span>
              )}
            </div>

            <button
              type="button"
              onClick={() => fileInputRef.current?.click()}
              className="mt-5 w-full rounded-full bg-white/10 hover:bg-white/15 border border-white/15 py-2 text-xs font-semibold text-white transition-colors cursor-pointer"
            >
              Change Photo
            </button>
          </div>

          {/* Account Records Card */}
          <Card>
            <CardHeader className="pb-3 border-b border-slate-200/80 dark:border-slate-800">
              <CardTitle className="font-display text-sm text-[#111827] dark:text-slate-100">
                Account Records
              </CardTitle>
            </CardHeader>
            <CardContent className="pt-4 space-y-2.5">
              {[
                {
                  label: "Medical Reports",
                  value: stats.reports,
                  icon: FileText,
                },
                {
                  label: "Appointments",
                  value: stats.appointments,
                  icon: Calendar,
                },
                {
                  label: "Skin Assessments",
                  value: stats.skin,
                  icon: ScanLine,
                },
              ].map((item) => (
                <div
                  key={item.label}
                  className="dashboard-inner-box flex items-center justify-between px-3.5 py-2.5"
                >
                  <div className="flex items-center gap-2.5">
                    <div className="flex h-7.5 w-7.5 items-center justify-center rounded-full bg-[#EEF2FF] text-[#4F46E5] dark:bg-indigo-950/60 dark:text-indigo-300">
                      <item.icon className="h-3.5 w-3.5" />
                    </div>
                    <span className="text-xs sm:text-sm font-medium text-[#64748B] dark:text-slate-300">
                      {item.label}
                    </span>
                  </div>
                  <span className="font-display text-sm font-bold text-[#111827] dark:text-slate-100 tabular-nums">
                    {item.value}
                  </span>
                </div>
              ))}
            </CardContent>
          </Card>
        </div>

        {/* Right Column: Email Verification + Personal & Medical Form */}
        <div className="lg:col-span-8 space-y-6">
          {/* Email Verification Section */}
          <Card
            className={
              isEmailVerified
                ? "overflow-hidden border-t-4 border-t-[#10B981]"
                : "overflow-hidden border-t-4 border-t-[#2563EB]"
            }
          >
            <CardHeader className="pb-3 border-b border-slate-200/80 dark:border-slate-800">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2.5">
                  <div
                    className={
                      isEmailVerified
                        ? "flex h-9 w-9 items-center justify-center rounded-full bg-emerald-50 text-[#10B981] dark:bg-emerald-950/60 dark:text-emerald-400"
                        : "flex h-9 w-9 items-center justify-center rounded-full bg-[#EEF2FF] text-[#4F46E5] dark:bg-indigo-950/60 dark:text-indigo-300"
                    }
                  >
                    <MailCheck className="h-4.5 w-4.5" />
                  </div>
                  <div>
                    <CardTitle className="font-display text-base text-[#111827] dark:text-slate-100">
                      Email Verification
                    </CardTitle>
                    <CardDescription>
                      Confirm ownership of your email for account security &amp;
                      alerts
                    </CardDescription>
                  </div>
                </div>

                <Badge variant={isEmailVerified ? "success" : "teal"}>
                  {isEmailVerified ? "Verified" : "Verification Required"}
                </Badge>
              </div>
            </CardHeader>

            <CardContent className="pt-5 space-y-4">
              {isEmailVerified ? (
                <div className="dashboard-inner-box p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
                  <div className="flex items-start gap-3 min-w-0">
                    <CheckCircle2 className="h-5 w-5 text-[#10B981] shrink-0 mt-0.5" />
                    <div className="min-w-0">
                      <p className="text-sm font-semibold text-[#111827] dark:text-slate-100 truncate">
                        {activeEmail || user?.email}
                      </p>
                      <p className="text-xs text-[#64748B] dark:text-slate-400 mt-0.5">
                        {verifiedAt
                          ? `Verified on ${formatClinicalDate(verifiedAt)}`
                          : "Your email address is verified."}
                      </p>
                    </div>
                  </div>
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    onClick={() => {
                      setIsEmailVerified(false);
                      handleSendVerificationOtp();
                    }}
                    disabled={isSendingOtp}
                  >
                    {isSendingOtp ? (
                      <>
                        <Loader2 className="h-3.5 w-3.5 animate-spin" />
                        Sending...
                      </>
                    ) : (
                      "Re-verify Email"
                    )}
                  </Button>
                </div>
              ) : (
                <div className="space-y-4">
                  <div className="dashboard-inner-box p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
                    <div className="min-w-0">
                      <p className="text-sm font-semibold text-[#111827] dark:text-slate-100 truncate">
                        {activeEmail || user?.email || "No email set"}
                      </p>
                      <p className="text-xs text-[#64748B] dark:text-slate-400 mt-0.5">
                        Send a 6-digit verification code to confirm this email
                        address.
                      </p>
                    </div>
                    <Button
                      type="button"
                      size="sm"
                      onClick={handleSendVerificationOtp}
                      disabled={isSendingOtp}
                    >
                      {isSendingOtp ? (
                        <>
                          <Loader2 className="h-3.5 w-3.5 animate-spin" />
                          Sending...
                        </>
                      ) : otpSent ? (
                        "Resend Code"
                      ) : (
                        "Send Verification Code"
                      )}
                    </Button>
                  </div>

                  {otpSent && (
                    <form
                      onSubmit={handleVerifyEmailOtp}
                      className="dashboard-inner-box p-4 flex flex-col sm:flex-row items-stretch sm:items-end gap-3"
                    >
                      <div className="flex-1 space-y-1.5">
                        <Label htmlFor="profile-otp">
                          Enter 6-digit verification code
                        </Label>
                        <div className="relative">
                          <KeyRound className="absolute left-3.5 top-1/2 -translate-y-1/2 h-4 w-4 text-[#64748B] pointer-events-none" />
                          <Input
                            id="profile-otp"
                            type="text"
                            inputMode="numeric"
                            maxLength={6}
                            value={otpCode}
                            onChange={(e) =>
                              setOtpCode(e.target.value.replace(/\D/g, ""))
                            }
                            placeholder="000000"
                            className="pl-10 font-mono tracking-[0.35em] font-semibold"
                          />
                        </div>
                      </div>
                      <Button type="submit" disabled={isVerifyingOtp}>
                        {isVerifyingOtp ? (
                          <>
                            <Loader2 className="h-4 w-4 animate-spin" />
                            Verifying...
                          </>
                        ) : (
                          "Verify Email"
                        )}
                      </Button>
                    </form>
                  )}
                </div>
              )}
            </CardContent>
          </Card>

          {/* Personal & Medical Details Card */}
          <Card>
            <CardHeader className="border-b border-slate-200/80 dark:border-slate-800">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="flex items-center gap-2.5">
                  <div
                    className={
                      detailsMode === "save"
                        ? "flex h-9 w-9 items-center justify-center rounded-full bg-emerald-50 text-[#10B981] dark:bg-emerald-950/60 dark:text-emerald-400"
                        : "flex h-9 w-9 items-center justify-center rounded-full bg-[#EEF2FF] text-[#4F46E5] dark:bg-indigo-950/60 dark:text-indigo-300"
                    }
                  >
                    {detailsMode === "save" ? (
                      <CheckCircle2 className="h-4.5 w-4.5" />
                    ) : (
                      <HeartPulse className="h-4.5 w-4.5" />
                    )}
                  </div>
                  <div>
                    <CardTitle className="font-display text-base text-[#111827] dark:text-slate-100">
                      {detailsMode === "view"
                        ? "Personal & Medical Details"
                        : detailsMode === "edit"
                        ? "Edit Personal & Medical Details"
                        : "Review & Save Profile Changes"}
                    </CardTitle>
                    <CardDescription>
                      {detailsMode === "view"
                        ? "Your saved contact information and baseline clinical notes."
                        : detailsMode === "edit"
                        ? "Update your details below, then review before saving."
                        : "Confirm your updated information below to save your profile."}
                    </CardDescription>
                  </div>
                </div>

                {detailsMode === "view" ? (
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    onClick={() => {
                      setDetailsMode("edit");
                      toast.info("Editing mode enabled. Update your details below.");
                    }}
                  >
                    <Pencil className="h-3.5 w-3.5" />
                    Edit Details
                  </Button>
                ) : detailsMode === "edit" ? (
                  <Badge variant="teal">Edit Mode</Badge>
                ) : (
                  <Badge variant="success">Ready to Save</Badge>
                )}
              </div>
            </CardHeader>

            <CardContent className="pt-6">
              {/* INTERFACE 1: Clean Read-Only Summary View */}
              {detailsMode === "view" && (
                <div className="space-y-6">
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5">
                    <div className="dashboard-inner-box p-3.5 flex items-start gap-3">
                      <div className="flex h-8 w-8 items-center justify-center rounded-full bg-[#EEF2FF] text-[#4F46E5] dark:bg-indigo-950/60 dark:text-indigo-300 shrink-0">
                        <UserIcon className="h-4 w-4" />
                      </div>
                      <div className="min-w-0">
                        <p className="text-[11px] font-semibold uppercase tracking-wider text-[#64748B] dark:text-slate-400">
                          Full Name
                        </p>
                        <p className="mt-0.5 text-sm font-semibold text-[#111827] dark:text-slate-100 truncate">
                          {savedDetails.fullName || "Not set"}
                        </p>
                      </div>
                    </div>

                    <div className="dashboard-inner-box p-3.5 flex items-start gap-3">
                      <div className="flex h-8 w-8 items-center justify-center rounded-full bg-[#EEF2FF] text-[#4F46E5] dark:bg-indigo-950/60 dark:text-indigo-300 shrink-0">
                        <Mail className="h-4 w-4" />
                      </div>
                      <div className="min-w-0 flex-1">
                        <div className="flex items-center justify-between gap-2">
                          <p className="text-[11px] font-semibold uppercase tracking-wider text-[#64748B] dark:text-slate-400">
                            Email Address
                          </p>
                          {isEmailVerified && (
                            <span className="text-[11px] font-semibold text-[#10B981]">
                              Verified
                            </span>
                          )}
                        </div>
                        <p className="mt-0.5 text-sm font-semibold text-[#111827] dark:text-slate-100 truncate">
                          {savedDetails.email || "Not set"}
                        </p>
                      </div>
                    </div>

                    <div className="dashboard-inner-box p-3.5 flex items-start gap-3">
                      <div className="flex h-8 w-8 items-center justify-center rounded-full bg-[#EEF2FF] text-[#4F46E5] dark:bg-indigo-950/60 dark:text-indigo-300 shrink-0">
                        <Phone className="h-4 w-4" />
                      </div>
                      <div className="min-w-0">
                        <p className="text-[11px] font-semibold uppercase tracking-wider text-[#64748B] dark:text-slate-400">
                          Phone Number
                        </p>
                        <p className="mt-0.5 text-sm font-medium text-[#111827] dark:text-slate-100 truncate">
                          {savedDetails.phone || (
                            <span className="text-[#94A3B8] font-normal">
                              Not added yet
                            </span>
                          )}
                        </p>
                      </div>
                    </div>

                    <div className="dashboard-inner-box p-3.5 flex items-start gap-3">
                      <div className="flex h-8 w-8 items-center justify-center rounded-full bg-[#EEF2FF] text-[#4F46E5] dark:bg-indigo-950/60 dark:text-indigo-300 shrink-0">
                        <Calendar className="h-4 w-4" />
                      </div>
                      <div className="min-w-0">
                        <p className="text-[11px] font-semibold uppercase tracking-wider text-[#64748B] dark:text-slate-400">
                          Date of Birth
                        </p>
                        <p className="mt-0.5 text-sm font-medium text-[#111827] dark:text-slate-100 truncate">
                          {savedDetails.dateOfBirth ? (
                            formatClinicalDate(savedDetails.dateOfBirth)
                          ) : (
                            <span className="text-[#94A3B8] font-normal">
                              Not added yet
                            </span>
                          )}
                        </p>
                      </div>
                    </div>
                  </div>

                  <div className="rounded-2xl border border-slate-200/80 dark:border-slate-800 bg-slate-50/70 dark:bg-slate-900/50 p-4 sm:p-5 space-y-4">
                    <div className="flex items-center justify-between">
                      <h3 className="font-display text-sm font-semibold text-[#111827] dark:text-slate-100">
                        Medical &amp; Emergency Baseline
                      </h3>
                      <span className="text-[11px] text-[#64748B]">
                        Optional clinical notes
                      </span>
                    </div>

                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5">
                      <div className="flex items-center gap-2.5">
                        <Droplets className="h-4 w-4 text-rose-500 shrink-0" />
                        <div className="min-w-0">
                          <p className="text-[11px] font-medium uppercase tracking-wider text-[#64748B]">
                            Blood Group
                          </p>
                          <p className="text-sm font-semibold text-[#111827] dark:text-slate-100">
                            {savedDetails.bloodGroup || (
                              <span className="text-[#94A3B8] font-normal">
                                Not specified
                              </span>
                            )}
                          </p>
                        </div>
                      </div>

                      <div className="flex items-center gap-2.5">
                        <AlertTriangle className="h-4 w-4 text-amber-500 shrink-0" />
                        <div className="min-w-0">
                          <p className="text-[11px] font-medium uppercase tracking-wider text-[#64748B]">
                            Known Allergies
                          </p>
                          <p className="text-sm font-medium text-[#111827] dark:text-slate-100 truncate">
                            {savedDetails.allergies || (
                              <span className="text-[#94A3B8] font-normal">
                                None recorded
                              </span>
                            )}
                          </p>
                        </div>
                      </div>

                      <div className="flex items-center gap-2.5">
                        <Phone className="h-4 w-4 text-[#2563EB] shrink-0" />
                        <div className="min-w-0">
                          <p className="text-[11px] font-medium uppercase tracking-wider text-[#64748B]">
                            Emergency Contact
                          </p>
                          <p className="text-sm font-medium text-[#111827] dark:text-slate-100 truncate">
                            {savedDetails.emergencyContact || (
                              <span className="text-[#94A3B8] font-normal">
                                Not added yet
                              </span>
                            )}
                          </p>
                        </div>
                      </div>

                      <div className="flex items-center gap-2.5">
                        <MapPin className="h-4 w-4 text-[#10B981] shrink-0" />
                        <div className="min-w-0">
                          <p className="text-[11px] font-medium uppercase tracking-wider text-[#64748B]">
                            Location / Address
                          </p>
                          <p className="text-sm font-medium text-[#111827] dark:text-slate-100 truncate">
                            {savedDetails.address || (
                              <span className="text-[#94A3B8] font-normal">
                                Not added yet
                              </span>
                            )}
                          </p>
                        </div>
                      </div>
                    </div>
                  </div>
                </div>
              )}

              {/* INTERFACE 2: Dedicated Edit Form Workspace */}
              {detailsMode === "edit" && (
                <form
                  onSubmit={handleSubmit(handleReviewBeforeSave)}
                  className="space-y-6"
                >
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                    <div className="space-y-1.5">
                      <Label htmlFor="fullName">Full Name</Label>
                      <div className="relative">
                        <UserIcon className="absolute left-3.5 top-1/2 -translate-y-1/2 h-4 w-4 text-[#64748B]" />
                        <Input
                          id="fullName"
                          className="pl-10"
                          {...register("fullName")}
                        />
                      </div>
                      {errors.fullName && (
                        <p className="text-xs text-rose-600">
                          {errors.fullName.message}
                        </p>
                      )}
                    </div>

                    <div className="space-y-1.5">
                      <div className="flex items-center justify-between min-h-5">
                        <Label htmlFor="email">Email Address</Label>
                        {isEmailVerified && (
                          <span className="text-[11px] font-semibold text-[#10B981]">
                            Verified
                          </span>
                        )}
                      </div>
                      <div className="relative">
                        <Mail className="absolute left-3.5 top-1/2 -translate-y-1/2 h-4 w-4 text-[#64748B]" />
                        <Input
                          id="email"
                          type="email"
                          className="pl-10"
                          {...register("email")}
                        />
                      </div>
                      {errors.email && (
                        <p className="text-xs text-rose-600">
                          {errors.email.message}
                        </p>
                      )}
                    </div>

                    <div className="space-y-1.5">
                      <Label htmlFor="phone">Phone Number</Label>
                      <div className="relative">
                        <Phone className="absolute left-3.5 top-1/2 -translate-y-1/2 h-4 w-4 text-[#64748B]" />
                        <Input
                          id="phone"
                          placeholder="+1 (555) 000-0000"
                          className="pl-10"
                          {...register("phone")}
                        />
                      </div>
                    </div>

                    <div className="space-y-1.5">
                      <Label htmlFor="dateOfBirth">Date of Birth</Label>
                      <Input
                        id="dateOfBirth"
                        type="date"
                        {...register("dateOfBirth")}
                      />
                    </div>
                  </div>

                  <div className="dashboard-inner-box p-4 sm:p-5 space-y-4">
                    <div className="flex items-center justify-between">
                      <h3 className="font-display text-sm font-semibold text-[#111827] dark:text-slate-100">
                        Medical &amp; Emergency Information
                      </h3>
                      <span className="text-[11px] text-[#64748B]">
                        Optional baseline notes
                      </span>
                    </div>

                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                      <div className="space-y-1.5">
                        <Label htmlFor="bloodGroup">Blood Group</Label>
                        <Input
                          id="bloodGroup"
                          placeholder="e.g. O+"
                          {...register("bloodGroup")}
                        />
                      </div>

                      <div className="space-y-1.5">
                        <Label htmlFor="allergies">Known Allergies</Label>
                        <Input
                          id="allergies"
                          placeholder="e.g. Penicillin, None"
                          {...register("allergies")}
                        />
                      </div>

                      <div className="space-y-1.5">
                        <Label htmlFor="emergencyContact">
                          Emergency Contact
                        </Label>
                        <Input
                          id="emergencyContact"
                          placeholder="Name and phone number"
                          {...register("emergencyContact")}
                        />
                      </div>

                      <div className="space-y-1.5">
                        <Label htmlFor="address">Location / Address</Label>
                        <div className="relative">
                          <MapPin className="absolute left-3.5 top-1/2 -translate-y-1/2 h-4 w-4 text-[#64748B]" />
                          <Input
                            id="address"
                            placeholder="City, State"
                            className="pl-10"
                            {...register("address")}
                          />
                        </div>
                      </div>
                    </div>
                  </div>

                  <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pt-2 border-t border-slate-200/70 dark:border-slate-800">
                    <p className="text-xs text-[#64748B] dark:text-slate-400">
                      {Object.keys(dirtyFields).length > 0
                        ? `${Object.keys(dirtyFields).length} field(s) modified. Continue to review and save.`
                        : "Make your updates above, then proceed to save."}
                    </p>
                    <div className="flex items-center gap-2.5 shrink-0">
                      <Button
                        type="button"
                        variant="outline"
                        onClick={handleCancelEdit}
                      >
                        <X className="h-4 w-4" />
                        Discard
                      </Button>
                      <Button type="submit">
                        <Save className="h-4 w-4" />
                        Review &amp; Save
                      </Button>
                    </div>
                  </div>
                </form>
              )}

              {/* INTERFACE 3: Dedicated Save Confirmation Interface */}
              {detailsMode === "save" && pendingValues && (
                <div className="space-y-5">
                  <div className="rounded-xl border border-emerald-200/80 dark:border-emerald-900/50 bg-emerald-50/50 dark:bg-emerald-950/20 p-4 flex items-start gap-3">
                    <CheckCircle2 className="h-5 w-5 text-[#10B981] shrink-0 mt-0.5" />
                    <div>
                      <p className="text-sm font-semibold text-[#111827] dark:text-slate-100">
                        Confirm Profile Summary
                      </p>
                      <p className="text-xs text-[#64748B] dark:text-slate-400 mt-0.5">
                        Review the updated details below before saving them to
                        your account.
                        {pendingValues.email.trim().toLowerCase() !==
                          (activeEmail || user?.email || "").toLowerCase() &&
                          " Changing your email address will require verifying the new address."}
                      </p>
                    </div>
                  </div>

                  <div className="dashboard-inner-box p-4 sm:p-5 grid grid-cols-1 sm:grid-cols-2 gap-x-6 gap-y-3 text-sm">
                    {[
                      { label: "Full Name", value: pendingValues.fullName },
                      { label: "Email Address", value: pendingValues.email },
                      {
                        label: "Phone Number",
                        value: pendingValues.phone || "Not set",
                      },
                      {
                        label: "Date of Birth",
                        value: pendingValues.dateOfBirth
                          ? formatClinicalDate(pendingValues.dateOfBirth)
                          : "Not set",
                      },
                      {
                        label: "Blood Group",
                        value: pendingValues.bloodGroup || "Not set",
                      },
                      {
                        label: "Known Allergies",
                        value: pendingValues.allergies || "None recorded",
                      },
                      {
                        label: "Emergency Contact",
                        value: pendingValues.emergencyContact || "Not set",
                      },
                      {
                        label: "Location / Address",
                        value: pendingValues.address || "Not set",
                      },
                    ].map((row) => (
                      <div
                        key={row.label}
                        className="flex items-baseline justify-between gap-3 border-b border-slate-200/60 dark:border-slate-800/70 pb-2 last:border-b-0"
                      >
                        <span className="text-xs font-medium text-[#64748B] dark:text-slate-400">
                          {row.label}
                        </span>
                        <span className="font-medium text-[#111827] dark:text-slate-100 text-right truncate max-w-[60%]">
                          {row.value}
                        </span>
                      </div>
                    ))}
                  </div>

                  <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pt-2 border-t border-slate-200/70 dark:border-slate-800">
                    <Button
                      type="button"
                      variant="ghost"
                      onClick={() => setDetailsMode("edit")}
                      disabled={isSaving}
                    >
                      <ArrowLeft className="h-4 w-4" />
                      Back to Edit
                    </Button>
                    <div className="flex items-center gap-2.5 shrink-0">
                      <Button
                        type="button"
                        variant="outline"
                        onClick={handleCancelEdit}
                        disabled={isSaving}
                      >
                        <X className="h-4 w-4" />
                        Cancel
                      </Button>
                      <Button
                        type="button"
                        onClick={() => setSaveConfirmOpen(true)}
                        disabled={isSaving}
                      >
                        {isSaving ? (
                          <>
                            <Loader2 className="h-4 w-4 animate-spin" />
                            Saving...
                          </>
                        ) : (
                          <>
                            <Save className="h-4 w-4" />
                            Confirm &amp; Save
                          </>
                        )}
                      </Button>
                    </div>
                  </div>
                </div>
              )}
            </CardContent>
          </Card>
        </div>
      </div>

      <ConfirmAlertDialog
        open={saveConfirmOpen}
        title="Save profile changes?"
        description="Are you sure you want to save these updates to your personal and medical profile?"
        confirmLabel="Save Profile"
        isLoading={isSaving}
        onConfirm={handleConfirmSave}
        onCancel={() => setSaveConfirmOpen(false)}
      />

      <ConfirmAlertDialog
        open={pendingAvatar !== null}
        title="Save new profile photo?"
        description="Are you sure you want to update your account profile picture?"
        confirmLabel="Save Photo"
        onConfirm={handleConfirmAvatarSave}
        onCancel={() => setPendingAvatar(null)}
      />
    </div>
  );
}
