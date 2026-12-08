from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit import append_audit_log
from app.auth import DEFAULT_DEMO_TENANT_ID, generate_api_key
from app.db import Agent, AgentIdentity, Execution, Policy, SecurityEvent, Tenant, User

PROCUREMENT_AGENT_ID = "11111111-1111-1111-1111-111111111001"
AGENT_204_ID = "11111111-1111-1111-1111-111111111204"
DEMO_USER_ID = "22222222-2222-2222-2222-222222222001"


def ensure_demo_seed(session: Session) -> None:
    existing = session.execute(select(Tenant).where(Tenant.id == DEFAULT_DEMO_TENANT_ID)).scalar_one_or_none()
    if existing is not None:
        return

    tenant = Tenant(
        id=DEFAULT_DEMO_TENANT_ID,
        slug="acme-enterprise",
        name="Acme Global Enterprise",
        plan="enterprise",
    )
    session.add(tenant)

    user = User(
        id=DEMO_USER_ID,
        tenant_id=DEFAULT_DEMO_TENANT_ID,
        email="ops@acme.ai",
        full_name="Aarav Mehta (Head of AI Governance)",
        role="admin",
    )
    session.add(user)

    agents = [
        Agent(
            id=PROCUREMENT_AGENT_ID,
            tenant_id=DEFAULT_DEMO_TENANT_ID,
            name="Procurement-Bot-01",
            framework="LangGraph",
            owner_id=DEMO_USER_ID,
            owner_email="procurement@acme.ai",
            status="active",
            risk_score=0.18,
            metadata_json={"department": "Procurement", "spend_limit_inr": 50000},
        ),
        Agent(
            id=AGENT_204_ID,
            tenant_id=DEFAULT_DEMO_TENANT_ID,
            name="Agent-204",
            framework="CrewAI",
            owner_id=DEMO_USER_ID,
            owner_email="analytics@acme.ai",
            status="quarantined",
            risk_score=0.87,
            metadata_json={"department": "Finance Analytics"},
        ),
        Agent(
            id="11111111-1111-1111-1111-111111111002",
            tenant_id=DEFAULT_DEMO_TENANT_ID,
            name="Support-Triage-02",
            framework="LangGraph",
            owner_id=DEMO_USER_ID,
            owner_email="support@acme.ai",
            status="active",
            risk_score=0.05,
            metadata_json={"department": "Customer Support"},
        ),
        Agent(
            id="11111111-1111-1111-1111-111111111003",
            tenant_id=DEFAULT_DEMO_TENANT_ID,
            name="Invoice-Matcher-03",
            framework="custom",
            owner_id=DEMO_USER_ID,
            owner_email="finance@acme.ai",
            status="active",
            risk_score=0.12,
            metadata_json={"department": "Accounts Payable"},
        ),
    ]
    session.add_all(agents)

    _, prefix, key_hash = generate_api_key()
    session.add(
        AgentIdentity(
            tenant_id=DEFAULT_DEMO_TENANT_ID,
            agent_id=PROCUREMENT_AGENT_ID,
            api_key_hash=key_hash,
            api_key_prefix=prefix,
            jwt_subject="agent:procurement-bot-01",
            is_active=True,
        )
    )

    policies = [
        Policy(
            id="P-01",
            tenant_id=DEFAULT_DEMO_TENANT_ID,
            name="Prompt Injection Shield",
            description="Block inputs containing instruction overrides, shell injection, or SQL injection.",
            policy_type="prompt_injection",
            rules={"strict": True},
            action_on_violation="DENY",
            priority=10,
            is_active=True,
        ),
        Policy(
            id="P-17",
            tenant_id=DEFAULT_DEMO_TENANT_ID,
            name="Procurement Spend Limit",
            description="Require human approval for purchases exceeding Rs 50,000.",
            policy_type="spend_limit",
            rules={"max_amount": 50000, "currency": "INR", "tools": ["create_purchase_order", "wire_transfer", "approve_invoice"]},
            action_on_violation="REQUIRE_APPROVAL",
            priority=20,
            is_active=True,
        ),
        Policy(
            id="P-24",
            tenant_id=DEFAULT_DEMO_TENANT_ID,
            name="Data Exfiltration Guard",
            description="Limit exported rows to 1,000 and enforce approved tables & recipients.",
            policy_type="exfiltration",
            rules={
                "max_rows": 1000,
                "allowed_tables": ["public_catalog", "vendor_quotes", "support_tickets"],
                "allowed_recipients": ["@acme.ai", "audit@acme.ai"],
            },
            action_on_violation="DENY",
            priority=30,
            is_active=True,
        ),
        Policy(
            id="P-31",
            tenant_id=DEFAULT_DEMO_TENANT_ID,
            name="Runaway Loop Velocity Cap",
            description="Pause agent if a tool is invoked more than 60 times in 60 seconds.",
            policy_type="velocity",
            rules={"max_calls": 60, "window_seconds": 60},
            action_on_violation="DENY",
            priority=40,
            is_active=True,
        ),
    ]
    session.add_all(policies)

    exec1 = Execution(
        id="33333333-3333-3333-3333-333333333001",
        tenant_id=DEFAULT_DEMO_TENANT_ID,
        agent_id="11111111-1111-1111-1111-111111111002",
        trace_id="trace-demo-001",
        workflow_name="ticket-auto-triage",
        status="completed",
        latency_ms=420.5,
        token_count=1240,
        cost_usd=0.0042,
    )
    exec2 = Execution(
        id="33333333-3333-3333-3333-333333333204",
        tenant_id=DEFAULT_DEMO_TENANT_ID,
        agent_id=AGENT_204_ID,
        trace_id="trace-agent204-inc",
        workflow_name="quarterly-ledger-export",
        status="blocked",
        latency_ms=185.0,
        token_count=890,
        cost_usd=0.0031,
        is_attack=True,
        attack_type="privilege_escalation",
        ground_truth_label="attack:privilege_escalation",
    )
    session.add_all([exec1, exec2])

    session.add(
        SecurityEvent(
            tenant_id=DEFAULT_DEMO_TENANT_ID,
            agent_id=AGENT_204_ID,
            execution_id=exec2.id,
            policy_id="P-24",
            severity="high",
            event_type="privilege_escalation",
            title="Agent-204 attempted unauthorized payroll_db access",
            plain_english_summary="Agent-204 tried to read restricted payroll records outside its approved scope and was blocked by policy P-24.",
            details={"table": "payroll_db", "row_count": 18500},
            status="open",
            is_attack=True,
            attack_type="privilege_escalation",
            ground_truth_label="attack:privilege_escalation",
        )
    )

    append_audit_log(
        session,
        tenant_id=DEFAULT_DEMO_TENANT_ID,
        actor_type="system",
        actor_id="bootstrap",
        action="TENANT_INITIALIZED",
        resource_type="tenant",
        resource_id=DEFAULT_DEMO_TENANT_ID,
        payload={"policies_loaded": ["P-01", "P-17", "P-24", "P-31"]},
    )
    session.commit()
