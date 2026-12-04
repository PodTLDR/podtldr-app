-- Two fixes to the shared-summary rules.
--
-- 1. The default version can no longer be rewritten by its own contributor.
--    Before, saving again replaced the text of the caller's version and kept
--    is_default, so whoever held the default could swap in new text after other
--    users (and an audit) had come to rely on it. Now, when the default's
--    contributor saves different text, their version keeps the new text but
--    stops being the default, and the oldest other version in that language
--    takes its place. With no other version, the language has no default until
--    set_default_summary() picks one or another contributor saves one.
--    Saving the same text again changes nothing.
--
-- 2. enqueue with p_resummarize opts out of reuse for that request only.
--    Before, reuse_shared was ANDed on every requeue, so one resummarize turned
--    reuse off for the entry until it was deleted.

-- ---------------------------------------------------------------- functions only the server calls

create or replace function public.share_summary(p_item_id uuid, p_language text, p_summary jsonb, p_user uuid)
returns boolean language plpgsql set search_path = '' as $$
declare
  v_row public.item_summaries;
  v_default boolean;
begin
  if p_user is null then
    return false;
  end if;
  for attempt in 1..2 loop
    select * into v_row from public.item_summaries s
     where s.item_id = p_item_id and s.language = p_language and s.contributed_by = p_user
       for update;
    if found then
      if v_row.summary = p_summary then
        return v_row.is_default;
      end if;
      update public.item_summaries s set summary = p_summary, is_default = false where s.id = v_row.id;
      if v_row.is_default then
        update public.item_summaries s set is_default = true
         where s.id = (select o.id from public.item_summaries o
                        where o.item_id = p_item_id and o.language = p_language and o.id <> v_row.id
                        order by o.created_at, o.id
                        limit 1);
      end if;
      return false;
    end if;
    begin
      insert into public.item_summaries (item_id, language, summary, contributed_by, is_default)
      values (p_item_id, p_language, p_summary, p_user,
              not exists (select 1 from public.item_summaries s
                           where s.item_id = p_item_id and s.language = p_language and s.is_default))
      returning is_default into v_default;
      return v_default;
    exception when unique_violation then
      -- Another version landed at the same moment: either this user's own (the
      -- next pass updates it) or another first version (the next pass inserts
      -- this one without the default).
      null;
    end;
  end loop;
  return false;
end $$;
revoke all on function public.share_summary(uuid, text, jsonb, uuid) from public, anon, authenticated;
grant execute on function public.share_summary(uuid, text, jsonb, uuid) to service_role;

-- ---------------------------------------------------------------- functions the user calls

create or replace function public.enqueue_entry(p_item_id uuid, p_origin text, p_resummarize boolean default false)
returns jsonb language plpgsql set search_path = '' as $$
declare
  v_uid uuid := (select auth.uid());
  v_row public.library_entries;
  v_outcome text;
begin
  insert into public.library_entries (item_id, origin, reuse_shared)
  values (p_item_id, p_origin, not coalesce(p_resummarize, false))
  on conflict (user_id, item_id) do nothing
  returning * into v_row;

  if found then
    v_outcome := 'queued';
  else
    update public.library_entries e
       set state = 'queued', error = null, failed_at = null, claimed_at = null,
           lease_expires_at = null, requested_at = now(),
           reuse_shared = not coalesce(p_resummarize, false)
     where e.user_id = v_uid and e.item_id = p_item_id
       and (e.state = 'failed'
            or (e.state = 'done' and p_resummarize)
            or (e.state = 'processing' and e.lease_expires_at < now()))
    returning * into v_row;
    if found then
      v_outcome := 'requeued';
    else
      select * into v_row from public.library_entries e where e.user_id = v_uid and e.item_id = p_item_id;
      v_outcome := 'already_' || v_row.state;
    end if;
  end if;
  return jsonb_build_object('outcome', v_outcome, 'entry', to_jsonb(v_row));
end $$;
