import React from "react";
import { AlertTriangle } from "lucide-react";
import { Card, CardContent } from "@/components/ui/card";

export function PrivacyPolicyPage() {
  return (
    <div className="mx-auto max-w-3xl px-4 sm:px-6 lg:px-8 py-14 sm:py-20">
      <Card>
        <CardContent className="p-6 sm:p-10 space-y-6">
          <div className="border-b border-slate-100 dark:border-slate-800 pb-5">
            <h1 className="text-2xl sm:text-3xl font-semibold tracking-tight text-slate-900 dark:text-slate-50">
              Privacy Policy
            </h1>
            <p className="mt-1.5 text-xs text-slate-400">
              Last updated: {new Date().toLocaleDateString()}
            </p>
          </div>

          <p className="text-sm leading-relaxed text-slate-600 dark:text-slate-300">
            Welcome to MediCare AI. Your privacy is critically important to us.
            We understand that medical and health information is highly
            sensitive, and we are committed to protecting the data you share
            with our platform.
          </p>

          <div className="rounded-xl border border-amber-200/80 dark:border-amber-900/50 bg-amber-50/60 dark:bg-amber-950/20 p-4 flex items-start gap-3">
            <AlertTriangle className="h-4 w-4 text-amber-700 dark:text-amber-400 shrink-0 mt-0.5" />
            <div className="space-y-1 text-xs sm:text-sm text-amber-900 dark:text-amber-200">
              <p className="font-semibold">Important AI Disclaimer</p>
              <p className="leading-relaxed">
                MediCare AI is an Artificial Intelligence informational support
                platform. While we strive for clarity and accuracy, AI can make
                mistakes or misinterpret uploaded records. Always consult a
                qualified physician for any medical decisions, diagnoses, or
                treatments.
              </p>
            </div>
          </div>

          <section className="space-y-2">
            <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
              Information We Collect
            </h2>
            <p className="text-sm leading-relaxed text-slate-600 dark:text-slate-300">
              When you use our services, we collect account details such as your
              name and email address, as well as medical records, skin images,
              or appointment details you choose to submit. This information is
              used solely to deliver the features you request.
            </p>
          </section>

          <section className="space-y-2">
            <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
              How We Use Your Information
            </h2>
            <p className="text-sm leading-relaxed text-slate-600 dark:text-slate-300">
              Submitted content is processed to generate report summaries, answer
              health queries, run preliminary skin screenings, and coordinate
              appointments. We do not sell your personal or medical data to
              third parties.
            </p>
          </section>

          <section className="space-y-2">
            <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
              Your Rights
            </h2>
            <p className="text-sm leading-relaxed text-slate-600 dark:text-slate-300">
              You may access, update, or delete your stored reports and
              appointments from your account at any time. By using MediCare AI,
              you acknowledge and consent to the practices outlined in this
              policy.
            </p>
          </section>
        </CardContent>
      </Card>
    </div>
  );
}
