"""Indicador Semanal — consulta histórica sem novos uploads ou reprocessamento."""
from __future__ import annotations

import datetime as dt
import re
from typing import Any

import pandas as pd
import streamlit as st

from auth_supabase import verificar_autenticacao, renderizar_controle_usuario_sidebar
from historico_central import (
    _ler_xml_planilha,
    _date_iso,
    sanitizar_registro_dashboard,
    consultar_eventos_periodo,
    consultar_transacoes_periodo,
    listar_periodos_central,
)
from historico_relatorio_semanal import (
    baixar_relatorio_historico,
    consultar_historico,
    hoje_sao_paulo,
)
from historico_fb75 import consultar_historico_fb75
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
        linhas.append(linha)
    return pd.DataFrame(linhas)


def _aplicar_filtros(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty:
        return df
    st.markdown("### Filtros do indicador")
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
                rotulo,
                options=opcoes,
                default=opcoes,
                key=f"indicador_semanal_filtro_{campo}",
            )
    filtrado = df.copy()
    for campo, valores in selecionados.items():
        filtrado = filtrado[filtrado[campo].astype(str).str.strip().isin(valores)]
    return filtrado


def _renderizar_kpis(df: pd.DataFrame) -> None:
    if df.empty:
        valor = 0.0
        qtd = 0
        maior = menor = 0.0
    else:
        valores = df["__VALOR_NUM"].fillna(0) if "__VALOR_NUM" in df else pd.Series(dtype=float)
        valor = float(valores.sum())
        qtd = int(len(df))
        maior = float(valores.max()) if qtd else 0.0
        menor = float(valores.min()) if qtd else 0.0
    cols = st.columns(5)
    cols[0].metric("Valor Total", _moeda(valor))
    cols[1].metric("Quantidade", f"{qtd:,}".replace(",", "."))
    cols[2].metric("Maior Ticket", _moeda(maior))
    cols[3].metric("Menor Ticket", _moeda(menor))
    cols[4].metric("Linhas Totais", f"{qtd:,}".replace(",", "."))


def _renderizar_controle_fechamento(df: pd.DataFrame) -> None:
    st.markdown("### Controle de Fechamento Semanal")
    if df.empty or "STATUS" not in df.columns:
        st.info("Não há status disponíveis para medir o fechamento deste período.")
        return
    normalizado = df["STATUS"].astype(str).str.normalize("NFKD").str.encode("ascii", errors="ignore").str.decode("ascii").str.upper().str.replace(r"[^A-Z0-9]", "", regex=True)
    estornos = {"ESTORNOTOTAL", "ESTORNOPARCIAL"}
    elegiveis = ~normalizado.isin(estornos)
    total = int(elegiveis.sum())
    baixa_auto = int((normalizado == "BAIXAAUTOMATICA").sum())
    credito_manual = int(normalizado.isin({"CREDITOMANUAL", "CREDITOINTERNACIONAL"}).sum())
    pendentes = int((normalizado == "CREDITAR").sum())
    outras = max(0, total - baixa_auto - credito_manual - pendentes)
    cobertura = ((baixa_auto + credito_manual) / total * 100.0) if total else 0.0
    cols = st.columns(5)
    cols[0].metric("Vendas identificadas", f"{total:,}".replace(",", "."))
    cols[1].metric("Baixas automáticas", f"{baixa_auto:,}".replace(",", "."))
    cols[2].metric("Créditos manuais / internacionais", f"{credito_manual:,}".replace(",", "."))
    cols[3].metric("Pendentes (Creditar)", f"{pendentes:,}".replace(",", "."))
    cols[4].metric("Cobertura confirmada", f"{cobertura:.1f}%")
    st.progress(min(max(cobertura / 100.0, 0.0), 1.0), text=f"Cobertura de baixas confirmadas: {cobertura:.1f}%")
    if outras:
        st.caption(f"{outras} registro(s) estão em outros status e não foram classificados como baixa ou pendência Creditar.")


