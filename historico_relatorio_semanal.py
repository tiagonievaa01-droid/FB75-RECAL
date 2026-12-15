"""Persistência e consulta do histórico dos Relatórios Semanais S.I.N. Portal CAR.

A persistência utiliza Supabase Storage (arquivo XLSM) e PostgREST (metadados).
O bucket e a tabela são provisionados pelo SQL em supabase/historico_relatorio_semanal.sql.
"""
from __future__ import annotations

import base64
import datetime as dt
import hashlib
import json
import os
from typing import Any
from urllib.parse import quote

import requests
import streamlit as st

from auth_supabase import _supabase_config, _supabase_headers

BUCKET_HISTORICO = "relatorios-semanais"
TABELA_HISTORICO = "historico_relatorios_semanais"
MIME_XLSM = "application/vnd.ms-excel.sheet.macroEnabled.12"

STATUS_PADRAO = (
    "Crédito Manual",
    "Baixa Automática",
    "Crédito Internacional",
    "Estorno Parcial",
    "Estorno Total",
    "Creditar",
)

MESES_PT = {
    1: "Janeiro", 2: "Fevereiro", 3: "Março", 4: "Abril",
    5: "Maio", 6: "Junho", 7: "Julho", 8: "Agosto",
    9: "Setembro", 10: "Outubro", 11: "Novembro", 12: "Dezembro",
}


def hoje_sao_paulo() -> dt.date:
    try:
        from zoneinfo import ZoneInfo
        return dt.datetime.now(ZoneInfo("America/Sao_Paulo")).date()
    except Exception:
        return dt.date.today()


def data_ultimo_domingo_concluido(data_atual: dt.date | None = None) -> dt.date:
    """Último domingo estritamente anterior à data atual."""
    data_atual = data_atual or hoje_sao_paulo()
    dias_desde_domingo = (data_atual.weekday() + 1) % 7
    if dias_desde_domingo == 0:
        dias_desde_domingo = 7
    return data_atual - dt.timedelta(days=dias_desde_domingo)


def periodo_semanal_mes(data_ref: dt.date) -> tuple[dt.date, dt.date, int]:
    """Divide cada mês em semanas de segunda a domingo, com primeira semana parcial.

    Exemplo de dezembro/2026: 01-06 (semana 1), 07-13 (semana 2),
    14-20 (semana 3), 21-27 (semana 4), 28-31 (semana 5).
    """
    primeiro = data_ref.replace(day=1)
    if data_ref.month == 12:
        primeiro_proximo = dt.date(data_ref.year + 1, 1, 1)
    else:
        primeiro_proximo = dt.date(data_ref.year, data_ref.month + 1, 1)
    ultimo = primeiro_proximo - dt.timedelta(days=1)

    dias_ate_domingo = (6 - primeiro.weekday()) % 7
    fim_primeira = min(primeiro + dt.timedelta(days=dias_ate_domingo), ultimo)
    if data_ref <= fim_primeira:
        return primeiro, fim_primeira, 1

    inicio_segunda = fim_primeira + dt.timedelta(days=1)
    deslocamento = (data_ref - inicio_segunda).days
    numero = 2 + deslocamento // 7
    inicio = inicio_segunda + dt.timedelta(days=(numero - 2) * 7)
    fim = min(inicio + dt.timedelta(days=6), ultimo)
    return inicio, fim, numero


