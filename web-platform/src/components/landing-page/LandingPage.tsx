"use client";

import React from "react";
import Link from "next/link";
import {
  Activity,
  ArrowRight,
  Calendar,
  CheckCircle2,
  FileText,
  Lock,
  MessageSquare,
  ScanLine,
  ShieldCheck,
} from "lucide-react";
import { useAuth } from "@/context/AuthContext";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";

const capabilities = [
  {
    name: "AI Medical Assistant",
    description:
      "Ask symptom questions, explore medical terminology in plain language, and attach your reports for grounded context.",
    icon: MessageSquare,
    href: "/chat",
  },
  {
    name: "Smart Report Analysis",
    description:
      "Upload PDF lab panels or diagnostic scans to extract key findings, highlight flagged markers, and export clean PDFs.",
    icon: FileText,
    href: "/reports",
  },
  {
    name: "Skin Condition Screening",
    description:
      "Upload a photo of a skin concern to receive preliminary visual observations, severity cues, and follow-up guidance.",
    icon: ScanLine,
    href: "/skin-analysis",
  },
  {
    name: "Doctor Consultations",
    description:
      "Browse specialists, filter by consultation language, and schedule online video appointments in seconds.",
    icon: Calendar,
    href: "/appointments",
  },
];

const trustPoints = [
  {
    title: "Built-in Emergency Triage",
    description:
      "Automatically detects critical symptom language and prioritizes immediate medical escalation.",
    icon: ShieldCheck,
  },
  {
    title: "Multilingual Guidance",
    description:
      "Supports English, Hindi, Telugu, and Tamil across voice input and AI responses.",
    icon: Activity,
  },
  {
    title: "Private Patient Workspace",
    description:
      "Your medical documents, assessments, and appointments stay organized under JWT-authenticated access.",
    icon: Lock,
  },
];

