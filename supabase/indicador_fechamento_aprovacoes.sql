-- S.I.N. Portal CAR - Fechamentos semanais e mensais com aprovação sequencial.
-- Executar uma vez no Supabase SQL Editor com Run normal.

create table if not exists public.portal_car_fechamentos (
    id uuid primary key default gen_random_uuid(),
    tipo text not null check (tipo in ('semanal', 'mensal')),
    ano_ref integer not null,
    mes_ref integer not null check (mes_ref between 1 and 12),
    semana_ref integer null check (semana_ref is null or semana_ref between 1 and 5),
    periodo_inicio date not null,
    periodo_fim date not null,
    versao integer not null default 1 check (versao > 0),
    hash_dados text not null,
    pdf_hash text not null,
    storage_path text not null,
    status text not null default 'aguardando_assinaturas'
        check (status in ('aguardando_assinaturas', 'em_aprovacao', 'aprovado')),
    proxima_etapa text,
    snapshot jsonb not null default '{}'::jsonb,
    criado_por text not null,
    criado_em timestamptz not null default now(),
    atualizado_em timestamptz not null default now(),
    aprovado_em timestamptz,
    constraint portal_car_fechamentos_periodo_valido check (periodo_fim >= periodo_inicio),
    constraint portal_car_fechamentos_semana_tipo check (
        (tipo = 'semanal' and semana_ref is not null) or
        (tipo = 'mensal' and semana_ref is null)
    ),
    constraint portal_car_fechamentos_versao_unica unique (tipo, periodo_inicio, periodo_fim, versao)
);

create index if not exists idx_portal_car_fechamentos_periodo
    on public.portal_car_fechamentos (tipo, periodo_inicio, periodo_fim, versao desc);

create table if not exists public.portal_car_fechamento_assinaturas (
    id uuid primary key default gen_random_uuid(),
    fechamento_id uuid not null references public.portal_car_fechamentos(id) on delete restrict,
    ordem smallint not null check (ordem between 1 and 3),
    etapa text not null,
    aprovador_email text not null,
    aprovador_nome text not null,
    cargo text not null,
    status text not null default 'aprovada' check (status = 'aprovada'),
    pdf_hash text not null,
    comentario text not null default '',
    assinado_em timestamptz not null default now(),
    criado_em timestamptz not null default now(),
    constraint portal_car_assinatura_ordem_unica unique (fechamento_id, ordem),
    constraint portal_car_assinatura_email_unico unique (fechamento_id, aprovador_email)
);

create index if not exists idx_portal_car_assinaturas_fechamento
    on public.portal_car_fechamento_assinaturas (fechamento_id, ordem);

alter table public.portal_car_fechamentos enable row level security;
alter table public.portal_car_fechamento_assinaturas enable row level security;
revoke all on table public.portal_car_fechamentos from anon, authenticated;
revoke all on table public.portal_car_fechamento_assinaturas from anon, authenticated;
grant all on table public.portal_car_fechamentos to service_role;
grant all on table public.portal_car_fechamento_assinaturas to service_role;

-- Bucket privado para guardar as versões congeladas dos relatórios PDF.
insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
values ('portal-car-fechamentos', 'portal-car-fechamentos', false, 10485760, array['application/pdf'])
on conflict (id) do update set
    public = false,
    file_size_limit = 10485760,
    allowed_mime_types = array['application/pdf'];

-- RPC atômica: valida hash, usuário e ordem, registra assinatura e avança etapa.
create or replace function public.portal_car_registrar_assinatura(
    p_fechamento_id uuid,
    p_etapa text,
    p_email text,
    p_pdf_hash text,
    p_comentario text default ''
) returns jsonb
language plpgsql
security definer
set search_path = public
as $$
declare
    v_f public.portal_car_fechamentos%rowtype;
    v_ordem integer;
    v_email_esperado text;
    v_nome text;
    v_cargo text;
    v_proxima text;
    v_etapa_esperada text;
    v_total integer;
