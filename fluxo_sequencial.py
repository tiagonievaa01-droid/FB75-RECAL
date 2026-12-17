"""Controle sequencial compartilhado das etapas do S.I.N. Portal CAR.

O Supabase é a única fonte de verdade dos cadeados e do período operacional.
Nenhuma sessão individual pode liberar uma etapa para si sem publicar o estado
central, evitando que usuários diferentes vejam travas diferentes.
"""
from __future__ import annotations

import hashlib
import time
from typing import Any

import streamlit as st

ETAPAS_FLUXO = [
    ("montar_dados", "Montar Relatório Semanal"),
    ("validacao_equals", "Validação Equals"),
    ("validacao_baixa_automatica", "Validação de Baixa Automática"),
    ("fb75", "Lançamento FB75"),
    ("validacao_sap", "Validação SAP"),
    ("recalendarizacao", "Recalendarização"),
    ("validacao_sap_adq", "Validação SAP x ADQ"),
]

_CHAVE_ESTADO = "sin_portal_car_fluxo_sequencial"
# Etapas que compõem o fechamento sequencial. Quando todas estão concluídas,
# a semana fica permanentemente consultável, sem reabrir cadeados ao navegar.
_ETAPAS_FECHAMENTO_SEMANAL = (
    "montar_dados",
    "validacao_equals",
    "validacao_baixa_automatica",
    "fb75",
    "validacao_sap",
)
_ETAPAS_SEM_TRAVA = {"recalendarizacao", "validacao_sap_adq"}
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


def _periodo_selecionado() -> tuple[Any, Any] | None:
    """Obtém exclusivamente o período global do portal, igual para todos."""
    cache = st.session_state.get("sin_portal_car_periodo_global_cache") or {}
    agora = time.time()
    if isinstance(cache, dict) and agora - float(cache.get("at", 0)) < 1.5:
        return cache.get("periodo")
    try:
        from historico_central import consultar_periodo_ativo_global
        global_periodo = consultar_periodo_ativo_global()
        if global_periodo:
            inicio = _parse_data_periodo(global_periodo.get("periodo_inicio"))
            fim = _parse_data_periodo(global_periodo.get("periodo_fim"))
            if inicio and fim and fim >= inicio:
                periodo = (inicio, fim)
                st.session_state["sin_portal_car_periodo_global_cache"] = {"at": agora, "periodo": periodo}
                return periodo
        st.session_state["sin_portal_car_periodo_global_cache"] = {"at": agora, "periodo": None}
    except Exception as exc:
        st.session_state["sin_portal_car_periodo_global_erro"] = str(exc)
        st.session_state["sin_portal_car_periodo_global_cache"] = {"at": agora, "periodo": None}
    return None


def _estado_compartilhado(periodo: tuple[Any, Any] | None = None) -> tuple[dict[str, dict[str, Any]], bool]:
    """Lê estado global; reconstrói somente ausências a partir dos eventos persistidos."""
    periodo = periodo or _periodo_selecionado()
    if not periodo:
        return {}, False
    inicio, fim = periodo
    cache = st.session_state.get("sin_portal_car_fluxo_global_cache", {})
    agora = time.time()
    cache_key = (inicio.isoformat(), fim.isoformat())
    if isinstance(cache, dict) and cache.get("key") == cache_key and agora - float(cache.get("at", 0)) < 1.0:
        return cache.get("rows", {}), bool(cache.get("ok"))
    try:
        from historico_central import sincronizar_estado_fluxo_com_eventos
        # Backfill de estados criados antes da tabela de fluxo. Não usa
        # session_state de Tiago, Vitor ou qualquer outro usuário.
        compartilhado = sincronizar_estado_fluxo_com_eventos(inicio, fim)
        st.session_state["sin_portal_car_fluxo_global_cache"] = {
            "key": cache_key, "at": agora, "rows": compartilhado, "ok": True
        }
        st.session_state.pop("sin_portal_car_fluxo_global_erro", None)
        return compartilhado, True
    except Exception as exc:
        st.session_state["sin_portal_car_fluxo_global_erro"] = str(exc)
        return {}, False


