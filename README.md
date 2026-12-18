# S.I.N. Portal CAR — Automação de Cartões

Portal interno de conciliação de recebíveis, validação de adquirentes, rotinas SAP e histórico semanal.

## Iniciar o portal

```bash
pip install -r requirements.txt
streamlit run app.py
```

Configure os segredos localmente em `.streamlit/secrets.toml` usando `.streamlit/secrets.toml.example` como referência. **Nunca publique `secrets.toml`, tokens, chaves privadas ou credenciais.**

## Mapa do repositório

| Local | Responsabilidade |
|---|---|
| `app.py` | Entrada principal, autenticação e roteamento do portal. |
| `pages/` | Páginas multipágina descobertas/registradas pelo Streamlit. Não renomear nem mover sem revisar o roteamento. |
| `supabase/` | Scripts SQL de tabelas, buckets, políticas e recuperação. Leia o README dessa pasta antes de executar qualquer SQL. |
| `dados_historicos/` | Pacotes históricos usados pela rotina de importação retroativa. Contém dados operacionais; mantenha o repositório privado e restrinja acesso. |
| `manuais/` | PDFs de apoio carregados diretamente pela aplicação. |
| `docs/` | Guias, instruções, histórico de alterações, validações e documentação de arquitetura. |
| `tools/` | Ferramentas administrativas/diagnósticas que não são páginas do portal. |
| `portal_sync_component/` | Arquivos do componente de sincronização do portal. |
| `recalendarizacao_component/` | Arquivos do componente interativo de Recalendarização. |
| `.streamlit/` | Configuração visual e exemplo de secrets (sem valores reais). |
| `.devcontainer/` | Configuração do ambiente de desenvolvimento. |

## Por que os módulos Python continuam na raiz?

Os módulos Python de execução (`auth_supabase.py`, `historico_central.py`, `fechamento_central.py`, `fluxo_sequencial.py`, páginas e outros) permanecem na raiz intencionalmente nesta organização. O código atual usa imports absolutos como `from historico_central import ...` e caminhos relativos a `__file__` para HTML, logos, vídeos, componentes e arquivos históricos. Movê-los agora exigiria uma refatoração de imports e caminhos em cadeia, com risco de interromper páginas e motores que já funcionam.

A responsabilidade de cada módulo está catalogada em `docs/ESTRUTURA_DO_PROJETO.md`. A migração dos módulos Python para pacotes (`modules/`) deve ser uma etapa própria, com testes de regressão e sem misturá-la à organização documental.

## Regras de segurança e manutenção

1. Não altere motores de conciliação ao reorganizar documentação ou arquivos estáticos.
2. Mantenha `app.py`, `pages/` e os módulos de runtime nos caminhos atuais até uma migração controlada.
3. Faça backup do ZIP anterior antes de publicar uma versão.
4. Nunca coloque `secrets.toml`, `.env`, Client Secret ou chave `service_role` no GitHub.
5. `dados_historicos/` contém informações financeiras e identificadores SAP. Não torne este repositório público. Para maior proteção, planeje mover esse pacote para armazenamento privado e adaptar a rotina de importação em uma alteração separada.
6. Execute apenas os SQLs necessários e aprovados para o ambiente. Não rode scripts de recuperação sem revisar o período e o efeito descrito.

## Documentação

Comece por `docs/ESTRUTURA_DO_PROJETO.md` e depois consulte `docs/guias_operacionais/` ou `docs/alteracoes/` conforme a atividade.
