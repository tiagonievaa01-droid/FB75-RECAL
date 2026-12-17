"""Indicador Semanal - painel executivo, histórico e aprovações semanais/mensais."""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import re
import unicodedata
from typing import Any
from urllib.parse import quote

import pandas as pd
import plotly.graph_objects as go
import requests
import streamlit as st
from plotly.subplots import make_subplots

from auth_supabase import verificar_autenticacao, renderizar_controle_usuario_sidebar, _supabase_headers
from historico_central import (
    _ler_xml_planilha,
    _date_iso,
    sanitizar_registro_dashboard,
    consultar_eventos_periodo,
    consultar_transacoes_periodo,
    listar_periodos_central,
    consultar_estado_etapas_periodo,
)
from historico_relatorio_semanal import (
    _config_supabase,
    baixar_relatorio_historico,
    consultar_historico,
    hoje_sao_paulo,
    periodo_semanal_mes,
)
from historico_fb75 import consultar_historico_fb75
from fechamento_aprovacoes import (
    APROVADORES_SEMANAIS,
    APROVADOR_MENSAL,
    criar_ou_recuperar_fechamento,
    listar_fechamentos,
    listar_assinaturas,
    baixar_pdf_fechamento,
    registrar_assinatura,
    gerar_pdf_executivo,
    gerar_certificado_assinaturas,
)
from tema_sin import (
    aplicar_tema_sin,
    renderizar_cabecalho_sin,
    renderizar_logo_sidebar,
    renderizar_rodape_sin,
)

MESES = {
    1: "Janeiro", 2: "Fevereiro", 3: "Março", 4: "Abril",
    5: "Maio", 6: "Junho", 7: "Julho", 8: "Agosto",
    9: "Setembro", 10: "Outubro", 11: "Novembro", 12: "Dezembro",
}

# Cores do Manual de Marca S.I.N., p. 42.
AZUL = "#00629D"
VERMELHO = "#C20019"
LARANJA = "#ED8C00"
CINZA_CLARO = "#D8D4D7"
CHUMBO = "#545860"
STONE = "#17613E"
PAGARME = "#82BB91"
GETNET = "#781F3A"
VERDE_OK = "#1E8E3E"

CSS_INDICADOR = """
<style>
.sin-indicator-kpi {background:#FFFFFF;border:1px solid #D8D4D7;border-top:4px solid #00629D;border-radius:11px;padding:13px 14px 12px;min-height:94px;box-shadow:0 2px 8px rgba(35,39,45,.045)}
.sin-indicator-kpi.orange {border-top-color:#ED8C00}.sin-indicator-kpi.red {border-top-color:#C20019}.sin-indicator-kpi.green {border-top-color:#1E8E3E}.sin-indicator-kpi.gray {border-top-color:#545860}
.sin-indicator-kpi .label {font-size:11px;color:#6E737D;font-weight:600;letter-spacing:.25px;text-transform:uppercase}
.sin-indicator-kpi .value {font-size:23px;line-height:1.25;color:#545860;font-weight:800;margin-top:7px;white-space:nowrap}
.sin-indicator-kpi .hint {font-size:10px;color:#8A8F98;margin-top:3px}
.sin-indicator-section {color:#00629D;font-weight:800;letter-spacing:-.2px;margin:14px 0 7px 0}
.sin-indicator-panel {background:#FFFFFF;border:1px solid #D8D4D7;border-radius:12px;padding:13px 15px;box-shadow:0 2px 8px rgba(35,39,45,.035)}
.sin-indicator-subtle {color:#6E737D;font-size:12px}
</style>
"""


def _moeda(valor: Any) -> str:
    try:
        numero = float(valor or 0)
    except Exception:
        numero = 0.0
    return "R$ " + f"{numero:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _numero(valor: Any) -> float:
    bruto = str(valor or "").strip().replace("R$", "").replace(" ", "")
    if not bruto:
        return 0.0
    if "," in bruto:
        bruto = bruto.replace(".", "").replace(",", ".")
    try:
        return float(bruto)
    except Exception:
        return 0.0


def _normalizar(valor: Any) -> str:
    texto = unicodedata.normalize("NFKD", str(valor or ""))
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    return re.sub(r"[^A-Z0-9]", "", texto.upper())


def _normalizar_adquirente(valor: Any) -> str:
    n = _normalizar(valor)
    if "STONE" in n:
        return "Stone"
    if "GETNET" in n:
        return "GetNet"
    if "PAGARME" in n or "PAGAR" in n:
        return "Pagar.me"
    return str(valor or "Não identificado").strip() or "Não identificado"


def _dados_df(registros: list[dict[str, Any]]) -> pd.DataFrame:
    linhas = []
    for registro in registros:
        payload = registro.get("payload") if isinstance(registro.get("payload"), dict) else None
        linha = dict(payload or {})
        if not linha:
            linha = {
                "PLATAFORMA": registro.get("plataforma", ""),
                "TRANSACAO": registro.get("data_venda", ""),
                "PEDIDOS": registro.get("pedido", ""),
                "ADQUIRENTE": registro.get("adquirente", ""),
                "VALOR": (int(registro.get("valor_centavos", 0) or 0) / 100),
                "REF. HOST": registro.get("ref_host", ""),
                "REF. HOST2": registro.get("ref_host2", ""),
                "BANDEIRA": registro.get("bandeira", ""),
                "CARTAO": registro.get("cartao", ""),
                "STATUS": registro.get("status_atual", ""),
                "PARCELAS": registro.get("parcelas", 0),
                "SAP": registro.get("sap_cliente", ""),
                "LANÇAMENTO": registro.get("lancamento", ""),
                "METODO PGTO": registro.get("metodo_pgto", ""),
                "OBSERVAÇÃO LOCAL": registro.get("observacao_local", ""),
                "ESTADO": registro.get("estado", ""),
            }
        else:
            linha["STATUS"] = registro.get("status_atual", linha.get("STATUS", ""))
        linha["STATUS_CONFIRMACAO"] = registro.get("status_confirmacao", "")
        linha["PERIODO_INICIO_HISTORICO"] = registro.get("periodo_inicio", "")
        linha["PERIODO_FIM_HISTORICO"] = registro.get("periodo_fim", "")
        linha["SEMANA_REF_HISTORICO"] = registro.get("semana_ref", "")
        linha["TRANSACAO_KEY_HISTORICO"] = registro.get("transacao_key", "")
        linhas.append(linha)
    df = pd.DataFrame(linhas)
    if not df.empty:
        if "ADQUIRENTE" in df.columns:
            df["ADQUIRENTE"] = df["ADQUIRENTE"].apply(_normalizar_adquirente)
        if "SEMANA_REF_HISTORICO" in df.columns:
            df["SEMANAS"] = df["SEMANA_REF_HISTORICO"].apply(
                lambda x: f"Semana {int(x)}" if str(x).strip().isdigit() else "Semana não identificada"
            )
        if "VALOR" not in df.columns:
            df["VALOR"] = 0
        df["__VALOR_NUM"] = df["VALOR"].apply(_numero)
        if "TRANSACAO" not in df.columns:
            df["TRANSACAO"] = ""
        df["__DATA"] = pd.to_datetime(df["TRANSACAO"], dayfirst=True, errors="coerce")
    return df


