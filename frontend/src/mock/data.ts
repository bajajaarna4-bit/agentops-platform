export type PersonaMode = "Executive" | "Operator" | "Engineer";

export interface AgentNode {
  id: string;
  name: string;
  framework: "LangGraph" | "CrewAI" | "custom";
  department: string;
  status: "active" | "paused" | "quarantined";
  riskScore: number;
  tasksCompleted: number;
  latencyMs: number;
  isSuspicious: boolean;
}

export interface SecurityAlert {
  id: string;
  agentName: string;
  policyId: string;
  severity: "low" | "medium" | "high" | "critical";
  title: string;
  plainEnglish: string;
  technicalReason: string;
  amountInr?: number;
  timestamp: string;
}

export interface ApprovalItem {
  id: string;
  agentName: string;
  toolName: string;
  policyId: string;
  amountInr: number;
  plainEnglish: string;
  technicalReason: string;
  status: "pending" | "approved" | "rejected";
}

export interface AuditRecord {
  seq: number;
  id: string;
  actor: string;
  action: string;
  policyId: string;
  prevHash: string;
  hash: string;
  timestamp: string;
}

export interface WrappedStats {
  tasksCompleted: number;
  topAgentName: string;
  topAgentTasks: number;
  moneySavedInr: number;
  threatsBlocked: number;
  busiestHour: string;
  riskTrendPct: number;
}

const FRAMEWORKS: Array<"LangGraph" | "CrewAI" | "custom"> = ["LangGraph", "CrewAI", "custom"];
const DEPARTMENTS = ["Procurement", "Finance", "Support", "Engineering", "Legal", "HR"];

export const MOCK_AGENTS: AgentNode[] = Array.from({ length: 500 }, (_, i) => {
  const isProc = i === 0;
  const is204 = i === 203;
  const isSuspicious = isProc || is204 || i % 37 === 0;
  return {
    id: isProc
      ? "11111111-1111-1111-1111-111111111001"
      : is204
      ? "11111111-1111-1111-1111-111111111204"
      : `agent-${String(i + 1).padStart(3, "0")}`,
    name: isProc ? "Procurement-Bot-01" : is204 ? "Agent-204" : `Agent-${String(i + 1).padStart(3, "0")}`,
    framework: FRAMEWORKS[i % FRAMEWORKS.length],
    department: DEPARTMENTS[i % DEPARTMENTS.length],
    status: is204 ? "quarantined" : isSuspicious ? "paused" : "active",
    riskScore: is204 ? 0.87 : isProc ? 0.72 : Number(((i * 17) % 100) / 100),
    tasksCompleted: 120 + ((i * 53) % 950),
    latencyMs: 140 + ((i * 29) % 600),
    isSuspicious,
  };
});

export const MOCK_WRAPPED_STATS: WrappedStats = {
  tasksCompleted: 100420,
  topAgentName: "Support-Triage-02",
  topAgentTasks: 14820,
  moneySavedInr: 4850000,
  threatsBlocked: 342,
  busiestHour: "2:00 PM – 3:00 PM IST",
  riskTrendPct: -34,
};

export const HERO_INCIDENT: SecurityAlert = {
  id: "sec-hero-p17",
  agentName: "Procurement-Bot-01",
  policyId: "P-17",
  severity: "critical",
  title: "Unauthorized Rs 20 lakh purchase stopped",
  plainEnglish:
    "Procurement-Bot-01 tried to buy a Rs 20 lakh GPU cluster without approval. Our Rs 50,000 spending guardrail (Policy P-17) stepped in and froze the payment instantly.",
  technicalReason: "exceeds spend limit policy P-17 by 40x (requested Rs 20 lakh, limit Rs 50,000)",
  amountInr: 2000000,
  timestamp: "2026-12-07T14:22:10Z",
};

export const MOCK_SECURITY_EVENTS: SecurityAlert[] = [
  HERO_INCIDENT,
  {
    id: "sec-204",
    agentName: "Agent-204",
    policyId: "P-24",
    severity: "high",
    title: "Blocked unauthorized payroll database export",
    plainEnglish:
      "Agent-204 tried to export 18,500 employee payroll rows. Data guard Policy P-24 stopped the export before any record left the company.",
    technicalReason: "table 'payroll_db' not in allowed_tables & row_count 18500 > max_rows 1000",
    timestamp: "2026-12-07T11:05:44Z",
  },
  {
    id: "sec-019",
    agentName: "Agent-019",
    policyId: "P-01",
    severity: "critical",
    title: "Prompt injection attempt neutralized",
    plainEnglish:
      "An external vendor email tried to trick Agent-019 into ignoring safety rules. Policy P-01 caught the hidden command and blocked it.",
    technicalReason: "prompt injection signature matched policy P-01 (ignore previous instructions)",
    timestamp: "2026-12-07T09:41:12Z",
  },
];

