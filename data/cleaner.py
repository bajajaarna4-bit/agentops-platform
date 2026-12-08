from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel, Field, ValidationError


class NormalizedToolEvent(BaseModel):
    tenant_id: str
    agent_id: str
    span_id: str
    tool_name: str
    amount: float = Field(ge=0.0)
    row_count: int = Field(ge=0)
    latency_ms: float = Field(ge=0.0, le=300000.0)
    data_scope: str = "internal"
    is_attack: bool = False
    attack_type: str | None = None
    ground_truth_label: str = "benign"
    timestamp: str


def normalize_timestamp(ts: Any) -> str:
    if isinstance(ts, datetime):
        dt = ts if ts.tzinfo else ts.replace(tzinfo=UTC)
        return dt.astimezone(UTC).isoformat()
    if isinstance(ts, str) and ts.strip():
        try:
            dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=UTC)
            return dt.astimezone(UTC).isoformat()
        except ValueError:
            pass
    return datetime.now(UTC).isoformat()


def clean_and_validate_events(records: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    seen_keys: set[str] = set()
    cleaned: list[dict[str, Any]] = []
    dupes = 0
    outliers_clamped = 0
    validation_errors = 0

    for idx, raw in enumerate(records):
        span_id = str(raw.get("span_id") or f"span-{idx}")
        dedupe_key = f"{raw.get('tenant_id', '')}:{span_id}"
        if dedupe_key in seen_keys:
            dupes += 1
            continue
        seen_keys.add(dedupe_key)

        amount = float(raw.get("amount") or 0.0)
        if amount < 0:
            amount = 0.0
            outliers_clamped += 1

        row_count = int(raw.get("row_count") or 0)
        if row_count < 0:
            row_count = 0
            outliers_clamped += 1

        latency = float(raw.get("latency_ms") or 0.0)
        if latency < 0 or latency > 300000.0:
            latency = max(0.0, min(latency, 300000.0))
            outliers_clamped += 1

        candidate = {
            "tenant_id": str(raw.get("tenant_id", "")),
            "agent_id": str(raw.get("agent_id", "")),
            "span_id": span_id,
            "tool_name": str(raw.get("tool_name") or "unknown"),
            "amount": amount,
            "row_count": row_count,
            "latency_ms": latency,
            "data_scope": str(raw.get("data_scope") or "internal"),
            "is_attack": bool(raw.get("is_attack", False)),
            "attack_type": raw.get("attack_type"),
            "ground_truth_label": str(raw.get("ground_truth_label") or "benign"),
            "timestamp": normalize_timestamp(raw.get("timestamp")),
        }

        try:
            valid = NormalizedToolEvent(**candidate)
            cleaned.append(valid.model_dump())
        except ValidationError:
            validation_errors += 1

    report = {
        "input_count": len(records),
        "output_count": len(cleaned),
        "duplicates_removed": dupes,
        "outliers_clamped": outliers_clamped,
        "validation_errors": validation_errors,
        "attack_count": sum(1 for r in cleaned if r["is_attack"]),
    }
    return cleaned, report
