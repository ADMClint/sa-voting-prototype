-- Marks a municipality as CONTESTED (under dispute) on the dashboard's Status board.
-- *** EDIT the three lines marked <-- CHANGE first. *** Find the municipality code by searching the area on the dashboard map.
-- ballot: 0 = provincial, 1 = national, 2 = both.   status: under_review | re_vote_ordered | resolved
-- Supabase SQL Editor: New query, paste, Run.
insert into public.contested_areas (municipality_code, ballot, status, note) values
  ('JHB',            -- <-- CHANGE the municipality code
   2,               -- <-- CHANGE the ballot (0, 1 or 2)
   'under_review',
   'Objection lodged. Under review.');   -- <-- CHANGE the public note
select municipality_code, ballot, status, note from public.contested_areas order by id desc limit 5;
