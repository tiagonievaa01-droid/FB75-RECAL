-- S.I.N. Portal CAR — autenticação delegada Microsoft Graph por usuário.
-- As tabelas guardam apenas estado OAuth temporário e token cache MSAL criptografado.
-- As imagens continuam sendo enviadas diretamente ao SharePoint.

CREATE TABLE IF NOT EXISTS public.portal_car_sharepoint_oauth_states (
    state_hash TEXT PRIMARY KEY,
    portal_user TEXT NOT NULL,
    auth_flow_enc TEXT NOT NULL,
    redirect_uri TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    expires_at TIMESTAMPTZ NOT NULL
);

CREATE INDEX IF NOT EXISTS ix_portal_car_sharepoint_oauth_states_expira
    ON public.portal_car_sharepoint_oauth_states (expires_at);

CREATE TABLE IF NOT EXISTS public.portal_car_sharepoint_tokens (
    portal_user TEXT PRIMARY KEY,
    microsoft_user_id TEXT NOT NULL,
    microsoft_email TEXT NOT NULL,
    display_name TEXT NOT NULL DEFAULT '',
    token_cache_enc TEXT NOT NULL,
    scopes TEXT[] NOT NULL DEFAULT ARRAY[]::TEXT[],
    connected_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

ALTER TABLE public.portal_car_sharepoint_oauth_states ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.portal_car_sharepoint_tokens ENABLE ROW LEVEL SECURITY;

REVOKE ALL ON TABLE public.portal_car_sharepoint_oauth_states FROM anon, authenticated;
REVOKE ALL ON TABLE public.portal_car_sharepoint_tokens FROM anon, authenticated;
GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE public.portal_car_sharepoint_oauth_states TO service_role;
GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE public.portal_car_sharepoint_tokens TO service_role;

COMMENT ON TABLE public.portal_car_sharepoint_oauth_states IS
    'Estados OAuth Microsoft de curta duração; flow MSAL criptografado no servidor.';
COMMENT ON TABLE public.portal_car_sharepoint_tokens IS
    'Token cache MSAL criptografado por usuário do Portal CAR; somente service_role acessa.';

-- Verificação final: ambas as tabelas devem aparecer com RLS habilitado.
SELECT tablename, rowsecurity AS rls_habilitado
FROM pg_tables
WHERE schemaname = 'public'
  AND tablename IN (
      'portal_car_sharepoint_oauth_states',
      'portal_car_sharepoint_tokens'
  )
ORDER BY tablename;
