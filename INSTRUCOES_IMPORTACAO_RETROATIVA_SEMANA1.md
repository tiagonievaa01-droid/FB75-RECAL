# S.I.N. Portal CAR — Importação retroativa da Semana 1

## Objetivo

Recuperar no histórico central a Semana 1 de dezembro de 2026 (01/12/2026 a 06/12/2026), que foi executada e tratada fora do registro histórico do portal.

A funcionalidade **não reexecuta** Equals, Baixa Automática, FB75, Check SAP, Recalendarização ou SAP x ADQ. Ela importa o XLSM tratado, guarda os arquivos de suporte e registra o passo a passo que o operador confirmar como já concluído na época.

## Onde acessar

1. Publique o projeto atualizado.
2. Abra **Indicador Semanal**.
3. Consulte o intervalo de 01/12/2026 a 06/12/2026.
4. No cartão da Semana 1, abra **Importar histórico retroativo da Semana 1**.

## Arquivos exigidos

- XLSM consolidado e tratado da Semana 1, com a aba `Dados_Adquirentes`.
- Relatórios das adquirentes e bases de apoio aplicáveis: Stone, Pagar.me Filiais, GetNet, ControlPay, PayGo, Pagar.me Matriz, Base ID SAP e demais fontes utilizadas.
- Relatório SAP FBL5N.
- Relatório SAP FBL3N.

Evidências de Equals, FB75, Recalendarização, SAP x ADQ, prints e outros comprovantes são opcionais, mas recomendadas para compor o dossiê completo.

## Confirmação das etapas

O XLSM é lido e validado pelo período antes de registrar as transações. As demais etapas só são marcadas como concluídas quando o operador assinala explicitamente os respectivos campos. A sequência é respeitada:

1. Montar Dados Adquirentes — inferida pela leitura e sincronização do XLSM.
2. Validação Equals.
3. Baixa Automática (FBL5N).
4. Lançamento SAP (FB75).
5. Check das Baixas SAP (FBL3N + FBL5N).
6. Fechamento semanal.
7. Recalendarização.
8. Validação SAP x ADQ.

O fechamento semanal não é confirmado se o Check SAP não estiver marcado como concluído. As etapas seguintes também dependem das etapas anteriores.

## Auditoria e armazenamento

- As transações do XLSM são registradas em `portal_car_transacoes` com as proteções de idempotência existentes.
- Os arquivos são armazenados no bucket privado `portal-car-recuperacao`.
- O evento registra o usuário autenticado, data/hora da importação, período de origem, nome/hash dos documentos e etapas confirmadas.
- Os arquivos importados são incluídos no dossiê mensal.
- A importação não altera o período operacional ativo nem substitui o histórico das outras semanas.
- Os horários originais das etapas não são inventados: o portal distingue a data/hora da importação da execução histórica original.

## Pré-requisitos do Supabase

A funcionalidade usa as estruturas existentes do projeto, sem criar tabela nova. O servidor precisa ter configurada a chave privada `service_role_key` e o bucket privado `portal-car-recuperacao`, provisionado pelo script `supabase/recuperacao_execucoes.sql`. A persistência do XLSM no histórico legado também tenta usar a tabela/bucket do script `supabase/historico_relatorio_semanal.sql`; se essa cópia secundária falhar, o snapshot central e os anexos da importação continuam registrados e o portal mostra um aviso.

## Segurança contra duplicidade

Após uma importação concluída, o botão não permite uma segunda importação para a mesma semana. Se uma tentativa falhar parcialmente, a retomada exige exatamente os mesmos documentos para manter o mesmo token de importação e evitar mistura de versões.
