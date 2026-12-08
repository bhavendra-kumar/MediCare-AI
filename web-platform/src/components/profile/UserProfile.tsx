"use client";

import React, { useEffect, useRef, useState } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import * as z from "zod";
import { Camera, Mail, Phone, Save, User as UserIcon } from "lucide-react";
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
import {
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
  const [isSaving, setIsSaving] = useState(false);
  const [stats, setStats] = useState({
    reports: 0,
    appointments: 0,
    skin: 0,
  });
  const fileInputRef = useRef<HTMLInputElement>(null);

  const {
    register,
    handleSubmit,
    reset,
    formState: { errors },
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
    const hydrate = async () => {
      let profileName = user?.name || "";
      let profileEmail = user?.email || "";

      try {
        const [profileRes, dashRes] = await Promise.allSettled([
          api.get("/auth/profile"),
          api.get("/dashboard/health-score"),
        ]);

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

      const extras = getUserProfileExtras(profileEmail);
      reset({
        fullName: profileName,
        email: profileEmail,
        phone: extras.phone,
        dateOfBirth: extras.dateOfBirth,
        bloodGroup: extras.bloodGroup,
        allergies: extras.allergies,
        emergencyContact: extras.emergencyContact,
        address: extras.address,
      });
    };

    hydrate();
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
      updateUser({ avatar: reader.result as string });
      toast.success("Profile photo updated");
    };
    reader.readAsDataURL(file);
  };

  const onSubmit = async (data: ProfileFormValues) => {
    setIsSaving(true);
    try {
      updateUser({
        name: data.fullName,
        email: data.email,
      });
      saveUserProfileExtras(data.email, {
        phone: data.phone || "",
        dateOfBirth: data.dateOfBirth || "",
        bloodGroup: data.bloodGroup || "",
        allergies: data.allergies || "",
        emergencyContact: data.emergencyContact || "",
        address: data.address || "",
      });
      toast.success("Patient profile saved");
    } catch {
      toast.error("Failed to update profile");
    } finally {
      setIsSaving(false);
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
          Patient Profile
        </h1>
        <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">
          Manage your personal details, emergency contacts, and baseline medical
          notes.
        </p>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
        {/* Summary Column */}
        <div className="space-y-6">
          <Card>
            <CardContent className="pt-6 flex flex-col items-center text-center">
              <div className="relative mb-4">
                <Avatar className="h-22 w-22 border border-slate-200 dark:border-slate-800">
                  <AvatarImage src={user?.avatar || ""} alt={user?.name || "User"} />
                  <AvatarFallback className="text-xl font-semibold bg-teal-50 text-teal-800 dark:bg-teal-950 dark:text-teal-300">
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
                  className="absolute bottom-0 right-0 flex h-7 w-7 items-center justify-center rounded-full border-2 border-white dark:border-slate-900 bg-teal-600 text-white hover:bg-teal-700 transition-colors cursor-pointer"
                >
                  <Camera className="h-3.5 w-3.5" />
                </button>
              </div>
              <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
                {user?.name || "Patient"}
              </h2>
              <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5 truncate max-w-full">
                {user?.email || ""}
              </p>
              <Badge variant="teal" className="mt-3">
                Verified Account
              </Badge>
              <Button
                variant="outline"
                size="sm"
                className="w-full mt-4"
                onClick={() => fileInputRef.current?.click()}
              >
                Change Photo
              </Button>
            </CardContent>
          </Card>

          <Card>
            <CardHeader className="pb-3 border-b border-slate-100 dark:border-slate-800">
              <CardTitle className="text-sm">Account Records</CardTitle>
            </CardHeader>
            <CardContent className="pt-3 divide-y divide-slate-100 dark:divide-slate-800">
              <div className="flex justify-between items-center py-2.5 text-sm">
                <span className="text-slate-500 dark:text-slate-400">
                  Medical Reports
                </span>
                <span className="font-semibold text-slate-900 dark:text-slate-100 tabular-nums">
                  {stats.reports}
                </span>
              </div>
              <div className="flex justify-between items-center py-2.5 text-sm">
                <span className="text-slate-500 dark:text-slate-400">
                  Appointments
                </span>
                <span className="font-semibold text-slate-900 dark:text-slate-100 tabular-nums">
                  {stats.appointments}
                </span>
              </div>
              <div className="flex justify-between items-center py-2.5 text-sm">
                <span className="text-slate-500 dark:text-slate-400">
                  Skin Assessments
                </span>
                <span className="font-semibold text-slate-900 dark:text-slate-100 tabular-nums">
                  {stats.skin}
                </span>
              </div>
            </CardContent>
          </Card>
        </div>

        {/* Form Column */}
        <div className="md:col-span-2">
          <Card>
            <CardHeader className="border-b border-slate-100 dark:border-slate-800">
              <CardTitle>Personal &amp; Medical Details</CardTitle>
              <CardDescription>
                Keep your contact and health background up to date.
              </CardDescription>
            </CardHeader>
            <CardContent className="pt-6">
              <form onSubmit={handleSubmit(onSubmit)} className="space-y-6">
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                  <div className="space-y-1.5">
                    <Label htmlFor="fullName">Full Name</Label>
                    <div className="relative">
                      <UserIcon className="absolute left-3.5 top-1/2 -translate-y-1/2 h-4 w-4 text-slate-400" />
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
                    <Label htmlFor="email">Email Address</Label>
                    <div className="relative">
                      <Mail className="absolute left-3.5 top-1/2 -translate-y-1/2 h-4 w-4 text-slate-400" />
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
                      <Phone className="absolute left-3.5 top-1/2 -translate-y-1/2 h-4 w-4 text-slate-400" />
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

                <div className="pt-5 border-t border-slate-100 dark:border-slate-800 space-y-4">
                  <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                    Medical Information
                  </h3>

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

                    <div className="space-y-1.5 sm:col-span-2">
                      <Label htmlFor="emergencyContact">
                        Emergency Contact
                      </Label>
                      <Input
                        id="emergencyContact"
                        placeholder="Name and phone number"
                        {...register("emergencyContact")}
                      />
                    </div>
                  </div>
                </div>

                <div className="flex justify-end pt-2">
                  <Button type="submit" disabled={isSaving}>
                    <Save className="h-4 w-4" />
                    {isSaving ? "Saving..." : "Save Changes"}
                  </Button>
                </div>
              </form>
            </CardContent>
          </Card>
        </div>
      </div>
    </div>
  );
}
