# Scripts SQL do Supabase — S.I.N. Portal CAR

Esta pasta concentra os scripts SQL do projeto. Leia cada script antes de executar; não execute todos automaticamente.

| Arquivo | Objetivo |
|---|---|
| `historico_central.sql` | Estrutura do histórico central de eventos/transações. |
| `historico_relatorio_semanal.sql` | Persistência do relatório semanal e artefatos relacionados. |
| `historico_validacoes_fb75.sql` | Persistência das validações FB75. |
| `recuperacao_execucoes.sql` | Estruturas de recuperação de execução e Storage privado. |
| `portal_car_sharepoint_oauth.sql` | Estruturas auxiliares da integração OAuth Microsoft. |
| `usuarios_fb75_security.sql` | Segurança da tabela de usuários FB75. |
| `RECUPERAR_LIBERACOES_SEMANA_2_2026-12-07_a_2026-12-13.sql` | Script específico de recuperação da Semana 2; não executar em outro período. |

**Cuidados:** execute somente scripts ainda não aplicados no ambiente correto. Para scripts de recuperação, confira o período, as operações `INSERT/UPDATE/DELETE` e faça backup conforme o procedimento interno antes de executar. Este repositório não substitui o histórico de migrações do banco.
