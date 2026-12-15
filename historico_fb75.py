"""Persistência do histórico de validações da página Lançamento SAP (FB75).

O histórico é separado da sessão corrente: permite consultar validações já feitas
para semanas anteriores sem reexecutar o cruzamento nem liberar novamente o robô.
A persistência usa Supabase PostgREST e a chave privada já usada pelo Portal CAR.
"""
from __future__ import annotations

import datetime as dt
import json
from typing import Any

import pandas as pd
import requests

from historico_relatorio_semanal import _config_supabase, _headers_json, periodo_semanal_mes

TABELA_HISTORICO_FB75 = "historico_validacoes_fb75"


def _df_records(df: pd.DataFrame | None) -> list[dict[str, Any]]:
    if df is None or df.empty:
        return []
    # O round-trip via JSON remove NaN/NaT e converte escalares NumPy para tipos JSON.
    return json.loads(df.to_json(orient="records", date_format="iso", force_ascii=False))


def _valor_total_aprovado(df_ok: pd.DataFrame | None) -> float:
    if df_ok is None or df_ok.empty or "valor_total_num" not in df_ok.columns:
        return 0.0
    return round(float(pd.to_numeric(df_ok["valor_total_num"], errors="coerce").fillna(0).sum()), 2)


def _qtd_parcelas(df_ok: pd.DataFrame | None) -> int:
    if df_ok is None or df_ok.empty or "qtd_parcelas" not in df_ok.columns:
        return 0
    return int(pd.to_numeric(df_ok["qtd_parcelas"], errors="coerce").fillna(0).sum())


def registrar_historico_fb75(
    *,
    run_token: str,
    data_inicio: dt.date,
    data_fim: dt.date,
    usuario: str,
    df_ok: pd.DataFrame,
    df_div: pd.DataFrame,
) -> dict[str, Any]:
    """Cria/atualiza um snapshot de validação por período e assinatura de arquivos."""
    if not run_token:
        raise ValueError("Token da validação FB75 não informado.")
    if data_fim < data_inicio:
        raise ValueError("O fim do período não pode ser anterior ao início.")

    _, _, semana_ref = periodo_semanal_mes(data_inicio)
    aprovados = _df_records(df_ok)
    divergencias = _df_records(df_div)
    resultado = {
        "aprovados": aprovados,
        "divergencias": divergencias,
        "qtd_aprovadas": len(aprovados),
        "qtd_divergencias": len(divergencias),
        "valor_aprovado": _valor_total_aprovado(df_ok),
        "qtd_parcelas": _qtd_parcelas(df_ok),
        "total_avaliado": len(aprovados) + len(divergencias),
        "status": "100% APROVADA" if aprovados and not divergencias else "COM DIVERGÊNCIAS",
    }
    payload = {
        "run_token": str(run_token),
        "periodo_inicio": data_inicio.isoformat(),
        "periodo_fim": data_fim.isoformat(),
        "ano_ref": int(data_inicio.year),
        "mes_ref": int(data_inicio.month),
        "semana_ref": int(semana_ref),
        "usuario": str(usuario or "").strip().lower(),
        "status": resultado["status"],
        "qtd_aprovadas": resultado["qtd_aprovadas"],
        "qtd_divergencias": resultado["qtd_divergencias"],
        "valor_aprovado": resultado["valor_aprovado"],
        "qtd_parcelas": resultado["qtd_parcelas"],
        "resultado": resultado,
    }
    base_url, key = _config_supabase()
    headers = _headers_json(key)
    headers["Prefer"] = "resolution=merge-duplicates,return=representation"
    response = requests.post(
        f"{base_url}/rest/v1/{TABELA_HISTORICO_FB75}",
        headers=headers,
        params={"on_conflict": "run_token"},
        json=payload,
        timeout=35,
    )
    if not response.ok:
        raise RuntimeError(
            f"Não foi possível registrar o histórico FB75 (HTTP {response.status_code}). "
            "Execute o SQL supabase/historico_validacoes_fb75.sql no Supabase e confira a chave privada do servidor."
        )
    try:
        rows = response.json()
    except Exception:
        rows = []
    return rows[0] if isinstance(rows, list) and rows else payload


def consultar_historico_fb75(data_inicio: dt.date, data_fim: dt.date, limite: int = 20) -> list[dict[str, Any]]:
    """Consulta versões do histórico para o intervalo exato selecionado."""
    base_url, key = _config_supabase()
    headers = _headers_json(key)
    params = {
        "select": (
            "id,run_token,periodo_inicio,periodo_fim,ano_ref,mes_ref,semana_ref,usuario,"
            "status,qtd_aprovadas,qtd_divergencias,valor_aprovado,qtd_parcelas,resultado,criado_em"
        ),
        "periodo_inicio": f"eq.{data_inicio.isoformat()}",
        "periodo_fim": f"eq.{data_fim.isoformat()}",
        "order": "criado_em.desc",
        "limit": str(max(1, min(int(limite), 50))),
    }
    response = requests.get(
        f"{base_url}/rest/v1/{TABELA_HISTORICO_FB75}",
        headers=headers,
        params=params,
        timeout=25,
    )
    if not response.ok:
        raise RuntimeError(
            f"Não foi possível consultar o histórico FB75 (HTTP {response.status_code}). "
            "Verifique se o SQL supabase/historico_validacoes_fb75.sql foi executado."
        )
    data = response.json()
    return data if isinstance(data, list) else []


def renderizar_historico_fb75(registros: list[dict[str, Any]]) -> None:
    """Exibe versões salvas como consulta histórica; nunca libera o robô a partir do histórico."""
    if not registros:
        return
    import streamlit as st

    st.markdown("### Histórico de validação FB75 para o período selecionado")
    st.caption("Consulta somente leitura de execuções anteriores. O histórico não libera nem executa o robô novamente.")
    for idx, registro in enumerate(registros, start=1):
        resultado = registro.get("resultado") or {}
        status = str(registro.get("status") or resultado.get("status") or "Histórico")
        titulo = (
            f"Versão {idx} — {status} — {registro.get('criado_em', '')} — "
            f"{registro.get('usuario') or 'usuário não identificado'}"
        )
        with st.expander(titulo, expanded=(idx == 1)):
            c1, c2, c3, c4 = st.columns(4)
            c1.metric("Vendas aprovadas", int(registro.get("qtd_aprovadas", resultado.get("qtd_aprovadas", 0)) or 0))
            c2.metric("Divergências", int(registro.get("qtd_divergencias", resultado.get("qtd_divergencias", 0)) or 0))
            c3.metric("Valor aprovado", f"R$ {float(registro.get('valor_aprovado', resultado.get('valor_aprovado', 0)) or 0):,.2f}".replace(",", "X").replace(".", ",").replace("X", "."))
            c4.metric("Parcelas", int(registro.get("qtd_parcelas", resultado.get("qtd_parcelas", 0)) or 0))
            aprovados = resultado.get("aprovados") or []
            divergencias = resultado.get("divergencias") or []
            if aprovados:
                st.markdown("**Vendas aprovadas na validação histórica**")
                st.dataframe(pd.DataFrame(aprovados), use_container_width=True, hide_index=True)
            if divergencias:
                st.markdown("**Divergências registradas na validação histórica**")
                st.dataframe(pd.DataFrame(divergencias), use_container_width=True, hide_index=True)
            st.caption(f"Período: {registro.get('periodo_inicio')} a {registro.get('periodo_fim')} | Token: {str(registro.get('run_token', ''))[:16]}")
