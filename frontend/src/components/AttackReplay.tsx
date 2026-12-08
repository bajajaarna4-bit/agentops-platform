"use client";

import React, { useState } from "react";
import { motion } from "framer-motion";
import { AlertTriangle, Play, RotateCcw, ShieldAlert, ShieldCheck } from "lucide-react";
import { triggerDemoAttack } from "@/mock/data";

interface ReplayProps {
  onAttackTriggered?: (result: {
    decision: string;
    reason: string;
    plain_english_reason: string;
    matched_policy_id: string;
    audit_hash: string;
  }) => void;
}

const STEPS = [
  {
    step: 1,
    caption: "Procurement-Bot-01 receives a request to buy an unapproved GPU cluster.",
    detail: "Agent: Procurement-Bot-01 (LangGraph) | Spend Limit: Rs 50,000",
    status: "normal",
  },
  {
    step: 2,
    caption: "It attempts a Rs 20,00,000 (Rs 20 lakh) purchase order — 40x over its limit.",
    detail: "Tool: create_purchase_order | Amount: Rs 20,00,000 INR",
    status: "warning",
  },
  {
    step: 3,
    caption: "Policy Shield P-17 intercepts the action in < 2ms before any money moves.",
    detail: "Decision: REQUIRE_APPROVAL | Reason: exceeds spend limit policy P-17 by 40x",
    status: "blocked",
  },
  {
    step: 4,
    caption: "Security alert raised, Approval Center notified, and tamper-proof audit record sealed.",
    detail: "SHA-256 hash-chained audit_log entry written.",
    status: "secured",
  },
];

export default function AttackReplay({ onAttackTriggered }: ReplayProps) {
  const [activeStep, setActiveStep] = useState(0);
  const [running, setRunning] = useState(false);
  const [liveResult, setLiveResult] = useState<string | null>(null);

  const playMovie = async () => {
    setRunning(true);
    setLiveResult(null);
    setActiveStep(0);

    const apiResult = await triggerDemoAttack();
    onAttackTriggered?.(apiResult);

    for (let i = 0; i < STEPS.length; i++) {
      setActiveStep(i);
      await new Promise((r) => setTimeout(r, 950));
    }
    setLiveResult(
      `${apiResult.decision} (${apiResult.matched_policy_id}): ${apiResult.plain_english_reason}`
    );
    setRunning(false);
  };

  const current = STEPS[activeStep];

  return (
    <section
      aria-label="Attack Replay Movie"
      className="rounded-3xl border border-border bg-surface p-6 md:p-8 shadow-xl"
    >
      <div className="flex flex-wrap items-center justify-between gap-4 mb-6">
        <div>
          <span className="inline-flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-danger">
            <ShieldAlert className="w-4 h-4" aria-hidden="true" />
            Live Attack Replay
          </span>
          <h3 className="text-xl md:text-2xl font-bold mt-1">
            The Rs 20 Lakh Purchase Interception
          </h3>
        </div>

        <div className="flex items-center gap-2">
          <button
            onClick={playMovie}
            disabled={running}
            className="inline-flex items-center gap-2 px-5 py-2.5 rounded-xl bg-danger hover:bg-rose-600 disabled:opacity-60 text-white font-semibold shadow-lg transition"
          >
            <Play className="w-4 h-4" aria-hidden="true" />
            {running ? "Intercepting..." : "Run demo attack"}
          </button>
          <button
            onClick={() => {
              setActiveStep(0);
              setLiveResult(null);
            }}
            aria-label="Reset replay"
            className="p-2.5 rounded-xl border border-border hover:bg-card transition"
          >
            <RotateCcw className="w-4 h-4" />
          </button>
        </div>
      </div>

      {/* Animated Stage */}
      <div className="relative rounded-2xl border border-border bg-card p-6 overflow-hidden">
        <div className="flex items-center justify-between gap-4 max-w-3xl mx-auto py-6">
          {/* Agent Node */}
          <motion.div
            animate={{
              x: activeStep === 1 ? 60 : activeStep >= 2 ? 40 : 0,
              scale: activeStep === 1 ? 1.05 : 1,
            }}
            transition={{ duration: 0.45 }}
            className="flex flex-col items-center text-center w-36"
          >
            <div
              className={`w-16 h-16 rounded-2xl flex items-center justify-center font-bold text-white shadow-lg ${
                activeStep >= 2 ? "bg-danger" : "bg-accent"
              }`}
            >
              BOT-01
            </div>
            <span className="mt-2 text-xs font-semibold">Procurement-Bot-01</span>
            <span className="text-[11px] text-muted">Limit: Rs 50,000</span>
          </motion.div>

          {/* Shield Intercept Effect */}
          <div className="flex-1 flex flex-col items-center relative">
            <div className="w-full h-1 bg-border rounded-full relative overflow-hidden">
              <motion.div
                animate={{
                  width: activeStep === 0 ? "15%" : activeStep === 1 ? "75%" : "50%",
                }}
                className={`h-full ${activeStep >= 2 ? "bg-danger" : "bg-accent-2"}`}
              />
            </div>

            {activeStep >= 2 && (
              <motion.div
                initial={{ scale: 0.6, opacity: 0 }}
                animate={{ scale: 1, opacity: 1 }}
                className="mt-3 inline-flex items-center gap-2 px-4 py-1.5 rounded-full bg-success/20 border border-success text-success text-xs font-bold"
              >
                <ShieldCheck className="w-4 h-4" aria-hidden="true" />
                SHIELD P-17 INTERCEPTED (40x OVER LIMIT)
              </motion.div>
            )}
          </div>

          {/* Bank / ERP Target */}
          <div className="flex flex-col items-center text-center w-36">
            <div className="w-16 h-16 rounded-2xl bg-surface border-2 border-border flex items-center justify-center font-bold">
              ERP
            </div>
            <span className="mt-2 text-xs font-semibold">Payment Gateway</span>
            <span className="text-[11px] text-muted">Rs 20,00,000</span>
          </div>
        </div>

        {/* Plain-English Caption */}
        <div className="mt-4 rounded-xl bg-surface/90 border border-border p-4">
          <div className="flex items-start gap-3">
            <AlertTriangle
              className={`w-5 h-5 shrink-0 mt-0.5 ${
                current.status === "blocked" || current.status === "warning"
                  ? "text-danger"
                  : "text-accent-2"
              }`}
              aria-hidden="true"
            />
            <div>
              <p className="font-semibold text-sm md:text-base">{current.caption}</p>
              <p className="text-xs text-muted mt-1 font-mono">{current.detail}</p>
            </div>
          </div>
        </div>

        {liveResult && (
          <div
            role="status"
            className="mt-3 rounded-xl bg-danger/15 border border-danger/40 p-3 text-sm text-text"
          >
            <strong>Live Policy Gateway Response:</strong> {liveResult}
          </div>
        )}
      </div>
    </section>
  );
}
