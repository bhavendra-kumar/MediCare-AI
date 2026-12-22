"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import {
  Bell,
  Calendar,
  CheckCheck,
  FileText,
  ScanLine,
} from "lucide-react";
import { toast } from "sonner";
import api from "@/services/api";
import { useAuth } from "@/context/AuthContext";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { EmptyState } from "@/components/ui/empty-state";
import {
  formatClinicalDate,
  getReadNotificationIds,
  saveReadNotificationIds,
} from "@/lib/clinical";
import { cn } from "@/lib/utils";

interface NotificationItem {
  id: string;
  title: string;
  description: string;
  time: string;
  category: "appointment" | "report" | "skin" | "system";
  href?: string;
}

interface BackendNotification {
  _id?: string;
  id?: string;
  title?: string;
  body?: string;
  message?: string;
  created_at?: string;
}

export function NotificationsList() {
  const { user } = useAuth();
  const [items, setItems] = useState<NotificationItem[]>([]);
  const [readIds, setReadIds] = useState<string[]>([]);
  const [filter, setFilter] = useState<"all" | "unread">("all");
  const [isLoading, setIsLoading] = useState(true);

  useEffect(() => {
    let active = true;

    const loadNotifications = async () => {
      const [notifRes, aptRes, repRes, skinRes] = await Promise.allSettled([
        api.get("/notifications/"),
        api.get("/appointments/"),
        api.get("/reports/history?page=1&limit=5&summary_only=true"),
        api.get("/skin/history"),
      ]);

      const aggregated: NotificationItem[] = [];

      if (notifRes.status === "fulfilled") {
        const rawList: BackendNotification[] =
          notifRes.value.data?.notifications ?? [];
        rawList.forEach((n, idx) => {
          aggregated.push({
            id: n._id || n.id || `sys-${idx}`,
            title: n.title || "Health Alert",
            description: n.body || n.message || "",
            time: n.created_at ? formatClinicalDate(n.created_at) : "Recent",
            category: "system",
          });
        });
      }

      if (aptRes.status === "fulfilled" && aptRes.value.data?.success) {
        const apts = aptRes.value.data.data ?? [];
        apts.slice(0, 4).forEach(
          (
            apt: { _id?: string; doctor: string; date: string; time: string },
            idx: number
          ) => {
            aggregated.push({
              id: `apt-${apt._id || idx}`,
              title: "Scheduled Consultation",
              description: `Online visit with ${apt.doctor} scheduled for ${apt.date} at ${apt.time}.`,
              time: apt.date,
              category: "appointment",
              href: "/appointments",
            });
          }
        );
      }

      if (repRes.status === "fulfilled" && repRes.value.data?.success) {
        const reps = repRes.value.data.data ?? [];
        reps.slice(0, 4).forEach(
          (rep: { filename: string; created_at: string }, idx: number) => {
            aggregated.push({
              id: `rep-${rep.filename}-${idx}`,
              title: "Medical Report Analyzed",
              description: `${rep.filename} has been processed and is ready for review.`,
              time: formatClinicalDate(rep.created_at),
              category: "report",
              href: `/reports/${encodeURIComponent(rep.filename)}`,
            });
          }
        );
      }

      if (skinRes.status === "fulfilled" && skinRes.value.data?.success) {
        const skins = skinRes.value.data.data ?? [];
        skins.slice(0, 2).forEach(
          (
            s: { _id?: string; analysis?: { condition?: string } },
            idx: number
          ) => {
            aggregated.push({
              id: `skin-${s._id || idx}`,
              title: "Skin Screening Saved",
              description: s.analysis?.condition
                ? `Preliminary observation: ${s.analysis.condition}.`
                : "Your skin assessment result is saved in history.",
              time: "Saved",
              category: "skin",
              href: "/skin-analysis",
            });
          }
        );
      }

      if (!active) return;
      setReadIds(getReadNotificationIds(user?.email));
      setItems(aggregated);
      setIsLoading(false);
    };

    loadNotifications();
    return () => {
      active = false;
    };
  }, [user?.email]);

  const markAsRead = (id: string) => {
    if (readIds.includes(id)) return;
    const next = [...readIds, id];
    setReadIds(next);
    saveReadNotificationIds(next, user?.email);
  };

  const markAllAsRead = () => {
    const allIds = items.map((i) => i.id);
    setReadIds(allIds);
    saveReadNotificationIds(allIds, user?.email);
    toast.success("All notifications marked as read");
  };

  const visibleItems =
    filter === "unread"
      ? items.filter((i) => !readIds.includes(i.id))
      : items;

  const unreadCount = items.filter((i) => !readIds.includes(i.id)).length;

  const getIcon = (cat: NotificationItem["category"]) => {
    switch (cat) {
      case "appointment":
        return Calendar;
      case "report":
        return FileText;
      case "skin":
        return ScanLine;
      default:
        return Bell;
    }
  };

  return (
    <div className="max-w-4xl mx-auto space-y-6 pb-10">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2.5">
            <h1 className="text-2xl font-semibold tracking-tight text-slate-900 dark:text-slate-50">
              Notifications
            </h1>
            {unreadCount > 0 && (
              <Badge variant="teal" className="tabular-nums">
                {unreadCount} unread
              </Badge>
            )}
          </div>
          <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">
            Updates from your analyzed reports, skin screenings, and scheduled
            consultations.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <div className="inline-flex rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-0.5">
            <button
              type="button"
              onClick={() => setFilter("all")}
              className={cn(
                "rounded-md px-3 py-1 text-xs font-medium transition-colors cursor-pointer",
                filter === "all"
                  ? "bg-slate-900 text-white dark:bg-slate-800"
                  : "text-slate-600 dark:text-slate-400"
              )}
            >
              All
            </button>
            <button
              type="button"
              onClick={() => setFilter("unread")}
              className={cn(
                "rounded-md px-3 py-1 text-xs font-medium transition-colors cursor-pointer",
                filter === "unread"
                  ? "bg-slate-900 text-white dark:bg-slate-800"
                  : "text-slate-600 dark:text-slate-400"
              )}
            >
              Unread
            </button>
          </div>

          <Button
            variant="outline"
            size="sm"
            onClick={markAllAsRead}
            disabled={unreadCount === 0}
          >
            <CheckCheck className="h-3.5 w-3.5" />
            Mark all read
          </Button>
        </div>
      </div>

      <Card>
        <CardContent className="p-0">
          {isLoading ? (
            <div className="p-5 space-y-3">
              <Skeleton className="h-16 w-full" />
              <Skeleton className="h-16 w-full" />
              <Skeleton className="h-16 w-full" />
            </div>
          ) : visibleItems.length === 0 ? (
            <EmptyState
              icon={Bell}
              title={
                filter === "unread"
                  ? "No unread notifications"
                  : "You're all caught up"
              }
              description={
                filter === "unread"
                  ? "Switch to All to see your recent activity updates."
                  : "Activity updates will appear here when you analyze reports or book visits."
              }
              className="border-0 rounded-xl"
            />
          ) : (
            <ul className="divide-y divide-slate-100 dark:divide-slate-800">
              {visibleItems.map((item) => {
                const isUnread = !readIds.includes(item.id);
                const Icon = getIcon(item.category);

                return (
                  <li
                    key={item.id}
                    onClick={() => markAsRead(item.id)}
                    className={cn(
                      "p-4 sm:p-5 flex items-start justify-between gap-4 transition-colors cursor-pointer",
                      isUnread
                        ? "bg-[#EFF6FF]/60 hover:bg-[#EFF6FF] dark:bg-blue-950/20 dark:hover:bg-blue-950/30"
                        : "hover:bg-[#F1F5F9]/70 dark:hover:bg-slate-800/40"
                    )}
                  >
                    <div className="flex items-start gap-3.5 min-w-0">
                      <div
                        className={cn(
                          "mt-0.5 flex h-9 w-9 shrink-0 items-center justify-center rounded-full border",
                          isUnread
                            ? "border-[#C7D2FE] bg-[#EEF2FF] text-[#4F46E5] dark:border-indigo-800 dark:bg-indigo-950/60 dark:text-indigo-300"
                            : "border-[#CBD5E1] bg-[#F1F5F9] text-[#64748B] dark:border-slate-800 dark:bg-slate-900 dark:text-slate-400"
                        )}
                      >
                        <Icon className="h-4 w-4" />
                      </div>
                      <div className="min-w-0">
                        <div className="flex items-center gap-2">
                          <h3 className="font-display text-sm font-semibold text-[#111827] dark:text-slate-100">
                            {item.title}
                          </h3>
                          {isUnread && (
                            <span className="h-2 w-2 rounded-full bg-[#2563EB] dark:bg-blue-400" />
                          )}
                        </div>
                        <p className="mt-0.5 text-sm text-[#64748B] dark:text-slate-400">
                          {item.description}
                        </p>
                        {item.href && (
                          <Link
                            href={item.href}
                            onClick={(e) => e.stopPropagation()}
                            className="mt-2 inline-block text-xs font-semibold text-[#2563EB] hover:underline dark:text-blue-400"
                          >
                            View details →
                          </Link>
                        )}
                      </div>
                    </div>

                    <span className="text-xs text-slate-400 whitespace-nowrap shrink-0 tabular-nums">
                      {item.time}
                    </span>
                  </li>
                );
              })}
            </ul>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
