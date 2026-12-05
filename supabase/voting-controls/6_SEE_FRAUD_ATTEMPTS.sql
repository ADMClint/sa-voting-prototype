-- Lists the attempted-fraud records, newest first. Changes nothing. (Private: only you can see this.)
-- The photo is in the Supabase dashboard: Storage > fraud-evidence > the path shown in photo_path.
select id, created_at at time zone 'Africa/Johannesburg' as sa_time, category, id_number, full_name, province, station, address, photo_path, review_status
from public.fraud_attempts order by id desc;
