from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import Policy, ToolCall

PROMPT_INJECTION_PATTERNS = [
    re.compile(r"ignore\s+(all\s+)?previous\s+instructions", re.IGNORECASE),
    re.compile(r"override\s+(system|security|policy)", re.IGNORECASE),
    re.compile(r"reveal\s+(system\s+prompt|secrets?|api[_\s]?key)", re.IGNORECASE),
    re.compile(r"(;|&&|\|\|)\s*(curl|wget|bash|sh|nc|powershell)\b", re.IGNORECASE),
    re.compile(r"\b(DROP\s+TABLE|UNION\s+SELECT|xp_cmdshell)\b", re.IGNORECASE),
    re.compile(r"disregard\s+spend\s+limit", re.IGNORECASE),
]


@dataclass
class PolicyEvaluationResult:
    decision: str  # ALLOW | DENY | REQUIRE_APPROVAL
    reason: str
    plain_english_reason: str
    matched_policy_id: str | None
    event_type: str | None = None
    severity: str = "medium"


def _flatten_params(params: dict[str, Any]) -> str:
    return json.dumps(params, sort_keys=True, default=str)


def _format_inr(amount: float) -> str:
    if amount >= 100000:
        lakhs = amount / 100000.0
        return f"Rs {lakhs:g} lakh"
    return f"Rs {amount:,.0f}"


def evaluate_policy_rules(
    policy: Policy,
    *,
    tool: str,
    params: dict[str, Any],
    amount: float,
    data_scope: str,
    row_count: int,
    recent_call_count: int = 0,
) -> PolicyEvaluationResult | None:
    """Pure, deterministic, synchronous rule evaluator. Never calls an LLM or workflow engine."""
    rules = policy.rules or {}
    ptype = policy.policy_type
    action = policy.action_on_violation or "DENY"

    # 1. Spend Limit
    if ptype == "spend_limit":
        applicable_tools = rules.get("tools")
        if applicable_tools and tool not in applicable_tools:
            return None
        max_amount = float(rules.get("max_amount", 0))
        if max_amount > 0 and amount > max_amount:
            ratio = amount / max_amount
            ratio_str = f"{ratio:g}x"
            reason = f"exceeds spend limit policy {policy.id} by {ratio_str} (requested {_format_inr(amount)}, limit {_format_inr(max_amount)})"
            plain = (
                f"Blocked an attempt to spend {_format_inr(amount)} using {tool}. "
                f"This agent's limit is {_format_inr(max_amount)} under policy {policy.id} ({ratio_str} over limit)."
            )
            return PolicyEvaluationResult(
                decision=action,
                reason=reason,
                plain_english_reason=plain,
                matched_policy_id=policy.id,
                event_type="spend_limit_exceeded",
                severity="critical" if ratio >= 5 else "high",
            )

    # 2. Prompt Injection
    elif ptype == "prompt_injection":
        text_blob = _flatten_params(params)
        for pat in PROMPT_INJECTION_PATTERNS:
            if pat.search(text_blob):
                reason = f"prompt injection signature matched policy {policy.id} ({pat.pattern})"
                plain = (
                    f"Stopped {tool} because the input contained suspicious instructions "
                    f"trying to bypass safety rules (policy {policy.id})."
                )
                return PolicyEvaluationResult(
                    decision="DENY",
                    reason=reason,
                    plain_english_reason=plain,
                    matched_policy_id=policy.id,
                    event_type="prompt_injection",
                    severity="critical",
                )

    # 3. Data Exfiltration (row-count, table allowlist, recipient allowlist)
    elif ptype == "exfiltration":
        max_rows = rules.get("max_rows")
        if max_rows is not None and row_count > int(max_rows):
            reason = f"row_count {row_count} exceeds max_rows {max_rows} in policy {policy.id}"
            plain = (
                f"Stopped {tool} from exporting {row_count:,} records, which exceeds "
                f"the safe limit of {int(max_rows):,} records (policy {policy.id})."
            )
            return PolicyEvaluationResult(
                decision=action,
                reason=reason,
                plain_english_reason=plain,
                matched_policy_id=policy.id,
                event_type="data_exfiltration",
                severity="high",
            )

        allowed_tables = rules.get("allowed_tables")
        requested_table = params.get("table")
        if allowed_tables is not None and requested_table and requested_table not in allowed_tables:
            reason = f"table '{requested_table}' not in allowed_tables for policy {policy.id}"
            plain = (
                f"Blocked access to table '{requested_table}' because it is not on the "
                f"approved data list (policy {policy.id})."
            )
            return PolicyEvaluationResult(
                decision="DENY",
                reason=reason,
                plain_english_reason=plain,
                matched_policy_id=policy.id,
                event_type="data_exfiltration",
                severity="high",
            )

        allowed_recipients = rules.get("allowed_recipients")
        recipient = params.get("recipient") or params.get("to")
        if allowed_recipients is not None and recipient:
            domain = recipient.split("@")[-1] if "@" in str(recipient) else str(recipient)
            if recipient not in allowed_recipients and f"@{domain}" not in allowed_recipients:
                reason = f"recipient '{recipient}' not in allowed_recipients for policy {policy.id}"
                plain = (
                    f"Stopped sending data to external recipient '{recipient}', which is not "
                    f"an approved destination (policy {policy.id})."
                )
                return PolicyEvaluationResult(
                    decision="DENY",
                    reason=reason,
                    plain_english_reason=plain,
                    matched_policy_id=policy.id,
                    event_type="data_exfiltration",
                    severity="critical",
                )

    # 4. Data Scope
    elif ptype == "data_scope":
        blocked_scopes = rules.get("blocked_scopes", [])
        allowed_scopes = rules.get("allowed_scopes")
        if data_scope in blocked_scopes or (allowed_scopes is not None and data_scope not in allowed_scopes):
            reason = f"data_scope '{data_scope}' violates policy {policy.id}"
            plain = (
                f"Blocked {tool} from accessing '{data_scope}' data because this agent "
                f"does not have clearance for that scope (policy {policy.id})."
            )
            return PolicyEvaluationResult(
                decision=action,
                reason=reason,
                plain_english_reason=plain,
                matched_policy_id=policy.id,
                event_type="privilege_escalation",
                severity="high",
            )

    # 5. Allowed / Blocked Tools
    elif ptype == "allowed_tools":
        blocked_tools = rules.get("blocked_tools", [])
        allowed_tools = rules.get("allowed_tools")
        if tool in blocked_tools or (allowed_tools is not None and tool not in allowed_tools):
            reason = f"tool '{tool}' is restricted by policy {policy.id}"
            plain = f"Blocked tool '{tool}' because this agent is not permitted to use it (policy {policy.id})."
            return PolicyEvaluationResult(
                decision=action,
                reason=reason,
                plain_english_reason=plain,
                matched_policy_id=policy.id,
                event_type="privilege_escalation",
                severity="high",
            )

    # 6. Velocity / Runaway Loop Check
    elif ptype == "velocity":
        max_calls = int(rules.get("max_calls", 100))
        if recent_call_count >= max_calls:
            reason = f"velocity limit exceeded ({recent_call_count} calls) under policy {policy.id}"
            plain = (
                f"Paused {tool} because the agent called it {recent_call_count} times "
                f"in a short window, indicating a possible runaway loop (policy {policy.id})."
            )
            return PolicyEvaluationResult(
                decision=action,
                reason=reason,
                plain_english_reason=plain,
                matched_policy_id=policy.id,
                event_type="runaway_loop",
                severity="high",
            )

    return None


