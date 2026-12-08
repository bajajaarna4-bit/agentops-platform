from __future__ import annotations

import argparse
from pathlib import Path


def bulk_copy_postgres(csv_dir: Path, dsn: str) -> None:
    """Fast bulk loader using PostgreSQL COPY FROM STDIN."""
    import psycopg

    tables = [
        ("tenants", "tenants.csv", "(id, slug, name, plan)"),
        ("agents", "agents.csv", "(id, tenant_id, name, framework, owner_email, status, risk_score)"),
        (
            "executions",
            "executions.csv",
            "(id, tenant_id, agent_id, trace_id, workflow_name, status, started_at, latency_ms, token_count, cost_usd, is_attack, attack_type, ground_truth_label)",
        ),
        (
            "tool_calls",
            "tool_calls.csv",
            "(id, tenant_id, execution_id, agent_id, span_id, tool_name, amount, data_scope, row_count, decision, latency_ms, status, created_at, is_attack, attack_type, ground_truth_label)",
        ),
        (
            "security_events",
            "security_events.csv",
            "(id, tenant_id, agent_id, severity, event_type, title, plain_english_summary, status, created_at, is_attack, attack_type, ground_truth_label)",
        ),
        (
            "approval_requests",
            "approval_requests.csv",
            "(id, tenant_id, agent_id, tool_name, amount, currency, reason, plain_english_summary, status)",
        ),
    ]

    with psycopg.connect(dsn) as conn:
        with conn.cursor() as cur:
            for table, filename, cols in tables:
                path = csv_dir / filename
                if not path.exists():
                    continue
                print(f"COPY {table} from {path}...")
                with path.open("r", encoding="utf-8") as f:
                    with cur.copy(f"COPY {table} {cols} FROM STDIN WITH (FORMAT csv, HEADER true)") as copy:
                        while chunk := f.read(65536):
                            copy.write(chunk)
        conn.commit()
    print("Bulk COPY complete.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="AgentOps Postgres COPY Bulk Loader")
    parser.add_argument("--dir", type=Path, default=Path("data/generated"))
    parser.add_argument("--dsn", required=True, help="PostgreSQL connection DSN")
    args = parser.parse_args()
    bulk_copy_postgres(args.dir, args.dsn)
