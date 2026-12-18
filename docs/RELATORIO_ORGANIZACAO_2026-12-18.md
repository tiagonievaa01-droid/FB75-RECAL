# Relatório de organização do repositório — 18/12/2026

## Origem
- Arquivo recebido: `FB75-RECAL (20).zip`
- SHA-256 do ZIP recebido: `3a38577b9fe312c2ad5450d2bdc2aa365447ee784d3ecc4b690c4b1ad9322d49`
- Itens no ZIP original: 104

## Resultado
- Arquivos Python verificados byte a byte: 29 — **todos preservados** (o utilitário `test_supabase_connection.py` foi apenas movido para `tools/`).
- `app.py` e os dois arquivos de `pages/` permaneceram nos mesmos caminhos.
- Nenhuma regra/motor Python foi alterado.
- Os documentos foram classificados em `docs/` por assunto.
- O manual Equals foi movido para `manuais/`, que é o caminho já utilizado em `instrucoes_uso.py`.
- Os scripts SQL foram centralizados em `supabase/`; as cópias idênticas que estavam na raiz foram consolidadas. O SQL de histórico FB75 foi colocado no caminho `supabase/historico_validacoes_fb75.sql` já referenciado pelo módulo `historico_fb75.py`.
- Foi criado um README principal, um índice de arquitetura, e READMEs para `manuais/` e `supabase/`.

## Validações executadas
- Integridade do ZIP original (`testzip`): aprovada.
- Compilação dos 29 arquivos Python (`compileall`): aprovada.
- Verificação byte a byte dos módulos Python existentes: aprovada.
- Conferência dos caminhos do manual, SQLs, pacote histórico, páginas Streamlit e HTMLs: aprovada.

## Limites desta entrega
- Esta entrega organiza pastas e documentação; não altera lógica de negócio nem executa o portal contra Supabase/Streamlit Cloud.
- Os módulos Python operacionais permanecem na raiz porque há muitos imports absolutos e caminhos baseados em `__file__`. A migração para `modules/` exige refatoração própria e testes funcionais de regressão; não foi misturada a esta organização.
- O arquivo `dados_historicos/IMPORTACAO_SEMANA_1.zip` contém dados financeiros/identificadores SAP e permanece no pacote porque o importador atual depende desse caminho. **O repositório GitHub deve permanecer privado. Não publique este pacote em repositório público.**
