"use client";

import React, { useState } from "react";
import dynamic from "next/dynamic";
import { Moon, ShieldCheck, Sun } from "lucide-react";
import AgentWrapped from "@/components/AgentWrapped";
import AskAnythingBar from "@/components/AskAnythingBar";
import AttackReplay from "@/components/AttackReplay";
import TechnicalDrawer from "@/components/TechnicalDrawer";
import { PersonaMode } from "@/mock/data";

const AgentUniverse = dynamic(() => import("@/components/AgentUniverse"), {
  ssr: false,
  loading: () => (
    <div className="h-[380px] rounded-3xl border border-border bg-surface animate-pulse flex items-center justify-center text-sm text-muted">
      Loading Agent Universe...
    </div>
  ),
});

export default function HomePage() {
  const [persona, setPersona] = useState<PersonaMode>("Executive");
  const [theme, setTheme] = useState<"dark" | "light">("dark");

  const toggleTheme = () => {
    const next = theme === "dark" ? "light" : "dark";
    setTheme(next);
    document.documentElement.classList.remove("dark", "light");
    document.documentElement.classList.add(next);
  };

  return (
    <div className="min-h-screen bg-bg text-text">
      {/* Top Navigation */}
      <header className="sticky top-0 z-40 border-b border-border bg-bg/85 backdrop-blur-md">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 h-16 flex items-center justify-between gap-4">
          <div className="flex items-center gap-2.5">
            <div className="w-9 h-9 rounded-xl bg-gradient-to-br from-indigo-500 to-cyan-400 flex items-center justify-center text-white shadow">
              <ShieldCheck className="w-5 h-5" aria-hidden="true" />
            </div>
            <div>
              <span className="font-extrabold tracking-tight text-lg">AgentOps</span>
              <span className="hidden sm:inline-block ml-2 text-xs px-2 py-0.5 rounded-full bg-accent/15 text-accent font-semibold">
                Wrapped & Governance
              </span>
            </div>
          </div>

          <div className="flex items-center gap-3">
            {/* Persona Toggle */}
            <div className="flex items-center rounded-xl bg-surface border border-border p-1" role="group" aria-label="Persona mode">
              {(["Executive", "Operator", "Engineer"] as PersonaMode[]).map((mode) => (
                <button
                  key={mode}
                  onClick={() => setPersona(mode)}
                  aria-pressed={persona === mode}
                  className={`px-3 py-1 rounded-lg text-xs font-bold transition ${
                    persona === mode ? "bg-accent text-white" : "text-muted hover:text-text"
                  }`}
                >
                  {mode}
                </button>
              ))}
            </div>

            <button
              onClick={toggleTheme}
              aria-label={`Switch to ${theme === "dark" ? "light" : "dark"} theme`}
              className="p-2 rounded-xl border border-border bg-surface hover:bg-card transition"
            >
              {theme === "dark" ? <Sun className="w-4 h-4" /> : <Moon className="w-4 h-4" />}
            </button>
          </div>
        </div>
      </header>

      <main className="max-w-7xl mx-auto px-4 sm:px-6 py-8 space-y-8">
        {/* Live KPI Strip */}
        <section aria-label="Fleet Health Overview" className="grid grid-cols-2 lg:grid-cols-4 gap-4">
          {[
            { label: "Active Agents", value: "500", sub: "50 enterprise tenants" },
            { label: "Avg Policy Latency", value: "1.4 ms", sub: "100% deterministic" },
            { label: "Tokens Processed", value: "142.8M", sub: "0.8% error rate" },
            { label: "Threats Stopped", value: "342", sub: "Rs 48.5L protected" },
          ].map((kpi) => (
            <div key={kpi.label} className="rounded-2xl border border-border bg-surface p-4 shadow-sm">
              <div className="text-xs font-semibold text-muted">{kpi.label}</div>
              <div className="text-2xl font-extrabold mt-1">{kpi.value}</div>
              <div className="text-xs text-accent-2 mt-0.5">{kpi.sub}</div>
            </div>
          ))}
        </section>

        {/* 1. AgentOps Wrapped Story Slides */}
        <AgentWrapped />

        {/* 2. Attack Replay Movie (Hero Scenario) */}
        <AttackReplay />

        {/* 3. Ask Anything Hybrid RAG Investigator */}
        <AskAnythingBar />

        {/* 4. 3D Agent Universe (Client-Only Dynamic + 2D Fallback) */}
        <AgentUniverse />

        {/* 5. Technical Drill-Down (Approvals, Security, Registry, Audit) */}
        <TechnicalDrawer persona={persona} />
      </main>
    </div>
  );
}
