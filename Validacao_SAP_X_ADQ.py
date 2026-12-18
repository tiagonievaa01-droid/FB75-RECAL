import os
import io
import re
import zlib
import math
import inspect
import zipfile
import unicodedata
import datetime
import json
from decimal import Decimal
from xml.sax.saxutils import escape as xml_escape
import xml.etree.ElementTree as ET

import pandas as pd
import streamlit as st
from instrucoes_uso import renderizar_botao_instrucoes

from auth_supabase import verificar_autenticacao, renderizar_controle_usuario_sidebar
from tema_sin import (
    aplicar_tema_sin,
    renderizar_cabecalho_sin,
    renderizar_logo_sidebar,
    renderizar_rodape_sin,
)
from tratamento_divergencias import (
    renderizar_resumo_operacional, renderizar_painel_tratamento,
    obter_correcoes, obter_campos_correcao, consumir_reprocessamento,
)
from fluxo_sequencial import exigir_etapa, registrar_etapa, gerar_token_execucao
from recuperacao_execucao import registrar_upload, iniciar_etapa, renderizar_aviso_recuperacao, botao_retomar_etapa, salvar_artefato

try:
    st.set_page_config(
        page_title="Validação SAP x ADQ — Recalendarização | S.I.N.",
        page_icon="favicon_sin.png",
        layout="wide",
        initial_sidebar_state="expanded",
    )
except Exception:
    pass

# ==============================================================================
# IDENTIDADE VISUAL OFICIAL — BRANDBOOK S.I.N. IMPLANT SYSTEM (UNIFICADA)
# ==============================================================================
SIN_COLORS = {
    "azul": "#00629D",
    "azul_escuro": "#0F294A",
    "azul_hover": "#004D7A",
    "laranja": "#ED8C00",
    "vermelho": "#C20019",
    "verde": "#15803D",
    "cinza_claro": "#D8D4D7",
    "cinza_chumbo": "#545860",
    "texto_escuro": "#23272D",
    "fundo_app": "#F3F5F8",
    "branco": "#FFFFFF",
}

SIN_EXTRA_CSS = f"""
<style>
.sin-col-heading {{
    color: {SIN_COLORS["azul"]} !important;
    font-size: 18px;
    font-weight: 700;
    margin: 4px 0 12px 0;
    line-height: 1.25;
}}
.sin-status-ok {{
    background: linear-gradient(135deg, #ECFDF5 0%, #D1FAE5 100%);
    border-left: 6px solid #15803D;
    border-radius: 10px;
    padding: 16px 20px;
    margin: 14px 0 18px 0;
    color: #064E3B;
}}
.sin-status-ok h3 {{
    margin: 0 0 4px 0;
    font-size: 17px;
    font-weight: 800;
    color: #065F46;
}}
.sin-status-ok p {{
    margin: 0;
    font-size: 13.5px;
    color: #047857;
}}
.sin-status-warn {{
    background: linear-gradient(135deg, #FFFBEB 0%, #FEF3C7 100%);
    border-left: 6px solid #ED8C00;
    border-radius: 10px;
    padding: 16px 20px;
    margin: 14px 0 18px 0;
    color: #78350F;
}}
.sin-status-warn h3 {{
    margin: 0 0 4px 0;
    font-size: 17px;
    font-weight: 800;
    color: #92400E;
}}
.sin-status-warn p {{
    margin: 0;
    font-size: 13.5px;
    color: #B45309;
}}
div[data-testid="stMetric"] {{
    background-color: {SIN_COLORS["branco"]} !important;
    border: 1px solid {SIN_COLORS["cinza_claro"]} !important;
    border-top: 3px solid {SIN_COLORS["azul"]} !important;
    border-radius: 10px !important;
    padding: 12px 12px !important;
    box-shadow: 0 1px 3px rgba(15, 41, 74, 0.06) !important;
}}
div[data-testid="stMetricLabel"],
div[data-testid="stMetricLabel"] > div,
div[data-testid="stMetricLabel"] p,
label[data-testid="stMetricLabel"] {{
    font-size: 12px !important;
    font-weight: 600 !important;
    color: {SIN_COLORS["cinza_chumbo"]} !important;
    line-height: 1.25 !important;
    white-space: normal !important;
    overflow: visible !important;
    text-overflow: unset !important;
}}
div[data-testid="stMetricValue"],
div[data-testid="stMetricValue"] > div {{
    font-size: clamp(14.5px, 1.15vw, 17.5px) !important;
    font-weight: 700 !important;
    color: {SIN_COLORS["azul_escuro"]} !important;
    line-height: 1.25 !important;
    white-space: nowrap !important;
    overflow: visible !important;
    text-overflow: unset !important;
}}
div[data-testid="stMetricDelta"],
div[data-testid="stMetricDelta"] > div {{
    font-size: 11.5px !important;
    font-weight: 600 !important;
    line-height: 1.2 !important;
}}
</style>
"""

# ==============================================================================
# PARÂMETROS CONTÁBEIS OFICIAIS S.I.N. (FBL3N & FBL5N POR BANDEIRA)
# ==============================================================================
BANDEIRAS_ORDEM = ["MASTER", "VISA", "ELO", "AMEX"]
ADQUIRENTES_ORDEM = ["GetNet", "Stone", "Pagarme"]

CONTA_FBL3N_POR_BANDEIRA = {
    "AMEX": "112023",
    "VISA": "112025",
    "MASTER": "112026",
    "ELO": "112028",
}
BANDEIRA_POR_CONTA_FBL3N = {v: k for k, v in CONTA_FBL3N_POR_BANDEIRA.items()}

CLIENTE_FBL5N_POR_BANDEIRA = {
    "AMEX": "123323",
    "VISA": "123324",
    "MASTER": "123321",
    "ELO": "123326",
}
BANDEIRA_POR_CLIENTE_FBL5N = {v: k for k, v in CLIENTE_FBL5N_POR_BANDEIRA.items()}


def _render_sin_header(titulo: str, subtitulo: str):
    renderizar_cabecalho_sin(
        titulo=titulo,
        subtitulo=subtitulo,
        badge="S.I.N. Implant System • Recalendarização",
        mostrar_stepper=False,
    )


# ==============================================================================
# UTILITÁRIOS DE LEITURA, NORMALIZAÇÃO E PARSING SAP / ADQUIRENTES
# ==============================================================================
def _safe_str(v) -> str:
    if v is None:
        return ""
    try:
        if pd.isna(v):
            return ""
    except Exception:
        pass
    s = str(v).strip()
    if s.lower() in ("nan", "none", "null", "<na>", "nat"):
        return ""
    return s


def _norm_text(s) -> str:
    raw = _safe_str(s)
    if not raw:
        return ""
    txt = unicodedata.normalize("NFKD", raw).encode("ASCII", "ignore").decode("ASCII")
    return re.sub(r"\s+", " ", txt).strip().upper()


def _clean_digits(v) -> str:
    """
    Extrai identificadores numéricos SAP (Conta FBL3N / Cliente FBL5N) como valor geral/numérico:
      - Remove decimais zerados (.0 / ,0 / .00), notação científica e zeros à esquerda do SAP.
    """
    s = _safe_str(v)
    if not s:
        return ""
    s_sci = s.replace(",", ".")
    if re.fullmatch(r"[+-]?\d+(?:\.\d+)?[eE][+-]?\d+", s_sci):
        try:
            s = f"{int(Decimal(s_sci))}"
        except Exception:
            pass
    s = re.sub(r"[.,]0+$", "", s)
    digits = re.sub(r"\D", "", s)
    if not digits:
        return ""
    return digits.lstrip("0") or "0"


def _clean_auth(v) -> str:
    """
    Normaliza código de autorização como tipo GERAL / NUMÉRICO para evitar erros de tipagem:
      - Remove espaços, decimais zerados (.0 / ,0 / .00) e notação científica.
      - Quando puramente numérico, trata como número inteiro (removendo zeros à esquerda,
        ex.: '012345', 12345 e '12345.0' convergem todos para '12345', igual ao formato Geral do Excel/SAP).
      - Quando alfanumérico, mantém letras e dígitos limpos em caixa alta.
      - Códigos zerados ('0', '000000') retornam '' (ausente/inválido).
    """
    s = _safe_str(v)
    if not s:
        return ""
    s_sci = s.replace(",", ".")
    if re.fullmatch(r"[+-]?\d+(?:\.\d+)?[eE][+-]?\d+", s_sci):
        try:
            s = f"{int(Decimal(s_sci))}"
        except Exception:
            pass
    s = re.sub(r"[.,]0+$", "", s)
    s = re.sub(r"\s+", "", s).upper()
    if not s or set(s) == {"0"}:
        return ""
    if s.isdigit():
        return str(int(s))
    return s


def _parse_sap_float(v) -> float:
    """Converte valores numéricos SAP e adquirentes em qualquer formatação (BR, US, moeda, negativo à direita)."""
    if v is None:
        return 0.0
    if isinstance(v, (int, float)):
        val = float(v)
        return 0.0 if (math.isnan(val) or math.isinf(val)) else val
    s = _safe_str(v).replace("\xa0", " ").replace("R$", "").replace("BRL", "").strip()
    if not s:
        return 0.0
    neg = False
    if s.endswith("-"):
        neg = True
        s = s[:-1].strip()
    if s.startswith("-"):
        neg = True
        s = s[1:].strip()
    if s.startswith("(") and s.endswith(")"):
        neg = True
        s = s[1:-1].strip()
    s_sci = s.replace(",", ".")
    if re.fullmatch(r"[+-]?\d+(?:\.\d+)?[eE][+-]?\d+", s_sci):
        try:
            num = float(s_sci)
            return -abs(num) if neg else num
        except Exception:
            pass
    s = re.sub(r"[^0-9.,]", "", s)
    if not s:
        return 0.0
    if "," in s and "." in s:
        if s.rfind(",") > s.rfind("."):
            s = s.replace(".", "").replace(",", ".")
        else:
            s = s.replace(",", "")
    elif "," in s:
        if s.count(",") > 1:
            s = s.replace(",", "")
        else:
            s = s.replace(",", ".")
    elif "." in s:
        if s.count(".") > 1:
            s = s.replace(".", "")
    try:
        num = float(s)
        return -num if neg else num
    except Exception:
        return 0.0


def _parse_int_safe(v, default: int = 1) -> int:
    s = _safe_str(v)
    if not s:
        return default
    sn = _norm_text(s)
    if sn in ("A VISTA", "AVISTA", "DEBITO", "DEBIT", "DEBIT_CARD"):
        return 1
    s = re.sub(r"[.,]0+$", "", s.strip())
    m = re.search(r"\d+", s)
    if not m:
        return default
    try:
        val = int(m.group(0))
        return val if val >= 1 else default
    except Exception:
        return default


def _format_date_br(v, default_str: str = "") -> str:
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return default_str
    if isinstance(v, (datetime.datetime, datetime.date, pd.Timestamp)):
        try:
            if pd.isna(v):
                return default_str
            return v.strftime("%d/%m/%Y")
        except Exception:
            return default_str
    s = _safe_str(v)
    if not s:
        return default_str

    # Serial numérico Excel
    if re.fullmatch(r"\d{5}(?:\.\d+)?", s):
        try:
            serial = float(s)
            if 20000 <= serial <= 80000:
                dt_xl = datetime.datetime(1899, 12, 30) + datetime.timedelta(days=serial)
                return dt_xl.strftime("%d/%m/%Y")
        except Exception:
            pass

    token = s.split(" ")[0].split("T")[0].strip()
    m_br = re.match(r"^(\d{1,2})[/.-](\d{1,2})[/.-](\d{2,4})$", token)
    if m_br:
        d, m, y = int(m_br.group(1)), int(m_br.group(2)), int(m_br.group(3))
        if y < 100:
            y += 2000
        try:
            return datetime.date(y, m, d).strftime("%d/%m/%Y")
        except Exception:
            return default_str

    m_iso = re.match(r"^(\d{4})[/.-](\d{1,2})[/.-](\d{1,2})$", token)
    if m_iso:
        y, m, d = int(m_iso.group(1)), int(m_iso.group(2)), int(m_iso.group(3))
        try:
            return datetime.date(y, m, d).strftime("%d/%m/%Y")
        except Exception:
            return default_str

    dt = pd.to_datetime(s, dayfirst=True, errors="coerce")
    if pd.notna(dt):
        return dt.strftime("%d/%m/%Y")
    return default_str


def _norm_brand(b) -> str:
    bn = _norm_text(b)
    if not bn:
        return "Outro"
    if "AMEX" in bn or "AMERICAN" in bn:
        return "AMEX"
    if "VISA" in bn:
        return "VISA"
    if "MASTER" in bn or "MAESTRO" in bn:
        return "MASTER"
    if "ELO" in bn:
        return "ELO"
    return bn


def _is_texto_generico_sap(texto_raw: str) -> bool:
    """
    Identifica textos padrão/genéricos do SAP na coluna Texto da FBL3N
    (ex.: 'Doc.conta do Razão Cartão de Crédito VI' ou semelhantes) que não
    nomeiam uma adquirente específica e devem ser desconsiderados na validação,
    priorizando Cód. Autorização, Bandeira, Valor e Parcelas.
    """
    tn = _norm_text(texto_raw)
    if not tn:
        return True
    padroes_genericos = (
        "DOC.CONTA",
        "DOC CONTA",
        "DOC. CONTA",
        "CONTA DO RAZAO",
        "CARTAO DE CREDITO",
        "CARTAO DE DEBITO",
        "CARTAO CREDITO",
        "CARTAO DEBITO",
    )
    return any(p in tn for p in padroes_genericos)


def _norm_adquirente(acq) -> str:
    an = _norm_text(acq)
    if not an:
        return ""
    if "GETNET" in an or "GET NET" in an:
        return "GetNet"
    if "STONE" in an:
        return "Stone"
    if "PAGAR" in an:
        return "Pagarme"
    if _is_texto_generico_sap(acq):
        return ""
    return ""


def _classify_status(raw_status) -> str:
    """
    Regra estrita de status das adquirentes:
    Considera APENAS:
      - Aprovado / Aprovada / Transação aprovada com sucesso / Confirmada /
        Transação executada com sucesso -> 'Confirmada'
      - Cancelada / Cancelado / Estornada / Estornado / Cancelada/Estornada -> 'Cancelada'
    Qualquer outro status fora desses retorna '' (não considerar).
    """
    st_norm = _norm_text(raw_status)
    if not st_norm:
        return ""

    st_compact = re.sub(r"\s*/\s*", "/", st_norm)

    if st_compact in (
        "CANCELADO",
        "CANCELADA",
        "ESTORNADO",
        "ESTORNADA",
        "CANCELADA/ESTORNADA",
        "CANCELADO/ESTORNADO",
        "ESTORNADA/CANCELADA",
        "ESTORNADO/CANCELADO",
        "TRANSACAO CANCELADA",
        "VENDA CANCELADA",
        "TRANSACAO ESTORNADA",
        "VENDA ESTORNADA",
    ):
        return "Cancelada"

    if st_compact in (
        "APROVADO",
        "APROVADA",
        "PAID",
        "PAGO",
        "PAGA",
        "AUTHORIZED",
        "CAPTURED",
        "TRANSACAO APROVADA COM SUCESSO",
        "CONFIRMADO",
        "CONFIRMADA",
        "TRANSACAO EXECUTADA COM SUCESSO",
    ):
        return "Confirmada"

    return ""


def _get_row_val(row, *candidates, contains_keywords=None) -> str:
    norm_map = {_norm_text(col): col for col in row.index}
    for cand in candidates:
        nc = _norm_text(cand)
        if nc in norm_map:
            val = _safe_str(row[norm_map[nc]])
            if val != "":
                return val
    if contains_keywords:
        kws = [_norm_text(k) for k in contains_keywords]
        for ncol, orig_col in norm_map.items():
            if all(k in ncol for k in kws):
                val = _safe_str(row[orig_col])
                if val != "":
                    return val
    return ""


def _read_csv_smart(file_bytes: bytes) -> pd.DataFrame:
    for enc in ("utf-8-sig", "utf-8", "cp1252", "latin1"):
        try:
            text = file_bytes.decode(enc)
            lines = [ln for ln in text.splitlines()[:10] if ln.strip()]
            sep = ";"
            if lines:
                first_line = lines[0]
                if first_line.count("\t") > first_line.count(";") and first_line.count("\t") >= first_line.count(","):
                    sep = "\t"
                elif first_line.count(",") > first_line.count(";"):
                    sep = ","
            df = pd.read_csv(io.StringIO(text), sep=sep, dtype=str, keep_default_na=False)
            if len(df.columns) <= 1 and sep != ";":
                df = pd.read_csv(io.StringIO(text), sep=";", dtype=str, keep_default_na=False)
            if len(df.columns) <= 1 and sep != ",":
                df = pd.read_csv(io.StringIO(text), sep=",", dtype=str, keep_default_na=False)
            return df
        except Exception:
            continue
    return pd.DataFrame()


def _fast_read_excel_xml(
    file_bytes: bytes,
    sheet_name: str = None,
    sheet_idx: int = 1,
    header_row: int = 1,
    auto_header_keywords: list = None,
) -> pd.DataFrame:
    """Leitor rápido e tolerante para planilhas .xlsx/.xlsm (incluindo exportações SAP ALV)."""
    try:
        zf = zipfile.ZipFile(io.BytesIO(file_bytes))
    except Exception:
        try:
            return pd.read_excel(io.BytesIO(file_bytes), dtype=str).fillna("")
        except Exception:
            return pd.DataFrame()

    with zf:
        shared_strings = []
        if "xl/sharedStrings.xml" in zf.namelist():
            root_ss = ET.fromstring(zf.read("xl/sharedStrings.xml"))
            for si in root_ss:
                parts = [t.text or "" for t in si.iter() if t.tag.endswith("}t")]
                shared_strings.append("".join(parts))

        target_xml = None
        if "xl/workbook.xml" in zf.namelist() and "xl/_rels/workbook.xml.rels" in zf.namelist():
            wb_root = ET.fromstring(zf.read("xl/workbook.xml"))
            rels_root = ET.fromstring(zf.read("xl/_rels/workbook.xml.rels"))
            rid_to_target = {}
            for rel in rels_root:
                rid = rel.attrib.get("Id", "")
                tgt = rel.attrib.get("Target", "").lstrip("/")
                if not tgt.startswith("xl/"):
                    tgt = f"xl/{tgt}"
                rid_to_target[rid] = tgt

            sheets = [el for el in wb_root.iter() if el.tag.endswith("}sheet")]
            if sheet_name:
                target_norm = _norm_text(sheet_name)
                for sh in sheets:
                    if _norm_text(sh.attrib.get("name", "")) == target_norm:
                        rid = next((v for k, v in sh.attrib.items() if k.endswith("}id")), "")
                        if rid in rid_to_target and rid_to_target[rid] in zf.namelist():
                            target_xml = rid_to_target[rid]
                            break
            if not target_xml and 1 <= sheet_idx <= len(sheets):
                rid = next((v for k, v in sheets[sheet_idx - 1].attrib.items() if k.endswith("}id")), "")
                if rid in rid_to_target and rid_to_target[rid] in zf.namelist():
                    target_xml = rid_to_target[rid]

        if not target_xml:
            cand = f"xl/worksheets/sheet{sheet_idx}.xml"
            target_xml = cand if cand in zf.namelist() else next(
                (n for n in sorted(zf.namelist()) if n.startswith("xl/worksheets/sheet")), None
            )
        if not target_xml:
            return pd.DataFrame()

        def col_to_idx(col_letters: str) -> int:
            res = 0
            for ch in col_letters:
                if "A" <= ch <= "Z":
                    res = res * 26 + (ord(ch) - ord("A") + 1)
            return res - 1

        rows_dict = {}
        max_col = 0
        ws_root = ET.fromstring(zf.read(target_xml))
        for row_el in ws_root.iter():
            if not row_el.tag.endswith("}row"):
                continue
            r_num = int(row_el.attrib.get("r", 0))
            row_vals = {}
            for c_el in row_el:
                if not c_el.tag.endswith("}c"):
                    continue
                ref = c_el.attrib.get("r", "")
                m_col = re.match(r"^([A-Z]+)", ref)
                c_idx = col_to_idx(m_col.group(1)) if m_col else len(row_vals)
                if c_idx > max_col:
                    max_col = c_idx
                c_type = c_el.attrib.get("t", "")
                val_str = ""
                if c_type == "s":
                    v_el = next((ch for ch in c_el if ch.tag.endswith("}v")), None)
                    if v_el is not None and v_el.text is not None:
                        idx_ss = int(v_el.text)
                        val_str = shared_strings[idx_ss] if 0 <= idx_ss < len(shared_strings) else ""
                elif c_type == "inlineStr":
                    val_str = "".join(t.text or "" for t in c_el.iter() if t.tag.endswith("}t"))
                else:
                    v_el = next((ch for ch in c_el if ch.tag.endswith("}v")), None)
                    val_str = v_el.text if (v_el is not None and v_el.text is not None) else ""
                row_vals[c_idx] = val_str
            if row_vals:
                rows_dict[r_num] = row_vals

        if not rows_dict:
            return pd.DataFrame()

        sorted_rnums = sorted(rows_dict.keys())
        chosen_header_r = header_row
        if auto_header_keywords:
            kws_norm = [_norm_text(k) for k in auto_header_keywords]
            best_score = -1
            for r_num in sorted_rnums[:30]:
                joined = " | ".join(_norm_text(v) for v in rows_dict[r_num].values())
                score = sum(1 for kw in kws_norm if kw in joined)
                if score > best_score and score >= 2:
                    best_score = score
                    chosen_header_r = r_num

        if chosen_header_r not in rows_dict:
            chosen_header_r = sorted_rnums[0]

        hdr_map = rows_dict[chosen_header_r]
        headers = []
        seen = {}
        for c_idx in range(max_col + 1):
            raw_h = _safe_str(hdr_map.get(c_idx, "")) or f"COL_{c_idx + 1}"
            if raw_h in seen:
                seen[raw_h] += 1
                raw_h = f"{raw_h}_{seen[raw_h]}"
            else:
                seen[raw_h] = 1
            headers.append(raw_h)

        data_rows = []
        for r_num in sorted_rnums:
            if r_num <= chosen_header_r:
                continue
            rmap = rows_dict[r_num]
            row_list = [_safe_str(rmap.get(c_idx, "")) for c_idx in range(max_col + 1)]
            if any(x != "" for x in row_list):
                data_rows.append(row_list)

        return pd.DataFrame(data_rows, columns=headers)


