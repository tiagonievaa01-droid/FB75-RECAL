# Configuração de acesso interno — FB75-RECAL

## O que esta versão faz

- Login por e-mail corporativo.
- Cadastro somente para e-mails previamente autorizados em `[auth].allowed_emails`.
- Cada funcionário cria sua própria senha; o banco recebe salt e hash PBKDF2-HMAC-SHA256 (600.000 iterações), nunca a senha em texto aberto.
- Acesso bloqueado quando não há lista de e-mails ou configuração Supabase.
- Senhas antigas em SHA-256 são atualizadas para PBKDF2 quando o funcionário realiza login válido.
- Sessão com expiração por inatividade (30 minutos, verificada nas interações do Streamlit).
- Limite simples de cinco tentativas por e-mail em 15 minutos no processo atual do aplicativo.
- CORS e XSRF do Streamlit habilitados; porta 8501 privada no Codespaces.

## 1. Preparar a tabela no Supabase

Este projeto utiliza a tabela privada `public.usuarios_fb75` via API REST do Supabase. Ela deve conter as colunas `usuario` (texto, chave única), `salt` (texto), `senha_hash` (texto) e `atualizado_em` (timestamp com fuso horário).

Se a tabela já existir com essas colunas, não a recrie. No SQL Editor do Supabase, a equipe de TI deve confirmar e aplicar as restrições abaixo:

```sql
ALTER TABLE public.usuarios_fb75 ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON TABLE public.usuarios_fb75 FROM anon, authenticated;
```

A aplicação acessa essa tabela somente pelo servidor Streamlit, usando uma chave privada `service_role` guardada em `st.secrets`. Essa chave tem privilégios elevados: restrinja o acesso ao Codespace e aos mantenedores, nunca a coloque no código, HTML, JavaScript, navegador ou GitHub. A TI deve confirmar que o projeto Supabase e as permissões estão corretos antes de produção.

Se a tabela ainda não existir, a TI poderá criá-la com:

```sql
CREATE TABLE public.usuarios_fb75 (
  usuario text PRIMARY KEY,
  salt text NOT NULL,
  senha_hash text NOT NULL,
  atualizado_em timestamptz NOT NULL DEFAULT now()
);
ALTER TABLE public.usuarios_fb75 ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON TABLE public.usuarios_fb75 FROM anon, authenticated;
```

## 2. Criar o arquivo secrets.toml

1. Dentro de `.streamlit`, copie `secrets.toml.example` e renomeie a cópia para `secrets.toml`.
2. Em `[auth].allowed_emails`, substitua o exemplo pelos e-mails corporativos completos autorizados pela empresa.
3. Em `[supabase]`, informe a URL do projeto e a chave privada `service_role`/secret fornecida pela TI.
4. Não envie `secrets.toml` ao GitHub. O `.gitignore` desta atualização já o exclui.

Exemplo de lista:

```toml
[auth]
allowed_emails = [
  "funcionario1@empresa.com.br",
  "funcionario2@empresa.com.br",
]
```

A lista é uma autorização administrativa por e-mail exato. Não foi configurado um domínio corporativo porque o domínio oficial ainda precisa ser confirmado pela empresa.

## 3. Primeiro acesso dos funcionários

1. O administrador inclui o e-mail em `allowed_emails`.
2. O funcionário abre o portal e escolhe **Criar minha conta de acesso**.
3. Informa o e-mail autorizado e cria uma senha com pelo menos 12 caracteres.
4. O portal grava somente o salt e o hash no Supabase.
5. Nos próximos acessos, usa e-mail e senha.

Importante: esta versão não envia e-mail de confirmação nem link de recuperação. A inclusão na lista é feita pelo administrador. Para confirmar posse do e-mail e oferecer recuperação automática, será necessária uma etapa adicional de integração com Supabase Auth/SMTP ou identidade corporativa aprovada pela TI.

## 4. Iniciar e testar

No terminal, na raiz do projeto:

```bash
streamlit run app.py
```

Testar com uma conta de funcionário autorizada. Confirmar: cadastro, gravação no Supabase, logout, login novamente, alteração de senha e bloqueio de e-mail não autorizado. Testar também uma tentativa de abrir o portal sem as configurações: o sistema deve bloquear, não liberar acesso.

## 5. Atualização segura

- Faça backup do projeto atual antes de copiar os arquivos.
- Não substitua nem apague `.streamlit/secrets.toml` se já contiver credenciais válidas.
- Mantenha a porta 8501 como privada no Codespaces.
- Restrinja quem pode acessar o Codespace e a chave Supabase.
- A lista de e-mails autorizados é dado administrativo: remova os funcionários desligados.
- Solicite à TI validar a configuração do Supabase, rede/VPN, backups, logs e adequação LGPD antes de usar dados reais.
