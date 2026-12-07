-- Shows 10 test IDs that ARE approved for a special vote (and have not voted yet). Changes nothing.
-- These CAN vote while special votes are open. Use 9b_SHOW_NOT_APPROVED_TEST_IDS.sql for IDs that are refused.
select 'APPROVED' as list, r.id_number, r.full_name, r.province
from public.special_voters s
join public.mock_registry r on r.id_number = s.id_number
where not exists (select 1 from public.token_issuance t where t.id_number = r.id_number)
order by r.id_number
limit 10;
