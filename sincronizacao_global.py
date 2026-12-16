"""Monitor de estado compartilhado sem interromper execuções do Streamlit.

O monitor usa st.fragment(run_every=10) para consultar o Supabase em uma
execução parcial. Diferentemente de um componente que altera seu valor a cada
intervalo, o fragmento não provoca rerun do app inteiro e não reinicia cálculos,
uploads, formulários ou pontos de retomada em andamento.
"""
from __future__ import annotations

import datetime as dt
import streamlit as st

from fluxo_sequencial import ETAPAS_FLUXO


def _consultar_estado_global_somente_leitura() -> tuple[str, str, dict, bool]:
    """Consulta período e etapas compartilhados sem executar backfill/escrita."""
    from historico_central import (
        _rest_get_local,
        TABELA_FLUXO_CONTROLE,
        consultar_estado_etapas_periodo,
    )

    # Consulta REST direta para o monitor não executar a função de recuperação
    # legado, que pode recriar o período global quando a tabela está vazia.
    periodos = _rest_get_local(TABELA_FLUXO_CONTROLE, {
        "select": "id,periodo_inicio,periodo_fim",
        "id": "eq.principal",
        "limit": "1",
    })
    periodo = periodos[0] if periodos else None
    if not periodo:
        return "", "", {}, False

    inicio_txt = str(periodo.get("periodo_inicio") or "")[:10]
    fim_txt = str(periodo.get("periodo_fim") or "")[:10]
    if not inicio_txt or not fim_txt:
        return inicio_txt, fim_txt, {}, False

    inicio = dt.date.fromisoformat(inicio_txt)
    fim = dt.date.fromisoformat(fim_txt)
    etapas = consultar_estado_etapas_periodo(inicio, fim)
    return inicio_txt, fim_txt, etapas, True


def _renderizar_fragmento_estado_global() -> None:
    """Renderiza um resumo compacto que atualiza sem rerun da aplicação."""
    try:
        inicio, fim, estados, ok = _consultar_estado_global_somente_leitura()
        if not ok:
            st.caption("Estado compartilhado: aguardando período operacional.")
            return

        def _esta_concluida(registro: dict) -> bool:
            valor = (registro or {}).get("concluida")
            return valor is True or str(valor).strip().lower() in {"true", "1", "sim"}

        concluidas = sum(
            1 for nome, _ in ETAPAS_FLUXO
            if _esta_concluida(estados.get(nome) or {})
        )
        total = len(ETAPAS_FLUXO)
        st.caption(
            f"🌐 Estado compartilhado • {inicio[8:10]}/{inicio[5:7]}–"
            f"{fim[8:10]}/{fim[5:7]} • {concluidas}/{total} etapas concluídas"
        )

        with st.expander("Ver situação global das etapas", expanded=False):
            for nome, rotulo in ETAPAS_FLUXO:
                registro = estados.get(nome) or {}
                if _esta_concluida(registro):
                    simbolo, situacao = "✅", "Concluída"
                elif nome in estados:
                    simbolo, situacao = "🔒", "Pendente"
                else:
                    simbolo, situacao = "⚪", "Ainda sem registro"
                st.caption(f"{simbolo} {rotulo}: {situacao}")

            if st.button(
                "Atualizar navegação agora",
                key="sin_global_refresh_manual",
                use_container_width=True,
            ):
                # O rerun integral ocorre somente por ação explícita do usuário.
                st.rerun(scope="app")
    except Exception:
        # Uma falha do monitor não pode interromper o processamento operacional.
        st.caption("Estado compartilhado: consulta temporariamente indisponível.")


if hasattr(st, "fragment"):
    _monitor_fragmento = st.fragment(run_every=10)(_renderizar_fragmento_estado_global)
else:  # Compatibilidade defensiva; requirements.txt exige Streamlit >= 1.37.
    _monitor_fragmento = _renderizar_fragmento_estado_global


def renderizar_monitor_sincronizacao_global() -> None:
    """Deve ser chamado dentro de `with st.sidebar:` no app principal."""
    _monitor_fragmento()
