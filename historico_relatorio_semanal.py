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
import html
from pathlib import Path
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
    arquivo_nome = nome_arquivo_relatorio_historico({
        "ano_ref": ano, "mes_ref": mes, "semana_ref": semana_ref,
        "data_inicio": data_inicio.isoformat(),
    })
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


def _formatar_data_hora(valor: str) -> str:
    texto = str(valor or "").strip()
    if not texto:
        return "-"
    try:
        data = dt.datetime.fromisoformat(texto.replace("Z", "+00:00"))
        if data.tzinfo:
            try:
                from zoneinfo import ZoneInfo
                data = data.astimezone(ZoneInfo("America/Sao_Paulo"))
            except Exception:
                pass
        return data.strftime("%d/%m/%Y %H:%M")
    except Exception:
        return texto[:16].replace("T", " ")


def _formatar_moeda(valor: Any) -> str:
    try:
        numero = float(valor or 0)
    except Exception:
        numero = 0.0
    return (f"R$ {numero:,.2f}".replace(",", "X").replace(".", ",").replace("X", "."))


def nome_arquivo_relatorio_historico(registro: dict[str, Any]) -> str:
    """Nome padronizado pedido para baixar o XLSM selecionado no histórico."""
    try:
        ano = int(registro.get("ano_ref") or str(registro.get("data_inicio", ""))[:4])
    except Exception:
        ano = 0
    try:
        mes = int(registro.get("mes_ref") or str(registro.get("data_inicio", ""))[5:7])
    except Exception:
        mes = 0
    try:
        semana = int(registro.get("semana_ref") or 0)
    except Exception:
        semana = 0
    mes_nome = MESES_PT.get(mes, "MES").upper()
    return f"RELATORIO SEMANAL DE VENDAS_SEMANA {semana}_{mes_nome}_{ano}.xlsm"


def _status_registro(item: dict[str, Any]) -> dict[str, int]:
    resumo = item.get("resumo_status") or {}
    if isinstance(resumo, str):
        try:
            resumo = json.loads(resumo)
        except Exception:
            resumo = {}
    status = resumo.get("status", resumo) if isinstance(resumo, dict) else {}
    resultado: dict[str, int] = {}
    for label in STATUS_PADRAO:
        try:
            resultado[label] = int(float(status.get(label, 0) or 0)) if isinstance(status, dict) else 0
        except Exception:
            resultado[label] = 0
    return resultado


def _registro_normalizado(item: dict[str, Any]) -> dict[str, Any]:
    inicio = str(item.get("data_inicio") or "")[:10]
    fim = str(item.get("data_fim") or "")[:10]
    try:
        data_inicio = dt.date.fromisoformat(inicio)
    except Exception:
        data_inicio = None
    try:
        data_fim = dt.date.fromisoformat(fim)
    except Exception:
        data_fim = None
    try:
        ano = int(item.get("ano_ref") or (data_inicio.year if data_inicio else 0))
    except Exception:
        ano = data_inicio.year if data_inicio else 0
    try:
        mes = int(item.get("mes_ref") or (data_inicio.month if data_inicio else 0))
    except Exception:
        mes = data_inicio.month if data_inicio else 0
    try:
        semana = int(item.get("semana_ref") or 0)
    except Exception:
        semana = 0
    try:
        quantidade = int(item.get("quantidade_registros") or 0)
    except Exception:
        quantidade = 0
    try:
        valor = float(item.get("valor_total") or 0)
    except Exception:
        valor = 0.0
    gerado = str(item.get("gerado_em") or "")
    return {
        **item,
        "_ano": ano,
        "_mes": mes,
        "_semana": semana,
        "_inicio": data_inicio,
        "_fim": data_fim,
        "_quantidade": quantidade,
        "_valor": valor,
        "_gerado": gerado,
        "_status": _status_registro(item),
    }


