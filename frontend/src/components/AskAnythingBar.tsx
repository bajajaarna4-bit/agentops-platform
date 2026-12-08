"use client";

import React, { useState } from "react";
import { Search, ShieldCheck, Sparkles } from "lucide-react";
import { runInvestigation } from "@/mock/data";

export default function AskAnythingBar() {
  const [query, setQuery] = useState(
    "Why did Agent-204 repeatedly attempt unauthorized database access last week, and have we seen this before?"
  );
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<{
    answer: string;
    cited_evidence: Array<{ title: string; content: string; score: number }>;
    remediation_suggestions: string[];
    write_gate_status: string;
  } | null>(null);

  const handleAsk = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!query.trim()) return;
    setLoading(true);
    const res = await runInvestigation(query);
    setResult(res);
    setLoading(false);
  };

  return (
    <section aria-label="Ask Anything Investigation" className="rounded-3xl border border-border bg-surface p-6 shadow-xl">
      <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-accent-2 mb-2">
        <Sparkles className="w-4 h-4" aria-hidden="true" />
        Hybrid RAG + Graph Memory Investigator
      </div>
      <form onSubmit={handleAsk} className="flex flex-col sm:flex-row gap-3">
        <label htmlFor="ask-anything-input" className="sr-only">
          Ask a question about agent activity
        </label>
        <div className="relative flex-1">
          <Search className="w-4 h-4 text-muted absolute left-3.5 top-3.5" aria-hidden="true" />
          <input
            id="ask-anything-input"
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Ask anything about incidents, agents, or policies..."
            className="w-full pl-10 pr-4 py-2.5 rounded-xl bg-card border border-border text-sm text-text focus:outline-none focus:ring-2 focus:ring-accent"
          />
        </div>
        <button
          type="submit"
          disabled={loading}
          className="px-5 py-2.5 rounded-xl bg-accent hover:bg-indigo-500 text-white text-sm font-semibold transition disabled:opacity-60"
        >
          {loading ? "Investigating..." : "Investigate"}
        </button>
      </form>

      {result && (
        <div className="mt-5 space-y-4 rounded-2xl bg-card border border-border p-5">
          <p className="text-sm md:text-base font-medium leading-relaxed">{result.answer}</p>

          <div>
            <h4 className="text-xs font-bold uppercase tracking-wider text-muted mb-2">Cited Evidence</h4>
            <div className="grid gap-2 md:grid-cols-2">
              {result.cited_evidence.map((ev, idx) => (
                <div key={idx} className="rounded-xl bg-surface border border-border p-3 text-xs">
                  <div className="font-semibold text-accent-2">{ev.title}</div>
                  <p className="text-muted mt-1">{ev.content}</p>
                </div>
              ))}
            </div>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-border text-xs text-muted">
            <span className="inline-flex items-center gap-1.5 text-success font-semibold">
              <ShieldCheck className="w-4 h-4" aria-hidden="true" />
              Write Gate: {result.write_gate_status.replaceAll("_", " ")} (requires human approval before saving to Semantic Memory)
            </span>
          </div>
        </div>
      )}
    </section>
  );
}
