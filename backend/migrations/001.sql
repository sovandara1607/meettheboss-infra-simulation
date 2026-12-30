\set ON_ERROR_STOP on
BEGIN;
CREATE ROLE mtb_runtime LOGIN PASSWORD :'runtime' NOSUPERUSER NOBYPASSRLS;
REVOKE CREATE ON SCHEMA public FROM public;
CREATE EXTENSION pgcrypto;
CREATE TABLE users(id uuid PRIMARY KEY DEFAULT gen_random_uuid(), email text UNIQUE NOT NULL, name text NOT NULL, hash text NOT NULL, admin boolean NOT NULL DEFAULT false);
CREATE TABLE sessions(digest bytea PRIMARY KEY, user_id uuid NOT NULL REFERENCES users, expires timestamptz NOT NULL DEFAULT now()+interval '8 hours');
CREATE TABLE tenants(id uuid PRIMARY KEY DEFAULT gen_random_uuid(), name text NOT NULL, kind text NOT NULL CHECK(kind IN ('University','Government','Company','Other')), active boolean NOT NULL DEFAULT false);
CREATE TABLE roles(tenant_id uuid REFERENCES tenants, role text CHECK(role IN ('owner','assistant','executive','member')), PRIMARY KEY(tenant_id,role));
CREATE TABLE memberships(tenant_id uuid, user_id uuid REFERENCES users, role text NOT NULL, active boolean DEFAULT true NOT NULL, PRIMARY KEY(tenant_id,user_id), FOREIGN KEY(tenant_id,role) REFERENCES roles);
CREATE TABLE workspace_settings(tenant_id uuid PRIMARY KEY REFERENCES tenants, timezone text DEFAULT 'Asia/Phnom_Penh', reminder_minutes int DEFAULT 15);
CREATE TABLE storage_usage(tenant_id uuid PRIMARY KEY REFERENCES tenants, used bigint DEFAULT 0 NOT NULL, quota bigint DEFAULT 10485760 NOT NULL, CHECK(used BETWEEN 0 AND quota));
CREATE TABLE meetings(tenant_id uuid REFERENCES tenants, id uuid DEFAULT gen_random_uuid(), title text NOT NULL CHECK(length(trim(title)) BETWEEN 1 AND 180), description text NOT NULL DEFAULT '', start_time timestamptz NOT NULL, end_time timestamptz NOT NULL, location text NOT NULL DEFAULT '', status text DEFAULT 'scheduled' NOT NULL CHECK(status IN ('scheduled','cancelled')), organizer uuid NOT NULL, PRIMARY KEY(tenant_id,id), FOREIGN KEY(tenant_id,organizer) REFERENCES memberships, UNIQUE(tenant_id,title,start_time), CHECK(end_time>start_time));
CREATE INDEX ON meetings(tenant_id,start_time);
CREATE TABLE meeting_participants(tenant_id uuid, meeting_id uuid, user_id uuid, PRIMARY KEY(tenant_id,meeting_id,user_id), FOREIGN KEY(tenant_id,meeting_id) REFERENCES meetings ON DELETE CASCADE, FOREIGN KEY(tenant_id,user_id) REFERENCES memberships);
CREATE TABLE files(tenant_id uuid, id uuid DEFAULT gen_random_uuid(), meeting_id uuid NOT NULL, name text NOT NULL, size bigint NOT NULL CHECK(size>0), PRIMARY KEY(tenant_id,id), FOREIGN KEY(tenant_id,meeting_id) REFERENCES meetings);
CREATE INDEX ON files(tenant_id,meeting_id);
CREATE TABLE notifications(tenant_id uuid REFERENCES tenants, id bigint GENERATED ALWAYS AS IDENTITY, message text NOT NULL, created timestamptz DEFAULT clock_timestamp(), PRIMARY KEY(tenant_id,id));
CREATE TABLE import_history(tenant_id uuid REFERENCES tenants, created timestamptz DEFAULT now(), accepted int, rejected int, elapsed_ms float8);
CREATE TABLE audit_logs(tenant_id uuid, actor uuid, action text, created timestamptz DEFAULT now(), FOREIGN KEY(tenant_id,actor) REFERENCES memberships);
CREATE INDEX ON memberships(user_id) WHERE active;
CREATE INDEX ON sessions(expires);
CREATE FUNCTION scope() RETURNS uuid LANGUAGE sql STABLE AS $$ SELECT nullif(current_setting('mtb.tenant',true),'')::uuid $$;
CREATE FUNCTION actor() RETURNS uuid LANGUAGE sql STABLE AS $$ SELECT nullif(current_setting('mtb.user',true),'')::uuid $$;
DO $$
DECLARE t text;
BEGIN
 FOREACH t IN ARRAY ARRAY['tenants','roles','memberships','workspace_settings','storage_usage','meetings','meeting_participants','files','notifications','import_history','audit_logs'] LOOP
  EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY',t);
  EXECUTE format('ALTER TABLE %I FORCE ROW LEVEL SECURITY',t);
  EXECUTE format('CREATE POLICY tenant_scope ON %I USING (%I=scope()) WITH CHECK (%I=scope())',t,CASE WHEN t='tenants' THEN 'id' ELSE 'tenant_id' END,CASE WHEN t='tenants' THEN 'id' ELSE 'tenant_id' END);
  EXECUTE format('GRANT SELECT ON %I TO mtb_runtime',t);
 END LOOP;