def _config_supabase() -> tuple[str, str]:
    """Obtém URL e chave privilegiada somente do ambiente seguro do servidor.

    O restante do portal pode autenticar com uma chave pública/anon. Para o
    histórico privado, priorizamos uma chave de servidor separada e só
    reutilizamos a chave geral quando ela é comprovadamente privada.
    """
    cfg = _supabase_config()
    if not cfg:
        raise RuntimeError(
            "A conexão Supabase não está configurada no servidor. Configure SUPABASE_URL e as credenciais do Supabase."
        )
    base_url, chave_geral = cfg

    chave_privada = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "").strip()
    if not chave_privada:
        try:
            chave_privada = str(
                st.secrets.get("supabase", {}).get("service_role_key", "")
            ).strip()
        except Exception:
            chave_privada = ""
    if chave_privada:
        return base_url, chave_privada

    # Compatibilidade: permite reutilizar a chave configurada se for uma
    # chave secreta Supabase (sb_secret_) ou um JWT com role=service_role.
    if chave_geral.startswith("sb_secret_"):
        return base_url, chave_geral
    partes = chave_geral.split(".")
    if len(partes) == 3:
        try:
            payload_b64 = partes[1] + "=" * (-len(partes[1]) % 4)
            payload = json.loads(base64.urlsafe_b64decode(payload_b64.encode("ascii")))
            if payload.get("role") == "service_role":
                return base_url, chave_geral
        except Exception:
            pass

    raise RuntimeError(
        "O histórico precisa de uma chave privada do Supabase. Configure "
        "SUPABASE_SERVICE_ROLE_KEY no ambiente do servidor ou "
        "[supabase].service_role_key no Streamlit Secrets. A chave pública/anon "
        "do aplicativo não tem permissão para gravar no histórico privado."
    )


def _headers_json(key: str) -> dict[str, str]:
    headers = _supabase_headers(key)
    headers["Content-Type"] = "application/json"
    headers["Prefer"] = "return=representation"
    return headers


def _url_storage(base_url: str, storage_path: str) -> str:
    return f"{base_url}/storage/v1/object/{BUCKET_HISTORICO}/{quote(storage_path, safe='/')}"


def persistir_relatorio_semanal(
    *,
    xlsm_bytes: bytes,
    run_token: str,
    data_inicio: dt.date,
    data_fim: dt.date,
    semana_ref: int,
    resumo: dict[str, Any],
    usuario: str = "",
) -> dict[str, Any]:
    """Armazena o XLSM no bucket privado e registra seus metadados no Supabase."""
    if not xlsm_bytes:
        raise ValueError("O arquivo XLSM consolidado está vazio.")
    if not run_token:
        raise ValueError("Não foi possível identificar a execução que gerou o relatório.")

    base_url, key = _config_supabase()
    token_historico = hashlib.sha256(run_token.encode("utf-8") + xlsm_bytes).hexdigest()
    ano, mes = data_inicio.year, data_inicio.month
    arquivo_nome = (
        f"Relatorio_Semanal_{ano}_{mes:02d}_Semana_{semana_ref}_"
        f"{data_inicio:%d-%m}_{data_fim:%d-%m}.xlsm"
    )
    storage_path = f"{ano}/{mes:02d}/semana-{semana_ref:02d}/{token_historico}.xlsm"

    headers_storage = _supabase_headers(key)
    headers_storage["Content-Type"] = MIME_XLSM
    headers_storage["x-upsert"] = "true"
    headers_storage.pop("Prefer", None)
    response_storage = requests.post(
        _url_storage(base_url, storage_path),
        headers=headers_storage,
        data=xlsm_bytes,
        timeout=(15, 180),
    )
    if not response_storage.ok:
        raise RuntimeError(
            f"Falha ao armazenar o XLSM no Supabase Storage (HTTP {response_storage.status_code}). "
            "Confira o bucket e as permissões descritas no SQL do projeto."
        )

    payload = {
        "run_token": token_historico,
        "ano_ref": ano,
        "mes_ref": mes,
        "semana_ref": int(semana_ref),
        "data_inicio": data_inicio.isoformat(),
        "data_fim": data_fim.isoformat(),
        "usuario": (usuario or "").strip().lower(),
        "arquivo_nome": arquivo_nome,
        "storage_path": storage_path,
        "quantidade_registros": int(resumo.get("quantidade_registros", 0) or 0),
        "valor_total": round(float(resumo.get("valor_total", 0) or 0), 2),
        "resumo_status": resumo.get("status", {}),
    }
    headers_db = _headers_json(key)
    headers_db["Prefer"] = "resolution=merge-duplicates,return=representation"
    response_db = requests.post(
        f"{base_url}/rest/v1/{TABELA_HISTORICO}",
        headers=headers_db,
        params={"on_conflict": "run_token"},
        json=payload,
        timeout=30,
    )
    if not response_db.ok:
        raise RuntimeError(
            f"O arquivo foi enviado ao Storage, mas o histórico não pôde ser registrado (HTTP {response_db.status_code}). "
            "Execute o SQL supabase/historico_relatorio_semanal.sql no Supabase e tente novamente."
        )
    try:
        rows = response_db.json()
    except Exception:
        rows = []
    return rows[0] if isinstance(rows, list) and rows else payload