def _carregar_periodos_mes(ano: int, mes: int) -> list[dict[str, Any]]:
    historicos: list[dict[str, Any]] = []
    try:
        historicos = consultar_historico(data_ref=dt.date(ano, mes, 1), abrangencia="Mês") or []
    except Exception as exc:
        st.warning(f"Histórico semanal legado indisponível: {exc}")

    try:
        periodos_central = listar_periodos_central(ano, mes)
    except Exception as exc:
        periodos_central = []
        st.caption(f"Lista de períodos do histórico central indisponível: {exc}")

    por_chave: dict[tuple[str, str], dict[str, Any]] = {}
    for item in historicos:
        chave = (str(item.get("data_inicio") or item.get("periodo_inicio") or "")[:10],
                 str(item.get("data_fim") or item.get("periodo_fim") or "")[:10])
        if all(chave):
            por_chave[chave] = dict(item)
    for central in periodos_central:
        chave = (str(central.get("periodo_inicio") or "")[:10], str(central.get("periodo_fim") or "")[:10])
        if not all(chave):
            continue
        if chave not in por_chave:
            por_chave[chave] = {
                "data_inicio": chave[0], "data_fim": chave[1],
                "semana_ref": central.get("semana_ref"),
                "gerado_em": central.get("atualizado_em", ""),
                "storage_path": "", "arquivo_nome": "Snapshot central", "_origem_central": True,
            }
    saida = []
    for item in por_chave.values():
        try:
            inicio = dt.date.fromisoformat(str(item.get("data_inicio") or item.get("periodo_inicio"))[:10])
            fim = dt.date.fromisoformat(str(item.get("data_fim") or item.get("periodo_fim"))[:10])
            semana = int(item.get("semana_ref") or periodo_semanal_mes(inicio)[2])
            if inicio.year == ano and inicio.month == mes:
                item["data_inicio"] = inicio.isoformat()
                item["data_fim"] = fim.isoformat()
                item["semana_ref"] = semana
                saida.append(item)
        except Exception:
            continue
    return sorted(saida, key=lambda x: (int(x.get("semana_ref", 0)), str(x.get("gerado_em", ""))))


def _carregar_transacoes_periodo(registro: dict[str, Any]) -> list[dict[str, Any]]:
    inicio = dt.date.fromisoformat(str(registro["data_inicio"])[:10])
    fim = dt.date.fromisoformat(str(registro["data_fim"])[:10])
    try:
        rows = consultar_transacoes_periodo(inicio, fim)
        if rows:
            for row in rows:
                row.setdefault("semana_ref", registro.get("semana_ref"))
            return rows
    except Exception as exc:
        st.caption(f"Histórico central por transação indisponível para Semana {registro.get('semana_ref')}: {exc}")
    storage_path = str(registro.get("storage_path") or "")
    if storage_path:
        try:
            xlsm_bytes = baixar_relatorio_historico(storage_path)
            rows_xlsm = _ler_xml_planilha(xlsm_bytes)
            saida = []
            for row in rows_xlsm:
                data = _date_iso(row.get("TRANSACAO"))
                if data and inicio.isoformat() <= data <= fim.isoformat():
                    saida.append({
                        "payload": sanitizar_registro_dashboard(row),
                        "status_atual": row.get("STATUS", ""),
                        "periodo_inicio": inicio.isoformat(),
                        "periodo_fim": fim.isoformat(),
                        "semana_ref": registro.get("semana_ref"),
                    })
            return saida
        except Exception as exc:
            st.warning(f"Não foi possível recuperar o XLSM da Semana {registro.get('semana_ref')}: {exc}")
    return []


def _deduplicar_registros(registros: list[dict[str, Any]]) -> list[dict[str, Any]]:
    vistos: dict[str, dict[str, Any]] = {}
    for row in registros:
        chave = str(row.get("transacao_key") or "").strip()
        if not chave:
            payload = row.get("payload") if isinstance(row.get("payload"), dict) else row
            partes = [
                payload.get("ADQUIRENTE", row.get("adquirente", "")),
                payload.get("TRANSACAO", row.get("data_venda", "")),
                payload.get("AUTORIZACAO", payload.get("COD. AUTORIZACAO", row.get("autorizacao", ""))),
                payload.get("NSU", row.get("nsu", "")),
                str(payload.get("VALOR", row.get("valor_centavos", ""))),
                payload.get("PARCELAS", row.get("parcelas", "")),
                payload.get("BANDEIRA", row.get("bandeira", "")),
            ]
            chave = hashlib.sha256("|".join(_normalizar(x) for x in partes).encode("utf-8")).hexdigest()
        antigo = vistos.get(chave)
        if antigo:
            # Mantém a versão com data de atualização mais recente quando existir.
            if str(row.get("atualizado_em", "")) > str(antigo.get("atualizado_em", "")):
                vistos[chave] = row
        else:
            vistos[chave] = row
    return list(vistos.values())


