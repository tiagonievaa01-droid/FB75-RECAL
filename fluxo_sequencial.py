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


def _parse_data_periodo(valor: Any):
    import datetime as dt
    texto = str(valor or "").strip()
    if not texto:
        return None
    for formato in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y"):
        try:
            return dt.datetime.strptime(texto[:10], formato).date()
        except Exception:
            pass
    return None


def _periodo_selecionado() -> tuple[Any, Any] | None:
    """Obtém o período ativo sem solicitar novos dados ao operador."""
    try:
        from recuperacao_execucao import contexto_execucao
        contexto = contexto_execucao() or {}
    except Exception:
        contexto = {}
    resultado_baixa = st.session_state.get("validacao_baixa_auto_ultimo_resultado") or {}
    candidatos = [
        (contexto.get("portal_periodo_ativo_inicio"), contexto.get("portal_periodo_ativo_fim")),
        (resultado_baixa.get("data_ini"), resultado_baixa.get("data_fim")),
        (contexto.get("check_baixas_periodo_inicio"), contexto.get("check_baixas_periodo_fim")),
        (contexto.get("periodo_inicio"), contexto.get("periodo_fim")),
        (contexto.get("fb75_periodo_inicio"), contexto.get("fb75_periodo_fim")),
        (st.session_state.get("fb75_periodo_inicio"), st.session_state.get("fb75_periodo_fim")),
    ]
    periodos_check = contexto.get("check_baixas_periodos") or {}
    if isinstance(periodos_check, dict):
        ordenados = sorted(
            [v for v in periodos_check.values() if isinstance(v, dict)],
            key=lambda v: str(v.get("data_ref") or v.get("periodo_inicio") or ""),
            reverse=True,
        )
        if ordenados:
            candidatos.append((ordenados[0].get("periodo_inicio"), ordenados[0].get("periodo_fim")))
    for inicio_bruto, fim_bruto in candidatos:
        inicio = _parse_data_periodo(inicio_bruto)
        fim = _parse_data_periodo(fim_bruto)
        if inicio and fim and fim >= inicio:
            return inicio, fim
    return None


def _xlsm_tem_baixa_confirmada_local(xlsm_bytes: Any, inicio, fim) -> bool:
    if not isinstance(xlsm_bytes, (bytes, bytearray)) or not xlsm_bytes:
        return False
    try:
        from historico_central import _ler_xml_planilha, _date_iso, _normalizar_texto
        registros = _ler_xml_planilha(bytes(xlsm_bytes), "Dados_Adquirentes")
        status_confirmados = {"BAIXAAUTOMATICA", "CREDITOMANUAL", "CREDITOINTERNACIONAL"}
        for linha in registros:
            status = _normalizar_texto(linha.get("STATUS", ""))
            data = _date_iso(linha.get("TRANSACAO", linha.get("DATA VENDA", "")))
            if status in status_confirmados and data:
                data_obj = _parse_data_periodo(data)
                if data_obj and inicio <= data_obj <= fim:
                    return True
    except Exception:
        return False
    return False


def _ha_baixa_confirmada_no_periodo() -> bool:
    periodo = _periodo_selecionado()
    if not periodo:
        return False
    inicio, fim = periodo
    # Resultado FBL5N e XLSM atualizado após auditoria FB75 são fontes locais
    # verificáveis. A validação prévia FB75, isoladamente, não é evidência de baixa.
    resultado_baixa = st.session_state.get("validacao_baixa_auto_ultimo_resultado") or {}
    if _xlsm_tem_baixa_confirmada_local(resultado_baixa.get("xlsm_final"), inicio, fim):
        return True
    resultado_fb75 = st.session_state.get("fb75_xlsm_atualizado_resultado") or {}
    if _xlsm_tem_baixa_confirmada_local(resultado_fb75.get("bytes"), inicio, fim):
        return True
    resultado_montagem = st.session_state.get("montagem_dados_ultimo_resultado") or {}
    if _xlsm_tem_baixa_confirmada_local(resultado_montagem.get("xlsm_out"), inicio, fim):
        return True
    try:
        from historico_central import periodo_tem_baixa_confirmada
        return periodo_tem_baixa_confirmada(inicio, fim)
    except Exception:
        # O histórico central pode ainda não estar implantado no Supabase.
        return False


def etapa_liberada(etapa: str) -> bool:
    nomes = [nome for nome, _ in ETAPAS_FLUXO]
    if etapa not in nomes:
        return False
    # Recalendarização e SAP x ADQ têm uma condição de liberação conjunta:
    # basta uma venda da semana com baixa comprovada no XLSM pós-FBL5N ou no
    # resultado pós-auditoria FB75 (log + FBL3N). As demais etapas mantêm a
    # cadeia sequencial original sem qualquer alteração.
    if etapa in {"recalendarizacao", "validacao_sap_adq"}:
        return _ha_baixa_confirmada_no_periodo()
    indice = nomes.index(etapa)
    estado = _estado()
    return all(bool(estado.get(nome, {}).get("concluida")) for nome in nomes[:indice])


def titulo_menu_fluxo(etapa: str, titulo: str) -> str:
    """Exibe concluído, liberado ou cadeado no menu conforme o fluxo atual."""
    registro = _estado().get(etapa, {})
    if etapa in {"recalendarizacao", "validacao_sap_adq"}:
        # O acesso dessas telas depende do período ativo, não de um check anterior.
        return titulo if etapa_liberada(etapa) else f"🔒 {titulo}"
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
    if etapa in {"recalendarizacao", "validacao_sap_adq"}:
        st.warning("🔒 Esta página e a Validação SAP x ADQ são liberadas em conjunto quando houver ao menos uma baixa confirmada no período selecionado.")
        st.info("Confirmações aceitas: Baixa Automática registrada no XLSM pós-FBL5N ou Crédito Manual/Internacional após auditoria do log e conferência exata na FBL3N.")
        st.caption("Validação prévia FB75, justificativas e downloads do VBScript não contam como baixa confirmada.")
        st.stop()
    st.warning("🔒 Esta página está bloqueada. Conclua a etapa anterior com 100% de conciliação e sem divergências pendentes para liberar o próximo passo.")
    st.info("Etapa(s) que ainda precisa(m) ser concluída(s): " + " → ".join(pendentes))
    st.caption("O bloqueio impede uploads, reprocessamentos e downloads desta etapa até a conclusão do fluxo anterior.")
    st.stop()


def confirmar_recalendarizacao() -> None:
    """Marca a etapa e registra o evento histórico após confirmação explícita."""
    token = gerar_token_execucao("recalendarizacao-confirmada", len(st.session_state))
    registrar_etapa(
        "recalendarizacao", True,
        detalhe="Conclusão confirmada pelo operador no módulo de recalendarização.",
        token=token,
    )
    periodo = _periodo_selecionado()
    if periodo:
        try:
            from historico_central import registrar_evento_etapa
            registrar_evento_etapa(
                etapa="recalendarizacao", evento="recalendarizacao_confirmada",
                status="confirmada_pelo_operador", data_inicio=periodo[0], data_fim=periodo[1],
                run_token=token, usuario=str(st.session_state.get("usuario_logado", "")),
                detalhe="Conclusão da recalendarização confirmada explicitamente pelo operador.",
            )
        except Exception as exc:
            st.session_state["historico_central_erro_recalendarizacao"] = str(exc)
