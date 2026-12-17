"""Persistência, PDF congelado e aprovações eletrônicas do fechamento S.I.N.

O PDF é armazenado em bucket privado do Supabase. As assinaturas são registros
internos de aprovação vinculados ao hash exato do PDF; não equivalem a ICP-Brasil.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import re
from typing import Any
from urllib.parse import quote

import requests
from fpdf import FPDF


BUCKET_FECHAMENTOS = "portal-car-fechamentos"
TABELA_FECHAMENTOS = "portal_car_fechamentos"
TABELA_ASSINATURAS = "portal_car_fechamento_assinaturas"

APROVADORES_SEMANAIS = [
    {"etapa": "tiago", "email": "tiago.nieva@sinimplantsystem.com", "nome": "Tiago Nieva", "cargo": "Contas a Receber"},
    {"etapa": "vitor", "email": "vitor.noronha@sinimplantsystem.com", "nome": "Vitor Noronha", "cargo": "Contas a Receber"},
    {"etapa": "andressa", "email": "andressa.porto@sinimplantsystem.com", "nome": "Andressa Porto", "cargo": "Supervisora Contas a Receber"},
]
APROVADOR_MENSAL = {
    "etapa": "fernanda", "email": "fernanda.sousa@sinimplantsystem.com",
    "nome": "Fernanda Sousa", "cargo": "Gerente Financeiro",
}

# Cores oficiais extraídas do Manual de Marca S.I.N. (página 42).
AZUL = (0, 98, 157)
VERMELHO = (194, 0, 25)
LARANJA = (237, 140, 0)
CINZA_CLARO = (216, 212, 215)
CHUMBO = (84, 88, 96)
VERDE = (30, 142, 62)


def _headers_supabase(key: str) -> dict[str, str]:
    # Importação tardia mantém o gerador de PDF testável fora do runtime Streamlit.
    from auth_supabase import _supabase_headers
    return _supabase_headers(key)


def _api() -> tuple[str, str, dict[str, str]]:
    from historico_relatorio_semanal import _config_supabase
    base_url, key = _config_supabase()
    headers = _headers_supabase(key)
    headers["Content-Type"] = "application/json"
    headers["Prefer"] = "return=representation"
    return base_url.rstrip("/"), key, headers


def _rest_url(base_url: str, tabela: str) -> str:
    return f"{base_url}/rest/v1/{tabela}"


def _storage_url(base_url: str, path: str) -> str:
    return f"{base_url}/storage/v1/object/{BUCKET_FECHAMENTOS}/{quote(path, safe='/')}"


def _get_json(url: str, headers: dict[str, str], params: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    response = requests.get(url, headers=headers, params=params or {}, timeout=35)
    if not response.ok:
        raise RuntimeError(f"Falha ao consultar histórico de aprovações (HTTP {response.status_code}).")
    data = response.json()
    return data if isinstance(data, list) else []


def listar_fechamentos(tipo: str, data_inicio: dt.date, data_fim: dt.date) -> list[dict[str, Any]]:
    base, _, headers = _api()
    return _get_json(_rest_url(base, TABELA_FECHAMENTOS), headers, {
        "select": "*", "tipo": f"eq.{tipo}",
        "periodo_inicio": f"eq.{data_inicio.isoformat()}",
        "periodo_fim": f"eq.{data_fim.isoformat()}",
        "order": "versao.desc", "limit": "50",
    })


def listar_assinaturas(fechamento_id: str) -> list[dict[str, Any]]:
    base, _, headers = _api()
    return _get_json(_rest_url(base, TABELA_ASSINATURAS), headers, {
        "select": "ordem,etapa,aprovador_email,aprovador_nome,cargo,status,pdf_hash,comentario,assinado_em",
        "fechamento_id": f"eq.{fechamento_id}", "order": "ordem.asc", "limit": "10",
    })


def baixar_pdf_fechamento(storage_path: str) -> bytes:
    base, key, _ = _api()
    response = requests.get(_storage_url(base, storage_path), headers=_headers_supabase(key), timeout=60)
    if not response.ok:
        raise RuntimeError(f"Não foi possível recuperar o PDF congelado (HTTP {response.status_code}).")
    return response.content


def _texto_pdf(valor: Any) -> str:
    texto = str(valor if valor is not None else "")
    texto = texto.replace("\u2022", "-").replace("\u2013", "-").replace("\u2014", "-")
    try:
        return texto.encode("latin-1", errors="replace").decode("latin-1")
    except Exception:
        return texto


def _moeda(valor: Any) -> str:
    try:
        n = float(valor or 0)
    except Exception:
        n = 0.0
    return "R$ " + f"{n:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def gerar_pdf_executivo(snapshot: dict[str, Any], tipo: str) -> bytes:
    """Gera relatório executivo compacto A4 retrato, em uma única página."""
    pdf = FPDF(orientation="P", unit="mm", format="A4")
    pdf.set_margins(11, 10, 11)
    pdf.set_auto_page_break(False)
    pdf.add_page()

    def faixa(x: float, y: float, w: float, titulo: str, font_size: float = 7.5) -> None:
        pdf.set_fill_color(243, 245, 248)
        pdf.set_draw_color(*CINZA_CLARO)
        pdf.rect(x, y, w, 6.5, style="DF")
        pdf.set_xy(x + 2, y + 1.2)
        pdf.set_font("Arial", "B", font_size)
        pdf.set_text_color(*AZUL)
        pdf.cell(w - 4, 4, _texto_pdf(titulo))

    def valor_texto(x: float, y: float, w: float, texto: str, size: float = 6.0, align: str = "L") -> None:
        pdf.set_xy(x, y)
        pdf.set_font("Arial", "", size)
        pdf.set_text_color(*CHUMBO)
        pdf.cell(w, 3.8, _texto_pdf(texto)[:100], align=align)

    # Cabeçalho institucional.
    pdf.set_fill_color(*AZUL)
    pdf.rect(0, 0, 210, 31, style="F")
    pdf.set_fill_color(*LARANJA)
    pdf.rect(0, 31, 210, 2, style="F")
    pdf.set_text_color(255, 255, 255)
    pdf.set_font("Arial", "B", 14)
    titulo = "FECHAMENTO MENSAL" if tipo == "mensal" else "INDICADOR SEMANAL"
    pdf.set_xy(11, 6.5)
    pdf.cell(180, 7, _texto_pdf(f"S.I.N. | {titulo}"))
    pdf.set_font("Arial", "", 7.5)
    pdf.set_xy(11, 15)
    pdf.cell(185, 4, _texto_pdf(snapshot.get("subtitulo", "Gestão e Fechamento - Contas a Receber")))
    pdf.set_xy(11, 21)
    pdf.cell(145, 4, _texto_pdf(snapshot.get("periodo_label", "")))
    logo_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "s.i.n.-logo-rgb-branco.png")
    if os.path.isfile(logo_path):
        try:
            pdf.image(logo_path, x=166, y=8, w=31)
        except Exception:
            pass

    kpis = snapshot.get("kpis", {}) if isinstance(snapshot.get("kpis"), dict) else {}
    fechamento = snapshot.get("fechamento", {}) if isinstance(snapshot.get("fechamento"), dict) else {}
    cards = [
        ("VALOR TOTAL", _moeda(kpis.get("valor_total", 0))),
        ("QUANTIDADE DE VENDAS", str(kpis.get("quantidade", 0))),
        ("MAIOR TICKET", _moeda(kpis.get("maior_ticket", 0))),
        ("MENOR TICKET", _moeda(kpis.get("menor_ticket", 0))),
        ("LINHAS TOTAIS", str(kpis.get("linhas", 0))),
    ]
    x0, gap, largura, y = 11, 2.3, 36.3, 36
    for i, (label, value) in enumerate(cards):
        x = x0 + i * (largura + gap)
        pdf.set_fill_color(248, 249, 251)
        pdf.set_draw_color(*CINZA_CLARO)
        pdf.rect(x, y, largura, 21, style="DF")
        pdf.set_xy(x + 1.5, y + 3)
        pdf.set_font("Arial", "B", 5.7)
        pdf.set_text_color(*CHUMBO)
        pdf.cell(largura - 3, 4, _texto_pdf(label), align="C")
        pdf.set_xy(x + 1.5, y + 10)
        pdf.set_font("Arial", "B", 8.5 if i != 0 else 8)
        pdf.set_text_color(*AZUL)
        pdf.cell(largura - 3, 6, _texto_pdf(value), align="C")

    # Controle de fechamento - mantém os cinco indicadores já aprovados.
    faixa(11, 61, 188, "CONTROLE DE FECHAMENTO")
    close_items = [
        ("Vendas identificadas", fechamento.get("vendas_identificadas", 0)),
        ("Baixas automáticas", fechamento.get("baixas_automaticas", 0)),
        ("Créditos manuais / internacionais", fechamento.get("creditos_manuais", 0)),
        ("Pendentes", fechamento.get("pendentes", 0)),
        ("Cobertura", f"{float(fechamento.get('cobertura', 0) or 0):.1f}%"),
    ]
    colw = 37.6
    for i, (lab, val) in enumerate(close_items):
        x = 11 + i * colw
        pdf.set_xy(x, 70)
        pdf.set_font("Arial", "", 5.7)
        pdf.set_text_color(*CHUMBO)
        pdf.cell(colw - 1, 3.5, _texto_pdf(lab), align="C")
        pdf.set_xy(x, 75)
        pdf.set_font("Arial", "B", 9)
        pdf.set_text_color(*(VERDE if i == 4 and float(fechamento.get("cobertura", 0) or 0) >= 100 else AZUL))
        pdf.cell(colw - 1, 5, _texto_pdf(val), align="C")

    if tipo == "semanal":
        # Linha 1: vendas por dia e adquirente.
        faixa(11, 84, 91, "VENDAS POR DIA")
        faixa(106, 84, 93, "VENDAS POR ADQUIRENTE")
        dias = snapshot.get("por_dia", []) if isinstance(snapshot.get("por_dia"), list) else []
        max_dia = max([float(i.get("valor", 0) or 0) for i in dias] or [0])
        for idx, item in enumerate(dias[:7]):
            yy = 94 + idx * 7
            dia = str(item.get("dia", ""))[:8]
            val = float(item.get("valor", 0) or 0)
            valor_texto(12, yy, 14, dia, 6.0)
            pdf.set_fill_color(*(LARANJA if val == max_dia and val > 0 else AZUL))
            pdf.rect(27, yy + 0.8, 39 * (val / max_dia if max_dia else 0), 3.2, style="F")
            valor_texto(67, yy, 34, _moeda(val), 5.7, "R")
        if not dias:
            valor_texto(13, 98, 87, "Sem dados diários registrados no histórico.", 6.2)

        adqs = snapshot.get("por_adquirente", []) if isinstance(snapshot.get("por_adquirente"), list) else []
        adq_cores = {"STONE": (23, 97, 62), "PAGARME": (130, 187, 145), "GETNET": (120, 31, 58)}
        max_adq = max([float(i.get("valor", 0) or 0) for i in adqs] or [0])
        for idx, item in enumerate(adqs[:4]):
            yy = 95 + idx * 9
            nome = str(item.get("adquirente", ""))[:14]
            val = float(item.get("valor", 0) or 0)
            valor_texto(107, yy, 20, nome, 6.0)
            key = re.sub(r"[^A-Z]", "", nome.upper())
            pdf.set_fill_color(*adq_cores.get(key, AZUL))
            pdf.rect(128, yy + 0.8, 39 * (val / max_adq if max_adq else 0), 3.2, style="F")
            valor_texto(168, yy, 30, _moeda(val), 5.6, "R")
        if not adqs:
            valor_texto(108, 98, 88, "Sem dados de adquirentes.", 6.2)

        # Linha 2: bandeiras e comparativo de SAP.
        faixa(11, 151, 91, "VENDAS POR BANDEIRA")
        faixa(106, 151, 93, "BAIXAS SAP x VENDAS ADQUIRENTES")
        bandeiras = snapshot.get("por_bandeira", []) if isinstance(snapshot.get("por_bandeira"), list) else []
        max_band = max([float(i.get("valor", 0) or 0) for i in bandeiras] or [0])
        for idx, item in enumerate(bandeiras[:5]):
            yy = 161 + idx * 7
            nome = str(item.get("bandeira", ""))[:11]
            val = float(item.get("valor", 0) or 0)
            pct = float(item.get("percentual", 0) or 0)
            valor_texto(12, yy, 16, nome, 5.8)
            pdf.set_fill_color(*AZUL)
            pdf.rect(29, yy + 0.7, 35 * (val / max_band if max_band else 0), 3.0, style="F")
            valor_texto(65, yy, 23, f"{pct:.1f}%", 5.7, "R")
            valor_texto(88, yy, 13, _moeda(val), 4.9, "R")
        if not bandeiras:
            valor_texto(12, 164, 88, "Sem detalhamento de bandeiras.", 6.0)

        comp = snapshot.get("comparativo_sap", []) if isinstance(snapshot.get("comparativo_sap"), list) else []
        semana_ref = int(snapshot.get("semana", 0) or 0)
        comp = [r for r in comp if not semana_ref or int(r.get("Semana", semana_ref) or 0) == semana_ref]
        if comp:
            grupos: dict[str, dict[str, float]] = {}
            for item in comp:
                nome = _texto_pdf(item.get("Adquirente", "Não identificado"))[:12]
                g = grupos.setdefault(nome, {"q_adq": 0.0, "q_sap": 0.0, "v_adq": 0.0, "v_sap": 0.0})
                g["q_adq"] += float(item.get("Parcelas_Adq", 0) or 0)
                g["q_sap"] += float(item.get("Parcelas_SAP_Total", 0) or 0)
                g["v_adq"] += float(item.get("Valor_Adquirente", 0) or 0)
                g["v_sap"] += float(item.get("Total_SAP", 0) or 0)
            for idx, (nome, item) in enumerate(list(grupos.items())[:3]):
                yy = 161 + idx * 12
                valor_texto(107, yy, 90, f"{nome}: linhas ADQ {item['q_adq']:.0f} | SAP {item['q_sap']:.0f}", 5.8)
                valor_texto(107, yy + 4, 90, f"ADQ {_moeda(item['v_adq'])} | SAP {_moeda(item['v_sap'])}", 5.5)
        else:
            valor_texto(107, 164, 89, "Sem snapshot detalhado do Check SAP para este período.", 5.8)

        y_etapas = 204
        faixa(11, y_etapas, 188, "ETAPAS E OBSERVAÇÕES")
        etapas = snapshot.get("status_etapas", []) if isinstance(snapshot.get("status_etapas"), list) else []
        for idx, item in enumerate(etapas[:7]):
            x = 12 + (idx % 2) * 94
            yy = 213 + (idx // 2) * 5
            ok = bool(item.get("concluida"))
            pdf.set_xy(x, yy)
            pdf.set_font("Arial", "", 5.8)
            pdf.set_text_color(*(VERDE if ok else VERMELHO))
            marca = "OK" if ok else "PENDENTE"
            pdf.cell(91, 3.5, _texto_pdf(f"{item.get('nome', item.get('etapa', ''))}: {marca}"))
        disclaimer_y = 234
    else:
        # Mensal: tabela consolidada por semana e dois resumos gerenciais.
        faixa(11, 84, 188, "RESUMO CONSOLIDADO POR SEMANA")
        semanas = snapshot.get("semanas", []) if isinstance(snapshot.get("semanas"), list) else []
        headers = [("Semana", 22), ("Período", 40), ("Vendas", 20), ("Valor", 39), ("Cobertura", 25), ("Situação", 42)]
        x = 11
        ytab = 94
        pdf.set_xy(x, ytab)
        pdf.set_font("Arial", "B", 6.1)
        pdf.set_text_color(*CHUMBO)
        for label, width in headers:
            pdf.cell(width, 5.5, _texto_pdf(label), border=1, align="C")
        pdf.ln()
        pdf.set_font("Arial", "", 6.0)
        for item in semanas[:5]:
            pdf.set_x(11)
            vals = [item.get("semana", ""), item.get("periodo", ""), item.get("quantidade", 0), _moeda(item.get("valor", 0)), f"{float(item.get('cobertura', 0) or 0):.1f}%", item.get("situacao", "")]
            for (_, width), val in zip(headers, vals):
                pdf.cell(width, 6, _texto_pdf(val)[:35], border=1, align="C")
            pdf.ln()

        y_resumos = max(124, pdf.get_y() + 7)
        faixa(11, y_resumos, 91, "RESUMO POR ADQUIRENTE")
        faixa(106, y_resumos, 93, "VENDAS POR BANDEIRA")
        adqs = snapshot.get("por_adquirente", []) if isinstance(snapshot.get("por_adquirente"), list) else []
        for idx, item in enumerate(adqs[:4]):
            yy = y_resumos + 10 + idx * 8
            nome = str(item.get("adquirente", ""))[:14]
            valor_texto(12, yy, 36, nome, 6.0)
            valor_texto(49, yy, 51, _moeda(item.get("valor", 0)), 6.0, "R")
        bandeiras = snapshot.get("por_bandeira", []) if isinstance(snapshot.get("por_bandeira"), list) else []
        for idx, item in enumerate(bandeiras[:5]):
            yy = y_resumos + 10 + idx * 7
            valor_texto(107, yy, 22, str(item.get("bandeira", ""))[:12], 5.8)
            valor_texto(130, yy, 37, _moeda(item.get("valor", 0)), 5.6, "R")
            valor_texto(168, yy, 29, f"{float(item.get('percentual', 0) or 0):.1f}%", 5.7, "R")
        # Comparativo SAP consolidado mensal, somente quando o Check persistiu o detalhe.
        comp = snapshot.get("comparativo_sap", []) if isinstance(snapshot.get("comparativo_sap"), list) else []
        if comp:
            y_comp = y_resumos + 43
            faixa(11, y_comp, 188, "BAIXAS SAP x VENDAS ADQUIRENTES - RESUMO MENSAL")
            agregados: dict[str, dict[str, float]] = {}
            for item in comp:
                nome = _texto_pdf(item.get("Adquirente", "Não identificado"))[:12]
                g = agregados.setdefault(nome, {"q_adq": 0.0, "q_sap": 0.0, "v_adq": 0.0, "v_sap": 0.0})
                g["q_adq"] += float(item.get("Parcelas_Adq", 0) or 0)
                g["q_sap"] += float(item.get("Parcelas_SAP_Total", 0) or 0)
                g["v_adq"] += float(item.get("Valor_Adquirente", 0) or 0)
                g["v_sap"] += float(item.get("Total_SAP", 0) or 0)
            for idx, (nome, item) in enumerate(list(agregados.items())[:3]):
                yy = y_comp + 10 + idx * 8
                valor_texto(12, yy, 185, f"{nome}: ADQ {item['q_adq']:.0f} linhas / {_moeda(item['v_adq'])} | SAP {item['q_sap']:.0f} / {_moeda(item['v_sap'])}", 5.5)
            y_etapas = min(236, y_comp + 39)
        else:
            valor_texto(12, y_resumos + 44, 185, "Comparativo SAP não disponível para todas as semanas; o relatório não estima valores ausentes.", 5.8)
            y_etapas = min(220, y_resumos + 51)
        faixa(11, y_etapas, 188, "SITUAÇÃO DAS APROVAÇÕES SEMANAIS")
        for idx, item in enumerate((snapshot.get("status_etapas", []) or [])[:5]):
            yy = y_etapas + 9 + idx * 5
            pdf.set_xy(12, yy)
            pdf.set_font("Arial", "", 5.8)
            pdf.set_text_color(*(VERDE if item.get("concluida") else VERMELHO))
            pdf.cell(185, 3.5, _texto_pdf(f"{item.get('nome', item.get('etapa', ''))}: {'APROVADA' if item.get('concluida') else 'PENDENTE'}"))
        disclaimer_y = 258

    pdf.set_xy(11, disclaimer_y)
    pdf.set_font("Arial", "I", 5.8)
    pdf.set_text_color(*CHUMBO)
    disclaimer = "Relatório executivo de consulta e aprovação interna. As aprovações ficam vinculadas ao hash da versão congelada. A assinatura é eletrônica interna e não equivale à certificação ICP-Brasil."
    pdf.multi_cell(188, 3.2, _texto_pdf(disclaimer))

    pdf.set_y(278)
    pdf.set_draw_color(*LARANJA)
    pdf.line(11, 278, 199, 278)
    pdf.set_xy(11, 280)
    pdf.set_font("Arial", "", 6)
    pdf.set_text_color(*CHUMBO)
    pdf.cell(188, 4, _texto_pdf(f"S.I.N. Implant System | Gerado em {snapshot.get('gerado_em', '')} | Versão congelada para auditoria"), align="C")
    return bytes(pdf.output())

def criar_ou_recuperar_fechamento(
    *, tipo: str, ano: int, mes: int, semana: int | None,
    data_inicio: dt.date, data_fim: dt.date, snapshot: dict[str, Any], usuario: str,
) -> dict[str, Any]:
    """Cria versão imutável; se os dados não mudaram, reutiliza a versão atual."""
    base, key, headers = _api()
    snapshot_base = dict(snapshot)
    snapshot_base.pop("gerado_em", None)
    payload_bytes = json.dumps(snapshot_base, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")
    hash_dados = hashlib.sha256(payload_bytes).hexdigest()
    existentes = listar_fechamentos(tipo, data_inicio, data_fim)
    if existentes and str(existentes[0].get("hash_dados")) == hash_dados:
        return existentes[0]

    versao = max([int(x.get("versao", 0) or 0) for x in existentes] + [0]) + 1
    snapshot_pdf = dict(snapshot_base)
    snapshot_pdf["gerado_em"] = dt.datetime.now(dt.timezone.utc).astimezone().strftime("%d/%m/%Y %H:%M:%S")
    pdf_bytes = gerar_pdf_executivo(snapshot_pdf, tipo)
    pdf_hash = hashlib.sha256(pdf_bytes).hexdigest()
    pasta = "semanal" if tipo == "semanal" else "mensal"
    subperiodo = f"semana-{int(semana):02d}" if tipo == "semanal" and semana else "consolidado"
    storage_path = f"{pasta}/{ano}/{mes:02d}/{subperiodo}/v{versao}_{pdf_hash}.pdf"
    headers_storage = _headers_supabase(key)
    headers_storage["Content-Type"] = "application/pdf"
    headers_storage["x-upsert"] = "true"
    response = requests.post(_storage_url(base, storage_path), headers=headers_storage, data=pdf_bytes, timeout=90)
    if not response.ok:
        raise RuntimeError(f"Falha ao armazenar PDF privado no Supabase Storage (HTTP {response.status_code}).")

    row = {
        "tipo": tipo, "ano_ref": int(ano), "mes_ref": int(mes), "semana_ref": int(semana) if semana else None,
        "periodo_inicio": data_inicio.isoformat(), "periodo_fim": data_fim.isoformat(),
        "versao": versao, "hash_dados": hash_dados, "pdf_hash": pdf_hash,
        "storage_path": storage_path, "status": "aguardando_assinaturas",
        "proxima_etapa": "tiago" if tipo == "semanal" else "fernanda",
        "snapshot": snapshot_pdf, "criado_por": (usuario or "").strip().lower(),
    }
    headers_insert = dict(headers)
    headers_insert["Prefer"] = "return=representation"
    insert = requests.post(_rest_url(base, TABELA_FECHAMENTOS), headers=headers_insert, json=row, timeout=35)
    if not insert.ok:
        raise RuntimeError(f"Falha ao registrar o fechamento no Supabase (HTTP {insert.status_code}).")
    result = insert.json()
    if not isinstance(result, list) or not result:
        raise RuntimeError("O Supabase não retornou o registro do fechamento criado.")
    return result[0]


def registrar_assinatura(fechamento_id: str, etapa: str, email: str, pdf_hash: str, comentario: str = "") -> dict[str, Any]:
    base, key, headers = _api()
    headers["Prefer"] = "return=representation"
    response = requests.post(
        f"{base}/rest/v1/rpc/portal_car_registrar_assinatura",
        headers=headers,
        json={
            "p_fechamento_id": fechamento_id,
            "p_etapa": etapa,
            "p_email": (email or "").strip().lower(),
            "p_pdf_hash": pdf_hash,
            "p_comentario": comentario or "",
        },
        timeout=35,
    )
    if not response.ok:
        try:
            msg = response.json().get("message") or response.text
        except Exception:
            msg = response.text
        raise RuntimeError(f"Aprovação não registrada: {msg}")
    data = response.json()
    if isinstance(data, list) and data:
        return data[0]
    return data if isinstance(data, dict) else {"ok": True}


def gerar_certificado_assinaturas(snapshot: dict[str, Any], fechamento: dict[str, Any], assinaturas: list[dict[str, Any]]) -> bytes:
    """Gera comprovante independente das assinaturas, referenciando o PDF congelado."""
    pdf = FPDF(orientation="P", unit="mm", format="A4")
    pdf.set_margins(15, 12, 15)
    pdf.set_auto_page_break(False)
    pdf.add_page()
    pdf.set_fill_color(*AZUL)
    pdf.rect(0, 0, 210, 30, style="F")
    pdf.set_fill_color(*LARANJA)
    pdf.rect(0, 30, 210, 2, style="F")
    pdf.set_text_color(255, 255, 255)
    pdf.set_font("Arial", "B", 14)
    pdf.set_xy(15, 9)
    pdf.cell(180, 7, _texto_pdf("S.I.N. | CERTIFICADO DE APROVAÇÕES INTERNAS"))
    pdf.set_y(42)
    pdf.set_text_color(*CHUMBO)
    pdf.set_font("Arial", "", 9)
    pdf.cell(180, 6, _texto_pdf(f"Tipo: {fechamento.get('tipo', '').upper()} | Período: {snapshot.get('periodo_label', '')}"), ln=1)
    pdf.cell(180, 6, _texto_pdf(f"Versão: {fechamento.get('versao')} | SHA-256 do relatório: {fechamento.get('pdf_hash')}"), ln=1)
    pdf.ln(7)
    pdf.set_font("Arial", "B", 10)
    pdf.set_text_color(*AZUL)
    pdf.cell(180, 7, _texto_pdf("TRILHA DE APROVAÇÃO"), ln=1)
    if not assinaturas:
        pdf.set_font("Arial", "", 9)
        pdf.set_text_color(*CHUMBO)
        pdf.cell(180, 6, _texto_pdf("Nenhuma assinatura registrada."), ln=1)
    for item in assinaturas:
        pdf.set_draw_color(*CINZA_CLARO)
        pdf.set_fill_color(248, 249, 251)
        pdf.rect(15, pdf.get_y(), 180, 20, style="DF")
        y = pdf.get_y() + 3
        pdf.set_xy(19, y)
        pdf.set_font("Arial", "B", 9)
        pdf.set_text_color(*AZUL)
        pdf.cell(170, 5, _texto_pdf(f"{item.get('aprovador_nome')} - {item.get('cargo')}"), ln=1)
        pdf.set_x(19)
        pdf.set_font("Arial", "", 8)
        pdf.set_text_color(*CHUMBO)
        pdf.cell(170, 5, _texto_pdf(f"{item.get('aprovador_email')} | Aprovado em: {item.get('assinado_em')}"), ln=1)
        pdf.set_y(y + 17)
    pdf.ln(8)
    pdf.set_font("Arial", "I", 7)
    pdf.set_text_color(*CHUMBO)
    pdf.multi_cell(180, 4, _texto_pdf("Este certificado registra aprovações eletrônicas internas vinculadas ao hash SHA-256 do relatório congelado. Não representa assinatura digital qualificada ICP-Brasil."))
    return bytes(pdf.output())