def consultar_historico(
    *,
    data_ref: dt.date,
    abrangencia: str = "Mês",
) -> list[dict[str, Any]]:
    base_url, key = _config_supabase()
    params: dict[str, str] = {
        "select": (
            "id,run_token,ano_ref,mes_ref,semana_ref,data_inicio,data_fim,gerado_em,"
            "usuario,arquivo_nome,storage_path,quantidade_registros,valor_total,resumo_status"
        ),
        "order": "data_inicio.asc,gerado_em.desc",
        "limit": "500",
    }
    if abrangencia == "Semana":
        params["data_inicio"] = f"lte.{data_ref.isoformat()}"
        params["data_fim"] = f"gte.{data_ref.isoformat()}"
    elif abrangencia == "Ano":
        params["ano_ref"] = f"eq.{data_ref.year}"
    else:
        params["ano_ref"] = f"eq.{data_ref.year}"
        params["mes_ref"] = f"eq.{data_ref.month}"

    response = requests.get(
        f"{base_url}/rest/v1/{TABELA_HISTORICO}",
        headers=_headers_json(key),
        params=params,
        timeout=25,
    )
    if not response.ok:
        raise RuntimeError(
            f"Não foi possível consultar o histórico (HTTP {response.status_code}). "
            "Verifique se a tabela foi criada pelo SQL do projeto."
        )
    data = response.json()
    return data if isinstance(data, list) else []


def baixar_relatorio_historico(storage_path: str) -> bytes:
    base_url, key = _config_supabase()
    headers = _supabase_headers(key)
    response = requests.get(
        _url_storage(base_url, storage_path),
        headers=headers,
        timeout=(15, 180),
    )
    if not response.ok:
        raise RuntimeError(
            f"Não foi possível baixar a versão histórica (HTTP {response.status_code})."
        )
    return response.content


def _formatar_data_iso(valor: str) -> str:
    try:
        return dt.date.fromisoformat(str(valor)[:10]).strftime("%d/%m/%Y")
    except Exception:
        return str(valor or "")


