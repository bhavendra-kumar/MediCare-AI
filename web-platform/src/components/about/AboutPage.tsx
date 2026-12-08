import React from "react";
import Link from "next/link";
import {
  ArrowRight,
  Calendar,
  FileText,
  MessageSquare,
  ScanLine,
} from "lucide-react";
import { BrandLogo } from "@/components/ui/brand-logo";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";

const services = [
  {
    icon: MessageSquare,
    title: "AI Medical Assistant",
    description:
      "Get clear, accessible answers to medical questions and symptom inquiries in multiple languages, paired with safety-first triage prompts.",
  },
  {
    icon: FileText,
    title: "Smart Medical Reports",
    description:
      "Upload PDF lab reports or diagnostic scans to extract key findings, separate flagged values from normal indicators, and export clean summaries.",
  },
  {
    icon: ScanLine,
    title: "Skin Condition Screening",
    description:
      "Submit clear images of skin concerns for preliminary pattern assessment and guidance on when to follow up with a dermatologist.",
  },
  {
    icon: Calendar,
    title: "Specialist Appointments",
    description:
      "Browse doctors by specialty and preferred language, schedule online consultations, and keep upcoming visits organized.",
  },
];

export function AboutPage() {
  return (
    <div className="mx-auto max-w-4xl px-4 sm:px-6 lg:px-8 py-14 sm:py-20 space-y-10">
      <div className="space-y-4">
        <BrandLogo />
        <h1 className="text-3xl sm:text-4xl font-semibold tracking-tight text-slate-900 dark:text-slate-50">
          About MediCare AI
        </h1>
        <p className="text-base sm:text-lg text-slate-600 dark:text-slate-300 leading-relaxed max-w-2xl">
          Our mission is to bridge the gap between complex medical information
          and everyday patient understanding through responsible, accessible AI
          tools.
        </p>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        {services.map((service) => (
          <Card key={service.title}>
            <CardContent className="p-6 space-y-3">
              <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-teal-50 dark:bg-teal-950/60 text-teal-700 dark:text-teal-400 border border-teal-200/60 dark:border-teal-800/60">
                <service.icon className="h-4 w-4" />
              </div>
              <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
                {service.title}
              </h2>
              <p className="text-sm text-slate-600 dark:text-slate-400 leading-relaxed">
                {service.description}
              </p>
            </CardContent>
          </Card>
        ))}
      </div>

      <Card className="bg-white dark:bg-slate-900">
        <CardContent className="p-6 sm:p-8 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div className="space-y-1">
            <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
              Ready to explore your health workspace?
            </h2>
            <p className="text-sm text-slate-500 dark:text-slate-400">
              Create a free account or get in touch with our team.
            </p>
          </div>
          <div className="flex items-center gap-3 shrink-0">
            <Button variant="outline" asChild>
              <Link href="/contact">Contact Us</Link>
            </Button>
            <Button variant="primary" asChild>
              <Link href="/register">
                Get Started <ArrowRight className="h-4 w-4" />
              </Link>
            </Button>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
