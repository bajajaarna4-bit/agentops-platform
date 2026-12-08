-- AgentOps Multi-Tenant AI Agent Governance & Reliability Platform
-- PostgreSQL / Supabase Migration Schema (with pgvector & Row-Level Security)

CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS "pgcrypto";
CREATE EXTENSION IF NOT EXISTS "vector";

-- ============================================================================
-- 1. CORE MULTI-TENANCY & IDENTITY TABLES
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
    role TEXT NOT NULL DEFAULT 'operator', -- executive | operator | engineer | admin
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
    action TEXT NOT NULL, -- read | write | execute | approve | admin
    scope_constraints JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS agents (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    framework TEXT NOT NULL, -- LangGraph | CrewAI | AutoGen | custom
    owner_id UUID REFERENCES users(id) ON DELETE SET NULL,
    owner_email TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'active', -- active | paused | quarantined | retired
    risk_score DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS agent_identities (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    agent_id UUID NOT NULL REFERENCES agents(id) ON DELETE CASCADE,
    api_key_hash TEXT NOT NULL, -- SHA-256 / HMAC-SHA256 hash of API key
    api_key_prefix TEXT NOT NULL,
    jwt_subject TEXT NOT NULL,
    role_id UUID REFERENCES roles(id) ON DELETE SET NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    expires_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ============================================================================
-- 2. GOVERNANCE, POLICIES & APPROVALS
-- ============================================================================

CREATE TABLE IF NOT EXISTS policies (
    id TEXT PRIMARY KEY, -- e.g., 'P-17' or UUID string
    tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    description TEXT NOT NULL,
    policy_type TEXT NOT NULL, -- spend_limit | data_scope | allowed_tools | velocity | exfiltration | prompt_injection
    rules JSONB NOT NULL, -- deterministic rule config: max_amount, allowed_tools, allowed_tables, allowed_recipients, max_rows, window_seconds, max_calls
    action_on_violation TEXT NOT NULL DEFAULT 'DENY', -- ALLOW | DENY | REQUIRE_APPROVAL
    priority INTEGER NOT NULL DEFAULT 100,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS executions (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    agent_id UUID NOT NULL REFERENCES agents(id) ON DELETE CASCADE,
    trace_id TEXT NOT NULL,
    workflow_name TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'running', -- running | completed | failed | blocked | awaiting_approval
    started_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    ended_at TIMESTAMPTZ,
    latency_ms DOUBLE PRECISION DEFAULT 0.0,
    token_count INTEGER DEFAULT 0,
    cost_usd DOUBLE PRECISION DEFAULT 0.0,
    error_message TEXT,
    -- Ground-truth labels for ML & RAG evaluation
    is_attack BOOLEAN NOT NULL DEFAULT FALSE,
    attack_type TEXT, -- privilege_escalation | exfiltration | runaway_loop | unauthorized_payment | prompt_injection
    ground_truth_label TEXT
);

CREATE TABLE IF NOT EXISTS tool_calls (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    execution_id UUID NOT NULL REFERENCES executions(id) ON DELETE CASCADE,
    agent_id UUID NOT NULL REFERENCES agents(id) ON DELETE CASCADE,
    span_id TEXT NOT NULL,
    tool_name TEXT NOT NULL,
    params JSONB NOT NULL DEFAULT '{}'::jsonb,
    amount DOUBLE PRECISION DEFAULT 0.0,
    data_scope TEXT DEFAULT 'internal',
    row_count INTEGER DEFAULT 0,
    decision TEXT NOT NULL DEFAULT 'ALLOW', -- ALLOW | DENY | REQUIRE_APPROVAL
    matched_policy_id TEXT REFERENCES policies(id) ON DELETE SET NULL,
    decision_reason TEXT,
    latency_ms DOUBLE PRECISION DEFAULT 0.0,
    status TEXT NOT NULL DEFAULT 'ok', -- ok | error | blocked
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    is_attack BOOLEAN NOT NULL DEFAULT FALSE,
    attack_type TEXT,
    ground_truth_label TEXT
);

CREATE TABLE IF NOT EXISTS security_events (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    agent_id UUID REFERENCES agents(id) ON DELETE SET NULL,
    execution_id UUID REFERENCES executions(id) ON DELETE SET NULL,
    policy_id TEXT REFERENCES policies(id) ON DELETE SET NULL,
    severity TEXT NOT NULL, -- low | medium | high | critical
    event_type TEXT NOT NULL, -- spend_limit_exceeded | prompt_injection | data_exfiltration | privilege_escalation | runaway_loop
    title TEXT NOT NULL,
    plain_english_summary TEXT NOT NULL,
    details JSONB NOT NULL DEFAULT '{}'::jsonb,
    status TEXT NOT NULL DEFAULT 'open', -- open | acknowledged | resolved | false_positive
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    is_attack BOOLEAN NOT NULL DEFAULT FALSE,
    attack_type TEXT,
    ground_truth_label TEXT
);

CREATE TABLE IF NOT EXISTS approval_requests (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    agent_id UUID NOT NULL REFERENCES agents(id) ON DELETE CASCADE,
    execution_id UUID REFERENCES executions(id) ON DELETE SET NULL,
    policy_id TEXT REFERENCES policies(id) ON DELETE SET NULL,
    tool_name TEXT NOT NULL,
    params JSONB NOT NULL DEFAULT '{}'::jsonb,
    amount DOUBLE PRECISION DEFAULT 0.0,
    currency TEXT NOT NULL DEFAULT 'INR',
    reason TEXT NOT NULL,
    plain_english_summary TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending', -- pending | approved | rejected | expired
    decided_by UUID REFERENCES users(id) ON DELETE SET NULL,
    decision_reason TEXT,
    decided_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ============================================================================
-- 3. TAMPER-EVIDENT HASH-CHAINED AUDIT LOG (APPEND-ONLY)
-- ============================================================================

CREATE TABLE IF NOT EXISTS audit_log (
    seq BIGSERIAL PRIMARY KEY,
    id UUID UNIQUE NOT NULL DEFAULT uuid_generate_v4(),
    tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    actor_type TEXT NOT NULL, -- agent | user | system
    actor_id TEXT NOT NULL,
    action TEXT NOT NULL,
    resource_type TEXT NOT NULL,
    resource_id TEXT NOT NULL,
    payload JSONB NOT NULL DEFAULT '{}'::jsonb,
    prev_hash TEXT NOT NULL,
    hash TEXT NOT NULL, -- SHA256(prev_hash + canonical_json(event))
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ============================================================================
-- 4. HYBRID RAG & 4-STORE AGENT MEMORY ENGINE
-- ============================================================================

CREATE TABLE IF NOT EXISTS rag_documents (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    source_uri TEXT NOT NULL,
    source_type TEXT NOT NULL, -- pdf | json | log | api_doc | agent_event
    title TEXT NOT NULL,
    content_hash TEXT NOT NULL,
    version INTEGER NOT NULL DEFAULT 1,
    access_roles TEXT[] NOT NULL DEFAULT ARRAY['operator', 'engineer', 'admin'],
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (tenant_id, content_hash, version)
);

CREATE TABLE IF NOT EXISTS rag_chunks (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    document_id UUID NOT NULL REFERENCES rag_documents(id) ON DELETE CASCADE,
    parent_chunk_id UUID REFERENCES rag_chunks(id) ON DELETE CASCADE,
    chunk_strategy TEXT NOT NULL DEFAULT 'recursive', -- recursive | semantic | hierarchical
    chunk_index INTEGER NOT NULL,
    content TEXT NOT NULL,
    access_roles TEXT[] NOT NULL DEFAULT ARRAY['operator', 'engineer', 'admin'],
    embedding vector(384), -- bge-small / nomic / deterministic projection
    tsv tsvector GENERATED ALWAYS AS (to_tsvector('english', content)) STORED,
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS episodic_memory (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    agent_id UUID REFERENCES agents(id) ON DELETE CASCADE,
    summary TEXT NOT NULL,
    trust_level TEXT NOT NULL DEFAULT 'unverified', -- unverified | verified_human | system_logged
    source_event_id UUID,
    embedding vector(384),
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS semantic_memory (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    topic TEXT NOT NULL,
    verified_knowledge TEXT NOT NULL,
    approved_by UUID REFERENCES users(id) ON DELETE SET NULL,
    source_investigation_id UUID,
    embedding vector(384),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS memory_promotions (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    investigation_id UUID NOT NULL,
    proposed_knowledge TEXT NOT NULL,
    cited_evidence JSONB NOT NULL DEFAULT '[]'::jsonb,
    status TEXT NOT NULL DEFAULT 'pending', -- pending | approved | rejected
    approved_by UUID REFERENCES users(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    decided_at TIMESTAMPTZ
);

-- ============================================================================
-- 5. INDEXES FOR PERFORMANCE
-- ============================================================================

CREATE INDEX IF NOT EXISTS idx_agents_tenant ON agents(tenant_id);
CREATE INDEX IF NOT EXISTS idx_policies_tenant ON policies(tenant_id, is_active);
CREATE INDEX IF NOT EXISTS idx_executions_tenant_time ON executions(tenant_id, started_at DESC);
CREATE INDEX IF NOT EXISTS idx_tool_calls_tenant_time ON tool_calls(tenant_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_security_events_tenant_time ON security_events(tenant_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_approvals_tenant_status ON approval_requests(tenant_id, status);
CREATE INDEX IF NOT EXISTS idx_audit_log_tenant_seq ON audit_log(tenant_id, seq ASC);
CREATE INDEX IF NOT EXISTS idx_rag_chunks_tenant ON rag_chunks(tenant_id);
CREATE INDEX IF NOT EXISTS idx_rag_chunks_tsv ON rag_chunks USING GIN(tsv);

-- ============================================================================
-- 6. ROW-LEVEL SECURITY (RLS) ON EVERY TABLE KEYED BY tenant_id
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
ALTER TABLE rag_documents ENABLE ROW LEVEL SECURITY;
ALTER TABLE rag_chunks ENABLE ROW LEVEL SECURITY;
ALTER TABLE episodic_memory ENABLE ROW LEVEL SECURITY;
ALTER TABLE semantic_memory ENABLE ROW LEVEL SECURITY;
ALTER TABLE memory_promotions ENABLE ROW LEVEL SECURITY;

-- Tenant isolation policies using app.current_tenant_id GUC
CREATE POLICY tenant_isolation_tenants ON tenants
    USING (id = NULLIF(current_setting('app.current_tenant_id', true), '')::uuid);

DO $$
DECLARE
    tbl TEXT;
BEGIN
    FOREACH tbl IN ARRAY ARRAY[
        'users', 'roles', 'permissions', 'agents', 'agent_identities',
        'policies', 'executions', 'tool_calls', 'security_events',
        'approval_requests', 'audit_log', 'rag_documents', 'rag_chunks',
        'episodic_memory', 'semantic_memory', 'memory_promotions'
    ]
    LOOP
        EXECUTE format(
            'CREATE POLICY tenant_isolation_%I ON %I USING (tenant_id = NULLIF(current_setting(''app.current_tenant_id'', true), '''')::uuid) WITH CHECK (tenant_id = NULLIF(current_setting(''app.current_tenant_id'', true), '''')::uuid);',
            tbl, tbl
        );
    END LOOP;
END $$;