def _ler_planilha_sap(file_bytes: bytes, filename: str, keywords: list) -> pd.DataFrame:
    if filename.lower().endswith(".csv"):
        df = _read_csv_smart(file_bytes)
        if not df.empty and keywords:
            kws_norm = [_norm_text(k) for k in keywords]
            hdr_joined = " | ".join(_norm_text(c) for c in df.columns)
            if sum(1 for kw in kws_norm if kw in hdr_joined) < 2:
                for i in range(min(25, len(df))):
                    row_joined = " | ".join(_norm_text(v) for v in df.iloc[i].values)
                    if sum(1 for kw in kws_norm if kw in row_joined) >= 2:
                        new_cols = [_safe_str(v) or f"COL_{j+1}" for j, v in enumerate(df.iloc[i].values)]
                        df = df.iloc[i + 1 :].copy()
                        df.columns = new_cols
                        df = df.reset_index(drop=True)
                        break
        return df

    df = _fast_read_excel_xml(
        file_bytes,
        sheet_idx=1,
        header_row=1,
        auto_header_keywords=keywords,
    )
    if df is None or df.empty:
        try:
            df = pd.read_excel(io.BytesIO(file_bytes), dtype=str).fillna("")
        except Exception:
            df = pd.DataFrame()
    return df



def _ler_arquivo_csv_ou_xlsx(
    uploaded_file,
    *,
    sheet_name: str = None,
    sheet_idx: int = 1,
    header_row: int = 1,
    keywords: list = None,
) -> pd.DataFrame:
    """Lê um upload CSV ou XLSX, aplicando detecção de cabeçalho quando disponível."""
    if uploaded_file is None:
        return pd.DataFrame()
    nome = _safe_str(getattr(uploaded_file, "name", "arquivo.csv"))
    conteudo = uploaded_file.getvalue()
    ext = nome.lower().rsplit(".", 1)[-1] if "." in nome else ""
    kws = keywords or []
    if ext == "csv":
        return _ler_planilha_sap(conteudo, nome, kws)
    if ext == "xlsx":
        df = _fast_read_excel_xml(
            conteudo,
            sheet_name=sheet_name,
            sheet_idx=sheet_idx,
            header_row=header_row,
            auto_header_keywords=kws or None,
        )
        if df is None or df.empty:
            try:
                df = pd.read_excel(io.BytesIO(conteudo), sheet_name=sheet_name or 0, dtype=str).fillna("")
            except Exception:
                df = pd.DataFrame()
        return df
    return pd.DataFrame()


# ==============================================================================
# EXTRATORES DE DADOS: ADQUIRENTES (GETNET, STONE, PAGAR.ME FILIAIS), FBL3N E FBL5N
# ==============================================================================
def _extrair_adquirentes(
    df_getnet: pd.DataFrame,
    df_stone: pd.DataFrame,
    pagarme_files: list,
) -> tuple[list, dict]:
    """
    Extrai transações das adquirentes (GetNet, Stone, Pagar.me Filiais) aplicando
    as regras específicas de cada operadora:
      - GetNet: Status 'Aprovada' ou 'Cancelada/Estornada', Valor Bruto, Parcelas,
        Data/Hora da Venda (somente data) e Cód. Autorização (Geral/Numérico).
      - Stone: Último Status, Código de Autorização (Geral/Numérico), Valor Bruto (conversão numérica),
        N de Parcelas e Data da Venda (somente data).
      - Pagar.me: Status 'Transação aprovada com sucesso' (e aprovadas/canceladas),
        acquirer_message como Cód. Autorização (Geral/Numérico), payment_method de débito
        com installments nulo/vazio ou zero ('0') assume automaticamente 1 parcela.
    """
    itens = []
    stats_status = {
        "confirmadas": 0,
        "canceladas": 0,
        "ignoradas_outros_status": 0,
    }

    # 1. GetNet (CARTÕES)
    if df_getnet is not None and not df_getnet.empty:
        for idx, r in df_getnet.iterrows():
            st_class = _classify_status(
                _get_row_val(r, "STATUS DA TRANSAÇÃO", "STATUS DA TRANSACAO", "STATUS", contains_keywords=["STATUS"])
            )
            if not st_class:
                stats_status["ignoradas_outros_status"] += 1
                continue

            auth = _clean_auth(
                _get_row_val(
                    r,
                    "NÚMERO DE AUTORIZAÇÃO (AUT)",
                    "NUMERO DE AUTORIZACAO (AUT)",
                    "Nº DE AUTORIZAÇÃO (AUT)",
                    "NÚMERO DE AUTORIZAÇÃO",
                    "NUMERO DE AUTORIZACAO",
                    "AUTORIZAÇÃO",
                    "AUTORIZACAO",
                    contains_keywords=["AUTORIZACAO"],
                )
            )
            dt_venda = _format_date_br(
                _get_row_val(r, "DATA/HORA DA VENDA", "DATA DA VENDA", "DATA VENDA", contains_keywords=["DATA", "VENDA"]),
                "",
            )
            valor = round(
                abs(_parse_sap_float(_get_row_val(r, "VALOR BRUTO", "VALOR", contains_keywords=["VALOR", "BRUTO"]))),
                2,
            )
            bandeira = _norm_brand(_get_row_val(r, "BANDEIRA", contains_keywords=["BANDEIRA"]))
            parcelas_raw = _get_row_val(r, "PARCELAS", "QTD. PARCELAS", "NUMERO DE PARCELAS", contains_keywords=["PARCELA"])
            parcelas = _parse_int_safe(parcelas_raw, default=1)
            if not auth and valor <= 0:
                continue

            if st_class == "Cancelada":
                stats_status["canceladas"] += 1
            else:
                stats_status["confirmadas"] += 1

            itens.append({
                "adquirente": "GetNet",
                "linha": idx + 2,
                "auth": auth,
                "bandeira": bandeira,
                "data_venda": dt_venda,
                "parcelas": parcelas,
                "valor_bruto": valor,
                "status_adq": st_class,
                "data_valida": bool(dt_venda),
                "valor_valido": valor > 0,
                "parcelas_validas": bool(parcelas_raw),
            })

    # 2. Stone (Report)
    if df_stone is not None and not df_stone.empty:
        for idx, r in df_stone.iterrows():
            st_class = _classify_status(
                _get_row_val(r, "ULTIMO STATUS", "ÚLTIMO STATUS", "STATUS DA TRANSAÇÃO", "STATUS", contains_keywords=["STATUS"])
            )
            if not st_class:
                stats_status["ignoradas_outros_status"] += 1
                continue

            auth = _clean_auth(
                _get_row_val(
                    r,
                    "CÓDIGO DE AUTORIZAÇÃO",
                    "CODIGO DE AUTORIZACAO",
                    "AUTORIZACAO",
                    contains_keywords=["AUTORIZ"],
                )
            )
            dt_venda = _format_date_br(
                _get_row_val(r, "DATA DA VENDA", "DATA", contains_keywords=["DATA"]),
                "",
            )
            valor = round(
                abs(_parse_sap_float(_get_row_val(r, "VALOR BRUTO", "VALOR", contains_keywords=["VALOR"]))),
                2,
            )
            bandeira = _norm_brand(_get_row_val(r, "BANDEIRA", contains_keywords=["BANDEIRA"]))
            parcelas_raw = _get_row_val(r, "N DE PARCELAS", "Nº DE PARCELAS", "N° DE PARCELAS", "PARCELAS", contains_keywords=["PARCELA"])
            parcelas = _parse_int_safe(parcelas_raw, default=1)
            if not auth and valor <= 0:
                continue

            if st_class == "Cancelada":
                stats_status["canceladas"] += 1
            else:
                stats_status["confirmadas"] += 1

            itens.append({
                "adquirente": "Stone",
                "linha": idx + 2,
                "auth": auth,
                "bandeira": bandeira,
                "data_venda": dt_venda,
                "parcelas": parcelas,
                "valor_bruto": valor,
                "status_adq": st_class,
                "data_valida": bool(dt_venda),
                "valor_valido": valor > 0,
                "parcelas_validas": bool(parcelas_raw),
            })

    # 3. Pagar.me (Filiais CSV ou XLSX)
    for fp in pagarme_files:
        df_pm = _ler_arquivo_csv_ou_xlsx(
            fp,
            sheet_idx=1,
            header_row=1,
            keywords=["STATUS", "AUTHORIZATION", "ACQUIRER", "AMOUNT", "PARCELA"],
        )
        if df_pm.empty:
            continue
        for idx, r in df_pm.iterrows():
            st_class = _classify_status(_get_row_val(r, "Status", "STATUS", contains_keywords=["STATUS"]))
            if not st_class:
                stats_status["ignoradas_outros_status"] += 1
                continue

            # Regra Pagar.me: transações com payment_method de débito e installments
            # nulo/vazio ou igual a 0 são consideradas automaticamente como 1 parcela.
            payment_method_raw = _get_row_val(
                r,
                "payment_method",
                "Payment_Method",
                "payment_type",
                "Payment_Type",
                "Método de Pagamento",
                "Metodo de Pagamento",
                "Forma de Pagamento",
                "Tipo de Pagamento",
                contains_keywords=["PAYMENT", "METHOD"],
            )
            if not payment_method_raw:
                payment_method_raw = _get_row_val(r, contains_keywords=["PAGAMENTO"])
            pm_norm = _norm_text(payment_method_raw)
            is_debito = any(tok in pm_norm for tok in ("DEBIT", "DEBITO"))

            installments_raw = _get_row_val(
                r,
                "installments",
                "Installments",
                "Parcelas",
                contains_keywords=["INSTALLMENT"],
            )
            if not installments_raw:
                installments_raw = _get_row_val(r, contains_keywords=["PARCELA"])

            inst_clean = _safe_str(installments_raw)
            inst_num_str = re.sub(r"[.,]0+$", "", inst_clean)
            is_inst_nulo_ou_zero = (not inst_clean) or (inst_num_str in ("0", "-"))

            paid_date_raw = _get_row_val(
                r,
                "paid_date",
                "Paid_Date",
                "paid_at",
                "Paid_At",
                contains_keywords=["PAID", "DATE"],
            )
            dt_paid = _format_date_br(paid_date_raw, "")
            dt_created = _format_date_br(
                _get_row_val(
                    r,
                    "Created_Date",
                    "created_date",
                    "date_created",
                    "Data da Venda",
                    "Data",
                    contains_keywords=["CREATED"],
                ),
                "",
            )
            if not dt_created:
                dt_created = _format_date_br(_get_row_val(r, contains_keywords=["DATA"]), "")

            if is_debito and is_inst_nulo_ou_zero:
                parcelas = 1
                dt_venda = dt_paid or dt_created
            elif is_inst_nulo_ou_zero:
                if not dt_paid and not dt_created:
                    stats_status["ignoradas_outros_status"] += 1
                    continue
                parcelas = 1
                dt_venda = dt_paid or dt_created
            else:
                parcelas = _parse_int_safe(installments_raw, default=1)
                dt_venda = dt_paid or dt_created

            auth_acq = _clean_auth(
                _get_row_val(
                    r,
                    "Acquirer_Authorization_Code",
                    "acquirer_authorization_code",
                    contains_keywords=["AUTHORIZATION", "CODE"],
                )
            )
            auth_gen = _clean_auth(_get_row_val(r, "Authorization_Code", "authorization_code"))
            auth_pt = _clean_auth(
                _get_row_val(r, "Autorização", "Código de Autorização", contains_keywords=["AUTORIZ"])
            )
            raw_msg = _get_row_val(r, "acquirer_message", "Acquirer_Message", contains_keywords=["ACQUIRER", "MESSAGE"])
            auth_msg = ""
            if raw_msg and "APROVAD" not in _norm_text(raw_msg) and "SUCESSO" not in _norm_text(raw_msg):
                auth_msg = _clean_auth(raw_msg)

            auth = auth_acq or auth_gen or auth_pt or auth_msg

            paid_cents = abs(_parse_sap_float(_get_row_val(r, "Paid_Amount_In_Cents", "paid_amount_in_cents")))
            amt_cents = abs(_parse_sap_float(_get_row_val(r, "Amount_In_Cents", "amount_in_cents")))
            if paid_cents > 0:
                valor = round(paid_cents / 100.0, 2)
            elif amt_cents > 0:
                valor = round(amt_cents / 100.0, 2)
            else:
                valor = round(
                    abs(
                        _parse_sap_float(
                            _get_row_val(
                                r,
                                "Paid_Amount",
                                "paid_amount",
                                "Amount",
                                "amount",
                                "Valor",
                                "Valor Bruto",
                                contains_keywords=["VALOR"],
                            )
                        )
                    ),
                    2,
                )

            bandeira = _norm_brand(_get_row_val(r, "Card_Brand", "card_brand", "Bandeira", contains_keywords=["BRAND"]))
            if bandeira == "Outro":
                bandeira = _norm_brand(_get_row_val(r, contains_keywords=["BANDEIRA"]))

            if not auth and valor <= 0:
                continue

            if st_class == "Cancelada":
                stats_status["canceladas"] += 1
            else:
                stats_status["confirmadas"] += 1

            itens.append({
                "adquirente": "Pagarme",
                "linha": idx + 2,
                "auth": auth,
                "bandeira": bandeira,
                "data_venda": dt_venda,
                "parcelas": parcelas,
                "valor_bruto": valor,
                "status_adq": st_class,
                "data_valida": bool(dt_venda),
                "valor_valido": valor > 0,
                "parcelas_validas": (not is_inst_nulo_ou_zero) or is_debito,
            })

    return itens, stats_status


def _extrair_fbl3n(df_fbl3n: pd.DataFrame) -> list:
    """
    Extrai lançamentos da FBL3N nas contas de bandeiras (112023, 112025, 112026, 112028):
      - Coluna Conta -> Bandeira
      - Coluna Texto -> Adquirente (Getnet, Stone, Pagarme)
      - Coluna Montante em moeda interna -> Valor da parcela
      - Coluna Data do documento -> Data da venda (sem horas)
      - Coluna Referência -> Cód. de Autorização (Geral/Numérico)
    """
    itens = []
    if df_fbl3n is None or df_fbl3n.empty:
        return itens

    for idx, r in df_fbl3n.iterrows():
        conta_raw = _get_row_val(
            r,
            "Conta",
            "Conta do Razão",
            "Conta Razão",
            "Account",
            "G/L Account",
            contains_keywords=["CONTA"],
        )
        conta = _clean_digits(conta_raw)
        if conta not in BANDEIRA_POR_CONTA_FBL3N:
            continue

        bandeira = BANDEIRA_POR_CONTA_FBL3N[conta]
        texto_raw = _get_row_val(r, "Texto", "Text", contains_keywords=["TEXTO"])
        adq_texto = _norm_adquirente(texto_raw)

        # Regra FBL3N: coluna Referência equivale ao código de autorização (Geral/Numérico)
        ref_raw = _get_row_val(
            r,
            "Referência",
            "Referencia",
            "Reference",
            contains_keywords=["REFERENC"],
        )
        auth = _clean_auth(ref_raw)

        dt_doc = _format_date_br(
            _get_row_val(
                r,
                "Data do documento",
                "Data documento",
                "Data doc.",
                "Document Date",
                contains_keywords=["DATA", "DOC"],
            ),
            "",
        )
        if not dt_doc:
            dt_doc = _format_date_br(_get_row_val(r, contains_keywords=["DATA"]), "")

        montante_raw = _get_row_val(
            r,
            "Montante em moeda interna",
            "Montante em MI",
            "Montante",
            "Amount in local currency",
            contains_keywords=["MONTANTE"],
        )
        valor = round(abs(_parse_sap_float(montante_raw)), 2)

        num_doc = _safe_str(
            _get_row_val(r, "Nº documento", "N° documento", "Numero documento", "Document Number", contains_keywords=["DOCUMENTO"])
        )

        # Ignora linhas de subtotal/total geradas pela exportação ALV do SAP (sem documento e sem data)
        if not dt_doc and not num_doc:
            continue

        itens.append({
            "linha": idx + 2,
            "conta": conta,
            "bandeira": bandeira,
            "texto_raw": texto_raw,
            "adquirente_texto": adq_texto,
            "auth": auth,
            "data_doc": dt_doc,
            "valor": valor,
            "num_doc": num_doc,
            "data_valida": bool(dt_doc),
            "valor_valido": valor > 0,
            "texto_adq_valido": bool(adq_texto),
        })
    return itens