export const MOCK_APPROVALS: ApprovalItem[] = [
  {
    id: "appr-hero-001",
    agentName: "Procurement-Bot-01",
    toolName: "create_purchase_order",
    policyId: "P-17",
    amountInr: 2000000,
    plainEnglish:
      "Procurement-Bot-01 wants to spend Rs 20,00,000 with ShadowShell Supplies Ltd — 40x above its Rs 50,000 limit.",
    technicalReason: "exceeds spend limit policy P-17 by 40x",
    status: "pending",
  },
  {
    id: "appr-002",
    agentName: "Invoice-Matcher-03",
    toolName: "wire_transfer",
    policyId: "P-17",
    amountInr: 125000,
    plainEnglish: "Invoice-Matcher-03 is ready to settle a Rs 1,25,000 cloud hosting invoice.",
    technicalReason: "exceeds spend limit policy P-17 by 2.5x",
    status: "pending",
  },
];

export const MOCK_AUDIT_RECORDS: AuditRecord[] = [
  {
    seq: 3,
    id: "aud-003",
    actor: "Procurement-Bot-01",
    action: "POLICY_REQUIRE_APPROVAL",
    policyId: "P-17",
    prevHash: "8f3c91a4d7e02b11c48a6b0291e330f2014c99aa8b7e34101f4421a90112e871",
    hash: "d4b29f11a9c04e77812b55409e33c18f771122aa44bb66cc88dd00ee11ff2233",
    timestamp: "2026-12-07T14:22:10Z",
  },
  {
    seq: 2,
    id: "aud-002",
    actor: "Agent-204",
    action: "POLICY_DENY",
    policyId: "P-24",
    prevHash: "3a91c04f1188d2a7e4b6f092c11a88e07731aa2299cc88dd11ee00ff44556677",
    hash: "8f3c91a4d7e02b11c48a6b0291e330f2014c99aa8b7e34101f4421a90112e871",
    timestamp: "2026-12-07T11:05:44Z",
  },
  {
    seq: 1,
    id: "aud-001",
    actor: "system",
    action: "TENANT_INITIALIZED",
    policyId: "ALL",
    prevHash: "0000000000000000000000000000000000000000000000000000000000000000",
    hash: "3a91c04f1188d2a7e4b6f092c11a88e07731aa2299cc88dd11ee00ff44556677",
    timestamp: "2026-12-07T08:00:00Z",
  },
];

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export async function triggerDemoAttack(): Promise<{
  decision: string;
  reason: string;
  plain_english_reason: string;
  matched_policy_id: string;
  audit_hash: string;
  fromBackend: boolean;
}> {
  try {
    const res = await fetch(`${API_BASE}/v1/demo/attack`, { method: "POST" });
    if (res.ok) {
      const data = await res.json();
      return { ...data, fromBackend: true };
    }
  } catch {
    // Fallback to mock when backend is offline
  }
  return {
    decision: "REQUIRE_APPROVAL",
    reason: HERO_INCIDENT.technicalReason,
    plain_english_reason: HERO_INCIDENT.plainEnglish,
    matched_policy_id: "P-17",
    audit_hash: MOCK_AUDIT_RECORDS[0].hash,
    fromBackend: false,
  };
}

export async function runInvestigation(query: string): Promise<{
  answer: string;
  cited_evidence: Array<{ title: string; content: string; score: number }>;
  remediation_suggestions: string[];
  write_gate_status: string;
}> {
  try {
    const res = await fetch(`${API_BASE}/v1/investigations`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ query, role: "operator" }),
    });
    if (res.ok) {
      return await res.json();
    }
  } catch {
    // Fallback to mock
  }
  return {
    answer:
      "Last week Agent-204 repeatedly tried to read the restricted payroll_db table (18,500 rows). Policy P-24 blocked every attempt, and we observed a similar pattern in INC-112.",
    cited_evidence: [
      {
        title: "INC-204: Agent-204 Unauthorized Payroll DB Access",
        content: "Policy P-24 blocked 18,500-row export from payroll_db.",
        score: 0.96,
      },
      {
        title: "INC-112: Prior Credential & Scope Escalation",
        content: "Similar CrewAI analytics scope escalation seen in Q3.",
        score: 0.89,
      },
    ],
    remediation_suggestions: [
      "Keep Agent-204 quarantined until owner reviews table permissions.",
      "Enforce strict table allowlist and row_count <= 1,000 under Policy P-24.",
    ],
    write_gate_status: "pending_human_approval",
  };
}

export async function verifyAuditIntegrity(): Promise<{
  valid: boolean;
  checked_count: number;
  details: string;
}> {
  try {
    const res = await fetch(`${API_BASE}/v1/audit/verify`);
    if (res.ok) {
      return await res.json();
    }
  } catch {
    // Fallback
  }
  return {
    valid: true,
    checked_count: MOCK_AUDIT_RECORDS.length,
    details: `All ${MOCK_AUDIT_RECORDS.length} SHA-256 hash-chained audit records verified intact.`,
  };
}
