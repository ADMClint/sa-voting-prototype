-- Changes the status of a dispute, or hides it. *** EDIT the municipality code first (the line marked <-- CHANGE). ***
-- Run ONE of the two blocks below (select just that block, then Run), not both.

-- A) mark it resolved
update public.contested_areas set status = 'resolved' where municipality_code = 'JHB' and visible;   -- <-- CHANGE the code

-- B) hide it from the dashboard completely
-- update public.contested_areas set visible = false where municipality_code = 'JHB';   -- <-- CHANGE the code