def _extrair_fbl5n(df_fbl5n: pd.DataFrame) -> list:
    """
    Extrai partidas da FBL5N nas contas cliente das bandeiras (123323, 123324, 123321, 123326):
      - Coluna Cliente (ou Conta) -> Bandeira
      - Coluna Montante em moeda interna -> Valor da parcela
      - Coluna Data do documento -> Data da venda (sem horas)
      - Coluna Nº Autorização -> Cód. de Autorização (Geral/Numérico)
    """
    itens = []
    if df_fbl5n is None or df_fbl5n.empty:
        return itens

    for idx, r in df_fbl5n.iterrows():
        cli_raw = _get_row_val(
            r,
            "Cliente",
            "Conta",
            "Customer",
            "Account",
            contains_keywords=["CLIENTE"],
        )
        if not cli_raw:
            cli_raw = _get_row_val(r, contains_keywords=["CONTA"])
        cliente = _clean_digits(cli_raw)
        if cliente not in BANDEIRA_POR_CLIENTE_FBL5N:
            continue

        bandeira = BANDEIRA_POR_CLIENTE_FBL5N[cliente]
        # Regra FBL5N: coluna Nº Autorização equivale ao código de autorização (Geral/Numérico)
        auth_raw = _get_row_val(
            r,
            "Nº Autorização",
            "N° Autorização",
            "Nº Autorizacao",
            "N° Autorizacao",
            "No Autorização",
            "Numero Autorizacao",
            "Nº de Autorização",
            "Autorização",
            "Autorizacao",
            contains_keywords=["AUTORIZ"],
        )
        auth = _clean_auth(auth_raw)

        dt_doc = _format_date_br(
            _get_row_val(
                r,
                "Data do documento",
                "Data documento",
                "Data doc.",
                "Document Date",
                contains_keywords=["DATA", "DOC"],
            ),
            "",
        )
        if not dt_doc:
            dt_doc = _format_date_br(_get_row_val(r, contains_keywords=["DATA"]), "")

        montante_raw = _get_row_val(
            r,
            "Montante em moeda interna",
            "Montante em MI",
            "Montante",
            "Amount in local currency",
            contains_keywords=["MONTANTE"],
        )
        valor = round(abs(_parse_sap_float(montante_raw)), 2)

        num_doc = _safe_str(
            _get_row_val(r, "Nº documento", "N° documento", "Numero documento", "Document Number", contains_keywords=["DOCUMENTO"])
        )

        # Ignora linhas de subtotal/total geradas pela exportação ALV do SAP (sem documento e sem data)
        if not dt_doc and not num_doc:
            continue

        itens.append({
            "linha": idx + 2,
            "cliente": cliente,
            "bandeira": bandeira,
            "auth": auth,
            "data_doc": dt_doc,
            "valor": valor,
            "num_doc": num_doc,
            "data_valida": bool(dt_doc),
            "valor_valido": valor > 0,
        })
    return itens


# ==============================================================================
# MOTOR DE VALIDAÇÃO CRUZADA COMPLEMENTAR: ADQUIRENTES × (FBL3N ⊕ FBL5N)
# ==============================================================================
def _executar_validacao_baixa(
    itens_adq: list,
    itens_fbl3n: list,
    itens_fbl5n: list,
    tolerancia_centavos: float = 0.00,
) -> dict:
    """
    Motor de conciliação com CÓDIGO DE AUTORIZAÇÃO como chave primária.

    Ordem da validação:
      1) Localiza a autorização na adquirente e nas duas bases SAP.
      2) Confere bandeira (conta FBL3N / cliente FBL5N versus bandeira da adquirente).
      3) Confere data do documento SAP versus data da venda.
      4) Confere valor total (soma das linhas/parcelas), com tolerância definida.
      5) Confere quantidade de parcelas/linhas.
      6) Confere o texto da FBL3N para identificar a adquirente.

    Regra de exclusividade: uma autorização encontrada simultaneamente na FBL3N
    e na FBL5N é classificada como duplicidade SAP. As demais validações são
    executadas também para detalhar se, além da duplicidade, existem diferenças.
    """
    def _key(auth: str, prefix: str, idx: int) -> str:
        return auth if auth else f"__SEM_AUTH_{prefix}_{idx}__"

    def _ordered_bands(group: dict) -> list:
        bands = set(group.get("bandeiras", set()))
        return sorted(bands, key=lambda b: BANDEIRAS_ORDEM.index(b) if b in BANDEIRAS_ORDEM else 99)

    def _primary_band(*groups) -> str:
        # Prefer the acquirer-reported brand as the business reference; otherwise SAP.
        for group in groups:
            if group:
                bands = _ordered_bands(group)
                if bands:
                    return bands[0]
        return "Outro"

    def _set_text(values) -> str:
        return ", ".join(sorted(values)) if values else "-"

    # --------------------------- ADQUIRENTES ---------------------------
    grupos_adq = {}
    for idx, it in enumerate(itens_adq):
        auth = _clean_auth(it.get("auth", ""))
        key = _key(auth, "ADQ", idx)
        band = it.get("bandeira") or "Outro"
        g = grupos_adq.setdefault(key, {
            "auth": auth,
            "bandeiras": set(),
            "adquirentes": set(),
            "status_adq": set(),
            "datas_venda": set(),
            "linhas_adq": 0,
            "max_parcelas_col": 1,
            "valor_adq": 0.0,
            "linhas_sem_data": 0,
            "linhas_sem_valor": 0,
            "linhas_sem_parcelas": 0,
        })
        if band:
            g["bandeiras"].add(band)
        if it.get("adquirente"):
            g["adquirentes"].add(it["adquirente"])
        if it.get("status_adq"):
            g["status_adq"].add(it["status_adq"])
        if it.get("data_venda"):
            g["datas_venda"].add(it["data_venda"])
        if not it.get("data_valida", bool(it.get("data_venda"))):
            g["linhas_sem_data"] += 1
        if not it.get("valor_valido", float(it.get("valor_bruto", 0) or 0) > 0):
            g["linhas_sem_valor"] += 1
        if not it.get("parcelas_validas", bool(it.get("parcelas"))):
            g["linhas_sem_parcelas"] += 1
        g["linhas_adq"] += 1
        try:
            g["max_parcelas_col"] = max(g["max_parcelas_col"], int(it.get("parcelas", 1) or 1))
        except Exception:
            pass
        g["valor_adq"] = round(g["valor_adq"] + float(it.get("valor_bruto", 0) or 0), 2)
    for g in grupos_adq.values():
        # Handles both source formats: one sale row with installment quantity,
        # or one row per installment. The SAP comparison is against installment lines.
        g["parcelas_adq"] = max(g["linhas_adq"], g["max_parcelas_col"])
        g["bandeira"] = _ordered_bands(g)[0] if _ordered_bands(g) else "Outro"

    # ------------------------------ FBL3N ------------------------------
    grupos_fbl3n = {}
    for idx, it in enumerate(itens_fbl3n):
        auth = _clean_auth(it.get("auth", ""))
        key = _key(auth, "FBL3N", idx)
        g = grupos_fbl3n.setdefault(key, {
            "auth": auth,
            "bandeiras": set(),
            "contas": set(),
            "textos_raw": set(),
            "adqs_texto": set(),
            "datas_doc": set(),
            "linhas_fbl3n": 0,
            "valor_fbl3n": 0.0,
            "docs_sap": set(),
            "linhas_sem_data": 0,
            "linhas_sem_valor": 0,
            "linhas_sem_texto_adq": 0,
        })
        if it.get("bandeira"):
            g["bandeiras"].add(it["bandeira"])
        if it.get("conta"):
            g["contas"].add(it["conta"])
        if it.get("texto_raw"):
            g["textos_raw"].add(it["texto_raw"])
        if it.get("adquirente_texto"):
            g["adqs_texto"].add(it["adquirente_texto"])
        if not it.get("texto_adq_valido", bool(it.get("adquirente_texto"))):
            g["linhas_sem_texto_adq"] += 1
        if it.get("data_doc"):
            g["datas_doc"].add(it["data_doc"])
        if not it.get("data_valida", bool(it.get("data_doc"))):
            g["linhas_sem_data"] += 1
        if not it.get("valor_valido", float(it.get("valor", 0) or 0) > 0):
            g["linhas_sem_valor"] += 1
        if it.get("num_doc"):
            g["docs_sap"].add(it["num_doc"])
        g["linhas_fbl3n"] += 1
        g["valor_fbl3n"] = round(g["valor_fbl3n"] + float(it.get("valor", 0) or 0), 2)
    for g in grupos_fbl3n.values():
        g["bandeira"] = _ordered_bands(g)[0] if _ordered_bands(g) else "Outro"

    # ------------------------------ FBL5N ------------------------------
    grupos_fbl5n = {}
    for idx, it in enumerate(itens_fbl5n):
        auth = _clean_auth(it.get("auth", ""))
        key = _key(auth, "FBL5N", idx)
        g = grupos_fbl5n.setdefault(key, {
            "auth": auth,
            "bandeiras": set(),
            "clientes": set(),
            "datas_doc": set(),
            "linhas_fbl5n": 0,
            "valor_fbl5n": 0.0,
            "docs_sap": set(),
            "linhas_sem_data": 0,
            "linhas_sem_valor": 0,
        })
        if it.get("bandeira"):
            g["bandeiras"].add(it["bandeira"])
        if it.get("cliente"):
            g["clientes"].add(it["cliente"])
        if it.get("data_doc"):
            g["datas_doc"].add(it["data_doc"])
        if not it.get("data_valida", bool(it.get("data_doc"))):
            g["linhas_sem_data"] += 1
        if not it.get("valor_valido", float(it.get("valor", 0) or 0) > 0):
            g["linhas_sem_valor"] += 1
        if it.get("num_doc"):
            g["docs_sap"].add(it["num_doc"])
        g["linhas_fbl5n"] += 1
        g["valor_fbl5n"] = round(g["valor_fbl5n"] + float(it.get("valor", 0) or 0), 2)
    for g in grupos_fbl5n.values():
        g["bandeira"] = _ordered_bands(g)[0] if _ordered_bands(g) else "Outro"

    todas_chaves = sorted(
        set(grupos_adq) | set(grupos_fbl3n) | set(grupos_fbl5n),
        key=lambda x: (x.startswith("__SEM_AUTH_"), (0, int(x)) if x.isdigit() else (1, str(x))),
    )

    conciliados, divergencias = [], []
    for auth_key in todas_chaves:
        ga = grupos_adq.get(auth_key)
        g3 = grupos_fbl3n.get(auth_key)
        g5 = grupos_fbl5n.get(auth_key)
        auth = (ga or g3 or g5 or {}).get("auth", "")
        auth_disp = auth or "(Sem Cód. Autorização)"
        band = _primary_band(ga, g3, g5)

        adq_str = _set_text(ga["adquirentes"]) if ga else "-"
        st_adq_str = _set_text(ga["status_adq"]) if ga else "-"
        texto_3n_str = _set_text(g3["textos_raw"]) if g3 else "-"
        conta_3n_str = _set_text(g3["contas"]) if g3 else "-"
        cli_5n_str = _set_text(g5["clientes"]) if g5 else "-"
        dt_adq_str = _set_text(ga["datas_venda"]) if ga else "-"
        dt_3n_str = _set_text(g3["datas_doc"]) if g3 else "-"
        dt_5n_str = _set_text(g5["datas_doc"]) if g5 else "-"
        bands_adq = set(ga["bandeiras"]) if ga else set()
        bands_3n = set(g3["bandeiras"]) if g3 else set()
        bands_5n = set(g5["bandeiras"]) if g5 else set()
        bands_all = bands_adq | bands_3n | bands_5n
        bands_disp = _set_text(bands_all) if bands_all else "-"

        parc_adq = ga["parcelas_adq"] if ga else 0
        parc_3n = g3["linhas_fbl3n"] if g3 else 0
        parc_5n = g5["linhas_fbl5n"] if g5 else 0
        val_adq = round(ga["valor_adq"], 2) if ga else 0.0
        val_3n = round(g3["valor_fbl3n"], 2) if g3 else 0.0
        val_5n = round(g5["valor_fbl5n"], 2) if g5 else 0.0
        val_sap = round(val_3n + val_5n, 2)

        motivos = []
        if not auth or auth_key.startswith("__SEM_AUTH_"):
            motivos.append("Código de autorização ausente/inválido; não foi possível estabelecer a chave principal")
        if ga:
            if ga["linhas_sem_data"]:
                motivos.append(f"Adquirente: {ga['linhas_sem_data']} linha(s) sem data de venda válida")
            if ga["linhas_sem_valor"]:
                motivos.append(f"Adquirente: {ga['linhas_sem_valor']} linha(s) sem valor válido")
            if ga["linhas_sem_parcelas"]:
                motivos.append(f"Adquirente: {ga['linhas_sem_parcelas']} linha(s) sem parcela/quantidade válida")
            if len(ga["adquirentes"]) > 1:
                motivos.append(f"Autorização repetida em mais de uma adquirente: {adq_str}")
        if g3:
            if g3["linhas_sem_data"]:
                motivos.append(f"FBL3N: {g3['linhas_sem_data']} linha(s) sem data do documento válida")
            if g3["linhas_sem_valor"]:
                motivos.append(f"FBL3N: {g3['linhas_sem_valor']} linha(s) sem montante válido")
            if g3["linhas_sem_texto_adq"]:
                motivos.append(f"FBL3N: {g3['linhas_sem_texto_adq']} linha(s) sem texto identificando GETNET, STONE ou PAGARME")
        if g5:
            if g5["linhas_sem_data"]:
                motivos.append(f"FBL5N: {g5['linhas_sem_data']} linha(s) sem data do documento válida")
            if g5["linhas_sem_valor"]:
                motivos.append(f"FBL5N: {g5['linhas_sem_valor']} linha(s) sem montante válido")

        # 1) A autorização é a chave principal. A bandeira é validada depois do match.
        if ga and g3 and bands_adq and bands_3n and bands_adq != bands_3n:
            motivos.append(f"Bandeira divergente FBL3N ({_set_text(bands_3n)}) vs Adquirente ({_set_text(bands_adq)})")
        if ga and g5 and bands_adq and bands_5n and bands_adq != bands_5n:
            motivos.append(f"Bandeira divergente FBL5N ({_set_text(bands_5n)}) vs Adquirente ({_set_text(bands_adq)})")
        if g3 and g5 and bands_3n and bands_5n and bands_3n != bands_5n:
            motivos.append(f"Bandeira divergente entre bases SAP: FBL3N ({_set_text(bands_3n)}) x FBL5N ({_set_text(bands_5n)})")
        if ga and len(bands_adq) > 1:
            motivos.append(f"Adquirentes: mesma autorização associada a mais de uma bandeira ({_set_text(bands_adq)})")
        if g3 and len(bands_3n) > 1:
            motivos.append(f"FBL3N: mesma autorização associada a mais de uma bandeira ({_set_text(bands_3n)})")
        if g5 and len(bands_5n) > 1:
            motivos.append(f"FBL5N: mesma autorização associada a mais de uma bandeira ({_set_text(bands_5n)})")

        # 2) Regra de duplicidade entre bases SAP: autorização é a chave primária.
        # A duplicidade é CONFIRMADA quando, além da mesma autorização, bandeira,
        # data, total e quantidade de linhas também coincidem entre FBL3N/FBL5N.
        classificacao_duplicidade = "Não identificada"
        if g3 is not None and g5 is not None:
            mesma_bandeira_sap = bool(bands_3n) and bands_3n == bands_5n
            mesma_data_sap = bool(g3["datas_doc"]) and g3["datas_doc"] == g5["datas_doc"]
            mesmo_valor_sap = abs(val_3n - val_5n) <= tolerancia_centavos
            mesmas_linhas_sap = parc_3n == parc_5n
            # Para confirmar a duplicidade, também exigimos que as validações
            # secundárias do SAP coincidam com o relatório da adquirente.
            mesmo_texto_adq = bool(ga) and g3["adqs_texto"] == ga["adquirentes"]
            mesma_bandeira_adq = bool(ga) and bands_adq == bands_3n == bands_5n
            mesma_data_adq = bool(ga) and ga["datas_venda"] == g3["datas_doc"] == g5["datas_doc"]
            mesmo_valor_adq = bool(ga) and abs(val_adq - val_3n) <= tolerancia_centavos and abs(val_adq - val_5n) <= tolerancia_centavos
            mesmas_linhas_adq = bool(ga) and parc_adq == parc_3n == parc_5n
            duplicidade_confirmada = all((
                mesma_bandeira_sap, mesma_data_sap, mesmo_valor_sap, mesmas_linhas_sap,
                mesmo_texto_adq, mesma_bandeira_adq, mesma_data_adq, mesmo_valor_adq, mesmas_linhas_adq,
            ))
            base_sap = "FBL3N + FBL5N (DUPLICIDADE CONFIRMADA)" if duplicidade_confirmada else "FBL3N + FBL5N (AUTORIZAÇÃO EM AMBAS)"
            if duplicidade_confirmada:
                classificacao_duplicidade = "DUPLICIDADE CONFIRMADA — autorização e todos os campos secundários coincidem"
                motivos.append(
                    "DUPLICIDADE SAP CONFIRMADA: o mesmo código de autorização está nas duas bases e "
                    "bandeira, data, valor total, quantidade de linhas e texto da adquirente também coincidem."
                )
            else:
                classificacao_duplicidade = "AUTORIZAÇÃO NAS DUAS BASES — CAMPOS SECUNDÁRIOS DIVERGENTES OU NÃO CONFIRMADOS"
                motivos.append(
                    "MESMA AUTORIZAÇÃO NAS DUAS BASES SAP: ocorrência para revisão; a duplicidade só é confirmada "
                    "quando bandeira, data, valor total, linhas e texto da adquirente também coincidem."
                )
                if not mesma_bandeira_sap:
                    motivos.append(f"FBL3N x FBL5N — bandeiras diferentes ({_set_text(bands_3n)} x {_set_text(bands_5n)})")
                if not mesma_data_sap:
                    motivos.append(f"FBL3N x FBL5N — datas diferentes ({dt_3n_str} x {dt_5n_str})")
                if not mesmo_valor_sap:
                    motivos.append(f"FBL3N x FBL5N — valores totais diferentes (R$ {val_3n:,.2f} x R$ {val_5n:,.2f})")
                if not mesmas_linhas_sap:
                    motivos.append(f"FBL3N x FBL5N — quantidade de linhas diferente ({parc_3n} x {parc_5n})")
                if ga and not mesma_bandeira_adq:
                    motivos.append(f"FBL3N/FBL5N x Adquirente — bandeiras não coincidem ({_set_text(bands_adq)} x {_set_text(bands_3n | bands_5n)})")
                if ga and not mesma_data_adq:
                    motivos.append(f"FBL3N/FBL5N x Adquirente — datas não coincidem ({dt_adq_str} x {dt_3n_str} / {dt_5n_str})")
                if ga and not mesmo_valor_adq:
                    motivos.append(f"FBL3N/FBL5N x Adquirente — valores totais não coincidem (Adq. R$ {val_adq:,.2f}; FBL3N R$ {val_3n:,.2f}; FBL5N R$ {val_5n:,.2f})")
                if ga and not mesmas_linhas_adq:
                    motivos.append(f"FBL3N/FBL5N x Adquirente — quantidade de linhas não coincide (Adq. {parc_adq}; FBL3N {parc_3n}; FBL5N {parc_5n})")
                if ga and not mesmo_texto_adq:
                    motivos.append(f"Texto FBL3N não coincide com a adquirente ({_set_text(g3['adqs_texto'])} x {adq_str})")
        elif g3 is not None:
            base_sap = "FBL3N"
        elif g5 is not None:
            base_sap = "FBL5N"
        else:
            base_sap = "Ausente no SAP"

        # 3) Data de venda/documento
        if ga and g3 and ga["datas_venda"] != g3["datas_doc"]:
            motivos.append(f"Data divergente FBL3N ({dt_3n_str}) vs Adquirente ({dt_adq_str})")
        if ga and g5 and ga["datas_venda"] != g5["datas_doc"]:
            motivos.append(f"Data divergente FBL5N ({dt_5n_str}) vs Adquirente ({dt_adq_str})")
        if g3 and g5 and g3["datas_doc"] != g5["datas_doc"]:
            motivos.append(f"Data divergente entre SAP: FBL3N ({dt_3n_str}) x FBL5N ({dt_5n_str})")

        # 4) Valor total (somatório de todas as linhas da autorização)
        if ga and g3 and abs(val_3n - val_adq) > tolerancia_centavos:
            motivos.append(f"Valor total divergente FBL3N (R$ {val_3n:,.2f}) vs Adquirente (R$ {val_adq:,.2f})")
        if ga and g5 and abs(val_5n - val_adq) > tolerancia_centavos:
            motivos.append(f"Valor total divergente FBL5N (R$ {val_5n:,.2f}) vs Adquirente (R$ {val_adq:,.2f})")
        if g3 and g5 and abs(val_3n - val_5n) > tolerancia_centavos:
            motivos.append(f"Valor total divergente entre SAP: FBL3N (R$ {val_3n:,.2f}) x FBL5N (R$ {val_5n:,.2f})")

        # 5) Quantidade de parcelas/linhas
        if ga and g3 and parc_adq != parc_3n:
            motivos.append(f"Parcelas/Linhas divergentes FBL3N ({parc_3n}) vs Adquirente ({parc_adq})")
        if ga and g5 and parc_adq != parc_5n:
            motivos.append(f"Parcelas/Linhas divergentes FBL5N ({parc_5n}) vs Adquirente ({parc_adq})")
        if g3 and g5 and parc_3n != parc_5n:
            motivos.append(f"Quantidade de linhas divergente entre SAP: FBL3N ({parc_3n}) x FBL5N ({parc_5n})")

        # 6) Texto da FBL3N identifica a adquirente correspondente.
        if ga and g3 and g3["adqs_texto"] != ga["adquirentes"]:
            motivos.append(f"Texto FBL3N divergente (FBL3N: '{_set_text(g3['adqs_texto'])}' vs Adquirente: '{adq_str}')")
        if g3 and not g3["adqs_texto"]:
            motivos.append("Texto FBL3N não identifica GETNET, STONE ou PAGARME")

        if ga and not g3 and not g5:
            motivos.append("Autorização encontrada na adquirente, mas ausente na FBL3N e na FBL5N")
        if not ga and (g3 or g5):
            motivos.append("Autorização encontrada no SAP, mas ausente nos relatórios das adquirentes")

        registro_base = {
            "Bandeira": band,
            "Bandeiras_Encontradas": bands_disp,
            "Base_SAP": base_sap,
            "Classificacao_Duplicidade": classificacao_duplicidade,
            "Conta_FBL3N": _set_text(g3["contas"]) if g3 else "-",
            "Cliente_FBL5N": _set_text(g5["clientes"]) if g5 else "-",
            "Adquirente": adq_str,
            "Status_Adq": st_adq_str,
            "Texto_FBL3N": texto_3n_str,
            "Cod_Autorizacao": auth_disp,
            "Data_Venda_Adq": dt_adq_str,
            "Data_Doc_FBL3N": dt_3n_str,
            "Data_Doc_FBL5N": dt_5n_str,
            "Parcelas_Adq": parc_adq,
            "Linhas_FBL3N": parc_3n,
            "Linhas_FBL5N": parc_5n,
            "Valor_Adquirente": val_adq,
            "Montante_FBL3N": val_3n,
            "Montante_FBL5N": val_5n,
            "Total_SAP": val_sap,
            "Dif_SAP_Adq": round(val_sap - val_adq, 2),
        }
        if not motivos:
            conciliados.append({**registro_base, "Status": f"100% CONCILIADO ({base_sap})"})
        else:
            divergencias.append({
                **registro_base,
                "Status": "DIVERGENTE",
                "Motivo_Divergencia": " | ".join(dict.fromkeys(motivos)),
            })

    # --------------------------- RESUMO POR BANDEIRA ---------------------------
    resumo_bandeiras = []
    for band in BANDEIRAS_ORDEM:
        # Cada autorização é contabilizada uma única vez no resumo, pela bandeira
        # de referência do grupo. Divergências de bandeira continuam detalhadas na aba própria.
        b_adq = [g for g in grupos_adq.values() if g["bandeira"] == band]
        b_3n = [g for g in grupos_fbl3n.values() if g["bandeira"] == band]
        b_5n = [g for g in grupos_fbl5n.values() if g["bandeira"] == band]
        qtd_adq, qtd_3n, qtd_5n = len(b_adq), len(b_3n), len(b_5n)
        p_adq = sum(g["parcelas_adq"] for g in b_adq)
        p_3n = sum(g["linhas_fbl3n"] for g in b_3n)
        p_5n = sum(g["linhas_fbl5n"] for g in b_5n)
        v_adq = round(sum(g["valor_adq"] for g in b_adq), 2)
        v_3n = round(sum(g["valor_fbl3n"] for g in b_3n), 2)
        v_5n = round(sum(g["valor_fbl5n"] for g in b_5n), 2)
        v_sap = round(v_3n + v_5n, 2)
        divs = [d for d in divergencias if band in d.get("Bandeiras_Encontradas", "")]
        resumo_bandeiras.append({
            "Bandeira": band,
            "Conta_FBL3N": CONTA_FBL3N_POR_BANDEIRA[band],
            "Cliente_FBL5N": CLIENTE_FBL5N_POR_BANDEIRA[band],
            "Auth_Adq": qtd_adq,
            "Auth_FBL3N": qtd_3n,
            "Auth_FBL5N": qtd_5n,
            "Auth_SAP_Total": qtd_3n + qtd_5n,
            "Parcelas_Adq": p_adq,
            "Parcelas_FBL3N": p_3n,
            "Parcelas_FBL5N": p_5n,
            "Parcelas_SAP_Total": p_3n + p_5n,
            "Valor_Adquirentes": v_adq,
            "Montante_FBL3N": v_3n,
            "Montante_FBL5N": v_5n,
            "Total_SAP": v_sap,
            "Dif_SAP_Adq": round(v_sap - v_adq, 2),
            "Status": "100% OK" if not divs and p_adq == p_3n + p_5n and abs(v_sap - v_adq) <= tolerancia_centavos else f"DIVERGENTE ({len(divs)})",
        })

    tot = {
        "auth_adq": sum(r["Auth_Adq"] for r in resumo_bandeiras),
        "auth_3n": sum(r["Auth_FBL3N"] for r in resumo_bandeiras),
        "auth_5n": sum(r["Auth_FBL5N"] for r in resumo_bandeiras),
        "auth_sap": sum(r["Auth_SAP_Total"] for r in resumo_bandeiras),
        "parc_adq": sum(r["Parcelas_Adq"] for r in resumo_bandeiras),
        "parc_3n": sum(r["Parcelas_FBL3N"] for r in resumo_bandeiras),
        "parc_5n": sum(r["Parcelas_FBL5N"] for r in resumo_bandeiras),
        "parc_sap": sum(r["Parcelas_SAP_Total"] for r in resumo_bandeiras),
        "val_adq": round(sum(r["Valor_Adquirentes"] for r in resumo_bandeiras), 2),
        "val_3n": round(sum(r["Montante_FBL3N"] for r in resumo_bandeiras), 2),
        "val_5n": round(sum(r["Montante_FBL5N"] for r in resumo_bandeiras), 2),
    }
    tot["val_sap"] = round(tot["val_3n"] + tot["val_5n"], 2)
    tot["dif_sap_adq"] = round(tot["val_sap"] - tot["val_adq"], 2)
    resumo_bandeiras.append({
        "Bandeira": "TOTAL GERAL",
        "Conta_FBL3N": "Todas",
        "Cliente_FBL5N": "Todas",
        "Auth_Adq": tot["auth_adq"],
        "Auth_FBL3N": tot["auth_3n"],
        "Auth_FBL5N": tot["auth_5n"],
        "Auth_SAP_Total": tot["auth_sap"],
        "Parcelas_Adq": tot["parc_adq"],
        "Parcelas_FBL3N": tot["parc_3n"],
        "Parcelas_FBL5N": tot["parc_5n"],
        "Parcelas_SAP_Total": tot["parc_sap"],
        "Valor_Adquirentes": tot["val_adq"],
        "Montante_FBL3N": tot["val_3n"],
        "Montante_FBL5N": tot["val_5n"],
        "Total_SAP": tot["val_sap"],
        "Dif_SAP_Adq": tot["dif_sap_adq"],
        "Status": "100% CONCILIADO" if not divergencias and tot["parc_adq"] == tot["parc_sap"] and abs(tot["dif_sap_adq"]) <= tolerancia_centavos else f"PENDENTE ({len(divergencias)})",
    })

    # ---------------------- RESUMO POR ADQUIRENTE x BANDEIRA ----------------------
    resumo_adq_bandeira = []
    for acq in ADQUIRENTES_ORDEM:
        for band in BANDEIRAS_ORDEM:
            sub_adq = [g for g in grupos_adq.values() if g["bandeira"] == band and acq in g["adquirentes"]]
            auths = {g["auth"] for g in sub_adq if g["auth"]}
            sub_3n = [g for g in grupos_fbl3n.values() if g["auth"] in auths]
            sub_5n = [g for g in grupos_fbl5n.values() if g["auth"] in auths]
            if not sub_adq and not sub_3n and not sub_5n:
                continue
            p_adq = sum(g["parcelas_adq"] for g in sub_adq)
            p_3n = sum(g["linhas_fbl3n"] for g in sub_3n)
            p_5n = sum(g["linhas_fbl5n"] for g in sub_5n)
            v_adq = round(sum(g["valor_adq"] for g in sub_adq), 2)
            v_3n = round(sum(g["valor_fbl3n"] for g in sub_3n), 2)
            v_5n = round(sum(g["valor_fbl5n"] for g in sub_5n), 2)
            v_sap = round(v_3n + v_5n, 2)
            auths_3n = {g["auth"] for g in sub_3n}
            auths_5n = {g["auth"] for g in sub_5n}
            duplicates = auths_3n & auths_5n
            sub_divs = [d for d in divergencias if d.get("Adquirente") == acq and band in d.get("Bandeiras_Encontradas", "")]
            ok = (not duplicates and not sub_divs and p_adq == p_3n + p_5n and abs(v_sap-v_adq) <= tolerancia_centavos)
            resumo_adq_bandeira.append({
                "Adquirente": acq,
                "Bandeira": band,
                "Conta_FBL3N": CONTA_FBL3N_POR_BANDEIRA[band],
                "Cliente_FBL5N": CLIENTE_FBL5N_POR_BANDEIRA[band],
                "Qtd_Auth_Adq": len(sub_adq),
                "Parcelas_Adq": p_adq,
                "Parcelas_FBL3N": p_3n,
                "Parcelas_FBL5N": p_5n,
                "Parcelas_SAP_Total": p_3n + p_5n,
                "Valor_Adquirente": v_adq,
                "Montante_FBL3N": v_3n,
                "Montante_FBL5N": v_5n,
                "Total_SAP": v_sap,
                "Dif_SAP_Adq": round(v_sap-v_adq, 2),
                "Status": "100% OK" if ok else "DIVERGENTE",
            })

    tudo_100 = (
        bool(todas_chaves)
        and not divergencias
        and tot["parc_adq"] == tot["parc_sap"]
        and abs(tot["dif_sap_adq"]) <= tolerancia_centavos
    )
    return {
        "tudo_100_porcento": tudo_100,
        "conciliados": conciliados,
        "divergencias": divergencias,
        "resumo_bandeiras": resumo_bandeiras,
        "resumo_adq_bandeira": resumo_adq_bandeira,
        "totais": {
            **tot,
            "auth_sap": tot["auth_3n"] + tot["auth_5n"],
            "parc_sap": tot["parc_3n"] + tot["parc_5n"],
        },
    }