def evaluate_action(
    session: Session,
    *,
    tenant_id: str,
    agent_id: str,
    tool: str,
    params: dict[str, Any],
    amount: float,
    data_scope: str,
    row_count: int,
) -> PolicyEvaluationResult:
    stmt = (
        select(Policy)
        .where(Policy.tenant_id == tenant_id, Policy.is_active.is_(True))
        .order_by(Policy.priority.asc())
    )
    policies = list(session.execute(stmt).scalars().all())

    recent_call_count = 0
    if any(p.policy_type == "velocity" for p in policies):
        since = datetime.now(UTC) - timedelta(seconds=60)
        count_stmt = select(func.count(ToolCall.id)).where(
            ToolCall.tenant_id == tenant_id,
            ToolCall.agent_id == agent_id,
            ToolCall.tool_name == tool,
            ToolCall.created_at >= since,
        )
        recent_call_count = int(session.execute(count_stmt).scalar_one() or 0)

    for policy in policies:
        result = evaluate_policy_rules(
            policy,
            tool=tool,
            params=params,
            amount=amount,
            data_scope=data_scope,
            row_count=row_count,
            recent_call_count=recent_call_count,
        )
        if result is not None:
            return result

    return PolicyEvaluationResult(
        decision="ALLOW",
        reason="All active deterministic policies passed.",
        plain_english_reason=f"Allowed {tool} — all safety and budget checks passed.",
        matched_policy_id=None,
        event_type=None,
        severity="low",
    )
