"use client";

import React, { useState } from "react";
import {
  Eye,
  EyeOff,
  Globe,
  LogOut,
  Monitor,
  Moon,
  Shield,
  Sun,
} from "lucide-react";
import { toast } from "sonner";
import api from "@/services/api";
import { useTheme } from "@/context/ThemeContext";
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
import { ConfirmAlertDialog } from "@/components/ui/alert-dialog";
import {
  SUPPORTED_LANGUAGES,
  getStoredLanguage,
  setStoredLanguage,
} from "@/lib/clinical";
import { cn } from "@/lib/utils";

export function Settings() {
  const { theme, setTheme } = useTheme();
  const { user, logout } = useAuth();

  const [language, setLanguage] = useState(() => getStoredLanguage(user?.email));
  const [isSavingLang, setIsSavingLang] = useState(false);

  const [isEditingPassword, setIsEditingPassword] = useState(false);
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [showNew, setShowNew] = useState(false);
  const [showConfirm, setShowConfirm] = useState(false);
  const [isUpdatingPassword, setIsUpdatingPassword] = useState(false);
  const [pendingAction, setPendingAction] = useState<
    | { type: "theme"; value: "light" | "dark" | "system"; label: string }
    | { type: "language"; code: string; label: string }
    | { type: "password" }
    | { type: "logout" }
    | null
  >(null);

  const handleThemeSelect = (nextTheme: "light" | "dark" | "system", label: string) => {
    if (nextTheme === theme) return;
    setPendingAction({ type: "theme", value: nextTheme, label });
  };

  const handleSignOut = () => {
    setPendingAction({ type: "logout" });
  };

  const handleLanguageSelect = (langCode: string) => {
    if (langCode === language) return;
    const label =
      SUPPORTED_LANGUAGES.find((l) => l.code === langCode)?.label || langCode;
    setPendingAction({ type: "language", code: langCode, label });
  };

  const executeLanguageSave = async (langCode: string) => {
    setLanguage(langCode);
    setStoredLanguage(langCode, user?.email);
    setIsSavingLang(true);
    try {
      await api.post("/auth/update-language", {
        language: langCode,
        email: user?.email || undefined,
      });
      toast.success("Language preference saved");
    } catch {
      toast.success("Language preference saved locally");
    } finally {
      setIsSavingLang(false);
    }
  };

  const handleUpdatePassword = () => {
    if (newPassword.length < 8) {
      toast.error("New password must be at least 8 characters long.");
      return;
    }
    if (
      !/[A-Z]/.test(newPassword) ||
      !/[a-z]/.test(newPassword) ||
      !/[0-9]/.test(newPassword) ||
      !/[^A-Za-z0-9]/.test(newPassword)
    ) {
      toast.error(
        "Password must include uppercase, lowercase, number, and special character."
      );
      return;
    }
    if (newPassword !== confirmPassword) {
      toast.error("Passwords do not match.");
      return;
    }
    setPendingAction({ type: "password" });
  };

  const executePasswordSave = async () => {
    setIsUpdatingPassword(true);
    try {
      if (user?.email) {
        const res = await api.post("/auth/reset-password", {
          email: user.email,
          password: newPassword,
        });
        if (res.data && !res.data.success) {
          toast.error(res.data.message || "Failed to update password");
          return;
        }
      }
      setNewPassword("");
      setConfirmPassword("");
      setIsEditingPassword(false);
      toast.success("Password saved successfully");
    } catch {
      toast.error("Could not update password. Please try again.");
    } finally {
      setIsUpdatingPassword(false);
    }
  };

  const handleConfirmPending = async () => {
    const action = pendingAction;
    if (!action) return;
    if (action.type === "theme") {
      setTheme(action.value);
      toast.success(`Appearance saved (${action.label})`);
      setPendingAction(null);
    } else if (action.type === "language") {
      setPendingAction(null);
      await executeLanguageSave(action.code);
    } else if (action.type === "password") {
      await executePasswordSave();
      setPendingAction(null);
    } else if (action.type === "logout") {
      setPendingAction(null);
      toast.success("Signed out successfully");
      logout();
    }
  };

  return (
    <div className="max-w-4xl mx-auto space-y-6 pb-10">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-slate-900 dark:text-slate-50">
          Settings
        </h1>
        <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">
          Configure appearance, AI language preferences, and security.
        </p>
      </div>

      {/* Appearance */}
      <Card>
        <CardHeader className="border-b border-slate-200/80 dark:border-slate-800">
          <CardTitle className="font-display flex items-center gap-2">
            <Sun className="h-4 w-4 text-[#2563EB] dark:text-blue-400" />
            Appearance
          </CardTitle>
          <CardDescription>
            Choose how MediCare AI renders across your desktop and mobile view.
          </CardDescription>
        </CardHeader>
        <CardContent className="pt-5">
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 max-w-lg">
            {[
              { value: "light" as const, label: "Light", icon: Sun },
              { value: "dark" as const, label: "Dark", icon: Moon },
              { value: "system" as const, label: "System", icon: Monitor },
            ].map((opt) => {
              const active = theme === opt.value;
              return (
                <button
                  key={opt.value}
                  type="button"
                  onClick={() => handleThemeSelect(opt.value, opt.label)}
                  className={cn(
                    "flex items-center gap-2.5 rounded-full px-4 py-2.5 text-sm font-medium cursor-pointer",
                    active
                      ? "ios-glass-base ios-glass-primary"
                      : "ios-glass-base ios-glass-light"
                  )}
                >
                  <opt.icon className="h-4 w-4" />
                  {opt.label}
                </button>
              );
            })}
          </div>
        </CardContent>
      </Card>

      {/* Language Preference */}
      <Card>
        <CardHeader className="border-b border-slate-200/80 dark:border-slate-800">
          <CardTitle className="font-display flex items-center gap-2">
            <Globe className="h-4 w-4 text-[#2563EB] dark:text-blue-400" />
            Assistant Language
          </CardTitle>
          <CardDescription>
            Default language used by the AI Medical Assistant for responses and
            voice dictation.
          </CardDescription>
        </CardHeader>
        <CardContent className="pt-5">
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5 max-w-2xl">
            {SUPPORTED_LANGUAGES.map((lang) => {
              const active = language === lang.code;
              return (
                <button
                  key={lang.code}
                  type="button"
                  disabled={isSavingLang}
                  onClick={() => handleLanguageSelect(lang.code)}
                  className={cn(
                    "rounded-full px-3.5 py-2.5 text-xs sm:text-sm font-medium cursor-pointer text-left",
                    active
                      ? "ios-glass-base ios-glass-primary"
                      : "ios-glass-base ios-glass-light"
                  )}
                >
                  {lang.label}
                </button>
              );
            })}
          </div>
        </CardContent>
      </Card>

      {/* Security */}
      <Card>
        <CardHeader className="border-b border-slate-200/80 dark:border-slate-800">
          <CardTitle className="font-display flex items-center gap-2">
            <Shield className="h-4 w-4 text-[#2563EB] dark:text-blue-400" />
            Security
          </CardTitle>
          <CardDescription>
            Update your account password to keep your medical records secure.
          </CardDescription>
        </CardHeader>
        <CardContent className="pt-5">
          {!isEditingPassword ? (
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
              <div>
                <p className="text-sm font-medium text-slate-900 dark:text-slate-100">
                  Password
                </p>
                <p className="text-xs text-slate-500 dark:text-slate-400">
                  Use a strong unique password with at least 8 characters.
                </p>
              </div>
              <Button
                variant="outline"
                onClick={() => {
                  setIsEditingPassword(true);
                  toast.info("Editing password. Enter and confirm your new password.");
                }}
              >
                Change Password
              </Button>
            </div>
          ) : (
            <div className="space-y-4 max-w-md">
              <div className="space-y-1.5">
                <Label htmlFor="new-password">New Password</Label>
                <div className="relative">
                  <Input
                    id="new-password"
                    type={showNew ? "text" : "password"}
                    value={newPassword}
                    onChange={(e) => setNewPassword(e.target.value)}
                    placeholder="Enter new password"
                    className="pr-10"
                  />
                  <button
                    type="button"
                    onClick={() => setShowNew(!showNew)}
                    className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600 cursor-pointer"
                  >
                    {showNew ? (
                      <EyeOff className="h-4 w-4" />
                    ) : (
                      <Eye className="h-4 w-4" />
                    )}
                  </button>
                </div>
              </div>

              <div className="space-y-1.5">
                <Label htmlFor="confirm-password">Confirm New Password</Label>
                <div className="relative">
                  <Input
                    id="confirm-password"
                    type={showConfirm ? "text" : "password"}
                    value={confirmPassword}
                    onChange={(e) => setConfirmPassword(e.target.value)}
                    placeholder="Confirm new password"
                    className="pr-10"
                  />
                  <button
                    type="button"
                    onClick={() => setShowConfirm(!showConfirm)}
                    className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600 cursor-pointer"
                  >
                    {showConfirm ? (
                      <EyeOff className="h-4 w-4" />
                    ) : (
                      <Eye className="h-4 w-4" />
                    )}
                  </button>
                </div>
              </div>

              <div className="flex gap-2.5 pt-1">
                <Button
                  onClick={handleUpdatePassword}
                  disabled={isUpdatingPassword}
                >
                  {isUpdatingPassword ? "Saving..." : "Update Password"}
                </Button>
                <Button
                  variant="outline"
                  onClick={() => {
                    setNewPassword("");
                    setConfirmPassword("");
                    setIsEditingPassword(false);
                    toast.info("Password changes discarded");
                  }}
                >
                  Cancel
                </Button>
              </div>
            </div>
          )}
        </CardContent>
      </Card>

      {/* Sign out */}
      <Card className="border-rose-200/80 dark:border-rose-900/40">
        <CardContent className="p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div>
            <h3 className="text-sm font-semibold text-rose-700 dark:text-rose-400 flex items-center gap-2">
              <LogOut className="h-4 w-4" />
              Sign Out
            </h3>
            <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
              End your authenticated session on this browser.
            </p>
          </div>
          <Button variant="destructive" size="sm" onClick={handleSignOut}>
            Sign Out
          </Button>
        </CardContent>
      </Card>

      <ConfirmAlertDialog
        open={pendingAction !== null}
        title={
          pendingAction?.type === "logout"
            ? "Sign out of MediCare AI?"
            : pendingAction?.type === "password"
            ? "Save new password?"
            : pendingAction?.type === "language"
            ? "Save assistant language?"
            : "Save appearance setting?"
        }
        description={
          pendingAction?.type === "logout"
            ? "You will need to sign in again to access your medical records."
            : pendingAction?.type === "password"
            ? "Are you sure you want to update your account password?"
            : pendingAction?.type === "language"
            ? `Switch AI medical explanations and responses to ${pendingAction.label}?`
            : pendingAction?.type === "theme"
            ? `Switch your display appearance to ${pendingAction.label}?`
            : ""
        }
        confirmLabel={
          pendingAction?.type === "logout" ? "Sign Out" : "Confirm & Save"
        }
        variant={pendingAction?.type === "logout" ? "destructive" : "default"}
        isLoading={isUpdatingPassword || isSavingLang}
        onConfirm={handleConfirmPending}
        onCancel={() => setPendingAction(null)}
      />
    </div>
  );
}