END $$;
GRANT INSERT ON meetings,meeting_participants,notifications,import_history,audit_logs,files TO mtb_runtime;
GRANT UPDATE(title,description,start_time,end_time,location,status) ON meetings TO mtb_runtime;
GRANT UPDATE(used) ON storage_usage TO mtb_runtime;
GRANT DELETE ON files,meeting_participants TO mtb_runtime;

-- Only these fixed operations need a global view. The migration owner is the private container administrator.
CREATE FUNCTION provision(org text,kind text,person text,mail text,pw text) RETURNS uuid LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE t uuid; u uuid;
BEGIN
 INSERT INTO tenants(name,kind) VALUES(org,kind) RETURNING id INTO t;
 INSERT INTO users(name,email,hash) VALUES(person,mail,pw) RETURNING id INTO u;
 INSERT INTO roles SELECT t,unnest(ARRAY['owner','assistant','executive','member']);
 INSERT INTO memberships VALUES(t,u,'owner',true);
 INSERT INTO workspace_settings(tenant_id) VALUES(t);
 INSERT INTO storage_usage(tenant_id) VALUES(t);
 UPDATE tenants SET active=true WHERE id=t;
 RETURN t;
END $$;
CREATE FUNCTION credential(mail text) RETURNS TABLE(uid uuid,pw text) LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog,public AS $$ SELECT id,hash FROM users WHERE email=mail $$;
CREATE FUNCTION issue(u uuid,d bytea) RETURNS void LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog,public AS $$ INSERT INTO sessions(user_id,digest) VALUES(u,d) $$;
CREATE FUNCTION identify(d bytea) RETURNS TABLE(uid uuid,person text,platform boolean) LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog,public AS $$ SELECT u.id,u.name,u.admin FROM sessions s JOIN users u ON u.id=s.user_id WHERE s.digest=d AND s.expires>now() $$;
CREATE FUNCTION revoke_session(d bytea) RETURNS void LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog,public AS $$ DELETE FROM sessions WHERE digest=d $$;
CREATE FUNCTION spaces() RETURNS TABLE(id uuid,name text,role text) LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog,public AS $$ SELECT t.id,t.name,m.role FROM tenants t JOIN memberships m ON t.id=m.tenant_id WHERE m.user_id=actor() AND m.active AND t.active ORDER BY t.name $$;
CREATE FUNCTION directory() RETURNS TABLE(id uuid,name text,email text,role text) LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog,public AS $$ SELECT u.id,u.name,u.email,m.role FROM users u JOIN memberships m ON u.id=m.user_id WHERE m.tenant_id=scope() AND m.active $$;
CREATE FUNCTION enroll(mail text,r text) RETURNS uuid LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE u uuid;
BEGIN
 IF r NOT IN ('assistant','executive','member') OR NOT EXISTS(SELECT FROM memberships WHERE tenant_id=scope() AND user_id=actor() AND active AND role='owner') THEN RAISE EXCEPTION 'owner required'; END IF;
 SELECT id INTO STRICT u FROM users WHERE email=mail AND NOT admin;
 INSERT INTO memberships VALUES(scope(),u,r,true);
 RETURN u;
END $$;
CREATE FUNCTION totals() RETURNS json LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog,public AS $$ SELECT json_build_object('tenants',(SELECT count(*) FROM tenants WHERE active),'meetings',(SELECT count(*) FROM meetings),'bytes',(SELECT sum(used) FROM storage_usage)) WHERE EXISTS(SELECT FROM users WHERE id=actor() AND admin) $$;
REVOKE EXECUTE ON ALL FUNCTIONS IN SCHEMA public FROM public;
GRANT EXECUTE ON FUNCTION scope(),actor(),provision(text,text,text,text,text),credential(text),issue(uuid,bytea),identify(bytea),revoke_session(bytea),spaces(),directory(),enroll(text,text),totals() TO mtb_runtime;
COMMIT;