begin
    select * into v_f
      from public.portal_car_fechamentos
     where id = p_fechamento_id
     for update;

    if not found then
        raise exception 'Fechamento não encontrado.';
    end if;
    if v_f.pdf_hash <> p_pdf_hash then
        raise exception 'O hash do PDF não corresponde à versão congelada.';
    end if;
    if v_f.status = 'aprovado' then
        raise exception 'Este fechamento já recebeu todas as aprovações.';
    end if;

    select count(*) into v_total
      from public.portal_car_fechamento_assinaturas
     where fechamento_id = p_fechamento_id and status = 'aprovada';
    v_ordem := v_total + 1;

    if v_f.tipo = 'semanal' then
        if v_ordem = 1 then
            v_email_esperado := 'tiago.nieva@sinimplantsystem.com';
            v_nome := 'Tiago Nieva'; v_cargo := 'Contas a Receber'; v_proxima := 'vitor';
        elsif v_ordem = 2 then
            v_email_esperado := 'vitor.noronha@sinimplantsystem.com';
            v_nome := 'Vitor Noronha'; v_cargo := 'Contas a Receber'; v_proxima := 'andressa';
        elsif v_ordem = 3 then
            v_email_esperado := 'andressa.porto@sinimplantsystem.com';
            v_nome := 'Andressa Porto'; v_cargo := 'Supervisora Contas a Receber'; v_proxima := null;
        else
            raise exception 'A sequência semanal já foi concluída.';
        end if;
    elsif v_f.tipo = 'mensal' then
        if v_ordem <> 1 then
            raise exception 'A aprovação mensal já foi concluída.';
        end if;
        v_email_esperado := 'fernanda.sousa@sinimplantsystem.com';
        v_nome := 'Fernanda Sousa'; v_cargo := 'Gerente Financeiro'; v_proxima := null;
    else
        raise exception 'Tipo de fechamento inválido.';
    end if;

    if lower(trim(coalesce(p_email, ''))) <> v_email_esperado then
        raise exception 'Usuário sem autorização para esta etapa de assinatura.';
    end if;
    v_etapa_esperada := case
        when v_f.tipo = 'mensal' then 'fernanda'
        when v_ordem = 1 then 'tiago'
        when v_ordem = 2 then 'vitor'
        when v_ordem = 3 then 'andressa'
        else null
    end;
    if v_etapa_esperada is null or p_etapa is distinct from v_etapa_esperada then
        raise exception 'A etapa de assinatura informada não corresponde à próxima etapa.';
    end if;

    insert into public.portal_car_fechamento_assinaturas (
        fechamento_id, ordem, etapa, aprovador_email, aprovador_nome, cargo,
        status, pdf_hash, comentario
    ) values (
        p_fechamento_id, v_ordem, p_etapa, v_email_esperado, v_nome, v_cargo,
        'aprovada', p_pdf_hash, coalesce(p_comentario, '')
    );

    update public.portal_car_fechamentos
       set status = case
               when v_f.tipo = 'mensal' or v_ordem = 3 then 'aprovado'
               else 'em_aprovacao'
           end,
           proxima_etapa = v_proxima,
           atualizado_em = now(),
           aprovado_em = case when v_f.tipo = 'mensal' or v_ordem = 3 then now() else null end
     where id = p_fechamento_id;

    return jsonb_build_object(
        'ok', true,
        'ordem', v_ordem,
        'aprovador', v_nome,
        'cargo', v_cargo,
        'status', case when v_f.tipo = 'mensal' or v_ordem = 3 then 'aprovado' else 'em_aprovacao' end,
        'proxima_etapa', v_proxima
    );
end;
$$;

revoke all on function public.portal_car_registrar_assinatura(uuid, text, text, text, text) from public, anon, authenticated;
grant execute on function public.portal_car_registrar_assinatura(uuid, text, text, text, text) to service_role;

-- Conferência rápida esperada: 2 tabelas e bucket privado criados.
select table_name
from information_schema.tables
where table_schema = 'public'
  and table_name in ('portal_car_fechamentos', 'portal_car_fechamento_assinaturas')
order by table_name;

select id, name, public
from storage.buckets
where id = 'portal-car-fechamentos';