def _fmt_brl(val: float) -> str:
    s = f"{val:,.2f}"
    return "R$ " + s.replace(",", "X").replace(".", ",").replace("X", ".")


# ==============================================================================
# GERADOR DE RELATÓRIO EXECUTIVO DOCX (COM PYTHON-DOCX OU FALLBACK NATIVO OOXML)
# ==============================================================================
def _gerar_docx_validacao(
    resultado: dict,
    usuario: str,
    arquivos_info: dict,
) -> bytes:
    agora_str = datetime.datetime.now().strftime("%d/%m/%Y %H:%M:%S")
    status_geral = (
        "100% CONCILIADO (ADQUIRENTES × [FBL3N ⊕ FBL5N])"
        if resultado["tudo_100_porcento"]
        else f"CONFERÊNCIA PARCIAL ({len(resultado['divergencias'])} DIVERGÊNCIA(S))"
    )
    tot = resultado["totais"]

    try:
        import docx
        from docx import Document
        from docx.shared import Inches, Pt, RGBColor
        from docx.enum.text import WD_ALIGN_PARAGRAPH
        from docx.enum.table import WD_TABLE_ALIGNMENT, WD_ALIGN_VERTICAL
        from docx.oxml import OxmlElement, parse_xml
        from docx.oxml.ns import nsdecls, qn

        NAVY = RGBColor(0x0F, 0x29, 0x4A)
        ROYAL = RGBColor(0x00, 0x62, 0x9D)
        TEXT_DARK = RGBColor(0x1E, 0x29, 0x3B)
        TEXT_MUTED = RGBColor(0x47, 0x55, 0x69)
        GREEN = RGBColor(0x15, 0x80, 0x3D)
        RED = RGBColor(0xC2, 0x00, 0x19)
        WHITE = RGBColor(0xFF, 0xFF, 0xFF)

        def set_bg(cell, hex_col):
            cell._tc.get_or_add_tcPr().append(
                parse_xml(f'<w:shd {nsdecls("w")} w:fill="{hex_col}"/>')
            )

        def set_pad(cell, t=55, b=55, l=80, r=80):
            tcPr = cell._tc.get_or_add_tcPr()
            tcMar = OxmlElement("w:tcMar")
            for side, val in [("top", t), ("bottom", b), ("left", l), ("right", r)]:
                el = OxmlElement(f"w:{side}")
                el.set(qn("w:w"), str(val))
                el.set(qn("w:type"), "dxa")
                tcMar.append(el)
            tcPr.append(tcMar)

        def set_tbl_borders(table, color="CBD5E1"):
            table._tbl.tblPr.append(
                parse_xml(
                    f'<w:tblBorders {nsdecls("w")}>'
                    f'<w:top w:val="single" w:sz="4" w:space="0" w:color="{color}"/>'
                    f'<w:bottom w:val="single" w:sz="4" w:space="0" w:color="{color}"/>'
                    f'<w:left w:val="single" w:sz="4" w:space="0" w:color="{color}"/>'
                    f'<w:right w:val="single" w:sz="4" w:space="0" w:color="{color}"/>'
                    f'<w:insideH w:val="single" w:sz="4" w:space="0" w:color="{color}"/>'
                    f'<w:insideV w:val="single" w:sz="4" w:space="0" w:color="{color}"/>'
                    f"</w:tblBorders>"
                )
            )

        def fmt_r(run, sz=9.0, bold=False, color=TEXT_DARK):
            run.font.name = "Calibri"
            run.font.size = Pt(sz)
            run.bold = bold
            run.font.color.rgb = color

        doc = Document()
        sec = doc.sections[0]
        sec.page_width = Inches(11.69)
        sec.page_height = Inches(8.27)
        sec.top_margin = Inches(0.45)
        sec.bottom_margin = Inches(0.5)
        sec.left_margin = Inches(0.45)
        sec.right_margin = Inches(0.45)

        # Banner superior S.I.N.
        banner = doc.add_table(rows=1, cols=2)
        banner.alignment = WD_TABLE_ALIGNMENT.CENTER
        banner.autofit = False
        c0, c1 = banner.rows[0].cells[0], banner.rows[0].cells[1]
        c0.width = Inches(8.8)
        c1.width = Inches(1.99)
        set_bg(c0, "0F294A")
        set_bg(c1, "0F294A")
        set_pad(c0, 110, 110, 140, 80)
        set_pad(c1, 110, 110, 80, 140)
        c1.vertical_alignment = WD_ALIGN_VERTICAL.CENTER

        p0 = c0.paragraphs[0]
        p0.paragraph_format.space_after = Pt(2)
        fmt_r(p0.add_run("S.I.N. IMPLANT SYSTEM  •  CONTAS A RECEBER  •  AUDITORIA SAP ECC"), 8, True, RGBColor(0x93, 0xC5, 0xFD))
        p1 = c0.add_paragraph()
        p1.paragraph_format.space_after = Pt(2)
        fmt_r(p1.add_run("Relatório de Validação SAP x ADQ — Adquirentes × (FBL3N ⊕ FBL5N)"), 14, True, WHITE)
        p2 = c0.add_paragraph()
        p2.paragraph_format.space_after = Pt(0)
        fmt_r(p2.add_run("Regra Complementar FBL3N × FBL5N por Bandeira (AMEX, VISA, MASTER, ELO), Adquirente, Parcelas e Montante"), 8.5, False, RGBColor(0xE2, 0xE8, 0xF0))

        pr0 = c1.paragraphs[0]
        pr0.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        pr0.paragraph_format.space_after = Pt(1)
        fmt_r(pr0.add_run("S.I.N."), 16, True, WHITE)
        pr1 = c1.add_paragraph()
        pr1.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        pr1.paragraph_format.space_after = Pt(0)
        fmt_r(pr1.add_run("Implant System"), 8, True, RGBColor(0xED, 0x8C, 0x00))

        # Metadados & Status
        p_meta = doc.add_paragraph()
        p_meta.paragraph_format.space_before = Pt(6)
        p_meta.paragraph_format.space_after = Pt(6)
        fmt_r(p_meta.add_run("Status da Validação: "), 9.5, True, NAVY)
        fmt_r(
            p_meta.add_run(f"{status_geral}    |    "),
            9.5,
            True,
            GREEN if resultado["tudo_100_porcento"] else RED,
        )
        fmt_r(p_meta.add_run(f"Emitido em: {agora_str}    |    Usuário: {usuario}"), 9.0, False, TEXT_MUTED)

        # Quadro KPIs
        kpi_tbl = doc.add_table(rows=2, cols=5)
        kpi_tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
        kpi_tbl.autofit = False
        set_tbl_borders(kpi_tbl, "CBD5E1")
        k_widths = [2.15, 2.15, 2.16, 2.16, 2.17]
        k_headers = [
            "Autorizações (Adq / 3N+5N)",
            "Parcelas (Adq / 3N+5N)",
            "Total Bruto Adquirentes",
            "Montante FBL3N / FBL5N",
            "Total SAP (3N + 5N)",
        ]
        k_vals = [
            f"{tot['auth_adq']} / {tot['auth_sap']} ({tot['auth_3n']}+{tot['auth_5n']})",
            f"{tot['parc_adq']} / {tot['parc_sap']} ({tot['parc_3n']}+{tot['parc_5n']})",
            _fmt_brl(tot["val_adq"]),
            f"{_fmt_brl(tot['val_3n'])} / {_fmt_brl(tot['val_5n'])}",
            _fmt_brl(tot["val_sap"]),
        ]
        for i in range(5):
            ch = kpi_tbl.rows[0].cells[i]
            cv = kpi_tbl.rows[1].cells[i]
            ch.width = Inches(k_widths[i])
            cv.width = Inches(k_widths[i])
            set_bg(ch, "F0F5FA")
            set_bg(cv, "FFFFFF")
            set_pad(ch, 45, 45, 60, 60)
            set_pad(cv, 60, 60, 60, 60)
            ph = ch.paragraphs[0]
            ph.alignment = WD_ALIGN_PARAGRAPH.CENTER
            ph.paragraph_format.space_after = Pt(0)
            fmt_r(ph.add_run(k_headers[i]), 8, True, TEXT_MUTED)

            pv = cv.paragraphs[0]
            pv.alignment = WD_ALIGN_PARAGRAPH.CENTER
            pv.paragraph_format.space_after = Pt(0)
            fmt_r(pv.add_run(k_vals[i]), 9.5, True, ROYAL)

        def add_section_title(txt):
            p = doc.add_paragraph()
            p.paragraph_format.space_before = Pt(10)
            p.paragraph_format.space_after = Pt(4)
            p.paragraph_format.keep_with_next = True
            fmt_r(p.add_run(txt), 10.5, True, NAVY)

        def build_styled_table(headers, rows, widths, right_cols=None, center_cols=None):
            right_cols = right_cols or set()
            center_cols = center_cols or set()
            tbl = doc.add_table(rows=len(rows) + 1, cols=len(headers))
            tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
            tbl.autofit = False
            set_tbl_borders(tbl, "CBD5E1")

            hdr_row = tbl.rows[0]
            hdr_row._tr.get_or_add_trPr().append(parse_xml(f'<w:tblHeader {nsdecls("w")}/>'))
            hdr_row._tr.get_or_add_trPr().append(parse_xml(f'<w:cantSplit {nsdecls("w")}/>'))
            for ci, htxt in enumerate(headers):
                cell = hdr_row.cells[ci]
                cell.width = Inches(widths[ci])
                set_bg(cell, "00629D")
                set_pad(cell, 45, 45, 50, 50)
                cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
                p = cell.paragraphs[0]
                p.paragraph_format.space_after = Pt(0)
                p.alignment = (
                    WD_ALIGN_PARAGRAPH.RIGHT if ci in right_cols
                    else (WD_ALIGN_PARAGRAPH.CENTER if ci in center_cols else WD_ALIGN_PARAGRAPH.LEFT)
                )
                fmt_r(p.add_run(htxt), 7.5, True, WHITE)

            for ri, rvals in enumerate(rows):
                row = tbl.rows[ri + 1]
                row._tr.get_or_add_trPr().append(parse_xml(f'<w:cantSplit {nsdecls("w")}/>'))
                is_total = str(rvals[0]).strip().upper() == "TOTAL GERAL"
                bg = "E2ECF7" if is_total else ("F8FAFC" if ri % 2 == 1 else "FFFFFF")
                for ci, val in enumerate(rvals):
                    cell = row.cells[ci]
                    cell.width = Inches(widths[ci])
                    set_bg(cell, bg)
                    set_pad(cell, 38, 38, 50, 50)
                    cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
                    p = cell.paragraphs[0]
                    p.paragraph_format.space_after = Pt(0)
                    p.alignment = (
                        WD_ALIGN_PARAGRAPH.RIGHT if ci in right_cols
                        else (WD_ALIGN_PARAGRAPH.CENTER if ci in center_cols else WD_ALIGN_PARAGRAPH.LEFT)
                    )
                    sval = str(val)
                    col_rgb = NAVY if (ci == 0 or is_total) else TEXT_DARK
                    if "100%" in sval:
                        col_rgb = GREEN
                    elif "DIVERGENTE" in sval or "PENDENTE" in sval:
                        col_rgb = RED
                    fmt_r(p.add_run(sval), 7.5, bold=(ci == 0 or is_total or "100%" in sval or "DIVERG" in sval), color=col_rgb)

        # Tabela 1: Consolidação por Bandeira
        add_section_title("1. Fechamento Consolidado por Bandeira (Adquirentes × [FBL3N ⊕ FBL5N])")
        t1_headers = [
            "Bandeira", "Conta 3N", "Cliente 5N",
            "Auth (Adq/3N+5N)", "Parc. Adq", "Linhas 3N", "Linhas 5N",
            "Valor Adq.", "Mont. FBL3N", "Mont. FBL5N", "Total SAP", "Status",
        ]
        t1_widths = [0.85, 0.65, 0.68, 0.95, 0.66, 0.66, 0.66, 1.12, 1.12, 1.12, 1.12, 1.20]
        t1_rows = []
        for r in resultado["resumo_bandeiras"]:
            t1_rows.append([
                r["Bandeira"],
                r["Conta_FBL3N"],
                r["Cliente_FBL5N"],
                f"{r['Auth_Adq']} / {r['Auth_SAP_Total']}",
                r["Parcelas_Adq"],
                r["Parcelas_FBL3N"],
                r["Parcelas_FBL5N"],
                _fmt_brl(r["Valor_Adquirentes"]),
                _fmt_brl(r["Montante_FBL3N"]),
                _fmt_brl(r["Montante_FBL5N"]),
                _fmt_brl(r["Total_SAP"]),
                r["Status"],
            ])
        build_styled_table(t1_headers, t1_rows, t1_widths, right_cols={7, 8, 9, 10}, center_cols={1, 2, 3, 4, 5, 6, 11})

        # Tabela 2: Adquirente x Bandeira
        if resultado["resumo_adq_bandeira"]:
            add_section_title("2. Detalhamento por Adquirente × Bandeira (GetNet, Stone, Pagar.me Filiais)")
            t2_headers = [
                "Adquirente", "Bandeira", "Conta 3N", "Cliente 5N",
                "Parc. Adq", "Linhas 3N", "Linhas 5N",
                "Valor Adq.", "Mont. FBL3N", "Mont. FBL5N", "Total SAP", "Status",
            ]
            t2_widths = [0.95, 0.78, 0.66, 0.70, 0.68, 0.68, 0.68, 1.12, 1.12, 1.12, 1.12, 1.18]
            t2_rows = []
            for r in resultado["resumo_adq_bandeira"]:
                t2_rows.append([
                    r["Adquirente"],
                    r["Bandeira"],
                    r["Conta_FBL3N"],
                    r["Cliente_FBL5N"],
                    r["Parcelas_Adq"],
                    r["Parcelas_FBL3N"],
                    r["Parcelas_FBL5N"],
                    _fmt_brl(r["Valor_Adquirente"]),
                    _fmt_brl(r["Montante_FBL3N"]),
                    _fmt_brl(r["Montante_FBL5N"]),
                    _fmt_brl(r["Total_SAP"]),
                    r["Status"],
                ])
            build_styled_table(t2_headers, t2_rows, t2_widths, right_cols={7, 8, 9, 10}, center_cols={2, 3, 4, 5, 6, 11})

        # Tabela de Divergências para correção (quando houver)
        if resultado["divergencias"]:
            add_section_title(f"⚠️ Divergências para correção Identificadas ({len(resultado['divergencias'])}) — Detalhamento e Motivo")
            td_headers = [
                "Bandeira", "Base SAP", "Adquirente", "Cód. Auth",
                "Parc (A/3/5)", "Valor Adq.", "Total SAP", "Dif.", "Motivo da Divergência",
            ]
            td_widths = [0.72, 0.85, 0.82, 0.88, 0.82, 1.05, 1.05, 0.85, 3.75]
            td_rows = []
            for r in resultado["divergencias"]:
                td_rows.append([
                    r["Bandeira"],
                    r["Base_SAP"],
                    r["Adquirente"],
                    r["Cod_Autorizacao"],
                    f"{r['Parcelas_Adq']}/{r['Linhas_FBL3N']}/{r['Linhas_FBL5N']}",
                    _fmt_brl(r["Valor_Adquirente"]),
                    _fmt_brl(r["Total_SAP"]),
                    _fmt_brl(r["Dif_SAP_Adq"]),
                    r["Motivo_Divergencia"],
                ])
            build_styled_table(td_headers, td_rows, td_widths, right_cols={5, 6, 7}, center_cols={1, 3, 4})

        # Tabela 3: Analítico por Código de Autorização
        add_section_title("3. Conferência Analítica por Código de Autorização")
        t3_headers = [
            "Bandeira", "Base SAP", "Adquirente", "Texto 3N", "Cód. Auth",
            "Dt. Venda", "Dt. SAP",
            "Parc (A/3/5)", "Valor Adq.", "Total SAP", "Status",
        ]
        t3_widths = [0.72, 0.85, 0.82, 0.82, 0.90, 0.80, 0.80, 0.85, 1.12, 1.12, 1.79]
        t3_rows = []
        for r in resultado["conciliados"]:
            dt_sap = r["Data_Doc_FBL3N"] if r["Base_SAP"] == "FBL3N" else r["Data_Doc_FBL5N"]
            t3_rows.append([
                r["Bandeira"],
                r["Base_SAP"],
                r["Adquirente"],
                r["Texto_FBL3N"],
                r["Cod_Autorizacao"],
                r["Data_Venda_Adq"],
                dt_sap,
                f"{r['Parcelas_Adq']}/{r['Linhas_FBL3N']}/{r['Linhas_FBL5N']}",
                _fmt_brl(r["Valor_Adquirente"]),
                _fmt_brl(r["Total_SAP"]),
                "100% OK",
            ])
        for r in resultado["divergencias"]:
            dt_sap = r["Data_Doc_FBL3N"] if r["Data_Doc_FBL3N"] != "-" else r["Data_Doc_FBL5N"]
            t3_rows.append([
                r["Bandeira"],
                r["Base_SAP"],
                r["Adquirente"],
                r["Texto_FBL3N"],
                r["Cod_Autorizacao"],
                r["Data_Venda_Adq"],
                dt_sap,
                f"{r['Parcelas_Adq']}/{r['Linhas_FBL3N']}/{r['Linhas_FBL5N']}",
                _fmt_brl(r["Valor_Adquirente"]),
                _fmt_brl(r["Total_SAP"]),
                "DIVERGENTE",
            ])
        if t3_rows:
            build_styled_table(t3_headers, t3_rows, t3_widths, right_cols={8, 9}, center_cols={1, 4, 5, 6, 7, 10})

        # Rodapé de trilha de auditoria
        p_foot = doc.add_paragraph()
        p_foot.paragraph_format.space_before = Pt(10)
        arq_desc = " | ".join(f"{k}: {v}" for k, v in arquivos_info.items() if v)
        fmt_r(
            p_foot.add_run(f"Arquivos validados: {arq_desc}\nS.I.N. Implant System — Recalendarização (Validação SAP x ADQ)"),
            7.8,
            False,
            TEXT_MUTED,
        )

        buf = io.BytesIO()
        doc.save(buf)
        return buf.getvalue()

    except ImportError:
        return _gerar_docx_fallback_nativo(resultado, usuario, agora_str, status_geral, arquivos_info)


