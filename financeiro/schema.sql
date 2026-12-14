-- Amora Financeiro
-- Execute este script uma vez no Supabase > SQL Editor.
-- O app usa a chave service_role somente no servidor Streamlit.
-- Nunca coloque essa chave no código-fonte ou em arquivos públicos.

create table if not exists public.movimentacoes (
    id uuid primary key default gen_random_uuid(),
    data date not null,
    tipo text not null check (tipo in ('Receita', 'Despesa', 'Transferência')),
    unidade text not null check (unidade in ('Amora', 'Família', 'Transferência')),
    descricao text not null,
    categoria text,
    valor numeric(14,2) not null check (valor > 0),
    status text not null,
    titular_conta text,
    conta_nome text,
    contraparte text,
    origem_unidade text,
    destino_unidade text,
    conta_origem text,
    conta_destino text,
    observacoes text,
    comprovante_path text,
    excluido boolean not null default false,
    created_at timestamptz not null default now()
);

create index if not exists movimentacoes_data_idx
    on public.movimentacoes (data desc);

create index if not exists movimentacoes_unidade_tipo_idx
    on public.movimentacoes (unidade, tipo);

alter table public.movimentacoes enable row level security;

-- Bucket privado para comprovantes (PDF, JPG, PNG e WEBP).
insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
values (
    'comprovantes',
    'comprovantes',
    false,
    15728640,
    array['application/pdf', 'image/jpeg', 'image/png', 'image/webp']
)
on conflict (id) do update
set public = false,
    file_size_limit = 15728640,
    allowed_mime_types = excluded.allowed_mime_types;
