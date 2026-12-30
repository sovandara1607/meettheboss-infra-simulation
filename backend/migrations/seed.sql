\set ON_ERROR_STOP on
BEGIN;
SELECT set_config('lab.pw', :'demo', true);
DO $$
DECLARE i int; n int; j int; t uuid; o uuid; m uuid; letter text; pw text; org text;
BEGIN
 IF EXISTS(SELECT FROM users WHERE email='admin@lab.test') THEN RETURN; END IF;
 pw:=crypt(current_setting('lab.pw'),gen_salt('bf',10));
 INSERT INTO users(email,name,hash,admin) VALUES('admin@lab.test','Lab administrator',pw,true);
 FOR i IN 1..3 LOOP
  letter:=(ARRAY['a','b','c'])[i];
  org:=(ARRAY['Paragon Demo University','Government Demo Institution','Private Demo Company'])[i];
  t:=provision(org,(ARRAY['University','Government','Company'])[i],upper(letter)||' Owner','owner@'||letter||'.test',pw);
  SELECT user_id INTO o FROM memberships WHERE tenant_id=t;
  FOR n IN 1..9 LOOP
   WITH u AS (INSERT INTO users(email,name,hash) VALUES('user'||n||'@'||letter||'.test',upper(letter)||' Colleague '||n,pw) RETURNING id)
   INSERT INTO memberships SELECT t,id,CASE WHEN n<3 THEN 'assistant' WHEN n<5 THEN 'executive' ELSE 'member' END,true FROM u;
  END LOOP;
  FOR j IN 1..100 LOOP
   INSERT INTO meetings(tenant_id,title,start_time,end_time,location,organizer,status) VALUES(t,org||' review '||j,now()+(j-50)*interval '1 day',now()+(j-50)*interval '1 day'+interval '45 minutes','Room '||(1+j%8),o,CASE WHEN j%11=0 THEN 'cancelled' ELSE 'scheduled' END) RETURNING id INTO m;
   INSERT INTO meeting_participants SELECT t,m,user_id FROM memberships WHERE tenant_id=t ORDER BY user_id LIMIT 2+j%5;
   IF j<=3 THEN INSERT INTO notifications(tenant_id,message) VALUES(t,org||' scheduled review '||j); END IF;
  END LOOP;
 END LOOP;
END $$;
COMMIT;