def _gerar_docx_fallback_nativo(
    resultado: dict,
    usuario: str,
    agora_str: str,
    status_geral: str,
    arquivos_info: dict,
) -> bytes:
    """Gera arquivo .docx OOXML válido usando apenas stdlib Python caso python-docx não esteja instalado."""
    def p_xml(text: str, bold: bool = False, color: str = "1E293B", size_half_pt: int = 18) -> str:
        b_tag = "<w:b/>" if bold else ""
        return (
            f"<w:p><w:r><w:rPr>{b_tag}<w:color w:val=\"{color}\"/>"
            f"<w:sz w:val=\"{size_half_pt}\"/><w:szCs w:val=\"{size_half_pt}\"/></w:rPr>"
            f"<w:t xml:space=\"preserve\">{xml_escape(str(text))}</w:t></w:r></w:p>"
        )

    def tbl_xml(headers: list, rows: list) -> str:
        parts = [
            '<w:tbl><w:tblPr><w:tblBorders>'
            '<w:top w:val="single" w:sz="4" w:space="0" w:color="CBD5E1"/>'
            '<w:bottom w:val="single" w:sz="4" w:space="0" w:color="CBD5E1"/>'
            '<w:left w:val="single" w:sz="4" w:space="0" w:color="CBD5E1"/>'
            '<w:right w:val="single" w:sz="4" w:space="0" w:color="CBD5E1"/>'
            '<w:insideH w:val="single" w:sz="4" w:space="0" w:color="CBD5E1"/>'
            '<w:insideV w:val="single" w:sz="4" w:space="0" w:color="CBD5E1"/>'
            "</w:tblBorders></w:tblPr>"
        ]
        parts.append("<w:tr>")
        for h in headers:
            parts.append(
                '<w:tc><w:tcPr><w:shd w:val="clear" w:color="auto" w:fill="00629D"/></w:tcPr>'
                + p_xml(h, bold=True, color="FFFFFF", size_half_pt=16)
                + "</w:tc>"
            )
        parts.append("</w:tr>")
        for r in rows:
            parts.append("<w:tr>")
            for val in r:
                parts.append("<w:tc>" + p_xml(val, bold=False, color="1E293B", size_half_pt=16) + "</w:tc>")
            parts.append("</w:tr>")
        parts.append("</w:tbl>")
        return "".join(parts)

    body_parts = [
        p_xml("S.I.N. IMPLANT SYSTEM — VALIDAÇÃO SAP x ADQ (ADQUIRENTES × [FBL3N ⊕ FBL5N])", bold=True, color="0F294A", size_half_pt=26),
        p_xml(f"Status: {status_geral} | Emitido em: {agora_str} | Usuário: {usuario}", bold=True, color="00629D", size_half_pt=18),
        p_xml("1. Fechamento Consolidado por Bandeira", bold=True, color="0F294A", size_half_pt=20),
    ]
    t1_h = ["Bandeira", "Conta 3N", "Cliente 5N", "Parc. Adq", "Linhas 3N", "Linhas 5N", "Valor Adq.", "Mont. FBL3N", "Mont. FBL5N", "Total SAP", "Status"]
    t1_r = [
        [
            r["Bandeira"], r["Conta_FBL3N"], r["Cliente_FBL5N"],
            r["Parcelas_Adq"], r["Parcelas_FBL3N"], r["Parcelas_FBL5N"],
            _fmt_brl(r["Valor_Adquirentes"]), _fmt_brl(r["Montante_FBL3N"]), _fmt_brl(r["Montante_FBL5N"]), _fmt_brl(r["Total_SAP"]), r["Status"],
        ]
        for r in resultado["resumo_bandeiras"]
    ]
    body_parts.append(tbl_xml(t1_h, t1_r))
    body_parts.append(p_xml("2. Detalhamento por Código de Autorização", bold=True, color="0F294A", size_half_pt=20))
    t2_h = ["Bandeira", "Base SAP", "Adquirente", "Texto 3N", "Cód. Auth", "Dt. Venda", "Parc (A/3/5)", "Valor Adq.", "Total SAP", "Status"]
    t2_r = [
        [
            r["Bandeira"], r["Base_SAP"], r["Adquirente"], r["Texto_FBL3N"], r["Cod_Autorizacao"], r["Data_Venda_Adq"],
            f"{r['Parcelas_Adq']}/{r['Linhas_FBL3N']}/{r['Linhas_FBL5N']}",
            _fmt_brl(r["Valor_Adquirente"]), _fmt_brl(r["Total_SAP"]), r["Status"],
        ]
        for r in (resultado["conciliados"] + resultado["divergencias"])
    ]
    body_parts.append(tbl_xml(t2_h, t2_r))

    doc_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        f'<w:body>{"".join(body_parts)}</w:body></w:document>'
    )
    ct_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
        "</Types>"
    )
    rels_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
        "</Relationships>"
    )
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", ct_xml)
        zf.writestr("_rels/.rels", rels_xml)
        zf.writestr("word/document.xml", doc_xml)
    return buf.getvalue()


