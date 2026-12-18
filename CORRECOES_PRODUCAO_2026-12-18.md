# Correções do S.I.N. Portal CAR — 18/12/2026

## Escopo e preservação

Esta atualização parte do pacote `FB75-RECAL-main_IMPORTACAO_SEMANA1_ZIP_PRONTO.zip` entregue anteriormente. Foram alterados somente estes sete módulos:

- `importacao_historica_semana.py`
- `fechamento_central.py`
- `indicador_semanal.py`
- `validacao_recalendarizacao_page.py`
- `Validacao_SAP_X_ADQ.py`
- `evidencias_fbl5n.py`
- `fluxo_sequencial.py`

Foi incorporado o arquivo de origem `dados_historicos/IMPORTACAO_SEMANA_1.zip`. Não houve alteração em `app.py`, na página de Check das Baixas, na página Equals, no módulo FB75, na página Baixa de Recebimento ou nos motores de conciliação.

## Correções incluídas

1. Corrigido o ícone inválido usado no acesso à Recalendarização. A navegação dessa etapa agora utiliza botão que transporta explicitamente o período selecionado em SAP x ADQ, e a página Recalendarização prioriza somente uma retomada destinada a essa etapa.
2. Corrigida a renderização de um objeto `DeltaGenerator` no Indicador Semanal, substituindo a expressão condicional renderizada como texto por um bloco `if/else`.
3. No Indicador, eventos `com_divergencias` agora são mostrados como **Executada com divergências**. Isso distingue execução de aprovação; não altera regras dos motores, não elimina divergências e não libera assinatura por si só.
4. A evidência FBL5N é armazenada no bucket privado `portal-car-recuperacao` do Supabase, com leitura de retorno e conferência SHA-256. O fluxo não depende de SharePoint, Microsoft Graph ou consentimento do TI.
5. O importador da Semana 1 aceita PNG/JPG como evidência visual e XLSX/CSV como relatórios tabulares, sem confundir uma captura de tela com um segundo relatório FBL5N/FBL3N.
6. O importador reconhece o cabeçalho real dos XLSX SAP e audita documento, valor e quantidade de linhas.
7. A recuperação histórica é limitada a 01/12/2026–06/12/2026. As transações são insert-only: chaves já existentes nunca são atualizadas, movidas ou excluídas. Se houver chave vinculada a outra semana, conteúdo divergente ou registros adicionais na Semana 1 fora do XLSM, a operação para e informa o conflito.
8. Os arquivos são enviados ao Storage privado e recuperados novamente para validar seus hashes antes do registro da exceção. A exceção só aparece como concluída depois da leitura de retorno das transações, do evento principal e dos oito eventos de etapa.
9. A Semana 1 fica explicitamente identificada como **reconhecida por exceção histórica**. A importação não finge reexecutar os motores nem inventa horários originais. O responsável autenticado confirma a declaração dentro do portal.

## Auditoria do ZIP real da Semana 1

Arquivo recebido: `IMPORTAÇÃO SEMANA 1 (2).zip`

SHA-256: `c0a6789c1dad36a31a2a02ea5fc92deb97d313ccbebba4df7f6eb78bb86982e3`

O arquivo contém 19 itens de origem, além do próprio ZIP que será preservado no Storage:

- XLSM consolidado, bases Stone, GetNet, Pagar.me Filiais/Matriz, ControlPay, PayGo e Base ID SAP;
- relatórios originais XLSX FBL5N e FBL3N;
- capturas PNG de FBL5N e FBL3N;
- CSV Equals e extratos diários Cielo.

Resultados extraídos dos arquivos:

- XLSM `Dados_Adquirentes`: 382 registros, R$ 1.291.812,35.
- Stone: 311 registros, R$ 1.049.818,15.
- GetNet: 39 registros, R$ 220.609,91.
- Pagar.me: 32 registros, R$ 21.384,29.
- FBL5N original: 782 linhas, R$ 489.446,66; corresponde exatamente ao segmento FBL5N de `Dados_SAP` do XLSM.
- FBL3N original: 1.034 linhas, R$ 868.646,48; `Dados_SAP` do XLSM: 994 linhas, R$ 802.365,69. Diferença observada: 40 linhas em 15 documentos, R$ 66.280,79. Nenhuma linha foi removida nem ajustada automaticamente.
- CSV Equals recebido: 1.776 linhas, 1.630 `CONCILIADO` e 146 `EM ABERTO`. O nome do arquivo indica geração em 18/12/2026; por isso não é apresentado como captura original da execução de 01–06/12.
- Não há registros de vendas no XLSM para 06/12. Isso não prova ausência de vendas.
- O extrato Cielo com data de arquivo 07/12 é marcado como fora do período e não compõe o total da Semana 1.
- O pacote não contém evidências individuais de FB75, Recalendarização e SAP x ADQ. Essas etapas são reconhecidas somente pela declaração autenticada do responsável, com essa limitação registrada no dossiê.

## Como executar a importação real

1. Publique este pacote completo no repositório/Streamlit conectado ao Supabase de produção.
2. Entre no Portal CAR com o usuário autorizado `tiago.nieva@sinimplantsystem.com`.
3. Abra **Indicador Semanal** e consulte o intervalo de 01/12/2026 a 06/12/2026.
4. Abra **Recuperar Semana 1 — comando de exceção histórica**, leia as ressalvas do relatório e confirme a declaração.
5. Clique uma única vez em **Registrar Semana 1 como exceção histórica e importar arquivos**.

Nesse momento, o próprio portal fará operações reais: arquivará os arquivos no Storage privado, validará SHA-256 por leitura de retorno, consultará chaves existentes em todos os períodos, inserirá somente as transações ausentes e fará leitura de retorno de todas as 382 transações e dos eventos. Se Storage, Supabase, validação de integridade ou proteção contra duplicidade falhar, a tela apresentará erro e não exibirá sucesso de importação.

## Limite de confirmação nesta entrega

O conteúdo do ZIP foi efetivamente lido e auditado nesta sessão. Os arquivos Python foram compilados. **Nenhum dado foi gravado no Supabase de produção por esta sessão**, pois não há conexão/credencial de produção acessível ao processo de edição. A gravação acontecerá somente quando o comando acima for executado no portal publicado; a mensagem de sucesso será exibida apenas após as leituras de retorno.
