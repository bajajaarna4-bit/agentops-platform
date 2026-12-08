from __future__ import annotations

import asyncio
import json
from datetime import UTC, datetime

from sqlalchemy import select

from app.config import settings
from app.db import Execution, SessionLocal, ToolCall, init_db
from app.streams import realtime_hub, stream_bus
from app.telemetry import configure_logging, logger


async def process_span_record(span: dict) -> None:
    tenant_id = span["tenant_id"]
    agent_id = span["agent_id"]
    trace_id = span["trace_id"]
    span_id = span["span_id"]

    with SessionLocal() as session:
        # Idempotency check in DB
        existing = session.execute(
            select(ToolCall).where(
                ToolCall.tenant_id == tenant_id,
                ToolCall.span_id == span_id,
            )
        )
        if existing.scalar_one_or_none() is not None:
            return

        exec_stmt = select(Execution).where(
            Execution.tenant_id == tenant_id,
            Execution.trace_id == trace_id,
        )
        exec_row = session.execute(exec_stmt).scalar_one_or_none()
        if exec_row is None:
            exec_row = Execution(
                tenant_id=tenant_id,
                agent_id=agent_id,
                trace_id=trace_id,
                workflow_name=span.get("attributes", {}).get("workflow", "agent-workflow"),
                status="completed" if span.get("status", "ok") == "ok" else "failed",
                latency_ms=float(span.get("latency_ms", 0.0)),
                token_count=int(span.get("token_count", 0)),
                cost_usd=float(span.get("cost_usd", 0.0)),
                ended_at=datetime.now(UTC),
            )
            session.add(exec_row)
            session.flush()

        tc = ToolCall(
            tenant_id=tenant_id,
            execution_id=exec_row.id,
            agent_id=agent_id,
            span_id=span_id,
            tool_name=span.get("name", "unknown"),
            params=span.get("attributes", {}),
            latency_ms=float(span.get("latency_ms", 0.0)),
            status=span.get("status", "ok"),
        )
        session.add(tc)
        session.commit()

    await realtime_hub.publish("span_ingested", span)


async def run_local_worker() -> None:
    while True:
        span = await stream_bus._local_queue.get()
        try:
            await process_span_record(span)
        except Exception as exc:
            logger.error("span_worker_error", error=str(exc))
            await stream_bus.send_to_dlq(span, str(exc))
        finally:
            stream_bus._local_queue.task_done()


async def main() -> None:
    configure_logging()
    init_db()
    await stream_bus.connect()
    if stream_bus._redis is None:
        logger.info("worker_started_local_mode")
        await run_local_worker()
        return

    logger.info("worker_started_valkey_mode", stream=settings.stream_name)
    while True:
        try:
            entries = await stream_bus._redis.xreadgroup(
                settings.stream_group,
                "worker-1",
                {settings.stream_name: ">"},
                count=50,
                block=1000,
            )
            for _, messages in entries:
                for msg_id, fields in messages:
                    raw = fields.get("data", "{}")
                    span = json.loads(raw)
                    try:
                        await process_span_record(span)
                        await stream_bus._redis.xack(settings.stream_name, settings.stream_group, msg_id)
                    except Exception as exc:
                        await stream_bus.send_to_dlq(span, str(exc))
                        await stream_bus._redis.xack(settings.stream_name, settings.stream_group, msg_id)
        except Exception as exc:
            logger.error("valkey_worker_loop_error", error=str(exc))
            await asyncio.sleep(1.0)


if __name__ == "__main__":
    asyncio.run(main())