def _aplicar_filtros(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty:
        return df
    st.markdown('<div class="sin-indicator-section">Indicadores (Filtro)</div>', unsafe_allow_html=True)
    colunas_filtro = [
        ("PLATAFORMA", "PLATAFORMA"),
        ("ADQUIRENTE", "ADQUIRENTE"),
        ("STATUS", "STATUS"),
        ("LANÇAMENTO", "LANÇAMENTO"),
        ("SEMANAS", "SEMANAS"),
    ]
    selecionados: dict[str, list[str]] = {}
    cols = st.columns(5)
    for col, (rotulo, campo) in zip(cols, colunas_filtro):
        if campo not in df.columns:
            continue
        opcoes = sorted({str(v).strip() for v in df[campo].dropna().tolist() if str(v).strip()})
        with col:
            selecionados[campo] = st.multiselect(
                rotulo, options=opcoes, default=opcoes,
                key=f"indicador_semanal_filtro_{campo}",
            )
    filtrado = df.copy()
    for campo, valores in selecionados.items():
        filtrado = filtrado[filtrado[campo].astype(str).str.strip().isin(valores)]
    return filtrado


def _renderizar_cards_kpi(df: pd.DataFrame) -> dict[str, Any]:
    if df.empty:
        valores = pd.Series(dtype=float)
    else:
        valores = pd.to_numeric(df.get("__VALOR_NUM", pd.Series(dtype=float)), errors="coerce").fillna(0)
    quantidade = int(len(df))
    resumo = {
        "valor_total": float(valores.sum()) if quantidade else 0.0,
        "quantidade": quantidade,
        "maior_ticket": float(valores.max()) if quantidade else 0.0,
        "menor_ticket": float(valores.min()) if quantidade else 0.0,
        "linhas": quantidade,
    }
    labels = ["Valor Total", "Quantidade de Vendas", "Maior Ticket", "Menor Ticket", "Linhas Totais"]
    vals = [_moeda(resumo["valor_total"]), f"{quantidade:,}".replace(",", "."), _moeda(resumo["maior_ticket"]), _moeda(resumo["menor_ticket"]), f"{quantidade:,}".replace(",", ".")]
    classes = ["orange", "blue", "green", "red", "gray"]
    cols = st.columns(5, gap="small")
    for col, label, value, cls in zip(cols, labels, vals, classes):
        with col:
            st.markdown(
                f'<div class="sin-indicator-kpi {cls}"><div class="label">{label}</div><div class="value">{value}</div></div>',
                unsafe_allow_html=True,
            )
    return resumo


def _resumo_fechamento(df: pd.DataFrame) -> dict[str, Any]:
    if df.empty or "STATUS" not in df.columns:
        return {"vendas_identificadas": 0, "baixas_automaticas": 0, "creditos_manuais": 0, "pendentes": 0, "cobertura": 0.0}
    normalizado = df["STATUS"].apply(_normalizar)
    estornos = {"ESTORNOTOTAL", "ESTORNOPARCIAL"}
    elegiveis = ~normalizado.isin(estornos)
    total = int(elegiveis.sum())
    baixa_auto = int((normalizado == "BAIXAAUTOMATICA").sum())
    credito_manual = int(normalizado.isin({"CREDITOMANUAL", "CREDITOINTERNACIONAL"}).sum())
    pendentes = int((normalizado == "CREDITAR").sum())
    cobertura = ((baixa_auto + credito_manual) / total * 100.0) if total else 0.0
    return {
        "vendas_identificadas": total, "baixas_automaticas": baixa_auto,
        "creditos_manuais": credito_manual, "pendentes": pendentes,
        "cobertura": round(cobertura, 2),
    }


def _renderizar_controle_fechamento(df: pd.DataFrame) -> dict[str, Any]:
    st.markdown('<div class="sin-indicator-section">Controle de Fechamento Semanal</div>', unsafe_allow_html=True)
    resumo = _resumo_fechamento(df)
    labels = ["Vendas identificadas", "Baixas automáticas", "Créditos manuais / internacionais", "Pendentes (Creditar)", "Cobertura confirmada"]
    values = [
        f"{resumo['vendas_identificadas']:,}".replace(",", "."),
        f"{resumo['baixas_automaticas']:,}".replace(",", "."),
        f"{resumo['creditos_manuais']:,}".replace(",", "."),
        f"{resumo['pendentes']:,}".replace(",", "."),
        f"{resumo['cobertura']:.1f}%",
    ]
    classes = ["blue", "green", "orange", "red", "gray"]
    cols = st.columns(5, gap="small")
    for col, label, value, cls in zip(cols, labels, values, classes):
        with col:
            st.markdown(
                f'<div class="sin-indicator-kpi {cls}"><div class="label">{label}</div><div class="value">{value}</div></div>',
                unsafe_allow_html=True,
            )
    st.progress(min(max(resumo["cobertura"] / 100.0, 0.0), 1.0), text=f"Cobertura de baixas confirmadas: {resumo['cobertura']:.1f}%")
    return resumo


def _base_figura(fig: go.Figure, altura: int = 340) -> go.Figure:
    fig.update_layout(
        height=altura, paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="#FFFFFF",
        font={"family": "Aller, Trebuchet MS, Arial, sans-serif", "color": CHUMBO, "size": 11},
        margin={"l": 8, "r": 8, "t": 32, "b": 34},
        legend={"orientation": "h", "y": -0.18, "x": 0, "font": {"size": 10}},
        hoverlabel={"bgcolor": "#FFFFFF", "font": {"color": CHUMBO}},
    )
    return fig


def _renderizar_vendas_por_dia(df: pd.DataFrame) -> list[dict[str, Any]]:
    st.markdown('<div class="sin-indicator-section">Vendas por dia</div>', unsafe_allow_html=True)
    if df.empty or "__DATA" not in df.columns:
        st.info("Não há datas disponíveis para montar o gráfico de vendas por dia.")
        return []
    base = df.dropna(subset=["__DATA"]).copy()
    if base.empty:
        st.info("Não há datas válidas para montar o gráfico de vendas por dia.")
        return []
    base["DIA_LABEL"] = base["__DATA"].dt.strftime("%d/%m")
    dados = base.groupby("DIA_LABEL")["__VALOR_NUM"].sum().sort_index()
    if dados.empty:
        return []
    maior_dia = dados.idxmax()
    cores = [LARANJA if dia == maior_dia else AZUL for dia in dados.index]
    textos = [_moeda(v) for v in dados.values]
    fig = go.Figure(go.Bar(
        x=list(dados.index), y=list(dados.values), marker={"color": cores, "line": {"width": 0}},
        text=textos, textposition="outside", cliponaxis=False,
        hovertemplate="Dia %{x}<br>Valor %{y:,.2f}<extra></extra>",
    ))
    fig.update_xaxes(showline=True, linecolor=CINZA_CLARO, showgrid=False, title=None, tickfont={"size": 10})
    fig.update_yaxes(visible=False, showgrid=False, zeroline=False, rangemode="tozero")
    _base_figura(fig, 330)
    fig.update_layout(showlegend=False)
    st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})
    st.caption(f"Maior faturamento diário: {maior_dia} - {_moeda(float(dados.loc[maior_dia]))}.")
    return [{"dia": dia, "valor": float(valor)} for dia, valor in dados.items()]


def _renderizar_vendas_por_adquirente(df: pd.DataFrame) -> list[dict[str, Any]]:
    st.markdown('<div class="sin-indicator-section">Vendas por adquirente</div>', unsafe_allow_html=True)
    if df.empty or "ADQUIRENTE" not in df.columns:
        st.info("Não há dados de adquirentes para o período.")
        return []
    dados = df.groupby("ADQUIRENTE")["__VALOR_NUM"].sum().sort_values(ascending=False)
    if dados.empty:
        return []
    mapa_cores = {"Stone": STONE, "Pagar.me": PAGARME, "GetNet": GETNET}
    cores = [mapa_cores.get(str(nome), CHUMBO) for nome in dados.index]
    fig = go.Figure(go.Pie(
        labels=list(dados.index), values=list(dados.values), hole=0.62,
        marker={"colors": cores, "line": {"color": "#FFFFFF", "width": 3}},
        texttemplate="%{label}<br>%{percent}<br>R$ %{value:,.0f}",
        textposition="inside", insidetextorientation="auto",
        hovertemplate="%{label}<br>Valor: R$ %{value:,.2f}<br>Participação: %{percent}<extra></extra>",
    ))
    fig.update_layout(showlegend=True, legend={"orientation": "h", "y": -0.08, "x": 0.05}, margin={"l": 8, "r": 8, "t": 10, "b": 35}, height=350, paper_bgcolor="rgba(0,0,0,0)", font={"family": "Aller, Trebuchet MS, Arial, sans-serif", "color": CHUMBO})
    st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})
    return [{"adquirente": nome, "valor": float(valor)} for nome, valor in dados.items()]


