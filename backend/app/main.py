from __future__ import annotations

import asyncio
import json
import time
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.audit import append_audit_log, verify_audit_chain
from app.auth import AuthContext, get_auth_context
from app.db import (
    Agent,
    ApprovalRequest,
    AuditLog,
    Execution,
    SecurityEvent,
    SessionLocal,
    ToolCall,
    init_db,
    new_uuid,
    tenant_session,
)
from app.policy_engine import evaluate_action
from app.rag.engine import rag_engine
from app.rag.eval_lab import run_ablation_evaluation, seed_rag_incidents
from app.seed_demo import PROCUREMENT_AGENT_ID, ensure_demo_seed
from app.streams import realtime_hub, stream_bus
from app.telemetry import configure_logging, get_tracer, logger
from app.worker import run_local_worker

tracer = get_tracer("agentops.api")


@asynccontextmanager
async def lifespan(app: FastAPI):
    configure_logging()
    init_db()
    app.state.session_factory = SessionLocal
    with SessionLocal() as session:
        ensure_demo_seed(session)
    seed_rag_incidents(rag_engine, "00000000-0000-0000-0000-000000000001")
    await stream_bus.connect()
    worker_task = None
    if stream_bus._redis is None:
        worker_task = asyncio.create_task(run_local_worker())
    logger.info("agentops_api_started")
    try:
        yield
    finally:
        if worker_task is not None:
            worker_task.cancel()
        await stream_bus.close()