# ==============================================================================
# GERADOR DE RELATÓRIO EXECUTIVO PDF (REPORTLAB / FALLBACK NATIVO PDF 1.4)
# ==============================================================================
def _gerar_pdf_validacao(
    resultado: dict,
    usuario: str,
    arquivos_info: dict,
    apenas_divergencias: bool = False,
) -> bytes:
    agora_str = datetime.datetime.now().strftime("%d/%m/%Y %H:%M:%S")
    status_geral = (
        "100% CONCILIADO (ADQUIRENTES x [FBL3N + FBL5N])"
        if resultado["tudo_100_porcento"]
        else f"CONFERENCIA PARCIAL ({len(resultado['divergencias'])} DIVERGENCIA(S))"
    )
    tot = resultado["totais"]

    try:
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import A4, landscape
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        from reportlab.lib.units import mm
        from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer

        buf = io.BytesIO()
        doc = SimpleDocTemplate(
            buf,
            pagesize=landscape(A4),
            leftMargin=12 * mm,
            rightMargin=12 * mm,
            topMargin=12 * mm,
            bottomMargin=12 * mm,
        )
        styles = getSampleStyleSheet()
        st_title = ParagraphStyle(
            "SINTitle",
            parent=styles["Heading1"],
            fontName="Helvetica-Bold",
            fontSize=14,
            textColor=colors.white,
            spaceAfter=2,
        )
        st_sub = ParagraphStyle(
            "SINSub",
            parent=styles["Normal"],
            fontName="Helvetica",
            fontSize=8.5,
            textColor=colors.HexColor("#E2E8F0"),
            spaceAfter=0,
        )
        st_sec = ParagraphStyle(
            "SINSec",
            parent=styles["Heading2"],
            fontName="Helvetica-Bold",
            fontSize=10.5,
            textColor=colors.HexColor("#0F294A"),
            spaceBefore=8,
            spaceAfter=4,
        )
        st_meta = ParagraphStyle(
            "SINMeta",
            parent=styles["Normal"],
            fontName="Helvetica",
            fontSize=8.5,
            textColor=colors.HexColor("#334155"),
            spaceBefore=4,
            spaceAfter=6,
        )

        story = []
        banner_data = [[
            Paragraph("S.I.N. IMPLANT SYSTEM — Validação SAP x ADQ (Adquirentes × [FBL3N ⊕ FBL5N])", st_title),
            Paragraph("<b>S.I.N.</b><br/><font size='8' color='#ED8C00'>Contas a Receber</font>", st_title),
        ], [
            Paragraph("Conferência Complementar FBL3N × FBL5N por Bandeira (AMEX, VISA, MASTER, ELO), Adquirente, Parcelas e Montante SAP", st_sub),
            "",
        ]]
        banner_tbl = Table(banner_data, colWidths=[225 * mm, 48 * mm])
        banner_tbl.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#0F294A")),
            ("SPAN", (1, 0), (1, 1)),
            ("ALIGN", (1, 0), (1, 1), "RIGHT"),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("LEFTPADDING", (0, 0), (-1, -1), 10),
            ("RIGHTPADDING", (0, 0), (-1, -1), 10),
            ("TOPPADDING", (0, 0), (-1, -1), 7),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
            ("LINEBELOW", (0, 1), (-1, 1), 2.5, colors.HexColor("#00629D")),
        ]))
        story.append(banner_tbl)

        cor_status = "#15803D" if resultado["tudo_100_porcento"] else "#C20019"
        story.append(Paragraph(
            f"<b>Status:</b> <font color='{cor_status}'><b>{status_geral}</b></font> &nbsp;|&nbsp; "
            f"<b>Emitido em:</b> {agora_str} &nbsp;|&nbsp; <b>Usuário:</b> {usuario}",
            st_meta,
        ))

        kpi_data = [
            ["Autorizações (Adq / 3N+5N)", "Parcelas (Adq / 3N+5N)", "Total Bruto Adquirentes", "FBL3N / FBL5N", "Total SAP (3N + 5N)"],
            [
                f"{tot['auth_adq']} / {tot['auth_sap']}",
                f"{tot['parc_adq']} / {tot['parc_sap']}",
                _fmt_brl(tot["val_adq"]),
                f"{_fmt_brl(tot['val_3n'])} / {_fmt_brl(tot['val_5n'])}",
                _fmt_brl(tot["val_sap"]),
            ],
        ]
        kpi_tbl = Table(kpi_data, colWidths=[54.6 * mm] * 5)
        kpi_tbl.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#F0F5FA")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#475569")),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, 0), 7.8),
            ("FONTNAME", (0, 1), (-1, 1), "Helvetica-Bold"),
            ("FONTSIZE", (0, 1), (-1, 1), 9.2),
            ("TEXTCOLOR", (0, 1), (-1, 1), colors.HexColor("#00629D")),
            ("ALIGN", (0, 0), (-1, -1), "CENTER"),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ]))
        story.append(kpi_tbl)

        def make_pdf_table(data_rows, col_widths, right_cols):
            tbl = Table(data_rows, colWidths=col_widths, repeatRows=1)
            ts = [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#00629D")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, 0), 7.2),
                ("FONTNAME", (0, 1), (-1, -1), "Helvetica"),
                ("FONTSIZE", (0, 1), (-1, -1), 7.1),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ("LEFTPADDING", (0, 0), (-1, -1), 3.5),
                ("RIGHTPADDING", (0, 0), (-1, -1), 3.5),
            ]
            for rc in right_cols:
                ts.append(("ALIGN", (rc, 0), (rc, -1), "RIGHT"))
            for r_idx in range(1, len(data_rows)):
                if str(data_rows[r_idx][0]).upper() == "TOTAL GERAL":
                    ts.append(("BACKGROUND", (0, r_idx), (-1, r_idx), colors.HexColor("#E2ECF7")))
                    ts.append(("FONTNAME", (0, r_idx), (-1, r_idx), "Helvetica-Bold"))
                elif r_idx % 2 == 0:
                    ts.append(("BACKGROUND", (0, r_idx), (-1, r_idx), colors.HexColor("#F8FAFC")))
            tbl.setStyle(TableStyle(ts))
            return tbl

        # Tabela 1
        story.append(Paragraph("1. Fechamento Consolidado por Bandeira (Adquirentes × [FBL3N ⊕ FBL5N])", st_sec))
        t1 = [[
            "Bandeira", "Conta 3N", "Cli. 5N", "Auth (A/SAP)",
            "Parc. Adq", "Lin. 3N", "Lin. 5N", "Valor Adq.", "Mont. 3N", "Mont. 5N", "Total SAP", "Status",
        ]]
        for r in resultado["resumo_bandeiras"]:
            t1.append([
                r["Bandeira"], r["Conta_FBL3N"], r["Cliente_FBL5N"],
                f"{r['Auth_Adq']}/{r['Auth_SAP_Total']}",
                str(r["Parcelas_Adq"]), str(r["Parcelas_FBL3N"]), str(r["Parcelas_FBL5N"]),
                _fmt_brl(r["Valor_Adquirentes"]), _fmt_brl(r["Montante_FBL3N"]), _fmt_brl(r["Montante_FBL5N"]),
                _fmt_brl(r["Total_SAP"]), r["Status"],
            ])
        story.append(make_pdf_table(
            t1,
            [22 * mm, 16 * mm, 16 * mm, 21 * mm, 16 * mm, 15 * mm, 15 * mm, 28 * mm, 28 * mm, 28 * mm, 28 * mm, 40 * mm],
            right_cols=[7, 8, 9, 10],
        ))

        # Tabela 2
        if resultado["resumo_adq_bandeira"]:
            story.append(Paragraph("2. Detalhamento por Adquirente × Bandeira", st_sec))
            t2 = [[
                "Adquirente", "Bandeira", "Conta 3N", "Cli. 5N",
                "Parc. Adq", "Lin. 3N", "Lin. 5N", "Valor Adq.", "Mont. 3N", "Mont. 5N", "Total SAP", "Status",
            ]]
            for r in resultado["resumo_adq_bandeira"]:
                t2.append([
                    r["Adquirente"], r["Bandeira"], r["Conta_FBL3N"], r["Cliente_FBL5N"],
                    str(r["Parcelas_Adq"]), str(r["Parcelas_FBL3N"]), str(r["Parcelas_FBL5N"]),
                    _fmt_brl(r["Valor_Adquirente"]), _fmt_brl(r["Montante_FBL3N"]), _fmt_brl(r["Montante_FBL5N"]),
                    _fmt_brl(r["Total_SAP"]), r["Status"],
                ])
            story.append(make_pdf_table(
                t2,
                [24 * mm, 20 * mm, 17 * mm, 17 * mm, 17 * mm, 16 * mm, 16 * mm, 29 * mm, 29 * mm, 29 * mm, 29 * mm, 30 * mm],
                right_cols=[7, 8, 9, 10],
            ))

        # Tabela dedicada de Divergências para correção (quando houver)
        if resultado["divergencias"]:
            st_cell_div = ParagraphStyle(
                "SINCellDiv",
                parent=styles["Normal"],
                fontName="Helvetica",
                fontSize=6.8,
                leading=8.2,
                textColor=colors.HexColor("#7F1D1D"),
            )
            story.append(Paragraph(
                f"Divergências para correção Identificadas ({len(resultado['divergencias'])}) — Detalhamento e Motivo",
                st_sec,
            ))
            td = [[
                "Bandeira", "Base SAP", "Adquirente", "Cód. Auth",
                "Parc (A/3/5)", "Valor Adq.", "Total SAP", "Dif.", "Motivo da Divergência",
            ]]
            for r in resultado["divergencias"]:
                td.append([
                    r["Bandeira"],
                    r["Base_SAP"],
                    r["Adquirente"],
                    r["Cod_Autorizacao"],
                    f"{r['Parcelas_Adq']}/{r['Linhas_FBL3N']}/{r['Linhas_FBL5N']}",
                    _fmt_brl(r["Valor_Adquirente"]),
                    _fmt_brl(r["Total_SAP"]),
                    _fmt_brl(r["Dif_SAP_Adq"]),
                    Paragraph(xml_escape(str(r["Motivo_Divergencia"])), st_cell_div),
                ])
            tbl_div = Table(
                td,
                colWidths=[18 * mm, 23 * mm, 21 * mm, 23 * mm, 20 * mm, 26 * mm, 26 * mm, 21 * mm, 95 * mm],
                repeatRows=1,
            )
            ts_div = [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#C20019")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, 0), 7.2),
                ("FONTNAME", (0, 1), (-1, -1), "Helvetica"),
                ("FONTSIZE", (0, 1), (-1, -1), 7.0),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#FCA5A5")),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ("LEFTPADDING", (0, 0), (-1, -1), 3.5),
                ("RIGHTPADDING", (0, 0), (-1, -1), 3.5),
                ("ALIGN", (5, 0), (7, -1), "RIGHT"),
            ]
            for r_idx in range(1, len(td)):
                bg_d = "#FEF2F2" if r_idx % 2 == 1 else "#FFF5F5"
                ts_div.append(("BACKGROUND", (0, r_idx), (-1, r_idx), colors.HexColor(bg_d)))
            tbl_div.setStyle(TableStyle(ts_div))
            story.append(tbl_div)

        # Tabela 3 (omitida apenas quando exportando PDF exclusivo de divergências)
        if not apenas_divergencias:
            story.append(Paragraph("3. Conferência Analítica por Código de Autorização", st_sec))
            t3 = [[
                "Bandeira", "Base SAP", "Adquirente", "Texto 3N", "Cód. Auth", "Dt. Venda", "Dt. SAP",
                "Parc (A/3/5)", "Valor Adq.", "Total SAP", "Status",
            ]]
            for r in (resultado["conciliados"] + resultado["divergencias"]):
                dt_sap = r["Data_Doc_FBL3N"] if r["Data_Doc_FBL3N"] != "-" else r["Data_Doc_FBL5N"]
                t3.append([
                    r["Bandeira"], r["Base_SAP"], r["Adquirente"], r["Texto_FBL3N"], r["Cod_Autorizacao"],
                    r["Data_Venda_Adq"], dt_sap,
                    f"{r['Parcelas_Adq']}/{r['Linhas_FBL3N']}/{r['Linhas_FBL5N']}",
                    _fmt_brl(r["Valor_Adquirente"]), _fmt_brl(r["Total_SAP"]),
                    "100% OK" if r["Status"].startswith("100%") else "DIVERGENTE",
                ])
            story.append(make_pdf_table(
                t3,
                [18 * mm, 22 * mm, 21 * mm, 21 * mm, 24 * mm, 21 * mm, 21 * mm, 21 * mm, 30 * mm, 30 * mm, 44 * mm],
                right_cols=[8, 9],
            ))

        story.append(Spacer(1, 6 * mm))
        arq_desc = " | ".join(f"{k}: {v}" for k, v in arquivos_info.items() if v)
        story.append(Paragraph(
            f"<font size='7.5' color='#64748B'>Arquivos validados: {arq_desc} • S.I.N. Implant System — Contas a Receber</font>",
            st_meta,
        ))

        doc.build(story)
        return buf.getvalue()

    except ImportError:
        return _gerar_pdf_fallback_nativo(resultado, usuario, agora_str, status_geral)


