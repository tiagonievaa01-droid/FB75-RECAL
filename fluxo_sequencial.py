"""Estado auditável das etapas do S.I.N. Portal CAR, separado por semana.

O Supabase mantém o histórico compartilhado dos resultados por período. A navegação
entre páginas permanece livre; as proteções de execução continuam nos motores de
conciliação e nos botões que realizam ações operacionais.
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
    """Prioriza a semana escolhida para retomada nesta sessão; senão usa a semana global."""
    retomada = st.session_state.get("sin_retomada_por_periodo")
    if isinstance(retomada, dict):
        inicio = _parse_data_periodo(retomada.get("periodo_inicio"))
        fim = _parse_data_periodo(retomada.get("periodo_fim"))
        if inicio and fim and fim >= inicio:
            periodo = (inicio, fim)
            st.session_state["sin_portal_car_periodo_global_cache"] = {
                "at": time.time(), "periodo": periodo,
            }
            return periodo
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


def _marcar_etapas_pendentes_global(
    nomes: list[str], detalhe: str, periodo: tuple[Any, Any] | None = None,
) -> None:
    periodo = periodo or _periodo_selecionado()
    if not periodo:
        return
    for nome in nomes:
        _persistir_estado_global(
            nome, {"concluida": False, "token": "", "detalhe": detalhe},
            periodo=periodo,
        )


def _invalidar_etapas_posteriores(etapa: str, periodo: tuple[Any, Any] | None = None) -> None:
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
    _marcar_etapas_pendentes_global(
        posteriores, f"Etapa reiniciada após nova execução de {etapa}.", periodo=periodo,
    )
    st.session_state[_CHAVE_ESTADO] = estado
    try:
        from recuperacao_execucao import salvar_fluxo_persistente
        salvar_fluxo_persistente(estado, etapa_atual=etapa)
    except Exception:
        # A indisponibilidade do backup não deve interromper o fluxo operacional.
        pass


def invalidar_fluxo_desde(etapa: str, periodo: tuple[Any, Any] | None = None) -> None:
    """Reinicia a etapa indicada e todas as seguintes apenas no período informado."""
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
    _marcar_etapas_pendentes_global(afetadas, f"Fluxo reiniciado a partir da etapa {etapa}.", periodo=periodo)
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
    """Registra o estado auditável da etapa para o período informado, sem bloquear navegação."""
    nomes = [nome for nome, _ in ETAPAS_FLUXO]
    if etapa not in nomes:
        raise ValueError(f"Etapa desconhecida no fluxo: {etapa}")

    estado = _estado()
    periodo_alvo = periodo or _periodo_selecionado()
    anterior_global: dict[str, Any] = {}
    estado_compartilhado_disponivel = False
    if periodo_alvo:
        try:
            compartilhado_periodo, estado_compartilhado_disponivel = _estado_compartilhado(periodo_alvo)
            anterior_global = compartilhado_periodo.get(etapa, {}) if isinstance(compartilhado_periodo, dict) else {}
        except Exception:
            anterior_global = {}
    # O estado local só pode ser reaproveitado quando a operação pertence ao
    # período atualmente ativo. Para uma semana histórica, a sessão pode conter
    # resultados de outra semana e não deve invalidá-los por engano.
    periodo_ativo = _periodo_selecionado()
    mesmo_periodo_ativo = bool(
        periodo_alvo and periodo_ativo
        and periodo_alvo[0] == periodo_ativo[0]
        and periodo_alvo[1] == periodo_ativo[1]
    )
    anterior_local = estado.get(etapa, {}) if mesmo_periodo_ativo and isinstance(estado.get(etapa), dict) else {}
    anterior = (
        anterior_global if isinstance(anterior_global, dict) and anterior_global
        else (anterior_local if mesmo_periodo_ativo and not estado_compartilhado_disponivel else {})
    )
    token_novo = str(token or anterior.get("token") or "")
    token_mudou = bool(anterior.get("token") and token_novo and anterior.get("token") != token_novo)

    transicao_para_pendente = bool(anterior.get("concluida")) and not bool(concluida)
    if token_mudou or transicao_para_pendente:
        _invalidar_etapas_posteriores(etapa, periodo=periodo_alvo)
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


def etapa_liberada(etapa: str) -> bool:
    """Mantém todas as páginas acessíveis; o histórico continua sinalizando conclusão.

    O fluxo sequencial passa a ser orientativo/auditável, não um bloqueio de navegação.
    A validação de cada operação continua sob responsabilidade do botão e do motor
    específico da página, sem impedir a consulta de semanas já encerradas.
    """
    return any(nome == etapa for nome, _ in ETAPAS_FLUXO)


def titulo_menu_fluxo(etapa: str, titulo: str) -> str:
    """Exibe check quando existe conclusão persistida; nunca coloca cadeado."""
    registro = _registro_etapa_atual(etapa)
    if bool(registro.get("concluida")):
        return f"✅ {titulo}"
    return titulo


def exigir_etapa(etapa: str) -> None:
    """Compatibilidade: páginas antigas chamam esta função, agora sem bloquear."""
    if not any(nome == etapa for nome, _ in ETAPAS_FLUXO):
        raise ValueError(f"Etapa desconhecida no fluxo: {etapa}")
    return


def confirmar_recalendarizacao(periodo: tuple[Any, Any] | None = None) -> bool:
    """Grava primeiro o evento central e só então confirma o estado do fluxo.

    registrar_etapa pode provocar st.rerun(); por isso, o evento auditável deve
    ser persistido antes dessa chamada, caso contrário a execução pode ser
    interrompida antes de registrar recalendarizacao_confirmada.
    """
    token = gerar_token_execucao("recalendarizacao-confirmada", len(st.session_state))
    periodo_alvo = periodo or _periodo_selecionado()
    if not periodo_alvo:
        st.session_state["historico_central_erro_recalendarizacao"] = (
            "Período semanal não identificado. A Recalendarização não foi confirmada."
        )
        return False

    try:
        from historico_central import registrar_evento_etapa
        registrar_evento_etapa(
            etapa="recalendarizacao", evento="recalendarizacao_confirmada",
            status="confirmada_pelo_operador", data_inicio=periodo_alvo[0], data_fim=periodo_alvo[1],
            run_token=token, usuario=str(st.session_state.get("usuario_logado", "")),
            detalhe="Conclusão da recalendarização confirmada explicitamente pelo operador.",
        )
    except Exception as exc:
        st.session_state["historico_central_erro_recalendarizacao"] = str(exc)
        return False

    st.session_state.pop("historico_central_erro_recalendarizacao", None)
    registrar_etapa(
        "recalendarizacao", True,
        detalhe="Conclusão confirmada pelo operador no módulo de recalendarização.",
        token=token, periodo=periodo_alvo,
    )
    return True
