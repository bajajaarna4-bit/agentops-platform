from __future__ import annotations

import hashlib
import json
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import AuditLog, new_uuid

GENESIS_HASH = "0" * 64


def canonical_json(event: dict[str, Any]) -> str:
    return json.dumps(event, sort_keys=True, separators=(",", ":"), default=str)


def compute_audit_hash(prev_hash: str, event: dict[str, Any]) -> str:
    material = f"{prev_hash}{canonical_json(event)}".encode()
    return hashlib.sha256(material).hexdigest()


def build_event_dict(
    *,
    entry_id: str,
    tenant_id: str,
    actor_type: str,
    actor_id: str,
    action: str,
    resource_type: str,
    resource_id: str,
    payload: dict[str, Any],
) -> dict[str, Any]:
    return {
        "id": entry_id,
        "tenant_id": tenant_id,
        "actor_type": actor_type,
        "actor_id": actor_id,
        "action": action,
        "resource_type": resource_type,
        "resource_id": resource_id,
        "payload": payload,
    }


def append_audit_log(
    session: Session,
    *,
    tenant_id: str,
    actor_type: str,
    actor_id: str,
    action: str,
    resource_type: str,
    resource_id: str,
    payload: dict[str, Any],
) -> AuditLog:
    stmt = (
        select(AuditLog)
        .where(AuditLog.tenant_id == tenant_id)
        .order_by(AuditLog.seq.desc())
        .limit(1)
    )
    last_entry = session.execute(stmt).scalar_one_or_none()
    prev_hash = last_entry.hash if last_entry else GENESIS_HASH

    entry_id = new_uuid()
    event_dict = build_event_dict(
        entry_id=entry_id,
        tenant_id=tenant_id,
        actor_type=actor_type,
        actor_id=actor_id,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        payload=payload,
    )
    entry_hash = compute_audit_hash(prev_hash, event_dict)

    row = AuditLog(
        id=entry_id,
        tenant_id=tenant_id,
        actor_type=actor_type,
        actor_id=actor_id,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        payload=payload,
        prev_hash=prev_hash,
        hash=entry_hash,
    )
    session.add(row)
    session.flush()
    return row


def verify_audit_chain(session: Session, tenant_id: str) -> dict[str, Any]:
    stmt = (
        select(AuditLog)
        .where(AuditLog.tenant_id == tenant_id)
        .order_by(AuditLog.seq.asc())
    )
    rows = list(session.execute(stmt).scalars().all())

    expected_prev = GENESIS_HASH
    checked = 0
    head_hash = GENESIS_HASH

    for row in rows:
        checked += 1
        if row.prev_hash != expected_prev:
            return {
                "valid": False,
                "checked_count": checked,
                "head_hash": head_hash,
                "broken_at_seq": row.seq,
                "broken_at_id": row.id,
                "details": f"prev_hash mismatch at seq {row.seq}: expected {expected_prev[:12]}..., got {row.prev_hash[:12]}...",
            }

        event_dict = build_event_dict(
            entry_id=row.id,
            tenant_id=row.tenant_id,
            actor_type=row.actor_type,
            actor_id=row.actor_id,
            action=row.action,
            resource_type=row.resource_type,
            resource_id=row.resource_id,
            payload=row.payload or {},
        )
        recomputed = compute_audit_hash(row.prev_hash, event_dict)
        if row.hash != recomputed:
            return {
                "valid": False,
                "checked_count": checked,
                "head_hash": head_hash,
                "broken_at_seq": row.seq,
                "broken_at_id": row.id,
                "details": f"Tampering detected at seq {row.seq} ({row.action}): stored hash does not match SHA256(prev_hash + canonical_json(event)).",
            }
        expected_prev = row.hash
        head_hash = row.hash

    return {
        "valid": True,
        "checked_count": checked,
        "head_hash": head_hash,
        "broken_at_seq": None,
        "broken_at_id": None,
        "details": f"All {checked} audit records verified intact.",
    }