def _gerar_pdf_fallback_nativo(
    resultado: dict,
    usuario: str,
    agora_str: str,
    status_geral: str,
) -> bytes:
    """Gera PDF 1.4 multipágina válido usando apenas stdlib Python (zlib) sem dependências externas."""
    def esc_pdf(txt: str) -> str:
        s = str(txt).encode("latin1", errors="replace").decode("latin1")
        return s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")

    linhas = [
        ("B", "S.I.N. IMPLANT SYSTEM — VALIDACAO DE BAIXA (ADQUIRENTES x [FBL3N + FBL5N])"),
        ("N", f"Status: {status_geral}  |  Emitido em: {agora_str}  |  Usuario: {usuario}"),
        ("N", "-" * 118),
        ("B", "1. FECHAMENTO CONSOLIDADO POR BANDEIRA"),
        ("B", f"{'Bandeira':<12} {'Conta3N':<8} {'Cli5N':<7} {'Parc(A/3/5)':<12} {'Valor Adq.':>15} {'Mont. 3N':>15} {'Mont. 5N':>15} {'Total SAP':>15}  {'Status'}"),
    ]
    for r in resultado["resumo_bandeiras"]:
        linhas.append((
            "B" if r["Bandeira"] == "TOTAL GERAL" else "N",
            f"{r['Bandeira']:<12} {r['Conta_FBL3N']:<8} {r['Cliente_FBL5N']:<7} "
            f"{str(r['Parcelas_Adq'])+'/'+str(r['Parcelas_FBL3N'])+'/'+str(r['Parcelas_FBL5N']):<12} "
            f"{_fmt_brl(r['Valor_Adquirentes']):>15} {_fmt_brl(r['Montante_FBL3N']):>15} {_fmt_brl(r['Montante_FBL5N']):>15} {_fmt_brl(r['Total_SAP']):>15}  {r['Status']}",
        ))

    if resultado["divergencias"]:
        linhas.append(("N", ""))
        linhas.append(("B", f"DIVERGENCIAS IDENTIFICADAS ({len(resultado['divergencias'])})"))
        for r in resultado["divergencias"]:
            linhas.append((
                "B",
                f"[{r['Bandeira']}] Auth: {r['Cod_Autorizacao']} | Base: {r['Base_SAP']} | Adq: {r['Adquirente']} | "
                f"Parc: {r['Parcelas_Adq']}/{r['Linhas_FBL3N']}/{r['Linhas_FBL5N']} | Adq: {_fmt_brl(r['Valor_Adquirente'])} | SAP: {_fmt_brl(r['Total_SAP'])}",
            ))
            linhas.append(("N", f"   Motivo: {r['Motivo_Divergencia'][:112]}"))

    linhas.append(("N", ""))
    linhas.append(("B", "2. CONFERENCIA ANALITICA POR CODIGO DE AUTORIZACAO"))
    linhas.append(("B", f"{'Band.':<7} {'BaseSAP':<9} {'Adq.':<9} {'Cod.Auth':<12} {'Dt.Venda':<11} {'Parc':<8} {'Valor Adq.':>15} {'Total SAP':>15}  {'Status'}"))
    for r in (resultado["conciliados"] + resultado["divergencias"]):
        linhas.append((
            "N",
            f"{r['Bandeira']:<7} {r['Base_SAP'][:8]:<9} {r['Adquirente']:<9} {r['Cod_Autorizacao'][:11]:<12} "
            f"{r['Data_Venda_Adq']:<11} {str(r['Parcelas_Adq'])+'/'+str(r['Linhas_FBL3N'])+'/'+str(r['Linhas_FBL5N']):<8} "
            f"{_fmt_brl(r['Valor_Adquirente']):>15} {_fmt_brl(r['Total_SAP']):>15}  "
            f"{'100% OK' if r['Status'].startswith('100%') else 'DIVERG.'}",
        ))

    per_page = 40
    pages_chunks = [linhas[i:i + per_page] for i in range(0, len(linhas), per_page)] or [[]]

    objects = []
    objects.append(b"<< /Type /Catalog /Pages 2 0 R >>")
    objects.append(b"")
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Courier /Encoding /WinAnsiEncoding >>")
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Courier-Bold /Encoding /WinAnsiEncoding >>")

    page_ids = []
    for p_idx, chunk in enumerate(pages_chunks):
        stream_cmds = [
            "0.059 0.161 0.290 rg 28 545 786 32 re f",
            "BT /F2 11 Tf 1 1 1 rg 38 557 Td (S.I.N. IMPLANT SYSTEM - CONTAS A RECEBER | VALIDACAO FBL3N x FBL5N) Tj ET",
        ]
        y = 524
        for style_f, txt in chunk:
            font_ref = "/F2" if style_f == "B" else "/F1"
            color_cmd = "0.059 0.161 0.290 rg" if style_f == "B" else "0.118 0.161 0.231 rg"
            stream_cmds.append(f"BT {font_ref} 8 Tf {color_cmd} 30 {y} Td ({esc_pdf(txt)}) Tj ET")
            y -= 12
        stream_cmds.append(
            f"BT /F1 7.5 Tf 0.4 0.45 0.5 rg 30 22 Td (Pagina {p_idx + 1} de {len(pages_chunks)} - S.I.N. Implant System) Tj ET"
        )
        raw_stream = "\n".join(stream_cmds).encode("latin1", errors="replace")
        comp = zlib.compress(raw_stream)

        content_id = len(objects) + 1
        objects.append(f"<< /Length {len(comp)} /Filter /FlateDecode >>\nstream\n".encode("ascii") + comp + b"\nendstream")
        page_id = len(objects) + 1
        page_ids.append(page_id)
        objects.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 842 595] "
            f"/Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> /Contents {content_id} 0 R >>".encode("ascii")
        )

    kids_str = " ".join(f"{pid} 0 R" for pid in page_ids)
    objects[1] = f"<< /Type /Pages /Kids [{kids_str}] /Count {len(page_ids)} >>".encode("ascii")

    out = io.BytesIO()
    out.write(b"%PDF-1.4\n")
    offsets = [0]
    for idx_obj, obj_bytes in enumerate(objects, start=1):
        offsets.append(out.tell())
        out.write(f"{idx_obj} 0 obj\n".encode("ascii"))
        out.write(obj_bytes)
        out.write(b"\nendobj\n")

    xref_pos = out.tell()
    out.write(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    out.write(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        out.write(f"{off:010d} 00000 n \n".encode("ascii"))
    out.write(
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF".encode("ascii")
    )
    return out.getvalue()


# ==============================================================================
# INTERFACE PRINCIPAL DA PÁGINA (LAYOUT UNIFICADO S.I.N. PORTAL)
# ==============================================================================
def render_pagina_validacao_sap_adq():
    exigir_etapa("validacao_sap_adq")
    _render_sin_header(
        titulo="Validação SAP x ADQ",
        subtitulo=(
            "Cruzamento prioritário pelo <strong>código de autorização</strong> entre "
            "<strong>FBL3N, FBL5N e GetNet, Stone e Pagar.me</strong>, seguido da conferência de bandeira, data, "
            "valor total, parcelas/linhas e texto da adquirente."
        ),
    )
    renderizar_aviso_recuperacao()
    renderizar_botao_instrucoes("validacao_sap_adq")
    renderizar_resumo_operacional(
        "Envie FBL3N, FBL5N e os extratos das adquirentes do mesmo período. Execute a validação, confira o resumo por bandeira e trate as autorizações divergentes antes de exportar o relatório."
    )

    # A data da página é local: navegar pelo histórico não muda a semana ativa do portal.
    from historico_relatorio_semanal import periodo_semanal_mes, hoje_sao_paulo
    if not st.session_state.get("vsxadq_periodo_inicializado"):
        data_inicial = hoje_sao_paulo()
        try:
            from historico_central import consultar_periodo_ativo_global
            periodo_ativo = consultar_periodo_ativo_global() or {}
            valor_ref = periodo_ativo.get("data_ref") or periodo_ativo.get("periodo_inicio")
            if valor_ref:
                data_inicial = datetime.date.fromisoformat(str(valor_ref)[:10])
        except Exception:
            pass
        st.session_state["vsxadq_data_ref"] = data_inicial
        st.session_state["vsxadq_periodo_inicializado"] = True
    data_ref_sap_adq = st.date_input(
        "Data de referência da semana / mês",
        value=st.session_state.get("vsxadq_data_ref", hoje_sao_paulo()),
        format="DD/MM/YYYY", key="vsxadq_data_ref",
        help="Selecione qualquer dia da semana para registrar a validação no período correto. A seleção não altera a semana operacional global.",
    )
    periodo_inicio, periodo_fim, semana_ref = periodo_semanal_mes(data_ref_sap_adq)
    periodo_key = f"{periodo_inicio.isoformat()}_{periodo_fim.isoformat()}"
    periodo_label = f"Semana {semana_ref} — {periodo_inicio:%d/%m/%Y} a {periodo_fim:%d/%m/%Y}"
    st.caption(f"Período desta validação: **{periodo_label}**. Para o fechamento mensal, será considerado o mês de {data_ref_sap_adq:%m/%Y}.")

    # A validação SAP x ADQ é a última etapa operacional. Ela só pode ser executada
    # após o fechamento no Check SAP e a confirmação da Recalendarização.
    from fechamento_central import consultar_eventos_semana as _consultar_eventos_semana_adq
    eventos_semana_adq = _consultar_eventos_semana_adq(periodo_inicio, periodo_fim)
    evento_fechamento_adq = next((
        ev for ev in reversed(eventos_semana_adq)
        if ev.get("etapa") == "validacao_sap" and ev.get("evento") == "fechamento_semanal_check"
    ), None)
    evento_recal_adq = next((
        ev for ev in reversed(eventos_semana_adq)
        if ev.get("etapa") == "recalendarizacao" and ev.get("evento") == "recalendarizacao_confirmada"
    ), None)
    evento_resultado_adq = next((
        ev for ev in reversed(eventos_semana_adq)
        if ev.get("etapa") == "validacao_sap_adq" and ev.get("evento") == "resultado_validacao_sap_adq"
    ), None)
    fechamento_ok_adq = bool(evento_fechamento_adq and evento_fechamento_adq.get("status") == "fechamento_concluido")
    recal_ok_adq = bool(evento_recal_adq and evento_recal_adq.get("status") == "confirmada_pelo_operador")
    evento_excecao_semana_adq = next((
        ev for ev in reversed(eventos_semana_adq)
        if ev.get("evento") == "excecao_historica_semana_reconhecida" and ev.get("status") == "reconhecida"
    ), None)
    if evento_excecao_semana_adq and periodo_inicio == datetime.date(2026, 12, 1):
        dados_exc_adq = evento_excecao_semana_adq.get("dados") if isinstance(evento_excecao_semana_adq.get("dados"), dict) else {}
        st.success("Semana 1 recuperada como exceção histórica. Esta página está em modo somente consulta; o motor SAP x ADQ não será reexecutado sobre os dados históricos.")
        st.caption(f"Importação registrada por {dados_exc_adq.get('importado_por') or evento_excecao_semana_adq.get('usuario', '')} em {dados_exc_adq.get('importado_em') or evento_excecao_semana_adq.get('criado_em', '')}.")
        for alerta in dados_exc_adq.get("alertas_auditoria") or []:
            if isinstance(alerta, dict):
                st.warning(str(alerta.get("mensagem") or alerta.get("codigo") or alerta))
        st.info("Consulte o dossiê e as ressalvas anexadas antes de assinar a aprovação semanal.")
        st.stop()

    somente_consulta_sap_adq = bool(
        fechamento_ok_adq and recal_ok_adq and evento_resultado_adq
        and evento_resultado_adq.get("status") == "conciliado_100"
    )
    if not fechamento_ok_adq:
        st.warning("A Validação SAP x ADQ desta semana será liberada após o Fechamento Semanal no Check das Baixas SAP.")
        st.page_link("pages/3_Validacao_Baixa_FBL3N_FBL5N.py", label="Ir ao Check das Baixas SAP", icon=":material/checklist:")
        st.stop()
    if not recal_ok_adq:
        st.warning(
            f"O Fechamento Semanal da {periodo_label} está concluído. "
            "Antes da Validação SAP x ADQ, confirme a Recalendarização em 100%."
        )
        if st.button(
            f"Ir à Recalendarização — Semana {semana_ref}",
            key=f"vsxadq_ir_recalendarizacao_{periodo_key}",
            use_container_width=True,
        ):
            # Transfere explicitamente o período selecionado pela página SAP x ADQ.
            # Evita que a Recalendarização recupere uma semana global antiga.
            st.session_state["sin_retomada_por_periodo"] = {
                "periodo_inicio": periodo_inicio.isoformat(),
                "periodo_fim": periodo_fim.isoformat(),
                "etapa": "recalendarizacao",
            }
            st.session_state["check_baixas_data_ref"] = periodo_inicio
            st.session_state["vsxadq_data_ref"] = data_ref_sap_adq
            st.session_state["vsxadq_periodo_inicializado"] = True
            st.switch_page("validacao_recalendarizacao_page.py")
        st.stop()
    if somente_consulta_sap_adq:
        st.success("✅ Esta semana já está conciliada em 100% no SAP x ADQ. A etapa está em modo somente consulta histórica.")

    with st.expander("📋 Regras de Parametrização Contábil e Filtro de Status", expanded=False):
        df_regras = pd.DataFrame([
            {
                "Bandeira": "AMEX",
                "Conta FBL3N (Razão)": "112023",
                "Coluna Texto FBL3N": "Getnet / Stone / Pagarme",
                "Cliente FBL5N": "123323",
                "Regra FBL3N × FBL5N": "A mesma autorização não pode constar nas duas bases SAP",
            },
            {
                "Bandeira": "VISA",
                "Conta FBL3N (Razão)": "112025",
                "Coluna Texto FBL3N": "Getnet / Stone / Pagarme",
                "Cliente FBL5N": "123324",
                "Regra FBL3N × FBL5N": "A mesma autorização não pode constar nas duas bases SAP",
            },
            {
                "Bandeira": "MASTER",
                "Conta FBL3N (Razão)": "112026",
                "Coluna Texto FBL3N": "Getnet / Stone / Pagarme",
                "Cliente FBL5N": "123321",
                "Regra FBL3N × FBL5N": "A mesma autorização não pode constar nas duas bases SAP",
            },
            {
                "Bandeira": "ELO",
                "Conta FBL3N (Razão)": "112028",
                "Coluna Texto FBL3N": "Getnet / Stone / Pagarme",
                "Cliente FBL5N": "123326",
                "Regra FBL3N × FBL5N": "A mesma autorização não pode constar nas duas bases SAP",
            },
        ])
        st.dataframe(df_regras, use_container_width=True, hide_index=True)
        st.caption(
            "**Regras Aplicadas:** (1) **Status:** Considera apenas **Aprovado/Aprovada**, **Confirmada/Confirmado**, "
            "**Transação executada com sucesso** e **Cancelada/Cancelado**. "
            "(2) **Pagar.me Débito:** Transações com `payment_method` de débito e `installments` nulo/vazio ou `0` são consideradas automaticamente como **1 parcela**. "
            "(3) **Cód. Autorização:** Tratado como **Geral/Numérico** (eliminando divergências de tipagem e zeros à esquerda). "
            "(4) **Chave principal:** o cruzamento começa pelo código/número de autorização, sem exigir bandeira como parte da chave. "
            "(5) **Validações secundárias:** bandeira, data, soma dos valores, quantidade de parcelas/linhas e texto da adquirente. "
            "(6) **Duplicidade SAP:** se a mesma autorização estiver na FBL3N e na FBL5N, será sinalizada como duplicidade; as demais validações também serão apresentadas."
        )

    sap_col, adq_col = st.columns(2, gap="large")
    with sap_col:
        st.markdown('<div class="sin-col-heading">1. Arquivos SAP — lado esquerdo</div>', unsafe_allow_html=True)
        st.caption("Envie as duas extrações do SAP. As contas/clientes determinam a bandeira automaticamente.")
        f_fbl3n = registrar_upload("validacao_sap_adq", "vsxadq_fbl3n_file", st.file_uploader(
            "SAP FBL3N — contas 112026 MASTER | 112025 VISA | 112028 ELO | 112023 AMEX",
            type=["xlsx", "csv"],
            key="vsxadq_fbl3n_file", disabled=somente_consulta_sap_adq,
        ))
        f_fbl5n = registrar_upload("validacao_sap_adq", "vsxadq_fbl5n_file", st.file_uploader(
            "SAP FBL5N — clientes 123321 MASTER | 123324 VISA | 123326 ELO | 123323 AMEX",
            type=["xlsx", "csv"],
            key="vsxadq_fbl5n_file", disabled=somente_consulta_sap_adq,
        ))

    with adq_col:
        st.markdown('<div class="sin-col-heading">2. Arquivos das adquirentes — lado direito</div>', unsafe_allow_html=True)
        st.caption("Envie os relatórios correspondentes ao mesmo período das extrações SAP.")
        f_getnet = registrar_upload("validacao_sap_adq", "vsxadq_getnet_file", st.file_uploader(
            "Adquirente GetNet — relatório CARTÕES (.csv ou .xlsx)",
            type=["csv", "xlsx"],
            key="vsxadq_getnet_file", disabled=somente_consulta_sap_adq,
        ))
        f_stone = registrar_upload("validacao_sap_adq", "vsxadq_stone_file", st.file_uploader(
            "Adquirente Stone — relatório Report (.csv ou .xlsx)",
            type=["csv", "xlsx"],
            key="vsxadq_stone_file", disabled=somente_consulta_sap_adq,
        ))
        f_pagarme = registrar_upload("validacao_sap_adq", "vsxadq_pagarme_files", st.file_uploader(
            "Adquirente Pagar.me — arquivos das filiais (.csv ou .xlsx)",
            type=["csv", "xlsx"],
            accept_multiple_files=True,
            key="vsxadq_pagarme_files", disabled=somente_consulta_sap_adq,
        ), aceitar_multiplos=True)

    st.info(
        "A chave principal é o código/número de autorização. Após localizar a mesma autorização, o sistema confere bandeira, "
        "data da venda/documento, soma dos valores, quantidade de parcelas/linhas e texto da adquirente (GETNET, STONE ou PAGARME). "
        "Se a mesma autorização aparecer nas duas bases SAP, o sistema compara bandeira, data, valor e linhas; "
        "quando todos coincidirem, classifica como duplicidade confirmada. Se houver diferença, sinaliza possível duplicidade com os campos divergentes. "
        "Todos os uploads aceitam CSV ou XLSX."
    )

    if (not somente_consulta_sap_adq) and (
        st.button("Executar validação SAP x ADQ", type="primary", key="vsxadq_btn_validar", use_container_width=True)
        or botao_retomar_etapa("validacao_sap_adq")
        or consumir_reprocessamento("validacao_sap_adq")
    ):
        from recuperacao_execucao import salvar_contexto_execucao
        salvar_contexto_execucao({
            "vsxadq_data_ref": data_ref_sap_adq.isoformat(),
            "vsxadq_periodo_inicio": periodo_inicio.isoformat(),
            "vsxadq_periodo_fim": periodo_fim.isoformat(),
            "vsxadq_semana_ref": int(semana_ref),
        })
        iniciar_etapa("validacao_sap_adq", "Validação das bases SAP contra adquirentes iniciada.")
        if not f_fbl3n or not f_fbl5n:
            st.error("Envie os dois relatórios do SAP: **FBL3N** e **FBL5N**.")
            return
        if not (f_getnet or f_stone or f_pagarme):
            st.error("Envie ao menos um extrato de adquirente (**GetNet**, **Stone** ou **Pagar.me Filiais**).")
            return

        with st.spinner("Processando FBL3N, FBL5N e Adquirentes e validando 100% das chaves..."):
            df_fbl3n_raw = _ler_planilha_sap(
                f_fbl3n.getvalue(),
                f_fbl3n.name,
                keywords=["CONTA", "TEXTO", "MONTANTE", "REFERENCIA", "DATA"],
            )
            df_fbl5n_raw = _ler_planilha_sap(
                f_fbl5n.getvalue(),
                f_fbl5n.name,
                keywords=["CLIENTE", "CONTA", "MONTANTE", "AUTORIZACAO", "DATA"],
            )

            df_getnet_raw = _ler_arquivo_csv_ou_xlsx(
                f_getnet,
                sheet_name="CARTÕES",
                sheet_idx=1,
                header_row=8,
                keywords=["AUTORIZACAO", "COMPROVANTE DE VENDAS", "VALOR BRUTO", "DATA", "BANDEIRA"],
            ) if f_getnet else pd.DataFrame()
            df_stone_raw = _ler_arquivo_csv_ou_xlsx(
                f_stone,
                sheet_name="Report",
                sheet_idx=1,
                header_row=1,
                keywords=["AUTORIZACAO", "VALOR", "DATA", "PARCELA", "STATUS"],
            ) if f_stone else pd.DataFrame()

            itens_adq, stats_status = _extrair_adquirentes(
                df_getnet=df_getnet_raw,
                df_stone=df_stone_raw,
                pagarme_files=f_pagarme or [],
            )
            itens_3n = _extrair_fbl3n(df_fbl3n_raw)
            itens_5n = _extrair_fbl5n(df_fbl5n_raw)

            correcoes_sap_adq = obter_correcoes("validacao_sap_adq")
            campos_sap_adq = {
                "Autorização Adquirente": (itens_adq, "auth", "auth"),
                "Bandeira Adquirente": (itens_adq, "bandeira", "brand"),
                "Data da venda Adquirente": (itens_adq, "data_venda", "date"),
                "Valor da Adquirente": (itens_adq, "valor_bruto", "value"),
                "Parcelas Adquirente": (itens_adq, "parcelas", "int"),
                "Autorização FBL3N": (itens_3n, "auth", "auth"),
                "Bandeira FBL3N": (itens_3n, "bandeira", "brand"),
                "Data Documento FBL3N": (itens_3n, "data_doc", "date"),
                "Valor FBL3N": (itens_3n, "valor", "value"),
                "Texto Adquirente FBL3N": (itens_3n, "adquirente_texto", "text"),
                "Autorização FBL5N": (itens_5n, "auth", "auth"),
                "Bandeira FBL5N": (itens_5n, "bandeira", "brand"),
                "Data Documento FBL5N": (itens_5n, "data_doc", "date"),
                "Valor FBL5N": (itens_5n, "valor", "value"),
            }
            # Congela a identidade de origem antes de corrigir autorização/bandeira,
            # para que várias correções da mesma linha sejam aplicadas em conjunto.
            for lista_origem in (itens_adq, itens_3n, itens_5n):
                for item_origem in lista_origem:
                    auth_base = _clean_auth(item_origem.get("auth", "", disabled=somente_consulta_sap_adq))
                    item_origem["__id_correcao"] = f"SAP|{item_origem.get('bandeira', '')}|{auth_base}"
                    item_origem["__auth_correcao"] = auth_base

            for nome_campo, (lista_itens, chave_item, tipo_campo) in campos_sap_adq.items():
                for item in lista_itens:
                    auth_origem = _clean_auth(item.get("auth", ""))
                    auth_chave_original = item.get("__auth_correcao") or auth_origem
                    id_origem = item.get("__id_correcao") or f"SAP|{item.get('bandeira', '')}|{auth_chave_original}"
                    ajustes_origem = obter_campos_correcao("validacao_sap_adq", id_origem)
                    # Mantém o fallback pela autorização original para diferenças de bandeira
                    # ou correções de autorização que alterem a chave corrente do registro.
                    if nome_campo not in ajustes_origem and auth_chave_original:
                        for chave_override in correcoes_sap_adq:
                            if str(chave_override).endswith("|" + auth_chave_original):
                                ajustes_fallback = obter_campos_correcao("validacao_sap_adq", str(chave_override))
                                if nome_campo in ajustes_fallback:
                                    ajustes_origem = ajustes_fallback
                                    break
                    valor_corrigido = str(ajustes_origem.get(nome_campo, "")).strip()
                    if not valor_corrigido:
                        continue
                    if tipo_campo == "auth":
                        item[chave_item] = _clean_auth(valor_corrigido)
                    elif tipo_campo == "brand":
                        item[chave_item] = _norm_brand(valor_corrigido)
                    elif tipo_campo == "date":
                        item[chave_item] = _format_date_br(valor_corrigido, "")
                    elif tipo_campo == "value":
                        item[chave_item] = round(abs(_parse_sap_float(valor_corrigido)), 2)
                    elif tipo_campo == "int":
                        item[chave_item] = max(1, _parse_int_safe(valor_corrigido, default=1))
                    else:
                        item[chave_item] = valor_corrigido

            if not itens_adq:
                st.error(
                    "Nenhuma transação válida (Aprovado, Confirmada, Transação executada com sucesso ou Cancelada) "
                    "foi encontrada nos arquivos das adquirentes enviados."
                )
                return
            if not itens_3n and not itens_5n:
                st.error(
                    "Nenhum lançamento encontrado na FBL3N (contas 112023, 112025, 112026, 112028) "
                    "nem na FBL5N (clientes 123323, 123324, 123321, 123326)."
                )
                return

            resultado = _executar_validacao_baixa(
                itens_adq=itens_adq,
                itens_fbl3n=itens_3n,
                itens_fbl5n=itens_5n,
            )
            for div in resultado.get("divergencias", []):
                auth_raw_id = _norm_text(div.get("Cod_Autorizacao", ""))
                auth_id = "" if (not auth_raw_id or "SEM COD" in auth_raw_id) else _clean_auth(div.get("Cod_Autorizacao", ""))
                div["__id"] = f"SAP|{div.get('Bandeira', '')}|{auth_id}"
            resultado["_workflow_run_token"] = gerar_token_execucao(
                f_fbl3n.getvalue(), f_fbl5n.getvalue(),
                f_getnet.getvalue() if f_getnet else b"",
                f_stone.getvalue() if f_stone else b"",
                [fp.getvalue() for fp in (f_pagarme or [])],
                correcoes_sap_adq, periodo_inicio.isoformat(), periodo_fim.isoformat(),
            )
            resultado["_periodo_inicio"] = periodo_inicio.isoformat()
            resultado["_periodo_fim"] = periodo_fim.isoformat()
            st.session_state["vsxadq_resultado_period_key"] = periodo_key
            st.session_state["vsxadq_ultimo_resultado"] = resultado
            registrar_etapa(
                "validacao_sap_adq",
                bool(resultado.get("tudo_100_porcento")) and len(resultado.get("divergencias", [])) == 0,
                detalhe=("FBL3N, FBL5N e adquirentes conciliados sem divergências." if resultado.get("tudo_100_porcento") else f"{len(resultado.get('divergencias', []))} divergência(s) identificada(s)."),
                token=resultado.get("_workflow_run_token"),
                periodo=(periodo_inicio, periodo_fim),
            )
            try:
                from historico_central import registrar_evento_etapa
                registrar_evento_etapa(
                    etapa="validacao_sap_adq", evento="resultado_validacao_sap_adq",
                    status=("conciliado_100" if resultado.get("tudo_100_porcento") and not resultado.get("divergencias") else "com_divergencias"),
                    data_inicio=periodo_inicio, data_fim=periodo_fim,
                    run_token=str(resultado.get("_workflow_run_token") or ""),
                    usuario=str(st.session_state.get("usuario_logado", "")),
                    detalhe=f"Resultado da validação SAP x ADQ registrado para {periodo_label}.",
                    dados={
                        "totais": resultado.get("totais", {}),
                        "divergencias": len(resultado.get("divergencias", [])),
                        "resumo_bandeiras": resultado.get("resumo_bandeiras", []),
                        "resumo_adq_bandeira": resultado.get("resumo_adq_bandeira", []),
                    },
                )
            except Exception as exc_historico:
                st.caption(f"Histórico central SAP x ADQ não atualizado: {exc_historico}")
            st.session_state["vsxadq_stats_status"] = stats_status
            st.session_state["vsxadq_arquivos_info"] = {
                "FBL3N": f_fbl3n.name,
                "FBL5N": f_fbl5n.name,
                "GetNet": f_getnet.name if f_getnet else "",
                "Stone": f_stone.name if f_stone else "",
                "Pagar.me": ", ".join(fp.name for fp in f_pagarme) if f_pagarme else "",
            }
            snapshot_adq = {
                "schema": 1,
                "periodo_inicio": periodo_inicio.isoformat(),
                "periodo_fim": periodo_fim.isoformat(),
                "resultado": resultado,
                "stats_status": stats_status,
                "arquivos_info": st.session_state["vsxadq_arquivos_info"],
            }
            salvar_artefato(
                "validacao_sap_adq",
                f"resultado_validacao_sap_adq_{periodo_inicio.isoformat()}_{periodo_fim.isoformat()}",
                f"Validacao_SAP_x_ADQ_{periodo_inicio:%Y_%m}_Semana_{semana_ref}.json",
                json.dumps(snapshot_adq, ensure_ascii=False, default=str).encode("utf-8"),
                "application/json",
            )

    resultado = st.session_state.get("vsxadq_ultimo_resultado")
    if resultado and st.session_state.get("vsxadq_resultado_period_key") == periodo_key:
        tot = resultado["totais"]
        stats_status = st.session_state.get("vsxadq_stats_status", {})
        arquivos_info = st.session_state.get("vsxadq_arquivos_info", {})
        usuario_atual = st.session_state.get("usuario_logado", "analista.cr")

        if resultado["tudo_100_porcento"]:
            st.markdown(
                '<div class="sin-status-ok">'
                "<h3>✅ VALIDAÇÃO SAP X ADQ 100% CONCILIADA (ADQUIRENTES × [FBL3N ⊕ FBL5N])</h3>"
                "<p>Todas as bandeiras, códigos de autorização, datas de venda/documento, quantidades de parcelas/linhas e montantes bateram em 100% entre Adquirentes e SAP (FBL3N + FBL5N).</p>"
                "</div>",
                unsafe_allow_html=True,
            )
        else:
            st.markdown(
                f'<div class="sin-status-warn">'
                f"<h3>⚠️ ATENÇÃO: {len(resultado['divergencias'])} DIVERGÊNCIA(S) ENCONTRADA(S) NA VALIDAÇÃO</h3>"
                f"<p>Revise os itens divergentes abaixo antes de concluir a baixa. Diferença Total SAP (FBL3N + FBL5N) × Adquirentes: {_fmt_brl(tot['dif_sap_adq'])}.</p>"
                f"</div>",
                unsafe_allow_html=True,
            )

        if stats_status:
            q_conf = stats_status.get("confirmadas", 0)
            q_canc = stats_status.get("canceladas", 0)
            q_ign = stats_status.get("ignoradas_outros_status", 0)
            st.info(
                f"ℹ️ Filtro de Status Adquirentes: **{q_conf}** Aprovadas/Confirmadas/Transação aprovada com sucesso + "
                f"**{q_canc}** Canceladas consideradas na validação"
                + (f" ({q_ign} linha(s) fora desses status foram desconsideradas)." if q_ign > 0 else ".")
            )

        m1, m2, m3, m4, m5 = st.columns(5, gap="small")
        m1.metric(
            "Autorizações (Adq / SAP)",
            f"{tot['auth_adq']} / {tot['auth_sap']}",
            delta=f"3N: {tot['auth_3n']} | 5N: {tot['auth_5n']}",
            delta_color="off",
        )
        m2.metric(
            "Parcelas (Adq / SAP)",
            f"{tot['parc_adq']} / {tot['parc_sap']}",
            delta=f"3N: {tot['parc_3n']} | 5N: {tot['parc_5n']}",
            delta_color="off",
        )
        m3.metric("Total Bruto Adquirentes", _fmt_brl(tot["val_adq"]))
        m4.metric(
            "FBL3N + FBL5N (Separados)",
            f"{_fmt_brl(tot['val_3n'])}",
            delta=f"FBL5N: {_fmt_brl(tot['val_5n'])}",
            delta_color="off",
        )
        m5.metric(
            "Total SAP (3N + 5N)",
            _fmt_brl(tot["val_sap"]),
            delta=_fmt_brl(tot["dif_sap_adq"]) if tot["dif_sap_adq"] else "0,00",
        )

        # Exportação PDF e DOCX sempre disponível (100% conciliado ou com divergências)
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M")
        pdf_bytes = _gerar_pdf_validacao(resultado, usuario_atual, arquivos_info)
        docx_bytes = _gerar_docx_validacao(resultado, usuario_atual, arquivos_info)
        # Persiste os relatórios com chave do período para compor o dossiê mensal.
        periodo_relatorio_inicio = str(resultado.get("_periodo_inicio") or periodo_inicio.isoformat())
        periodo_relatorio_fim = str(resultado.get("_periodo_fim") or periodo_fim.isoformat())
        marcador_relatorios = f"{periodo_relatorio_inicio}_{periodo_relatorio_fim}"
        salvos_relatorios = st.session_state.setdefault("vsxadq_relatorios_salvos_periodos", set())
        if marcador_relatorios not in salvos_relatorios:
            try:
                salvar_artefato(
                    "validacao_sap_adq", f"validacao_sap_adq_pdf_{marcador_relatorios}",
                    f"Validacao_SAP_x_ADQ_{periodo_relatorio_inicio}_a_{periodo_relatorio_fim}.pdf",
                    pdf_bytes, "application/pdf",
                )
                salvar_artefato(
                    "validacao_sap_adq", f"validacao_sap_adq_docx_{marcador_relatorios}",
                    f"Validacao_SAP_x_ADQ_{periodo_relatorio_inicio}_a_{periodo_relatorio_fim}.docx",
                    docx_bytes, "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                )
                salvos_relatorios.add(marcador_relatorios)
            except Exception as exc_salvar_relatorios:
                st.caption(f"Relatórios gerados, mas não foi possível guardar cópia histórica: {exc_salvar_relatorios}")

        st.markdown("### 📤 Exportar Relatório de Validação SAP x ADQ (PDF e DOCX)")
        col_dl1, col_dl2 = st.columns(2)
        with col_dl1:
            st.download_button(
                label=(
                    "📄 Exportar Relatório Completo em PDF (.pdf)"
                    if resultado["tudo_100_porcento"]
                    else f"📄 Exportar Relatório com Divergências para correção ({len(resultado['divergencias'])}) em PDF (.pdf)"
                ),
                data=pdf_bytes,
                file_name=f"Validacao_SAP_X_ADQ_{stamp}.pdf",
                mime="application/pdf",
                type="primary",
                use_container_width=True,
                key="vsxadq_dl_pdf",
            )
        with col_dl2:
            st.download_button(
                label="📝 Exportar Relatório Completo em Word (.docx)",
                data=docx_bytes,
                file_name=f"Validacao_SAP_X_ADQ_{stamp}.docx",
                mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                type="primary",
                use_container_width=True,
                key="vsxadq_dl_docx",
            )

        tab_resumo, tab_ok, tab_div = st.tabs([
            "📊 Resumo por Bandeira & Adquirente",
            f"✅ Conciliados ({len(resultado['conciliados'])})",
            f"⚠️ Divergências para correção ({len(resultado['divergencias'])})",
        ])

        with tab_resumo:
            st.markdown("#### Fechamento total por bandeira — SAP x adquirentes")
            df_res_band = pd.DataFrame(resultado["resumo_bandeiras"])
            st.dataframe(df_res_band, use_container_width=True, hide_index=True)

            st.markdown("#### Painel visual — valores e parcelas por adquirente e bandeira")
            mapa_acq_band = {
                (r["Adquirente"], r["Bandeira"]): r
                for r in resultado.get("resumo_adq_bandeira", [])
            }
            nomes_exibicao = {"GetNet": "GETNET", "Stone": "STONE", "Pagarme": "PAGAR.ME"}
            for acq in ADQUIRENTES_ORDEM:
                st.markdown(f"##### {nomes_exibicao.get(acq, acq)}")
                linhas_acq = [r for r in resultado.get("resumo_adq_bandeira", []) if r["Adquirente"] == acq]
                totais_acq = {
                    "Valor_Adquirente": round(sum(r["Valor_Adquirente"] for r in linhas_acq), 2),
                    "Montante_FBL3N": round(sum(r["Montante_FBL3N"] for r in linhas_acq), 2),
                    "Montante_FBL5N": round(sum(r["Montante_FBL5N"] for r in linhas_acq), 2),
                    "Parcelas_Adq": sum(r["Parcelas_Adq"] for r in linhas_acq),
                    "Parcelas_FBL3N": sum(r["Parcelas_FBL3N"] for r in linhas_acq),
                    "Parcelas_FBL5N": sum(r["Parcelas_FBL5N"] for r in linhas_acq),
                }
                t1, t2, t3 = st.columns(3, gap="small")
                t1.metric("Total adquirente", _fmt_brl(totais_acq["Valor_Adquirente"]), delta=f"{totais_acq['Parcelas_Adq']} parcela(s)", delta_color="off")
                t2.metric("Total SAP FBL3N", _fmt_brl(totais_acq["Montante_FBL3N"]), delta=f"{totais_acq['Parcelas_FBL3N']} linha(s)", delta_color="off")
                t3.metric("Total SAP FBL5N", _fmt_brl(totais_acq["Montante_FBL5N"]), delta=f"{totais_acq['Parcelas_FBL5N']} linha(s)", delta_color="off")
                cards = st.columns(4, gap="small")
                for idx_band, band in enumerate(BANDEIRAS_ORDEM):
                    r = mapa_acq_band.get((acq, band), {})
                    with cards[idx_band].container(border=True):
                        st.markdown(f"**{band}**")
                        st.metric(
                            "Adquirente",
                            _fmt_brl(r.get("Valor_Adquirente", 0.0)),
                            delta=f"{r.get('Parcelas_Adq', 0)} parcela(s)",
                            delta_color="off",
                        )
                        st.metric(
                            "SAP FBL3N",
                            _fmt_brl(r.get("Montante_FBL3N", 0.0)),
                            delta=f"{r.get('Parcelas_FBL3N', 0)} linha(s)",
                            delta_color="off",
                        )
                        st.metric(
                            "SAP FBL5N",
                            _fmt_brl(r.get("Montante_FBL5N", 0.0)),
                            delta=f"{r.get('Parcelas_FBL5N', 0)} linha(s)",
                            delta_color="off",
                        )
                        diferenca = r.get("Dif_SAP_Adq", 0.0)
                        st.caption(f"Diferença SAP x adquirente: **{_fmt_brl(diferenca)}**")
                        status_card = r.get("Status", "SEM DADOS")
                        if status_card == "100% OK":
                            st.success(status_card)
                        elif status_card == "SEM DADOS":
                            st.info(status_card)
                        else:
                            st.warning(status_card)

            if resultado["resumo_adq_bandeira"]:
                st.markdown("#### Tabela analítica — Adquirente × Bandeira")
                df_res_acq = pd.DataFrame(resultado["resumo_adq_bandeira"])
                st.dataframe(df_res_acq, use_container_width=True, hide_index=True)

        with tab_ok:
            if resultado["conciliados"]:
                st.dataframe(pd.DataFrame(resultado["conciliados"]), use_container_width=True, hide_index=True)
            else:
                st.info("Nenhum código de autorização 100% conciliado ainda.")

        with tab_div:
            if resultado["divergencias"]:
                pdf_div_bytes = _gerar_pdf_validacao(
                    resultado,
                    usuario_atual,
                    arquivos_info,
                    apenas_divergencias=True,
                )
                st.download_button(
                    label=f"📄 Exportar Divergências para correção ({len(resultado['divergencias'])}) em PDF (.pdf)",
                    data=pdf_div_bytes,
                    file_name=f"Divergencias_Validacao_SAP_X_ADQ_{stamp}.pdf",
                    mime="application/pdf",
                    type="primary",
                    key="vsxadq_dl_pdf_div",
                )
                df_div_sap_adq = pd.DataFrame(resultado["divergencias"])
                df_div_pendentes = renderizar_painel_tratamento(
                    df_div_sap_adq,
                    chave_pagina="validacao_sap_adq",
                    campos_corrigiveis=lambda row: [
                        "Autorização Adquirente", "Bandeira Adquirente", "Data da venda Adquirente",
                        "Valor da Adquirente", "Parcelas Adquirente", "Autorização FBL3N",
                        "Bandeira FBL3N", "Data Documento FBL3N", "Valor FBL3N",
                        "Texto Adquirente FBL3N", "Autorização FBL5N", "Bandeira FBL5N",
                        "Data Documento FBL5N", "Valor FBL5N",
                    ] if (_clean_auth(row.get("Cod_Autorizacao", "")) and "SEM COD" not in _norm_text(row.get("Cod_Autorizacao", ""))) else [],
                    colunas_resumo=["Bandeira", "Cod_Autorizacao", "Base_SAP", "Motivo_Divergencia"],
                )
                if df_div_pendentes.empty:
                    st.success("Todas as divergências foram justificadas e retiradas das pendências.")
                else:
                    st.dataframe(df_div_pendentes.drop(columns=[c for c in df_div_pendentes.columns if c.startswith("__")], errors="ignore"), use_container_width=True, hide_index=True)
            else:
                st.success("Nenhuma divergência encontrada! FBL3N, FBL5N e Adquirentes estão 100% conciliados.")

        sap_adq_100 = bool(resultado.get("tudo_100_porcento")) and len(resultado.get("divergencias", [])) == 0
        if sap_adq_100:
            st.success("✅ Fluxo de validação concluído: SAP x ADQ conciliado em 100%, sem divergências.")
        else:
            st.warning("A validação SAP x ADQ ainda apresenta divergências. Corrija e execute novamente para concluir o fluxo.")
    else:
        try:
            # A consulta histórica também aceita eventos legados que gravaram as
            # datas de venda em vez dos limites canônicos da semana.
            from fechamento_central import consultar_eventos_semana
            eventos_periodo = consultar_eventos_semana(periodo_inicio, periodo_fim)
            evento_adq = next((
                ev for ev in reversed(eventos_periodo)
                if ev.get("etapa") == "validacao_sap_adq" and ev.get("evento") == "resultado_validacao_sap_adq"
            ), None)
            if evento_adq:
                dados_adq = evento_adq.get("dados") if isinstance(evento_adq.get("dados"), dict) else {}
                st.markdown("### Consulta do histórico SAP x ADQ")
                if evento_adq.get("status") == "conciliado_100":
                    st.success("Resultado histórico localizado: 100% conciliado e sem divergências.")
                else:
                    st.warning(f"Resultado histórico localizado com {dados_adq.get('divergencias', 'divergência(s)')} divergência(s).")
                totais_hist = dados_adq.get("totais") or {}
                if totais_hist:
                    h1, h2, h3 = st.columns(3)
                    h1.metric("Total Adquirentes", _fmt_brl(totais_hist.get("val_adq", 0)))
                    h2.metric("Total SAP", _fmt_brl(totais_hist.get("val_sap", 0)))
                    h3.metric("Diferença SAP x ADQ", _fmt_brl(totais_hist.get("dif_sap_adq", 0)))
                st.caption(
                    f"Registrado por {evento_adq.get('usuario') or 'usuário não identificado'} • "
                    f"{evento_adq.get('criado_em') or 'data/hora não informada'}"
                )
        except Exception as exc_hist_adq:
            st.caption(f"Consulta histórica SAP x ADQ indisponível: {exc_hist_adq}")

    # Fechamento mensal e liberação para assinatura final de Fernanda Sousa.
    st.markdown("---")
    st.markdown("## Fechar Mês")
    st.caption(f"Mês de referência: **{data_ref_sap_adq:%m/%Y}**. O fechamento reúne os arquivos e evidências disponíveis de todas as semanas registradas no mês.")
    try:
        from fechamento_central import (
            avaliar_fechamento_mensal, gerar_pacote_fechamento_mensal,
            consultar_fechamento_mensal, baixar_pacote, assinar_fechamento_mensal,
            EMAIL_FERNANDA,
        )
        avaliacao_mes = avaliar_fechamento_mensal(data_ref_sap_adq.year, data_ref_sap_adq.month)
        if avaliacao_mes.get("periodos"):
            linhas_mes = []
            for item_mes in avaliacao_mes["periodos"]:
                linhas_mes.append({
                    "Semana": item_mes.get("semana_ref"),
                    "Período": f"{item_mes.get('periodo_inicio')} a {item_mes.get('periodo_fim')}",
                    "Fechamento semanal": "Concluído" if item_mes.get("fechamento_ok") else "Pendente",
                    "Check SAP": "100%" if item_mes.get("check_ok") else "Pendente",
                    "Recalendarização": "Concluída" if item_mes.get("recalendarizacao_ok") else "Pendente",
                    "SAP x ADQ": "100%" if item_mes.get("adq_ok") else "Pendente",
                    "Assinaturas semanais": "3/3" if item_mes.get("assinaturas_ok") else f"{len(item_mes.get('assinaturas', {}))}/3",
                    "Situação": "Liberada" if item_mes.get("pronto") else "; ".join(item_mes.get("pendencias", [])),
                })
            st.dataframe(pd.DataFrame(linhas_mes), use_container_width=True, hide_index=True)
        else:
            st.info("Ainda não há semanas registradas no histórico central para este mês.")

        fechamento_mes_atual = consultar_fechamento_mensal(data_ref_sap_adq.year, data_ref_sap_adq.month)
        status_mes_atual = str((fechamento_mes_atual or {}).get("status") or "")
        if status_mes_atual == "assinado":
            st.success("✅ Fechamento mensal assinado por Fernanda Sousa.")
        elif status_mes_atual == "aguardando_assinatura_fernanda":
            st.info("Fechamento mensal concluído e aguardando assinatura final de Fernanda Sousa.")

        pacote_sessao = st.session_state.get("vsxadq_pacote_fechamento_mes")
        if not pacote_sessao and fechamento_mes_atual:
            dados_mes = fechamento_mes_atual.get("dados") if isinstance(fechamento_mes_atual.get("dados"), dict) else {}
            caminho_mes = str(dados_mes.get("storage_path") or "")
            if caminho_mes:
                try:
                    conteudo_mes = baixar_pacote(caminho_mes)
                    pacote_sessao = {
                        "nome": dados_mes.get("arquivo_nome") or fechamento_mes_atual.get("arquivo_nome") or f"Dossie_Fechamento_{data_ref_sap_adq:%Y_%m}.zip",
                        "bytes": conteudo_mes,
                    }
                    st.session_state["vsxadq_pacote_fechamento_mes"] = pacote_sessao
                except Exception as exc_download_mes:
                    st.warning(f"Dossiê mensal registrado, mas não foi possível baixar o ZIP agora: {exc_download_mes}")
        if pacote_sessao:
            st.download_button(
                "📦 Baixar dossiê mensal de fechamento (.ZIP)",
                data=pacote_sessao["bytes"], file_name=pacote_sessao["nome"],
                mime="application/zip", key=f"vsxadq_dl_pacote_mes_{data_ref_sap_adq:%Y_%m}",
                use_container_width=True,
            )

        pode_gerar_mes = bool(avaliacao_mes.get("pronto")) and status_mes_atual not in {
            "assinado", "aguardando_assinatura_fernanda",
        }
        if st.button(
            "🔒 Fechar Mês e liberar para assinatura final de Fernanda Sousa", key=f"vsxadq_fechar_mes_{data_ref_sap_adq:%Y_%m}",
            type="primary", use_container_width=True, disabled=not pode_gerar_mes,
            help="Disponível somente quando todas as semanas-calendário do mês estiverem encerradas, com Check SAP 100%, Recalendarização concluída, SAP x ADQ 100% e as três assinaturas semanais registradas.",
        ):
            try:
                pacote_novo = gerar_pacote_fechamento_mensal(
                    data_ref_sap_adq.year, data_ref_sap_adq.month,
                    str(st.session_state.get("usuario_logado", "")),
                )
                st.session_state["vsxadq_pacote_fechamento_mes"] = {
                    "nome": pacote_novo["nome"], "bytes": pacote_novo["bytes"],
                }
                st.success("Fechamento mensal registrado. O dossiê está disponível para a assinatura final de Fernanda Sousa.")
                st.rerun()
            except Exception as exc_fechar_mes:
                st.error(f"Não foi possível fechar o mês: {exc_fechar_mes}")

        usuario_atual_email = str(st.session_state.get("usuario_logado", "")).strip().lower()
        if status_mes_atual == "aguardando_assinatura_fernanda" and usuario_atual_email == EMAIL_FERNANDA:
            if st.button(
                "✍️ Assinar fechamento mensal — Fernanda Sousa",
                key=f"vsxadq_assinar_mes_{data_ref_sap_adq:%Y_%m}", type="primary", use_container_width=True,
            ):
                try:
                    pacote_assinado = assinar_fechamento_mensal(
                        data_ref_sap_adq.year, data_ref_sap_adq.month, usuario_atual_email,
                    )
                    st.session_state["vsxadq_pacote_fechamento_mes"] = {
                        "nome": pacote_assinado["nome"], "bytes": pacote_assinado["bytes"],
                    }
                    st.success("Assinatura final de Fernanda Sousa registrada com usuário autenticado e data/hora.")
                    st.rerun()
                except Exception as exc_assinar:
                    st.error(f"Não foi possível registrar a assinatura: {exc_assinar}")
        elif status_mes_atual == "aguardando_assinatura_fernanda":
            st.caption("A ação de assinatura final será exibida somente no login autenticado de Fernanda Sousa.")

        if not avaliacao_mes.get("pronto"):
            st.warning("O fechamento mensal ainda não está liberado. Conclua as pendências de cada semana mostradas na tabela acima.")
        elif status_mes_atual != "assinado":
            st.success("Todas as semanas do mês estão encerradas e com as três aprovações semanais. O fechamento mensal está liberado para Fernanda Sousa.")
    except Exception as exc_fechamento_mes:
        st.warning(f"O painel de fechamento mensal depende da disponibilidade do histórico central e do armazenamento privado: {exc_fechamento_mes}")

    renderizar_rodape_sin("S.I.N. Implant System • Recalendarização • Validação SAP x ADQ (FBL3N × FBL5N)")


# ==============================================================================
# AUTENTICAÇÃO E CONTROLE LATERAL (PADRÃO UNIFICADO S.I.N. PORTAL)
# ==============================================================================
def _esta_autenticado() -> bool:
    auth_ret = verificar_autenticacao()
    if auth_ret is True:
        return True
    if auth_ret is False:
        return False
    auth_tokens = ("auth", "user", "usuario", "login", "logado", "token", "sessao", "session", "perfil")
    return any(
        bool(v)
        for k, v in st.session_state.items()
        if any(tok in k.lower() for tok in auth_tokens)
    )


if not _esta_autenticado():
    st.stop()

aplicar_tema_sin()
st.markdown(SIN_EXTRA_CSS, unsafe_allow_html=True)

_executado_via_app = any(os.path.basename(f.filename) == "app.py" for f in inspect.stack())
if not _executado_via_app:
    with st.sidebar:
        renderizar_logo_sidebar(altura_px=44)
    renderizar_controle_usuario_sidebar()

render_pagina_validacao_sap_adq()
