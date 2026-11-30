-- SELECT-only login for the public API. Run as the database owner AFTER the restore.
-- The password comes from a psql variable and is never stored in a file:
--   psql "$TARGET_DATABASE_URL" -v role_password="$(cat /path/outside/the/repo)" -f infra/db/readonly_role.sql
-- or inside psql:  \set role_password `openssl rand -hex 24`
\set ON_ERROR_STOP on
\if :{?role_password}
\else
  \echo 'set the role_password psql variable'
  \quit
\endif

SELECT 'CREATE ROLE uc_public_ro LOGIN'
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'uc_public_ro') \gexec
ALTER ROLE uc_public_ro WITH LOGIN PASSWORD :'role_password' CONNECTION LIMIT 16;

-- Second line of defence; the first is that the role holds no write privilege.
ALTER ROLE uc_public_ro SET default_transaction_read_only = on;
ALTER ROLE uc_public_ro SET statement_timeout = '15s';
ALTER ROLE uc_public_ro SET idle_in_transaction_session_timeout = '30s';

SELECT format('GRANT CONNECT ON DATABASE %I TO uc_public_ro', current_database()) \gexec
GRANT USAGE ON SCHEMA ref, mkt, flow, deriv, analytics, exec, risk, ops TO uc_public_ro;
GRANT SELECT ON ALL TABLES IN SCHEMA ref, mkt, flow, deriv, analytics, exec, risk, ops TO uc_public_ro;
ALTER DEFAULT PRIVILEGES IN SCHEMA ref, mkt, flow, deriv, analytics, exec, risk, ops
  GRANT SELECT ON TABLES TO uc_public_ro;

-- Expect: no rows.
SELECT table_schema, table_name, privilege_type
FROM information_schema.role_table_grants
WHERE grantee = 'uc_public_ro' AND privilege_type <> 'SELECT';
