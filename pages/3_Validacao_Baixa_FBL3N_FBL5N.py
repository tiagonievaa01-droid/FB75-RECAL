import os
import io
import re
import json
import hashlib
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
from historico_relatorio_semanal import periodo_semanal_mes, hoje_sao_paulo, data_ultimo_domingo_concluido
from recuperacao_execucao import (
    registrar_upload, iniciar_etapa, renderizar_aviso_recuperacao, botao_retomar_etapa,
    recuperar_pacote_check_baixas_periodo, salvar_artefato, contexto_execucao,
    salvar_contexto_execucao,
)

try:
    st.set_page_config(
        page_title="CHECK DAS BAIXAS SAP (FBL3N + FBL5N) — S.I.N.",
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
# =============================================================================
# RELATÓRIOS EXECUTIVOS S.I.N. — CHECK DAS BAIXAS SAP
# =============================================================================
def _gerar_xlsx_check_baixas(resultado: dict, usuario: str, periodo: str) -> bytes:
    """Gera Excel executivo, com indicadores e consolidações, sem detalhamento por autorização."""
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Border, Side, Alignment
    from openpyxl.utils import get_column_letter

    wb = Workbook()
    ws = wb.active
    ws.title = "Indicadores"
    azul_escuro, azul, cinza, branco = "0F294A", "00629D", "D8D4D7", "FFFFFF"
    ws.merge_cells("A1:D1")
    ws["A1"] = "S.I.N. IMPLANT SYSTEM | CHECK DAS BAIXAS SAP (FBL3N + FBL5N)"
    ws["A1"].font = Font(name="Calibri", size=14, bold=True, color=branco)
    ws["A1"].fill = PatternFill("solid", fgColor=azul_escuro)
    ws.row_dimensions[1].height = 28
    tot = resultado.get("totais", {})
    status = "100% CONCILIADO" if resultado.get("tudo_100_porcento") and not resultado.get("divergencias") else "COM DIVERGÊNCIAS"
    dados = [
        ("Status da validação", status), ("Período conciliado", periodo), ("Usuário executor", usuario),
        ("Emitido em", datetime.datetime.now().strftime("%d/%m/%Y %H:%M:%S")),
        ("Autorizações adquirentes", int(tot.get("auth_adq", 0))),
        ("Autorizações FBL3N", int(tot.get("auth_3n", 0))), ("Autorizações FBL5N", int(tot.get("auth_5n", 0))),
        ("Parcelas adquirentes", int(tot.get("parc_adq", 0))), ("Linhas FBL3N", int(tot.get("parc_3n", 0))),
        ("Linhas FBL5N", int(tot.get("parc_5n", 0))),
        ("Valor adquirentes", float(tot.get("val_adq", 0))), ("Valor FBL3N", float(tot.get("val_3n", 0))),
        ("Valor FBL5N", float(tot.get("val_5n", 0))), ("Valor total SAP", float(tot.get("val_sap", 0))),
        ("Diferença SAP × adquirentes", float(tot.get("dif_sap_adq", 0))),
        ("Quantidade de divergências", len(resultado.get("divergencias", []))),
    ]
    ws.append(["Indicador", "Resultado"])
    for cell in ws[2]:
        cell.font = Font(bold=True, color=branco)
        cell.fill = PatternFill("solid", fgColor=azul)
    for row in dados:
        ws.append(list(row))
    for row in ws.iter_rows(min_row=3, max_col=2):
        row[0].font = Font(bold=True, color=azul_escuro)
        if isinstance(row[1].value, (int, float)) and ("Valor" in str(row[0].value) or "Diferença" in str(row[0].value)):
            row[1].number_format = 'R$ #,##0.00;[Red]-R$ #,##0.00'
    ws.column_dimensions["A"].width = 34
    ws.column_dimensions["B"].width = 42
    ws.freeze_panes = "A3"

    def add_sheet(nome, rows, cols):
        sh = wb.create_sheet(nome)
        sh.append([rotulo for _, rotulo, _ in cols])
        for cell in sh[1]:
            cell.font = Font(bold=True, color=branco)
            cell.fill = PatternFill("solid", fgColor=azul_escuro)
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        for item in rows:
            sh.append([item.get(key, "") for key, _, _ in cols])
        sh.freeze_panes = "A2"
        sh.auto_filter.ref = sh.dimensions
        for idx, (key, label, kind) in enumerate(cols, start=1):
            vals = [len(str(label))] + [len(str(r.get(key, ""))) for r in rows[:150]]
            sh.column_dimensions[get_column_letter(idx)].width = min(max(max(vals, default=10) + 2, 12), 28)
            for cell in sh[get_column_letter(idx)][1:]:
                if kind == "moeda":
                    cell.number_format = 'R$ #,##0.00;[Red]-R$ #,##0.00'
                elif kind == "inteiro":
                    cell.number_format = "#,##0"
        for row in sh.iter_rows(min_row=2):
            for cell in row:
                cell.border = Border(bottom=Side(style="hair", color=cinza))
                if cell.row % 2 == 0:
                    cell.fill = PatternFill("solid", fgColor="F3F5F8")

    add_sheet("Resumo por Bandeira", resultado.get("resumo_bandeiras", []), [
        ("Bandeira", "Bandeira", "texto"), ("Conta_FBL3N", "Conta Razão", "texto"),
        ("Cliente_FBL5N", "Cliente FBL5N", "texto"), ("Auth_Adq", "Autorizações Adq.", "inteiro"),
        ("Parcelas_Adq", "Parcelas Adq.", "inteiro"), ("Parcelas_FBL3N", "Linhas FBL3N", "inteiro"),
        ("Parcelas_FBL5N", "Linhas FBL5N", "inteiro"), ("Valor_Adquirentes", "Valor Adquirentes", "moeda"),
        ("Montante_FBL3N", "Valor FBL3N", "moeda"), ("Montante_FBL5N", "Valor FBL5N", "moeda"),
        ("Total_SAP", "Total SAP", "moeda"), ("Status", "Status", "texto"),
    ])
    add_sheet("Adquirente x Bandeira", resultado.get("resumo_adq_bandeira", []), [
        ("Adquirente", "Adquirente", "texto"), ("Bandeira", "Bandeira", "texto"),
        ("Conta_FBL3N", "Conta Razão", "texto"), ("Cliente_FBL5N", "Cliente FBL5N", "texto"),
        ("Qtd_Auth_Adq", "Autorizações", "inteiro"), ("Parcelas_Adq", "Parcelas Adq.", "inteiro"),
        ("Parcelas_FBL3N", "Linhas FBL3N", "inteiro"), ("Parcelas_FBL5N", "Linhas FBL5N", "inteiro"),
        ("Valor_Adquirente", "Valor Adquirente", "moeda"), ("Total_SAP", "Total SAP", "moeda"),
        ("Dif_SAP_Adq", "Diferença", "moeda"), ("Status", "Status", "texto"),
    ])
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def _gerar_pdf_check_baixas(resultado: dict, usuario: str, periodo: str) -> bytes:
    """PDF executivo S.I.N. compacto, sem detalhamento por autorização."""
    from fpdf import FPDF

    class PDFCheck(FPDF):
        def footer(self):
            self.set_y(-9)
            self.set_font("Arial", size=7)
            self.set_text_color(84, 88, 96)
            self.cell(0, 5, f"S.I.N. Implant System | Check das Baixas SAP | Página {self.page_no()}", align="C")

    def safe(value):
        return str(value if value is not None else "").encode("latin-1", errors="replace").decode("latin-1")

    pdf = PDFCheck(orientation="L", unit="mm", format="A4")
    pdf.set_auto_page_break(auto=True, margin=13)
    pdf.add_page()
    pdf.set_fill_color(15, 41, 74)
    pdf.rect(8, 8, 281, 22, style="F")
    logo = os.path.join(os.path.dirname(os.path.dirname(__file__)), "s.i.n.-logo-rgb-colorido.png")
    if os.path.isfile(logo):
        try:
            pdf.image(logo, x=268, y=10, w=16, h=14, keep_aspect_ratio=True)
        except Exception:
            pass
    pdf.set_xy(14, 11)
    pdf.set_text_color(255, 255, 255)
    pdf.set_font("Arial", style="B", size=13)
    pdf.cell(245, 7, safe("CHECK DAS BAIXAS SAP (FBL3N + FBL5N)"), ln=1)
    pdf.set_x(14)
    pdf.set_font("Arial", size=8)
    pdf.cell(245, 5, safe("S.I.N. IMPLANT SYSTEM | CONTAS A RECEBER | CONFERÊNCIA SAP × ADQUIRENTES"), ln=1)

    tot = resultado.get("totais", {})
    status = "100% CONCILIADO" if resultado.get("tudo_100_porcento") and not resultado.get("divergencias") else "COM DIVERGÊNCIAS"
    pdf.set_y(34)
    pdf.set_text_color(15, 41, 74)
    pdf.set_font("Arial", style="B", size=8)
    pdf.cell(0, 5, safe(f"Período: {periodo} | Usuário: {usuario} | Emitido: {datetime.datetime.now().strftime('%d/%m/%Y %H:%M:%S')}"), ln=1)
    pdf.set_text_color(21, 128, 61 if status == "100% CONCILIADO" else 0)
    pdf.set_font("Arial", style="B", size=10)
    pdf.cell(0, 7, safe(f"STATUS GERAL: {status}"), ln=1)

    kpis = [
        ("AUTORIZAÇÕES ADQ.", str(int(tot.get("auth_adq", 0)))),
        ("PARCELAS ADQ.", str(int(tot.get("parc_adq", 0)))),
        ("VALOR ADQUIRENTES", _fmt_brl(tot.get("val_adq", 0))),
        ("TOTAL SAP (3N + 5N)", _fmt_brl(tot.get("val_sap", 0))),
        ("DIVERGÊNCIAS", str(len(resultado.get("divergencias", [])))),
    ]
    y, x, card_w = pdf.get_y() + 1, 8, 55.8
    for title, value in kpis:
        pdf.set_xy(x, y)
        pdf.set_fill_color(243, 245, 248)
        pdf.set_draw_color(216, 212, 215)
        pdf.rect(x, y, card_w, 15, style="DF")
        pdf.set_xy(x + 2, y + 2)
        pdf.set_text_color(84, 88, 96)
        pdf.set_font("Arial", style="B", size=6.5)
        pdf.cell(card_w - 4, 4, safe(title))
        pdf.set_xy(x + 2, y + 7)
        pdf.set_text_color(0, 98, 157)
        pdf.set_font("Arial", style="B", size=9)
        pdf.cell(card_w - 4, 5, safe(value))
        x += card_w + 0.5

    def add_table(title, headers, rows, widths, font=6.2):
        pdf.ln(18 if pdf.get_y() < y + 16 else 5)
        pdf.set_text_color(15, 41, 74)
        pdf.set_font("Arial", style="B", size=8)
        pdf.cell(0, 5, safe(title), ln=1)
        pdf.set_fill_color(0, 98, 157)
        pdf.set_text_color(255, 255, 255)
        pdf.set_font("Arial", style="B", size=font)
        for head, width in zip(headers, widths):
            pdf.cell(width, 6, safe(head), border=1, align="C", fill=True)
        pdf.ln()
        pdf.set_font("Arial", size=font)
        pdf.set_text_color(35, 39, 45)
        for idx, row in enumerate(rows):
            if pdf.get_y() > 185:
                pdf.add_page()
                pdf.set_fill_color(15, 41, 74)
                pdf.rect(8, 8, 281, 12, style="F")
                pdf.set_xy(12, 11)
                pdf.set_text_color(255, 255, 255)
                pdf.set_font("Arial", style="B", size=8)
                pdf.cell(0, 5, safe("CHECK DAS BAIXAS SAP (FBL3N + FBL5N) — CONTINUAÇÃO"), ln=1)
                pdf.set_y(24)
                pdf.set_fill_color(0, 98, 157)
                pdf.set_text_color(255, 255, 255)
                pdf.set_font("Arial", style="B", size=font)
                for head, width in zip(headers, widths):
                    pdf.cell(width, 6, safe(head), border=1, align="C", fill=True)
                pdf.ln()
                pdf.set_font("Arial", size=font)
                pdf.set_text_color(35, 39, 45)
            pdf.set_fill_color(243, 245, 248)
            for value, width in zip(row, widths):
                pdf.cell(width, 5.5, safe(value)[:max(8, int(width * 1.5))], border=1, fill=(idx % 2 == 0))
            pdf.ln()

    resumo_band = [r for r in resultado.get("resumo_bandeiras", []) if r.get("Bandeira") != "TOTAL GERAL"]
    total_band = next((r for r in resultado.get("resumo_bandeiras", []) if r.get("Bandeira") == "TOTAL GERAL"), None)
    if total_band:
        resumo_band.append(total_band)
    rows_band = [[
        r.get("Bandeira", ""), r.get("Conta_FBL3N", ""), r.get("Cliente_FBL5N", ""),
        str(r.get("Parcelas_Adq", 0)), str(r.get("Parcelas_FBL3N", 0)), str(r.get("Parcelas_FBL5N", 0)),
        _fmt_brl(r.get("Valor_Adquirentes", 0)), _fmt_brl(r.get("Total_SAP", 0)), r.get("Status", ""),
    ] for r in resumo_band]
    add_table("FECHAMENTO POR BANDEIRA", [
        "Bandeira", "Conta 3N", "Cliente 5N", "Parc. Adq.", "Linhas 3N", "Linhas 5N", "Valor Adq.", "Total SAP", "Status",
    ], rows_band, [27, 23, 25, 20, 20, 20, 37, 37, 48], font=6.4)

    rows_acq = [[
        r.get("Adquirente", ""), r.get("Bandeira", ""), r.get("Conta_FBL3N", ""),
        str(r.get("Parcelas_Adq", 0)), str(r.get("Parcelas_SAP_Total", 0)),
        _fmt_brl(r.get("Valor_Adquirente", 0)), _fmt_brl(r.get("Total_SAP", 0)),
        _fmt_brl(r.get("Dif_SAP_Adq", 0)), r.get("Status", ""),
    ] for r in resultado.get("resumo_adq_bandeira", [])]
    add_table("CONSOLIDADO POR ADQUIRENTE E BANDEIRA", [
        "Adquirente", "Bandeira", "Conta 3N", "Parc. Adq.", "Linhas SAP", "Valor Adq.", "Total SAP", "Diferença", "Status",
    ], rows_acq, [31, 25, 24, 22, 22, 38, 38, 32, 45], font=6.3)
    return bytes(pdf.output(dest="S"))


def _assinatura_arquivos_check(periodo_inicio: str, periodo_fim: str, fbl3n, fbl5n, getnet, stone, pagarme) -> str:
    return gerar_token_execucao(
        periodo_inicio, periodo_fim,
        fbl3n.getvalue() if fbl3n else b"", fbl5n.getvalue() if fbl5n else b"",
        getnet.getvalue() if getnet else b"", stone.getvalue() if stone else b"",
        [f.getvalue() for f in (pagarme or [])],
    )


def render_pagina_validacao_baixa():
    exigir_etapa("validacao_sap")
    contexto = contexto_execucao()
    try:
        data_ref_salva = datetime.date.fromisoformat(str(contexto.get("check_baixas_data_ref") or contexto.get("data_ref") or "")[:10])
    except Exception:
        data_ref_salva = data_ultimo_domingo_concluido(hoje_sao_paulo())

    _render_sin_header(
        titulo="CHECK DAS BAIXAS SAP (FBL3N + FBL5N)",
        subtitulo=(
            "Conferência complementar dos lançamentos SAP nas contas do Razão (FBL3N) e nas contas de clientes (FBL5N), "
            "comparando as baixas registradas com os relatórios oficiais das adquirentes GetNet, Stone e Pagar.me Filiais."
        ),
    )
    renderizar_aviso_recuperacao()
    renderizar_resumo_operacional(
        "Selecione uma data de referência para identificar a semana. O portal recupera os relatórios SAP e das adquirentes "
        "utilizados nas etapas anteriores; se necessário, use Limpar tudo desta página para carregar os arquivos manualmente. "
        "Depois execute o cruzamento e gere os relatórios PDF e XLSX quando atingir 100% sem divergências."
    )
    renderizar_botao_instrucoes("validacao_sap")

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


    # O seletor é inicializado pelo período operacional global, mas a navegação
    # por semanas antigas permanece local e não altera o período compartilhado.
    _periodo_global_check = {}
    try:
        from historico_central import consultar_periodo_ativo_global
        _periodo_global_check = consultar_periodo_ativo_global() or {}
    except Exception:
        pass
    _data_ref_global_check = _periodo_global_check.get("data_ref") or _periodo_global_check.get("periodo_inicio")
    _data_ref_global_check_iso = str(_data_ref_global_check or "")[:10]
    _data_ref_local_check = st.session_state.get("check_baixas_data_ref")
    _data_ref_local_check_iso = _data_ref_local_check.isoformat() if hasattr(_data_ref_local_check, "isoformat") else str(_data_ref_local_check or "")[:10]
    _data_ref_global_check_vista = str(st.session_state.get("sin_check_periodo_global_seen") or "")[:10]
    if not st.session_state.get("sin_check_periodo_global_inicializado"):
        try:
            st.session_state["check_baixas_data_ref"] = datetime.date.fromisoformat(_data_ref_global_check_iso) if _data_ref_global_check_iso else data_ref_salva
        except Exception:
            st.session_state["check_baixas_data_ref"] = data_ref_salva
        st.session_state["sin_check_periodo_global_inicializado"] = True
    # A regra semanal é a mesma da Montagem: semanas de segunda a domingo, com primeira semana parcial.
    data_ref = st.date_input(
        "Data de referência da validação",
        value=st.session_state.get("check_baixas_data_ref", data_ref_salva),
        format="DD/MM/YYYY",
        key="check_baixas_data_ref",
        help="Escolha qualquer dia do mês desejado para consultar a semana correspondente. A consulta não altera o período operacional compartilhado.",
    )
    periodo_inicio, periodo_fim, semana_ref = periodo_semanal_mes(data_ref)
    periodo_inicio_txt = periodo_inicio.isoformat()
    periodo_fim_txt = periodo_fim.isoformat()
    periodo_key = f"{periodo_inicio_txt}_{periodo_fim_txt}"
    periodo_label = f"Semana {semana_ref} — {periodo_inicio:%d/%m/%Y} a {periodo_fim:%d/%m/%Y}"
    st.info(f"**Período selecionado:** {periodo_label}. A consulta recupera o conjunto de arquivos e o histórico exatos desta semana sem alterar o período operacional ativo.")

    # Fechamento semanal auditável: usuário e timestamp ficam no histórico central.
    fechamento_atual = None
    eventos_check = []
    evento_check_ok = False
    fechamento_ok = False
    try:
        from fechamento_central import consultar_fechamento_semanal, consultar_eventos_semana, registrar_fechamento_semanal
        fechamento_atual = consultar_fechamento_semanal(periodo_inicio, periodo_fim)
        eventos_check = consultar_eventos_semana(periodo_inicio, periodo_fim)
        ultimo_evento_check = next((
            ev for ev in reversed(eventos_check)
            if ev.get("etapa") == "validacao_sap"
            and ev.get("evento") == "check_baixas_sap_concluido"
        ), None)
        evento_check_ok = bool(ultimo_evento_check and ultimo_evento_check.get("status") == "conciliado_100")
        fechamento_ok = bool(fechamento_atual and fechamento_atual.get("status") == "fechamento_concluido")
        dados_fechamento_atual = fechamento_atual.get("dados") if fechamento_atual and isinstance(fechamento_atual.get("dados"), dict) else {}
        with st.container(border=True):
            st.markdown("#### Fechamento semanal")
            if fechamento_ok:
                st.success("✅ Fechamento Concluído")
                st.caption(
                    f"Registrado por **{dados_fechamento_atual.get('usuario_nome') or fechamento_atual.get('usuario') or 'usuário não identificado'}** "
                    f"({dados_fechamento_atual.get('usuario_email') or fechamento_atual.get('usuario') or ''}) • "
                    f"{fechamento_atual.get('criado_em') or dados_fechamento_atual.get('registrado_em') or 'data/hora não registrada'}"
                )
            else:
                st.warning("Fechamento Pendente")
                if fechamento_atual:
                    st.caption(
                        f"Última alteração: {dados_fechamento_atual.get('usuario_nome') or fechamento_atual.get('usuario') or 'usuário não identificado'} • "
                        f"{fechamento_atual.get('criado_em') or dados_fechamento_atual.get('registrado_em') or 'data/hora não registrada'}"
                    )
            close_a, close_b = st.columns(2, gap="small")
            with close_a:
                if st.button(
                    "✅ Fechamento Concluído", key=f"check_marcar_fechado_{periodo_key}",
                    type="primary", use_container_width=True,
                    disabled=(not bool(evento_check_ok)) or fechamento_ok,
                    help="Disponível somente após o Check das Baixas SAP ser confirmado em 100% sem divergências e enquanto a semana ainda não estiver encerrada.",
                ):
                    registro = registrar_fechamento_semanal(
                        data_inicio=periodo_inicio, data_fim=periodo_fim,
                        concluido=True, usuario=str(st.session_state.get("usuario_logado", "")),
                    )
                    st.success(f"Fechamento gravado para {periodo_label}.")
                    st.rerun()
            with close_b:
                if st.button(
                    "⏳ Fechamento Pendente", key=f"check_marcar_pendente_{periodo_key}",
                    use_container_width=True, disabled=fechamento_ok,
                ):
                    registrar_fechamento_semanal(
                        data_inicio=periodo_inicio, data_fim=periodo_fim,
                        concluido=False, usuario=str(st.session_state.get("usuario_logado", "")),
                    )
                    st.rerun()
            if not evento_check_ok:
                st.caption("Para marcar como concluído, primeiro recupere ou execute o Check das Baixas desta semana e confirme 100% sem divergências.")
    except Exception as exc_fechamento:
        st.warning(f"Não foi possível consultar/gravar o fechamento semanal no histórico central: {exc_fechamento}")

    if fechamento_ok:
        # Encerramento congela a semana para consulta; não permite reprocessar os arquivos do Check.
        st.markdown("#### Histórico do fechamento")
        eventos_historico_fechado = eventos_check or []
        if eventos_historico_fechado:
            st.dataframe(pd.DataFrame([{
                "Etapa": ev.get("etapa"), "Evento": ev.get("evento"), "Status": ev.get("status"),
                "Usuário": ev.get("usuario"), "Data/hora": ev.get("criado_em"), "Detalhe": ev.get("detalhe"),
            } for ev in eventos_historico_fechado]), use_container_width=True, hide_index=True)
        st.info("Esta semana está encerrada. O Check SAP permanece disponível somente para consulta; para corrigir ou reabrir, use o controle de fechamento e registre novamente a auditoria.")
        st.page_link("indicador_semanal.py", label="Ver histórico integrado e aprovações semanais", icon=":material/insights:")
        renderizar_rodape_sin("S.I.N. Implant System • Histórico do Check das Baixas SAP")
        return

    # Limpeza isolada: ativa upload manual apenas nesta página, sem apagar fontes anteriores.
    manual_mode = bool(st.session_state.get("validacao_sap_manual_mode", contexto.get("validacao_sap_manual_mode", False)))
    upload_generation = int(st.session_state.get("validacao_sap_upload_generation", contexto.get("validacao_sap_upload_generation", 0)) or 0)
    if not manual_mode:
        col_clear, _ = st.columns([1.8, 5.2])
        with col_clear:
            if st.button("🧹 Limpar tudo desta página", key="check_baixas_limpar_tudo", use_container_width=True):
                st.session_state["validacao_sap_manual_mode"] = True
                st.session_state["validacao_sap_upload_generation"] = upload_generation + 1
                for key in (
                    "vb_ultimo_resultado", "vb_stats_status", "vb_arquivos_info",
                    "check_baixas_sap_resultado_periodo", "check_baixas_sap_assinatura",
                    "check_baixas_sap_historico", "check_baixas_sap_relatorio_pdf", "check_baixas_sap_relatorio_xlsx",
                    "validacao_sap_overrides", "validacao_sap_decisoes",
                ):
                    st.session_state.pop(key, None)
                salvar_contexto_execucao({
                    "validacao_sap_manual_mode": True,
                    "validacao_sap_upload_generation": upload_generation + 1,
                })
                registrar_etapa(
                    "validacao_sap", False,
                    "Arquivos desta página foram limpos; aguardando nova validação do período selecionado.",
                    token=periodo_key, periodo=(periodo_inicio, periodo_fim),
                )
                st.rerun()
    else:
        col_auto, _ = st.columns([2.5, 4.5])
        with col_auto:
            if st.button("↩ Reutilizar arquivos das etapas anteriores", key="check_baixas_reutilizar_auto", use_container_width=True):
                st.session_state["validacao_sap_manual_mode"] = False
                st.session_state["validacao_sap_upload_generation"] = upload_generation + 1
                for key in (
                    "vb_ultimo_resultado", "vb_stats_status", "vb_arquivos_info",
                    "check_baixas_sap_resultado_periodo", "check_baixas_sap_assinatura",
                    "check_baixas_sap_historico", "check_baixas_sap_relatorio_pdf", "check_baixas_sap_relatorio_xlsx",
                ):
                    st.session_state.pop(key, None)
                salvar_contexto_execucao({
                    "validacao_sap_manual_mode": False,
                    "validacao_sap_upload_generation": upload_generation + 1,
                })
                st.rerun()

    # Mudou o período? Não mostrar o resultado de outra semana; carregar o histórico específico.
    periodo_anterior = st.session_state.get("check_baixas_sap_period_key")
    if periodo_anterior != periodo_key:
        for key in (
            "vb_ultimo_resultado", "vb_stats_status", "vb_arquivos_info",
            "check_baixas_sap_resultado_periodo", "check_baixas_sap_assinatura",
            "check_baixas_sap_historico", "check_baixas_sap_relatorio_pdf", "check_baixas_sap_relatorio_xlsx",
        ):
            st.session_state.pop(key, None)
        st.session_state["check_baixas_sap_period_key"] = periodo_key

    pacote_auto = {"arquivos": {"FBL3N": [], "FBL5N": [], "GetNet": [], "Stone": [], "Pagar.me": []}, "erro": "", "validacao_concluida": False, "validacao_token": "", "resultado_historico": None}
    if not manual_mode:
        cache_key = f"check_baixas_pacote_{periodo_key}"
        if st.session_state.get("check_baixas_pacote_cache_key") != cache_key:
            try:
                pacote_auto = recuperar_pacote_check_baixas_periodo(periodo_inicio_txt, periodo_fim_txt)
            except Exception as exc:
                pacote_auto["erro"] = str(exc)
            st.session_state[cache_key] = pacote_auto
            st.session_state["check_baixas_pacote_cache_key"] = cache_key
        else:
            pacote_auto = st.session_state.get(cache_key, pacote_auto)

        # Fallback da sessão ativa só é permitido quando a própria origem confirma
        # que os uploads correntes pertencem ao período selecionado. Isso impede
        # misturar os arquivos da semana atual com um histórico anterior.
        contexto_origem = contexto_execucao()
        origem_periodo_confirmada = bool(pacote_auto.get("arquivos_periodo_confirmado"))
        if not origem_periodo_confirmada:
            try:
                origem_periodo_confirmada = (
                    str(contexto_origem.get("periodo_inicio", "")) == periodo_inicio_txt
                    and str(contexto_origem.get("periodo_fim", "")) == periodo_fim_txt
                )
                if not origem_periodo_confirmada and contexto_origem.get("data_ref"):
                    data_origem = datetime.date.fromisoformat(str(contexto_origem.get("data_ref"))[:10])
                    ini_origem, fim_origem, _ = periodo_semanal_mes(data_origem)
                    origem_periodo_confirmada = ini_origem.isoformat() == periodo_inicio_txt and fim_origem.isoformat() == periodo_fim_txt
            except Exception:
                origem_periodo_confirmada = False
        pacote_auto["arquivos_periodo_confirmado"] = origem_periodo_confirmada

        def _arquivo_sessao(chaves, multiplo=False):
            for k in chaves:
                v = st.session_state.get(k)
                if v:
                    return list(v) if multiplo and isinstance(v, (list, tuple)) else ([v] if multiplo else v)
            return [] if multiplo else None

        arquivos_auto = pacote_auto.get("arquivos", {}) or {}
        if origem_periodo_confirmada:
            for grupo, chaves, multi in (
                ("FBL3N", ["fb75_fbl3n_export_upload", "vb_fbl3n_file"], False),
                ("FBL5N", ["vb_fbl5n_file"], False),
                ("GetNet", ["montagem_upload_getnet", "vb_getnet_file"], False),
                ("Stone", ["montagem_upload_stone", "vb_stone_file"], False),
                ("Pagar.me", ["montagem_upload_pagarme_filiais", "vb_pagarme_files"], True),
            ):
                if not arquivos_auto.get(grupo):
                    local = _arquivo_sessao(chaves, multiplo=multi)
                    if local:
                        arquivos_auto[grupo] = local if isinstance(local, list) else [local]
        pacote_auto["arquivos"] = arquivos_auto

    # Cada grupo mantém o mesmo conjunto de arquivos da execução histórica selecionada.
    if manual_mode:
        namespace = hashlib.sha256(f"{periodo_key}|{upload_generation}".encode("utf-8")).hexdigest()[:10]
        c1, c2 = st.columns(2, gap="large")
        with c1:
            st.markdown('<div class="sin-col-heading">1. Relatórios SAP (FBL3N + FBL5N)</div>', unsafe_allow_html=True)
            st.caption("Exportações SAP do mesmo período. FBL3N representa as contas do Razão; FBL5N representa as partidas dos clientes.")
            f_fbl3n = registrar_upload("validacao_sap", f"check_baixas_manual_fbl3n_{namespace}", st.file_uploader(
                "Exportação SAP FBL3N (.xlsx, .xls ou .csv)", type=["xlsx", "xls", "csv"],
                key=f"check_baixas_manual_fbl3n_{namespace}",
                help="Relatório da transação FBL3N, com as contas do Razão por bandeira, documento, referência, data e montante. Use o mesmo período escolhido no calendário.",
            ))
            f_fbl5n = registrar_upload("validacao_sap", f"check_baixas_manual_fbl5n_{namespace}", st.file_uploader(
                "Exportação SAP FBL5N (.xlsx, .xls ou .csv)", type=["xlsx", "xls", "csv"],
                key=f"check_baixas_manual_fbl5n_{namespace}",
                help="Relatório da transação FBL5N, com as partidas dos clientes por bandeira, número de autorização, data do documento e montante.",
            ))
        with c2:
            st.markdown('<div class="sin-col-heading">2. Relatórios das Adquirentes (GetNet, Stone e Pagar.me)</div>', unsafe_allow_html=True)
            st.caption("Relatórios oficiais utilizados na Montagem Relatório Semanal, correspondentes à mesma semana.")
            f_getnet = registrar_upload("validacao_sap", f"check_baixas_manual_getnet_{namespace}", st.file_uploader(
                "GetNet — CARTÕES (.xlsx)", type=["xlsx"], key=f"check_baixas_manual_getnet_{namespace}",
                help="Relatório oficial de vendas GetNet, com autorizações, bandeiras, datas, parcelas e valores.",
            ))
            f_stone = registrar_upload("validacao_sap", f"check_baixas_manual_stone_{namespace}", st.file_uploader(
                "Stone — Report (.xlsx)", type=["xlsx"], key=f"check_baixas_manual_stone_{namespace}",
                help="Relatório oficial Stone, com autorizações, bandeiras, datas, parcelas e valores.",
            ))
            f_pagarme = registrar_upload("validacao_sap", f"check_baixas_manual_pagarme_{namespace}", st.file_uploader(
                "Pagar.me Filiais (.csv)", type=["csv"], accept_multiple_files=True,
                key=f"check_baixas_manual_pagarme_{namespace}",
                help="Arquivos CSV das filiais Pagar.me do mesmo período, contendo autorizações, bandeiras, datas, parcelas e valores.",
            ), aceitar_multiplos=True) or []
    else:
        arquivos_auto = pacote_auto.get("arquivos", {}) or {}
        f_fbl3n = (arquivos_auto.get("FBL3N") or [None])[0]
        f_fbl5n = (arquivos_auto.get("FBL5N") or [None])[0]
        f_getnet = (arquivos_auto.get("GetNet") or [None])[0]
        f_stone = (arquivos_auto.get("Stone") or [None])[0]
        f_pagarme = arquivos_auto.get("Pagar.me") or []
        c1, c2 = st.columns(2, gap="large")
        with c1:
            st.markdown('<div class="sin-col-heading">1. Relatórios SAP (FBL3N + FBL5N)</div>', unsafe_allow_html=True)
            for label, arquivo in (("FBL3N", f_fbl3n), ("FBL5N", f_fbl5n)):
                help_text = (
                    "Exportação do Razão SAP (FBL3N), usada para conferir as contas contábeis por bandeira, documento, autorização e valor."
                    if label == "FBL3N" else
                    "Exportação de clientes SAP (FBL5N), usada para conferir as partidas dos clientes por bandeira, autorização, data e valor."
                )
                with st.container(border=True):
                    st.markdown(f"**{label}**  :information_source:")
                    st.caption(help_text)
                    if arquivo:
                        st.success(f"Recuperado automaticamente: {getattr(arquivo, 'name', label)}")
                    else:
                        st.warning(f"Arquivo {label} não localizado para {periodo_label}.")
        with c2:
            st.markdown('<div class="sin-col-heading">2. Relatórios das Adquirentes (GetNet, Stone e Pagar.me)</div>', unsafe_allow_html=True)
            for label, arquivos in (("GetNet", [f_getnet] if f_getnet else []), ("Stone", [f_stone] if f_stone else []), ("Pagar.me Filiais", f_pagarme)):
                with st.container(border=True):
                    st.markdown(f"**{label}**  :information_source:")
                    st.caption("Relatório oficial da adquirente utilizado na Montagem Relatório Semanal, para comparar autorizações, bandeiras, datas, parcelas e montantes.")
                    if arquivos:
                        st.success("Recuperado automaticamente: " + ", ".join(getattr(a, "name", "arquivo") for a in arquivos))
                    else:
                        st.info(f"Nenhum arquivo {label} localizado nesta execução/semana.")

    # Verifica se o pacote histórico tem um resultado salvo e se ele corresponde aos mesmos bytes.
    assinatura_arquivos = _assinatura_arquivos_check(periodo_inicio_txt, periodo_fim_txt, f_fbl3n, f_fbl5n, f_getnet, f_stone, f_pagarme)
    resultado_historico_carregado = False
    if not manual_mode and pacote_auto.get("resultado_historico"):
        try:
            _, conteudo_json = pacote_auto["resultado_historico"]
            snapshot = json.loads(conteudo_json.decode("utf-8"))
            periodo_snapshot_ok = (
                str(snapshot.get("periodo_inicio", "")) == periodo_inicio_txt
                and str(snapshot.get("periodo_fim", "")) == periodo_fim_txt
            )
            # O artefato está indexado pela chave exata do período e foi salvo junto da execução;
            # no modo automático, ele é a fonte de histórico mesmo que os uploads atuais do mesmo
            # registro já tenham sido substituídos por arquivos de outra semana.
            if periodo_snapshot_ok:
                st.session_state["vb_ultimo_resultado"] = snapshot.get("resultado")
                st.session_state["vb_stats_status"] = snapshot.get("stats_status", {})
                st.session_state["vb_arquivos_info"] = snapshot.get("arquivos_info", {})
                st.session_state["check_baixas_sap_resultado_periodo"] = periodo_key
                st.session_state["check_baixas_sap_assinatura"] = snapshot.get("assinatura_arquivos", assinatura_arquivos)
                st.session_state["check_baixas_sap_historico"] = True
                resultado_historico_carregado = True
            else:
                st.info("Há um registro histórico para esta semana, mas os arquivos disponíveis não correspondem à validação salva. Reexecute o cruzamento para confirmar o novo conjunto.")
        except Exception as exc:
            st.warning(f"Não foi possível abrir o resultado histórico salvo: {exc}")

    # Se a versão anterior registrou a etapa como concluída mas ainda não armazenava o resultado,
    # reprocessa os mesmos arquivos uma única vez para reconstruir a visualização histórica.
    reconstruir_historico = bool(
        not manual_mode and not resultado_historico_carregado
        and pacote_auto.get("validacao_concluida")
        and f_fbl3n and f_fbl5n and (f_getnet or f_stone or f_pagarme)
        and st.session_state.get("check_baixas_sap_reconstruido_periodo") != periodo_key
    )

    if not manual_mode:
        if pacote_auto.get("erro") and not any((f_fbl3n, f_fbl5n, f_getnet, f_stone, f_pagarme)):
            st.warning("Não foi possível consultar todas as execuções históricas no Supabase. " + str(pacote_auto.get("erro")))
        elif pacote_auto.get("execucao_id"):
            st.caption(f"Origem dos arquivos: execução histórica {pacote_auto.get('execucao_id')} • período {periodo_label}.")
        if pacote_auto.get("validacao_concluida") and (resultado_historico_carregado or reconstruir_historico):
            st.success("Validação anterior localizada para este período. O resultado será exibido como histórico, sem misturar arquivos de outras semanas.")

    snapshot_historico_disponivel = bool(not manual_mode and pacote_auto.get("resultado_historico"))
    origem_periodo_confirmada = bool(pacote_auto.get("arquivos_periodo_confirmado"))
    disponivel_sap = bool(f_fbl3n and f_fbl5n)
    disponivel_adq = bool(f_getnet or f_stone or f_pagarme)
    pode_validar = disponivel_sap and disponivel_adq and (manual_mode or origem_periodo_confirmada)
    if not manual_mode and not origem_periodo_confirmada and not snapshot_historico_disponivel:
        st.warning(
            "O portal localizou registros desta execução, mas não conseguiu confirmar que os uploads atuais pertencem à semana selecionada. "
            "Para evitar misturar períodos, clique em Limpar tudo desta página e carregue os relatórios da semana escolhida manualmente."
        )
    if not pode_validar:
        st.info("Para iniciar o cruzamento, disponibilize os dois relatórios SAP (FBL3N e FBL5N) e ao menos um relatório de adquirente. Use Limpar tudo desta página para fazer o upload manual.")

    c_btn, c_status = st.columns([2.2, 4.8], gap="medium")
    with c_btn:
        executar_agora = st.button(
            "Validar Baixas SAP (FBL3N + FBL5N × Adquirentes)",
            type="primary", key="check_baixas_btn_validar", disabled=not pode_validar or resultado_historico_carregado,
            use_container_width=True,
        )
    executar_agora = executar_agora or botao_retomar_etapa("validacao_sap") or consumir_reprocessamento("validacao_sap") or reconstruir_historico

    if executar_agora and pode_validar:
        iniciar_etapa("validacao_sap", f"Check das Baixas SAP iniciado para {periodo_label}.")
        with st.spinner("Recuperando e cruzando FBL3N, FBL5N e adquirentes para o período selecionado..."):
            try:
                df_fbl3n_raw = _ler_planilha_sap(f_fbl3n.getvalue(), f_fbl3n.name, keywords=["CONTA", "TEXTO", "MONTANTE", "REFERENCIA", "DATA"])
                df_fbl5n_raw = _ler_planilha_sap(f_fbl5n.getvalue(), f_fbl5n.name, keywords=["CLIENTE", "CONTA", "MONTANTE", "AUTORIZACAO", "DATA"])
                df_getnet_raw = (
                    _fast_read_excel_xml(f_getnet.getvalue(), sheet_name="CARTÕES", sheet_idx=1, header_row=8,
                                         auto_header_keywords=["AUTORIZACAO", "COMPROVANTE DE VENDAS", "VALOR BRUTO"])
                    if f_getnet else pd.DataFrame()
                )
                df_stone_raw = (
                    _fast_read_excel_xml(f_stone.getvalue(), sheet_name="Report", sheet_idx=1, header_row=1)
                    if f_stone else pd.DataFrame()
                )
                itens_adq, stats_status = _extrair_adquirentes(
                    df_getnet=df_getnet_raw, df_stone=df_stone_raw, pagarme_files=f_pagarme or [],
                )
                itens_3n = _extrair_fbl3n(df_fbl3n_raw)
                itens_5n = _extrair_fbl5n(df_fbl5n_raw)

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
                    raise ValueError("Nenhuma transação válida foi encontrada nos relatórios das adquirentes selecionados.")
                if not itens_3n and not itens_5n:
                    raise ValueError("Nenhum lançamento SAP foi encontrado nos relatórios FBL3N/FBL5N nas contas parametrizadas.")

                resultado = _executar_validacao_baixa(itens_adq, itens_3n, itens_5n)
                for div in resultado.get("divergencias", []):
                    auth_raw_id = _norm_text(div.get("Cod_Autorizacao", ""))
                    auth_id = "" if (not auth_raw_id or "SEM COD" in auth_raw_id) else _clean_auth(div.get("Cod_Autorizacao", ""))
                    div["__id"] = f"SAP|{div.get('Bandeira', '')}|{auth_id}"
                resultado["_workflow_run_token"] = gerar_token_execucao(
                    f_fbl3n.getvalue(), f_fbl5n.getvalue(),
                    f_getnet.getvalue() if f_getnet else b"", f_stone.getvalue() if f_stone else b"",
                    [fp.getvalue() for fp in (f_pagarme or [])], correcoes_sap,
                    periodo_inicio_txt, periodo_fim_txt,
                )
                resultado["_periodo_inicio"] = periodo_inicio_txt
                resultado["_periodo_fim"] = periodo_fim_txt
                arquivos_info = {
                    "FBL3N": f_fbl3n.name, "FBL5N": f_fbl5n.name,
                    "GetNet": f_getnet.name if f_getnet else "", "Stone": f_stone.name if f_stone else "",
                    "Pagar.me": ", ".join(fp.name for fp in f_pagarme) if f_pagarme else "",
                }
                st.session_state["vb_ultimo_resultado"] = resultado
                st.session_state["vb_stats_status"] = stats_status
                st.session_state["vb_arquivos_info"] = arquivos_info
                st.session_state["check_baixas_sap_resultado_periodo"] = periodo_key
                st.session_state["check_baixas_sap_assinatura"] = assinatura_arquivos
                st.session_state["check_baixas_sap_historico"] = bool(reconstruir_historico)
                st.session_state["check_baixas_sap_reconstruido_periodo"] = periodo_key if reconstruir_historico else st.session_state.get("check_baixas_sap_reconstruido_periodo")
                contexto_atualizado = contexto_execucao()
                periodos_salvos_atual = contexto_atualizado.get("check_baixas_periodos", {})
                periodos_salvos_atual = dict(periodos_salvos_atual) if isinstance(periodos_salvos_atual, dict) else {}
                registro_periodo_atual = dict(periodos_salvos_atual.get(periodo_key, {}) or {})
                registro_periodo_atual.update({
                    "data_ref": data_ref.isoformat(),
                    "periodo_inicio": periodo_inicio_txt,
                    "periodo_fim": periodo_fim_txt,
                    "semana_ref": int(semana_ref),
                    "workflow_token": resultado.get("_workflow_run_token", ""),
                    "validacao_concluida": bool(resultado.get("tudo_100_porcento")) and not resultado.get("divergencias"),
                })
                if manual_mode:
                    registro_periodo_atual["upload_keys"] = [
                        f"check_baixas_manual_fbl3n_{namespace}",
                        f"check_baixas_manual_fbl5n_{namespace}",
                        f"check_baixas_manual_getnet_{namespace}",
                        f"check_baixas_manual_stone_{namespace}",
                        f"check_baixas_manual_pagarme_{namespace}",
                    ]
                periodos_salvos_atual[periodo_key] = registro_periodo_atual
                salvar_contexto_execucao({"check_baixas_periodos": periodos_salvos_atual})
                snapshot = {
                    "schema": 1, "periodo_inicio": periodo_inicio_txt, "periodo_fim": periodo_fim_txt,
                    "assinatura_arquivos": assinatura_arquivos, "resultado": resultado,
                    "stats_status": stats_status, "arquivos_info": arquivos_info,
                }
                salvar_artefato(
                    "validacao_sap", f"check_baixas_sap_resultado_{periodo_inicio_txt}_{periodo_fim_txt}",
                    f"Check_Baixas_SAP_{periodo_inicio:%Y_%m}_Semana_{semana_ref}.json",
                    json.dumps(snapshot, ensure_ascii=False, default=str).encode("utf-8"), "application/json",
                )
                registrar_etapa(
                    "validacao_sap",
                    bool(resultado.get("tudo_100_porcento")) and len(resultado.get("divergencias", [])) == 0,
                    detalhe=(f"Check das Baixas SAP {periodo_label} concluído sem divergências." if resultado.get("tudo_100_porcento") else f"{len(resultado.get('divergencias', []))} divergência(s) identificada(s) no período {periodo_label}."),
                    token=resultado.get("_workflow_run_token"),
                    periodo=(periodo_inicio, periodo_fim),
                )
                st.session_state["check_baixas_sap_relatorio_pdf"] = None
                st.session_state["check_baixas_sap_relatorio_xlsx"] = None
            except Exception as exc:
                st.error(f"Não foi possível concluir o Check das Baixas SAP: {exc}")

    resultado = st.session_state.get("vb_ultimo_resultado")
    if resultado and st.session_state.get("check_baixas_sap_resultado_periodo") == periodo_key:
        tot = resultado.get("totais", {})
        stats_status = st.session_state.get("vb_stats_status", {})
        arquivos_info = st.session_state.get("vb_arquivos_info", {})
        usuario_atual = str(st.session_state.get("usuario_logado", "Não identificado"))
        if st.session_state.get("check_baixas_sap_historico"):
            st.info("📚 Resultado histórico desta semana recuperado dos arquivos e da validação anteriormente concluída.")
        if resultado.get("tudo_100_porcento") and not resultado.get("divergencias"):
            st.markdown(
                '<div class="sin-status-ok"><h3>✅ CHECK DAS BAIXAS SAP CONCLUÍDO — 100%</h3>'
                '<p>As adquirentes, FBL3N e FBL5N foram conciliadas conforme as regras contábeis S.I.N., sem divergências.</p></div>',
                unsafe_allow_html=True,
            )
        else:
            st.markdown(
                f'<div class="sin-status-warn"><h3>⚠️ {len(resultado.get("divergencias", []))} DIVERGÊNCIA(S) IDENTIFICADA(S)</h3>'
                f'<p>Revise os registros antes de liberar a Recalendarização. Diferença SAP × Adquirentes: {_fmt_brl(tot.get("dif_sap_adq", 0))}.</p></div>',
                unsafe_allow_html=True,
            )
        if stats_status:
            q_conf = stats_status.get("confirmadas", 0)
            q_canc = stats_status.get("canceladas", 0)
            q_ign = stats_status.get("ignoradas_outros_status", 0)
            st.info(f"Filtro de status das adquirentes: {q_conf} aprovadas/confirmadas + {q_canc} canceladas consideradas" + (f"; {q_ign} linha(s) de outros status ignoradas." if q_ign else "."))

        m1, m2, m3, m4, m5 = st.columns(5, gap="small")
        m1.metric("Autorizações (Adq. / SAP)", f"{tot.get('auth_adq', 0)} / {tot.get('auth_sap', 0)}", delta=f"FBL3N: {tot.get('auth_3n', 0)} | FBL5N: {tot.get('auth_5n', 0)}", delta_color="off")
        m2.metric("Parcelas (Adq. / SAP)", f"{tot.get('parc_adq', 0)} / {tot.get('parc_sap', 0)}", delta=f"FBL3N: {tot.get('parc_3n', 0)} | FBL5N: {tot.get('parc_5n', 0)}", delta_color="off")
        m3.metric("Total Adquirentes", _fmt_brl(tot.get("val_adq", 0)))
        m4.metric("Total FBL3N", _fmt_brl(tot.get("val_3n", 0)))
        m5.metric("Total SAP (3N + 5N)", _fmt_brl(tot.get("val_sap", 0)), delta=_fmt_brl(tot.get("dif_sap_adq", 0)), delta_color="off")

        tab_resumo, tab_ok, tab_div = st.tabs([
            "📊 Resumo por Bandeira e Adquirente",
            f"✅ Conciliados ({len(resultado.get('conciliados', []))})",
            f"⚠️ Divergências ({len(resultado.get('divergencias', []))})",
        ])
        with tab_resumo:
            st.markdown("#### Fechamento consolidado por bandeira")
            if resultado.get("resumo_bandeiras"):
                st.dataframe(pd.DataFrame(resultado["resumo_bandeiras"]), use_container_width=True, hide_index=True)
            if resultado.get("resumo_adq_bandeira"):
                st.markdown("#### Quebra por adquirente × bandeira")
                st.dataframe(pd.DataFrame(resultado["resumo_adq_bandeira"]), use_container_width=True, hide_index=True)
        with tab_ok:
            if resultado.get("conciliados"):
                st.dataframe(pd.DataFrame(resultado["conciliados"]), use_container_width=True, hide_index=True)
            else:
                st.info("Nenhuma autorização conciliada.")
        with tab_div:
            if resultado.get("divergencias"):
                df_div = pd.DataFrame(resultado["divergencias"])
                df_pendentes = renderizar_painel_tratamento(
                    df_div, chave_pagina="validacao_sap",
                    campos_corrigiveis=lambda row: [
                        "Autorização Adquirente", "Bandeira Adquirente", "Data da venda Adquirente",
                        "Valor da Adquirente", "Parcelas Adquirente", "Autorização FBL3N", "Bandeira FBL3N",
                        "Data Documento FBL3N", "Valor FBL3N", "Texto Adquirente FBL3N",
                        "Autorização FBL5N", "Bandeira FBL5N", "Data Documento FBL5N", "Valor FBL5N",
                    ] if (_clean_auth(row.get("Cod_Autorizacao", "")) and "SEM COD" not in _norm_text(row.get("Cod_Autorizacao", ""))) else [],
                    colunas_resumo=["Bandeira", "Cod_Autorizacao", "Base_SAP", "Motivo_Divergencia"],
                )
                if df_pendentes.empty:
                    st.success("Todas as divergências foram justificadas e retiradas das pendências. Reprocesse para confirmar o resultado final.")
                else:
                    st.dataframe(df_pendentes.drop(columns=[c for c in df_pendentes.columns if c.startswith("__")], errors="ignore"), use_container_width=True, hide_index=True)
            else:
                st.success("Nenhuma divergência encontrada. FBL3N, FBL5N e adquirentes estão conciliados.")

        sap_100 = bool(resultado.get("tudo_100_porcento")) and len(resultado.get("divergencias", [])) == 0
        if sap_100:
            try:
                from historico_central import registrar_evento_etapa
                registrar_evento_etapa(
                    etapa="validacao_sap", evento="check_baixas_sap_concluido", status="conciliado_100",
                    data_inicio=periodo_inicio, data_fim=periodo_fim,
                    run_token=str(resultado.get("_workflow_run_token") or periodo_key),
                    usuario=str(st.session_state.get("usuario_logado", "")),
                    detalhe=f"Check das Baixas SAP {periodo_label} concluído sem divergências.",
                    dados={"totais": resultado.get("totais", {}), "divergencias": 0},
                )
            except Exception as exc_historico:
                st.caption(f"Histórico central Check SAP não atualizado: {exc_historico}")
            st.success("✅ Validação SAP concluída em 100%. A próxima etapa — Recalendarização — está liberada.")
            st.markdown("### Relatórios do Check das Baixas SAP")
            if st.button("📊 Gerar Relatório (PDF + XLSX)", type="primary", key=f"check_baixas_gerar_relatorio_{periodo_key}"):
                try:
                    user_safe = usuario_atual
                    periodo_texto = periodo_label
                    pdf_bytes = _gerar_pdf_check_baixas(resultado, user_safe, periodo_texto)
                    xlsx_bytes = _gerar_xlsx_check_baixas(resultado, user_safe, periodo_texto)
                    st.session_state["check_baixas_sap_relatorio_pdf"] = pdf_bytes
                    st.session_state["check_baixas_sap_relatorio_xlsx"] = xlsx_bytes
                    try:
                        salvar_artefato(
                            "validacao_sap", f"check_baixas_sap_pdf_{periodo_inicio_txt}_{periodo_fim_txt}",
                            f"Check_Baixas_SAP_{periodo_inicio_txt}_a_{periodo_fim_txt}.pdf",
                            pdf_bytes, "application/pdf",
                        )
                        salvar_artefato(
                            "validacao_sap", f"check_baixas_sap_xlsx_{periodo_inicio_txt}_{periodo_fim_txt}",
                            f"Check_Baixas_SAP_{periodo_inicio_txt}_a_{periodo_fim_txt}.xlsx",
                            xlsx_bytes, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        )
                    except Exception as exc_salvar_relatorios:
                        st.caption(f"Relatórios gerados, mas não foi possível guardar cópia histórica: {exc_salvar_relatorios}")
                except Exception as exc:
                    st.error(f"Falha ao gerar os relatórios: {exc}")
            pdf_bytes = st.session_state.get("check_baixas_sap_relatorio_pdf")
            xlsx_bytes = st.session_state.get("check_baixas_sap_relatorio_xlsx")
            if pdf_bytes and xlsx_bytes:
                dl1, dl2 = st.columns(2)
                with dl1:
                    st.download_button("📄 Baixar relatório PDF S.I.N.", data=pdf_bytes, file_name=f"Check_Baixas_SAP_{periodo_inicio:%Y_%m}_Semana_{semana_ref}.pdf", mime="application/pdf", key=f"check_baixas_dl_pdf_{periodo_key}", use_container_width=True)
                with dl2:
                    st.download_button("📊 Baixar relatório Excel (.xlsx)", data=xlsx_bytes, file_name=f"Check_Baixas_SAP_{periodo_inicio:%Y_%m}_Semana_{semana_ref}.xlsx", mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", key=f"check_baixas_dl_xlsx_{periodo_key}", use_container_width=True)
        else:
            try:
                from historico_central import registrar_evento_etapa
                registrar_evento_etapa(
                    etapa="validacao_sap", evento="check_baixas_sap_concluido", status="com_divergencias",
                    data_inicio=periodo_inicio, data_fim=periodo_fim,
                    run_token=str(resultado.get("_workflow_run_token") or periodo_key),
                    usuario=str(st.session_state.get("usuario_logado", "")),
                    detalhe=f"Check das Baixas SAP {periodo_label} concluído com divergências.",
                    dados={"totais": resultado.get("totais", {}), "divergencias": len(resultado.get("divergencias", []))},
                )
            except Exception as exc_historico:
                st.caption(f"Histórico central Check SAP não atualizado: {exc_historico}")
            st.warning("A validação desta semana permanece registrada com divergências. A navegação do portal continua disponível para consulta e correção.")

    elif pode_validar and resultado_historico_carregado:
        st.success("Histórico desta semana carregado. Os indicadores e relatórios estão disponíveis acima.")
    elif pode_validar and not resultado:
        st.caption("Arquivos disponíveis. Clique em Validar Baixas SAP para iniciar o cruzamento do período selecionado.")

    renderizar_rodape_sin("S.I.N. Implant System • Contas a Receber • Check das Baixas SAP (FBL3N + FBL5N)")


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