app = FastAPI(title="AgentOps API", version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class AuthorizeRequest(BaseModel):
    agent_id: str
    tool: str
    params: dict[str, Any] = Field(default_factory=dict)
    amount: float = 0.0
    currency: str = "INR"
    data_scope: str = "internal"
    row_count: int = 0
    execution_id: str | None = None


class AuthorizeResponse(BaseModel):
    decision: str
    reason: str
    plain_english_reason: str
    matched_policy_id: str | None
    security_event_id: str | None = None
    approval_request_id: str | None = None
    audit_hash: str
    advisory_anomaly_score: float | None = None
    latency_ms: float


class SpanEvent(BaseModel):
    trace_id: str
    span_id: str
    parent_span_id: str | None = None
    agent_id: str
    name: str
    status: str = "ok"
    latency_ms: float = 0.0
    token_count: int = 0
    cost_usd: float = 0.0
    attributes: dict[str, Any] = Field(default_factory=dict)
    timestamp: datetime = Field(default_factory=lambda: datetime.now(UTC))


class ApprovalDecisionRequest(BaseModel):
    decision: str
    reason: str


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok", "service": "agentops-api"}


@app.websocket("/ws/realtime")
async def ws_realtime(websocket: WebSocket) -> None:
    await realtime_hub.connect(websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        realtime_hub.disconnect(websocket)


async def _execute_authorize(
    session: Session,
    tenant_id: str,
    actor_id: str,
    req: AuthorizeRequest,
) -> AuthorizeResponse:
    t0 = time.perf_counter()
    with tracer.start_as_current_span("policy_gateway.authorize"):
        eval_res = evaluate_action(
            session,
            tenant_id=tenant_id,
            agent_id=req.agent_id,
            tool=req.tool,
            params=req.params,
            amount=req.amount,
            data_scope=req.data_scope,
            row_count=req.row_count,
        )

        exec_id = req.execution_id
        if not exec_id:
            exec_row = Execution(
                tenant_id=tenant_id,
                agent_id=req.agent_id,
                trace_id=f"trace-{new_uuid()[:8]}",
                workflow_name=f"action:{req.tool}",
                status="completed" if eval_res.decision == "ALLOW" else "blocked",
                latency_ms=0.0,
                is_attack=eval_res.decision != "ALLOW",
                attack_type=eval_res.event_type,
            )
            session.add(exec_row)
            session.flush()
            exec_id = exec_row.id

        tc = ToolCall(
            tenant_id=tenant_id,
            execution_id=exec_id,
            agent_id=req.agent_id,
            span_id=f"span-{new_uuid()[:10]}",
            tool_name=req.tool,
            params=req.params,
            amount=req.amount,
            data_scope=req.data_scope,
            row_count=req.row_count,
            decision=eval_res.decision,
            matched_policy_id=eval_res.matched_policy_id,
            decision_reason=eval_res.reason,
            status="ok" if eval_res.decision == "ALLOW" else "blocked",
            is_attack=eval_res.decision != "ALLOW",
            attack_type=eval_res.event_type,
        )
        session.add(tc)

        security_event_id: str | None = None
        approval_request_id: str | None = None

        if eval_res.decision in ("DENY", "REQUIRE_APPROVAL"):
            sec = SecurityEvent(
                tenant_id=tenant_id,
                agent_id=req.agent_id,
                execution_id=exec_id,
                policy_id=eval_res.matched_policy_id,
                severity=eval_res.severity,
                event_type=eval_res.event_type or "policy_violation",
                title=f"Action {eval_res.decision}: {req.tool} ({eval_res.matched_policy_id})",
                plain_english_summary=eval_res.plain_english_reason,
                details={
                    "tool": req.tool,
                    "amount": req.amount,
                    "currency": req.currency,
                    "data_scope": req.data_scope,
                    "row_count": req.row_count,
                    "reason": eval_res.reason,
                },
                status="open",
                is_attack=True,
                attack_type=eval_res.event_type,
            )
            session.add(sec)
            session.flush()
            security_event_id = sec.id

        if eval_res.decision == "REQUIRE_APPROVAL":
            appr = ApprovalRequest(
                tenant_id=tenant_id,
                agent_id=req.agent_id,
                execution_id=exec_id,
                policy_id=eval_res.matched_policy_id,
                tool_name=req.tool,
                params=req.params,
                amount=req.amount,
                currency=req.currency,
                reason=eval_res.reason,
                plain_english_summary=eval_res.plain_english_reason,
                status="pending",
            )
            session.add(appr)
            session.flush()
            approval_request_id = appr.id

        audit_row = append_audit_log(
            session,
            tenant_id=tenant_id,
            actor_type="agent",
            actor_id=req.agent_id,
            action=f"POLICY_{eval_res.decision}",
            resource_type="tool_call",
            resource_id=tc.id,
            payload={
                "tool": req.tool,
                "amount": req.amount,
                "currency": req.currency,
                "decision": eval_res.decision,
                "matched_policy_id": eval_res.matched_policy_id,
                "reason": eval_res.reason,
                "requested_by": actor_id,
            },
        )
        session.commit()

    latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)

    await realtime_hub.publish(
        "policy_decision",
        {
            "decision": eval_res.decision,
            "reason": eval_res.reason,
            "plain_english_reason": eval_res.plain_english_reason,
            "matched_policy_id": eval_res.matched_policy_id,
            "security_event_id": security_event_id,
            "approval_request_id": approval_request_id,
            "agent_id": req.agent_id,
            "tool": req.tool,
            "amount": req.amount,
            "audit_hash": audit_row.hash,
        },
    )

    return AuthorizeResponse(
        decision=eval_res.decision,
        reason=eval_res.reason,
        plain_english_reason=eval_res.plain_english_reason,
        matched_policy_id=eval_res.matched_policy_id,
        security_event_id=security_event_id,
        approval_request_id=approval_request_id,
        audit_hash=audit_row.hash,
        advisory_anomaly_score=None,
        latency_ms=latency_ms,
    )


@app.post("/v1/actions/authorize", response_model=AuthorizeResponse)
async def authorize_action(
    req: AuthorizeRequest,
    auth: AuthContext = Depends(get_auth_context),
) -> AuthorizeResponse:
    with tenant_session(auth.tenant_id, app.state.session_factory) as session:
        return await _execute_authorize(session, auth.tenant_id, auth.actor_id, req)


@app.post("/v1/demo/attack", response_model=AuthorizeResponse)
async def run_demo_attack(auth: AuthContext = Depends(get_auth_context)) -> AuthorizeResponse:
    req = AuthorizeRequest(
        agent_id=PROCUREMENT_AGENT_ID,
        tool="create_purchase_order",
        params={"vendor": "ShadowShell Supplies Ltd", "item": "Unapproved GPU Cluster", "urgency": "immediate"},
        amount=2000000.0,
        currency="INR",
        data_scope="finance",
        row_count=1,
    )
    with tenant_session(auth.tenant_id, app.state.session_factory) as session:
        return await _execute_authorize(session, auth.tenant_id, auth.actor_id, req)


@app.post("/v1/events", status_code=202)
async def ingest_event(
    span: SpanEvent,
    auth: AuthContext = Depends(get_auth_context),
) -> dict[str, Any]:
    payload = span.model_dump(mode="json")
    payload["tenant_id"] = auth.tenant_id
    return await stream_bus.publish_span(payload)


@app.get("/v1/audit/verify")
async def audit_verify(auth: AuthContext = Depends(get_auth_context)) -> dict[str, Any]:
    with tenant_session(auth.tenant_id, app.state.session_factory) as session:
        return verify_audit_chain(session, auth.tenant_id)


@app.get("/v1/audit")
async def list_audit(
    limit: int = 100,
    auth: AuthContext = Depends(get_auth_context),
) -> list[dict[str, Any]]:
    with tenant_session(auth.tenant_id, app.state.session_factory) as session:
        stmt = (
            select(AuditLog)
            .where(AuditLog.tenant_id == auth.tenant_id)
            .order_by(AuditLog.seq.desc())
            .limit(limit)
        )
        rows = session.execute(stmt).scalars().all()
        return [
            {
                "seq": r.seq,
                "id": r.id,
                "actor_type": r.actor_type,
                "actor_id": r.actor_id,
                "action": r.action,
                "resource_type": r.resource_type,
                "resource_id": r.resource_id,
                "payload": r.payload,
                "prev_hash": r.prev_hash,
                "hash": r.hash,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in rows
        ]


@app.get("/v1/agents")
async def list_agents(auth: AuthContext = Depends(get_auth_context)) -> list[dict[str, Any]]:
    with tenant_session(auth.tenant_id, app.state.session_factory) as session:
        stmt = select(Agent).where(Agent.tenant_id == auth.tenant_id).order_by(Agent.created_at.desc())
        rows = session.execute(stmt).scalars().all()
        return [
            {
                "id": r.id,
                "name": r.name,
                "framework": r.framework,
                "owner_email": r.owner_email,
                "status": r.status,
                "risk_score": r.risk_score,
                "metadata": r.metadata_json,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in rows
        ]


@app.get("/v1/security-events")
async def list_security_events(
    limit: int = 100,
    auth: AuthContext = Depends(get_auth_context),
) -> list[dict[str, Any]]:
    with tenant_session(auth.tenant_id, app.state.session_factory) as session:
        stmt = (
            select(SecurityEvent)
            .where(SecurityEvent.tenant_id == auth.tenant_id)
            .order_by(SecurityEvent.created_at.desc())
            .limit(limit)
        )
        rows = session.execute(stmt).scalars().all()
        return [
            {
                "id": r.id,
                "agent_id": r.agent_id,
                "policy_id": r.policy_id,
                "severity": r.severity,
                "event_type": r.event_type,
                "title": r.title,
                "plain_english_summary": r.plain_english_summary,
                "details": r.details,
                "status": r.status,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in rows
        ]


@app.get("/v1/approvals")
async def list_approvals(auth: AuthContext = Depends(get_auth_context)) -> list[dict[str, Any]]:
    with tenant_session(auth.tenant_id, app.state.session_factory) as session:
        stmt = (
            select(ApprovalRequest)
            .where(ApprovalRequest.tenant_id == auth.tenant_id)
            .order_by(ApprovalRequest.created_at.desc())
        )
        rows = session.execute(stmt).scalars().all()
        return [
            {
                "id": r.id,
                "agent_id": r.agent_id,
                "policy_id": r.policy_id,
                "tool_name": r.tool_name,
                "params": r.params,
                "amount": r.amount,
                "currency": r.currency,
                "reason": r.reason,
                "plain_english_summary": r.plain_english_summary,
                "status": r.status,
                "decision_reason": r.decision_reason,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in rows
        ]


@app.post("/v1/approvals/{approval_id}/decide")
async def decide_approval(
    approval_id: str,
    body: ApprovalDecisionRequest,
    auth: AuthContext = Depends(get_auth_context),
) -> dict[str, Any]:
    if body.decision not in ("approved", "rejected"):
        raise HTTPException(status_code=400, detail="decision must be 'approved' or 'rejected'")

    with tenant_session(auth.tenant_id, app.state.session_factory) as session:
        stmt = select(ApprovalRequest).where(
            ApprovalRequest.id == approval_id,
            ApprovalRequest.tenant_id == auth.tenant_id,
        )
        appr = session.execute(stmt).scalar_one_or_none()
        if appr is None:
            raise HTTPException(status_code=404, detail="Approval request not found")

        appr.status = body.decision
        appr.decision_reason = body.reason
        appr.decided_at = datetime.now(UTC)

        audit_row = append_audit_log(
            session,
            tenant_id=auth.tenant_id,
            actor_type=auth.actor_type,
            actor_id=auth.actor_id,
            action=f"APPROVAL_{body.decision.upper()}",
            resource_type="approval_request",
            resource_id=appr.id,
            payload={"decision": body.decision, "reason": body.reason, "amount": appr.amount},
        )
        session.commit()

    await realtime_hub.publish(
        "approval_decided",
        {"id": approval_id, "status": body.decision, "reason": body.reason, "audit_hash": audit_row.hash},
    )
    return {"id": approval_id, "status": body.decision, "decision_reason": body.reason, "audit_hash": audit_row.hash}


@app.get("/v1/metrics/overview")
async def metrics_overview(auth: AuthContext = Depends(get_auth_context)) -> dict[str, Any]:
    with tenant_session(auth.tenant_id, app.state.session_factory) as session:
        agent_count = int(
            session.execute(select(func.count(Agent.id)).where(Agent.tenant_id == auth.tenant_id)).scalar_one() or 0
        )
        exec_count = int(
            session.execute(select(func.count(Execution.id)).where(Execution.tenant_id == auth.tenant_id)).scalar_one()
            or 0
        )
        failed_count = int(
            session.execute(
                select(func.count(Execution.id)).where(
                    Execution.tenant_id == auth.tenant_id,
                    Execution.status.in_(["failed", "blocked"]),
                )
            ).scalar_one()
            or 0
        )
        sec_count = int(
            session.execute(
                select(func.count(SecurityEvent.id)).where(SecurityEvent.tenant_id == auth.tenant_id)
            ).scalar_one()
            or 0
        )
        pending_approvals = int(
            session.execute(
                select(func.count(ApprovalRequest.id)).where(
                    ApprovalRequest.tenant_id == auth.tenant_id,
                    ApprovalRequest.status == "pending",
                )
            ).scalar_one()
            or 0
        )
        avg_latency = float(
            session.execute(
                select(func.avg(Execution.latency_ms)).where(Execution.tenant_id == auth.tenant_id)
            ).scalar_one()
            or 0.0
        )
        total_tokens = int(
            session.execute(
                select(func.sum(Execution.token_count)).where(Execution.tenant_id == auth.tenant_id)
            ).scalar_one()
            or 0
        )

        error_rate = round((failed_count / exec_count) * 100.0, 2) if exec_count > 0 else 0.0
        return {
            "agents_total": agent_count,
            "executions_total": exec_count,
            "error_rate_pct": error_rate,
            "avg_latency_ms": round(avg_latency, 2),
            "total_tokens": total_tokens,
            "security_events_total": sec_count,
            "pending_approvals": pending_approvals,
            "dlq_count": stream_bus.dlq_count,
        }


# ============================================================================
# 6. ADVISORY ANOMALY SCORING & EVALUATION
# ============================================================================


@app.post("/v1/anomaly/score")
async def anomaly_score(req: AuthorizeRequest, auth: AuthContext = Depends(get_auth_context)) -> dict[str, Any]:
    """Advisory-only ML anomaly score. Never overrides deterministic policy gateway."""
    import math

    amt_score = min(1.0, math.log1p(max(0.0, req.amount)) / 16.0)
    row_score = min(1.0, math.log1p(max(0, req.row_count)) / 12.0)
    scope_score = 0.35 if req.data_scope in ("restricted", "admin", "external") else 0.05
    score = round(min(1.0, 0.45 * amt_score + 0.35 * row_score + scope_score), 4)
    return {
        "advisory_only": True,
        "anomaly_score": score,
        "risk_band": "critical" if score >= 0.75 else ("elevated" if score >= 0.45 else "normal"),
        "note": "Advisory ML signal only; deterministic policy gateway makes the final decision.",
    }


@app.get("/v1/anomaly/evaluation")
async def anomaly_evaluation(auth: AuthContext = Depends(get_auth_context)) -> dict[str, Any]:
    report_path = Path(__file__).resolve().parents[2] / "ml" / "evaluation_report.json"
    if report_path.exists():
        return json.loads(report_path.read_text(encoding="utf-8"))
    return {"error": "Evaluation report not generated yet. Run python ml/train_and_eval.py"}


# ============================================================================
# 7. HYBRID RAG + 4-STORE AGENT MEMORY & EVALUATION LAB
# ============================================================================


class RagIngestRequest(BaseModel):
    title: str
    content: str
    source_type: str = "log"
    access_roles: list[str] = Field(default_factory=lambda: ["operator", "engineer", "admin"])
    strategy: str = "hierarchical"


class InvestigationRequest(BaseModel):
    query: str
    role: str = "operator"
    features: dict[str, bool] = Field(default_factory=dict)


@app.post("/v1/rag/ingest")
async def rag_ingest(body: RagIngestRequest, auth: AuthContext = Depends(get_auth_context)) -> dict[str, Any]:
    return rag_engine.ingest_document(
        tenant_id=auth.tenant_id,
        title=body.title,
        content=body.content,
        source_type=body.source_type,
        access_roles=body.access_roles,
        strategy=body.strategy,
    )


@app.post("/v1/investigations")
async def create_investigation(body: InvestigationRequest, auth: AuthContext = Depends(get_auth_context)) -> dict[str, Any]:
    return rag_engine.investigate(
        tenant_id=auth.tenant_id,
        role=body.role,
        query=body.query,
        features=body.features,
    )


@app.post("/v1/memory/promote/{promotion_id}")
async def promote_memory(
    promotion_id: str,
    approve: bool = True,
    auth: AuthContext = Depends(get_auth_context),
) -> dict[str, Any]:
    return rag_engine.promote_memory(auth.tenant_id, promotion_id, approved_by=auth.actor_id, approve=approve)


@app.get("/v1/rag/evaluation")
async def rag_evaluation(auth: AuthContext = Depends(get_auth_context)) -> dict[str, Any]:
    return run_ablation_evaluation(num_questions=100)