def _registro_etapa_atual(etapa: str) -> dict[str, Any]:
    periodo = _periodo_selecionado()
    compartilhado, disponivel = _estado_compartilhado(periodo)
    if disponivel:
        return compartilhado.get(etapa, {})
    return {}


def _persistir_estado_global(etapa: str, registro: dict[str, Any], periodo: tuple[Any, Any] | None = None) -> bool:
    periodo = periodo or _periodo_selecionado()
    if not periodo:
        return False
    try:
        from historico_central import salvar_estado_etapa_periodo
        salvar_estado_etapa_periodo(
            data_inicio=periodo[0], data_fim=periodo[1], etapa=etapa,
            concluida=bool(registro.get("concluida")), token=str(registro.get("token") or ""),
            detalhe=str(registro.get("detalhe") or ""), usuario=str(st.session_state.get("usuario_logado", "")),
        )
        st.session_state.pop("sin_portal_car_fluxo_global_cache", None)
        return True
    except Exception as exc:
        st.session_state["sin_portal_car_fluxo_global_erro"] = str(exc)
        return False


def _marcar_etapas_pendentes_global(nomes: list[str], detalhe: str) -> None:
    periodo = _periodo_selecionado()
    if not periodo:
        return
    for nome in nomes:
        _persistir_estado_global(nome, {"concluida": False, "token": "", "detalhe": detalhe})


def _invalidar_etapas_posteriores(etapa: str) -> None:
    nomes = [nome for nome, _ in ETAPAS_FLUXO]
    if etapa not in nomes:
        return
    indice = nomes.index(etapa)
    estado = _estado()
    posteriores = nomes[indice + 1:]
    for nome in posteriores:
        estado.pop(nome, None)
        for chave_resultado in _RESULTADOS_POR_ETAPA.get(nome, []):
            st.session_state.pop(chave_resultado, None)
    _marcar_etapas_pendentes_global(posteriores, f"Etapa reiniciada após nova execução de {etapa}.")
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
    afetadas = nomes[indice:]
    for nome in afetadas:
        estado.pop(nome, None)
        for chave_resultado in _RESULTADOS_POR_ETAPA.get(nome, []):
            st.session_state.pop(chave_resultado, None)
    _marcar_etapas_pendentes_global(afetadas, f"Fluxo reiniciado a partir da etapa {etapa}.")
    st.session_state[_CHAVE_ESTADO] = estado
    try:
        from recuperacao_execucao import salvar_fluxo_persistente
        salvar_fluxo_persistente(estado, etapa_atual=etapa)
    except Exception:
        pass


def registrar_etapa(
    etapa: str, concluida: bool, detalhe: str = "", token: str | None = None,
    periodo: tuple[Any, Any] | None = None,
) -> None:
    """Registra conclusão; qualquer nova execução ou falha bloqueia as sucessoras."""
    nomes = [nome for nome, _ in ETAPAS_FLUXO]
    if etapa not in nomes:
        raise ValueError(f"Etapa desconhecida no fluxo: {etapa}")

    estado = _estado()
    periodo_alvo = periodo or _periodo_selecionado()
    if periodo_alvo:
        try:
            from historico_central import salvar_periodo_ativo_global
            salvar_periodo_ativo_global(
                data_inicio=periodo_alvo[0], data_fim=periodo_alvo[1],
                usuario=str(st.session_state.get("usuario_logado", "")),
            )
            st.session_state.pop("sin_portal_car_fluxo_global_cache", None)
            st.session_state.pop("sin_portal_car_periodo_global_cache", None)
        except Exception as exc:
            st.session_state["sin_portal_car_periodo_global_erro"] = str(exc)
    anterior_global = _registro_etapa_atual(etapa)
    anterior_local = estado.get(etapa, {}) if isinstance(estado.get(etapa), dict) else {}
    anterior = anterior_global if isinstance(anterior_global, dict) and anterior_global else anterior_local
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
    persistido_global = _persistir_estado_global(etapa, novo_registro, periodo_alvo)
    if not persistido_global:
        st.session_state["sin_portal_car_fluxo_global_erro"] = st.session_state.get(
            "sin_portal_car_fluxo_global_erro", "Não foi possível gravar o estado compartilhado no Supabase."
        )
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
    """Liberação global: exige evidência registrada no Supabase, compartilhada por todos."""
    periodo = _periodo_selecionado()
    if not periodo:
        return False
    inicio, fim = periodo
    try:
        from historico_central import periodo_tem_baixa_confirmada
        return periodo_tem_baixa_confirmada(inicio, fim)
    except Exception as exc:
        st.session_state["sin_portal_car_baixa_global_erro"] = str(exc)
        # Falha fechada: uma sessão isolada não pode destravar os demais usuários.
        return False


