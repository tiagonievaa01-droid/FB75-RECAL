-- Execute no SQL Editor do projeto Supabase, com aprovação da TI.
-- A tabela é acessada exclusivamente pelo backend Streamlit.
CREATE TABLE IF NOT EXISTS public.usuarios_fb75 (
    usuario text PRIMARY KEY,
    salt text NOT NULL,
    senha_hash text NOT NULL,
    atualizado_em timestamptz NOT NULL DEFAULT now()
);

ALTER TABLE public.usuarios_fb75 ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON TABLE public.usuarios_fb75 FROM anon, authenticated;
GRANT ALL ON TABLE public.usuarios_fb75 TO service_role;
