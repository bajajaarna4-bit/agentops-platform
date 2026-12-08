-- AgentOps Contracts: Multi-Tenant PostgreSQL / Supabase Schema
-- Includes:
--   * tenant_id on every table + Row-Level Security (RLS)
--   * Monthly range partitioning plan for executions and tool_calls (~1M+ rows)
--   * Time-range and per-agent composite indexes
--   * Ground-truth label columns on security_events for ML & RAG evaluation
--   * Append-only hash-chained audit_log (prev_hash + hash)

CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS "pgcrypto";
CREATE EXTENSION IF NOT EXISTS "vector";

-- ============================================================================
-- 1. TENANTS, USERS, ROLES, PERMISSIONS
-- ============================================================================

CREATE TABLE IF NOT EXISTS tenants (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    slug TEXT UNIQUE NOT NULL,
    name TEXT NOT NULL,
    plan TEXT NOT NULL DEFAULT 'enterprise',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS users (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    email TEXT NOT NULL,
    full_name TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'operator',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (tenant_id, email)
);

CREATE TABLE IF NOT EXISTS roles (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    description TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (tenant_id, name)
);

CREATE TABLE IF NOT EXISTS permissions (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    role_id UUID NOT NULL REFERENCES roles(id) ON DELETE CASCADE,
    resource TEXT NOT NULL,
    action TEXT NOT NULL,
    scope_constraints JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ============================================================================
-- 2. AGENTS & IDENTITIES
-- ============================================================================

CREATE TABLE IF NOT EXISTS agents (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    framework TEXT NOT NULL, -- LangGraph | CrewAI | custom
    owner_id UUID REFERENCES users(id) ON DELETE SET NULL,
    owner_email TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'active',
    risk_score DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS agent_identities (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    agent_id UUID NOT NULL REFERENCES agents(id) ON DELETE CASCADE,
    api_key_hash TEXT NOT NULL,
    api_key_prefix TEXT NOT NULL,
    jwt_subject TEXT NOT NULL,
    role_id UUID REFERENCES roles(id) ON DELETE SET NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    expires_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ============================================================================
-- 3. POLICIES & APPROVALS
-- ============================================================================

CREATE TABLE IF NOT EXISTS policies (
    id TEXT NOT NULL,
    tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    description TEXT NOT NULL,
    policy_type TEXT NOT NULL, -- spend_limit | data_scope | allowed_tools | velocity | exfiltration | prompt_injection
    rules JSONB NOT NULL,
    action_on_violation TEXT NOT NULL DEFAULT 'DENY',
    priority INTEGER NOT NULL DEFAULT 100,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (tenant_id, id)
);

-- ============================================================================
-- 4. PARTITIONED TELEMETRY: EXECUTIONS & TOOL_CALLS (BY MONTH)
-- ============================================================================

CREATE TABLE IF NOT EXISTS executions (
    id UUID NOT NULL DEFAULT uuid_generate_v4(),
    tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    agent_id UUID NOT NULL REFERENCES agents(id) ON DELETE CASCADE,
    trace_id TEXT NOT NULL,
    workflow_name TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'running',
    started_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    ended_at TIMESTAMPTZ,
    latency_ms DOUBLE PRECISION DEFAULT 0.0,
    token_count INTEGER DEFAULT 0,
    cost_usd DOUBLE PRECISION DEFAULT 0.0,
    error_message TEXT,
    is_attack BOOLEAN NOT NULL DEFAULT FALSE,
    attack_type TEXT,
    ground_truth_label TEXT,
    PRIMARY KEY (tenant_id, started_at, id)
) PARTITION BY RANGE (started_at);

CREATE TABLE IF NOT EXISTS executions_2026_11 PARTITION OF executions
    FOR VALUES FROM ('2026-11-01T00:00:00Z') TO ('2026-12-01T00:00:00Z');
CREATE TABLE IF NOT EXISTS executions_2026_12 PARTITION OF executions
    FOR VALUES FROM ('2026-12-01T00:00:00Z') TO ('2027-01-01T00:00:00Z');
CREATE TABLE IF NOT EXISTS executions_default PARTITION OF executions DEFAULT;

CREATE TABLE IF NOT EXISTS tool_calls (
    id UUID NOT NULL DEFAULT uuid_generate_v4(),
    tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    execution_id UUID NOT NULL,
    agent_id UUID NOT NULL REFERENCES agents(id) ON DELETE CASCADE,
    span_id TEXT NOT NULL,
    tool_name TEXT NOT NULL,
    params JSONB NOT NULL DEFAULT '{}'::jsonb,
    amount DOUBLE PRECISION DEFAULT 0.0,
    data_scope TEXT DEFAULT 'internal',
    row_count INTEGER DEFAULT 0,
    decision TEXT NOT NULL DEFAULT 'ALLOW',
    matched_policy_id TEXT,
    decision_reason TEXT,
    latency_ms DOUBLE PRECISION DEFAULT 0.0,
    status TEXT NOT NULL DEFAULT 'ok',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    is_attack BOOLEAN NOT NULL DEFAULT FALSE,
    attack_type TEXT,
    ground_truth_label TEXT,
    PRIMARY KEY (tenant_id, created_at, id)
) PARTITION BY RANGE (created_at);

CREATE TABLE IF NOT EXISTS tool_calls_2026_11 PARTITION OF tool_calls
    FOR VALUES FROM ('2026-11-01T00:00:00Z') TO ('2026-12-01T00:00:00Z');
CREATE TABLE IF NOT EXISTS tool_calls_2026_12 PARTITION OF tool_calls
    FOR VALUES FROM ('2026-12-01T00:00:00Z') TO ('2027-01-01T00:00:00Z');
CREATE TABLE IF NOT EXISTS tool_calls_default PARTITION OF tool_calls DEFAULT;

-- ============================================================================
-- 5. SECURITY EVENTS, APPROVAL REQUESTS & HASH-CHAINED AUDIT LOG
-- ============================================================================

CREATE TABLE IF NOT EXISTS security_events (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    agent_id UUID REFERENCES agents(id) ON DELETE SET NULL,
    execution_id UUID,
    policy_id TEXT,
    severity TEXT NOT NULL,
    event_type TEXT NOT NULL,
    title TEXT NOT NULL,
    plain_english_summary TEXT NOT NULL,
    details JSONB NOT NULL DEFAULT '{}'::jsonb,
    status TEXT NOT NULL DEFAULT 'open',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    -- Ground-truth ML evaluation columns
    is_attack BOOLEAN NOT NULL DEFAULT FALSE,
    attack_type TEXT,
    ground_truth_label TEXT,
    ground_truth_confidence DOUBLE PRECISION DEFAULT 1.0
);

CREATE TABLE IF NOT EXISTS approval_requests (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    agent_id UUID NOT NULL REFERENCES agents(id) ON DELETE CASCADE,
    execution_id UUID,
    policy_id TEXT,
    tool_name TEXT NOT NULL,
    params JSONB NOT NULL DEFAULT '{}'::jsonb,
    amount DOUBLE PRECISION DEFAULT 0.0,
    currency TEXT NOT NULL DEFAULT 'INR',
    reason TEXT NOT NULL,
    plain_english_summary TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',
    decided_by UUID REFERENCES users(id) ON DELETE SET NULL,
    decision_reason TEXT,
    decided_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS audit_log (
    seq BIGSERIAL PRIMARY KEY,
    id UUID UNIQUE NOT NULL DEFAULT uuid_generate_v4(),
    tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    actor_type TEXT NOT NULL,
    actor_id TEXT NOT NULL,
    action TEXT NOT NULL,
    resource_type TEXT NOT NULL,
    resource_id TEXT NOT NULL,
    payload JSONB NOT NULL DEFAULT '{}'::jsonb,
    prev_hash TEXT NOT NULL,
    hash TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ============================================================================
-- 6. INDEXES FOR 1M+ TOOL_CALLS, TIME-RANGE & PER-AGENT QUERIES
-- ============================================================================

CREATE INDEX IF NOT EXISTS idx_agents_tenant_status ON agents(tenant_id, status);
CREATE INDEX IF NOT EXISTS idx_policies_tenant_active ON policies(tenant_id, is_active, priority);
CREATE INDEX IF NOT EXISTS idx_executions_tenant_agent_time ON executions(tenant_id, agent_id, started_at DESC);
CREATE INDEX IF NOT EXISTS idx_tool_calls_tenant_agent_time ON tool_calls(tenant_id, agent_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_tool_calls_tenant_tool_time ON tool_calls(tenant_id, tool_name, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_security_events_tenant_time ON security_events(tenant_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_security_events_gt ON security_events(tenant_id, is_attack, attack_type);
CREATE INDEX IF NOT EXISTS idx_approvals_tenant_status ON approval_requests(tenant_id, status, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_audit_log_tenant_seq ON audit_log(tenant_id, seq ASC);

-- ============================================================================
-- 7. ROW-LEVEL SECURITY (RLS) ON EVERY TABLE
-- ============================================================================

ALTER TABLE tenants ENABLE ROW LEVEL SECURITY;
ALTER TABLE users ENABLE ROW LEVEL SECURITY;
ALTER TABLE roles ENABLE ROW LEVEL SECURITY;
ALTER TABLE permissions ENABLE ROW LEVEL SECURITY;
ALTER TABLE agents ENABLE ROW LEVEL SECURITY;
ALTER TABLE agent_identities ENABLE ROW LEVEL SECURITY;
ALTER TABLE policies ENABLE ROW LEVEL SECURITY;
ALTER TABLE executions ENABLE ROW LEVEL SECURITY;
ALTER TABLE tool_calls ENABLE ROW LEVEL SECURITY;
ALTER TABLE security_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE approval_requests ENABLE ROW LEVEL SECURITY;
ALTER TABLE audit_log ENABLE ROW LEVEL SECURITY;

CREATE POLICY tenant_isolation_tenants ON tenants
    USING (id = NULLIF(current_setting('app.current_tenant_id', true), '')::uuid);

DO $$
DECLARE
    tbl TEXT;
BEGIN
    FOREACH tbl IN ARRAY ARRAY[
        'users', 'roles', 'permissions', 'agents', 'agent_identities',
        'policies', 'executions', 'tool_calls', 'security_events',
        'approval_requests', 'audit_log'
    ]
    LOOP
        EXECUTE format(
            'CREATE POLICY tenant_isolation_%I ON %I USING (tenant_id = NULLIF(current_setting(''app.current_tenant_id'', true), '''')::uuid) WITH CHECK (tenant_id = NULLIF(current_setting(''app.current_tenant_id'', true), '''')::uuid);',
            tbl, tbl
        );
    END LOOP;
END $$;
