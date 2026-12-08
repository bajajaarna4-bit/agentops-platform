"use client";

import React, { useEffect, useRef, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import gsap from "gsap";
import { ChevronLeft, ChevronRight, ShieldCheck, Sparkles, TrendingDown, Zap, Clock, Award } from "lucide-react";
import { MOCK_WRAPPED_STATS } from "@/mock/data";

interface Slide {
  id: string;
  eyebrow: string;
  headline: string;
  value: number;
  prefix?: string;
  suffix?: string;
  caption: string;
  gradient: string;
  icon: React.ReactNode;
}

const SLIDES: Slide[] = [
  {
    id: "tasks",
    eyebrow: "WEEK IN REVIEW",
    headline: "Your AI team worked around the clock",
    value: MOCK_WRAPPED_STATS.tasksCompleted,
    suffix: " tasks",
    caption: "Completed across 500 autonomous agents in LangGraph, CrewAI, and custom workflows.",
    gradient: "from-indigo-600 via-violet-600 to-cyan-500",
    icon: <Zap className="w-7 h-7" aria-hidden="true" />,
  },
  {
    id: "top-agent",
    eyebrow: "MVP AGENT",
    headline: MOCK_WRAPPED_STATS.topAgentName,
    value: MOCK_WRAPPED_STATS.topAgentTasks,
    suffix: " resolutions",
    caption: "Zero policy violations and 99.8% reliability all week.",
    gradient: "from-emerald-600 via-teal-600 to-cyan-500",
    icon: <Award className="w-7 h-7" aria-hidden="true" />,
  },
  {
    id: "money-saved",
    eyebrow: "BUDGET PROTECTED",
    headline: "Unauthorized spending stopped",
    value: 48.5,
    prefix: "Rs ",
    suffix: " lakh",
    caption: "Including a single Rs 20 lakh purchase intercepted by Policy P-17.",
    gradient: "from-amber-500 via-orange-600 to-rose-600",
    icon: <ShieldCheck className="w-7 h-7" aria-hidden="true" />,
  },
  {
    id: "threats",
    eyebrow: "SHIELD ACTIVE",
    headline: "Threats stopped before damage",
    value: MOCK_WRAPPED_STATS.threatsBlocked,
    suffix: " blocked",
    caption: "Prompt injections, data exports, and overspend attempts halted deterministically.",
    gradient: "from-rose-600 via-pink-600 to-purple-600",
    icon: <Sparkles className="w-7 h-7" aria-hidden="true" />,
  },
  {
    id: "busiest",
    eyebrow: "PEAK TRAFFIC",
    headline: MOCK_WRAPPED_STATS.busiestHour,
    value: 1840,
    suffix: " actions/min",
    caption: "Zero dropped events thanks to Valkey stream backpressure.",
    gradient: "from-sky-600 via-blue-600 to-indigo-700",
    icon: <Clock className="w-7 h-7" aria-hidden="true" />,
  },
  {
    id: "risk",
    eyebrow: "SAFETY TREND",
    headline: "Overall fleet risk dropped",
    value: 34,
    prefix: "-",
    suffix: "% risk",
    caption: "Fewer risky tool calls compared to last week after tightening Policy P-24.",
    gradient: "from-teal-500 via-emerald-600 to-green-700",
    icon: <TrendingDown className="w-7 h-7" aria-hidden="true" />,
  },
];

export default function AgentWrapped() {
  const [index, setIndex] = useState(0);
  const counterRef = useRef<HTMLSpanElement | null>(null);
  const slide = SLIDES[index];

  useEffect(() => {
    const el = counterRef.current;
    if (!el) return;
    const prefersReduced =
      typeof window !== "undefined" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (prefersReduced) {
      el.textContent = slide.value.toLocaleString("en-IN");
      return;
    }
    const obj = { val: 0 };
    const tween = gsap.to(obj, {
      val: slide.value,
      duration: 0.9,
      ease: "power2.out",
      onUpdate: () => {
        if (counterRef.current) {
          const formatted = Number.isInteger(slide.value)
            ? Math.round(obj.val).toLocaleString("en-IN")
            : obj.val.toFixed(1);
          counterRef.current.textContent = formatted;
        }
      },
    });
    return () => {
      tween.kill();
    };
  }, [index, slide.value]);

  const next = () => setIndex((i) => (i + 1) % SLIDES.length);
  const prev = () => setIndex((i) => (i - 1 + SLIDES.length) % SLIDES.length);

  return (
    <section
      aria-label="AgentOps Wrapped Story"
      className="relative overflow-hidden rounded-3xl border border-border bg-surface shadow-2xl"
      onKeyDown={(e) => {
        if (e.key === "ArrowRight") next();
        if (e.key === "ArrowLeft") prev();
      }}
    >
      {/* Progress bars */}
      <div className="absolute top-4 left-6 right-6 z-20 flex gap-2" role="tablist" aria-label="Story slides">
        {SLIDES.map((s, i) => (
          <button
            key={s.id}
            role="tab"
            aria-selected={i === index}
            aria-label={`Slide ${i + 1}: ${s.eyebrow}`}
            onClick={() => setIndex(i)}
            className="h-1.5 flex-1 rounded-full bg-white/25 overflow-hidden focus-visible:ring-2 focus-visible:ring-white"
          >
            <span
              className={`block h-full transition-all duration-300 ${
                i <= index ? "w-full bg-white" : "w-0 bg-white"
              }`}
            />
          </button>
        ))}
      </div>

      <AnimatePresence mode="wait">
        <motion.div
          key={slide.id}
          initial={{ opacity: 0, x: 32 }}
          animate={{ opacity: 1, x: 0 }}
          exit={{ opacity: 0, x: -32 }}
          transition={{ duration: 0.3 }}
          drag="x"
          dragConstraints={{ left: 0, right: 0 }}
          onDragEnd={(_, info) => {
            if (info.offset.x < -50) next();
            if (info.offset.x > 50) prev();
          }}
          className={`min-h-[340px] p-8 pt-14 md:p-12 md:pt-16 bg-gradient-to-br ${slide.gradient} text-white flex flex-col justify-between cursor-grab active:cursor-grabbing`}
        >
          <div className="flex items-center gap-3 text-white/90 text-xs font-bold tracking-widest uppercase">
            <span className="p-2 rounded-xl bg-white/15 backdrop-blur-sm">{slide.icon}</span>
            <span>{slide.eyebrow}</span>
          </div>

          <div className="my-6">
            <h2 className="text-xl md:text-2xl font-semibold text-white/90">{slide.headline}</h2>
            <div className="mt-2 text-4xl md:text-6xl font-extrabold tracking-tight">
              {slide.prefix || ""}
              <span ref={counterRef}>{slide.value.toLocaleString("en-IN")}</span>
              {slide.suffix || ""}
            </div>
          </div>

          <div className="flex items-center justify-between gap-4">
            <p className="text-sm md:text-base text-white/90 max-w-xl">{slide.caption}</p>
            <div className="flex items-center gap-2 shrink-0">
              <button
                onClick={prev}
                aria-label="Previous story slide"
                className="p-2.5 rounded-full bg-black/25 hover:bg-black/40 text-white transition"
              >
                <ChevronLeft className="w-5 h-5" />
              </button>
              <button
                onClick={next}
                aria-label="Next story slide"
                className="p-2.5 rounded-full bg-black/25 hover:bg-black/40 text-white transition"
              >
                <ChevronRight className="w-5 h-5" />
              </button>
            </div>
          </div>
        </motion.div>
      </AnimatePresence>
    </section>
  );
}
