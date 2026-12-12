"use client";

import React, { useEffect, useState } from "react";
import {
  Calendar as CalendarIcon,
  CheckCircle2,
  Clock,
  Globe2,
  Search,
  Star,
  Stethoscope,
  Trash2,
  Video,
  X,
} from "lucide-react";
import { toast } from "sonner";
import api from "@/services/api";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Avatar, AvatarFallback } from "@/components/ui/avatar";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { EmptyState } from "@/components/ui/empty-state";
import { ConfirmAlertDialog } from "@/components/ui/alert-dialog";
import { cn } from "@/lib/utils";

interface Doctor {
  id: string;
  name: string;
  specialty: string;
  language: string;
  available: string;
  experience: string;
  rating: number;
}

interface RawDoctor {
  id?: string;
  name: string;
  specialization?: string;
  specialty?: string;
  language?: string;
  available?: string;
  experience?: string;
  rating?: number;
}

interface BookedAppointment {
  _id?: string;
  doctor: string;
  date: string;
  time: string;
}

const TIME_SLOTS = [
  "09:00",
  "10:30",
  "12:00",
  "14:00",
  "16:00",
  "18:00",
];

export function AppointmentsList() {
  const [selectedLanguage, setSelectedLanguage] = useState("All");
  const [searchQuery, setSearchQuery] = useState("");
  const [bookingModal, setBookingModal] = useState<string | null>(null);
  const [selectedDate, setSelectedDate] = useState("");
  const [selectedTime, setSelectedTime] = useState("");
  const [doctorsList, setDoctorsList] = useState<Doctor[]>([]);
  const [appointments, setAppointments] = useState<BookedAppointment[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [isBooking, setIsBooking] = useState(false);

  useEffect(() => {
    let active = true;

    const loadData = async () => {
      const [doctorsRes, aptRes] = await Promise.allSettled([
        api.get("/appointments/doctors"),
        api.get("/appointments/"),
      ]);

      if (!active) return;

      if (
        doctorsRes.status === "fulfilled" &&
        doctorsRes.value.data?.success
      ) {
        const mapped = (doctorsRes.value.data.data ?? []).map(
          (doc: RawDoctor, index: number): Doctor => ({
            id: doc.id || index.toString(),
            name: doc.name,
            specialty:
              doc.specialization || doc.specialty || "General Physician",
            language: doc.language || "English",
            available: doc.available || "Today, 2:00 PM",
            experience: doc.experience || "5+ years",
            rating: doc.rating || 4.8,
          })
        );
        setDoctorsList(mapped);
      } else {
        toast.error("Failed to load doctors directory.");
      }

      if (aptRes.status === "fulfilled" && aptRes.value.data?.success) {
        setAppointments(aptRes.value.data.data ?? []);
      }

      setIsLoading(false);
    };

    loadData();
    return () => {
      active = false;
    };
  }, []);

  const availableLanguages = Array.from(
    new Set(["All", "English", "Telugu", "Hindi", ...doctorsList.map((d) => d.language)])
  );

  const filteredDoctors = doctorsList.filter((d) => {
    const matchesLang =
      selectedLanguage === "All" || d.language === selectedLanguage;
    const q = searchQuery.toLowerCase();
    const matchesQuery =
      !q ||
      d.name.toLowerCase().includes(q) ||
      d.specialty.toLowerCase().includes(q);
    return matchesLang && matchesQuery;
  });

  const [cancelTargetId, setCancelTargetId] = useState<string | null>(null);
  const [isCancelling, setIsCancelling] = useState(false);

  const selectedDoctor = bookingModal
    ? doctorsList.find((d) => d.id === bookingModal)
    : null;

  const handleBook = async () => {
    if (!selectedDate || !selectedTime) {
      toast.error("Please select both a date and time.");
      return;
    }
    if (!selectedDoctor) return;

    setIsBooking(true);
    try {
      const response = await api.post("/appointments/book", {
        doctor: selectedDoctor.name,
        date: selectedDate,
        time: selectedTime,
      });

      if (response.data && response.data.success) {
        const created: BookedAppointment = response.data.data || {
          doctor: selectedDoctor.name,
          date: selectedDate,
          time: selectedTime,
        };
        setAppointments((prev) => [created, ...prev]);

        localStorage.setItem(
          "demo_consultation",
          JSON.stringify({
            doctor: selectedDoctor.name,
            specialty: selectedDoctor.specialty,
            date: selectedDate,
            time: selectedTime,
            type: "Online Consultation",
          })
        );
        toast.success(`Consultation booked with ${selectedDoctor.name}`);
        setBookingModal(null);
        setSelectedDate("");
        setSelectedTime("");
      } else {
        toast.error("Failed to book consultation.");
      }
    } catch {
      toast.error("An error occurred while booking. Please try again.");
    } finally {
      setIsBooking(false);
    }
  };

  const handleCancelAppointment = (appointmentId: string) => {
    setCancelTargetId(appointmentId);
  };

  const confirmCancelAppointment = async () => {
    if (!cancelTargetId) return;
    setIsCancelling(true);
    try {
      const res = await api.delete(`/appointments/${cancelTargetId}`);
      if (res.data?.success) {
        toast.success("Appointment cancelled");
        setAppointments((prev) =>
          prev.filter((a) => a._id !== cancelTargetId)
        );
      } else {
        toast.error(res.data?.message || "Failed to cancel appointment");
      }
    } catch {
      toast.error("Failed to cancel appointment");
    } finally {
      setIsCancelling(false);
      setCancelTargetId(null);
    }
  };

  const todayISO = new Date().toISOString().split("T")[0];

  return (
    <div className="max-w-5xl mx-auto space-y-8 pb-10">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-slate-900 dark:text-slate-50">
            Doctor Appointments
          </h1>
          <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">
            Browse specialists, choose your preferred consultation language, and
            manage your upcoming video visits.
          </p>
        </div>
      </div>

      {/* Upcoming Consultations */}
      <Card>
        <CardHeader className="pb-4 border-b border-slate-100 dark:border-slate-800">
          <div className="flex items-center justify-between">
            <CardTitle>Your Scheduled Consultations</CardTitle>
            <Badge variant="default" className="tabular-nums">
              {appointments.length} scheduled
            </Badge>
          </div>
        </CardHeader>
        <CardContent className="pt-4">
          {isLoading ? (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
              <Skeleton className="h-20 w-full" />
              <Skeleton className="h-20 w-full" />
            </div>
          ) : appointments.length === 0 ? (
            <EmptyState
              icon={CalendarIcon}
              title="No upcoming appointments"
              description="Select a doctor below to schedule an online consultation."
              className="py-8"
            />
          ) : (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
              {appointments.map((apt, idx) => (
                <div
                  key={apt._id || `${apt.doctor}-${idx}`}
                  className="rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50/60 dark:bg-slate-950/40 p-4 flex items-start justify-between gap-3"
                >
                  <div className="space-y-1.5 min-w-0">
                    <Badge variant="teal">
                      <Video className="h-3 w-3" /> Online Video Visit
                    </Badge>
                    <p className="text-sm font-semibold text-slate-900 dark:text-slate-100 truncate">
                      {apt.doctor}
                    </p>
                    <div className="flex items-center gap-3 text-xs text-slate-500 dark:text-slate-400 tabular-nums">
                      <span className="inline-flex items-center gap-1">
                        <CalendarIcon className="h-3.5 w-3.5" />
                        {apt.date}
                      </span>
                      <span className="inline-flex items-center gap-1">
                        <Clock className="h-3.5 w-3.5" />
                        {apt.time}
                      </span>
                    </div>
                  </div>
                  {apt._id && (
                    <Button
                      variant="ghost"
                      size="icon"
                      onClick={() => handleCancelAppointment(apt._id!)}
                      className="text-slate-400 hover:text-rose-600 hover:bg-rose-50 dark:hover:bg-rose-950/30 shrink-0"
                      title="Cancel appointment"
                      aria-label={`Cancel appointment with ${apt.doctor}`}
                    >
                      <Trash2 className="h-4 w-4" />
                    </Button>
                  )}
                </div>
              ))}
            </div>
          )}
        </CardContent>
      </Card>

      {/* Specialist Directory */}
      <div className="space-y-4">
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
          <div className="relative flex-1 max-w-sm">
            <Search className="absolute left-3.5 top-1/2 -translate-y-1/2 h-4 w-4 text-slate-400" />
            <Input
              placeholder="Search by doctor or specialty..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              className="pl-10"
            />
          </div>

          <div className="flex items-center gap-2 flex-wrap">
            <span className="inline-flex items-center gap-1.5 text-xs font-medium text-slate-500 dark:text-slate-400 mr-1">
              <Globe2 className="h-3.5 w-3.5" /> Language:
            </span>
            {availableLanguages.map((lang) => (
              <button
                key={lang}
                type="button"
                onClick={() => setSelectedLanguage(lang)}
                className={cn(
                  "rounded-full px-3.5 py-1.5 text-xs font-medium cursor-pointer",
                  selectedLanguage === lang
                    ? "ios-glass-base ios-glass-primary"
                    : "ios-glass-base ios-glass-light"
                )}
              >
                {lang}
              </button>
            ))}
          </div>
        </div>

        {isLoading ? (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <Skeleton className="h-44 w-full" />
            <Skeleton className="h-44 w-full" />
          </div>
        ) : filteredDoctors.length === 0 ? (
          <EmptyState
            icon={Stethoscope}
            title="No specialists match your filter"
            description={`No doctors found for ${selectedLanguage}${
              searchQuery ? ` matching "${searchQuery}"` : ""
            }.`}
            action={
              <Button
                variant="outline"
                size="sm"
                onClick={() => {
                  setSelectedLanguage("All");
                  setSearchQuery("");
                }}
              >
                Reset filters
              </Button>
            }
          />
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {filteredDoctors.map((doc) => {
              const initials = doc.name
                .replace(/^Dr\.\s*/i, "")
                .split(" ")
                .filter(Boolean)
                .map((p) => p[0])
                .join("")
                .slice(0, 2)
                .toUpperCase();

              return (
                <Card
                  key={doc.id}
                  className="flex flex-col justify-between hover:border-slate-300 dark:hover:border-slate-700 transition-colors"
                >
                  <CardContent className="p-5 flex items-start gap-4">
                    <Avatar className="h-14 w-14 border border-[#CBD5E1] dark:border-slate-800 shrink-0">
                      <AvatarFallback className="bg-[#EEF2FF] text-[#4F46E5] dark:bg-indigo-950 dark:text-indigo-300 font-semibold text-base">
                        {initials || "DR"}
                      </AvatarFallback>
                    </Avatar>

                    <div className="min-w-0 flex-1 space-y-2">
                      <div className="flex items-start justify-between gap-2">
                        <div className="min-w-0">
                          <h3 className="font-display text-base font-semibold text-[#111827] dark:text-slate-100 truncate">
                            {doc.name}
                          </h3>
                          <p className="text-xs font-medium text-[#2563EB] dark:text-blue-400 flex items-center gap-1.5 mt-0.5">
                            <Stethoscope className="h-3.5 w-3.5 shrink-0" />
                            {doc.specialty}
                          </p>
                        </div>
                        <span className="inline-flex items-center gap-1 rounded-md bg-slate-100 dark:bg-slate-800 px-2 py-0.5 text-xs font-semibold text-slate-800 dark:text-slate-200 tabular-nums shrink-0">
                          <Star className="h-3 w-3 text-amber-500 fill-amber-500" />
                          {doc.rating.toFixed(1)}
                        </span>
                      </div>

                      <div className="flex flex-wrap items-center gap-2 text-xs text-slate-500 dark:text-slate-400">
                        <span>{doc.experience} experience</span>
                        <span>•</span>
                        <span>{doc.language}</span>
                      </div>

                      <div className="pt-1">
                        <Badge variant="success">
                          <CheckCircle2 className="h-3 w-3" />
                          Next: {doc.available}
                        </Badge>
                      </div>
                    </div>
                  </CardContent>

                  <div className="px-5 py-3.5 border-t border-slate-100 dark:border-slate-800 bg-slate-50/50 dark:bg-slate-950/30 rounded-b-xl">
                    <Button
                      variant="primary"
                      className="w-full"
                      onClick={() => setBookingModal(doc.id)}
                    >
                      Schedule Consultation
                    </Button>
                  </div>
                </Card>
              );
            })}
          </div>
        )}
      </div>

      {/* Booking Modal */}
      {bookingModal && selectedDoctor && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 backdrop-blur-[2px] p-4"
          role="dialog"
          aria-modal="true"
        >
          <div className="w-full max-w-md rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 shadow-xl overflow-hidden">
            <div className="flex items-center justify-between px-6 py-4 border-b border-slate-100 dark:border-slate-800">
              <div>
                <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
                  Schedule Online Consultation
                </h2>
                <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
                  {selectedDoctor.name} • {selectedDoctor.specialty}
                </p>
              </div>
              <Button
                variant="ghost"
                size="icon"
                onClick={() => setBookingModal(null)}
                aria-label="Close modal"
              >
                <X className="h-4 w-4" />
              </Button>
            </div>

            <div className="p-6 space-y-5">
              <div className="space-y-1.5">
                <label
                  htmlFor="booking-date"
                  className="text-xs font-semibold uppercase tracking-wide text-slate-600 dark:text-slate-400 flex items-center gap-1.5"
                >
                  <CalendarIcon className="h-3.5 w-3.5" /> Consultation Date
                </label>
                <Input
                  id="booking-date"
                  type="date"
                  min={todayISO}
                  value={selectedDate}
                  onChange={(e) => setSelectedDate(e.target.value)}
                />
              </div>

              <div className="space-y-2">
                <label
                  htmlFor="booking-time"
                  className="text-xs font-semibold uppercase tracking-wide text-slate-600 dark:text-slate-400 flex items-center gap-1.5"
                >
                  <Clock className="h-3.5 w-3.5" /> Preferred Time
                </label>
                <div className="grid grid-cols-3 gap-2">
                  {TIME_SLOTS.map((slot) => (
                    <button
                      key={slot}
                      type="button"
                      onClick={() => setSelectedTime(slot)}
                      className={cn(
                        "rounded-full py-1.5 text-xs font-medium tabular-nums cursor-pointer",
                        selectedTime === slot
                          ? "ios-glass-base ios-glass-primary"
                          : "ios-glass-base ios-glass-light"
                      )}
                    >
                      {slot}
                    </button>
                  ))}
                </div>
                <Input
                  id="booking-time"
                  type="time"
                  value={selectedTime}
                  onChange={(e) => setSelectedTime(e.target.value)}
                />
              </div>
            </div>

            <div className="px-6 py-4 bg-slate-50 dark:bg-slate-950/40 border-t border-slate-100 dark:border-slate-800 flex justify-end gap-2.5">
              <Button
                variant="outline"
                disabled={isBooking}
                onClick={() => setBookingModal(null)}
              >
                Cancel
              </Button>
              <Button onClick={handleBook} disabled={isBooking}>
                {isBooking ? "Booking..." : "Confirm Consultation"}
              </Button>
            </div>
          </div>
        </div>
      )}

      <ConfirmAlertDialog
        open={cancelTargetId !== null}
        title="Cancel appointment?"
        description="Are you sure you want to cancel and remove this scheduled consultation?"
        confirmLabel="Cancel Appointment"
        variant="destructive"
        isLoading={isCancelling}
        onConfirm={confirmCancelAppointment}
        onCancel={() => setCancelTargetId(null)}
      />
    </div>
  );
}
