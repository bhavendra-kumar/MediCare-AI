"use client";

import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  Calendar as CalendarIcon,
  CalendarClock,
  CheckCircle2,
  Clock,
  Globe2,
  Lock,
  Mic,
  MicOff,
  PhoneOff,
  Radio,
  Search,
  Star,
  Stethoscope,
  Trash2,
  Video,
  VideoOff,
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

interface NextAvailableSlot {
  date: string;
  time: string;
  display_time: string;
  label: string;
}

interface Doctor {
  id: string;
  name: string;
  specialty: string;
  language: string;
  available: string;
  next_available_slot?: NextAvailableSlot | null;
  available_today?: number;
  availability_status?: string;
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
  next_available_slot?: NextAvailableSlot | null;
  available_today?: number;
  availability_status?: string;
  experience?: string;
  rating?: number;
}

interface BookedAppointment {
  _id?: string;
  doctor: string;
  date: string;
  time: string;
  slot_time?: string;
  status?: string;
}

interface LiveSlot {
  time: string;
  display_time: string;
  status: "available" | "booked" | "held" | "past";
  held_by_me: boolean;
  hold_expires_at?: string | null;
}

function getLocalTodayISO(): string {
  const d = new Date();
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, "0");
  const day = String(d.getDate()).padStart(2, "0");
  return `${y}-${m}-${day}`;
}

function parseAppointmentDateTime(dateStr: string, timeStr: string): Date | null {
  if (!dateStr || !timeStr) return null;
  const cleanDate = dateStr.trim().slice(0, 10);
  const dateMatch = /^(\d{4})-(\d{2})-(\d{2})$/.exec(cleanDate);
  if (!dateMatch) return null;

  let hour = 0;
  let minute = 0;
  const t24 = /^([01]?\d|2[0-3]):([0-5]\d)$/.exec(timeStr.trim());
  const t12 = /^(1[0-2]|0?[1-9]):([0-5]\d)\s*(AM|PM)$/i.exec(timeStr.trim());

  if (t24) {
    hour = Number(t24[1]);
    minute = Number(t24[2]);
  } else if (t12) {
    hour = Number(t12[1]);
    minute = Number(t12[2]);
    const mer = t12[3].toUpperCase();
    if (mer === "AM") {
      hour = hour === 12 ? 0 : hour;
    } else {
      hour = hour === 12 ? 12 : hour + 12;
    }
  } else {
    return null;
  }

  return new Date(
    Number(dateMatch[1]),
    Number(dateMatch[2]) - 1,
    Number(dateMatch[3]),
    hour,
    minute,
    0,
    0
  );
}

function getLiveCountdownInfo(apt: BookedAppointment, nowMs: number) {
  const dt = parseAppointmentDateTime(apt.date, apt.slot_time || apt.time);
  if (!dt) {
    return { phase: "scheduled" as const, label: "Scheduled", canJoin: false };
  }
  const diffMin = Math.round((dt.getTime() - nowMs) / 60000);

  if (diffMin >= -45 && diffMin <= 15) {
    return {
      phase: "live" as const,
      label: diffMin <= 0 ? "Live Now" : `Starting in ${diffMin}m`,
      canJoin: true,
    };
  }
  if (diffMin > 15 && diffMin < 60) {
    return {
      phase: "soon" as const,
      label: `In ${diffMin}m`,
      canJoin: false,
    };
  }
  if (diffMin >= 60 && diffMin < 24 * 60) {
    const hrs = Math.floor(diffMin / 60);
    const mins = diffMin % 60;
    return {
      phase: "upcoming" as const,
      label: mins > 0 ? `In ${hrs}h ${mins}m` : `In ${hrs}h`,
      canJoin: false,
    };
  }
  if (diffMin < -45) {
    return {
      phase: "ended" as const,
      label: "Completed",
      canJoin: false,
    };
  }
  const days = Math.round(diffMin / (24 * 60));
  return {
    phase: "upcoming" as const,
    label: days === 1 ? "Tomorrow" : `In ${days} days`,
    canJoin: false,
  };
}