export function LandingPage() {
  const { isAuthenticated } = useAuth();

  return (
    <div className="w-full">
      {/* Hero Section */}
      <section className="border-b border-slate-200/80 dark:border-slate-800/80 bg-white dark:bg-[#0f172a]">
        <div className="mx-auto max-w-6xl px-4 sm:px-6 lg:px-8 py-16 sm:py-24">
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-12 items-center">
            <div className="lg:col-span-7 space-y-6">
              <Badge variant="teal">Patient-First Clinical Intelligence</Badge>

              <h1 className="text-3xl sm:text-5xl font-semibold tracking-tight text-[#0f172a] dark:text-slate-50 leading-[1.12]">
                Understand your health records and prepare for every visit.
              </h1>

              <p className="text-base sm:text-lg text-slate-600 dark:text-slate-300 leading-relaxed max-w-2xl">
                MediCare AI brings together medical report explanations, a
                safety-aware AI assistant, preliminary skin screening, and
                online specialist appointments in one calm, transparent workspace.
              </p>

              <div className="flex flex-wrap items-center gap-3 pt-2">
                {isAuthenticated ? (
                  <Button asChild size="lg" variant="primary">
                    <Link href="/dashboard">
                      Open Health Dashboard
                      <ArrowRight className="h-4 w-4" />
                    </Link>
                  </Button>
                ) : (
                  <>
                    <Button asChild size="lg" variant="primary">
                      <Link href="/register">
                        Create free account
                        <ArrowRight className="h-4 w-4" />
                      </Link>
                    </Button>
                    <Button asChild size="lg" variant="outline">
                      <Link href="/login">Sign in</Link>
                    </Button>
                  </>
                )}
              </div>

              <div className="flex flex-wrap items-center gap-x-6 gap-y-2 pt-2 text-xs text-slate-500 dark:text-slate-400">
                <span className="inline-flex items-center gap-1.5">
                  <CheckCircle2 className="h-3.5 w-3.5 text-teal-600" />
                  PDF &amp; image OCR report parsing
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <CheckCircle2 className="h-3.5 w-3.5 text-teal-600" />
                  Multilingual AI assistant
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <CheckCircle2 className="h-3.5 w-3.5 text-teal-600" />
                  Transparent medical disclaimers
                </span>
              </div>
            </div>

            {/* Structured Product Preview Panel */}
            <div className="lg:col-span-5">
              <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-[#f8fafc] dark:bg-[#090e17] p-5 shadow-sm space-y-4">
                <div className="flex items-center justify-between pb-3 border-b border-slate-200/80 dark:border-slate-800">
                  <div>
                    <p className="text-xs font-medium text-slate-500 dark:text-slate-400">
                      Workspace Overview
                    </p>
                    <p className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                      Patient Care Summary
                    </p>
                  </div>
                  <Badge variant="success">Active</Badge>
                </div>

                <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 space-y-2.5">
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-semibold text-slate-900 dark:text-slate-100 flex items-center gap-1.5">
                      <FileText className="h-3.5 w-3.5 text-teal-600" />
                      Lab Report Breakdown
                    </span>
                    <Badge variant="teal">AI Structured</Badge>
                  </div>
                  <div className="grid grid-cols-2 gap-2 pt-1">
                    <div className="rounded-lg bg-emerald-50/70 dark:bg-emerald-950/30 border border-emerald-200/70 dark:border-emerald-900/50 p-2.5">
                      <p className="text-[11px] text-slate-500 dark:text-slate-400">
                        Normal Markers
                      </p>
                      <p className="text-xs font-semibold text-emerald-800 dark:text-emerald-300 mt-0.5">
                        Highlighted clearly
                      </p>
                    </div>
                    <div className="rounded-lg bg-amber-50/70 dark:bg-amber-950/30 border border-amber-200/70 dark:border-amber-900/50 p-2.5">
                      <p className="text-[11px] text-slate-500 dark:text-slate-400">
                        Flagged Values
                      </p>
                      <p className="text-xs font-semibold text-amber-800 dark:text-amber-300 mt-0.5">
                        Plain explanations
                      </p>
                    </div>
                  </div>
                </div>

                <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 flex items-center justify-between gap-3">
                  <div className="flex items-center gap-3 min-w-0">
                    <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-teal-50 dark:bg-teal-950/60 text-teal-700 dark:text-teal-400">
                      <MessageSquare className="h-4 w-4" />
                    </div>
                    <div className="min-w-0">
                      <p className="text-xs font-semibold text-slate-900 dark:text-slate-100">
                        AI Medical Assistant
                      </p>
                      <p className="text-[11px] text-slate-500 dark:text-slate-400 truncate">
                        Context-aware answers grounded in your reports
                      </p>
                    </div>
                  </div>
                  <ArrowRight className="h-4 w-4 text-slate-400 shrink-0" />
                </div>

                <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 flex items-center justify-between gap-3">
                  <div className="flex items-center gap-3 min-w-0">
                    <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-slate-100 dark:bg-slate-800 text-slate-700 dark:text-slate-300">
                      <Calendar className="h-4 w-4" />
                    </div>
                    <div className="min-w-0">
                      <p className="text-xs font-semibold text-slate-900 dark:text-slate-100">
                        Specialist Consultations
                      </p>
                      <p className="text-[11px] text-slate-500 dark:text-slate-400 truncate">
                        Online appointments in your preferred language
                      </p>
                    </div>
                  </div>
                  <ArrowRight className="h-4 w-4 text-slate-400 shrink-0" />
                </div>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* Capabilities Section */}
      <section
        id="features"
        className="mx-auto max-w-6xl px-4 sm:px-6 lg:px-8 py-16 sm:py-24"
      >
        <div className="max-w-2xl mb-12">
          <p className="text-xs font-semibold uppercase tracking-wider text-teal-700 dark:text-teal-400">
            Platform Capabilities
          </p>
          <h2 className="mt-2 text-2xl sm:text-3xl font-semibold tracking-tight text-slate-900 dark:text-slate-50">
            Essential tools for everyday health clarity
          </h2>
          <p className="mt-2 text-sm sm:text-base text-slate-600 dark:text-slate-400 leading-relaxed">
            Designed around real patient workflows — from decoding complex blood
            work to preparing informed questions for your doctor.
          </p>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
          {capabilities.map((item) => (
            <Link
              key={item.name}
              href={isAuthenticated ? item.href : "/register"}
              className="group rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-6 transition-all duration-150 hover:border-teal-400 dark:hover:border-teal-700 hover:shadow-xs flex flex-col justify-between gap-5"
            >
              <div className="space-y-3">
                <div className="flex h-10 w-10 items-center justify-center rounded-lg border border-teal-200/70 dark:border-teal-800/60 bg-teal-50 dark:bg-teal-950/60 text-teal-700 dark:text-teal-400">
                  <item.icon className="h-5 w-5" />
                </div>
                <h3 className="text-lg font-semibold text-slate-900 dark:text-slate-100">
                  {item.name}
                </h3>
                <p className="text-sm leading-relaxed text-slate-600 dark:text-slate-400">
                  {item.description}
                </p>
              </div>
              <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-teal-700 dark:text-teal-400">
                Explore {item.name}
                <ArrowRight className="h-3.5 w-3.5 transition-transform group-hover:translate-x-0.5" />
              </span>
            </Link>
          ))}
        </div>
      </section>

      {/* Clinical Trust Strip */}
      <section className="border-y border-slate-200/80 dark:border-slate-800/80 bg-white dark:bg-[#0f172a]">
        <div className="mx-auto max-w-6xl px-4 sm:px-6 lg:px-8 py-14">
          <div className="grid grid-cols-1 md:grid-cols-3 gap-8">
            {trustPoints.map((point) => (
              <div key={point.title} className="space-y-2.5">
                <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-slate-100 dark:bg-slate-800 text-slate-800 dark:text-slate-200">
                  <point.icon className="h-4 w-4" />
                </div>
                <h3 className="text-base font-semibold text-slate-900 dark:text-slate-100">
                  {point.title}
                </h3>
                <p className="text-sm text-slate-600 dark:text-slate-400 leading-relaxed">
                  {point.description}
                </p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* Bottom CTA */}
      <section className="mx-auto max-w-6xl px-4 sm:px-6 lg:px-8 py-16">
        <div className="rounded-2xl bg-[#0f172a] text-white p-8 sm:p-12 flex flex-col md:flex-row md:items-center justify-between gap-6 border border-slate-800">
          <div className="max-w-xl space-y-2">
            <h2 className="text-2xl font-semibold tracking-tight">
              Take control of your health records today
            </h2>
            <p className="text-sm text-slate-300 leading-relaxed">
              Sign up in seconds to upload your first report, inspect health
              insights, or start a conversation with MediCare AI.
            </p>
          </div>
          <div className="flex flex-wrap gap-3 shrink-0">
            <Button
              asChild
              size="lg"
              className="bg-teal-600 hover:bg-teal-500 text-white"
            >
              <Link href={isAuthenticated ? "/dashboard" : "/register"}>
                {isAuthenticated ? "Open Dashboard" : "Get started free"}
                <ArrowRight className="h-4 w-4" />
              </Link>
            </Button>
          </div>
        </div>
      </section>
    </div>
  );
}
