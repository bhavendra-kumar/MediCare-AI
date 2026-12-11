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
import { HumanAiHandshake } from "@/components/landing-page/HumanAiHandshake";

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
      <section className="relative overflow-hidden border-b border-[#CBD5E1] dark:border-slate-800/80 dashboard-canvas">
        <div className="mx-auto max-w-6xl px-4 sm:px-6 lg:px-8 py-14 sm:py-20">
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-10 lg:gap-12 items-center">
            <div className="lg:col-span-6 space-y-6">
              <Badge variant="teal">Patient-First Clinical Intelligence</Badge>

              <h1 className="font-display text-3xl sm:text-5xl font-bold tracking-tight text-[#111827] dark:text-slate-50 leading-[1.12]">
                Human care meets{" "}
                <span className="text-[#2563EB] dark:text-blue-400">
                  clinical AI
                </span>{" "}
                for every visit.
              </h1>

              <p className="text-base sm:text-lg text-[#64748B] dark:text-slate-300 leading-relaxed max-w-xl">
                MediCare AI brings together medical report explanations, a
                safety-aware AI assistant, preliminary skin screening, and
                online specialist appointments in one calm, transparent workspace.
              </p>

              <div className="flex flex-wrap items-center gap-3 pt-1">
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
                <Button asChild size="lg" variant="outline">
                  <Link href="#features">Explore Features</Link>
                </Button>
              </div>

              <div className="flex flex-wrap items-center gap-x-5 gap-y-2 pt-2 text-xs text-[#64748B] dark:text-slate-400">
                <span className="inline-flex items-center gap-1.5">
                  <CheckCircle2 className="h-3.5 w-3.5 text-[#10B981]" />
                  PDF &amp; image OCR report parsing
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <CheckCircle2 className="h-3.5 w-3.5 text-[#10B981]" />
                  Multilingual AI assistant
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <CheckCircle2 className="h-3.5 w-3.5 text-[#10B981]" />
                  Transparent medical disclaimers
                </span>
              </div>
            </div>

            {/* Human x Robotic AI Handshake Motion Visual */}
            <div className="lg:col-span-6">
              <HumanAiHandshake />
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
          <p className="text-xs font-semibold uppercase tracking-wider text-[#2563EB] dark:text-blue-400">
            Platform Capabilities
          </p>
          <h2 className="font-display mt-2 text-2xl sm:text-3xl font-bold tracking-tight text-[#111827] dark:text-slate-50">
            Essential tools for everyday health clarity
          </h2>
          <p className="mt-2 text-sm sm:text-base text-[#64748B] dark:text-slate-400 leading-relaxed">
            Designed around real patient workflows — from decoding complex blood
            work to preparing informed questions for your doctor.
          </p>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
          {capabilities.map((item) => (
            <Link
              key={item.name}
              href={isAuthenticated ? item.href : "/register"}
              className="dashboard-card group p-6 transition-all duration-150 hover:border-[#2563EB]/60 flex flex-col justify-between gap-5"
            >
              <div className="space-y-3">
                <div className="flex h-10 w-10 items-center justify-center rounded-full bg-[#EEF2FF] text-[#4F46E5] dark:bg-indigo-950/60 dark:text-indigo-300">
                  <item.icon className="h-5 w-5" />
                </div>
                <h3 className="font-display text-lg font-semibold text-[#111827] dark:text-slate-100">
                  {item.name}
                </h3>
                <p className="text-sm leading-relaxed text-[#64748B] dark:text-slate-400">
                  {item.description}
                </p>
              </div>
              <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-[#2563EB] dark:text-blue-400">
                Explore {item.name}
                <ArrowRight className="h-3.5 w-3.5 transition-transform group-hover:translate-x-0.5" />
              </span>
            </Link>
          ))}
        </div>
      </section>

      {/* Clinical Trust Strip */}
      <section className="border-y border-[#CBD5E1] dark:border-slate-800/80 bg-white dark:bg-[#0f172a]">
        <div className="mx-auto max-w-6xl px-4 sm:px-6 lg:px-8 py-14">
          <div className="grid grid-cols-1 md:grid-cols-3 gap-8">
            {trustPoints.map((point) => (
              <div key={point.title} className="space-y-2.5">
                <div className="flex h-9 w-9 items-center justify-center rounded-full bg-[#EEF2FF] text-[#4F46E5] dark:bg-indigo-950/60 dark:text-indigo-300">
                  <point.icon className="h-4 w-4" />
                </div>
                <h3 className="font-display text-base font-semibold text-[#111827] dark:text-slate-100">
                  {point.title}
                </h3>
                <p className="text-sm text-[#64748B] dark:text-slate-400 leading-relaxed">
                  {point.description}
                </p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* Bottom CTA */}
      <section className="mx-auto max-w-6xl px-4 sm:px-6 lg:px-8 py-16">
        <div className="rounded-2xl bg-[#0F172A] text-white p-8 sm:p-12 flex flex-col md:flex-row md:items-center justify-between gap-6 border border-slate-800 shadow-lg">
          <div className="max-w-xl space-y-2">
            <h2 className="font-display text-2xl font-bold tracking-tight">
              Take control of your health records today
            </h2>
            <p className="text-sm text-slate-300 leading-relaxed">
              Sign up in seconds to upload your first report, inspect health
              insights, or start a conversation with MediCare AI.
            </p>
          </div>
          <div className="flex flex-wrap gap-3 shrink-0">
            <Button asChild size="lg" variant="primary">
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