def _renderizar_vendas_por_bandeira(df: pd.DataFrame) -> list[dict[str, Any]]:
    st.markdown('<div class="sin-indicator-section">Vendas por bandeira</div>', unsafe_allow_html=True)
    if df.empty or "BANDEIRA" not in df.columns:
        st.info("Não há bandeiras disponíveis para o período.")
        return []
    dados = df.groupby("BANDEIRA")["__VALOR_NUM"].sum().sort_values(ascending=False)
    total = float(dados.sum())
    if dados.empty or total == 0:
        st.info("Não há valores financeiros válidos por bandeira.")
        return []
    perc = [float(v) / total * 100 for v in dados.values]
    fig = make_subplots(specs=[[{"secondary_y": True}]])
    fig.add_trace(go.Bar(
        x=list(dados.index), y=list(dados.values), name="Valor vendido",
        marker_color=AZUL, text=[_moeda(v) for v in dados.values], textposition="outside",
        hovertemplate="%{x}<br>Valor: R$ %{y:,.2f}<extra></extra>",
    ), secondary_y=False)
    fig.add_trace(go.Scatter(
        x=list(dados.index), y=perc, name="Participação %", mode="lines+markers+text",
        line={"color": LARANJA, "width": 2.5, "dash": "dash"},
        marker={"color": LARANJA, "size": 8}, text=[f"{v:.1f}%" for v in perc],
        textposition="top center", hovertemplate="%{x}<br>Participação: %{y:.1f}%<extra></extra>",
    ), secondary_y=True)
    fig.update_xaxes(showline=True, linecolor=CINZA_CLARO, showgrid=False, title=None)
    fig.update_yaxes(visible=False, showgrid=False, zeroline=False, secondary_y=False)
    fig.update_yaxes(visible=False, showgrid=False, zeroline=False, secondary_y=True, range=[0, max(perc) * 1.25 if perc else 100])
    _base_figura(fig, 355)
    st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})
    return [{"bandeira": nome, "valor": float(v), "percentual": float(p)} for nome, v, p in zip(dados.index, dados.values, perc)]


def _consultar_snapshots_check(periodos: list[dict[str, Any]]) -> dict[tuple[str, str], list[dict[str, Any]]]:
    """Recupera o resumo FBL3N/FBL5N dos snapshots persistidos das execuções dos usuários."""
    saida: dict[tuple[str, str], list[dict[str, Any]]] = {}
    try:
        base_url, key = _config_supabase()
        headers = _supabase_headers(key)
        headers["Content-Type"] = "application/json"
        response = requests.get(
            f"{base_url.rstrip('/')}/rest/v1/portal_car_execucoes",
            headers=headers,
            params={"select": "usuario,artefatos,atualizado_em", "order": "atualizado_em.desc", "limit": "1000"},
            timeout=35,
        )
        if not response.ok:
            return saida
        execucoes = response.json() if isinstance(response.json(), list) else []
    except Exception:
        return saida

    lookup = {
        (str(p.get("data_inicio"))[:10], str(p.get("data_fim"))[:10]): p
        for p in periodos
    }
    for execucao in execucoes:
        artefatos = execucao.get("artefatos") if isinstance(execucao.get("artefatos"), dict) else {}
        if not artefatos:
            continue
        for chave_periodo in lookup:
            if chave_periodo in saida:
                continue
            artifact_key = f"check_baixas_sap_resultado_{chave_periodo[0]}_{chave_periodo[1]}"
            meta = artefatos.get(artifact_key)
            if not isinstance(meta, dict) or not meta.get("storage_path"):
                continue
            try:
                path = quote(str(meta["storage_path"]), safe="/")
                url = f"{base_url.rstrip('/')}/storage/v1/object/portal-car-recuperacao/{path}"
                resp = requests.get(url, headers=headers, timeout=60)
                if not resp.ok:
                    continue
                snap = json.loads(resp.content.decode("utf-8"))
                resultado = snap.get("resultado") if isinstance(snap.get("resultado"), dict) else {}
                resumo = resultado.get("resumo_adq_bandeira")
                if isinstance(resumo, list) and resumo:
                    semana = int(lookup[chave_periodo].get("semana_ref") or 0)
                    saida[chave_periodo] = [dict(r, Semana=semana) for r in resumo]
            except Exception:
                continue
    return saida


def _resumo_sap_eventos(eventos: list[dict[str, Any]], inicio: str, fim: str, semana: int) -> list[dict[str, Any]]:
    for evento in reversed(eventos):
        if evento.get("etapa") != "validacao_sap":
            continue
        dados = evento.get("dados") if isinstance(evento.get("dados"), dict) else {}
        resumo = dados.get("resumo_adq_bandeira")
        if isinstance(resumo, list) and resumo:
            return [dict(r, Semana=semana) for r in resumo]
    return []


def _renderizar_comparativo_sap_adq(
    periodos: list[dict[str, Any]],
    eventos_por_periodo: dict[tuple[str, str], list[dict[str, Any]]],
    resumo_snapshots: dict[tuple[str, str], list[dict[str, Any]]],
    semana_atual: int,
) -> list[dict[str, Any]]:
    st.markdown('<div class="sin-indicator-section">Baixas SAP x Vendas Adquirentes</div>', unsafe_allow_html=True)
    registros: list[dict[str, Any]] = []
    for periodo in periodos:
        inicio = str(periodo.get("data_inicio"))[:10]
        fim = str(periodo.get("data_fim"))[:10]
        semana = int(periodo.get("semana_ref") or 0)
        chave = (inicio, fim)
        dados = resumo_snapshots.get(chave, [])
        if not dados:
            dados = _resumo_sap_eventos(eventos_por_periodo.get(chave, []), inicio, fim, semana)
        registros.extend(dados)
    if not registros:
        st.info("O detalhamento por adquirente e bandeira do Check das Baixas SAP ainda não está disponível nos snapshots deste período. Ele será armazenado automaticamente nos próximos Checks, sem estimar valores ausentes.")
        return []

    df = pd.DataFrame(registros)
    obrigatorias = {"Adquirente", "Bandeira", "Parcelas_Adq", "Parcelas_SAP_Total", "Valor_Adquirente", "Total_SAP"}
    if not obrigatorias.issubset(set(df.columns)):
        st.warning("O snapshot do Check SAP não contém todos os campos necessários ao comparativo.")
        return registros
    df["Adquirente"] = df["Adquirente"].apply(_normalizar_adquirente)
    if "Semana" not in df.columns:
        df["Semana"] = int(semana_atual or 0)
    df["Semana"] = pd.to_numeric(df["Semana"], errors="coerce").fillna(0).astype(int)
    for campo in ["Parcelas_Adq", "Parcelas_SAP_Total", "Valor_Adquirente", "Total_SAP"]:
        df[campo] = pd.to_numeric(df[campo], errors="coerce").fillna(0)
    semanas = sorted([int(x) for x in df["Semana"].unique() if int(x) > 0])
    bandeiras = sorted([str(x) for x in df["Bandeira"].dropna().unique() if str(x).strip()])
    col_sem, col_band = st.columns([1, 1])
    with col_sem:
        semanas_sel = st.multiselect("Semanas", options=semanas, default=[semana_atual] if semana_atual in semanas else semanas, format_func=lambda x: f"Semana {x}", key="indicador_compare_semanas")
    with col_band:
        bandeiras_sel = st.multiselect("Bandeiras", options=bandeiras, default=bandeiras, key="indicador_compare_bandeiras")
    filtrado = df[df["Semana"].isin(semanas_sel) & df["Bandeira"].astype(str).isin(bandeiras_sel)]
    if filtrado.empty:
        st.info("Não há dados SAP × adquirentes para os filtros selecionados.")
        return registros

    resumo = filtrado.groupby("Adquirente", as_index=False).agg(
        Linhas_Adquirentes=("Parcelas_Adq", "sum"), Linhas_SAP=("Parcelas_SAP_Total", "sum"),
        Valor_Adquirentes=("Valor_Adquirente", "sum"), Valor_SAP=("Total_SAP", "sum"),
    )
    c1, c2 = st.columns(2, gap="large")
    with c1:
        st.markdown("#### Quantidade de linhas")
        fig = go.Figure()
        fig.add_trace(go.Bar(x=resumo["Adquirente"], y=resumo["Linhas_Adquirentes"], name="Vendas adquirentes", marker_color=AZUL, text=resumo["Linhas_Adquirentes"].round(0).astype(int), textposition="outside"))
        fig.add_trace(go.Bar(x=resumo["Adquirente"], y=resumo["Linhas_SAP"], name="Baixas SAP", marker_color=LARANJA, text=resumo["Linhas_SAP"].round(0).astype(int), textposition="outside"))
        fig.update_layout(barmode="group")
        fig.update_xaxes(showline=True, linecolor=CINZA_CLARO, showgrid=False)
        fig.update_yaxes(visible=False, showgrid=False, rangemode="tozero")
        _base_figura(fig, 315)
        st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})
    with c2:
        st.markdown("#### Valores financeiros")
        fig = go.Figure()
        fig.add_trace(go.Bar(x=resumo["Adquirente"], y=resumo["Valor_Adquirentes"], name="Vendas adquirentes", marker_color=AZUL, text=[_moeda(v) for v in resumo["Valor_Adquirentes"]], textposition="outside"))
        fig.add_trace(go.Bar(x=resumo["Adquirente"], y=resumo["Valor_SAP"], name="Baixas SAP", marker_color=LARANJA, text=[_moeda(v) for v in resumo["Valor_SAP"]], textposition="outside"))
        fig.update_layout(barmode="group")
        fig.update_xaxes(showline=True, linecolor=CINZA_CLARO, showgrid=False)
        fig.update_yaxes(visible=False, showgrid=False, rangemode="tozero")
        _base_figura(fig, 315)
        st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})
    with st.expander("Detalhamento por adquirente e bandeira", expanded=False):
        st.dataframe(filtrado[[c for c in ["Semana", "Adquirente", "Bandeira", "Parcelas_Adq", "Parcelas_SAP_Total", "Valor_Adquirente", "Total_SAP", "Dif_SAP_Adq", "Status"] if c in filtrado.columns]], use_container_width=True, hide_index=True)
    return registros