function formatHoldRemaining(expiresIso: string | null, nowMs: number): string | null {
  if (!expiresIso) return null;
  const target = Date.parse(expiresIso);
  if (Number.isNaN(target)) return null;
  const secs = Math.max(0, Math.floor((target - nowMs) / 1000));
  if (secs <= 0) return null;
  const mm = Math.floor(secs / 60);
  const ss = String(secs % 60).padStart(2, "0");
  return `${mm}:${ss}`;
}

export function AppointmentsList() {
  const [selectedLanguage, setSelectedLanguage] = useState("All");
  const [searchQuery, setSearchQuery] = useState("");
  const [bookingDoctorId, setBookingDoctorId] = useState<string | null>(null);
  const [rescheduleTarget, setRescheduleTarget] = useState<BookedAppointment | null>(null);
  const [selectedDate, setSelectedDate] = useState("");
  const [selectedTime, setSelectedTime] = useState("");
  const [holdExpiresAt, setHoldExpiresAt] = useState<string | null>(null);
  const [slotsList, setSlotsList] = useState<LiveSlot[]>([]);
  const [slotsLoading, setSlotsLoading] = useState(false);
  const [holdingSlot, setHoldingSlot] = useState<string | null>(null);

  const [doctorsList, setDoctorsList] = useState<Doctor[]>([]);
  const [appointments, setAppointments] = useState<BookedAppointment[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [isBooking, setIsBooking] = useState(false);
  const [liveConnected, setLiveConnected] = useState(false);
  const [nowMs, setNowMs] = useState(() => Date.now());

  const [cancelTargetId, setCancelTargetId] = useState<string | null>(null);
  const [isCancelling, setIsCancelling] = useState(false);
  const [confirmSaveOpen, setConfirmSaveOpen] = useState(false);

  const [waitingRoomApt, setWaitingRoomApt] = useState<BookedAppointment | null>(null);
  const [micEnabled, setMicEnabled] = useState(true);
  const [camEnabled, setCamEnabled] = useState(true);

  const modalDoctorRef = useRef<string | null>(null);
  const modalDateRef = useRef<string>("");

  const tzOffset = useMemo(() => new Date().getTimezoneOffset(), []);

  const mapDoctors = useCallback((rawList: RawDoctor[]): Doctor[] => {
    return rawList.map((doc, index) => ({
      id: doc.id || `${doc.name}-${index}`,
      name: doc.name,
      specialty: doc.specialization || doc.specialty || "General Physician",
      language: doc.language || "English",
      available: doc.available || "Checking slots...",
      next_available_slot: doc.next_available_slot ?? null,
      available_today: doc.available_today ?? 0,
      availability_status: doc.availability_status || "Available Today",
      experience: doc.experience || "5+ years",
      rating: doc.rating || 4.8,
    }));
  }, []);

  const fetchDoctors = useCallback(async () => {
    try {
      const res = await api.get("/appointments/doctors", {
        params: { tz_offset: tzOffset },
      });
      if (res.data?.success) {
        setDoctorsList(mapDoctors(res.data.data ?? []));
      }
    } catch {
      // Keep existing state on background refresh failure
    }
  }, [mapDoctors, tzOffset]);

  const fetchAppointments = useCallback(async () => {
    try {
      const res = await api.get("/appointments/");
      if (res.data?.success) {
        setAppointments(res.data.data ?? []);
      }
    } catch {
      // Keep existing state on background refresh failure
    }
  }, []);

  const fetchSlotsForModal = useCallback(
    async (doctorName: string, dateStr: string, showSpinner = false) => {
      if (!doctorName || !dateStr) return;
      if (showSpinner) setSlotsLoading(true);
      try {
        const res = await api.get("/appointments/slots", {
          params: { doctor: doctorName, date: dateStr, tz_offset: tzOffset },
        });
        if (res.data?.success) {
          const slots: LiveSlot[] = res.data.data?.slots ?? [];
          setSlotsList(slots);
          const myHold = slots.find((s) => s.held_by_me);
          if (myHold) {
            setSelectedTime(myHold.time);
            setHoldExpiresAt(myHold.hold_expires_at ?? null);
          } else {
            setSelectedTime((prev) => {
              if (!prev) return prev;
              const match = slots.find((s) => s.time === prev);
              if (match && (match.status === "booked" || match.status === "held" || match.status === "past")) {
                setHoldExpiresAt(null);
                return "";
              }
              return prev;
            });
          }
        }
      } catch {
        if (showSpinner) {
          toast.error("Could not load live slot availability.");
        }
      } finally {
        if (showSpinner) setSlotsLoading(false);
      }
    },
    [tzOffset]
  );

  // Initial load + safety polling + clock tick
  useEffect(() => {
    let active = true;

    const loadInitial = async () => {
      const [doctorsRes, aptRes] = await Promise.allSettled([
        api.get("/appointments/doctors", { params: { tz_offset: tzOffset } }),
        api.get("/appointments/"),
      ]);

      if (!active) return;

      if (doctorsRes.status === "fulfilled" && doctorsRes.value.data?.success) {
        setDoctorsList(mapDoctors(doctorsRes.value.data.data ?? []));
      } else {
        toast.error("Failed to load doctors directory.");
      }

      if (aptRes.status === "fulfilled" && aptRes.value.data?.success) {
        setAppointments(aptRes.value.data.data ?? []);
      }

      setIsLoading(false);
    };

    void loadInitial();

    const clockInterval = window.setInterval(() => {
      setNowMs(Date.now());
    }, 1000);

    const fallbackInterval = window.setInterval(() => {
      void fetchDoctors();
      void fetchAppointments();
      if (modalDoctorRef.current && modalDateRef.current) {
        void fetchSlotsForModal(modalDoctorRef.current, modalDateRef.current, false);
      }
    }, 30000);

    const handleFocus = () => {
      void fetchDoctors();
      void fetchAppointments();
      if (modalDoctorRef.current && modalDateRef.current) {
        void fetchSlotsForModal(modalDoctorRef.current, modalDateRef.current, false);
      }
    };
    window.addEventListener("focus", handleFocus);

    return () => {
      active = false;
      window.clearInterval(clockInterval);
      window.clearInterval(fallbackInterval);
      window.removeEventListener("focus", handleFocus);
    };
  }, [fetchAppointments, fetchDoctors, fetchSlotsForModal, mapDoctors, tzOffset]);

  // Real-time Server-Sent Events subscription
  useEffect(() => {
    const baseURL = (api.defaults.baseURL || "http://localhost:8000").replace(/\/+$/, "");
    const streamUrl = `${baseURL}/appointments/stream`;
    let es: EventSource | null = null;

    try {
      es = new EventSource(streamUrl);
      es.onopen = () => {
        setLiveConnected(true);
      };
      es.onmessage = (evt) => {
        try {
          const payload = JSON.parse(evt.data);
          if (payload.event === "connected") {
            setLiveConnected(true);
            return;
          }
          void fetchDoctors();
          if (
            payload.event === "appointment_booked" ||
            payload.event === "appointment_cancelled" ||
            payload.event === "appointment_rescheduled"
          ) {
            void fetchAppointments();
          }
          if (
            modalDoctorRef.current &&
            modalDateRef.current &&
            (!payload.doctor || payload.doctor === modalDoctorRef.current)
          ) {
            void fetchSlotsForModal(modalDoctorRef.current, modalDateRef.current, false);
          }
        } catch {
          // Ignore malformed event
        }
      };
      es.onerror = () => {
        setLiveConnected(false);
      };
    } catch {
      // EventSource unsupported or invalid URL; fallback polling stays active
    }

    return () => {
      if (es) {
        es.close();
      }
    };
  }, [fetchAppointments, fetchDoctors, fetchSlotsForModal]);

  const activeModalDoctor = useMemo(() => {
    if (rescheduleTarget) {
      return (
        doctorsList.find((d) => d.name === rescheduleTarget.doctor) || {
          id: rescheduleTarget.doctor,
          name: rescheduleTarget.doctor,
          specialty: "Specialist",
          language: "English",
          available: "",
          experience: "",
          rating: 4.8,
        }
      );
    }
    if (bookingDoctorId) {
      return doctorsList.find((d) => d.id === bookingDoctorId) || null;
    }
    return null;
  }, [bookingDoctorId, doctorsList, rescheduleTarget]);

  const modalOpen = Boolean(activeModalDoctor);

  useEffect(() => {
    modalDoctorRef.current = activeModalDoctor?.name ?? null;
    modalDateRef.current = selectedDate;
  }, [activeModalDoctor, selectedDate]);

  // Release any active hold when leaving the page
  useEffect(() => {
    return () => {
      if (modalDoctorRef.current) {
        void api.delete("/appointments/hold").catch(() => undefined);
      }
    };
  }, []);

  const releaseHoldQuietly = useCallback(async () => {
    try {
      await api.delete("/appointments/hold");
    } catch {
      // Ignore cleanup failures
    }
    setHoldExpiresAt(null);
  }, []);

  const openBookingModal = useCallback(
    (doc: Doctor) => {
      const initialDate = doc.next_available_slot?.date || getLocalTodayISO();
      setRescheduleTarget(null);
      setBookingDoctorId(doc.id);
      setSelectedDate(initialDate);
      setSelectedTime("");
      setHoldExpiresAt(null);
      setSlotsList([]);
      void fetchSlotsForModal(doc.name, initialDate, true);
    },
    [fetchSlotsForModal]
  );

  const openRescheduleModal = useCallback(
    (apt: BookedAppointment) => {
      const initialDate = apt.date || getLocalTodayISO();
      setBookingDoctorId(null);
      setRescheduleTarget(apt);
      setSelectedDate(initialDate);
      setSelectedTime("");
      setHoldExpiresAt(null);
      setSlotsList([]);
      toast.info(`Editing consultation time for ${apt.doctor}.`);
      void fetchSlotsForModal(apt.doctor, initialDate, true);
    },
    [fetchSlotsForModal]
  );

  const closeModal = useCallback(() => {
    setBookingDoctorId(null);
    setRescheduleTarget(null);
    setSelectedDate("");
    setSelectedTime("");
    setSlotsList([]);
    setConfirmSaveOpen(false);
    void releaseHoldQuietly();
  }, [releaseHoldQuietly]);

  const handleDateChange = (newDate: string) => {
    setSelectedDate(newDate);
    setSelectedTime("");
    setHoldExpiresAt(null);
    void releaseHoldQuietly();
    if (activeModalDoctor && newDate) {
      void fetchSlotsForModal(activeModalDoctor.name, newDate, true);
    }
  };

  const handleSelectSlot = async (slot: LiveSlot) => {
    if (!activeModalDoctor || !selectedDate) return;
    if (slot.status === "past" || slot.status === "booked") return;
    if (slot.status === "held" && !slot.held_by_me) {
      toast.error("This slot is currently reserved by another patient.");
      return;
    }

    if (selectedTime === slot.time && slot.held_by_me) {
      return;
    }

    setHoldingSlot(slot.time);
    try {
      const res = await api.post("/appointments/hold", {
        doctor: activeModalDoctor.name,
        date: selectedDate,
        time: slot.time,
        tz_offset: tzOffset,
      });
      if (res.data?.success) {
        setSelectedTime(slot.time);
        setHoldExpiresAt(res.data.data?.expires_at_iso ?? null);
        void fetchSlotsForModal(activeModalDoctor.name, selectedDate, false);
      }
    } catch (err: unknown) {
      const message =
        (err as { response?: { data?: { message?: string } } })?.response?.data
          ?.message || "Slot just became unavailable. Refreshing slots...";
      toast.error(message);
      void fetchSlotsForModal(activeModalDoctor.name, selectedDate, false);
    } finally {
      setHoldingSlot(null);
    }
  };

  const handleSubmitModal = async () => {
    if (!selectedDate || !selectedTime) {
      toast.error("Please select an available date and time slot.");
      return;
    }
    if (!activeModalDoctor) return;

    if (rescheduleTarget && !confirmSaveOpen) {
      setConfirmSaveOpen(true);
      return;
    }

    setConfirmSaveOpen(false);
    setIsBooking(true);
    try {
      if (rescheduleTarget?._id) {
        const res = await api.patch(
          `/appointments/${rescheduleTarget._id}/reschedule`,
          {
            date: selectedDate,
            time: selectedTime,
            tz_offset: tzOffset,
          }
        );
        if (res.data?.success) {
          const updated: BookedAppointment = res.data.data;
          setAppointments((prev) =>
            prev.map((a) => (a._id === rescheduleTarget._id ? updated : a))
          );
          toast.success(
            `Consultation rescheduled to ${updated.date} at ${updated.time}`
          );
          closeModal();
          void fetchDoctors();
        } else {
          toast.error(res.data?.message || "Failed to reschedule consultation.");
        }
      } else {
        const response = await api.post("/appointments/book", {
          doctor: activeModalDoctor.name,
          date: selectedDate,
          time: selectedTime,
          tz_offset: tzOffset,
        });

        if (response.data && response.data.success) {
          const created: BookedAppointment = response.data.data || {
            doctor: activeModalDoctor.name,
            date: selectedDate,
            time: selectedTime,
          };
          setAppointments((prev) => [created, ...prev]);
          localStorage.setItem(
            "demo_consultation",
            JSON.stringify({
              doctor: activeModalDoctor.name,
              specialty: activeModalDoctor.specialty,
              date: created.date,
              time: created.time,
              type: "Online Consultation",
            })
          );
          toast.success(
            `Consultation confirmed with ${activeModalDoctor.name} for ${created.date} at ${created.time}`
          );
          closeModal();
          void fetchDoctors();
        } else {
          toast.error("Failed to book consultation.");
        }
      }
    } catch (err: unknown) {
      const msg =
        (err as { response?: { data?: { message?: string } } })?.response?.data
          ?.message || "An error occurred while booking. Please try again.";
      toast.error(msg);
      if (activeModalDoctor && selectedDate) {
        void fetchSlotsForModal(activeModalDoctor.name, selectedDate, false);
      }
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
        toast.success("Appointment cancelled and slot released");
        setAppointments((prev) =>
          prev.filter((a) => a._id !== cancelTargetId)
        );
        void fetchDoctors();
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

  const todayISO = getLocalTodayISO();
  const holdCountdown = formatHoldRemaining(holdExpiresAt, nowMs);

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
            manage your upcoming video visits in real time.
          </p>
        </div>

        <Badge
          variant={liveConnected ? "success" : "default"}
          className="self-start sm:self-auto gap-1.5"
        >
          <Radio
            className={cn(
              "h-3 w-3",
              liveConnected && "animate-pulse text-emerald-600 dark:text-emerald-400"
            )}
          />
          {liveConnected ? "Live Slot Sync" : "Syncing Slots..."}
        </Badge>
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
              {appointments.map((apt, idx) => {
                const liveInfo = getLiveCountdownInfo(apt, nowMs);
                return (
                  <div
                    key={apt._id || `${apt.doctor}-${idx}`}
                    className="rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50/60 dark:bg-slate-950/40 p-4 flex items-start justify-between gap-3"
                  >
                    <div className="space-y-1.5 min-w-0 flex-1">
                      <div className="flex items-center gap-2 flex-wrap">
                        <Badge
                          variant={liveInfo.phase === "live" ? "success" : "teal"}
                        >
                          <Video className="h-3 w-3" />{" "}
                          {liveInfo.phase === "live"
                            ? "Live Consultation Ready"
                            : "Online Video Visit"}
                        </Badge>
                        <span className="text-[11px] font-medium text-slate-500 dark:text-slate-400 tabular-nums">
                          {liveInfo.label}
                        </span>
                      </div>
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
                      {apt._id && (
                        <div className="flex items-center gap-2 pt-1">
                          <Button
                            type="button"
                            variant={liveInfo.canJoin ? "primary" : "outline"}
                            size="sm"
                            className="h-7 px-2.5 text-xs"
                            onClick={() => setWaitingRoomApt(apt)}
                          >
                            <Video className="h-3 w-3 mr-1" />
                            {liveInfo.canJoin ? "Join Call" : "Waiting Room"}
                          </Button>
                          <Button
                            type="button"
                            variant="ghost"
                            size="sm"
                            className="h-7 px-2.5 text-xs"
                            onClick={() => openRescheduleModal(apt)}
                          >
                            <CalendarClock className="h-3 w-3 mr-1" />
                            Reschedule
                          </Button>
                        </div>
                      )}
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
                );
              })}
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
                        {typeof doc.available_today === "number" && (
                          <>
                            <span>•</span>
                            <span className="tabular-nums">
                              {doc.available_today > 0
                                ? `${doc.available_today} open today`
                                : "Next available tomorrow"}
                            </span>
                          </>
                        )}
                      </div>

                      <div className="pt-1">
                        <Badge
                          variant={
                            doc.next_available_slot ? "success" : "default"
                          }
                        >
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
                      onClick={() => openBookingModal(doc)}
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

      {/* Real-Time Booking / Reschedule Modal */}
      {modalOpen && activeModalDoctor && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 backdrop-blur-[2px] p-4"
          role="dialog"
          aria-modal="true"
        >
          <div className="w-full max-w-md rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 shadow-xl overflow-hidden">
            <div className="flex items-center justify-between px-6 py-4 border-b border-slate-100 dark:border-slate-800">
              <div>
                <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
                  {rescheduleTarget
                    ? "Reschedule Online Consultation"
                    : "Schedule Online Consultation"}
                </h2>
                <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
                  {activeModalDoctor.name} • {activeModalDoctor.specialty}
                </p>
              </div>
              <Button
                variant="ghost"
                size="icon"
                onClick={closeModal}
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
                  onChange={(e) => handleDateChange(e.target.value)}
                />
              </div>

              <div className="space-y-2.5">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-xs font-semibold uppercase tracking-wide text-slate-600 dark:text-slate-400 flex items-center gap-1.5">
                    <Clock className="h-3.5 w-3.5" /> Live Time Slots
                  </span>
                  {holdCountdown && selectedTime && (
                    <span className="inline-flex items-center gap-1 text-[11px] font-medium text-emerald-700 dark:text-emerald-400 tabular-nums">
                      <Lock className="h-3 w-3" />
                      Slot held for {holdCountdown}
                    </span>
                  )}
                </div>

                {slotsLoading ? (
                  <div className="grid grid-cols-3 gap-2">
                    <Skeleton className="h-8 w-full rounded-full" />
                    <Skeleton className="h-8 w-full rounded-full" />
                    <Skeleton className="h-8 w-full rounded-full" />
                    <Skeleton className="h-8 w-full rounded-full" />
                    <Skeleton className="h-8 w-full rounded-full" />
                    <Skeleton className="h-8 w-full rounded-full" />
                  </div>
                ) : slotsList.length === 0 ? (
                  <p className="text-xs text-slate-500 dark:text-slate-400 py-2">
                    Select a date to view real-time available slots.
                  </p>
                ) : (
                  <div className="grid grid-cols-3 gap-2 max-h-56 overflow-y-auto pr-1">
                    {slotsList.map((slot) => {
                      const isUnavailable =
                        slot.status === "past" ||
                        slot.status === "booked" ||
                        (slot.status === "held" && !slot.held_by_me);
                      const isSelected = selectedTime === slot.time;

                      return (
                        <button
                          key={slot.time}
                          type="button"
                          disabled={isUnavailable || holdingSlot === slot.time}
                          onClick={() => void handleSelectSlot(slot)}
                          className={cn(
                            "rounded-full py-1.5 px-2 text-xs font-medium tabular-nums transition-opacity",
                            isUnavailable
                              ? "ios-glass-base ios-glass-light opacity-45 cursor-not-allowed line-through"
                              : isSelected
                              ? "ios-glass-base ios-glass-primary cursor-pointer"
                              : "ios-glass-base ios-glass-light cursor-pointer"
                          )}
                          title={
                            slot.status === "booked"
                              ? "Already booked"
                              : slot.status === "held" && !slot.held_by_me
                              ? "Currently held by another patient"
                              : slot.status === "past"
                              ? "Time has passed"
                              : "Click to hold and select slot"
                          }
                        >
                          {holdingSlot === slot.time
                            ? "Holding..."
                            : slot.status === "held" && !slot.held_by_me
                            ? `${slot.display_time} · Held`
                            : slot.display_time}
                        </button>
                      );
                    })}
                  </div>
                )}

                <div className="flex items-center justify-between text-[11px] text-slate-500 dark:text-slate-400 pt-1">
                  <span>
                    Unavailable, past, and reserved slots update automatically.
                  </span>
                </div>
              </div>
            </div>

            <div className="px-6 py-4 bg-slate-50 dark:bg-slate-950/40 border-t border-slate-100 dark:border-slate-800 flex justify-end gap-2.5">
              <Button
                variant="outline"
                disabled={isBooking}
                onClick={closeModal}
              >
                Cancel
              </Button>
              <Button
                onClick={() => void handleSubmitModal()}
                disabled={isBooking || !selectedDate || !selectedTime}
              >
                {isBooking
                  ? rescheduleTarget
                    ? "Saving..."
                    : "Booking..."
                  : rescheduleTarget
                  ? "Save New Time"
                  : "Confirm Consultation"}
              </Button>
            </div>
          </div>
        </div>
      )}

      {/* Video Consultation Waiting Room Modal */}
      {waitingRoomApt && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 backdrop-blur-[2px] p-4"
          role="dialog"
          aria-modal="true"
        >
          <div className="w-full max-w-md rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 shadow-xl overflow-hidden">
            <div className="flex items-center justify-between px-6 py-4 border-b border-slate-100 dark:border-slate-800">
              <div>
                <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
                  Consultation Waiting Room
                </h2>
                <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
                  {waitingRoomApt.doctor} • {waitingRoomApt.date} at{" "}
                  {waitingRoomApt.time}
                </p>
              </div>
              <Button
                variant="ghost"
                size="icon"
                onClick={() => setWaitingRoomApt(null)}
                aria-label="Leave waiting room"
              >
                <X className="h-4 w-4" />
              </Button>
            </div>

            <div className="p-6 space-y-4">
              <div className="rounded-xl bg-slate-900 text-slate-100 p-6 flex flex-col items-center justify-center text-center space-y-3">
                <div className="h-12 w-12 rounded-full bg-emerald-500/20 text-emerald-400 flex items-center justify-center">
                  <Video className="h-6 w-6" />
                </div>
                <div className="space-y-1">
                  <p className="text-sm font-semibold">
                    {getLiveCountdownInfo(waitingRoomApt, nowMs).phase === "live"
                      ? "Your consultation room is active"
                      : "Connected to Consultation Room"}
                  </p>
                  <p className="text-xs text-slate-300 tabular-nums">
                    Status: {getLiveCountdownInfo(waitingRoomApt, nowMs).label}
                  </p>
                </div>
              </div>

              <div className="flex items-center justify-center gap-3">
                <Button
                  type="button"
                  variant={micEnabled ? "outline" : "destructive"}
                  size="sm"
                  onClick={() => setMicEnabled((v) => !v)}
                >
                  {micEnabled ? (
                    <>
                      <Mic className="h-3.5 w-3.5 mr-1.5" /> Mic On
                    </>
                  ) : (
                    <>
                      <MicOff className="h-3.5 w-3.5 mr-1.5" /> Mic Muted
                    </>
                  )}
                </Button>
                <Button
                  type="button"
                  variant={camEnabled ? "outline" : "destructive"}
                  size="sm"
                  onClick={() => setCamEnabled((v) => !v)}
                >
                  {camEnabled ? (
                    <>
                      <Video className="h-3.5 w-3.5 mr-1.5" /> Camera On
                    </>
                  ) : (
                    <>
                      <VideoOff className="h-3.5 w-3.5 mr-1.5" /> Camera Off
                    </>
                  )}
                </Button>
              </div>
            </div>

            <div className="px-6 py-4 bg-slate-50 dark:bg-slate-950/40 border-t border-slate-100 dark:border-slate-800 flex justify-end">
              <Button
                variant="destructive"
                onClick={() => setWaitingRoomApt(null)}
              >
                <PhoneOff className="h-4 w-4 mr-1.5" /> Leave Room
              </Button>
            </div>
          </div>
        </div>
      )}

      <ConfirmAlertDialog
        open={confirmSaveOpen}
        title="Save rescheduled consultation?"
        description={`Move your consultation with ${activeModalDoctor?.name || "this doctor"} to ${selectedDate} at ${slotsList.find((s) => s.time === selectedTime)?.display_time || selectedTime}?`}
        confirmLabel="Save Changes"
        isLoading={isBooking}
        onConfirm={() => void handleSubmitModal()}
        onCancel={() => setConfirmSaveOpen(false)}
      />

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
