"use client";

import React, { useState } from "react";
import { CheckCircle2, ChevronDown, ChevronUp, ShieldCheck, XCircle } from "lucide-react";
import {
  ApprovalItem,
  MOCK_AGENTS,
  MOCK_APPROVALS,
  MOCK_AUDIT_RECORDS,
  MOCK_SECURITY_EVENTS,
  PersonaMode,
  verifyAuditIntegrity,
} from "@/mock/data";

export default function TechnicalDrawer({ persona }: { persona: PersonaMode }) {
  const [open, setOpen] = useState(true);
  const [tab, setTab] = useState<"approvals" | "security" | "agents" | "audit">("approvals");
  const [approvals, setApprovals] = useState<ApprovalItem[]>(MOCK_APPROVALS);
  const [auditStatus, setAuditStatus] = useState<string | null>(null);
  const [agentPage, setAgentPage] = useState(0);

  const handleDecision = (id: string, status: "approved" | "rejected") => {
    setApprovals((prev) => prev.map((a) => (a.id === id ? { ...a, status } : a)));
  };

  const handleVerifyAudit = async () => {
    const res = await verifyAuditIntegrity();
    setAuditStatus(res.valid ? `VERIFIED: ${res.details}` : `TAMPER DETECTED: ${res.details}`);
  };

  const pageSize = 15;
  const visibleAgents = MOCK_AGENTS.slice(agentPage * pageSize, (agentPage + 1) * pageSize);

  return (
    <section aria-label="Technical Details and Operations" className="rounded-3xl border border-border bg-surface p-6 shadow-xl">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <span className="text-xs font-bold uppercase tracking-wider text-muted">
            Persona View: {persona}
          </span>
          <h3 className="text-xl font-bold">Governance & Operations Center</h3>
        </div>
        <button
          onClick={() => setOpen((v) => !v)}
          aria-expanded={open}
          className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-card border border-border hover:bg-border/30 text-sm font-semibold transition"
        >
          {open ? "Hide technical details" : "Show technical details"}
          {open ? <ChevronUp className="w-4 h-4" /> : <ChevronDown className="w-4 h-4" />}
        </button>
      </div>

      {open && (
        <div className="mt-6">
          <div className="flex flex-wrap gap-2 border-b border-border pb-3 mb-5" role="tablist">
            {(
              [
                ["approvals", "Approval Center"],
                ["security", "Security Events"],
                ["agents", "Agent Registry (500)"],
                ["audit", "Audit Explorer"],
              ] as const
            ).map(([key, label]) => (
              <button
                key={key}
                role="tab"
                aria-selected={tab === key}
                onClick={() => setTab(key)}
                className={`px-4 py-2 rounded-xl text-xs font-bold transition ${
                  tab === key ? "bg-accent text-white" : "bg-card text-muted hover:text-text"
                }`}
              >
                {label}
              </button>
            ))}
          </div>

          {tab === "approvals" && (
            <div className="grid gap-4 md:grid-cols-2">
              {approvals.map((item) => (
                <div key={item.id} className="rounded-2xl border border-border bg-card p-5 flex flex-col justify-between gap-4">
                  <div>
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-bold">{item.agentName}</span>
                      <span className="text-xs font-mono px-2 py-0.5 rounded bg-warning/20 text-warning">
                        {item.policyId}
                      </span>
                    </div>
                    <p className="text-sm mt-2">{item.plainEnglish}</p>
                    {persona === "Engineer" && (
                      <p className="text-xs font-mono text-muted mt-2">{item.technicalReason}</p>
                    )}
                  </div>
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-bold uppercase text-muted">Status: {item.status}</span>
                    {item.status === "pending" && (
                      <div className="flex gap-2">
                        <button
                          onClick={() => handleDecision(item.id, "approved")}
                          className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-success text-white text-xs font-bold"
                        >
                          <CheckCircle2 className="w-3.5 h-3.5" /> Approve
                        </button>
                        <button
                          onClick={() => handleDecision(item.id, "rejected")}
                          className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-danger text-white text-xs font-bold"
                        >
                          <XCircle className="w-3.5 h-3.5" /> Reject
                        </button>
                      </div>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}

          {tab === "security" && (
            <div className="space-y-3">
              {MOCK_SECURITY_EVENTS.map((ev) => (
                <div key={ev.id} className="rounded-2xl border border-border bg-card p-4">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-bold text-sm">{ev.title}</span>
                    <span className="text-xs font-bold uppercase px-2.5 py-0.5 rounded-full bg-danger/20 text-danger">
                      {ev.severity} • {ev.policyId}
                    </span>
                  </div>
                  <p className="text-sm text-muted mt-1">{ev.plainEnglish}</p>
                  {persona === "Engineer" && (
                    <p className="text-xs font-mono text-accent-2 mt-2">{ev.technicalReason}</p>
                  )}
                </div>
              ))}
            </div>
          )}

          {tab === "agents" && (
            <div>
              <div className="overflow-x-auto rounded-2xl border border-border">
                <table className="w-full text-left text-xs">
                  <thead className="bg-card text-muted uppercase">
                    <tr>
                      <th className="p-3">Agent</th>
                      <th className="p-3">Framework</th>
                      <th className="p-3">Department</th>
                      <th className="p-3">Status</th>
                      <th className="p-3">Risk</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border">
                    {visibleAgents.map((a) => (
                      <tr key={a.id} className="hover:bg-card/60">
                        <td className="p-3 font-semibold">{a.name}</td>
                        <td className="p-3">{a.framework}</td>
                        <td className="p-3">{a.department}</td>
                        <td className="p-3">{a.status}</td>
                        <td className="p-3 font-mono">{a.riskScore}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <div className="mt-3 flex items-center justify-between text-xs text-muted">
                <span>
                  Showing {agentPage * pageSize + 1}–{Math.min((agentPage + 1) * pageSize, MOCK_AGENTS.length)} of{" "}
                  {MOCK_AGENTS.length} agents
                </span>
                <div className="flex gap-2">
                  <button
                    onClick={() => setAgentPage((p) => Math.max(0, p - 1))}
                    disabled={agentPage === 0}
                    className="px-3 py-1 rounded border border-border disabled:opacity-40"
                  >
                    Prev
                  </button>
                  <button
                    onClick={() => setAgentPage((p) => p + 1)}
                    disabled={(agentPage + 1) * pageSize >= MOCK_AGENTS.length}
                    className="px-3 py-1 rounded border border-border disabled:opacity-40"
                  >
                    Next
                  </button>
                </div>
              </div>
            </div>
          )}

          {tab === "audit" && (
            <div className="space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <p className="text-xs text-muted">
                  Append-only SHA-256 hash-chained audit trail (`hash = SHA256(prev_hash + canonical_json(event))`).
                </p>
                <button
                  onClick={handleVerifyAudit}
                  className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-success hover:bg-emerald-600 text-white text-xs font-bold transition"
                >
                  <ShieldCheck className="w-4 h-4" /> Verify Integrity
                </button>
              </div>
              {auditStatus && (
                <div role="status" className="rounded-xl bg-success/15 border border-success p-3 text-xs font-semibold text-success">
                  {auditStatus}
                </div>
              )}
              <div className="space-y-2">
                {MOCK_AUDIT_RECORDS.map((r) => (
                  <div key={r.id} className="rounded-xl border border-border bg-card p-3 text-xs font-mono">
                    <div className="flex justify-between">
                      <span className="font-bold text-text">
                        #{r.seq} {r.action} ({r.actor})
                      </span>
                      <span className="text-muted">{r.timestamp}</span>
                    </div>
                    <div className="text-muted truncate mt-1">hash: {r.hash}</div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}
    </section>
  );
}