def _ultima_versao_por_semana(registros: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Retorna a versão mais recente de cada semana, sem somar versões antigas em duplicidade."""
    normalizados = [_registro_normalizado(r) for r in registros]
    normalizados.sort(key=lambda r: (r.get("_ano", 0), r.get("_mes", 0), r.get("_semana", 0), r.get("_gerado", "")), reverse=True)
    mais_recentes: dict[tuple[int, int, int], dict[str, Any]] = {}
    for item in normalizados:
        chave = (item["_ano"], item["_mes"], item["_semana"])
        if chave not in mais_recentes:
            mais_recentes[chave] = item
    return sorted(mais_recentes.values(), key=lambda r: (r.get("_inicio") or dt.date.min, r.get("_semana", 0)))


def _resumo_periodo(registros_atuais: list[dict[str, Any]]) -> dict[str, Any]:
    registros_semanais = _ultima_versao_por_semana(registros_atuais)
    status_total = {label: 0 for label in STATUS_PADRAO}
    for item in registros_semanais:
        for label, qtd in item["_status"].items():
            status_total[label] += qtd
    return {
        "semanas": len(registros_semanais),
        "registros": sum(i["_quantidade"] for i in registros_semanais),
        "valor": round(sum(i["_valor"] for i in registros_semanais), 2),
        "status": status_total,
        "linhas": registros_semanais,
    }


def _logo_sin_path() -> str | None:
    pasta = Path(__file__).resolve().parent
    candidatos = (
        pasta / "s.i.n.-logo-rgb-colorido.png",
        pasta / "s.i.n.-logo-rgb-colorido (1).png",
        pasta / "s.i.n.-logo-rgb-azul.png",
    )
    return str(next((p for p in candidatos if p.is_file()), "")) or None


def gerar_pdf_historico(
    registros: list[dict[str, Any]],
    *,
    abrangencia: str,
    data_ref: dt.date,
) -> bytes:
    """Gera PDF gerencial do período consultado, consolidando a última versão de cada semana."""
    from fpdf import FPDF

    resumo = _resumo_periodo(registros)
    linhas = resumo["linhas"]
    status_total = resumo["status"]
    total_registros = max(resumo["registros"], 0)

    if abrangencia == "Semana":
        inicio, fim, semana = periodo_semanal_mes(data_ref)
        periodo_titulo = f"Semana {semana} | {inicio:%d/%m/%Y} a {fim:%d/%m/%Y}"
    elif abrangencia == "Ano":
        periodo_titulo = f"Ano de {data_ref.year}"
    else:
        periodo_titulo = f"{MESES_PT[data_ref.month]} de {data_ref.year}"

    # A família Aller é a tipografia prioritária indicada no Brandbook.
    # Quando não está instalada no ambiente do Streamlit, usa-se uma fonte Unicode de sistema.
    fonte_regular = Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")
    fonte_bold = Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf")
    fonte_italic = Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Oblique.ttf")
    if fonte_regular.is_file() and fonte_bold.is_file() and fonte_italic.is_file():
        family = "SINFont"
    else:
        # Fonte-base como contingência para ambientes que não possuem DejaVu Sans.
        family = "Helvetica"

    azul = (0, 98, 157)       # Azul S.I.N. #00629D
    vermelho = (194, 0, 25)   # Vermelho S.I.N. #C20019
    laranja = (237, 140, 0)   # Laranja S.I.N. #ED8C00
    chumbo = (84, 88, 96)     # Cinza Chumbo S.I.N. #545860
    cinza_claro = (216, 212, 215)
    fundo = (247, 248, 250)
    branco = (255, 255, 255)

    logo = _logo_sin_path()

    class PDFHistorico(FPDF):
        def header(self):
            self.set_fill_color(*branco)
            self.rect(0, 0, 210, 31, "F")
            self.set_fill_color(*laranja)
            self.rect(0, 0, 210, 2.2, "F")
            if logo:
                self.image(logo, x=158, y=7, w=39)
            self.set_xy(12, 8)
            self.set_font(family, "B", 13)
            self.set_text_color(*azul)
            self.cell(137, 7, "Histórico dos Relatórios Semanais", ln=1)
            self.set_x(12)
            self.set_font(family, "", 8)
            self.set_text_color(*chumbo)
            self.cell(140, 5, "S.I.N. Implant System | Contas a Receber | Portal CAR", ln=1)
            self.set_draw_color(*cinza_claro)
            self.line(12, 30, 198, 30)
            self.set_y(37)

        def footer(self):
            self.set_y(-13)
            self.set_draw_color(*cinza_claro)
            self.line(12, self.get_y(), 198, self.get_y())
            self.set_y(-11)
            self.set_font(family, "", 7)
            self.set_text_color(*chumbo)
            self.cell(120, 5, "S.I.N. Portal CAR | Relatório gerencial de histórico", border=0)
            self.cell(66, 5, f"Página {self.page_no()}/{{nb}}", border=0, align="R")

    pdf = PDFHistorico(orientation="P", unit="mm", format="A4")
    pdf.set_margins(12, 12, 12)
    pdf.set_auto_page_break(auto=True, margin=16)
    pdf.alias_nb_pages()
    pdf.set_title(f"Histórico dos Relatórios Semanais - {periodo_titulo}")
    pdf.set_author("S.I.N. Portal CAR - Contas a Receber")
    if family == "SINFont":
        pdf.add_font("SINFont", "", str(fonte_regular))
        pdf.add_font("SINFont", "B", str(fonte_bold))
        pdf.add_font("SINFont", "I", str(fonte_italic))
    pdf.add_page()
    pdf.set_font(family, "B", 15)
    pdf.set_text_color(*azul)
    pdf.cell(0, 8, "Visão consolidada do período", ln=1)
    pdf.set_font(family, "", 9)
    pdf.set_text_color(*chumbo)
    pdf.cell(0, 6, periodo_titulo, ln=1)
    pdf.ln(5)

    # Indicadores principais
    margin = 12
    gap = 4
    card_w = (186 - 2 * gap) / 3
    card_y = pdf.get_y()
    cards = [
        ("SEMANAS REGISTRADAS", str(resumo["semanas"]), azul),
        ("REGISTROS", f"{resumo['registros']:,}".replace(",", "."), laranja),
        ("VALOR CONSOLIDADO", _formatar_moeda(resumo["valor"]), vermelho),
    ]
    for idx, (rotulo, valor, cor) in enumerate(cards):
        x = margin + idx * (card_w + gap)
        pdf.set_fill_color(*fundo)
        pdf.set_draw_color(*cinza_claro)
        pdf.rect(x, card_y, card_w, 23, "DF")
        pdf.set_fill_color(*cor)
        pdf.rect(x, card_y, card_w, 1.5, "F")
        pdf.set_xy(x + 3, card_y + 4)
        pdf.set_font(family, "B", 7)
        pdf.set_text_color(*chumbo)
        pdf.cell(card_w - 6, 4, rotulo, ln=1)
        pdf.set_x(x + 3)
        pdf.set_font(family, "B", 12 if idx < 2 else 10)
        pdf.set_text_color(*cor)
        pdf.cell(card_w - 6, 8, valor, ln=0)
    pdf.set_y(card_y + 29)

    # Resumo de status
    pdf.set_font(family, "B", 10)
    pdf.set_text_color(*azul)
    pdf.cell(0, 7, "Distribuição por status", ln=1)
    col_w = [100, 38, 48]
    pdf.set_fill_color(*azul)
    pdf.set_text_color(*branco)
    pdf.set_font(family, "B", 8)
    for title, width in zip(("Status", "Registros", "% do total"), col_w):
        pdf.cell(width, 7, title, border=1, fill=True, align="L" if title == "Status" else "C")
    pdf.ln()
    pdf.set_font(family, "", 8)
    for idx, label in enumerate(STATUS_PADRAO):
        qtd = int(status_total.get(label, 0) or 0)
        perc = (qtd / total_registros * 100) if total_registros else 0
        pdf.set_fill_color(*(fundo if idx % 2 == 0 else branco))
        pdf.set_text_color(*chumbo)
        pdf.cell(col_w[0], 7, label, border="LRB", fill=True)
        pdf.cell(col_w[1], 7, str(qtd), border="LRB", fill=True, align="C")
        pdf.cell(col_w[2], 7, f"{perc:.1f}%".replace(".", ","), border="LRB", fill=True, align="C")
        pdf.ln()
    pdf.ln(6)

    # Relatórios por semana
    pdf.set_font(family, "B", 10)
    pdf.set_text_color(*azul)
    pdf.cell(0, 7, "Relatórios registrados", ln=1)
    widths = [23, 42, 39, 22, 43, 17]
    headers = ["Semana", "Período", "Gerado em", "Registros", "Valor", "Versões"]
    pdf.set_fill_color(*azul)
    pdf.set_text_color(*branco)
    pdf.set_font(family, "B", 7)
    for title, width in zip(headers, widths):
        pdf.cell(width, 7, title, border=1, fill=True, align="C")
    pdf.ln()

    # Conta quantas versões existem para cada semana dentro da consulta.
    contagem_versoes: dict[tuple[int, int, int], int] = {}
    for item in registros:
        n = _registro_normalizado(item)
        chave = (n["_ano"], n["_mes"], n["_semana"])
        contagem_versoes[chave] = contagem_versoes.get(chave, 0) + 1

    pdf.set_font(family, "", 7)
    for idx, item in enumerate(linhas):
        if pdf.get_y() > 263:
            pdf.add_page()
            pdf.set_font(family, "B", 10)
            pdf.set_text_color(*azul)
            pdf.cell(0, 7, "Relatórios registrados - continuação", ln=1)
            pdf.set_fill_color(*azul)
            pdf.set_text_color(*branco)
            pdf.set_font(family, "B", 7)
            for title, width in zip(headers, widths):
                pdf.cell(width, 7, title, border=1, fill=True, align="C")
            pdf.ln()
            pdf.set_font(family, "", 7)
        chave = (item["_ano"], item["_mes"], item["_semana"])
        periodo = f"{_formatar_data_iso(item.get('data_inicio'))} a {_formatar_data_iso(item.get('data_fim'))}"
        gerado = _formatar_data_hora(item.get("gerado_em"))
        valores = [
            f"Semana {item['_semana']}",
            periodo,
            gerado,
            str(item["_quantidade"]),
            _formatar_moeda(item["_valor"]),
            str(contagem_versoes.get(chave, 1)),
        ]
        pdf.set_fill_color(*(fundo if idx % 2 == 0 else branco))
        pdf.set_text_color(*chumbo)
        for valor, width in zip(valores, widths):
            pdf.cell(width, 7, valor, border="LRB", fill=True, align="C")
        pdf.ln()

    pdf.ln(5)
    pdf.set_font(family, "I", 7)
    pdf.set_text_color(*chumbo)
    pdf.multi_cell(
        0, 4,
        "Critério: para evitar duplicidade em períodos com reprocessamento, os totais consolidados consideram somente a versão mais recente de cada semana. O seletor do portal continua permitindo baixar versões anteriores do XLSM."
    )
    pdf.ln(2)
    pdf.set_draw_color(*laranja)
    pdf.line(12, pdf.get_y(), 198, pdf.get_y())
    pdf.ln(3)
    pdf.set_font(family, "", 7)
    try:
        from zoneinfo import ZoneInfo
        agora_local = dt.datetime.now(ZoneInfo("America/Sao_Paulo"))
    except Exception:
        agora_local = dt.datetime.now()
    pdf.multi_cell(0, 4, f"Documento gerado em {agora_local:%d/%m/%Y %H:%M}. Os dados refletem os metadados registrados no histórico do Supabase.")

    resultado = pdf.output()
    return bytes(resultado)


def _html_tabela_historico(linhas: list[dict[str, Any]], versoes: dict[tuple[int, int, int], int]) -> str:
    corpo = []
    for item in linhas:
        chave = (item["_ano"], item["_mes"], item["_semana"])
        periodo = f"{_formatar_data_iso(item.get('data_inicio'))} a {_formatar_data_iso(item.get('data_fim'))}"
        gerado = _formatar_data_hora(item.get("gerado_em"))
        corpo.append(
            "<tr>"
            f"<td><strong>Semana {item['_semana']}</strong></td>"
            f"<td>{html.escape(periodo)}</td>"
            f"<td>{html.escape(gerado)}</td>"
            f"<td class='sin-num'>{item['_quantidade']:,}".replace(",", ".") + "</td>"
            f"<td class='sin-money'>{html.escape(_formatar_moeda(item['_valor']))}</td>"
            f"<td class='sin-center'>{versoes.get(chave, 1)}</td>"
            "</tr>"
        )
    return "".join(corpo)


def _renderizar_cards_status(status: dict[str, int], total: int) -> None:
    cores = {
        "Crédito Manual": "#00629D",
        "Baixa Automática": "#237A57",
        "Crédito Internacional": "#545860",
        "Estorno Parcial": "#ED8C00",
        "Estorno Total": "#C20019",
        "Creditar": "#9A6A00",
    }
    labels = list(STATUS_PADRAO)
    for inicio in range(0, len(labels), 3):
        colunas = st.columns(3)
        for col, label in zip(colunas, labels[inicio:inicio + 3]):
            qtd = int(status.get(label, 0) or 0)
            pct = (qtd / total * 100) if total else 0
            cor = cores[label]
            qtd_texto = f"{qtd:,}".replace(",", ".")
            pct_texto = f"{pct:.1f}".replace(".", ",")
            with col:
                st.markdown(
                    f"""<div class='sin-hist-status-card'>
                        <div class='sin-hist-status-top'><span class='sin-hist-dot' style='background:{cor}'></span><span>{html.escape(label)}</span></div>
                        <div class='sin-hist-status-count'>{qtd_texto}</div>
                        <div class='sin-hist-status-track'><span style='width:{pct:.2f}%;background:{cor}'></span></div>
                        <div class='sin-hist-status-pct'>{pct_texto}% do total</div>
                    </div>""",
                    unsafe_allow_html=True,
                )


def renderizar_historico_relatorios() -> None:
    """Renderiza histórico com KPIs, status, tabela enxuta e exportação gerencial em PDF."""
    aberto_por_consulta = bool(st.session_state.get("montagem_consultar_historico", False))
    with st.expander("Histórico dos Relatórios Semanais", expanded=aberto_por_consulta):
        if aberto_por_consulta and st.button("Fechar consulta histórica", key="montagem_btn_fechar_historico"):
            st.session_state["montagem_consultar_historico"] = False
            st.rerun()
        st.markdown(
            """<style>
            .sin-hist-wrap{font-family:'Aller','Trebuchet MS','Segoe UI',sans-serif;color:#545860}
            .sin-hist-intro{padding:14px 16px;border:1px solid #D8D4D7;border-left:4px solid #00629D;border-radius:10px;background:#fff;margin:4px 0 14px}
            .sin-hist-kpis{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px;margin:8px 0 16px}
            .sin-hist-kpi{background:#fff;border:1px solid #D8D4D7;border-radius:10px;padding:12px 14px;min-width:0}
            .sin-hist-kpi.blue{border-top:3px solid #00629D}.sin-hist-kpi.orange{border-top:3px solid #ED8C00}.sin-hist-kpi.red{border-top:3px solid #C20019}
            .sin-hist-kpi-label{font-size:11px;letter-spacing:.04em;color:#545860;text-transform:uppercase}
            .sin-hist-kpi-value{font-size:23px;font-weight:700;color:#00629D;margin-top:5px;line-height:1.25;overflow-wrap:anywhere}
            .sin-hist-section{color:#00629D;font-size:15px;font-weight:700;margin:15px 0 8px}
            .sin-hist-table-wrap{overflow-x:auto;border:1px solid #D8D4D7;border-radius:10px;background:#fff}
            .sin-hist-table{width:100%;border-collapse:collapse;font-size:12px;min-width:680px}
            .sin-hist-table th{background:#00629D;color:white;text-align:left;padding:10px 11px;font-weight:700;white-space:nowrap}
            .sin-hist-table td{padding:10px 11px;border-bottom:1px solid #ECEDEF;white-space:nowrap}
            .sin-hist-table tr:nth-child(even) td{background:#F7F8FA}
            .sin-hist-table .sin-num,.sin-hist-table .sin-money{text-align:right;font-variant-numeric:tabular-nums}
            .sin-hist-table .sin-center{text-align:center}
            .sin-hist-status-card{background:#fff;border:1px solid #D8D4D7;border-radius:9px;padding:10px 12px;margin:0 0 8px;min-height:89px}
            .sin-hist-status-top{display:flex;align-items:center;gap:7px;color:#545860;font-size:11px;font-weight:600}
            .sin-hist-dot{width:8px;height:8px;border-radius:50%;display:inline-block;flex:0 0 8px}
            .sin-hist-status-count{font-size:21px;color:#00629D;font-weight:700;margin:5px 0 4px;font-variant-numeric:tabular-nums}
            .sin-hist-status-track{height:5px;border-radius:6px;background:#ECEDEF;overflow:hidden}
            .sin-hist-status-track span{display:block;height:100%;border-radius:6px}
            .sin-hist-status-pct{font-size:10px;color:#777E87;margin-top:4px}
            @media(max-width:700px){.sin-hist-kpis{grid-template-columns:1fr}.sin-hist-kpi-value{font-size:20px}}
            </style>""",
            unsafe_allow_html=True,
        )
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
            periodo_titulo = f"Semana {semana} — {ini:%d/%m/%Y} a {fim:%d/%m/%Y}"
        elif abrangencia == "Mês":
            periodo_titulo = f"{MESES_PT[data_ref.month]} de {data_ref.year}"
        else:
            periodo_titulo = f"Ano de {data_ref.year}"

        st.markdown(
            f"<div class='sin-hist-intro'><div style='font-size:10px;font-weight:700;letter-spacing:.08em;color:#ED8C00;text-transform:uppercase'>S.I.N. Implant System • Contas a Receber</div>"
            f"<div style='font-size:18px;font-weight:700;color:#00629D;margin-top:4px'>Visão do histórico</div>"
            f"<div style='font-size:12px;color:#545860;margin-top:3px'>{html.escape(periodo_titulo)}</div></div>",
            unsafe_allow_html=True,
        )

        try:
            registros = consultar_historico(data_ref=data_ref, abrangencia=abrangencia)
        except Exception as exc:
            st.info(
                "O histórico persistente depende da tabela e do bucket configurados no Supabase. "
                "Confira o SQL e as credenciais privadas do servidor."
            )
            st.caption(f"Detalhe técnico: {exc}")
            return

        if not registros:
            st.info("Nenhum Relatório Semanal foi registrado para o período selecionado.")
            return

        linhas = _ultima_versao_por_semana(registros)
        resumo = _resumo_periodo(registros)
        status = resumo["status"]
        total_registros = resumo["registros"]
        valor_total = resumo["valor"]

        total_registros_texto = f"{total_registros:,}".replace(",", ".")
        valor_total_texto = html.escape(_formatar_moeda(valor_total))
        st.markdown(
            f"""<div class='sin-hist-kpis'>
                <div class='sin-hist-kpi blue'><div class='sin-hist-kpi-label'>Semanas registradas</div><div class='sin-hist-kpi-value'>{resumo['semanas']}</div></div>
                <div class='sin-hist-kpi orange'><div class='sin-hist-kpi-label'>Registros consolidados</div><div class='sin-hist-kpi-value'>{total_registros_texto}</div></div>
                <div class='sin-hist-kpi red'><div class='sin-hist-kpi-label'>Valor consolidado</div><div class='sin-hist-kpi-value'>{valor_total_texto}</div></div>
            </div>""",
            unsafe_allow_html=True,
        )

        st.markdown("<div class='sin-hist-section'>Relatórios registrados por semana</div>", unsafe_allow_html=True)
        contagem_versoes: dict[tuple[int, int, int], int] = {}
        for original in registros:
            n = _registro_normalizado(original)
            chave = (n["_ano"], n["_mes"], n["_semana"])
            contagem_versoes[chave] = contagem_versoes.get(chave, 0) + 1
        tabela_html = (
            "<div class='sin-hist-table-wrap'><table class='sin-hist-table'><thead><tr>"
            "<th>Semana</th><th>Período</th><th>Última geração</th><th style='text-align:right'>Registros</th>"
            "<th style='text-align:right'>Valor</th><th style='text-align:center'>Versões</th>"
            "</tr></thead><tbody>"
            + _html_tabela_historico(linhas, contagem_versoes)
            + "</tbody></table></div>"
        )
        st.markdown(tabela_html, unsafe_allow_html=True)
        st.caption("A visão consolidada considera a versão mais recente de cada semana, evitando duplicidade em caso de reprocessamento.")

        st.markdown("<div class='sin-hist-section'>Distribuição por status</div>", unsafe_allow_html=True)
        _renderizar_cards_status(status, total_registros)

        st.markdown("<div class='sin-hist-section'>Versão do XLSM para baixar</div>", unsafe_allow_html=True)
        registros_seletor = sorted(registros, key=lambda r: str(r.get("gerado_em") or ""), reverse=True)
        escolhido = st.selectbox(
            "Selecione uma versão",
            options=list(range(len(registros_seletor))),
            format_func=lambda i: (
                f"Semana {registros_seletor[i].get('semana_ref')} • "
                f"{_formatar_data_hora(registros_seletor[i].get('gerado_em'))} • "
                f"{nome_arquivo_relatorio_historico(registros_seletor[i])}"
            ),
            key="montagem_historico_versao_selecionada",
        )
        registro = registros_seletor[escolhido]
        cols_download = st.columns(2)
        with cols_download[0]:
            try:
                pdf_bytes = gerar_pdf_historico(registros, abrangencia=abrangencia, data_ref=data_ref)
                nome_pdf = f"Historico_{data_ref.year}_{data_ref.month:02d}_{abrangencia.lower()}.pdf"
                st.download_button(
                    "Exportar histórico em PDF",
                    data=pdf_bytes,
                    file_name=nome_pdf,
                    mime="application/pdf",
                    key=f"historico_pdf_{data_ref.isoformat()}_{abrangencia}",
                    use_container_width=True,
                )
            except Exception as exc:
                st.error(f"Não foi possível gerar o PDF: {exc}")
        with cols_download[1]:
            try:
                with st.spinner("Carregando relatório do histórico..."):
                    arquivo = baixar_relatorio_historico(registro.get("storage_path", ""))
                st.download_button(
                    "Baixar versão selecionada (.XLSM)",
                    data=arquivo,
                    file_name=nome_arquivo_relatorio_historico(registro),
                    mime=MIME_XLSM,
                    key=f"historico_semana_download_{registro.get('id', escolhido)}",
                    use_container_width=True,
                )
            except Exception as exc:
                st.error(f"Não foi possível disponibilizar o arquivo histórico: {exc}")

        st.caption("O PDF apresenta os indicadores e a distribuição dos status do período consultado. Os totais consideram a versão mais recente de cada semana, sem duplicar reprocessamentos. O XLSM original permanece disponível separadamente para auditoria e continuidade operacional.")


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
        # A camada central é best-effort e independente do motor de montagem.
        # Se o SQL ainda não tiver sido aplicado, o relatório semanal continua salvo
        # no histórico legado e a operação não é interrompida.
        try:
            from historico_central import sincronizar_snapshot_xlsm
            resumo_central = sincronizar_snapshot_xlsm(
                xlsm_bytes=arquivo,
                data_inicio=dt.date.fromisoformat(data_inicio_iso),
                data_fim=dt.date.fromisoformat(data_fim_iso),
                run_token=run_token,
                usuario=str(st.session_state.get("usuario_logado", "")),
                nome_arquivo=str(registro.get("arquivo_nome") or "Relatorio_Semanal_Consolidado.xlsm"),
                etapa="montar_dados",
                evento="montagem_concluida_snapshot",
            )
            st.session_state["montagem_historico_central_status"] = {"ok": True, "resumo": resumo_central}
        except Exception as exc_central:
            st.session_state["montagem_historico_central_status"] = {"ok": False, "mensagem": str(exc_central)}
    except Exception as exc:
        st.session_state[status_key] = {
            "ok": False,
            "run_token": run_token,
            "mensagem": str(exc),
        }
