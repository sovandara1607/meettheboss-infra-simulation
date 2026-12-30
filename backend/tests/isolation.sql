\set ON_ERROR_STOP on
SELECT id a FROM tenants WHERE name='Paragon Demo University' LIMIT 1 \gset
SELECT id b FROM tenants WHERE name='Government Demo Institution' LIMIT 1 \gset
SELECT user_id outsider FROM memberships WHERE tenant_id=:'b' LIMIT 1 \gset
SET ROLE mtb_runtime;
SELECT current_user,rolsuper,rolbypassrls FROM pg_roles WHERE rolname=current_user;
BEGIN;
SELECT set_config('mtb.tenant',:'a',true);
SELECT 1/(count(*)>=100 AND bool_and(tenant_id=scope()))::int FROM meetings;
SELECT set_config('lab.outsider',:'outsider',true);
SELECT set_config('lab.other',:'b',true);
DO $$
BEGIN
 IF EXISTS(SELECT FROM meetings WHERE tenant_id=current_setting('lab.other')::uuid) THEN RAISE EXCEPTION 'foreign read'; END IF;
 UPDATE meetings SET status='cancelled' WHERE tenant_id=current_setting('lab.other')::uuid;
 IF FOUND THEN RAISE EXCEPTION 'foreign write'; END IF;
 BEGIN
 INSERT INTO notifications(tenant_id,message) VALUES(current_setting('lab.other')::uuid,'denied');
 RAISE EXCEPTION 'RLS insert allowed';
 EXCEPTION WHEN insufficient_privilege THEN NULL; END;
 BEGIN
 INSERT INTO meeting_participants SELECT scope(),id,current_setting('lab.outsider')::uuid FROM meetings LIMIT 1;
 RAISE EXCEPTION 'foreign member accepted';
 EXCEPTION WHEN foreign_key_violation THEN NULL; END;
END $$;
ROLLBACK;
SELECT 1/(count(*)=0)::int FROM meetings;
BEGIN;
SELECT set_config('mtb.tenant',:'b',true);
SELECT 1/(count(*)>=100 AND bool_and(tenant_id=scope()))::int FROM meetings;
COMMIT;
SELECT 1/(count(*)=0)::int FROM meetings;
SELECT 'RLS, composite FK, rollback and commit reuse passed';