def _renderizar_graficos(df: pd.DataFrame) -> None:
    if df.empty:
        st.info("Não há transações para os filtros selecionados.")
        return
    a, b = st.columns(2)
    with a:
        st.markdown("#### Vendas por dia")
        if "TRANSACAO" in df.columns:
            serie = df.assign(__DATA=pd.to_datetime(df["TRANSACAO"], dayfirst=True, errors="coerce"))
            por_dia = serie.dropna(subset=["__DATA"]).copy()
            dados = por_dia.groupby(por_dia["__DATA"].dt.strftime("%d/%m/%Y"))["__VALOR_NUM"].sum()
            if not dados.empty:
                st.bar_chart(dados)
            else:
                st.caption("Datas não disponíveis para montar o gráfico.")
    with b:
        st.markdown("#### Vendas por adquirente")
        if "ADQUIRENTE" in df.columns:
            dados = df.groupby("ADQUIRENTE")["__VALOR_NUM"].sum().sort_values(ascending=False)
            if not dados.empty:
                st.bar_chart(dados)
    c, d = st.columns(2)
    with c:
        st.markdown("#### Método de pagamento")
        if "METODO PGTO" in df.columns:
            st.bar_chart(df.groupby("METODO PGTO")["__VALOR_NUM"].sum())
    with d:
        st.markdown("#### Vendas por bandeira")
        if "BANDEIRA" in df.columns:
            st.bar_chart(df.groupby("BANDEIRA")["__VALOR_NUM"].sum())
    if "OBSERVAÇÃO LOCAL" in df.columns:
        st.markdown("#### Vendas por localidade")
        locais = df.groupby("OBSERVAÇÃO LOCAL").agg(
            Quantidade=("OBSERVAÇÃO LOCAL", "size"), Valor=("__VALOR_NUM", "sum")
        ).sort_values("Valor", ascending=False).head(20)
        st.dataframe(locais.reset_index(), use_container_width=True, hide_index=True)


