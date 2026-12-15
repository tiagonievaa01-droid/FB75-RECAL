-- Continuidade operacional do S.I.N. Portal CAR
-- Execute uma única vez no Supabase > SQL Editor.
-- O acesso é exclusivo do servidor Streamlit usando service_role/service key.

create table if not exists public.portal_car_execucoes (
    execucao_id uuid primary key default gen_random_uuid(),
    usuario text not null,
    status text not null default 'em_andamento',
    etapa_atual text not null default 'montar_dados',
    estado jsonb not null default '{}'::jsonb,
    arquivos jsonb not null default '{}'::jsonb,
    artefatos jsonb not null default '{}'::jsonb,
    criado_em timestamptz not null default now(),
    atualizado_em timestamptz not null default now(),
    constraint portal_car_execucoes_status_valido
        check (status in ('em_andamento', 'concluida', 'abandonada'))
);

create index if not exists idx_portal_car_execucoes_usuario_status_data
    on public.portal_car_execucoes (usuario, status, atualizado_em desc);

alter table public.portal_car_execucoes enable row level security;
revoke all on table public.portal_car_execucoes from anon, authenticated;
grant all on table public.portal_car_execucoes to service_role;

insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
values (
    'portal-car-recuperacao',
    'portal-car-recuperacao',
    false,
    209715200,
    null
)
on conflict (id) do update set
    public = false,
    file_size_limit = 209715200,
    allowed_mime_types = null;

-- As políticas de Storage não concedem acesso direto ao navegador.
-- Upload/download são feitos pelo backend com a chave privada do Supabase.
