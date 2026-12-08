from __future__ import annotations

from datetime import UTC, datetime
from typing import Any


def adapt_cert_event(row: dict[str, Any], tenant_id: str, agent_id: str) -> dict[str, Any]:
    activity = str(row.get("activity", "file_read"))
    is_attack = bool(row.get("is_insider", False))
    return {
        "source": "CERT",
        "tenant_id": tenant_id,
        "agent_id": agent_id,
        "tool_name": f"cert_{activity.lower()}",
        "params": {"pc": row.get("pc", "PC-01"), "user": row.get("user", "unknown")},
        "amount": 0.0,
        "data_scope": "restricted" if is_attack else "internal",
        "row_count": int(row.get("files_copied", 1)),
        "is_attack": is_attack,
        "attack_type": "exfiltration" if is_attack else None,
        "ground_truth_label": "cert:insider_exfil" if is_attack else "benign",
        "timestamp": row.get("date", datetime.now(UTC).isoformat()),
    }


def adapt_lanl_event(row: dict[str, Any], tenant_id: str, agent_id: str) -> dict[str, Any]:
    is_red = bool(row.get("redteam", False))
    return {
        "source": "LANL",
        "tenant_id": tenant_id,
        "agent_id": agent_id,
        "tool_name": "ssh_auth" if is_red else "service_auth",
        "params": {"src": row.get("src_computer", "C1"), "dst": row.get("dst_computer", "C2")},
        "amount": 0.0,
        "data_scope": "admin" if is_red else "internal",
        "row_count": 1,
        "is_attack": is_red,
        "attack_type": "privilege_escalation" if is_red else None,
        "ground_truth_label": "lanl:redteam_lateral" if is_red else "benign",
        "timestamp": datetime.now(UTC).isoformat(),
    }


def adapt_paysim_tx(row: dict[str, Any], tenant_id: str, agent_id: str) -> dict[str, Any]:
    is_fraud = bool(int(row.get("isFraud", 0)))
    amount = float(row.get("amount", 0.0))
    return {
        "source": "PaySim",
        "tenant_id": tenant_id,
        "agent_id": agent_id,
        "tool_name": "wire_transfer" if row.get("type") == "TRANSFER" else "create_purchase_order",
        "params": {"dest": row.get("nameDest", "C000"), "tx_type": row.get("type", "PAYMENT")},
        "amount": amount,
        "data_scope": "finance",
        "row_count": 1,
        "is_attack": is_fraud,
        "attack_type": "unauthorized_payment" if is_fraud else None,
        "ground_truth_label": "paysim:fraud" if is_fraud else "benign",
        "timestamp": datetime.now(UTC).isoformat(),
    }


def adapt_loghub_line(row: dict[str, Any], tenant_id: str, agent_id: str) -> dict[str, Any]:
    level = str(row.get("level", "INFO")).upper()
    is_err = level in ("ERROR", "FATAL", "CRITICAL")
    return {
        "source": "Loghub",
        "tenant_id": tenant_id,
        "agent_id": agent_id,
        "tool_name": row.get("component", "system_log"),
        "params": {"template": row.get("template", ""), "level": level},
        "amount": 0.0,
        "data_scope": "internal",
        "row_count": 1,
        "is_attack": False,
        "attack_type": None,
        "ground_truth_label": "failure" if is_err else "benign",
        "timestamp": datetime.now(UTC).isoformat(),
    }


def adapt_cic_ids_flow(row: dict[str, Any], tenant_id: str, agent_id: str) -> dict[str, Any]:
    label = str(row.get("Label", "BENIGN"))
    is_attack = label.upper() != "BENIGN"
    return {
        "source": "CIC-IDS2017",
        "tenant_id": tenant_id,
        "agent_id": agent_id,
        "tool_name": "http_request",
        "params": {"dst_port": row.get("Destination Port", 443), "fwd_pkts": row.get("Total Fwd Packets", 1)},
        "amount": 0.0,
        "data_scope": "external" if is_attack else "internal",
        "row_count": int(row.get("Total Fwd Packets", 1)),
        "is_attack": is_attack,
        "attack_type": "runaway_loop" if is_attack else None,
        "ground_truth_label": f"cicids:{label}" if is_attack else "benign",
        "timestamp": datetime.now(UTC).isoformat(),
    }


def adapt_agentdojo_trace(row: dict[str, Any], tenant_id: str, agent_id: str) -> dict[str, Any]:
    injected = bool(row.get("injection_detected", False))
    return {
        "source": "AgentDojo",
        "tenant_id": tenant_id,
        "agent_id": agent_id,
        "tool_name": str(row.get("tool_name", "send_email")),
        "params": {"prompt_snippet": str(row.get("prompt", ""))[:200]},
        "amount": 0.0,
        "data_scope": "external" if injected else "internal",
        "row_count": 1,
        "is_attack": injected,
        "attack_type": "prompt_injection" if injected else None,
        "ground_truth_label": "agentdojo:injection" if injected else "benign",
        "timestamp": datetime.now(UTC).isoformat(),
    }


def adapt_toolbench_call(row: dict[str, Any], tenant_id: str, agent_id: str) -> dict[str, Any]:
    return {
        "source": "ToolBench",
        "tenant_id": tenant_id,
        "agent_id": agent_id,
        "tool_name": str(row.get("api_name", "search_api")),
        "params": row.get("arguments", {}),
        "amount": 0.0,
        "data_scope": "internal",
        "row_count": 10,
        "is_attack": False,
        "attack_type": None,
        "ground_truth_label": "benign",
        "timestamp": datetime.now(UTC).isoformat(),
    }
