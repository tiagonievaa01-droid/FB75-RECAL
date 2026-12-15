import os
import io
import re
import zlib
import math
import inspect
import zipfile
import unicodedata
import datetime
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
from recuperacao_execucao import registrar_upload, iniciar_etapa, renderizar_aviso_recuperacao, botao_retomar_etapa

try:
    st.set_page_config(
        page_title="Validação de Baixa FBL3N × FBL5N × Adquirentes — S.I.N.",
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
BANDEIRAS_ORDEM = ["AMEX", "VISA", "MASTER", "ELO"]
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
        badge="S.I.N. Implant System • Contas a Receber",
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
            parcelas = _parse_int_safe(
                _get_row_val(r, "PARCELAS", "QTD. PARCELAS", "NUMERO DE PARCELAS", contains_keywords=["PARCELA"]),
                default=1,
            )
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
            parcelas = _parse_int_safe(
                _get_row_val(r, "N DE PARCELAS", "Nº DE PARCELAS", "N° DE PARCELAS", "PARCELAS", contains_keywords=["PARCELA"]),
                default=1,
            )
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
            })

    # 3. Pagar.me (Filiais .csv)
    for fp in pagarme_files:
        df_pm = _read_csv_smart(fp.getvalue())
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
        })
    return itens


# ==============================================================================
# MOTOR DE VALIDAÇÃO CRUZADA COMPLEMENTAR: ADQUIRENTES × (FBL3N ⊕ FBL5N)
# ==============================================================================
def _executar_validacao_baixa(
    itens_adq: list,
    itens_fbl3n: list,
    itens_fbl5n: list,
    tolerancia_centavos: float = 0.02,
) -> dict:
    """
    Agrupa e cruza por (Bandeira, Cod_Autorizacao) aplicando a regra contábil S.I.N.:
      - O que se acha na FBL5N NÃO estará na FBL3N, e o que se acha na FBL3N NÃO estará na FBL5N
        (exclusão mútua / partição complementar entre FBL3N e FBL5N).
      - Cada lançamento da Adquirente deve bater 100% (Bandeira, Cód. Autorização, Data,
        Parcelas/Linhas e Valor Bruto/Montante) com a FBL3N OU com a FBL5N.
      - Se aparecer em ambas (FBL3N e FBL5N) simultaneamente -> Divergência de Duplicidade SAP.
      - Se não aparecer em nenhuma (nem FBL3N nem FBL5N) -> Divergência de Ausência no SAP.
    """
    grupos_adq = {}
    for idx, it in enumerate(itens_adq):
        band = it["bandeira"]
        auth = it["auth"]
        key = (band, auth) if auth else (band, f"__SEM_AUTH_ADQ_{idx}__")
        g = grupos_adq.setdefault(
            key,
            {
                "bandeira": band,
                "auth": auth,
                "adquirentes": set(),
                "status_adq": set(),
                "datas_venda": set(),
                "linhas_adq": 0,
                "max_parcelas_col": 1,
                "valor_adq": 0.0,
            },
        )
        if it["adquirente"]:
            g["adquirentes"].add(it["adquirente"])
        if it.get("status_adq"):
            g["status_adq"].add(it["status_adq"])
        if it["data_venda"]:
            g["datas_venda"].add(it["data_venda"])
        g["linhas_adq"] += 1
        g["max_parcelas_col"] = max(g["max_parcelas_col"], int(it.get("parcelas", 1) or 1))
        g["valor_adq"] = round(g["valor_adq"] + it["valor_bruto"], 2)

    for g in grupos_adq.values():
        g["parcelas_adq"] = max(g["linhas_adq"], g["max_parcelas_col"])

    grupos_fbl3n = {}
    for idx, it in enumerate(itens_fbl3n):
        band = it["bandeira"]
        auth = it["auth"]
        key = (band, auth) if auth else (band, f"__SEM_AUTH_FBL3N_{idx}__")
        g = grupos_fbl3n.setdefault(
            key,
            {
                "bandeira": band,
                "auth": auth,
                "contas": set(),
                "textos_raw": set(),
                "adqs_texto": set(),
                "datas_doc": set(),
                "linhas_fbl3n": 0,
                "valor_fbl3n": 0.0,
                "docs_sap": set(),
            },
        )
        g["contas"].add(it["conta"])
        if it["texto_raw"]:
            g["textos_raw"].add(it["texto_raw"])
        if it["adquirente_texto"]:
            g["adqs_texto"].add(it["adquirente_texto"])
        if it["data_doc"]:
            g["datas_doc"].add(it["data_doc"])
        if it["num_doc"]:
            g["docs_sap"].add(it["num_doc"])
        g["linhas_fbl3n"] += 1
        g["valor_fbl3n"] = round(g["valor_fbl3n"] + it["valor"], 2)

    grupos_fbl5n = {}
    for idx, it in enumerate(itens_fbl5n):
        band = it["bandeira"]
        auth = it["auth"]
        key = (band, auth) if auth else (band, f"__SEM_AUTH_FBL5N_{idx}__")
        g = grupos_fbl5n.setdefault(
            key,
            {
                "bandeira": band,
                "auth": auth,
                "clientes": set(),
                "datas_doc": set(),
                "linhas_fbl5n": 0,
                "valor_fbl5n": 0.0,
                "docs_sap": set(),
            },
        )
        g["clientes"].add(it["cliente"])
        if it["data_doc"]:
            g["datas_doc"].add(it["data_doc"])
        if it["num_doc"]:
            g["docs_sap"].add(it["num_doc"])
        g["linhas_fbl5n"] += 1
        g["valor_fbl5n"] = round(g["valor_fbl5n"] + it["valor"], 2)

    todas_chaves = sorted(
        set(grupos_adq.keys()) | set(grupos_fbl3n.keys()) | set(grupos_fbl5n.keys()),
        key=lambda x: (
            BANDEIRAS_ORDEM.index(x[0]) if x[0] in BANDEIRAS_ORDEM else 99,
            (0, int(x[1])) if x[1].isdigit() else (1, str(x[1])),
        ),
    )

    conciliados = []
    divergencias = []

    for key in todas_chaves:
        band, auth_key = key
        ga = grupos_adq.get(key)
        g3 = grupos_fbl3n.get(key)
        g5 = grupos_fbl5n.get(key)

        auth_disp = (
            (ga["auth"] if ga else "")
            or (g3["auth"] if g3 else "")
            or (g5["auth"] if g5 else "")
            or "(Sem Cód. Autorização)"
        )

        adq_str = ", ".join(sorted(ga["adquirentes"])) if ga and ga["adquirentes"] else "-"
        st_adq_str = ", ".join(sorted(ga["status_adq"])) if ga and ga["status_adq"] else "-"
        texto_3n_str = ", ".join(sorted(g3["textos_raw"])) if g3 and g3["textos_raw"] else "-"
        conta_3n_str = ", ".join(sorted(g3["contas"])) if g3 and g3["contas"] else "-"
        cli_5n_str = ", ".join(sorted(g5["clientes"])) if g5 and g5["clientes"] else "-"

        dt_adq_str = ", ".join(sorted(ga["datas_venda"])) if ga and ga["datas_venda"] else "-"
        dt_3n_str = ", ".join(sorted(g3["datas_doc"])) if g3 and g3["datas_doc"] else "-"
        dt_5n_str = ", ".join(sorted(g5["datas_doc"])) if g5 and g5["datas_doc"] else "-"

        parc_adq = ga["parcelas_adq"] if ga else 0
        parc_3n = g3["linhas_fbl3n"] if g3 else 0
        parc_5n = g5["linhas_fbl5n"] if g5 else 0

        val_adq = round(ga["valor_adq"], 2) if ga else 0.0
        val_3n = round(g3["valor_fbl3n"], 2) if g3 else 0.0
        val_5n = round(g5["valor_fbl5n"], 2) if g5 else 0.0
        val_sap = round(val_3n + val_5n, 2)

        motivos = []

        if not auth_key or auth_key.startswith("__SEM_AUTH_"):
            motivos.append("Código de Autorização ausente/vazio")

        if band not in BANDEIRAS_ORDEM:
            motivos.append(f"Bandeira não mapeada ({band})")

        # Regra de Exclusão Mútua FBL3N x FBL5N:
        # O que se acha na FBL5N não estará na FBL3N, e o que achar na FBL3N não estará na FBL5N.
        if g3 is not None and g5 is not None:
            base_sap = "FBL3N + FBL5N (DUPLICADO)"
            motivos.append(
                "Duplicidade SAP: lançamento encontrado simultaneamente na FBL3N e na FBL5N (o que está na FBL3N não deve estar na FBL5N e vice-versa)"
            )
            if ga is None:
                motivos.append("Ausente nos relatórios das Adquirentes (GetNet/Stone/Pagar.me)")
            else:
                if g3["adqs_texto"] and g3["adqs_texto"] != ga["adquirentes"]:
                    motivos.append(
                        f"Texto FBL3N divergente (FBL3N: '{texto_3n_str}' vs Adquirente: '{adq_str}')"
                    )
                if ga["datas_venda"] and g3["datas_doc"] and ga["datas_venda"] != g3["datas_doc"]:
                    motivos.append(f"Data divergente FBL3N ({dt_3n_str}) vs Adquirente ({dt_adq_str})")
                if ga["datas_venda"] and g5["datas_doc"] and ga["datas_venda"] != g5["datas_doc"]:
                    motivos.append(f"Data divergente FBL5N ({dt_5n_str}) vs Adquirente ({dt_adq_str})")
                if parc_adq != parc_3n:
                    motivos.append(f"Parcelas/Linhas divergentes FBL3N ({parc_3n}) vs Adquirente ({parc_adq})")
                if parc_adq != parc_5n:
                    motivos.append(f"Parcelas/Linhas divergentes FBL5N ({parc_5n}) vs Adquirente ({parc_adq})")
                if abs(val_3n - val_adq) > tolerancia_centavos:
                    motivos.append(
                        f"Valor divergente FBL3N (R$ {val_3n:,.2f}) vs Adquirente (R$ {val_adq:,.2f})"
                    )
                if abs(val_5n - val_adq) > tolerancia_centavos:
                    motivos.append(
                        f"Valor divergente FBL5N (R$ {val_5n:,.2f}) vs Adquirente (R$ {val_adq:,.2f})"
                    )

        elif g3 is not None and g5 is None:
            # Encontrado na FBL3N -> NÃO deve estar na FBL5N (conferir Adquirente x FBL3N)
            base_sap = "FBL3N"
            if ga is None:
                motivos.append("Encontrado na FBL3N, mas ausente nos relatórios das Adquirentes (GetNet/Stone/Pagar.me)")
            else:
                if g3["adqs_texto"] and g3["adqs_texto"] != ga["adquirentes"]:
                    motivos.append(
                        f"Texto FBL3N divergente (FBL3N: '{texto_3n_str}' vs Adquirente: '{adq_str}')"
                    )
                if ga["datas_venda"] and g3["datas_doc"] and ga["datas_venda"] != g3["datas_doc"]:
                    motivos.append(f"Data divergente FBL3N ({dt_3n_str}) vs Adquirente ({dt_adq_str})")
                if parc_adq != parc_3n:
                    motivos.append(f"Parcelas/Linhas divergentes FBL3N ({parc_3n}) vs Adquirente ({parc_adq})")
                if abs(val_3n - val_adq) > tolerancia_centavos:
                    motivos.append(
                        f"Valor divergente FBL3N (R$ {val_3n:,.2f}) vs Adquirente (R$ {val_adq:,.2f})"
                    )

        elif g5 is not None and g3 is None:
            # Encontrado na FBL5N -> NÃO deve estar na FBL3N (conferir Adquirente x FBL5N)
            base_sap = "FBL5N"
            if ga is None:
                motivos.append("Encontrado na FBL5N, mas ausente nos relatórios das Adquirentes (GetNet/Stone/Pagar.me)")
            else:
                if ga["datas_venda"] and g5["datas_doc"] and ga["datas_venda"] != g5["datas_doc"]:
                    motivos.append(f"Data divergente FBL5N ({dt_5n_str}) vs Adquirente ({dt_adq_str})")
                if parc_adq != parc_5n:
                    motivos.append(f"Parcelas/Linhas divergentes FBL5N ({parc_5n}) vs Adquirente ({parc_adq})")
                if abs(val_5n - val_adq) > tolerancia_centavos:
                    motivos.append(
                        f"Valor divergente FBL5N (R$ {val_5n:,.2f}) vs Adquirente (R$ {val_adq:,.2f})"
                    )

        else:
            # g3 is None and g5 is None -> Presente nas Adquirentes, mas ausente em ambas no SAP
            base_sap = "Ausente no SAP"
            motivos.append("Ausente no SAP (não encontrado nem na FBL3N nem na FBL5N)")

        registro_base = {
            "Bandeira": band,
            "Base_SAP": base_sap,
            "Conta_FBL3N": conta_3n_str,
            "Cliente_FBL5N": cli_5n_str,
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
                "Motivo_Divergencia": " | ".join(motivos),
            })

    # Consolidação por Bandeira (AMEX, VISA, MASTER, ELO + TOTAL GERAL)
    resumo_bandeiras = []
    for band in BANDEIRAS_ORDEM:
        c_conta = CONTA_FBL3N_POR_BANDEIRA[band]
        c_cli = CLIENTE_FBL5N_POR_BANDEIRA[band]

        b_adq_grupos = [g for g in grupos_adq.values() if g["bandeira"] == band]
        b_3n_grupos = [g for g in grupos_fbl3n.values() if g["bandeira"] == band]
        b_5n_grupos = [g for g in grupos_fbl5n.values() if g["bandeira"] == band]

        qtd_auth_adq = len(b_adq_grupos)
        qtd_auth_3n = len(b_3n_grupos)
        qtd_auth_5n = len(b_5n_grupos)
        qtd_auth_sap = qtd_auth_3n + qtd_auth_5n

        tot_parc_adq = sum(g["parcelas_adq"] for g in b_adq_grupos)
        tot_parc_3n = sum(g["linhas_fbl3n"] for g in b_3n_grupos)
        tot_parc_5n = sum(g["linhas_fbl5n"] for g in b_5n_grupos)
        tot_parc_sap = tot_parc_3n + tot_parc_5n

        tot_val_adq = round(sum(g["valor_adq"] for g in b_adq_grupos), 2)
        tot_val_3n = round(sum(g["valor_fbl3n"] for g in b_3n_grupos), 2)
        tot_val_5n = round(sum(g["valor_fbl5n"] for g in b_5n_grupos), 2)
        tot_val_sap = round(tot_val_3n + tot_val_5n, 2)

        dif_sap_adq = round(tot_val_sap - tot_val_adq, 2)

        divs_bandeira = [d for d in divergencias if d["Bandeira"] == band]
        bate_100 = (
            len(divs_bandeira) == 0
            and tot_parc_adq == tot_parc_sap
            and abs(dif_sap_adq) <= tolerancia_centavos
        )

        resumo_bandeiras.append({
            "Bandeira": band,
            "Conta_FBL3N": c_conta,
            "Cliente_FBL5N": c_cli,
            "Auth_Adq": qtd_auth_adq,
            "Auth_FBL3N": qtd_auth_3n,
            "Auth_FBL5N": qtd_auth_5n,
            "Auth_SAP_Total": qtd_auth_sap,
            "Parcelas_Adq": tot_parc_adq,
            "Parcelas_FBL3N": tot_parc_3n,
            "Parcelas_FBL5N": tot_parc_5n,
            "Parcelas_SAP_Total": tot_parc_sap,
            "Valor_Adquirentes": tot_val_adq,
            "Montante_FBL3N": tot_val_3n,
            "Montante_FBL5N": tot_val_5n,
            "Total_SAP": tot_val_sap,
            "Dif_SAP_Adq": dif_sap_adq,
            "Status": "100% OK" if bate_100 else f"DIVERGENTE ({len(divs_bandeira)})",
        })

    # Linha TOTAL GERAL
    tot_auth_adq = sum(r["Auth_Adq"] for r in resumo_bandeiras)
    tot_auth_3n = sum(r["Auth_FBL3N"] for r in resumo_bandeiras)
    tot_auth_5n = sum(r["Auth_FBL5N"] for r in resumo_bandeiras)
    tot_auth_sap = sum(r["Auth_SAP_Total"] for r in resumo_bandeiras)

    tot_parc_adq = sum(r["Parcelas_Adq"] for r in resumo_bandeiras)
    tot_parc_3n = sum(r["Parcelas_FBL3N"] for r in resumo_bandeiras)
    tot_parc_5n = sum(r["Parcelas_FBL5N"] for r in resumo_bandeiras)
    tot_parc_sap = sum(r["Parcelas_SAP_Total"] for r in resumo_bandeiras)

    tot_val_adq = round(sum(r["Valor_Adquirentes"] for r in resumo_bandeiras), 2)
    tot_val_3n = round(sum(r["Montante_FBL3N"] for r in resumo_bandeiras), 2)
    tot_val_5n = round(sum(r["Montante_FBL5N"] for r in resumo_bandeiras), 2)
    tot_val_sap = round(tot_val_3n + tot_val_5n, 2)
    tot_dif_sap_adq = round(tot_val_sap - tot_val_adq, 2)

    tudo_100_porcento = (
        len(divergencias) == 0
        and len(todas_chaves) > 0
        and tot_parc_adq == tot_parc_sap
        and abs(tot_dif_sap_adq) <= tolerancia_centavos
    )

    resumo_bandeiras.append({
        "Bandeira": "TOTAL GERAL",
        "Conta_FBL3N": "Todas",
        "Cliente_FBL5N": "Todas",
        "Auth_Adq": tot_auth_adq,
        "Auth_FBL3N": tot_auth_3n,
        "Auth_FBL5N": tot_auth_5n,
        "Auth_SAP_Total": tot_auth_sap,
        "Parcelas_Adq": tot_parc_adq,
        "Parcelas_FBL3N": tot_parc_3n,
        "Parcelas_FBL5N": tot_parc_5n,
        "Parcelas_SAP_Total": tot_parc_sap,
        "Valor_Adquirentes": tot_val_adq,
        "Montante_FBL3N": tot_val_3n,
        "Montante_FBL5N": tot_val_5n,
        "Total_SAP": tot_val_sap,
        "Dif_SAP_Adq": tot_dif_sap_adq,
        "Status": "100% CONCILIADO" if tudo_100_porcento else f"PENDENTE ({len(divergencias)})",
    })

    # Consolidação por Adquirente × Bandeira
    resumo_adq_bandeira = []
    for acq in ADQUIRENTES_ORDEM:
        for band in BANDEIRAS_ORDEM:
            sub_adq = [
                g for g in grupos_adq.values()
                if g["bandeira"] == band and acq in g["adquirentes"]
            ]
            auths_adq_set = {g["auth"] for g in sub_adq if g["auth"]}
            sub_3n = [
                g for g in grupos_fbl3n.values()
                if g["bandeira"] == band
                and (acq in g["adqs_texto"] or (not g["adqs_texto"] and g["auth"] in auths_adq_set))
            ]
            auths_set = auths_adq_set | {g["auth"] for g in sub_3n if g["auth"]}
            sub_5n = [
                g for g in grupos_fbl5n.values()
                if g["bandeira"] == band and g["auth"] in auths_set
            ]
            if not sub_adq and not sub_3n:
                continue

            p_adq = sum(g["parcelas_adq"] for g in sub_adq)
            p_3n = sum(g["linhas_fbl3n"] for g in sub_3n)
            p_5n = sum(g["linhas_fbl5n"] for g in sub_5n)
            p_sap = p_3n + p_5n

            v_adq = round(sum(g["valor_adq"] for g in sub_adq), 2)
            v_3n = round(sum(g["valor_fbl3n"] for g in sub_3n), 2)
            v_5n = round(sum(g["valor_fbl5n"] for g in sub_5n), 2)
            v_sap = round(v_3n + v_5n, 2)

            ok_sub = (
                p_adq == p_sap
                and abs(v_sap - v_adq) <= tolerancia_centavos
            )
            resumo_adq_bandeira.append({
                "Adquirente": acq,
                "Bandeira": band,
                "Conta_FBL3N": CONTA_FBL3N_POR_BANDEIRA[band],
                "Cliente_FBL5N": CLIENTE_FBL5N_POR_BANDEIRA[band],
                "Qtd_Auth_Adq": len(sub_adq),
                "Parcelas_Adq": p_adq,
                "Parcelas_FBL3N": p_3n,
                "Parcelas_FBL5N": p_5n,
                "Parcelas_SAP_Total": p_sap,
                "Valor_Adquirente": v_adq,
                "Montante_FBL3N": v_3n,
                "Montante_FBL5N": v_5n,
                "Total_SAP": v_sap,
                "Dif_SAP_Adq": round(v_sap - v_adq, 2),
                "Status": "100% OK" if ok_sub else "DIVERGENTE",
            })

    return {
        "tudo_100_porcento": tudo_100_porcento,
        "conciliados": conciliados,
        "divergencias": divergencias,
        "resumo_bandeiras": resumo_bandeiras,
        "resumo_adq_bandeira": resumo_adq_bandeira,
        "totais": {
            "auth_adq": tot_auth_adq,
            "auth_3n": tot_auth_3n,
            "auth_5n": tot_auth_5n,
            "auth_sap": tot_auth_sap,
            "parc_adq": tot_parc_adq,
            "parc_3n": tot_parc_3n,
            "parc_5n": tot_parc_5n,
            "parc_sap": tot_parc_sap,
            "val_adq": tot_val_adq,
            "val_3n": tot_val_3n,
            "val_5n": tot_val_5n,
            "val_sap": tot_val_sap,
            "dif_sap_adq": tot_dif_sap_adq,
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
        fmt_r(p1.add_run("Relatório de Validação de Baixa — Adquirentes × (FBL3N ⊕ FBL5N)"), 14, True, WHITE)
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

        # Tabela de Divergências (quando houver)
        if resultado["divergencias"]:
            add_section_title(f"⚠️ Divergências Identificadas ({len(resultado['divergencias'])}) — Detalhamento e Motivo")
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
            p_foot.add_run(f"Arquivos validados: {arq_desc}\nS.I.N. Implant System — Contas a Receber (Validação SAP FBL3N ⊕ FBL5N)"),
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
        p_xml("S.I.N. IMPLANT SYSTEM — VALIDAÇÃO DE BAIXA (ADQUIRENTES × [FBL3N ⊕ FBL5N])", bold=True, color="0F294A", size_half_pt=26),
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
            Paragraph("S.I.N. IMPLANT SYSTEM — Validação de Baixa (Adquirentes × [FBL3N ⊕ FBL5N])", st_title),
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

        # Tabela dedicada de Divergências (quando houver)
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
                f"Divergências Identificadas ({len(resultado['divergencias'])}) — Detalhamento e Motivo",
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
def render_pagina_validacao_baixa():
    exigir_etapa("validacao_sap")
    _render_sin_header(
        titulo="Validação de Baixa — Adquirentes × (FBL3N ⊕ FBL5N)",
        subtitulo="Conferência 100% complementar entre <strong>Adquirentes</strong> (GetNet, Stone, Pagar.me Filiais) e <strong>SAP FBL3N / FBL5N</strong> (o que está na FBL5N não estará na FBL3N e vice-versa)",
    )
    renderizar_aviso_recuperacao()
    renderizar_botao_instrucoes("validacao_sap")
    renderizar_resumo_operacional(
        "Envie os relatórios FBL3N e FBL5N e os extratos disponíveis das adquirentes do mesmo período. Clique em validar, revise os itens conciliados e trate as divergências antes de exportar o relatório."
    )

    with st.expander("📋 Regras de Parametrização Contábil e Filtro de Status", expanded=False):
        df_regras = pd.DataFrame([
            {
                "Bandeira": "AMEX",
                "Conta FBL3N (Razão)": "112023",
                "Coluna Texto FBL3N": "Getnet / Stone / Pagarme",
                "Cliente FBL5N": "123323",
                "Regra FBL3N × FBL5N": "Exclusão Mútua (FBL3N ⊕ FBL5N): cada autorização consta na FBL3N OU na FBL5N",
            },
            {
                "Bandeira": "VISA",
                "Conta FBL3N (Razão)": "112025",
                "Coluna Texto FBL3N": "Getnet / Stone / Pagarme",
                "Cliente FBL5N": "123324",
                "Regra FBL3N × FBL5N": "Exclusão Mútua (FBL3N ⊕ FBL5N): cada autorização consta na FBL3N OU na FBL5N",
            },
            {
                "Bandeira": "MASTER",
                "Conta FBL3N (Razão)": "112026",
                "Coluna Texto FBL3N": "Getnet / Stone / Pagarme",
                "Cliente FBL5N": "123321",
                "Regra FBL3N × FBL5N": "Exclusão Mútua (FBL3N ⊕ FBL5N): cada autorização consta na FBL3N OU na FBL5N",
            },
            {
                "Bandeira": "ELO",
                "Conta FBL3N (Razão)": "112028",
                "Coluna Texto FBL3N": "Getnet / Stone / Pagarme",
                "Cliente FBL5N": "123326",
                "Regra FBL3N × FBL5N": "Exclusão Mútua (FBL3N ⊕ FBL5N): cada autorização consta na FBL3N OU na FBL5N",
            },
        ])
        st.dataframe(df_regras, use_container_width=True, hide_index=True)
        st.caption(
            "**Regras Aplicadas:** (1) **Status:** Considera apenas **Aprovado/Aprovada**, **Confirmada/Confirmado**, "
            "**Transação executada com sucesso** e **Cancelada/Cancelado**. "
            "(2) **Pagar.me Débito:** Transações com `payment_method` de débito e `installments` nulo/vazio ou `0` são consideradas automaticamente como **1 parcela**. "
            "(3) **Cód. Autorização:** Tratado como **Geral/Numérico** (eliminando divergências de tipagem e zeros à esquerda). "
            "(4) **Texto FBL3N:** Textos genéricos padrão do SAP (como `'Doc.conta do Razão Cartão de Crédito...'` ou semelhantes) são desconsiderados, priorizando **Cód. Autorização, Bandeira, Valor e Parcelas**."
        )

    c1, c2, c3 = st.columns(3)
    with c1:
        st.markdown('<div class="sin-col-heading">1. Relatórios SAP (FBL3N e FBL5N)</div>', unsafe_allow_html=True)
        f_fbl3n = registrar_upload("validacao_sap", "vb_fbl3n_file", st.file_uploader(
            "Exportação SAP FBL3N (Contas 112023, 112025, 112026, 112028)",
            type=["xlsx", "xls", "csv"],
            key="vb_fbl3n_file",
        ))
        f_fbl5n = registrar_upload("validacao_sap", "vb_fbl5n_file", st.file_uploader(
            "Exportação SAP FBL5N (Clientes 123323, 123324, 123321, 123326)",
            type=["xlsx", "xls", "csv"],
            key="vb_fbl5n_file",
        ))

    with c2:
        st.markdown('<div class="sin-col-heading">2. Adquirentes — GetNet & Stone</div>', unsafe_allow_html=True)
        f_getnet = registrar_upload("validacao_sap", "vb_getnet_file", st.file_uploader(
            "Extrato GetNet (CARTÕES .xlsx)",
            type=["xlsx"],
            key="vb_getnet_file",
        ))
        f_stone = registrar_upload("validacao_sap", "vb_stone_file", st.file_uploader(
            "Extrato Stone (Report .xlsx)",
            type=["xlsx"],
            key="vb_stone_file",
        ))

    with c3:
        st.markdown('<div class="sin-col-heading">3. Adquirente — Pagar.me (Filiais)</div>', unsafe_allow_html=True)
        f_pagarme = registrar_upload("validacao_sap", "vb_pagarme_files", st.file_uploader(
            "Extratos Pagar.me Filiais (.csv)",
            type=["csv"],
            accept_multiple_files=True,
            key="vb_pagarme_files",
        ), aceitar_multiplos=True)
        st.caption(
            "📄 A exportação em **PDF** e **Word (.docx)** fica sempre habilitada após a validação — "
            "tanto com **100% conciliado** quanto caso existam **divergências**."
        )

    if st.button("Validar Baixa (Adquirentes × [FBL3N ⊕ FBL5N])", type="primary", key="vb_btn_validar") or botao_retomar_etapa("validacao_sap") or consumir_reprocessamento("validacao_sap"):
        iniciar_etapa("validacao_sap", "Validação dos extratos adquirentes com FBL3N e FBL5N iniciada.")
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

            df_getnet_raw = (
                _fast_read_excel_xml(
                    f_getnet.getvalue(),
                    sheet_name="CARTÕES",
                    sheet_idx=1,
                    header_row=8,
                    auto_header_keywords=["AUTORIZACAO", "COMPROVANTE DE VENDAS", "VALOR BRUTO"],
                )
                if f_getnet
                else pd.DataFrame()
            )
            df_stone_raw = (
                _fast_read_excel_xml(
                    f_stone.getvalue(),
                    sheet_name="Report",
                    sheet_idx=1,
                    header_row=1,
                )
                if f_stone
                else pd.DataFrame()
            )

            itens_adq, stats_status = _extrair_adquirentes(
                df_getnet=df_getnet_raw,
                df_stone=df_stone_raw,
                pagarme_files=f_pagarme or [],
            )
            itens_3n = _extrair_fbl3n(df_fbl3n_raw)
            itens_5n = _extrair_fbl5n(df_fbl5n_raw)

            # Reaplica correções sobre a cópia em memória dos mesmos arquivos carregados.
            correcoes_sap = obter_correcoes("validacao_sap")
            campos_sap = {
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
                    auth_base = _clean_auth(item_origem.get("auth", ""))
                    item_origem["__id_correcao"] = f"SAP|{item_origem.get('bandeira', '')}|{auth_base}"
                    item_origem["__auth_correcao"] = auth_base

            for nome_campo, (lista_itens, chave_item, tipo_campo) in campos_sap.items():
                for item in lista_itens:
                    auth_origem = _clean_auth(item.get("auth", ""))
                    auth_chave_original = item.get("__auth_correcao") or auth_origem
                    id_origem = item.get("__id_correcao") or f"SAP|{item.get('bandeira', '')}|{auth_chave_original}"
                    ajustes_origem = obter_campos_correcao("validacao_sap", id_origem)
                    # Mantém o fallback pela autorização original para diferenças de bandeira
                    # ou correções de autorização que alterem a chave corrente do registro.
                    if nome_campo not in ajustes_origem and auth_chave_original:
                        for chave_override in correcoes_sap:
                            if str(chave_override).endswith("|" + auth_chave_original):
                                ajustes_fallback = obter_campos_correcao("validacao_sap", str(chave_override))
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
                correcoes_sap,
            )
            st.session_state["vb_ultimo_resultado"] = resultado
            registrar_etapa(
                "validacao_sap",
                bool(resultado.get("tudo_100_porcento")) and len(resultado.get("divergencias", [])) == 0,
                detalhe=("Adquirentes, FBL3N e FBL5N conciliados sem divergências." if resultado.get("tudo_100_porcento") else f"{len(resultado.get('divergencias', []))} divergência(s) identificada(s)."),
                token=resultado.get("_workflow_run_token"),
            )
            st.session_state["vb_stats_status"] = stats_status
            st.session_state["vb_arquivos_info"] = {
                "FBL3N": f_fbl3n.name,
                "FBL5N": f_fbl5n.name,
                "GetNet": f_getnet.name if f_getnet else "",
                "Stone": f_stone.name if f_stone else "",
                "Pagar.me": ", ".join(fp.name for fp in f_pagarme) if f_pagarme else "",
            }

    resultado = st.session_state.get("vb_ultimo_resultado")
    if resultado:
        tot = resultado["totais"]
        stats_status = st.session_state.get("vb_stats_status", {})
        arquivos_info = st.session_state.get("vb_arquivos_info", {})
        usuario_atual = st.session_state.get("usuario_logado", "analista.cr")

        if resultado["tudo_100_porcento"]:
            st.markdown(
                '<div class="sin-status-ok">'
                "<h3>✅ VALIDAÇÃO DE BAIXA 100% CONCILIADA (ADQUIRENTES × [FBL3N ⊕ FBL5N])</h3>"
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

        st.markdown("### 📤 Exportar Relatório de Validação (PDF e DOCX)")
        col_dl1, col_dl2 = st.columns(2)
        with col_dl1:
            st.download_button(
                label=(
                    "📄 Exportar Relatório Completo em PDF (.pdf)"
                    if resultado["tudo_100_porcento"]
                    else f"📄 Exportar Relatório com Divergências ({len(resultado['divergencias'])}) em PDF (.pdf)"
                ),
                data=pdf_bytes,
                file_name=f"Validacao_Baixa_FBL3N_FBL5N_{stamp}.pdf",
                mime="application/pdf",
                type="primary",
                use_container_width=True,
                key="vb_dl_pdf",
            )
        with col_dl2:
            st.download_button(
                label="📝 Exportar Relatório Completo em Word (.docx)",
                data=docx_bytes,
                file_name=f"Validacao_Baixa_FBL3N_FBL5N_{stamp}.docx",
                mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                type="primary",
                use_container_width=True,
                key="vb_dl_docx",
            )

        tab_resumo, tab_ok, tab_div = st.tabs([
            "📊 Fechamento por Bandeira & Adquirente",
            f"✅ Conciliados 100% ({len(resultado['conciliados'])})",
            f"⚠️ Divergências ({len(resultado['divergencias'])})",
        ])

        with tab_resumo:
            st.markdown("#### Fechamento Total por Bandeira (Adquirentes × [FBL3N ⊕ FBL5N])")
            df_res_band = pd.DataFrame(resultado["resumo_bandeiras"])
            st.dataframe(df_res_band, use_container_width=True, hide_index=True)

            if resultado["resumo_adq_bandeira"]:
                st.markdown("#### Quebra por Adquirente × Bandeira (GetNet, Stone, Pagar.me Filiais)")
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
                    label=f"📄 Exportar Divergências ({len(resultado['divergencias'])}) em PDF (.pdf)",
                    data=pdf_div_bytes,
                    file_name=f"Divergencias_Validacao_FBL3N_FBL5N_{stamp}.pdf",
                    mime="application/pdf",
                    type="primary",
                    key="vb_dl_pdf_div",
                )
                df_div_sap = pd.DataFrame(resultado["divergencias"])
                df_div_pendentes = renderizar_painel_tratamento(
                    df_div_sap,
                    chave_pagina="validacao_sap",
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

        sap_100 = bool(resultado.get("tudo_100_porcento")) and len(resultado.get("divergencias", [])) == 0
        if sap_100:
            st.success("✅ Validação SAP concluída em 100%. Recalendarização está liberada.")
        else:
            st.warning("🔒 Recalendarização permanece bloqueada até a validação SAP atingir 100% sem divergências.")

    renderizar_rodape_sin("S.I.N. Implant System • Contas a Receber • Validação de Baixa (FBL3N × FBL5N)")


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

render_pagina_validacao_baixa()