def renderizar_indicador_semanal() -> None:
    try:
        st.set_page_config(page_title="S.I.N. | Indicador Semanal", page_icon="favicon_sin.png", layout="wide")
    except Exception:
        pass
    aplicar_tema_sin()
    if not verificar_autenticacao():
        st.stop()
    renderizar_cabecalho_sin(
        titulo="Indicador Semanal",
        subtitulo="Painel gerencial e histórico integrado de Contas a Receber.",
        badge="S.I.N. Implant System • Gestão e Fechamento",
        mostrar_stepper=False,
    )
    st.caption("Consulta somente leitura. Selecione um período já registrado; não é necessário carregar arquivos nem reexecutar as etapas.")

    hoje = hoje_sao_paulo()
    col_ano, col_mes = st.columns(2)
    with col_ano:
        ano = st.selectbox("Ano", options=list(range(hoje.year, max(hoje.year - 6, 2019), -1)), index=0)
    with col_mes:
        mes = st.selectbox("Mês", options=list(MESES), format_func=lambda x: MESES[x], index=hoje.month - 1)

    try:
        historicos = consultar_historico(data_ref=dt.date(int(ano), int(mes), 1), abrangencia="Mês")
    except Exception as exc:
        historicos = []
        st.warning(f"Não foi possível consultar o histórico semanal legado: {exc}")

    try:
        periodos_central = listar_periodos_central(int(ano), int(mes))
        por_chave_periodo = {(str(x.get("periodo_inicio")), str(x.get("periodo_fim"))): x for x in historicos}
        for central in periodos_central:
            chave = (str(central.get("periodo_inicio")), str(central.get("periodo_fim")))
            if chave not in por_chave_periodo:
                por_chave_periodo[chave] = {
                    "data_inicio": chave[0], "data_fim": chave[1],
                    "semana_ref": central.get("semana_ref"),
                    "gerado_em": central.get("atualizado_em", ""),
                    "storage_path": "", "arquivo_nome": "Snapshot central",
                    "_origem_central": True,
                }
        historicos = list(por_chave_periodo.values())
    except Exception as exc:
        st.caption(f"Lista de períodos do histórico central indisponível: {exc}")

    por_semana: dict[int, list[dict[str, Any]]] = {}
    for item in historicos:
        try:
            semana = int(item.get("semana_ref") or 0)
        except Exception:
            semana = 0
        if semana:
            por_semana.setdefault(semana, []).append(item)

    semanas = sorted(por_semana)
    if not semanas:
        st.info("Não há relatórios semanais persistidos para o mês selecionado. Períodos antigos sem snapshot não podem ser reconstruídos automaticamente.")
        renderizar_rodape_sin("S.I.N. Implant System • Indicador Semanal")
        with st.sidebar:
            renderizar_logo_sidebar(altura_px=44)
            renderizar_controle_usuario_sidebar()
        return

    semana = st.selectbox("Semana", options=semanas, format_func=lambda x: f"Semana {x}")
    versoes = sorted(por_semana[semana], key=lambda x: str(x.get("gerado_em") or ""), reverse=True)
    registro = versoes[0]
    try:
        data_inicio = dt.date.fromisoformat(str(registro["data_inicio"])[:10])
        data_fim = dt.date.fromisoformat(str(registro["data_fim"])[:10])
    except Exception:
        st.error("O histórico selecionado não contém um período válido.")
        return
    st.markdown(f"**Período:** {data_inicio:%d/%m/%Y} a {data_fim:%d/%m/%Y}  •  **Versão:** {len(versoes)} disponível(is)  •  **Última gravação:** {registro.get('gerado_em', 'não informada')}")

    eventos: list[dict[str, Any]] = []
    transacoes: list[dict[str, Any]] = []
    central_disponivel = False
    try:
        transacoes = consultar_transacoes_periodo(data_inicio, data_fim)
        eventos = consultar_eventos_periodo(data_inicio, data_fim)
        central_disponivel = True
    except Exception as exc:
        st.caption(f"Histórico central por transação ainda não disponível nesta instalação: {exc}")

    if not transacoes:
        try:
            xlsm_bytes = baixar_relatorio_historico(str(registro.get("storage_path") or ""))
            registros_xlsm = _ler_xml_planilha(xlsm_bytes)
            registros_xlsm = [
                row for row in registros_xlsm
                if (_date_iso(row.get("TRANSACAO")) and
                    data_inicio.isoformat() <= _date_iso(row.get("TRANSACAO")) <= data_fim.isoformat())
            ]
            transacoes = [
                {"payload": sanitizar_registro_dashboard(row), "status_atual": row.get("STATUS", "")}
                for row in registros_xlsm
            ]
        except Exception as exc:
            st.error(f"Não foi possível recuperar o XLSM histórico: {exc}")
            return

    df = _dados_df(transacoes)
    if df.empty:
        st.warning("O período possui um arquivo histórico, mas não foram encontradas transações na aba Dados_Adquirentes.")
        return
    valor_col = next((c for c in df.columns if re.sub(r"[^A-Z0-9]", "", str(c).upper()) == "VALOR"), None)
    if valor_col:
        df["__VALOR_NUM"] = df[valor_col].apply(_numero)
    else:
        df["__VALOR_NUM"] = 0.0

    _renderizar_kpis(df)
    _renderizar_controle_fechamento(df)
    df_filtrado = _aplicar_filtros(df)
    _renderizar_graficos(df_filtrado)

    aba_resumo, aba_adq, aba_sap, aba_gateways, aba_eventos = st.tabs([
        "SAP-ADQ", "Dados Adquirentes", "Dados SAP", "Gateways", "Histórico de Etapas"
    ])
    with aba_resumo:
        if "STATUS" in df_filtrado.columns:
            resumo = df_filtrado.groupby("STATUS").agg(
                Quantidade=("STATUS", "size"), Valor=("__VALOR_NUM", "sum")
            ).reset_index()
            st.dataframe(resumo, use_container_width=True, hide_index=True)
        if eventos:
            st.markdown("#### Eventos SAP × adquirentes")
            st.dataframe(pd.DataFrame([e for e in eventos if e.get("etapa") in {"validacao_sap", "validacao_sap_adq"}]), use_container_width=True, hide_index=True)
        else:
            st.info("Não há eventos SAP × ADQ registrados para esta semana. O XLSM histórico fornece o retrato dos status disponíveis.")
    with aba_adq:
        colunas = [c for c in df_filtrado.columns if not c.startswith("__")]
        st.dataframe(df_filtrado[colunas], use_container_width=True, hide_index=True)
    with aba_sap:
        sap_eventos = [e for e in eventos if e.get("etapa") in {"fb75", "validacao_sap"}]
        if sap_eventos:
            st.dataframe(pd.DataFrame(sap_eventos), use_container_width=True, hide_index=True)
        else:
            st.info("Não há snapshot histórico estruturado de Dados SAP para este período. O relatório original não será interpretado como prova de lançamento.")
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
            st.info("O histórico central de etapas ainda não possui eventos desta semana. As informações anteriores são apresentadas somente na extensão em que foram persistidas no histórico semanal.")

    try:
        hist_fb75 = consultar_historico_fb75(data_inicio, data_fim)
    except Exception:
        hist_fb75 = []
    if hist_fb75:
        with st.expander("Histórico legado de validação FB75", expanded=False):
            st.caption("Este histórico registra a validação do lote FB75; não significa, por si só, que os lançamentos foram executados e confirmados na FBL3N.")
            st.dataframe(pd.DataFrame([
                {k: v for k, v in item.items() if k != "resultado"}
                for item in hist_fb75
            ]), use_container_width=True, hide_index=True)

    if not central_disponivel:
        st.warning("Histórico parcial: esta versão recuperou o XLSM e seus status registrados, mas ainda não tem o histórico central de eventos/transações desta instalação.")
    renderizar_rodape_sin("S.I.N. Implant System • Indicador Semanal")
    with st.sidebar:
        renderizar_logo_sidebar(altura_px=44)
        renderizar_controle_usuario_sidebar()


renderizar_indicador_semanal()
