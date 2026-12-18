# Importação retroativa — Semana 1 (01/12/2026 a 06/12/2026)

## Como usar

1. Publique esta versão completa do projeto no Streamlit.
2. Entre no **Indicador Semanal** e consulte o período de 01/12/2026 a 06/12/2026.
3. Abra **Importar histórico retroativo da Semana 1**.
4. Envie o arquivo `IMPORTAÇÃO SEMANA 1.zip` no campo **Pacote completo da Semana 1 (.zip)**.
5. Não preencha os campos individuais ao mesmo tempo que o ZIP.
6. Marque somente as etapas que você confirma que foram realmente concluídas na execução original.
7. Confirme a declaração e importe. O portal registra usuário e data/hora atuais da recuperação; não inventa horários originais.

## Como os relatórios SAP são tratados

O pacote fornecido não contém arquivos FBL5N e FBL3N independentes. O XLSM tratado, porém, possui a aba `Dados_SAP` com a coluna `TRANSAÇÃO SAP`:

- FBL5N: 782 linhas, total de R$ 489.446,66.
- FBL3N: 994 linhas, total de R$ 802.365,69.

Quando os relatórios independentes não forem anexados, o portal cria dois CSVs auxiliares derivados da aba `Dados_SAP`, filtrados por tipo SAP e `SEMANAS = Semana 1`. Eles são arquivados com proveniência explícita de que **não são os arquivos originais exportados diretamente do SAP**. Caso os arquivos originais estejam disponíveis, devem ser enviados nos campos individuais e terão preferência sobre os derivados.

## Conteúdo financeiro conferido

- `Dados_Adquirentes`: 382 registros, total de R$ 1.291.812,35.
- `Dados_SAP`: 1.776 linhas, total de R$ 1.291.812,35.
- Stone: 311 registros, R$ 1.049.818,15.
- GetNet: 39 registros, R$ 220.609,91.
- Pagarme: 32 registros, R$ 21.384,29.
- Status do XLSM: 191 Baixa Automática; 190 Crédito Manual; 1 Crédito Internacional.

Há registros nas datas 01/12 a 05/12. Não há linhas de venda em 06/12 no XLSM recebido. Isso é apenas ausência de linhas nos documentos fornecidos e **não prova, por si só, que não houve vendas no dia**.

## Segurança e auditoria

- O ZIP é validado antes da extração (contagem, tamanho, caminhos internos e arquivos criptografados).
- Os arquivos individuais são enviados para o Storage privado com hash SHA-256.
- Os CSVs derivados recebem categoria própria (`SAP_FBL5N_DERIVADO_XLSM` / `SAP_FBL3N_DERIVADO_XLSM`) e nota de proveniência.
- A importação não executa motores de conciliação, não faz lançamentos no SAP e não marca etapas como concluídas automaticamente.
- O fechamento e as aprovações só refletem as confirmações efetivamente marcadas pelo operador.

## Escopo da alteração

Foi atualizado apenas `importacao_historica_semana.py` e adicionada esta instrução. Os motores de conciliação e demais páginas do portal não foram alterados nesta atualização.
