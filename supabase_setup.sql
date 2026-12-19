-- Run this once in Supabase: SQL Editor > New query > paste > Run.
create table if not exists public.torn_results (
    cache_key     text primary key,                 -- hash of the weapon, player, defender and model version
    model_version text not null,
    result        jsonb not null,
    created_at    timestamptz not null default now()
);

create index if not exists torn_results_model_version_idx on public.torn_results (model_version);

-- Lock the table: with row level security on and no policies, only the secret key (which the app keeps in
-- Streamlit's Secrets, never in the code) can read or write it. The publishable key gets nothing.
alter table public.torn_results enable row level security;
