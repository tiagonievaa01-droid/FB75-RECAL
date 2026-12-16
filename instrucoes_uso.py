"""Instruções operacionais por página do S.I.N. Portal CAR.

O botão de download é renderizado na barra lateral para não alterar o layout
principal de cada módulo.
"""

from pathlib import Path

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
        "titulo": "Validação dos Arquivos Equals",
        "texto": """S.I.N. PORTAL CAR — MANUAL DE INSTRUÇÕES
PÁGINA: VALIDAÇÃO DOS ARQUIVOS EQUALS

OBJETIVO
Validar os arquivos diários da Equals da semana contra o XLSM consolidado e as fontes oficiais GetNet, Stone e Pagar.me Filiais que foram utilizadas na página Montar Dados Adquirentes. Após a validação, reunir os CSVs diários em um único arquivo, preservando a estrutura original para utilização no SAP.

MODO AUTOMÁTICO — PADRÃO
1. Primeiro, conclua a página Montar Dados Adquirentes para a semana desejada.
2. A página Validação Equals recupera automaticamente o XLSM final gerado e os mesmos arquivos oficiais GetNet, Stone e Pagar.me Filiais utilizados na Montagem.
3. Confira os nomes exibidos nos grupos “Relatório Semanal Consolidado” e “Adquirentes Principais”.
4. Neste modo, não é necessário carregar novamente esses arquivos. Carregue somente os CSVs diários da Equals da semana.

1. ARQUIVOS EQUALS DA SEMANA (.CSV)
   a. Clique em “Acessar orientação da pasta de rede”.
   b. Se estiver em Home Office, conecte-se primeiro à VPN corporativa da S.I.N.
   c. Abra o Explorador de Arquivos (Win + E) e acesse:
      Z:\\Relatorios_SAP\\Conciliadora\\Venda
   d. Selecione todos os arquivos CSV correspondentes aos dias da semana.
   e. Confira a regra D+1: o arquivo deve utilizar no nome a data do dia seguinte ao movimento.
   f. Após confirmar a orientação de VPN/rede, carregue os CSVs no primeiro grupo. É possível selecionar vários arquivos.

MODO MANUAL — LIMPAR TUDO
1. Clique em “Limpar tudo” quando precisar selecionar manualmente o XLSM e os relatórios das adquirentes.
2. O botão limpa os arquivos selecionados, o resultado anterior e as correções/justificativas desta página, e libera os campos para novo envio: CSVs Equals, XLSM, GetNet, Stone e Pagar.me Filiais.
3. Selecione o mesmo XLSM aprovado na página Montar Dados Adquirentes e os relatórios oficiais correspondentes ao mesmo período.
4. O botão não apaga os arquivos originais da página Montar Dados Adquirentes nem altera a execução já concluída nessa página.
5. Para voltar ao reaproveitamento automático, clique em “Reutilizar arquivos da Montagem”. A seleção da Validação Equals será limpa para que os CSVs Equals sejam carregados novamente.

PORTAIS OFICIAIS PARA ENVIO MANUAL
- GetNet: https://minhaconta.getnet.com.br/login — relatório CARTÕES (.xlsx).
- Stone: https://conta.stone.com.br/login — relatório Report (.xlsx).
- Pagar.me: https://id.pagar.me/signin — todos os CSVs das filiais do período.

2. EXECUTAR A VALIDAÇÃO
   a. Confira se os CSVs Equals e as bases de comparação estão disponíveis.
   b. Clique em “Validar Bases e Compilar CSV Equals”.
   c. A validação confere as transações Equals com o XLSM e com as adquirentes; o XLSM carregado manualmente deve ser o mesmo arquivo aprovado na Montagem.
   d. Confira os indicadores, o percentual de conciliação e as quantidades apresentadas.

3. TRATAR DIVERGÊNCIAS
   a. Abra a seção de divergências e leia o motivo apresentado em cada registro.
   b. Quando a informação correta for conhecida, selecione “Corrigir”, informe o valor correto e reprocesse.
   c. Quando a divergência não exigir alteração, selecione “Justificar” e registre o motivo.
   d. Para motivos repetidos, utilize a seleção em lote e aplique a mesma justificativa aos registros selecionados.
   e. Justificativas não transformam divergências em conciliações aprovadas. Elas ficam registradas separadamente e não aumentam a quantidade de transações conciliadas.
   f. Depois de corrigir ou justificar todas as divergências, confira se o painel informa “Nenhuma divergência pendente”.
   g. Quando todas as divergências restantes estiverem justificadas, clique em “Reprocessar validação e liberar próxima etapa”. O portal executará novamente o cruzamento com os mesmos arquivos.
   h. Se o reprocessamento não encontrar pendências em aberto e todas as divergências remanescentes estiverem justificadas, a próxima página será liberada com ressalvas registradas para auditoria. Se houver qualquer divergência sem tratamento, o bloqueio será mantido.

4. EXPORTAR O RESULTADO
   a. Após a validação, confira a aba “Transações Validadas” e o relatório de divergências, quando houver.
   b. Baixe “Arquivo Equals Consolidado (.csv)”.
   c. O arquivo reúne todos os dias enviados em um único CSV e mantém a estrutura original das colunas para utilização no SAP.
   d. Só avance para a próxima etapa quando a página indicar conclusão e liberação do fluxo. A liberação pode ocorrer sem divergências originais ou, mediante reprocessamento explícito, com todas as divergências remanescentes justificadas e sem pendências abertas.

RECUPERAÇÃO DOS ARQUIVOS
Os uploads são registrados pelo mecanismo de recuperação do portal. Se a sessão for interrompida, entre novamente com o mesmo usuário e confira o aviso de recuperação. Os arquivos só poderão ser restaurados se o backup tiver sido confirmado no Supabase antes da interrupção.

ATENÇÃO
- Utilize arquivos do mesmo período em todos os grupos.
- No modo automático, confirme que as bases exibidas pertencem à mesma semana dos CSVs Equals.
- Em Home Office, conecte a VPN antes de acessar a pasta de rede.
- Respeite a regra D+1 na seleção dos CSVs Equals.
- Não altere manualmente a estrutura ou a ordem das colunas dos arquivos Equals.
- Revise todas as divergências antes de exportar e avançar no fluxo.
""",
    },
    "fb75": {
        "nome": "04_Lancamento_FB75",
        "titulo": "Lançamento SAP (FB75)",
        "texto": """S.I.N. PORTAL CAR — INSTRUÇÕES DE USO
PÁGINA: LANÇAMENTO SAP (FB75)

OBJETIVO
Lançar o crédito no cadastro do cliente SAP pela transação FB75 e registrar a contrapartida de débito na conta do Razão (FBL3N), conforme bandeira e previsão de pagamento.

ARQUIVOS DE ENTRADA
1. Relatório Semanal Consolidado: XLSM gerado na Montagem e atualizado pela Validação de Baixa Automática (FBL5N). No fluxo padrão, é recuperado automaticamente.
2. Arquivo Equals Consolidado: CSV compilado na página Validação Equals. No fluxo padrão, é recuperado automaticamente pelo artefato equals_csv_compilado.
3. Use “Limpar tudo desta página” apenas quando precisar substituir os dois arquivos manualmente. As etapas anteriores não são apagadas.

PERÍODO E VALIDAÇÃO
1. O calendário sugere o mesmo período aprovado na Validação de Baixa Automática. Ajuste a data inicial e final conforme a semana/mês a processar.
2. O filtro considera a data da venda nos dois arquivos. A previsão de pagamento do CSV continua sendo usada para a atribuição das parcelas no SAP.
3. Confira o mapeamento automático de data, adquirente, autorização, comprovante/NSU, parcela, produto/bandeira, valor bruto e previsão de pagamento.
4. O valor total de cada venda deve ser idêntico até o centavo. Não existe tolerância. Não há ajuste automático de centavos nas parcelas.
5. Corrija as divergências e reprocese. Justificativas ficam registradas, mas não substituem a conciliação real nem liberam o robô.
6. O robô só é liberado com 100% de correspondência e zero divergências.

EXECUÇÃO E AUDITORIA
1. Baixe o VBScript liberado e execute no computador com SAP GUI aberto e autorizado. A lógica central do robô SAP permanece a mesma.
2. Após a execução, carregue o log resultado_fb75_*.txt, a exportação da FBL3N e o print da tela FBL3N na seção de auditoria pós-execução.
3. A conferência cruza número do documento SAP, conta do Razão e valor exato. O XLSM atualizado só é liberado quando a auditoria comprova a correspondência integral.
4. Linhas com STATUS = Creditar que tiveram contabilização comprovada tornam-se Crédito Manual. Quando o ID SAP do cliente começa por 3, o STATUS passa a Crédito Internacional. Demais status permanecem intactos.
5. Os arquivos de auditoria recebem identificação do usuário autenticado no portal e data/hora da execução. A identificação disponível atualmente é o e-mail de login do portal.
6. Baixe os relatórios e comprovantes disponibilizados na página. Use o botão “Abrir pasta de manuais/evidências no SharePoint” para abrir a pasta corporativa e enviar os arquivos manualmente.

ARMAZENAMENTO DAS EVIDÊNCIAS
O portal pode manter cópias dos artefatos no repositório de recuperação/Supabase, quando configurado. O projeto-base ainda não possui credenciais e integração Microsoft Graph para gravar arquivos diretamente no SharePoint; portanto, o envio para essa pasta é manual até que a integração autenticada seja configurada.

ATENÇÃO
O download do VBScript não comprova a contabilização. A confirmação depende do log da execução, da conferência documental com a exportação FBL3N e da captura visual da tela FBL3N após o término do robô. A captura é anexada à página de auditoria; a aplicação web não consegue capturar automaticamente a tela SAP que está sendo executada no computador do usuário.
""",
    },
    "validacao_sap": {
        "nome": "05_Check_Baixas_SAP",
        "titulo": "CHECK DAS BAIXAS SAP (FBL3N + FBL5N)",
        "texto": """S.I.N. PORTAL CAR — INSTRUÇÕES DE USO
PÁGINA: CHECK DAS BAIXAS SAP (FBL3N + FBL5N)

OBJETIVO
Conferir de forma complementar as baixas registradas nas contas do Razão SAP (FBL3N) e nas contas de clientes SAP (FBL5N), confrontando as informações com os relatórios oficiais das adquirentes GetNet, Stone e Pagar.me Filiais. A etapa só libera a Recalendarização após 100% de conciliação e zero divergências.

1. SELECIONAR O PERÍODO
1. Escolha uma data de referência no calendário. O portal identifica a semana pelo mesmo calendário da Montagem Relatório Semanal: semanas de segunda a domingo, com a primeira semana parcial do mês.
2. O período selecionado é utilizado para localizar o conjunto de arquivos e o histórico correspondente. O sistema não deve descartar linhas dos relatórios SAP/adquirentes por diferença de data de lançamento; a validação original permanece responsável pelo cruzamento.

2. MODO AUTOMÁTICO — RECOMENDADO
1. A página recupera o FBL5N utilizado na Validação de Baixa Automática e o FBL3N registrado na auditoria da FB75, quando disponíveis para o mesmo período.
2. Recupera também os relatórios oficiais GetNet, Stone e Pagar.me Filiais utilizados na Montagem Relatório Semanal.
3. Confira os nomes dos cinco arquivos recuperados e a semana apresentada.
4. A página mantém as Regras de Parametrização Contábil e Filtro de Status, que devem ser consultadas quando necessário.

3. MODO MANUAL — LIMPAR TUDO DESTA PÁGINA
1. Clique em “Limpar tudo desta página” para limpar somente a seleção e o resultado do Check das Baixas SAP.
2. Os arquivos originais das etapas anteriores não são excluídos.
3. Carregue os dois relatórios SAP: FBL3N e FBL5N.
4. Carregue os relatórios de adquirentes disponíveis: GetNet (CARTÕES .xlsx), Stone (Report .xlsx) e/ou Pagar.me Filiais (um ou mais CSVs).
5. Para voltar ao padrão automático, clique em “Reutilizar arquivos das etapas anteriores”.

4. EXECUTAR O CHECK
1. O botão “Validar Baixas SAP (FBL3N + FBL5N × Adquirentes)” fica disponível quando os dois relatórios SAP e pelo menos um relatório de adquirente estão disponíveis.
2. O motor existente aplica a parametrização contábil, o filtro de status, as regras de autorização, bandeira, data, parcelas, valores e exclusão mútua entre FBL3N e FBL5N.
3. Consulte os indicadores, o resumo por bandeira/adquirente, os registros conciliados e as divergências. Corrija ou justifique as divergências e reprocesse quando necessário.

5. RELATÓRIOS E LIBERAÇÃO
1. Com 100% de conciliação e zero divergências, utilize “Gerar Relatório” para disponibilizar os relatórios executivos PDF e XLSX no padrão S.I.N.
2. O PDF apresenta um resumo gerencial; o XLSX permite análise e filtros.
3. A Recalendarização só é liberada quando o Check das Baixas SAP do período selecionado está concluído em 100%, sem divergências.

HISTÓRICO
As validações concluídas são salvas por período, associadas aos arquivos da respectiva execução. Ao selecionar uma semana anterior, o portal tenta recuperar o resultado histórico daquele período, sem misturar arquivos de semanas diferentes. Resultados antigos que nunca foram persistidos como snapshot podem exigir uma reexecução com os arquivos originais.

SHAREPOINT
O botão “Abrir pasta de manuais no SharePoint” abre a biblioteca corporativa S.I.N. para consulta e armazenamento dos manuais e relatórios aprovados.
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


SHAREPOINT_MANUAIS_EQUALS_URL = (
    "https://sinimplante.sharepoint.com/:f:/s/Financeiro/"
    "IgBRH_bG5HNCTpDOqP-8ArPcAVexpJa-UjxOi9iDqtm9jWA?e=8mWby2"
)


def renderizar_botao_instrucoes(chave_pagina: str) -> None:
    """Renderiza o manual PDF demonstrativo e a pasta de manuais para a página Equals.

    As demais páginas preservam o comportamento anterior de download do TXT.
    """
    dados = _INSTRUCOES.get(chave_pagina)
    if not dados:
        return

    if chave_pagina == "validacao_equals":
        caminho_pdf = Path(__file__).resolve().parent / "manuais" / "Manual_Validacao_Equals_Demonstrativo.pdf"
        col_pdf, col_sharepoint = st.columns([1, 1], gap="small")
        with col_pdf:
            if caminho_pdf.is_file():
                st.download_button(
                    label="📘 Baixar manual PDF demonstrativo",
                    data=caminho_pdf.read_bytes(),
                    file_name="Manual_Validacao_Equals_Demonstrativo.pdf",
                    mime="application/pdf",
                    help="Baixe a versão demonstrativa do passo a passo da Validação Equals.",
                    use_container_width=True,
                    key="download_manual_pdf_validacao_equals",
                )
            else:
                st.warning("O PDF demonstrativo não foi localizado na pasta manuais do projeto.")
        with col_sharepoint:
            if hasattr(st, "link_button"):
                st.link_button(
                    "📂 Abrir pasta de manuais no SharePoint",
                    url=SHAREPOINT_MANUAIS_EQUALS_URL,
                    help="Abre a pasta compartilhada indicada para armazenar os manuais S.I.N.",
                    use_container_width=True,
                )
            else:
                st.markdown(
                    f'<a href="{SHAREPOINT_MANUAIS_EQUALS_URL}" target="_blank" '
                    'rel="noopener noreferrer">📂 Abrir pasta de manuais no SharePoint</a>',
                    unsafe_allow_html=True,
                )
        st.caption(
            "Manual demonstrativo v0.1. O botão do SharePoint abre a pasta de destino; "
            "após publicar o PDF aprovado, o link poderá ser substituído pelo endereço direto do documento."
        )
        return

    if chave_pagina in ("fb75", "validacao_sap"):
        col_txt, col_sharepoint = st.columns([1, 1], gap="small")
        with col_txt:
            st.download_button(
                label="📘 Baixar instruções",
                data=dados["texto"].encode("utf-8-sig"),
                file_name=f"Instrucoes_{dados['nome']}.txt",
                mime="text/plain; charset=utf-8",
                help=("Baixe o passo a passo do Lançamento SAP (FB75)." if chave_pagina == "fb75" else "Baixe as orientações do Check das Baixas SAP (FBL3N + FBL5N)."),
                use_container_width=True,
                key=f"download_instrucoes_{chave_pagina}_sharepoint",
            )
        with col_sharepoint:
            st.link_button(
                "📂 Abrir pasta de manuais no SharePoint",
                url=SHAREPOINT_MANUAIS_EQUALS_URL,
                help="Abre a mesma pasta corporativa de manuais e instruções utilizada nas demais páginas.",
                use_container_width=True,
            )
        return

    st.download_button(
        label="📘 Baixar instruções",
        data=dados["texto"].encode("utf-8-sig"),
        file_name=f"Instrucoes_{dados['nome']}.txt",
        mime="text/plain; charset=utf-8",
        help=f"Baixe as instruções de uso da página: {dados['titulo']}.",
        use_container_width=True,
        key=f"download_instrucoes_{chave_pagina}",
    )
