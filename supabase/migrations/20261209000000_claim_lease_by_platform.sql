-- claim_next_entry picks the lease from the claimed item's platform. A run that
-- transcribes podcasts on its own computer (slow) holds podcast episodes longer
-- (p_podcast_lease_seconds) while videos keep the ordinary lease, so a run that
-- dies mid-video does not hold it for an hour. The run cannot pick the lease
-- itself: it only learns what it claimed from the answer.

drop function public.claim_next_entry(integer);

create function public.claim_next_entry(
  p_lease_seconds integer default 900,
  p_podcast_lease_seconds integer default null
)
returns setof public.library_entries language sql set search_path = '' as $$
  update public.library_entries e
     set state = 'processing',
         claimed_at = now(),
         lease_expires_at = now() + make_interval(secs => greatest(30, least(coalesce(
           case when i.platform = 'podcast' then p_podcast_lease_seconds end,
           p_lease_seconds, 900), 3600))),
         attempts = e.attempts + 1,
         error = null,
         failed_at = null
    from public.items i
   where i.id = e.item_id
     and e.id = (
     select c.id from public.library_entries c
      where c.user_id = (select auth.uid())
        and (c.state = 'queued' or (c.state = 'processing' and c.lease_expires_at < now()))
      order by c.requested_at, c.id
      for update skip locked
      limit 1)
  returning e.*;
$$;

revoke execute on function public.claim_next_entry(integer, integer) from public, anon;
grant execute on function public.claim_next_entry(integer, integer) to authenticated;