def etapa_concluida(etapa: str) -> bool:
    """A conclusão válida para o portal é sempre a registrada no estado global."""
    periodo = _periodo_selecionado()
    compartilhado, disponivel = _estado_compartilhado(periodo)
    if not disponivel:
        return False
    registro = compartilhado.get(etapa, {})
    return bool(registro.get("concluida")) if isinstance(registro, dict) else False


def _semana_com_fechamento_concluido(estados_globais: dict[str, dict[str, Any]]) -> bool:
    """Identifica semana já fechada nas cinco etapas sequenciais obrigatórias."""
    return all(
        bool((estados_globais.get(nome) or {}).get("concluida"))
        for nome in _ETAPAS_FECHAMENTO_SEMANAL
    )


def etapa_liberada(etapa: str) -> bool:
    nomes = [nome for nome, _ in ETAPAS_FLUXO]
    if etapa not in nomes:
        return False
    # Estas duas páginas são de consulta/tratamento complementar e nunca entram
    # na cadeia de cadeados. Seu check verde continua condicionado à conclusão.
    if etapa in _ETAPAS_SEM_TRAVA:
        return True
    indice = nomes.index(etapa)
    if indice == 0:
        return True
    estados_globais, disponivel = _estado_compartilhado()
    # Falha fechada: sem leitura central não pode haver liberação individual.
    if not disponivel:
        return False
    # Semana totalmente fechada permanece aberta para consulta/revisão em todas
    # as etapas; selecionar uma semana sem fechamento volta a aplicar a sequência.
    if _semana_com_fechamento_concluido(estados_globais):
        return True
    return all(
        bool((estados_globais.get(nome) or {}).get("concluida", False))
        for nome in nomes[:indice]
    )

def titulo_menu_fluxo(etapa: str, titulo: str) -> str:
    """Exibe concluído, liberado ou cadeado no menu conforme o fluxo atual."""
    registro = _registro_etapa_atual(etapa)
    if etapa in {"recalendarizacao", "validacao_sap_adq"}:
        if etapa_concluida(etapa):
            return f"✅ {titulo}"
        return titulo if etapa_liberada(etapa) else f"🔒 {titulo}"
    if bool(registro.get("concluida")):
        return f"✅ {titulo}"
    return titulo if etapa_liberada(etapa) else f"🔒 {titulo}"


def exigir_etapa(etapa: str) -> None:
    """Bloqueia a página antes de mostrar uploads/ações, se faltarem etapas."""
    if etapa_liberada(etapa):
        return
    _, estado_global_disponivel = _estado_compartilhado()
    if not estado_global_disponivel and etapa != ETAPAS_FLUXO[0][0]:
        st.error("O controle compartilhado do portal não pôde ser consultado no Supabase. Para impedir liberações diferentes entre usuários, esta etapa permanece bloqueada até a conexão e as tabelas de sincronização serem confirmadas.")
        st.caption("Verifique se foi executado o SQL de sincronização compartilhada e se SUPABASE_SERVICE_ROLE_KEY está configurada nos Secrets do Streamlit.")
        st.stop()
    nomes = [nome for nome, _ in ETAPAS_FLUXO]
    indice = nomes.index(etapa)
    estados_globais, disponivel = _estado_compartilhado()
    estado = _estado()
    mapa_estado = estados_globais if disponivel else {}
    pendentes = [
        rotulo for nome, rotulo in ETAPAS_FLUXO[:indice]
        if not bool(mapa_estado.get(nome, {}).get("concluida"))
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
