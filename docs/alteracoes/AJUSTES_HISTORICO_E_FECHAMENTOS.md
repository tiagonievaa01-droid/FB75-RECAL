# S.I.N. Portal CAR — Ajustes de histórico e fechamento

**Versão de trabalho:** 18/12/2026  
**Base:** `FB75-RECAL-main (18)(1).zip`

## O que foi ajustado

### Navegação e consulta histórica
- As etapas do portal permanecem acessíveis sem exigir a conclusão das etapas anteriores apenas para abrir a página.
- Os bloqueios de navegação foram removidos; as verificações de integridade que protegem operações financeiras e comandos de execução SAP continuam ativas nos respectivos motores.
- A escolha de uma data antiga nas páginas de Montagem, Check das Baixas e Validação SAP x ADQ é uma consulta local. Ela não altera o período operacional compartilhado.
- A seleção de 07/12/2026 ou 12/12/2026 aponta para a mesma semana 2: **07/12/2026 a 13/12/2026**.
- Na Montagem, o botão **Consultar histórico** abre o histórico de Relatórios Semanais. Há também um link para o indicador histórico das etapas.

### Iniciar nova semana
- O botão **Iniciar nova semana** cria uma nova execução, limpa os dados temporários da interface e avança um dia após o fim do período operacional ativo.
- Partindo da semana 2 (07–13/12/2026), inicia a semana 3 (14–20/12/2026).
- A execução e os arquivos da semana anterior não são apagados.
- Selecionar uma semana antiga para consulta não aciona esse avanço.

### Fechamento semanal — Check das Baixas SAP
- A página Check apresenta **Fechamento Concluído** e **Fechamento Pendente**.
- O botão de conclusão só é habilitado quando o último resultado do Check para a semana está registrado como 100% conciliado.
- Cada alteração grava no histórico central o status, o e-mail autenticado, o nome de exibição derivado do login e a data/hora de São Paulo. Após o fechamento, os controles de pendente/concluído ficam inativos para evitar reabertura acidental.

### Fechar Mês — Validação SAP x ADQ
- A página apresenta a visão de todas as semanas-calendário do mês, inclusive semanas sem histórico, e as pendências de cada uma.
- **Fechar Mês** só é habilitado quando todas as semanas-calendário possuem fechamento semanal concluído, Check SAP em 100%, Recalendarização confirmada, SAP x ADQ em 100% e as três aprovações semanais registradas.
- O portal gera um ZIP com capa/termo de aprovação, avaliação mensal, eventos e validações por semana, transações históricas, XLSM semanal disponível, uploads/artefatos recuperados das execuções, relatórios Check (PDF/XLSX), resultados SAP x ADQ (JSON/PDF/DOCX), histórico FB75 e índice de evidências SharePoint.
- As aprovações semanais seguem a sequência Tiago Nieva → Vitor Noronha → Andressa Porto, cada uma vinculada ao login autenticado correspondente.
- O dossiê mensal fica disponível para download e é liberado para assinatura final pelo login `fernanda.sousa@sinimplantsystem.com`. Após o aceite, o ZIP assinado recebe o termo PDF, JSON e TXT, com usuário, data/hora e hash do dossiê original.

## Observações importantes

1. A assinatura implementada é um **registro de aprovação eletrônica interna vinculado ao login do portal**. Não equivale a certificado ou assinatura digital ICP-Brasil.
2. As evidências SharePoint são indexadas com nome e link no dossiê. A cópia binária dos prints que estejam exclusivamente no SharePoint depende da integração OAuth/Graph. A configuração do Client Secret foi deliberadamente deixada para a próxima etapa, conforme combinado.
3. Não foi criada uma tabela SQL nova nesta alteração. O portal utiliza o histórico central, o histórico de execuções e o bucket privado que já fazem parte da arquitetura atual. A instalação precisa manter os objetos/configurações previstos nos scripts existentes em `supabase/`.
4. O ambiente de edição não tinha Streamlit nem acesso às credenciais Supabase/SharePoint. Portanto, a aplicação não foi inicializada contra os serviços reais nesta etapa. Foram executados testes de compilação, testes de lógica com dados simulados e teste integrado simulado de criação/assinatura do ZIP.

## Testes executados

- `python -m compileall -q` em todos os módulos Python do projeto.
- Mapeamento das datas 07/12 e 12/12/2026 para a semana 2 (07–13/12/2026).
- Mapeamento de 14/12/2026 para a semana 3 (14–20/12/2026).
- Isolamento de estado: reprocessamento histórico da semana 2 não grava alterações na semana ativa 3.
- Teste do mês com cinco semanas, bloqueio quando falta fechamento semanal ou Recalendarização e geração simulada dos PDFs semanal e mensal.
- A sequência de assinatura semanal e a assinatura final mensal foram validadas na lógica do fluxo; a execução real de logins depende da publicação conectada ao Supabase.


**Complemento de 18/12/2026:** consulte também `AJUSTES_REGRA_FECHAMENTO_SEMANAL_E_APROVACOES.md`, que detalha a regra atual de histórico somente leitura, retomada, somatória por intervalo e assinatura semanal/mensal.
