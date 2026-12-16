CORREÇÃO DEFINITIVA — REGISTRO DO COMPONENTE DA RECALENDARIZAÇÃO
Data: 16/12/2026

CAUSA TRATADA
O componente da Recalendarização era declarado dentro do script da página
multipágina. O componente de atualização global já era declarado no app.py.
A correção centraliza o registro dos dois componentes em componentes_portal.py,
importado pelo app.py principal. A página Recalendarização apenas reutiliza a
instância já registrada, evitando um segundo registro durante a execução da página.

ARQUIVOS DO PATCH
1. app.py — importa o componente global do módulo central.
2. validacao_recalendarizacao_page.py — reutiliza a instância compartilhada.
3. componentes_portal.py — novo módulo de registro único dos dois componentes.

INSTALAÇÃO
Copie os três arquivos para a raiz do repositório, no mesmo nível de app.py.
Substitua app.py e validacao_recalendarizacao_page.py; adicione componentes_portal.py.
Faça commit/push e aguarde o deploy do Streamlit.

NÃO SUBSTITUIR
- Recalendarizacao_SIN.html
- recalendarizacao_component/index.html
- portal_sync_component/index.html
- SQL ou tabelas do Supabase
- motores de conciliação ou regras de negócio

O HTML aprovado e as duas pastas de componentes permanecem inalterados.

TESTES LOCAIS REALIZADOS
- Compilação dos 23 arquivos Python: sem erros.
- Verificação dos dois diretórios absolutos e respectivos index.html: OK.
- Teste isolado do módulo com stub do Streamlit: dois componentes registrados uma
  única vez e reutilizados pelo módulo em importações seguintes.

A homologação final depende do deploy real no Streamlit Cloud.
