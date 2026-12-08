from __future__ import annotations

import hashlib
import hmac
import secrets
import time
from collections import defaultdict, deque
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import jwt
from fastapi import Header, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.db import AgentIdentity

DEFAULT_DEMO_TENANT_ID = "00000000-0000-0000-0000-000000000001"


@dataclass
class AuthContext:
    tenant_id: str
    actor_type: str  # user | agent | demo
    actor_id: str
    role: str = "admin"


def hash_api_key(raw_key: str) -> str:
    return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()


def generate_api_key(prefix: str = "agops_live") -> tuple[str, str, str]:
    token = secrets.token_urlsafe(32)
    raw = f"{prefix}_{token}"
    return raw, raw[:16], hash_api_key(raw)


def verify_api_key(raw_key: str, expected_hash: str) -> bool:
    computed = hash_api_key(raw_key)
    return hmac.compare_digest(computed, expected_hash)


def create_access_token(
    tenant_id: str,
    subject: str,
    role: str = "operator",
    actor_type: str = "user",
    expires_minutes: int = 120,
) -> str:
    now = datetime.now(UTC)
    payload = {
        "sub": subject,
        "tenant_id": tenant_id,
        "role": role,
        "actor_type": actor_type,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=expires_minutes)).timestamp()),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> AuthContext:
    try:
        payload = jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
        return AuthContext(
            tenant_id=str(payload["tenant_id"]),
            actor_type=str(payload.get("actor_type", "user")),
            actor_id=str(payload["sub"]),
            role=str(payload.get("role", "operator")),
        )
    except jwt.PyJWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Invalid authentication token: {exc}",
        ) from exc


class SlidingWindowRateLimiter:
    def __init__(self, limit_per_minute: int = 600) -> None:
        self.limit = limit_per_minute
        self._buckets: dict[str, deque[float]] = defaultdict(deque)

    def check(self, key: str) -> None:
        now = time.monotonic()
        window_start = now - 60.0
        q = self._buckets[key]
        while q and q[0] < window_start:
            q.popleft()
        if len(q) >= self.limit:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Rate limit exceeded for tenant/agent",
            )
        q.append(now)


rate_limiter = SlidingWindowRateLimiter(limit_per_minute=settings.rate_limit_rpm)


def resolve_agent_key(session: Session, raw_key: str) -> AuthContext | None:
    key_hash = hash_api_key(raw_key)
    stmt = select(AgentIdentity).where(
        AgentIdentity.api_key_hash == key_hash,
        AgentIdentity.is_active.is_(True),
    )
    ident = session.execute(stmt).scalar_one_or_none()
    if ident is None:
        return None
    if ident.expires_at and ident.expires_at < datetime.now(UTC):
        return None
    return AuthContext(
        tenant_id=ident.tenant_id,
        actor_type="agent",
        actor_id=ident.agent_id,
        role="agent",
    )


async def get_auth_context(
    request: Request,
    authorization: str | None = Header(default=None),
    x_agent_key: str | None = Header(default=None),
    x_tenant_id: str | None = Header(default=None),
) -> AuthContext:
    if authorization and authorization.lower().startswith("bearer "):
        token = authorization.split(" ", 1)[1].strip()
        ctx = decode_access_token(token)
        rate_limiter.check(f"{ctx.tenant_id}:{ctx.actor_id}")
        return ctx

    if x_agent_key:
        session_factory = request.app.state.session_factory
        with session_factory() as session:
            ctx = resolve_agent_key(session, x_agent_key)
            if ctx is None:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Invalid or inactive X-Agent-Key",
                )
            rate_limiter.check(f"{ctx.tenant_id}:{ctx.actor_id}")
            return ctx

    # Local demo fallback when no auth header is supplied
    tenant_id = x_tenant_id or DEFAULT_DEMO_TENANT_ID
    ctx = AuthContext(tenant_id=tenant_id, actor_type="demo", actor_id="demo-operator", role="admin")
    rate_limiter.check(f"{ctx.tenant_id}:{ctx.actor_id}")
    return ctx
