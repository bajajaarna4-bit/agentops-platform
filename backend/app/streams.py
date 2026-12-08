from __future__ import annotations

import asyncio
import json
import os
from typing import Any

import httpx
from fastapi import WebSocket

from app.config import settings
from app.telemetry import logger


class RealtimeHub:
    def __init__(self) -> None:
        self._connections: set[WebSocket] = set()

    async def connect(self, ws: WebSocket) -> None:
        await ws.accept()
        self._connections.add(ws)

    def disconnect(self, ws: WebSocket) -> None:
        self._connections.discard(ws)

    async def publish(self, event_type: str, payload: dict[str, Any]) -> None:
        message = {"type": event_type, "payload": payload}
        dead: list[WebSocket] = []
        for ws in list(self._connections):
            try:
                await ws.send_json(message)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self._connections.discard(ws)

        # Optional Supabase Realtime Broadcast
        if settings.supabase_url and settings.supabase_service_key:
            try:
                async with httpx.AsyncClient(timeout=2.0) as client:
                    await client.post(
                        f"{settings.supabase_url.rstrip('/')}/realtime/v1/api/broadcast",
                        headers={
                            "apikey": settings.supabase_service_key,
                            "Authorization": f"Bearer {settings.supabase_service_key}",
                            "Content-Type": "application/json",
                        },
                        json={
                            "messages": [
                                {
                                    "topic": "realtime:agentops",
                                    "event": event_type,
                                    "payload": payload,
                                }
                            ]
                        },
                    )
            except Exception as exc:
                logger.warning("supabase_realtime_publish_failed", error=str(exc))


realtime_hub = RealtimeHub()


class StreamBus:
    """Valkey/Redis Streams producer with idempotency, backpressure, DLQ, and local fallback."""

    def __init__(self) -> None:
        self._redis = None
        self._local_queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=10000)
        self._dlq: list[dict[str, Any]] = []
        self._seen_ids: set[str] = set()

    async def connect(self) -> None:
        if os.environ.get("AGENTOPS_TESTING") == "1":
            self._redis = None
            return
        try:
            import redis.asyncio as aioredis

            client = aioredis.from_url(
                settings.redis_url,
                decode_responses=True,
                socket_connect_timeout=0.5,
                socket_timeout=0.5,
            )
            await client.ping()
            self._redis = client
            try:
                await client.xgroup_create(
                    settings.stream_name, settings.stream_group, id="0", mkstream=True
                )
            except Exception:
                pass
            logger.info("valkey_stream_connected", url=settings.redis_url)
        except Exception as exc:
            self._redis = None
            logger.info("valkey_unavailable_using_local_stream", reason=str(exc))

    async def close(self) -> None:
        if self._redis is not None:
            await self._redis.aclose()
            self._redis = None

    async def publish_span(self, span: dict[str, Any]) -> dict[str, Any]:
        idempotency_key = f"{span.get('tenant_id')}:{span.get('trace_id')}:{span.get('span_id')}"
        if idempotency_key in self._seen_ids:
            return {"accepted": True, "duplicate": True, "stream": "idempotent-skip"}
        self._seen_ids.add(idempotency_key)
        if len(self._seen_ids) > 50000:
            self._seen_ids.clear()

        if self._redis is not None:
            stream_id = await self._redis.xadd(
                settings.stream_name,
                {"data": json.dumps(span, default=str)},
                maxlen=settings.stream_maxlen,
                approximate=True,
            )
            return {"accepted": True, "duplicate": False, "stream_id": stream_id, "backend": "valkey"}

        if self._local_queue.full():
            # Backpressure: move oldest or reject; here we route to DLQ if saturated
            self._dlq.append({"reason": "backpressure_queue_full", "span": span})
            return {"accepted": False, "duplicate": False, "backend": "dlq"}

        await self._local_queue.put(span)
        return {"accepted": True, "duplicate": False, "backend": "local"}

    async def send_to_dlq(self, item: dict[str, Any], error: str) -> None:
        record = {"error": error, "item": item}
        if self._redis is not None:
            await self._redis.xadd(settings.stream_dlq, {"data": json.dumps(record, default=str)})
        else:
            self._dlq.append(record)

    @property
    def dlq_count(self) -> int:
        return len(self._dlq)


stream_bus = StreamBus()
