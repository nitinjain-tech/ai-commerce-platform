-- Optional Production PostgreSQL Least-Privilege Role Setup for Strict RLS Enforcement
-- Run this as your DB admin / owner when deploying on managed PostgreSQL (RDS, Cloud SQL, Supabase, Render paid PG)
-- so runtime application traffic uses a role with NOBYPASSRLS (never the migration owner role).
--
-- Replace 'CHANGE_ME_STRONG_APP_PASSWORD' before running:

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'commerce_app') THEN
        CREATE ROLE commerce_app WITH LOGIN PASSWORD 'CHANGE_ME_STRONG_APP_PASSWORD' NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS;
    END IF;
END
$$;

GRANT CONNECT ON DATABASE commerce_db TO commerce_app;
GRANT USAGE ON SCHEMA public TO commerce_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO commerce_app;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO commerce_app;

ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO commerce_app;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT USAGE, SELECT ON SEQUENCES TO commerce_app;
