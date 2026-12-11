"use client";

import React, { useState } from "react";
import { Activity, RotateCcw, ShieldCheck, Sparkles } from "lucide-react";

export function HumanAiHandshake() {
  const [replayKey, setReplayKey] = useState(0);

  return (
    <div className="relative rounded-3xl bg-[#0F172A] border border-slate-800 shadow-[0_24px_48px_-12px_rgba(15,23,42,0.4)] overflow-hidden p-5 sm:p-6 text-white">
      {/* Embedded Keyframes for Smooth Spring Handshake Physics */}
      <style>{`
        @keyframes humanApproachAndShake {
          0% {
            transform: translate(-85px, 14px) rotate(6deg);
            opacity: 0;
          }
          35% {
            transform: translate(16px, -2px) rotate(-1.5deg);
            opacity: 1;
          }
          48% {
            transform: translate(12px, 0px) rotate(0deg);
          }
          60% {
            transform: translate(12px, -7px) rotate(-2.5deg);
          }
          72% {
            transform: translate(12px, 6px) rotate(2deg);
          }
          84% {
            transform: translate(12px, -3px) rotate(-1deg);
          }
          100% {
            transform: translate(12px, 0px) rotate(0deg);
            opacity: 1;
          }
        }

        @keyframes robotApproachAndShake {
          0% {
            transform: translate(85px, 14px) rotate(-6deg);
            opacity: 0;
          }
          35% {
            transform: translate(-18px, -2px) rotate(1.5deg);
            opacity: 1;
          }
          48% {
            transform: translate(-14px, 0px) rotate(0deg);
          }
          60% {
            transform: translate(-14px, -7px) rotate(2.5deg);
          }
          72% {
            transform: translate(-14px, 6px) rotate(-2deg);
          }
          84% {
            transform: translate(-14px, -3px) rotate(1deg);
          }
          100% {
            transform: translate(-14px, 0px) rotate(0deg);
            opacity: 1;
          }
        }

        @keyframes fingerGripClasp {
          0%, 36% {
            transform: translate(18px, 0px) scaleX(0.85);
            opacity: 0;
          }
          48% {
            transform: translate(0px, 0px) scaleX(1);
            opacity: 1;
          }
          60% {
            transform: translate(0px, -7px) scaleX(1);
            opacity: 1;
          }
          72% {
            transform: translate(0px, 6px) scaleX(1);
            opacity: 1;
          }
          84% {
            transform: translate(0px, -3px) scaleX(1);
            opacity: 1;
          }
          100% {
            transform: translate(0px, 0px) scaleX(1);
            opacity: 1;
          }
        }

        @keyframes pulseRipple {
          0%, 42% {
            transform: scale(0.35);
            opacity: 0;
          }
          52% {
            opacity: 0.75;
          }
          100% {
            transform: scale(1.75);
            opacity: 0;
          }
        }

        @keyframes coreSyncGlow {
          0%, 44% {
            opacity: 0.35;
            transform: scale(0.9);
          }
          55% {
            opacity: 1;
            transform: scale(1.25);
          }
          100% {
            opacity: 0.85;
            transform: scale(1);
          }
        }

        .anim-human-arm {
          transform-origin: 40px 170px;
          animation: humanApproachAndShake 2.1s cubic-bezier(0.22, 1, 0.36, 1) forwards;
        }

        .anim-robot-arm {
          transform-origin: 520px 170px;
          animation: robotApproachAndShake 2.1s cubic-bezier(0.22, 1, 0.36, 1) forwards;
        }

        .anim-robot-fingers {
          transform-origin: 280px 175px;
          animation: fingerGripClasp 2.1s cubic-bezier(0.22, 1, 0.36, 1) forwards;
        }

        .anim-ring-1 {
          transform-origin: 0px 0px;
          animation: pulseRipple 1.8s cubic-bezier(0.16, 1, 0.3, 1) forwards;
        }

        .anim-ring-2 {
          transform-origin: 0px 0px;
          animation: pulseRipple 1.8s cubic-bezier(0.16, 1, 0.3, 1) 0.18s forwards;
        }

        .anim-core-glow {
          transform-origin: 354px 170px;
          animation: coreSyncGlow 2.1s ease-out forwards;
        }

        @media (prefers-reduced-motion: reduce) {
          .anim-human-arm,
          .anim-robot-arm,
          .anim-robot-fingers,
          .anim-ring-1,
          .anim-ring-2,
          .anim-core-glow {
            animation: none;
          }
        }
      `}</style>

      {/* Subtle Architectural Blueprint Grid */}
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-0 opacity-20"
        style={{
          backgroundImage:
            "radial-gradient(rgba(148, 163, 184, 0.35) 1px, transparent 1px)",
          backgroundSize: "20px 20px",
        }}
      />

      {/* Ambient Depth Halos */}
      <div
        aria-hidden="true"
        className="pointer-events-none absolute left-1/2 top-1/2 -translate-x-1/2 -translate-y-1/2 h-56 w-56 rounded-full bg-[#2563EB]/25 blur-3xl"
      />
      <div
        aria-hidden="true"
        className="pointer-events-none absolute left-[38%] top-[52%] -translate-x-1/2 -translate-y-1/2 h-40 w-40 rounded-full bg-[#10B981]/20 blur-3xl"
      />

      {/* Top Status Bar */}
      <div className="relative z-10 flex items-center justify-between gap-3">
        <div className="inline-flex items-center gap-2 rounded-full bg-[#1E293B]/80 backdrop-blur-md border border-white/10 px-3 py-1 text-xs font-medium text-slate-200">
          <span className="h-2 w-2 rounded-full bg-[#10B981] animate-pulse" />
          <span>Human Care × Clinical AI</span>
        </div>

        <button
          type="button"
          onClick={() => setReplayKey((k) => k + 1)}
          className="inline-flex items-center gap-1.5 rounded-full bg-white/10 hover:bg-white/15 border border-white/15 px-3 py-1 text-[11px] font-medium text-slate-200 transition-colors cursor-pointer"
          aria-label="Replay handshake animation"
        >
          <RotateCcw className="h-3 w-3" />
          <span>Replay</span>
        </button>
      </div>

      {/* Handshake Motion Stage */}
      <div className="relative z-10 my-3">
        <svg
          key={replayKey}
          viewBox="0 0 560 285"
          className="w-full h-auto select-none"
          role="img"
          aria-label="Animated handshake between a human hand and a robotic AI hand"
        >
          <defs>
            <linearGradient id="humanSkin" x1="0%" y1="0%" x2="100%" y2="100%">
              <stop offset="0%" stopColor="#FFF7ED" />
              <stop offset="55%" stopColor="#FDE6D4" />
              <stop offset="100%" stopColor="#E9C2A6" />
            </linearGradient>
            <linearGradient id="humanSleeve" x1="0%" y1="0%" x2="100%" y2="0%">
              <stop offset="0%" stopColor="#1E293B" />
              <stop offset="100%" stopColor="#334155" />
            </linearGradient>
            <linearGradient id="robotMetal" x1="0%" y1="0%" x2="100%" y2="100%">
              <stop offset="0%" stopColor="#E2E8F0" />
              <stop offset="50%" stopColor="#94A3B8" />
              <stop offset="100%" stopColor="#475569" />
            </linearGradient>
            <linearGradient id="robotArmor" x1="0%" y1="0%" x2="100%" y2="100%">
              <stop offset="0%" stopColor="#1E3A8A" />
              <stop offset="100%" stopColor="#0F172A" />
            </linearGradient>
          </defs>

          {/* Expanding Pulse Rings on Clasp */}
          <g transform="translate(280, 165)">
            <circle
              cx="0"
              cy="0"
              r="46"
              fill="none"
              stroke="#38BDF8"
              strokeWidth="1.75"
              className="anim-ring-1"
            />
            <circle
              cx="0"
              cy="0"
              r="62"
              fill="none"
              stroke="#10B981"
              strokeWidth="1.5"
              className="anim-ring-2"
            />
          </g>

          {/* LAYER 1 (Back): Robotic Palm & Thumb */}
          <g className="anim-robot-arm">
            {/* Robotic Forearm Housing */}
            <path
              d="M 580 128 L 456 138 L 460 204 L 580 214 Z"
              fill="url(#robotArmor)"
              stroke="#3B82F6"
              strokeWidth="1.5"
            />
            {/* Forearm Circuit Lines */}
            <path
              d="M 556 156 L 494 156 L 480 166 M 556 184 L 498 184 L 484 176"
              fill="none"
              stroke="#60A5FA"
              strokeWidth="1.6"
              strokeLinecap="round"
              opacity="0.85"
            />
            <circle cx="480" cy="166" r="2.8" fill="#38BDF8" />
            <circle cx="484" cy="176" r="2.8" fill="#34D399" />

            {/* Robotic Wrist Servo Ring */}
            <rect
              x="442"
              y="137"
              width="20"
              height="68"
              rx="8"
              fill="#1E293B"
              stroke="#60A5FA"
              strokeWidth="1.8"
            />
            <line
              x1="452"
              y1="145"
              x2="452"
              y2="197"
              stroke="#38BDF8"
              strokeWidth="2"
              strokeDasharray="4 4"
            />

            {/* Robotic Thumb Behind/Top of Clasp */}
            <path
              d="M 332 132
                 C 312 120, 290 116, 272 126
                 C 262 132, 265 144, 278 144
                 C 295 144, 312 146, 326 150 Z"
              fill="url(#robotMetal)"
              stroke="#38BDF8"
              strokeWidth="1.4"
            />

            {/* Robotic Palm Chassis */}
            <path
              d="M 442 145
                 C 410 144, 384 134, 356 130
                 C 332 126, 308 134, 290 146
                 L 276 156
                 C 265 164, 268 184, 282 192
                 L 318 212
                 C 344 222, 376 218, 404 204
                 C 420 198, 432 198, 442 198 Z"
              fill="url(#robotMetal)"
              stroke="#64748B"
              strokeWidth="1.6"
              strokeLinejoin="round"
            />

            {/* Glowing AI Neural Core on Robotic Palm */}
            <g className="anim-core-glow">
              <circle
                cx="354"
                cy="170"
                r="14"
                fill="#0F172A"
                stroke="#38BDF8"
                strokeWidth="2"
              />
              <circle cx="354" cy="170" r="6" fill="#2563EB" />
              <circle cx="354" cy="170" r="2.5" fill="#7DD3FC" />
            </g>
          </g>

          {/* LAYER 2 (Middle): Human Arm & Hand */}
          <g className="anim-human-arm">
            {/* Sleeve & Biometric Emerald Wristband */}
            <path
              d="M -20 128 L 96 138 L 92 204 L -20 214 Z"
              fill="url(#humanSleeve)"
              stroke="#475569"
              strokeWidth="1.5"
            />
            <rect
              x="88"
              y="136"
              width="14"
              height="70"
              rx="6"
              fill="#0F172A"
              stroke="#10B981"
              strokeWidth="2"
            />
            <circle cx="95" cy="171" r="3" fill="#34D399" />

            {/* Human Forearm & Palm Base */}
            <path
              d="M 102 142
                 C 138 142, 168 136, 198 132
                 C 220 128, 240 120, 260 125
                 C 272 128, 274 139, 262 145
                 L 242 152
                 L 288 158
                 C 302 160, 304 176, 288 180
                 L 296 184
                 C 308 187, 305 202, 290 202
                 L 282 204
                 C 292 208, 287 221, 273 219
                 L 258 217
                 C 242 224, 214 218, 186 206
                 C 156 196, 128 198, 102 198 Z"
              fill="url(#humanSkin)"
              stroke="#D6A98D"
              strokeWidth="1.5"
              strokeLinejoin="round"
            />

            {/* Subtle Finger Shading Lines */}
            <path
              d="M 244 166 L 286 172 M 242 184 L 288 190 M 240 201 L 278 206"
              stroke="#D6A98D"
              strokeWidth="1.3"
              strokeLinecap="round"
              opacity="0.7"
            />
          </g>

          {/* LAYER 3 (Foreground): Articulated Robotic Fingers Wrapping Over Human Hand */}
          <g className="anim-robot-fingers">
            {[
              { y: 150, w: 34 },
              { y: 164, w: 38 },
              { y: 178, w: 35 },
              { y: 192, w: 29 },
            ].map((finger, idx) => (
              <g key={idx}>
                <rect
                  x={270 - (finger.w - 34)}
                  y={finger.y}
                  width={finger.w}
                  height="11"
                  rx="5.5"
                  fill="url(#robotMetal)"
                  stroke="#475569"
                  strokeWidth="1.3"
                />
                {/* Glowing Cyan Knuckle Accent */}
                <rect
                  x={275 - (finger.w - 34)}
                  y={finger.y + 3.5}
                  width="8"
                  height="4"
                  rx="2"
                  fill="#38BDF8"
                />
              </g>
            ))}
          </g>
        </svg>
      </div>

      {/* Bottom Frosted Feature Telemetry Pills */}
      <div className="relative z-10 grid grid-cols-1 sm:grid-cols-3 gap-2.5 pt-2">
        <div className="rounded-xl bg-[#1E293B]/75 backdrop-blur-md border border-white/10 px-3 py-2.5 flex items-center gap-2.5">
          <div className="flex h-7.5 w-7.5 shrink-0 items-center justify-center rounded-full bg-[#2563EB]/25 text-[#93C5FD]">
            <Sparkles className="h-3.5 w-3.5" />
          </div>
          <div className="min-w-0">
            <p className="text-xs font-semibold text-white truncate">
              AI Report OCR
            </p>
            <p className="text-[10px] text-slate-400 truncate">
              Plain explanations
            </p>
          </div>
        </div>

        <div className="rounded-xl bg-[#1E293B]/75 backdrop-blur-md border border-white/10 px-3 py-2.5 flex items-center gap-2.5">
          <div className="flex h-7.5 w-7.5 shrink-0 items-center justify-center rounded-full bg-[#10B981]/20 text-[#34D399]">
            <Activity className="h-3.5 w-3.5" />
          </div>
          <div className="min-w-0">
            <p className="text-xs font-semibold text-white truncate">
              Live Sync
            </p>
            <p className="text-[10px] text-slate-400 truncate">
              4 languages ready
            </p>
          </div>
        </div>

        <div className="rounded-xl bg-[#1E293B]/75 backdrop-blur-md border border-white/10 px-3 py-2.5 flex items-center gap-2.5">
          <div className="flex h-7.5 w-7.5 shrink-0 items-center justify-center rounded-full bg-indigo-500/20 text-indigo-300">
            <ShieldCheck className="h-3.5 w-3.5" />
          </div>
          <div className="min-w-0">
            <p className="text-xs font-semibold text-white truncate">
              Safety Triage
            </p>
            <p className="text-[10px] text-slate-400 truncate">
              Escalation alerts
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}
