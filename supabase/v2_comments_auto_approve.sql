-- Run once in the Supabase SQL Editor (project sa-voting-test).
-- 1. New comments are approved by default.
alter table public.protest_comments alter column status set default 'approved';
-- 2. Approve everything that is waiting now, except comments that look like personal details.
update public.protest_comments
   set status = 'approved'
 where status = 'pending'
   and comment !~ '\d[\d\s().-]{5,}\d'
   and comment !~ '[^\s@]+@[^\s@]+\.[^\s@]+'
   and comment !~* '(https?://|www\.)';
-- Look at the result:
select id, province, status, comment from public.protest_comments order by id;
-- To take a comment down later:
--   update public.protest_comments set status = 'rejected' where id = 3;
