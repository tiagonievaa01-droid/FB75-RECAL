CORREÇÃO — SINCRONIZAÇÃO GLOBAL SEM INTERROMPER PROCESSAMENTOS

CAUSA IDENTIFICADA
O componente portal_sync_component enviava `streamlit:setComponentValue` a cada
10 segundos. Como era chamado diretamente no fluxo principal do app.py, cada
pulso provocava um rerun integral do Streamlit. Durante operações demoradas, esse
rerun podia interromper a execução Python em andamento, deixando a execução salva
como `em_andamento` e exibindo repetidamente a opção de retomar.

CORREÇÃO
- Removida a chamada periódica do componente de sincronização do fluxo principal.
- Criado `sincronizacao_global.py` com `st.fragment(run_every=10)`.
- O fragmento consulta o estado global do Supabase somente para leitura.
- A atualização automática redesenha somente o resumo do estado na sidebar.
- O menu nativo pode ser reconstruído por ação explícita em "Atualizar navegação agora".
- A consulta periódica não grava, não altera cadeados e não modifica `portal_car_execucoes`.
- O componente da Recalendarização permanece registrado uma única vez no app principal.

ARQUIVOS DO PATCH
1. `app.py` — substituir.
2. `componentes_portal.py` — substituir.
3. `sincronizacao_global.py` — adicionar na raiz, ao lado de app.py.
4. `requirements.txt` — substituir; requer Streamlit >= 1.37.0.

NÃO É NECESSÁRIO EXECUTAR SQL.
Não substituir `Recalendarizacao_SIN.html`, `recalendarizacao_component/index.html`,
`fluxo_sequencial.py`, `recuperacao_execucao.py`, motores de conciliação ou registros
recuperados no Supabase.

HOMOLOGAÇÃO
1. Tiago inicia um processamento novo e deixa a execução passar de 10 segundos.
2. Confirmar que não ocorre rerun integral e que o processamento segue até o fim.
3. Vitor abre o painel lateral "Ver situação global das etapas" e confere os estados.
4. Ao concluir uma etapa no primeiro usuário, o resumo do segundo atualiza em até
   aproximadamente 10 segundos, sem interromper o processamento de nenhum deles.
5. Para atualizar os títulos/cadeados do menu nativo imediatamente, usar o botão
   "Atualizar navegação agora" fora de um processamento em andamento.