def _consultar_estado_etapas(inicio: dt.date, fim: dt.date) -> dict[str, dict[str, Any]]:
    try:
        return consultar_estado_etapas_periodo(inicio, fim)
    except Exception:
        return {}


def _pronto_para_aprovacao(df: pd.DataFrame, estados: dict[str, dict[str, Any]]) -> tuple[bool, list[str]]:
    pendencias = []
    cobertura = _resumo_fechamento(df)
    if cobertura["vendas_identificadas"] == 0:
        pendencias.append("Não há vendas registradas para o período.")
    if cobertura["pendentes"] > 0 or cobertura["cobertura"] < 100:
        pendencias.append(f"Cobertura do fechamento abaixo de 100% ({cobertura['cobertura']:.1f}%; {cobertura['pendentes']} Creditar).")
    obrigatorias = {
        "montar_dados": "Montar Relatório Semanal",
        "validacao_equals": "Validação Equals",
        "validacao_baixa_automatica": "Baixa Automática FBL5N",
        "fb75": "Lançamento SAP FB75",
        "validacao_sap": "Check das Baixas SAP",
        "recalendarizacao": "Recalendarização",
        "validacao_sap_adq": "Validação SAP x ADQ",
    }
    for chave, nome in obrigatorias.items():
        if not bool((estados.get(chave) or {}).get("concluida")):
            detalhe = str((estados.get(chave) or {}).get("detalhe") or "Etapa ainda não concluída.")
            pendencias.append(f"{nome}: {detalhe}")
    return not pendencias, pendencias


def _snapshot_periodo(
    df: pd.DataFrame,
    data_inicio: dt.date,
    data_fim: dt.date,
    semana: int,
    estados: dict[str, dict[str, Any]],
    resumo_sap: list[dict[str, Any]],
) -> dict[str, Any]:
    kpis = _render_kpi_values(df)
    fechamento = _resumo_fechamento(df)
    por_dia = []
    if not df.empty and "__DATA" in df.columns:
        temp = df.dropna(subset=["__DATA"]).copy()
        temp["DIA_LABEL"] = temp["__DATA"].dt.strftime("%d/%m")
        series = temp.groupby("DIA_LABEL")["__VALOR_NUM"].sum()
        por_dia = [{"dia": k, "valor": float(v)} for k, v in series.items()]
    adqs = []
    if not df.empty and "ADQUIRENTE" in df.columns:
        series = df.groupby("ADQUIRENTE")["__VALOR_NUM"].sum().sort_values(ascending=False)
        adqs = [{"adquirente": k, "valor": float(v)} for k, v in series.items()]
    bandeiras = []
    if not df.empty and "BANDEIRA" in df.columns:
        serie_bandeiras = df.groupby("BANDEIRA")["__VALOR_NUM"].sum().sort_values(ascending=False)
        total_bandeiras = float(serie_bandeiras.sum())
        bandeiras = [
            {"bandeira": str(k), "valor": float(v), "percentual": (float(v) / total_bandeiras * 100.0 if total_bandeiras else 0.0)}
            for k, v in serie_bandeiras.items()
        ]
    stages = []
    labels = {
        "montar_dados": "Montar Relatório Semanal", "validacao_equals": "Validação Equals",
        "validacao_baixa_automatica": "Baixa Automática FBL5N", "fb75": "Lançamento SAP FB75",
        "validacao_sap": "Check das Baixas SAP", "recalendarizacao": "Recalendarização",
        "validacao_sap_adq": "Validação SAP x ADQ",
    }
    for key, name in labels.items():
        state = estados.get(key) or {}
        stages.append({"etapa": key, "nome": name, "concluida": bool(state.get("concluida")), "detalhe": state.get("detalhe", "")})
    label = f"Semana {semana} | {data_inicio:%d/%m/%Y} a {data_fim:%d/%m/%Y}"
    return {
        "subtitulo": "Gestão e Fechamento - Contas a Receber",
        "periodo_label": label,
        "ano": data_inicio.year, "mes": data_inicio.month, "semana": semana,
        "periodo_inicio": data_inicio.isoformat(), "periodo_fim": data_fim.isoformat(),
        "kpis": kpis, "fechamento": fechamento,
        "por_dia": por_dia, "por_adquirente": adqs,
        "por_bandeira": bandeiras, "comparativo_sap": resumo_sap,
        "status_etapas": stages,
    }


def _renderizar_status_aprovadores(assinaturas: list[dict[str, Any]], tipo: str) -> tuple[int, dict[str, Any] | None]:
    aprovadores = APROVADORES_SEMANAIS if tipo == "semanal" else [APROVADOR_MENSAL]
    feitas = {str(a.get("etapa")): a for a in assinaturas}
    prox = None
    for a in aprovadores:
        reg = feitas.get(a["etapa"])
        if reg:
            st.success(f"{a['nome']} - {a['cargo']} | Assinado em {reg.get('assinado_em', '')}")
        else:
            if prox is None:
                prox = a
            st.info(f"Aguardando: {a['nome']} - {a['cargo']}")
    return len(feitas), prox