def renderizar_historico_relatorios() -> None:
    """Renderiza calendário e histórico mensal/anual com download da versão salva."""
    with st.expander("Histórico dos Relatórios Semanais", expanded=False):
        c1, c2 = st.columns([1, 1])
        with c1:
            data_ref = st.date_input(
                "Calendário do histórico",
                value=hoje_sao_paulo(),
                format="DD/MM/YYYY",
                key="montagem_historico_data_ref",
            )
        with c2:
            abrangencia = st.selectbox(
                "Consultar por",
                ["Semana", "Mês", "Ano"],
                index=1,
                key="montagem_historico_abrangencia",
            )

        if abrangencia == "Semana":
            ini, fim, semana = periodo_semanal_mes(data_ref)
            st.caption(f"Semana {semana} — {ini:%d/%m/%Y} a {fim:%d/%m/%Y}")
        elif abrangencia == "Mês":
            st.caption(f"{MESES_PT[data_ref.month]} de {data_ref.year}")
        else:
            st.caption(f"Ano de {data_ref.year}")

        try:
            registros = consultar_historico(data_ref=data_ref, abrangencia=abrangencia)
        except Exception as exc:
            st.info(
                "O histórico persistente depende da criação da tabela e do bucket no Supabase. "
                "Execute uma vez o arquivo **supabase/historico_relatorio_semanal.sql** no SQL Editor do projeto."
            )
            st.caption(f"Detalhe técnico: {exc}")
            return

        if not registros:
            st.info("Nenhum Relatório Semanal foi registrado para o período selecionado.")
            return

        linhas = []
        for item in registros:
            resumo = item.get("resumo_status") or {}
            if isinstance(resumo, str):
                try:
                    resumo = json.loads(resumo)
                except Exception:
                    resumo = {}
            status = resumo.get("status", resumo) if isinstance(resumo, dict) else {}
            linhas.append({
                "Ano": item.get("ano_ref"),
                "Mês": MESES_PT.get(int(item.get("mes_ref") or 0), ""),
                "Semana": f"Semana {item.get('semana_ref')}",
                "Período": f"{_formatar_data_iso(item.get('data_inicio'))} a {_formatar_data_iso(item.get('data_fim'))}",
                "Gerado em": str(item.get("gerado_em") or "")[:19].replace("T", " "),
                "Registros": item.get("quantidade_registros", 0),
                "Valor": item.get("valor_total", 0),
                "Crédito Manual": status.get("Crédito Manual", 0) if isinstance(status, dict) else 0,
                "Baixa Automática": status.get("Baixa Automática", 0) if isinstance(status, dict) else 0,
                "Crédito Internacional": status.get("Crédito Internacional", 0) if isinstance(status, dict) else 0,
                "Estorno Parcial": status.get("Estorno Parcial", 0) if isinstance(status, dict) else 0,
                "Estorno Total": status.get("Estorno Total", 0) if isinstance(status, dict) else 0,
                "Creditar": status.get("Creditar", 0) if isinstance(status, dict) else 0,
            })
        st.dataframe(linhas, use_container_width=True, hide_index=True)

        opcoes = list(range(len(registros)))
        escolhido = st.selectbox(
            "Versão para baixar",
            options=opcoes,
            format_func=lambda i: (
                f"{registros[i].get('arquivo_nome', 'Relatório')} • "
                f"{str(registros[i].get('gerado_em') or '')[:19].replace('T', ' ')}"
            ),
            key="montagem_historico_versao_selecionada",
        )
        registro = registros[escolhido]
        try:
            with st.spinner("Carregando relatório do histórico..."):
                arquivo = baixar_relatorio_historico(registro.get("storage_path", ""))
            st.download_button(
                "Baixar versão selecionada (.XLSM)",
                data=arquivo,
                file_name=registro.get("arquivo_nome") or "Relatorio_Semanal.xlsm",
                mime=MIME_XLSM,
                key=f"historico_semana_download_{registro.get('id', escolhido)}",
            )
        except Exception as exc:
            st.error(f"Não foi possível disponibilizar o arquivo histórico: {exc}")


def callback_registrar_historico_montagem(
    run_token: str,
    data_inicio_iso: str,
    data_fim_iso: str,
    semana_ref: int,
    resumo: dict[str, Any],
) -> None:
    """Callback do download; grava o XLSM antes de finalizar o download."""
    status_key = "montagem_historico_ultimo_status"
    try:
        resultado = st.session_state.get("montagem_dados_ultimo_resultado") or {}
        if not resultado.get("montagem_100"):
            raise RuntimeError(
                "O relatório só entra no histórico após zerar divergências e IDs provisórios 800921."
            )
        arquivo = resultado.get("xlsm_out")
        if not arquivo:
            raise RuntimeError("O XLSM consolidado não está disponível nesta sessão.")
        registro = persistir_relatorio_semanal(
            xlsm_bytes=arquivo,
            run_token=run_token,
            data_inicio=dt.date.fromisoformat(data_inicio_iso),
            data_fim=dt.date.fromisoformat(data_fim_iso),
            semana_ref=semana_ref,
            resumo=resumo,
            usuario=str(st.session_state.get("usuario_logado", "")),
        )
        st.session_state[status_key] = {
            "ok": True,
            "run_token": run_token,
            "arquivo_nome": registro.get("arquivo_nome"),
            "mensagem": "Relatório Semanal registrado no histórico permanente.",
        }
    except Exception as exc:
        st.session_state[status_key] = {
            "ok": False,
            "run_token": run_token,
            "mensagem": str(exc),
        }
