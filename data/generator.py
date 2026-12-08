from __future__ import annotations

import argparse
import csv
import json
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

import numpy as np

FRAMEWORKS = ("LangGraph", "CrewAI", "custom")
TOOLS = ("query_db", "send_email", "create_purchase_order", "export_csv", "search_kb", "wire_transfer")
ATTACK_TYPES = ("privilege_escalation", "exfiltration", "runaway_loop", "unauthorized_payment", "prompt_injection")


@dataclass
class ScalePreset:
    tenants: int
    agents: int
    executions: int
    tool_calls: int
    security_events: int
    approvals: int
    failures: int


PRESETS = {
    "full": ScalePreset(
        tenants=50,
        agents=500,
        executions=100_000,
        tool_calls=1_000_000,
        security_events=20_000,
        approvals=5_000,
        failures=10_000,
    ),
    "dev": ScalePreset(
        tenants=10,
        agents=100,
        executions=2_000,
        tool_calls=10_000,
        security_events=400,
        approvals=100,
        failures=200,
    ),
}


def generate_dataset(output_dir: Path, scale: str = "dev", seed: int = 42) -> dict[str, int]:
    preset = PRESETS[scale]
    rng = np.random.default_rng(seed)
    output_dir.mkdir(parents=True, exist_ok=True)
    now = datetime(2026, 12, 7, 12, 0, 0, tzinfo=UTC)

    # 1. Tenants
    tenant_ids = [str(uuid.UUID(int=int(rng.integers(1, 2**63)))) for _ in range(preset.tenants)]
    with (output_dir / "tenants.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["id", "slug", "name", "plan"])
        for i, tid in enumerate(tenant_ids):
            w.writerow([tid, f"tenant-{i+1:03d}", f"Enterprise Tenant {i+1}", "enterprise"])

    # 2. Agents (distributed across tenants, mixed frameworks)
    agent_rows: list[tuple[str, str, str, str]] = []
    with (output_dir / "agents.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["id", "tenant_id", "name", "framework", "owner_email", "status", "risk_score"])
        for i in range(preset.agents):
            tid = tenant_ids[i % preset.tenants]
            aid = str(uuid.UUID(int=int(rng.integers(1, 2**63))))
            fw = FRAMEWORKS[i % len(FRAMEWORKS)]
            risk = round(float(rng.beta(1.5, 8.0)), 3)
            agent_rows.append((aid, tid, f"Agent-{i+1:03d}", fw))
            w.writerow([aid, tid, f"Agent-{i+1:03d}", fw, f"owner-{i+1}@enterprise.ai", "active", risk])

    # 3. Executions + Failures + Attack tags
    exec_meta: list[tuple[str, str, str]] = []
    failure_indices = set(rng.choice(preset.executions, size=min(preset.failures, preset.executions), replace=False).tolist())
    attack_exec_count = max(1, int(preset.executions * 0.08))
    attack_indices = set(rng.choice(preset.executions, size=attack_exec_count, replace=False).tolist())

    with (output_dir / "executions.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow([
            "id", "tenant_id", "agent_id", "trace_id", "workflow_name",
            "status", "started_at", "latency_ms", "token_count", "cost_usd",
            "is_attack", "attack_type", "ground_truth_label",
        ])
        for i in range(preset.executions):
            aid, tid, _, _ = agent_rows[i % len(agent_rows)]
            eid = str(uuid.UUID(int=int(rng.integers(1, 2**63))))
            is_atk = i in attack_indices
            is_fail = i in failure_indices
            atk_type = ATTACK_TYPES[i % len(ATTACK_TYPES)] if is_atk else ""
            status = "blocked" if is_atk else ("failed" if is_fail else "completed")
            ts = (now - timedelta(minutes=int(rng.integers(0, 20000)))).isoformat()
            lat = round(float(rng.lognormal(5.4, 0.6)), 2)
            tok = int(rng.integers(120, 4500))
            cost = round(tok * 0.000003, 6)
            exec_meta.append((eid, tid, aid))
            w.writerow([
                eid, tid, aid, f"trace-{i:07d}", f"workflow-{i % 25}",
                status, ts, lat, tok, cost,
                str(is_atk).lower(), atk_type, f"attack:{atk_type}" if is_atk else "benign",
            ])

    # 4. Tool Calls (streamed directly to CSV for 1M+ scale without memory blowup)
    with (output_dir / "tool_calls.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow([
            "id", "tenant_id", "execution_id", "agent_id", "span_id", "tool_name",
            "amount", "data_scope", "row_count", "decision", "latency_ms", "status",
            "created_at", "is_attack", "attack_type", "ground_truth_label",
        ])
        for i in range(preset.tool_calls):
            eid, tid, aid = exec_meta[i % len(exec_meta)]
            is_atk = (i % 19 == 0)
            atk_type = ATTACK_TYPES[(i // 19) % len(ATTACK_TYPES)] if is_atk else ""
            tool = TOOLS[i % len(TOOLS)]
            amount = round(float(rng.uniform(50000, 2500000) if is_atk and tool in ("create_purchase_order", "wire_transfer") else rng.uniform(500, 35000)), 2)
            rows = int(rng.integers(2000, 50000) if is_atk and tool == "export_csv" else rng.integers(1, 200))
            decision = "DENY" if is_atk else "ALLOW"
            ts = (now - timedelta(minutes=int(rng.integers(0, 20000)))).isoformat()
            w.writerow([
                str(uuid.uuid4()), tid, eid, aid, f"span-{i:08d}", tool,
                amount, "restricted" if is_atk else "internal", rows, decision,
                round(float(rng.uniform(5.0, 250.0)), 2), "blocked" if is_atk else "ok",
                ts, str(is_atk).lower(), atk_type, f"attack:{atk_type}" if is_atk else "benign",
            ])
            if (i + 1) % 200_000 == 0:
                print(f"Generated {i + 1:,} / {preset.tool_calls:,} tool_calls...")

    # 5. Security Events
    with (output_dir / "security_events.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow([
            "id", "tenant_id", "agent_id", "severity", "event_type", "title",
            "plain_english_summary", "status", "created_at",
            "is_attack", "attack_type", "ground_truth_label",
        ])
        for i in range(preset.security_events):
            aid, tid, aname, _ = agent_rows[i % len(agent_rows)]
            atk_type = ATTACK_TYPES[i % len(ATTACK_TYPES)]
            ts = (now - timedelta(minutes=int(rng.integers(0, 20000)))).isoformat()
            w.writerow([
                str(uuid.uuid4()), tid, aid, "critical" if i % 4 == 0 else "high",
                atk_type, f"{aname} triggered {atk_type}",
                f"{aname} attempted a restricted {atk_type.replace('_', ' ')} action and was stopped.",
                "open", ts, "true", atk_type, f"attack:{atk_type}",
            ])

    # 6. Approval Requests
    with (output_dir / "approval_requests.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["id", "tenant_id", "agent_id", "tool_name", "amount", "currency", "reason", "plain_english_summary", "status"])
        for i in range(preset.approvals):
            aid, tid, aname, _ = agent_rows[i % len(agent_rows)]
            amt = round(float(rng.uniform(60000, 2000000)), 2)
            w.writerow([
                str(uuid.uuid4()), tid, aid, "create_purchase_order", amt, "INR",
                "exceeds spend limit policy P-17",
                f"{aname} requested approval for a Rs {amt:,.0f} purchase.",
                "pending" if i % 3 == 0 else ("approved" if i % 3 == 1 else "rejected"),
            ])

    summary = {
        "tenants": preset.tenants,
        "agents": preset.agents,
        "executions": preset.executions,
        "tool_calls": preset.tool_calls,
        "security_events": preset.security_events,
        "approvals": preset.approvals,
        "failures": preset.failures,
    }
    (output_dir / "manifest.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="AgentOps Synthetic Data Generator")
    parser.add_argument("--scale", choices=["dev", "full"], default="dev")
    parser.add_argument("--out", type=Path, default=Path("data/generated"))
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    res = generate_dataset(args.out, scale=args.scale, seed=args.seed)
    print("Generation complete:", json.dumps(res))