def _renderizar_fluxo_aprovacao(
    *, tipo: str, data_inicio: dt.date, data_fim: dt.date,
    semana: int | None, snapshot: dict[str, Any], elegivel: bool,
    pendencias: list[str],
) -> None:
    tipo_label = "semanal" if tipo == "semanal" else "mensal"
    st.markdown(f"#### Aprovação do fechamento {tipo_label}")
    email = str(st.session_state.get("usuario_logado", "")).strip().lower()
    try:
        fechamentos = listar_fechamentos(tipo, data_inicio, data_fim)
    except Exception as exc:
        st.error(f"Não foi possível consultar as aprovações no Supabase: {exc}")
        st.caption("Execute o SQL supabase/indicador_fechamento_aprovacoes.sql e confira a chave service_role do servidor.")
        return

    hash_atual = hashlib.sha256(json.dumps({k: v for k, v in snapshot.items() if k != "gerado_em"}, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")).hexdigest()
    atual = fechamentos[0] if fechamentos else None
    desatualizado = bool(atual and str(atual.get("hash_dados")) != hash_atual)

    if not elegivel:
        st.warning("O fechamento ainda possui etapas ou pendências operacionais. O PDF executivo pode ser baixado, mas as assinaturas ficam indisponíveis até a regularização.")
        for item in pendencias[:10]:
            st.caption(f"- {item}")

    c1, c2 = st.columns([1, 1])
    with c1:
        if st.button("Gerar / atualizar versão para aprovação", key=f"gerar_fechamento_{tipo}_{data_inicio}_{data_fim}", use_container_width=True, disabled=not elegivel):
            try:
                registro = criar_ou_recuperar_fechamento(
                    tipo=tipo, ano=data_inicio.year, mes=data_inicio.month, semana=semana,
                    data_inicio=data_inicio, data_fim=data_fim, snapshot=snapshot,
                    usuario=email,
                )
                st.success(f"Versão {registro.get('versao')} registrada e congelada para aprovação.")
                st.rerun()
            except Exception as exc:
                st.error(f"Não foi possível congelar o PDF: {exc}")
    with c2:
        pdf_preview = gerar_pdf_executivo({**snapshot, "gerado_em": dt.datetime.now().strftime("%d/%m/%Y %H:%M")}, tipo)
        nome_pdf = f"Fechamento_{tipo_label}_{data_inicio:%Y%m%d}_{data_fim:%Y%m%d}.pdf"
        st.download_button("Baixar PDF executivo", data=pdf_preview, file_name=nome_pdf, mime="application/pdf", key=f"pdf_exec_{tipo}_{data_inicio}_{data_fim}", use_container_width=True)

    if not atual:
        st.info("Ainda não existe uma versão congelada para assinatura neste período.")
        return
    st.markdown(f"**Versão {atual.get('versao')}** | Status: **{atual.get('status')}** | Hash PDF: `{str(atual.get('pdf_hash', ''))[:16]}...`")
    if desatualizado:
        st.warning("Os dados do período mudaram após a criação desta versão. A versão anterior e suas assinaturas serão preservadas, mas não pode receber novas assinaturas. Gere uma nova versão após a conferência.")
    try:
        pdf_guardado = baixar_pdf_fechamento(str(atual.get("storage_path") or ""))
        st.download_button("Baixar PDF congelado da aprovação", data=pdf_guardado, file_name=f"Fechamento_{tipo_label}_v{atual.get('versao')}.pdf", mime="application/pdf", key=f"pdf_frozen_{atual.get('id')}")
    except Exception as exc:
        st.error(f"Não foi possível baixar a versão congelada: {exc}")

    try:
        assinaturas = listar_assinaturas(str(atual.get("id")))
    except Exception as exc:
        st.error(f"Não foi possível consultar a trilha de assinaturas: {exc}")
        return
    total_assinaturas, proximo = _renderizar_status_aprovadores(assinaturas, tipo)

    if atual.get("status") == "aprovado":
        st.success("Fechamento aprovado integralmente. O PDF permanece congelado e a trilha de assinaturas está registrada.")
        certificado = gerar_certificado_assinaturas(snapshot, atual, assinaturas)
        st.download_button("Baixar certificado de aprovações", data=certificado, file_name=f"Certificado_Assinaturas_{tipo_label}_v{atual.get('versao')}.pdf", mime="application/pdf", key=f"cert_{atual.get('id')}")
        return
    if desatualizado:
        return
    if not elegivel:
        return
    if not proximo:
        return
    if email != proximo["email"]:
        st.caption(f"Próxima assinatura: {proximo['nome']}. O botão será disponibilizado somente para a conta autorizada.")
        return

    comentario = st.text_area("Observação da aprovação (opcional)", key=f"comentario_aprovacao_{atual.get('id')}", max_chars=500)
    if st.button("Aprovar e Assinar", type="primary", key=f"assinar_{atual.get('id')}_{proximo['etapa']}", use_container_width=True):
        try:
            resultado = registrar_assinatura(
                str(atual.get("id")), proximo["etapa"], email,
                str(atual.get("pdf_hash")), comentario,
            )
            st.success(f"Assinatura eletrônica interna registrada para {resultado.get('aprovador', proximo['nome'])}.")
            st.rerun()
        except Exception as exc:
            st.error(str(exc))


def _renderizar_aprovacao_mensal(
    ano: int, mes: int, periodos: list[dict[str, Any]],
    df_mes: pd.DataFrame, estados_por_periodo: dict[tuple[str, str], dict[str, dict[str, Any]]],
    resumo_sap_mes: list[dict[str, Any]] | None = None,
) -> None:
    st.markdown("### Fechamento Mensal e Aprovação da Gerência Financeira")
    if not periodos:
        st.info("Não existem semanas registradas para este mês.")
        return
    inicio_mes = dt.date(ano, mes, 1)
    if mes == 12:
        fim_mes = dt.date(ano + 1, 1, 1) - dt.timedelta(days=1)
    else:
        fim_mes = dt.date(ano, mes + 1, 1) - dt.timedelta(days=1)
    kpis = _render_kpi_values(df_mes)
    fechamento_mes = _resumo_fechamento(df_mes)
    semanas_snapshot = []
    weekly_approval_ok = True
    faltantes: list[str] = []
    available_keys = {(str(p["data_inicio"]), str(p["data_fim"])) for p in periodos}
    dias = []
    current = inicio_mes
    while current <= fim_mes:
        i, f, n = periodo_semanal_mes(current)
        key = (i.isoformat(), f.isoformat())
        if key not in dias:
            dias.append(key)
        current = f + dt.timedelta(days=1)
    expected = {k: idx + 1 for idx, k in enumerate(dias)}

    for chave in dias:
        if chave not in available_keys:
            weekly_approval_ok = False
            faltantes.append(f"Semana {expected[chave]} ({dt.date.fromisoformat(chave[0]):%d/%m} a {dt.date.fromisoformat(chave[1]):%d/%m}) sem histórico.")
            continue
        try:
            registros = listar_fechamentos("semanal", dt.date.fromisoformat(chave[0]), dt.date.fromisoformat(chave[1]))
            if not registros or str(registros[0].get("status")) != "aprovado":
                weekly_approval_ok = False
                faltantes.append(f"Semana {expected[chave]} ainda não recebeu a aprovação final da Supervisão.")
            periodo = next(p for p in periodos if (str(p["data_inicio"]), str(p["data_fim"])) == chave)
            inicio = dt.date.fromisoformat(chave[0])
            fim = dt.date.fromisoformat(chave[1])
            rows = _carregar_transacoes_periodo(periodo)
            dfw = _dados_df(rows)
            resumo = _resumo_fechamento(dfw)
            semanas_snapshot.append({
                "semana": f"Semana {expected[chave]}",
                "periodo": f"{inicio:%d/%m} a {fim:%d/%m}",
                "quantidade": resumo["vendas_identificadas"],
                "valor": float(dfw["__VALOR_NUM"].sum()) if not dfw.empty else 0.0,
                "cobertura": resumo["cobertura"],
                "situacao": "Aprovada" if registros and registros[0].get("status") == "aprovado" else "Aguardando aprovação",
            })
        except Exception as exc:
            weekly_approval_ok = False
            faltantes.append(f"Semana {expected[chave]}: não foi possível conferir aprovação ({exc}).")

    st.markdown('<div class="sin-indicator-section">Resumo consolidado do mês</div>', unsafe_allow_html=True)
    _renderizar_cards_kpi(df_mes)
    _renderizar_controle_fechamento(df_mes)
    if semanas_snapshot:
        st.dataframe(pd.DataFrame(semanas_snapshot), use_container_width=True, hide_index=True)
    if faltantes:
        with st.expander("Semanas pendentes para aprovação mensal", expanded=True):
            for item in faltantes:
                st.warning(item)

    eventos_mensais = []
    for p in periodos:
        try:
            eventos_mensais.extend(consultar_eventos_periodo(dt.date.fromisoformat(p["data_inicio"]), dt.date.fromisoformat(p["data_fim"])))
        except Exception:
            pass
    stages_mes = [{"etapa": f"Semana {x['semana']}", "nome": f"{x['semana']} - {x['situacao']}", "concluida": x["situacao"] == "Aprovada"} for x in semanas_snapshot]
    resumo_por_dia = []
    resumo_por_adq = []
    resumo_por_bandeira = []
    if not df_mes.empty:
        temp_mes = df_mes.copy()
        if "__DATA" in temp_mes.columns:
            temp_mes = temp_mes.dropna(subset=["__DATA"])
            temp_mes["DIA_LABEL"] = temp_mes["__DATA"].dt.strftime("%d/%m")
            resumo_por_dia = [
                {"dia": str(k), "valor": float(v)}
                for k, v in temp_mes.groupby("DIA_LABEL")["__VALOR_NUM"].sum().sort_index().items()
            ]
        if "ADQUIRENTE" in temp_mes.columns:
            resumo_por_adq = [
                {"adquirente": str(k), "valor": float(v)}
                for k, v in temp_mes.groupby("ADQUIRENTE")["__VALOR_NUM"].sum().sort_values(ascending=False).items()
            ]
        if "BANDEIRA" in temp_mes.columns:
            ser_bandeira = temp_mes.groupby("BANDEIRA")["__VALOR_NUM"].sum().sort_values(ascending=False)
            total_bandeira = float(ser_bandeira.sum())
            resumo_por_bandeira = [
                {"bandeira": str(k), "valor": float(v), "percentual": (float(v) / total_bandeira * 100.0 if total_bandeira else 0.0)}
                for k, v in ser_bandeira.items()
            ]
    snapshot_mes = {
        "subtitulo": "Fechamento mensal consolidado - Contas a Receber",
        "periodo_label": f"{MESES[mes]} de {ano} | {inicio_mes:%d/%m/%Y} a {fim_mes:%d/%m/%Y}",
        "ano": ano, "mes": mes, "periodo_inicio": inicio_mes.isoformat(), "periodo_fim": fim_mes.isoformat(),
        "kpis": kpis, "fechamento": fechamento_mes,
        "semanas": semanas_snapshot, "status_etapas": stages_mes,
        "por_dia": resumo_por_dia, "por_adquirente": resumo_por_adq,
        "por_bandeira": resumo_por_bandeira, "comparativo_sap": resumo_sap_mes or [],
    }
    _renderizar_fluxo_aprovacao(
        tipo="mensal", data_inicio=inicio_mes, data_fim=fim_mes, semana=None,
        snapshot=snapshot_mes, elegivel=weekly_approval_ok,
        pendencias=faltantes,
    )


def _render_kpi_values(df: pd.DataFrame) -> dict[str, Any]:
    if df.empty:
        return {"valor_total": 0.0, "quantidade": 0, "maior_ticket": 0.0, "menor_ticket": 0.0, "linhas": 0}
    values = pd.to_numeric(df.get("__VALOR_NUM", pd.Series(dtype=float)), errors="coerce").fillna(0)
    return {
        "valor_total": float(values.sum()), "quantidade": int(len(df)),
        "maior_ticket": float(values.max()) if len(values) else 0.0,
        "menor_ticket": float(values.min()) if len(values) else 0.0,
        "linhas": int(len(df)),
    }


def _periodo_display(registro: dict[str, Any]) -> str:
    try:
        a = dt.date.fromisoformat(str(registro["data_inicio"])[:10])
        b = dt.date.fromisoformat(str(registro["data_fim"])[:10])
        return f"{a:%d/%m/%Y} a {b:%d/%m/%Y}"
    except Exception:
        return "Período histórico"


def renderizar_indicador_semanal() -> None:
    try:
        st.set_page_config(page_title="S.I.N. | Indicador Semanal", page_icon="favicon_sin.png", layout="wide")
    except Exception:
        pass
    aplicar_tema_sin()
    if not verificar_autenticacao():
        st.stop()
    st.markdown(CSS_INDICADOR, unsafe_allow_html=True)
    renderizar_cabecalho_sin(
        titulo="Indicador Semanal",
        subtitulo="Painel executivo, histórico integrado e governança de fechamento de Contas a Receber.",
        badge="S.I.N. Implant System • Gestão e Fechamento",
        mostrar_stepper=False,
    )
    st.caption("Consulta histórica somente leitura. Selecione um período já registrado; não é necessário carregar arquivos nem reexecutar etapas.")

    hoje = hoje_sao_paulo()
    col_ano, col_mes = st.columns(2)
    with col_ano:
        ano = st.selectbox("Ano", options=list(range(hoje.year, max(hoje.year - 6, 2019), -1)), index=0, key="indicador_ano")
    with col_mes:
        mes = st.selectbox("Mês", options=list(MESES), format_func=lambda x: MESES[x], index=hoje.month - 1, key="indicador_mes")

    periodos = _carregar_periodos_mes(int(ano), int(mes))
    if not periodos:
        st.info("Não há relatórios semanais persistidos para o mês selecionado. Períodos antigos sem snapshot não podem ser reconstruídos automaticamente.")
        renderizar_rodape_sin("S.I.N. Implant System • Indicador Semanal")
        with st.sidebar:
            renderizar_logo_sidebar(altura_px=44)
            renderizar_controle_usuario_sidebar()
        return

    por_semana: dict[int, list[dict[str, Any]]] = {}
    for item in periodos:
        por_semana.setdefault(int(item.get("semana_ref") or 0), []).append(item)
    semanas = sorted(x for x in por_semana if x > 0)
    if not semanas:
        st.warning("Os períodos encontrados não possuem referência semanal válida.")
        return
    semana = st.selectbox("Semana", options=semanas, format_func=lambda x: f"Semana {x}", key="indicador_semana")
    versoes = sorted(por_semana[semana], key=lambda x: str(x.get("gerado_em") or ""), reverse=True)
    registro = versoes[0]
    data_inicio = dt.date.fromisoformat(str(registro["data_inicio"])[:10])
    data_fim = dt.date.fromisoformat(str(registro["data_fim"])[:10])
    st.markdown(f"**Período:** {_periodo_display(registro)}  •  **Versões de histórico:** {len(versoes)}")

    # Carrega todas as semanas do mês para consolidação mensal e comparativo SAP.
    transacoes_mes: list[dict[str, Any]] = []
    transacoes_por_periodo: dict[tuple[str, str], list[dict[str, Any]]] = {}
    eventos_por_periodo: dict[tuple[str, str], list[dict[str, Any]]] = {}
    estados_por_periodo: dict[tuple[str, str], dict[str, dict[str, Any]]] = {}
    for p in periodos:
        chave = (str(p["data_inicio"]), str(p["data_fim"]))
        rows = _carregar_transacoes_periodo(p)
        transacoes_por_periodo[chave] = rows
        transacoes_mes.extend(rows)
        try:
            di = dt.date.fromisoformat(chave[0]); dfim = dt.date.fromisoformat(chave[1])
            eventos_por_periodo[chave] = consultar_eventos_periodo(di, dfim)
            estados_por_periodo[chave] = _consultar_estado_etapas(di, dfim)
        except Exception:
            eventos_por_periodo[chave] = []
            estados_por_periodo[chave] = {}

    transacoes_mes = _deduplicar_registros(transacoes_mes)
    df_mes = _dados_df(transacoes_mes)
    chave_semana = (data_inicio.isoformat(), data_fim.isoformat())
    df_semana = _dados_df(transacoes_por_periodo.get(chave_semana, []))
    if df_semana.empty:
        st.warning("O período possui histórico, mas não foram encontradas transações na aba Dados_Adquirentes ou no histórico central.")
        return

    # KPIs e fechamento semanal no padrão institucional.
    kpis_semana = _renderizar_cards_kpi(df_semana)
    fechamento_semana = _renderizar_controle_fechamento(df_semana)
    df_filtrado = _aplicar_filtros(df_semana)

    # Gráficos solicitados: dia, adquirente (rosca) e bandeira (combinado).
    por_dia = _renderizar_vendas_por_dia(df_filtrado)
    c1, c2 = st.columns(2, gap="large")
    with c1:
        por_adquirente = _renderizar_vendas_por_adquirente(df_filtrado)
    with c2:
        por_bandeira = _renderizar_vendas_por_bandeira(df_filtrado)

    # Detalhamento dos snapshots Check SAP guardados por execução (compartilhados).
    resumo_snapshots = _consultar_snapshots_check(periodos)
    registros_sap = _renderizar_comparativo_sap_adq(periodos, eventos_por_periodo, resumo_snapshots, semana)

    # Abas históricas preservadas.
    eventos = eventos_por_periodo.get(chave_semana, [])
    aba_resumo, aba_adq, aba_sap, aba_gateways, aba_eventos = st.tabs([
        "SAP-ADQ", "Dados Adquirentes", "Dados SAP", "Gateways", "Histórico de Etapas"
    ])
    with aba_resumo:
        if "STATUS" in df_filtrado.columns:
            resumo = df_filtrado.groupby("STATUS").agg(Quantidade=("STATUS", "size"), Valor=("__VALOR_NUM", "sum")).reset_index()
            st.dataframe(resumo, use_container_width=True, hide_index=True)
        if registros_sap:
            st.markdown("#### Comparativo SAP x adquirentes (snapshots do Check)")
            st.dataframe(pd.DataFrame([x for x in registros_sap if int(x.get("Semana", 0) or 0) == semana]), use_container_width=True, hide_index=True)
        else:
            st.info("Não há detalhamento SAP por adquirente/bandeira persistido para este período.")
    with aba_adq:
        colunas = [c for c in df_filtrado.columns if not c.startswith("__")]
        st.dataframe(df_filtrado[colunas], use_container_width=True, hide_index=True)
    with aba_sap:
        resumo_rows = []
        for x in registros_sap:
            if int(x.get("Semana", 0) or 0) == semana:
                resumo_rows.append(x)
        if resumo_rows:
            st.dataframe(pd.DataFrame(resumo_rows), use_container_width=True, hide_index=True)
        else:
            st.info("Não há snapshot detalhado de Dados SAP para esta semana. O portal não estimará nem inventará esses valores.")
    with aba_gateways:
        gateway_eventos = [e for e in eventos if e.get("etapa") in {"validacao_equals", "montar_dados"}]
        if gateway_eventos:
            st.dataframe(pd.DataFrame(gateway_eventos), use_container_width=True, hide_index=True)
        else:
            st.info("Não há eventos de gateways/Equals persistidos para esta semana.")
    with aba_eventos:
        if eventos:
            st.dataframe(pd.DataFrame(eventos), use_container_width=True, hide_index=True)
        else:
            st.info("O histórico central de etapas ainda não possui eventos desta semana.")

    try:
        hist_fb75 = consultar_historico_fb75(data_inicio, data_fim)
    except Exception:
        hist_fb75 = []
    if hist_fb75:
        with st.expander("Histórico legado de validação FB75", expanded=False):
            st.caption("O histórico de validação FB75 não representa, isoladamente, comprovação de lançamento SAP.")
            st.dataframe(pd.DataFrame([{k: v for k, v in item.items() if k != "resultado"} for item in hist_fb75]), use_container_width=True, hide_index=True)

    # Relatório executivo semanal e aprovação sequencial Tiago -> Vitor -> Andressa.
    estados_semana = estados_por_periodo.get(chave_semana, {})
    snapshot_semana = _snapshot_periodo(df_semana, data_inicio, data_fim, semana, estados_semana, registros_sap)
    pronto_semana, pendencias_semana = _pronto_para_aprovacao(df_semana, estados_semana)
    st.markdown("### Relatório Executivo e Aprovação Semanal")
    pdf_semana = gerar_pdf_executivo({**snapshot_semana, "gerado_em": dt.datetime.now().strftime("%d/%m/%Y %H:%M")}, "semanal")
    st.download_button(
        "Baixar Relatório Executivo Semanal (PDF)", data=pdf_semana,
        file_name=f"Indicador_Semanal_{data_inicio:%Y%m%d}_{data_fim:%Y%m%d}.pdf",
        mime="application/pdf", type="primary", key=f"download_indicador_semanal_{data_inicio}_{data_fim}",
    )
    with st.expander("Trilha de aprovação semanal", expanded=True):
        _renderizar_fluxo_aprovacao(
            tipo="semanal", data_inicio=data_inicio, data_fim=data_fim,
            semana=semana, snapshot=snapshot_semana,
            elegivel=pronto_semana, pendencias=pendencias_semana,
        )

    # Fechamento mensal final: reúne todas as semanas do mês e assinatura exclusiva de Fernanda.
    st.divider()
    _renderizar_aprovacao_mensal(int(ano), int(mes), periodos, df_mes, estados_por_periodo, registros_sap)

    if not df_mes.empty:
        st.caption(f"Consolidação mensal: {len(df_mes):,} transações únicas registradas nas semanas disponíveis.".replace(",", "."))
    renderizar_rodape_sin("S.I.N. Implant System • Indicador Semanal e Fechamento Mensal")
    with st.sidebar:
        renderizar_logo_sidebar(altura_px=44)
        renderizar_controle_usuario_sidebar()


renderizar_indicador_semanal()
