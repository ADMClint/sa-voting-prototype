-- B) NOT approved for a special vote (not voted yet, normal active voters): these are REFUSED while special votes are open,
--    and can vote normally on election day. Changes nothing.
select 'NOT APPROVED' as list, r.id_number, r.full_name, r.province
from public.mock_registry r
where r.voter_status = 'active'
  and not exists (select 1 from public.special_voters s where s.id_number = r.id_number)
  and not exists (select 1 from public.token_issuance t where t.id_number = r.id_number)
order by md5(r.id_number)
limit 10;
