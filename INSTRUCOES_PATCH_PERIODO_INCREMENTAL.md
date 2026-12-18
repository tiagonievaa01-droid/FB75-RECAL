# Patch — correção da consulta de semanas com cargas incrementais

## Arquivo a substituir
- `historico_central.py` (raiz do projeto)

## Problema corrigido
A consulta histórica filtrava somente `periodo_inicio` e `periodo_fim` exatos. Em cargas incrementais, esses campos podem representar a janela do arquivo importado, e não a semana calendário das vendas. Assim, vendas de 11–12/12 gravadas sob 11–13/12 não entravam na consulta da Semana 2 (07–13/12).

## Nova regra
1. Inclui transações cuja `data_venda` (ou data equivalente no `payload`) esteja dentro da semana solicitada, mesmo que o período de armazenamento seja diferente.
2. Mantém compatibilidade com registros antigos sem data de venda, desde que o período armazenado coincida exatamente.
3. Não altera transações, valores, status, tokens ou eventos no Supabase. É somente uma mudança na consulta.

## Aplicação
1. Faça backup do `historico_central.py` atual.
2. Extraia o patch na raiz do repositório, substituindo somente esse arquivo.
3. Faça commit e push para publicar no Streamlit.

A normalização dos 89 registros da Semana 2 já foi feita diretamente no Supabase e auditada no evento 187. Este patch evita que novas cargas incrementais de outras semanas voltem a ficar fora dos indicadores.
