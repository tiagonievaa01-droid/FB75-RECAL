"""Controle sequencial das etapas do S.I.N. Portal CAR.

A liberação é mantida apenas na sessão atual do Streamlit. Cada etapa posterior
fica indisponível até a etapa imediatamente anterior ter sido executada e
concluída sem divergências pendentes.
"""
from __future__ import annotations

import hashlib
from typing import Any

import streamlit as st

ETAPAS_FLUXO = [
    ("montar_dados", "Montar Dados Adquirentes"),
    ("validacao_equals", "Validação Equals"),
    ("validacao_baixa_automatica", "Validação de Baixa Automática"),
    ("fb75", "Lançamento FB75"),
    ("validacao_sap", "Validação SAP"),
    ("recalendarizacao", "Recalendarização"),
    ("validacao_sap_adq", "Validação SAP x ADQ"),
]

_CHAVE_ESTADO = "sin_portal_car_fluxo_sequencial"
_RESULTADOS_POR_ETAPA = {
    "montar_dados": ["montagem_dados_ultimo_resultado", "mb_ultimo_resultado", "validacao_baixa_auto_ultimo_resultado", "fb75_ultimo_resultado", "vb_ultimo_resultado", "vsxadq_ultimo_resultado"],
    "validacao_equals": ["validacao_baixa_auto_ultimo_resultado", "fb75_ultimo_resultado", "vb_ultimo_resultado", "vsxadq_ultimo_resultado"],
    "validacao_baixa_automatica": ["fb75_ultimo_resultado", "vb_ultimo_resultado", "vsxadq_ultimo_resultado"],
    "fb75": ["vb_ultimo_resultado", "vsxadq_ultimo_resultado"],
    "validacao_sap": ["recalendarizacao_confirmada", "vsxadq_ultimo_resultado"],
    "recalendarizacao": ["vsxadq_ultimo_resultado"],
    "validacao_sap_adq": [],
}


def gerar_token_execucao(*valores: Any) -> str:
    """Gera uma assinatura determinística para arquivos, opções e correções."""
    digest = hashlib.sha256()

    def adicionar(valor: Any) -> None:
        if valor is None:
            digest.update(b"<NONE>")
        elif isinstance(valor, bytes):
            digest.update(valor)
        elif isinstance(valor, bytearray):
            digest.update(bytes(valor))
        elif isinstance(valor, dict):
            for chave in sorted(valor, key=lambda x: str(x)):
                adicionar(str(chave))
                adicionar(valor[chave])
        elif isinstance(valor, (list, tuple, set)):
            for item in valor:
                adicionar(item)
        else:
            digest.update(str(valor).encode("utf-8", errors="replace"))
        digest.update(b"\0")

    for item in valores:
        adicionar(item)
    return digest.hexdigest()


def _estado() -> dict:
    atual = st.session_state.get(_CHAVE_ESTADO)
    if not isinstance(atual, dict):
        atual = {}
        st.session_state[_CHAVE_ESTADO] = atual
    return atual


def _invalidar_etapas_posteriores(etapa: str) -> None:
    nomes = [nome for nome, _ in ETAPAS_FLUXO]
    if etapa not in nomes:
        return
    indice = nomes.index(etapa)
    estado = _estado()
    for nome in nomes[indice + 1:]:
        estado.pop(nome, None)
        for chave_resultado in _RESULTADOS_POR_ETAPA.get(nome, []):
            st.session_state.pop(chave_resultado, None)
    st.session_state[_CHAVE_ESTADO] = estado
    try:
        from recuperacao_execucao import salvar_fluxo_persistente
        salvar_fluxo_persistente(estado, etapa_atual=etapa)
    except Exception:
        # A indisponibilidade do backup não deve interromper o fluxo operacional.
        pass


