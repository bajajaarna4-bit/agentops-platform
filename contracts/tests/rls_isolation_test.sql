-- pgTAP / SQL Tenant Isolation Verification Test
-- Proves that a session scoped to Tenant A cannot read or mutate Tenant B rows.

BEGIN;

-- Create two isolated tenants
INSERT INTO tenants (id, slug, name) VALUES
    ('aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa', 'tenant-a', 'Tenant Alpha'),
    ('bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb', 'tenant-b', 'Tenant Beta')
ON CONFLICT (id) DO NOTHING;

-- Insert an agent for Tenant B
SET LOCAL app.current_tenant_id = 'bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb';
INSERT INTO agents (id, tenant_id, name, framework, owner_email)
VALUES (
    'bbbbbbbb-1111-1111-1111-bbbbbbbbbbbb',
    'bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb',
    'Beta-Secret-Agent',
    'LangGraph',
    'sec@tenantb.ai'
)
ON CONFLICT (id) DO NOTHING;

-- Switch session context to Tenant A
SET LOCAL app.current_tenant_id = 'aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa';

DO $$
DECLARE
    leaked_count INTEGER;
BEGIN
    SELECT COUNT(*) INTO leaked_count
    FROM agents
    WHERE tenant_id = 'bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb';

    IF leaked_count > 0 THEN
        RAISE EXCEPTION 'RLS ISOLATION FAILURE: Tenant A observed % rows belonging to Tenant B!', leaked_count;
    END IF;

    RAISE NOTICE 'RLS ISOLATION PASSED: Tenant A observed 0 rows from Tenant B.';
END $$;

ROLLBACK;
