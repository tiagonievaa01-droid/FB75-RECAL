# S.I.N. Portal CAR — Sincronização global entre usuários

## Objetivo

Esta atualização centraliza no Supabase o período operacional selecionado, o estado dos cadeados das etapas e os lotes/progresso da Recalendarização. Cada usuário continua com sua própria navegação de tela, mas todos consultam o mesmo estado operacional compartilhado.

## Arquivos incluídos

- `app.py`
- `fluxo_sequencial.py`
- `historico_central.py`
- `validacao_recalendarizacao_page.py`
- `Recalendarizacao_SIN.html`
- `pages/3_Validacao_Baixa_FBL3N_FBL5N.py`
- `portal_sync_component/index.html` (novo componente de atualização global)
- `recalendarizacao_component/index.html` (ponte segura entre HTML e Supabase)
- `supabase/historico_central.sql` (tabelas e permissões do histórico, fluxo global e lotes)

## Instalação

1. Faça backup/branch do projeto publicado.
2. Extraia o ZIP na raiz do projeto, preservando os caminhos e substituindo somente os arquivos listados.
3. No Supabase, execute o conteúdo atualizado de `supabase/historico_central.sql` uma vez no SQL Editor. O script usa `CREATE TABLE IF NOT EXISTS` e pode ser reaplicado para completar as tabelas adicionadas.
4. No ambiente de servidor do Streamlit, confirme `SUPABASE_URL` e uma chave privada de servidor em `SUPABASE_SERVICE_ROLE_KEY` ou em `st.secrets["supabase"]["service_role_key"]`. A service role key deve permanecer somente nos Secrets do servidor; nunca no HTML, JavaScript ou repositório.
5. Faça deploy/reinicie o portal.

## O que muda

- Os cadeados passam a usar exclusivamente o estado persistido no Supabase; o estado de `st.session_state` não libera etapas individualmente.
- Estados ausentes na nova tabela são reconstruídos apenas a partir de eventos históricos persistidos. Um registro explícito `concluida = false` sempre prevalece e não é reaberto por eventos antigos.
- O período ativo é compartilhado entre as sessões. A seleção de semana feita nas páginas de montagem/check atualiza o período global.
- Cada sessão atualiza a interface/menu a cada 10 segundos para refletir mudanças feitas por outro usuário.
- Os lotes da Recalendarização são lidos e gravados no Supabase pelo servidor. A tela consulta alterações de outros usuários a cada 2,5 segundos.
- Registros locais antigos da Recalendarização (`localStorage` do navegador) são migrados para o Supabase quando o usuário abre essa página naquele mesmo navegador.
- A identidade do executor na Recalendarização vem do e-mail autenticado no portal, não de um valor antigo salvo localmente.

## Homologação recomendada

1. Abrir o portal em dois navegadores/sessões diferentes: uma com Tiago e outra com Vitor.
2. Selecionar a mesma semana e confirmar que ambos veem os mesmos cadeados e status no menu, com atualização automática em até 10 segundos.
3. Na Recalendarização, abrir o navegador onde os lotes antigos foram criados e aguardar a migração; confirmar que o indicador mostra `sincronizado entre usuários`.
4. Abrir a Recalendarização na outra sessão e conferir que os mesmos lotes, linhas e progresso aparecem (atualização aproximada de 2,5 segundos).
5. Confirmar que uma conclusão/reabertura feita por um usuário é refletida no menu e na página do outro usuário.

## Limites e segurança

- O estado operacional, os cadeados, o período global e os lotes da Recalendarização ficam compartilhados. A navegação (qual página cada pessoa mantém aberta) continua independente por sessão.
- Arquivos temporários carregados em widgets de upload de outras páginas continuam obedecendo aos mecanismos de recuperação/histórico já existentes; esta atualização não transforma todos os uploads de todas as etapas em um único navegador remoto compartilhado.
- A seleção do período é global: quando um usuário muda a semana operacional, a nova semana passa a ser a referência comum para os demais.
- Se o Supabase não estiver acessível ou o SQL/credencial privada não estiver configurado, as etapas protegidas permanecem bloqueadas para todos. Isso é intencional para impedir que uma sessão libere uma etapa sem que as outras possam verificar o mesmo estado.
- Eventos antigos só recuperam uma conclusão quando existe evidência persistida. Uma marcação que existia exclusivamente na memória de uma sessão antiga, sem evento/snapshot no banco, não pode ser recuperada com segurança por este patch.
- A sincronização não substitui a homologação operacional. Streamlit/Supabase reais e SAP devem ser testados no ambiente publicado; não foi executada transação SAP nesta atualização.
