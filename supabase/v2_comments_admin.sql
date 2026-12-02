-- COMMENT ADMIN (Supabase SQL Editor). Run each block on its own: paste it, then press Run.

-- 1. LOOK at all comments
select id, created_at, province, ballot_type, status, comment from public.protest_comments order by id;

-- 2. DELETE only the test comments made by the vote simulator
--    (first run the select to see them, then the delete)
select id, province, comment from public.protest_comments where comment = 'Test protest comment from the vote simulator.';
delete from public.protest_comments where comment = 'Test protest comment from the vote simulator.';

-- 3. DELETE ALL comments (only to clear test data; this cannot be undone)
-- delete from public.protest_comments;

-- 4. TAKE ONE COMMENT DOWN without deleting it (it stops showing on the dashboard)
-- update public.protest_comments set status = 'rejected' where id = 3;

-- 5. BRING IT BACK
-- update public.protest_comments set status = 'approved' where id = 3;
