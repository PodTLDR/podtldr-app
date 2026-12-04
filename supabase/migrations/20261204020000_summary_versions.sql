-- Shared summaries become versions, keyed by the language they are written in.
--
-- item_summaries now holds any number of versions per item and language: one per
-- contributor. Exactly one version per item and language is the default, and the
-- default is what other users receive. The first version saved is the default.
-- Later versions are kept but not handed out until an audit, done by hand, makes
-- one of them the default with set_default_summary().
--
-- A user receives a shared summary only in their own summary language.
-- The language key is the primary subtag in lower case ("en", "zh"), so
-- "zh-Hans" and "zh-TW" share one default.

alter table public.item_summaries drop constraint item_summaries_pkey;
alter table public.item_summaries
  add column id         uuid primary key default gen_random_uuid(),
  add column language   text not null default 'en' check (language ~ '^[a-z]{2,3}$'),
  add column is_default boolean not null default false;
-- Rows from before this change were the only summary of their item.
update public.item_summaries set is_default = true;
alter table public.item_summaries alter column language drop default;

create unique index item_summaries_default_idx     on public.item_summaries (item_id, language) where is_default;
create unique index item_summaries_contributor_idx on public.item_summaries (item_id, language, contributed_by);

-- ---------------------------------------------------------------- functions only the server calls

-- Store p_user's version for an item and language. A user has one version per
-- item and language; saving again replaces their own version and nobody else's.
-- The version becomes the default only when the item has none in that language.
-- Returns true when p_user's version is the default after the call.
drop function public.share_summary(uuid, jsonb, uuid);
create function public.share_summary(p_item_id uuid, p_language text, p_summary jsonb, p_user uuid)
returns boolean language plpgsql set search_path = '' as $$
declare
  v_default boolean;
begin
  if p_user is null then
    return false;
  end if;
  for attempt in 1..2 loop
    begin
      insert into public.item_summaries (item_id, language, summary, contributed_by, is_default)
      values (p_item_id, p_language, p_summary, p_user,
              not exists (select 1 from public.item_summaries s
                           where s.item_id = p_item_id and s.language = p_language and s.is_default))
      on conflict (item_id, language, contributed_by) do update set summary = excluded.summary
      returning is_default into v_default;
      return v_default;
    exception when unique_violation then
      -- Another first version for this item and language landed at the same moment.
      -- Try once more; this time a default exists, so this version is stored without it.
      null;
    end;
  end loop;
  return false;
end $$;

-- Remove p_user's versions of an item, in every language. Where that removes the
-- default, the oldest remaining version takes its place so reuse keeps working.
-- Copies that other users already received are theirs and are not touched.
create function public.withdraw_summary(p_item_id uuid, p_user uuid)
returns integer language plpgsql set search_path = '' as $$
declare
  v_count integer;
begin
  delete from public.item_summaries s where s.item_id = p_item_id and s.contributed_by = p_user;
  get diagnostics v_count = row_count;
  update public.item_summaries s set is_default = true
   where s.id in (
     select distinct on (o.language) o.id from public.item_summaries o
      where o.item_id = p_item_id
        and not exists (select 1 from public.item_summaries d
                         where d.item_id = o.item_id and d.language = o.language and d.is_default)
      order by o.language, o.created_at, o.id);
  return v_count;
end $$;

-- For the audit: make one version the default for its item and language.
--   select public.set_default_summary('<version id>');
create function public.set_default_summary(p_id uuid)
returns setof public.item_summaries language plpgsql set search_path = '' as $$
declare
  v_row public.item_summaries;
begin
  select * into v_row from public.item_summaries s where s.id = p_id for update;
  if not found then
    return;
  end if;
  update public.item_summaries s set is_default = false
   where s.item_id = v_row.item_id and s.language = v_row.language and s.is_default and s.id <> p_id;
  return query update public.item_summaries s set is_default = true where s.id = p_id returning s.*;
end $$;

revoke all on function public.share_summary(uuid, text, jsonb, uuid) from public, anon, authenticated;
revoke all on function public.withdraw_summary(uuid, uuid)           from public, anon, authenticated;
revoke all on function public.set_default_summary(uuid)              from public, anon, authenticated;
grant execute on function public.share_summary(uuid, text, jsonb, uuid) to service_role;
grant execute on function public.withdraw_summary(uuid, uuid)           to service_role;
grant execute on function public.set_default_summary(uuid)              to service_role;
