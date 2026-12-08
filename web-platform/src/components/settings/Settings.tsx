"use client";

import React, { useRef, useState } from "react";
import {
  Camera,
  Eye,
  EyeOff,
  Globe,
  LogOut,
  Monitor,
  Moon,
  Shield,
  Sun,
  User as UserIcon,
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
import { Avatar, AvatarFallback, AvatarImage } from "@/components/ui/avatar";
import {
  SUPPORTED_LANGUAGES,
  getStoredLanguage,
  setStoredLanguage,
} from "@/lib/clinical";
import { cn } from "@/lib/utils";

export function Settings() {
  const { theme, setTheme } = useTheme();
  const { user, updateUser, logout } = useAuth();

  const [isEditingProfile, setIsEditingProfile] = useState(false);
  const [name, setName] = useState(user?.name || "");
  const [bio, setBio] = useState(user?.bio || "");
  const [avatarPreview, setAvatarPreview] = useState(user?.avatar || "");

  const [language, setLanguage] = useState(() => getStoredLanguage(user?.email));
  const [isSavingLang, setIsSavingLang] = useState(false);

  const [isEditingPassword, setIsEditingPassword] = useState(false);
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [showNew, setShowNew] = useState(false);
  const [showConfirm, setShowConfirm] = useState(false);
  const [isUpdatingPassword, setIsUpdatingPassword] = useState(false);

  const fileInputRef = useRef<HTMLInputElement>(null);

  const handleEditProfile = () => {
    setName(user?.name || "");
    setBio(user?.bio || "");
    setAvatarPreview(user?.avatar || "");
    setIsEditingProfile(true);
  };

  const handleAvatarChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    if (file.size > 2 * 1024 * 1024) {
      toast.error("File is too large. Max size is 2MB.");
      return;
    }
    const reader = new FileReader();
    reader.onloadend = () => {
      setAvatarPreview(reader.result as string);
      setIsEditingProfile(true);
      toast.success("Photo preview ready. Save profile changes to apply.");
    };
    reader.readAsDataURL(file);
  };

  const handleSaveProfile = () => {
    if (!name.trim()) {
      toast.error("Name cannot be empty");
      return;
    }
    updateUser({ name: name.trim(), bio, avatar: avatarPreview });
    setIsEditingProfile(false);
    toast.success("Profile updated successfully");
  };

  const handleCancelProfile = () => {
    setIsEditingProfile(false);
    setName(user?.name || "");
    setBio(user?.bio || "");
    setAvatarPreview(user?.avatar || "");
  };

  const handleLanguageSelect = async (langCode: string) => {
    setLanguage(langCode);
    setStoredLanguage(langCode, user?.email);
    setIsSavingLang(true);
    try {
      await api.post("/auth/update-language", {
        language: langCode,
        email: user?.email || undefined,
      });
      toast.success("Language preference updated");
    } catch {
      toast.success("Language preference saved locally");
    } finally {
      setIsSavingLang(false);
    }
  };

  const handleUpdatePassword = async () => {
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
      toast.success("Password updated successfully");
    } catch {
      toast.error("Could not update password. Please try again.");
    } finally {
      setIsUpdatingPassword(false);
    }
  };

  const initials = (user?.name || "U")
    .split(" ")
    .map((p) => p[0])
    .join("")
    .slice(0, 2)
    .toUpperCase();

  return (
    <div className="max-w-4xl mx-auto space-y-6 pb-10">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-slate-900 dark:text-slate-50">
          Settings
        </h1>
        <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">
          Configure appearance, AI language preferences, account profile, and
          security.
        </p>
      </div>

      {/* Appearance */}
      <Card>
        <CardHeader className="border-b border-slate-100 dark:border-slate-800">
          <CardTitle className="flex items-center gap-2">
            <Sun className="h-4 w-4 text-teal-600 dark:text-teal-400" />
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
                  onClick={() => setTheme(opt.value)}
                  className={cn(
                    "flex items-center gap-2.5 rounded-xl border px-4 py-3 text-sm font-medium transition-colors cursor-pointer",
                    active
                      ? "border-teal-600 bg-teal-50/70 text-teal-900 dark:bg-teal-950/60 dark:text-teal-200"
                      : "border-slate-200 bg-white text-slate-700 hover:bg-slate-50 dark:border-slate-800 dark:bg-slate-950 dark:text-slate-300"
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
        <CardHeader className="border-b border-slate-100 dark:border-slate-800">
          <CardTitle className="flex items-center gap-2">
            <Globe className="h-4 w-4 text-teal-600 dark:text-teal-400" />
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
                    "rounded-xl border px-3.5 py-2.5 text-xs sm:text-sm font-medium transition-colors cursor-pointer text-left",
                    active
                      ? "border-teal-600 bg-teal-50/70 text-teal-900 dark:bg-teal-950/60 dark:text-teal-200"
                      : "border-slate-200 bg-white text-slate-700 hover:bg-slate-50 dark:border-slate-800 dark:bg-slate-950 dark:text-slate-300"
                  )}
                >
                  {lang.label}
                </button>
              );
            })}
          </div>
        </CardContent>
      </Card>

      {/* Account Profile Quick Edit */}
      <Card>
        <CardHeader className="border-b border-slate-100 dark:border-slate-800">
          <CardTitle className="flex items-center gap-2">
            <UserIcon className="h-4 w-4 text-teal-600 dark:text-teal-400" />
            Account Identity
          </CardTitle>
          <CardDescription>
            Update your display name, health bio, and avatar.
          </CardDescription>
        </CardHeader>
        <CardContent className="pt-5 space-y-5">
          <div className="flex flex-col sm:flex-row items-center sm:items-start gap-4">
            <div className="relative">
              <Avatar className="h-18 w-18 border border-slate-200 dark:border-slate-800">
                <AvatarImage
                  src={isEditingProfile ? avatarPreview : user?.avatar || ""}
                />
                <AvatarFallback className="text-lg font-semibold bg-teal-50 text-teal-800 dark:bg-teal-950 dark:text-teal-300">
                  {initials}
                </AvatarFallback>
              </Avatar>
              <input
                type="file"
                ref={fileInputRef}
                hidden
                accept="image/png, image/jpeg, image/gif"
                onChange={handleAvatarChange}
              />
              <button
                type="button"
                onClick={() => fileInputRef.current?.click()}
                aria-label="Upload avatar"
                className="absolute bottom-0 right-0 p-1.5 rounded-full bg-teal-600 text-white hover:bg-teal-700 transition-colors border-2 border-white dark:border-slate-900 cursor-pointer"
              >
                <Camera className="h-3 w-3" />
              </button>
            </div>
            <div className="text-center sm:text-left">
              <p className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                Profile Photo
              </p>
              <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
                JPG, PNG, or GIF up to 2 MB.
              </p>
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div className="space-y-1.5">
              <Label htmlFor="settings-name">Full Name</Label>
              <Input
                id="settings-name"
                value={isEditingProfile ? name : user?.name || ""}
                onChange={(e) => setName(e.target.value)}
                disabled={!isEditingProfile}
              />
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="settings-email">Email Address</Label>
              <Input
                id="settings-email"
                type="email"
                value={user?.email || ""}
                disabled
              />
            </div>

            <div className="space-y-1.5 md:col-span-2">
              <Label htmlFor="settings-bio">Health Note / Bio</Label>
              <Input
                id="settings-bio"
                value={isEditingProfile ? bio : user?.bio || ""}
                onChange={(e) => setBio(e.target.value)}
                placeholder="Brief health note or personal preferences..."
                disabled={!isEditingProfile}
              />
            </div>
          </div>

          <div className="flex flex-wrap gap-2.5">
            {!isEditingProfile ? (
              <Button variant="outline" onClick={handleEditProfile}>
                Edit Profile
              </Button>
            ) : (
              <>
                <Button onClick={handleSaveProfile}>Save Changes</Button>
                <Button variant="outline" onClick={handleCancelProfile}>
                  Cancel
                </Button>
              </>
            )}
          </div>
        </CardContent>
      </Card>

      {/* Security */}
      <Card>
        <CardHeader className="border-b border-slate-100 dark:border-slate-800">
          <CardTitle className="flex items-center gap-2">
            <Shield className="h-4 w-4 text-teal-600 dark:text-teal-400" />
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
                onClick={() => setIsEditingPassword(true)}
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
          <Button variant="destructive" size="sm" onClick={logout}>
            Sign Out
          </Button>
        </CardContent>
      </Card>
    </div>
  );
}
