# S.I.N. Portal CAR — Regra de fechamento semanal e aprovações

**Versão de trabalho:** 18/12/2026  
**Base de continuidade:** `FB75-RECAL-main_AJUSTES_HISTORICO_FECHAMENTO.zip` (versão anterior já ajustada).  
**Objetivo:** aperfeiçoar apenas o histórico, os fechamentos e o indicador, preservando os motores de conciliação.

## Regra operacional por semana

1. O calendário permanece organizado em semanas de segunda a domingo, com a primeira e a última semana do mês parciais quando necessário. Em dezembro de 2026: Semana 1 = 01–06/12; Semana 2 = 07–13/12; Semana 3 = 14–20/12; Semana 4 = 21–27/12; Semana 5 = 28–31/12.
2. Ao selecionar uma data de uma semana com **Fechamento Semanal Concluído**, a Montagem apresenta a semana em modo somente consulta, o histórico das etapas e o XLSM histórico disponível. O Indicador apresenta o passo a passo de todas as etapas persistidas. O Check também fica em consulta; os botões de conclusão e pendência não permitem alterar uma semana já encerrada.
3. Se a semana não estiver encerrada, o portal identifica a primeira etapa sem confirmação, oferece **Retomar processo** e apresenta as datas com vendas ainda em `Creditar`. Dias sem transações no histórico são sinalizados separadamente, pois ausência de registro não comprova falha de download.
4. O botão **Fechamento Concluído** fica na página **Check das Baixas SAP (FBL3N + FBL5N)**. Só é habilitado quando o último Check da semana estiver confirmado em 100%. A gravação registra o e-mail autenticado, nome de exibição e data/hora de São Paulo. Enquanto não encerrada, a semana pode permanecer marcada como pendente.
5. Depois do fechamento no Check, a operação continua em **Recalendarização** e, em seguida, **Validação SAP x ADQ**. O fechamento inclui os valores da semana no Indicador, mas ainda não libera o PDF de aprovação semanal.

## Indicador Semanal e consulta de intervalos

- O seletor aceita data única ou intervalo de datas. O portal expande o intervalo para as semanas tocadas, inclusive quando há duas ou mais semanas.
- Cada semana possui seu próprio cartão, estado de fechamento, valores, contagem de vendas, pendências de `Creditar`, aprovações e passo a passo histórico.
- Somente semanas com Fechamento Semanal Concluído entram na soma consolidada. Semanas sem fechamento aparecem como pendentes, não entram nos totais e não liberam PDF de aprovação.
- A retomada de uma semana histórica preserva o intervalo dessa semana na sessão e não troca o período operacional global. **Iniciar nova semana** limpa o contexto temporário e avança para o próximo período sem apagar os históricos anteriores.

## Aprovação semanal e fechamento mensal

- O PDF de aprovação semanal só é liberado após: fechamento semanal concluído, Check SAP 100%, Recalendarização confirmada e Validação SAP x ADQ em 100%.
- As três assinaturas semanais seguem esta ordem: Tiago Nieva → Vitor Noronha → Andressa Porto. Cada ação é exibida somente para o login correspondente e a ordem é validada novamente no servidor.
- O fechamento mensal exige todas as semanas-calendário do mês, inclusive a Semana 5 quando existir, com fechamento semanal, Check SAP 100%, Recalendarização confirmada, SAP x ADQ 100% e as três aprovações de cada semana.
- Somente após todas as semanas e assinaturas concluídas o botão **Fechar Mês** gera o dossiê mensal para a assinatura final de Fernanda Sousa. A assinatura final também verifica o login autenticado e revalida os pré-requisitos.

## Arquivos e áreas preservadas

As alterações desta entrega se concentram em:

- `indicador_semanal.py` — cartões por semana, intervalo de consulta, retomada e aprovações.
- `fechamento_central.py` — regras centrais de fechamento, ordem de assinaturas e dossiê mensal.
- `pages/3_Validacao_Baixa_FBL3N_FBL5N.py` — controles de fechamento no Check.
- `Validacao_SAP_X_ADQ.py` — dependências finais e fechamento mensal.
- `validacao_recalendarizacao_page.py` — confirmação da etapa posterior ao fechamento.
- `app.py` — consulta histórica, retomada e início da próxima semana.
- `fluxo_sequencial.py` — associação das ações de retomada ao período selecionado.

Os motores de conciliação, as regras de cruzamento SAP/adquirentes, o processamento de arquivos e a automação FB75 não foram alterados nesta rodada. O ajuste no módulo de Check limita-se aos controles de fechamento e estado de consulta.

## Verificações realizadas

- Compilação de todos os módulos Python do projeto.
- Conferência do mapeamento de datas da semana 1 a 5 em dezembro/2026.
- Testes simulados da prioridade do período histórico retomado sobre o período global.
- Testes simulados da ordem completa de etapas: Montagem → Equals → Baixa Automática → FB75 → Check SAP → Fechamento Semanal → Recalendarização → SAP x ADQ.
- Testes simulados das travas de aprovação semanal e mensal, incluindo mês com cinco semanas.
- Geração simulada dos PDFs de aprovação e dos pacotes de fechamento.

**Limitação do ambiente de edição:** não foi possível executar o portal contra a instância real do Streamlit/Supabase nem testar os logins em produção, pois não havia credenciais/conexão desses serviços disponíveis. Os testes executados foram estáticos e simulados; é necessário validar a interação final no ambiente publicado.

## Conferência necessária antes da publicação

O endereço de Vitor Noronha foi confirmado pelo usuário e está configurado como `vitor.noronha@sinimplantsystem.com`.

A assinatura registrada é uma aprovação eletrônica interna vinculada ao login do portal, não uma assinatura digital ICP-Brasil. A inclusão binária de imagens que estejam exclusivamente no SharePoint continua dependendo da configuração OAuth/Graph, que ficou deliberadamente para depois conforme combinado.