def invalidar_fluxo_desde(etapa: str) -> None:
    """Reinicia a etapa indicada e todas as etapas seguintes."""
    nomes = [nome for nome, _ in ETAPAS_FLUXO]
    if etapa not in nomes:
        return
    estado = _estado()
    indice = nomes.index(etapa)
    for nome in nomes[indice:]:
        estado.pop(nome, None)
        for chave_resultado in _RESULTADOS_POR_ETAPA.get(nome, []):
            st.session_state.pop(chave_resultado, None)
    st.session_state[_CHAVE_ESTADO] = estado
    try:
        from recuperacao_execucao import salvar_fluxo_persistente
        salvar_fluxo_persistente(estado, etapa_atual=etapa)
    except Exception:
        pass


def registrar_etapa(etapa: str, concluida: bool, detalhe: str = "", token: str | None = None) -> None:
    """Registra conclusão; qualquer nova execução ou falha bloqueia as sucessoras."""
    nomes = [nome for nome, _ in ETAPAS_FLUXO]
    if etapa not in nomes:
        raise ValueError(f"Etapa desconhecida no fluxo: {etapa}")

    estado = _estado()
    anterior = estado.get(etapa, {}) if isinstance(estado.get(etapa), dict) else {}
    token_novo = str(token or anterior.get("token") or "")
    token_mudou = bool(anterior.get("token") and token_novo and anterior.get("token") != token_novo)

    if token_mudou or not concluida:
        _invalidar_etapas_posteriores(etapa)
        estado = _estado()

    novo_registro = {
        "concluida": bool(concluida),
        "detalhe": str(detalhe or ""),
        "token": token_novo,
    }
    houve_alteracao = (
        bool(anterior.get("concluida")) != bool(concluida)
        or str(anterior.get("token") or "") != token_novo
        or str(anterior.get("detalhe") or "") != str(detalhe or "")
    )
    estado[etapa] = novo_registro
    st.session_state[_CHAVE_ESTADO] = estado
    if houve_alteracao:
        try:
            from recuperacao_execucao import salvar_fluxo_persistente
            salvar_fluxo_persistente(estado, etapa_atual=etapa)
        except Exception:
            # O backup é best-effort; nunca bloqueia uma conciliação já funcional.
            pass

    # Recria o menu na mesma interação para atualizar os cadeados imediatamente.
    # Na execução seguinte o estado já estará igual, portanto não entra em loop.
    if houve_alteracao:
        st.rerun()


def etapa_liberada(etapa: str) -> bool:
    nomes = [nome for nome, _ in ETAPAS_FLUXO]
    if etapa not in nomes:
        return False
    indice = nomes.index(etapa)
    estado = _estado()
    return all(bool(estado.get(nome, {}).get("concluida")) for nome in nomes[:indice])


def titulo_menu_fluxo(etapa: str, titulo: str) -> str:
    """Exibe concluído, liberado ou cadeado no menu conforme o fluxo atual."""
    registro = _estado().get(etapa, {})
    if bool(registro.get("concluida")):
        return f"✅ {titulo}"
    return titulo if etapa_liberada(etapa) else f"🔒 {titulo}"


def exigir_etapa(etapa: str) -> None:
    """Bloqueia a página antes de mostrar uploads/ações, se faltarem etapas."""
    if etapa_liberada(etapa):
        return
    nomes = [nome for nome, _ in ETAPAS_FLUXO]
    indice = nomes.index(etapa)
    estado = _estado()
    pendentes = [
        rotulo for nome, rotulo in ETAPAS_FLUXO[:indice]
        if not bool(estado.get(nome, {}).get("concluida"))
    ]
    st.warning("🔒 Esta página está bloqueada. Conclua a etapa anterior com 100% de conciliação e sem divergências pendentes para liberar o próximo passo.")
    st.info("Etapa(s) que ainda precisa(m) ser concluída(s): " + " → ".join(pendentes))
    st.caption("O bloqueio impede uploads, reprocessamentos e downloads desta etapa até a conclusão do fluxo anterior.")
    st.stop()


def confirmar_recalendarizacao() -> None:
    """Marca o módulo HTML como concluído após confirmação explícita do operador."""
    registrar_etapa(
        "recalendarizacao",
        True,
        detalhe="Conclusão confirmada pelo operador no módulo de recalendarização.",
        token=gerar_token_execucao("recalendarizacao-confirmada", len(st.session_state)),
    )
