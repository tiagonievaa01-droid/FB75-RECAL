# Ajuste — Importação retroativa da Semana 1

## Escopo

- Criado `importacao_historica_semana.py`, módulo isolado para importar documentos e registrar o histórico retroativo de 01/12/2026 a 06/12/2026.
- `indicador_semanal.py` agora apresenta o expander/botão no cartão da Semana 1 quando não existem transações nem eventos históricos.
- `fechamento_central.py` inclui os arquivos da importação retroativa no dossiê mensal.
- `baixa_recebimento_page.py` foi preservado exatamente na versão HTML de 17/12/2026 recebida no pacote anterior.

## Arquivos exigidos no botão

1. XLSM consolidado e tratado da Semana 1.
2. Relatórios de adquirentes e bases de apoio aplicáveis.
3. SAP FBL5N.
4. SAP FBL3N.

Arquivos de Equals, FB75, Recalendarização, SAP x ADQ e demais evidências podem ser anexados como complementares.

## Regras de registro

- O XLSM é validado na aba `Dados_Adquirentes` e filtrado para 01/12/2026 a 06/12/2026.
- As transações são sincronizadas pelo mecanismo de histórico central já existente.
- As etapas são registradas como concluídas somente quando o operador confirma explicitamente que foram concluídas na execução original.
- As dependências do fluxo são verificadas antes de registrar fechamento, Recalendarização e SAP x ADQ.
- O sistema registra o usuário e o horário da importação atual. Não recria nem presume horários originais que não foram salvos na época.
- FBL5N, FBL3N e demais documentos são arquivados no bucket privado existente e adicionados ao dossiê mensal.
- O recurso não executa nenhum motor de conciliação, não efetua lançamentos SAP e não altera o período operacional ativo.

## Alterações em código existente

Somente dois módulos existentes foram alterados: `indicador_semanal.py` e `fechamento_central.py`. Nenhum motor de conciliação, montagem, Equals, FBL5N, FB75 ou validação SAP x ADQ foi modificado.

## Validação executada

- Compilação Python de todos os módulos do projeto: aprovada.
- Teste simulado de leitura do XLSM, recorte semanal, upload dos documentos e geração de eventos: aprovado.
- Teste simulado da sequência de etapas e liberação para aprovação semanal quando todas as confirmações são verdadeiras: aprovado.
- Não foi executado teste conectado ao Supabase ou Streamlit de produção. A importação real depende do envio dos arquivos pelo botão após a publicação.
