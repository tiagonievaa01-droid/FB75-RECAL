# Estrutura e responsabilidade dos arquivos — S.I.N. Portal CAR

Este documento é o índice para localizar cada parte do projeto. Os caminhos de execução foram mantidos para evitar regressões.

## 1. Entrada e páginas

- `app.py` — ponto de entrada principal; autenticação e declaração das páginas.
- `pages/2_Conciliacao_Multi_Base.py` — interface de Validação Equals / conciliação multi-base.
- `pages/3_Validacao_Baixa_FBL3N_FBL5N.py` — interface de validação de baixas SAP.
- `Validacao_SAP_X_ADQ.py` — interface de validação SAP x adquirentes.
- `baixa_recebimento_page.py` — interface da baixa de recebimentos.
- `extratos_cartoes_page.py` — interface de extratos de cartões.
- `fb75_page.py` e `relatorio_fb75_sin.py` — execução e relatórios FB75.
- `validacao_recalendarizacao_page.py` e `Recalendarizacao_SIN.html` — etapa de Recalendarização.
- `provisao_tarifas_cartao_page.py` e `Provisao_Tarifas_SIN.html` — provisão de tarifas.
- `indicador_semanal.py` — painel de semanas, fechamentos e aprovações.

## 2. Autenticação, aparência e integrações

- `auth_supabase.py` — autenticação usada pelo `app.py`.
- `auth_supabase_corrigido.py` — variante legada mantida no repositório; não é a importação ativa identificada no `app.py`.
- `tema_sin.py` — identidade visual e logos.
- `componentes_portal.py` — registro dos componentes Streamlit compartilhados.
- `sharepoint_oauth_delegado.py` — integração OAuth Microsoft/SharePoint (opcional para o fluxo local de evidências).
- `sincronizacao_global.py` — monitor e sincronização de estado entre páginas.
- `portal_sync_component/` e `recalendarizacao_component/` — código HTML/JS dos componentes customizados.

## 3. Motores e regras de negócio

- `tratamento_divergencias.py` — tratamento e justificativas de divergências.
- `montagem_incremental.py` — comparação incremental das bases semanais.
- `fluxo_sequencial.py` — estado e sequência das etapas.
- `recuperacao_execucao.py` — continuidade e recuperação de execuções.
- `baixa_recebimento_page.py` — módulo de apresentação/execução da baixa de recebimentos.

## 4. Histórico, fechamento e auditoria

- `historico_central.py` — eventos e transações por período.
- `historico_relatorio_semanal.py` — histórico dos relatórios semanais e artefatos.
- `historico_fb75.py` — histórico da página FB75.
- `fechamento_central.py` — fechamento semanal/mensal e pacote de evidências.
- `importacao_historica_semana.py` — recuperação excepcional da Semana 1.
- `evidencias_fbl5n.py` — armazenamento/consulta das evidências FBL5N.
- `indicador_semanal.py` — leitura e apresentação do estado consolidado.

## 5. Pastas de dados e configuração

- `dados_historicos/IMPORTACAO_SEMANA_1.zip` — pacote de origem para a exceção histórica da Semana 1. Contém dados financeiros/identificadores; não compartilhar publicamente.
- `supabase/` — scripts SQL versionados; consultar `supabase/README.md`.
- `manuais/` — manual Equals disponibilizado pela página de instruções.
- `.streamlit/config.toml` — tema/configuração sem credenciais.
- `.streamlit/secrets.toml.example` — modelo ilustrativo; não contém segredo válido.
- `.devcontainer/` — ambiente Codespaces/devcontainer.

## 6. Organização documental

- `docs/alteracoes/` — registros das alterações e correções anteriores.
- `docs/guias_operacionais/` — instalação, atualização e instruções de uso.
- `docs/arquitetura/` — fluxo sequencial e visão de integração.
- `docs/validacoes/` — relatórios de conferência de dados e adquirentes.
- `docs/seguranca/` — orientações de segurança e secrets.
- `docs/origem/` — identificação do checkpoint de origem.
- `docs/identidade_visual/` — manual de marca.

## 7. Ferramentas auxiliares

- `tools/test_supabase_connection.py` — teste de conectividade REST com Supabase, sem imprimir a chave nem dados da tabela. Execute da raiz: `python tools/test_supabase_connection.py`.

## 8. Itens deliberadamente não movidos

Os módulos Python, arquivos HTML usados em runtime, logos e vídeos continuam na raiz. Os módulos usam imports absolutos (`from modulo import ...`), `Path(__file__).parent`, nome de arquivo literal ou `page_icon` relativo. Mover esses arquivos sem uma migração de imports e caminhos poderia derrubar páginas. `pages/` também permanece no local exigido pelo roteamento do Streamlit.
