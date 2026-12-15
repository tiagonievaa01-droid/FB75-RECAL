"""Instruções operacionais por página do S.I.N. Portal CAR.

O botão de download é renderizado na barra lateral para não alterar o layout
principal de cada módulo.
"""

import streamlit as st


_INSTRUCOES = {
    "montar_dados": {
        "nome": "01_Montar_Dados_Adquirentes",
        "titulo": "Montar Dados Adquirentes",
        "texto": """S.I.N. PORTAL CAR — INSTRUÇÕES DE USO
PÁGINA: MONTAR DADOS ADQUIRENTES

OBJETIVO
Consolidar os arquivos das adquirentes com a Base ID SAP e gerar a planilha XLSM que será utilizada nas etapas seguintes do fluxo.

COMO UTILIZAR
1. Carregue a Planilha Base (.xlsm) e a Base ID SAP (.xlsx). Esses dois arquivos são necessários.
2. Carregue os extratos disponíveis: Pagar.me (um ou mais CSVs), PayGo (CSV), Stone (Report .xlsx), GetNet (CARTÕES .xlsx) e ControlPay (Vendas Analítico .xlsx), quando aplicável.
3. Clique em “Processar Bases e Gerar .XLSM”.
4. Aguarde o processamento dos arquivos e dos cruzamentos por adquirente/estabelecimento e Base ID SAP.
5. Confira os indicadores, alertas de ID 800921 e eventuais divergências exibidas na tela.
6. Clique em “Baixar .XLSM Consolidado (Etapa 1)” para obter a planilha gerada.

ATENÇÃO
Use arquivos do mesmo período de conciliação. Guarde uma cópia da planilha original e revise os alertas antes de encaminhar o XLSM para a próxima etapa.
""",
    },
    "validacao_baixa_automatica": {
        "nome": "03_Validacao_Baixa_Automatica",
        "titulo": "Validação de Baixa Automática",
        "texto": """S.I.N. PORTAL CAR — INSTRUÇÕES DE USO
PÁGINA: VALIDAÇÃO DE BAIXA AUTOMÁTICA

OBJETIVO
Atualizar a planilha XLSM consolidada da Etapa 1 com base nas autorizações identificadas na exportação SAP FBL5N, classificando os registros conforme a baixa automática.

COMO UTILIZAR
1. Na seção “Arquivo Consolidado (Etapa 1)”, carregue o arquivo .XLSM gerado na página “Montar Dados Adquirentes”.
2. Na seção “Relatório SAP FBL5N (Bandeiras)”, carregue a exportação SAP FBL5N do mesmo período. São aceitos XLSX, XLS e CSV.
3. Confira se o relatório corresponde às contas de cartão indicadas no campo de upload: 123321, 123324, 123326 e 123323.
4. Clique em “Validar Baixa Automática e Atualizar .XLSM”.
5. Aguarde a leitura das referências/autorização do relatório FBL5N e a atualização da planilha consolidada.
6. Confira a mensagem de conclusão e a quantidade de chaves de autorização identificadas.
7. Clique em “Baixar .XLSM Final (Baixa Automática / Creditar Atualizados)” para obter a planilha atualizada.

ATENÇÃO
Utilize o XLSM produzido na Etapa 1 e uma extração FBL5N referente ao mesmo período. Confira se o relatório foi exportado com as colunas de atribuição, referência ou texto utilizadas para identificar as autorizações. Preserve uma cópia do XLSM original antes de substituir ou encaminhar o arquivo final.
""",
    },
    "validacao_equals": {
        "nome": "02_Validacao_Equals",
        "titulo": "Validação Equals",
        "texto": """S.I.N. PORTAL CAR — INSTRUÇÕES DE USO
PÁGINA: VALIDAÇÃO EQUALS

OBJETIVO
Confrontar os arquivos CSV da Equals com a planilha consolidada e, quando fornecidos, com os extratos das adquirentes. A página também compila os CSVs Equals.

COMO UTILIZAR
1. Em “Extratos Equals”, carregue um ou mais arquivos CSV da Equals.
2. Em “Planilha Consolidada”, carregue o XLSM/XLSX gerado no fluxo de Montar Dados, quando disponível.
3. Carregue os arquivos de apoio disponíveis: GetNet (CARTÕES .xlsx), Pagar.me Filiais (um ou mais CSVs) e Stone (Report .xlsx).
4. Clique em “Validar Bases e Compilar CSV Equals”. É obrigatório informar ao menos um CSV Equals e pelo menos uma fonte de comparação (XLSM e/ou extratos de adquirentes).
5. Confira os indicadores e a aba “Transações Validadas”.
6. Acesse “Divergências” para analisar registros sem correspondência ou com diferenças.
7. Baixe o “Arquivo Equals Consolidado (.csv)” e, quando houver divergências, o “Relatório de Divergências (.xlsx)”.

REGRAS IMPORTANTES
Quando o XLSM for utilizado, a página considera exclusivamente os registros cuja coluna “Status” seja “Creditar”; os demais status são ignorados. A divergência no número do cartão pode ser tolerada quando autorização, NSU e os demais critérios aplicáveis estiverem corretos. A exibição prioriza o número do cartão informado pela adquirente.

ATENÇÃO
Carregue arquivos do mesmo período e confira os motivos apresentados antes de prosseguir. A ausência de uma fonte opcional não significa que aquele atributo foi validado por essa fonte.
""",
    },
    "fb75": {
        "nome": "04_Lancamento_FB75",
        "titulo": "Lançamento FB75",
        "texto": """S.I.N. PORTAL CAR — INSTRUÇÕES DE USO
PÁGINA: LANÇAMENTO FB75

OBJETIVO
Conferir a planilha de adquirentes contra o CSV da operadora e gerar um script VBScript para apoiar os lançamentos/baixas no SAP ECC pela FB75.

ANTES DE PROCESSAR
1. Na barra lateral, confirme a Empresa SAP (padrão 1000).
2. Confira o filtro da coluna STATUS (padrão “Creditar”).
3. Mantenha ou ajuste a opção “Exigir STATUS TRANSACAO = Confirmada”, conforme o procedimento operacional.
4. Escolha a ação após o semáforo verde: “Gravar definitivo (Ctrl+S)” ou “Pré-editar (conferência)”.
5. Se necessário, revise em “Contas do Razão (FBL3N) por Bandeira” o de-para das contas contábeis.

COMO UTILIZAR
1. Carregue a Planilha Excel Adquirentes (.xlsm/.xlsx).
2. Carregue o Arquivo CSV da Operadora (.csv), correspondente ao mesmo período.
3. Selecione a aba de origem correta no Excel; a página sugere a aba de adquirentes automaticamente.
4. Confira o mapeamento automático das colunas do CSV. Abra o expander de mapeamento e ajuste somente se necessário.
5. Analise a aba “Conciliados — Prontos para SAP FB75” e a aba “Divergências — Não Batem”.
6. Baixe “Robô SAP Pronto” somente para os registros conciliados.
7. Execute o arquivo .VBS no computador com o SAP ECC aberto e na tela/processo esperado, acompanhando a execução e os retornos do SAP.

ATENÇÃO
Somente os registros aprovados pela conciliação são incluídos no script. Analise as divergências antes da execução e confirme se a opção de gravação selecionada está de acordo com a autorização operacional.
""",
    },
    "validacao_sap": {
        "nome": "05_Validacao_SAP",
        "titulo": "Validação SAP",
        "texto": """S.I.N. PORTAL CAR — INSTRUÇÕES DE USO
PÁGINA: VALIDAÇÃO SAP

OBJETIVO
Conferir as transações das adquirentes com as partidas das extrações SAP FBL3N e FBL5N, considerando a parametrização contábil e a regra de exclusão mútua entre as duas bases SAP.

COMO UTILIZAR
1. Abra “Regras de Parametrização Contábil e Filtro de Status” para consultar as contas, clientes e critérios utilizados.
2. Carregue a exportação SAP FBL3N e a exportação SAP FBL5N do mesmo período.
3. Carregue ao menos um extrato de adquirente: GetNet (CARTÕES .xlsx), Stone (Report .xlsx) ou Pagar.me Filiais (um ou mais CSVs).
4. Clique em “Validar Baixa (Adquirentes × [FBL3N ⊕ FBL5N])”.
5. Revise o fechamento por bandeira e os indicadores apresentados.
6. Consulte as abas “Resumo”, “Conciliados” e “Divergências”.
7. Utilize as opções de exportação PDF e Word para o relatório completo e a exportação PDF disponível para divergências, quando houver.

ATENÇÃO
A página exige as duas extrações SAP e pelo menos um arquivo de adquirente. Use relatórios do mesmo período e investigue os itens divergentes antes de considerar o fechamento concluído.
""",
    },
    "recalendarizacao": {
        "nome": "06_Recalendarizacao",
        "titulo": "Recalendarização",
        "texto": """S.I.N. PORTAL CAR — INSTRUÇÕES DE USO
PÁGINA: RECALENDARIZAÇÃO DE CARTÕES

OBJETIVO
Organizar lotes de vendas e orientar as alterações em massa de Texto e Atribuição nas partidas abertas do SAP, com acompanhamento por analista e conferência posterior.

CRIAR UM LOTE
1. Informe seu nome no campo “Seu nome” e clique em “Novo lote”.
2. Na etapa “Partidas do SAP”, carregue as exportações FBL3N e FBL5N em layout RECALEND, com partidas em aberto e campos Itm e Nº Autoriz. São aceitos XLSX, XLS e CSV.
3. Na etapa “Vendas da Equals”, carregue um ou mais CSVs de vendas do período.
4. Na etapa “Lote e resultado”, selecione o lote/dia a processar, confira os indicadores e clique em “Salvar lote e começar”.

APLICAR NO SAP
1. Abra o lote e siga a sequência de grupos sugerida pela página.
2. Use “Copiar documentos” para preencher a seleção múltipla de documentos no SAP.
3. Use “Copiar texto” para atualizar o Texto nas partidas indicadas e “Copiar atribuição” para atualizar a Atribuição nos grupos do Razão.
4. Quando houver filtro por Itm, informe o item indicado antes da modificação em massa.
5. Após concluir cada operação no SAP, marque a caixa “Feito” correspondente. O progresso é registrado por analista.
6. Use “Fechar lote” para sair da visualização do lote; “Copiar para o Excel” permite copiar o resumo e o andamento.

CONFERÊNCIA
1. Depois das alterações, extraia novamente o RECALEND no SAP.
2. Carregue a nova extração na seção “Conferência”.
3. Analise os grupos confirmados e os itens que continuam sem alteração ou com divergência.

ATENÇÃO
Trabalhe com arquivos do mesmo período. Para um piloto, a própria página recomenda selecionar um dia por lote. Revise as diferenças antes de executar modificações em massa no SAP.
""",
    },
    "validacao_sap_adq": {
        "nome": "07_Validacao_SAP_x_ADQ",
        "titulo": "Validação SAP x ADQ",
        "texto": """S.I.N. PORTAL CAR — INSTRUÇÕES DE USO
PÁGINA: VALIDAÇÃO SAP x ADQ

OBJETIVO
Confrontar as extrações FBL3N e FBL5N com os arquivos das adquirentes, usando o código/número de autorização como chave principal e verificando duplicidades e diferenças.

COMO UTILIZAR
1. Consulte o expander “Regras de Parametrização Contábil e Filtro de Status”.
2. Em “Arquivos SAP”, carregue a extração FBL3N e a extração FBL5N do mesmo período.
3. Em “Arquivos das adquirentes”, carregue os relatórios GetNet, Stone e/ou Pagar.me Filiais disponíveis.
4. Clique em “Executar validação SAP x ADQ”.
5. Confira o resumo por bandeira, o painel por adquirente e bandeira e a tabela analítica.
6. Abra as abas “Resumo”, “Conciliados” e “Divergências”.
7. Exporte o relatório completo em PDF ou Word e, quando necessário, o PDF de divergências para correção.

O QUE A PÁGINA CONFERE
A autorização é a chave primária. Depois de localizar a autorização, são avaliados bandeira, data, soma dos valores, quantidade de parcelas/linhas e texto da adquirente. A mesma autorização nas duas bases SAP é analisada como possível ou confirmada duplicidade, conforme os demais atributos.

ATENÇÃO
Envie os relatórios SAP e das adquirentes referentes ao mesmo período. Divergências e ocorrências duplicadas devem ser revisadas antes do fechamento.
""",
    },
    "baixa_recebimento": {
        "nome": "08_Baixa_de_Recebimento",
        "titulo": "Baixa de Recebimento",
        "texto": """S.I.N. PORTAL CAR — INSTRUÇÕES DE USO
PÁGINA: BAIXA DE RECEBIMENTOS DE CARTÕES

OBJETIVO
Conciliar em três pontas o crédito bancário, os recebíveis das adquirentes (Stone, GetNet e Pagar.me) e as partidas abertas no SAP. A página organiza as partidas a compensar contra a conta 111204 e orienta os lançamentos de taxa/crédito na F-03.

CRIAR E CONCILIAR O DIA
1. Clique em “Novo dia”.
2. Carregue de uma só vez os arquivos do dia no quadro “Arquivos do dia”; a página tenta reconhecer automaticamente cada arquivo.
3. Informe a data em “Crédito no banco em”.
4. Clique em “Conciliar e salvar o dia”.
5. Abra o dia salvo na lista para acompanhar os grupos de baixa.

EXECUTAR AS BAIXAS
1. Use “Anterior” e “Próxima” para navegar entre os grupos.
2. Em cada grupo, confira o crédito no banco, o valor pago pela adquirente, as partidas SAP e as diferenças/avisos.
3. Use “Copiar documentos”, “Copiar total” ou os botões de cópia de texto conforme a instrução exibida no grupo; aplique os dados no SAP.
4. Quando a atribuição no SAP estiver concluída, clique em “Atribuído” quando esse controle aparecer.
5. Após concluir a baixa do grupo, marque “Baixa feita → próxima”. Não marque como feita sem concluir e conferir a operação.

ATUALIZAR E FECHAR O DIA
1. Depois que o time concluir os lançamentos pendentes, extraia novamente a FBL3N e/ou FBL5N em aberto e carregue os arquivos na seção “Atualizar SAP”.
2. Ao final das baixas, extraia as partidas compensadas do dia e carregue-as em “Fechamento do dia”. A página verifica quais partidas foram compensadas.
3. Clique em “Copiar para o Excel” para copiar o resumo e o histórico do dia para uma planilha.

ATENÇÃO
Os arquivos são processados no navegador desta página. Revise os valores, as pendências e os avisos apresentados antes de executar compensações no SAP.
""",
    },
    "extratos_cartoes": {
        "nome": "09_Extratos_de_Cartoes",
        "titulo": "Extratos de Cartões",
        "texto": """S.I.N. PORTAL CAR — INSTRUÇÕES DE USO
PÁGINA: EXTRATOS DE CARTÕES

OBJETIVO
Consolidar os extratos mensais de vendas e recebíveis das adquirentes em uma planilha geral padronizada, com conferências por arquivo e por período.

COMO UTILIZAR
1. No quadro “Extratos do mês”, selecione ou arraste os arquivos do período. São aceitos CSV, XLSX e XLS; os arquivos podem ser enviados em qualquer ordem e em conjunto.
2. Para a GetNet, utilize os dois arquivos da versão nova: “Vendas – Vencimento de Parcelas” e “Recebíveis Completos”.
3. Confira os cartões/slots reconhecidos e verifique se algum arquivo aparece como não reconhecido.
4. Selecione o “Mês das vendas” e o “Ano”. A página pode sugerir automaticamente o período identificado nos arquivos; confirme antes de gerar.
5. Clique em “Gerar planilha”.
6. Confira o resumo por aba, totais, alertas e prévias de linhas geradas.
7. Clique em “Baixar Excel” para obter a planilha geral consolidada.
8. Use “Limpar” para remover a seleção e iniciar um novo processamento.

ATENÇÃO
Carregue os arquivos completos do mesmo mês e confira os avisos de reconhecimento. Se algum relatório não for identificado, verifique o arquivo de origem antes de prosseguir.
""",
    },
    "provisao_tarifas": {
        "nome": "10_Provisao_de_Tarifas",
        "titulo": "Provisão de Tarifas de Cartão",
        "texto": """S.I.N. PORTAL CAR — INSTRUÇÕES DE USO
PÁGINA: PROVISÃO DE TARIFAS DE CARTÃO

OBJETIVO
Ler os extratos mensais das adquirentes, separar tarifas e estornos por adquirente e bandeira e gerar os arquivos de lançamento e relatórios para conferência e SAP.

COMO UTILIZAR
1. Clique em “Escolher arquivos” ou arraste os extratos mensais para a área “Extratos do mês”. São aceitos CSV, XLSX, XLS e TXT.
2. Confira se os arquivos foram reconhecidos e se correspondem às adquirentes/período esperado.
3. Selecione o “Mês das vendas”.
4. Aguarde a montagem das conferências, do resumo de tarifas/estornos e dos arquivos para o SAP.
5. Abra “Contas e parâmetros do lançamento” para revisar as contas de provisão. Use “Voltar ao padrão” somente se precisar restaurar os parâmetros originais.
6. Clique em “Baixar tudo (.zip)” para baixar o conjunto dos arquivos gerados, ou “Resumo CARTÕES - GERAL (.xlsx)” para a planilha de resumo.
7. Para cada lançamento, utilize o arquivo “CSV (SAP)” correspondente. O botão “Excel” serve para conferência/visualização.
8. Na seção “Relatório do mês”, clique em “Gerar relatório PDF” para emitir o relatório gerencial.
9. Utilize “Limpar” para retirar os arquivos carregados e começar outra apuração.

ATENÇÃO
O CSV é o arquivo destinado à carga no SAP e já contém a Atribuição como texto. Evite abrir e salvar novamente o CSV no Excel, pois o Excel pode converter o texto da Atribuição para formato de mês abreviado. Confira as contas, tarifas, estornos e saldos antes do lançamento.
""",
    },
}


def renderizar_botao_instrucoes(chave_pagina: str) -> None:
    """Exibe o download do manual logo abaixo do cabeçalho da página atual."""
    dados = _INSTRUCOES.get(chave_pagina)
    if not dados:
        return

    st.download_button(
        label="📘 Baixar instruções",
        data=dados["texto"].encode("utf-8-sig"),
        file_name=f"Instrucoes_{dados['nome']}.txt",
        mime="text/plain; charset=utf-8",
        help=f"Baixe as instruções de uso da página: {dados['titulo']}.",
        use_container_width=False,
        key=f"download_instrucoes_{chave_pagina}",
    )
