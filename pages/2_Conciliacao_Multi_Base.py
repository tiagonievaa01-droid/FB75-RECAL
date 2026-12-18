import os
import io
import re
import math
import inspect
import hashlib
import zipfile
import unicodedata
import datetime
from decimal import Decimal
import xml.etree.ElementTree as ET
import pandas as pd
import streamlit as st
from instrucoes_uso import renderizar_botao_instrucoes
from auth_supabase import verificar_autenticacao, renderizar_controle_usuario_sidebar
from tema_sin import aplicar_tema_sin, renderizar_cabecalho_sin, renderizar_logo_sidebar, renderizar_rodape_sin
from tratamento_divergencias import renderizar_resumo_operacional, renderizar_painel_tratamento, obter_correcoes, obter_campos_correcao, consumir_reprocessamento, ids_justificados
from fluxo_sequencial import exigir_etapa, registrar_etapa, gerar_token_execucao
from recuperacao_execucao import (
    registrar_upload, iniciar_etapa, salvar_artefato, renderizar_aviso_recuperacao,
    recuperar_upload_artefato, botao_retomar_etapa, contexto_execucao,
)

try:
    st.set_page_config(
        page_title="Conciliação Multi-Base — S.I.N.",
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
    "azul_hover": "#004D7A",
    "laranja": "#ED8C00",
    "vermelho": "#C20019",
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
</style>
"""


def _render_sin_header(titulo: str, subtitulo: str):
    renderizar_cabecalho_sin(
        titulo=titulo,
        subtitulo=subtitulo,
        badge="S.I.N. Implant System • Contas a Receber",
        mostrar_stepper=False,
    )


# ==============================================================================
# UTILITÁRIOS DE LEITURA E NORMALIZAÇÃO (EQUALS × XLSM × ADQUIRENTES)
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
    s = _safe_str(v)
    if not s:
        return ""
    s_sci = s.replace(",", ".")
    if re.fullmatch(r"[+-]?\d+(?:\.\d+)?[eE][+-]?\d+", s_sci):
        try:
            s = f"{int(Decimal(s_sci))}"
        except Exception:
            pass
    elif s.endswith(".0") or s.endswith(",0"):
        s = s[:-2]
    return re.sub(r"\D", "", s)


def _clean_auth(v) -> str:
    """Normaliza código de autorização removendo zeros à esquerda em números e em prefixos antes de letras."""
    s = _safe_str(v)
    if not s:
        return ""
    if s.endswith(".0"):
        s = s[:-2]
    s = re.sub(r"\s+", "", s).upper()
    stripped = s.lstrip("0")
    return stripped if stripped else "0"


def _auth_match(a: str, b: str) -> bool:
    na = _clean_auth(a)
    nb = _clean_auth(b)
    if not na or not nb:
        return False
    if na == nb:
        return True
    na_alnum = re.sub(r"[^A-Z0-9]", "", na).lstrip("0")
    nb_alnum = re.sub(r"[^A-Z0-9]", "", nb).lstrip("0")
    return bool(na_alnum and nb_alnum and na_alnum == nb_alnum)


def _parse_brl_float(v) -> float:
    if v is None:
        return 0.0
    if isinstance(v, (int, float)):
        val = float(v)
        return 0.0 if (math.isnan(val) or math.isinf(val)) else val
    s = _safe_str(v).replace("R$", "").replace(" ", "")
    if not s or s == "-":
        return 0.0
    if "," in s and "." in s:
        s = s.replace(".", "").replace(",", ".") if s.rfind(",") > s.rfind(".") else s.replace(",", "")
    elif "," in s:
        s = s.replace(",", ".")
    try:
        val = float(s)
        return 0.0 if (math.isnan(val) or math.isinf(val)) else val
    except Exception:
        return 0.0


def _parse_int_safe(v, default: int = 1) -> int:
    if v is None:
        return default
    if isinstance(v, (int, float)):
        val = float(v)
        if math.isnan(val) or math.isinf(val):
            return default
        return max(1, int(val))
    s = _safe_str(v)
    if not s or s == "-":
        return default
    try:
        val = float(s.replace(",", "."))
        if math.isnan(val) or math.isinf(val):
            return default
        return max(1, int(val))
    except Exception:
        digits = re.sub(r"\D", "", s)
        return max(1, int(digits)) if digits else default


def _format_date_br(v, default_str: str = "") -> str:
    if v is None:
        return default_str
    if isinstance(v, (datetime.datetime, datetime.date, pd.Timestamp)):
        return v.strftime("%d/%m/%Y")

    s = _safe_str(v)
    if not s:
        return default_str

    if re.fullmatch(r"\d{5}(?:\.\d+)?", s):
        try:
            serial_days = float(s)
            if 30000 <= serial_days <= 80000:
                dt = datetime.datetime(1899, 12, 30) + datetime.timedelta(days=serial_days)
                return dt.strftime("%d/%m/%Y")
        except Exception:
            pass

    m_iso = re.match(r"^(\d{4})[-/](\d{1,2})[-/](\d{1,2})", s)
    if m_iso:
        ano, mes, dia = int(m_iso.group(1)), int(m_iso.group(2)), int(m_iso.group(3))
        if 1 <= mes <= 12 and 1 <= dia <= 31:
            return f"{dia:02d}/{mes:02d}/{ano:04d}"

    m_br = re.match(r"^(\d{1,2})[-/.](\d{1,2})[-/.](\d{4})", s)
    if m_br:
        dia, mes, ano = int(m_br.group(1)), int(m_br.group(2)), int(m_br.group(3))
        if 1 <= mes <= 12 and 1 <= dia <= 31:
            return f"{dia:02d}/{mes:02d}/{ano:04d}"

    m_short = re.match(r"^(\d{1,2})[-/.](\d{1,2})[-/.](\d{2})(?:\s|T|$)", s)
    if m_short:
        dia, mes, ano2 = int(m_short.group(1)), int(m_short.group(2)), int(m_short.group(3))
        if 1 <= mes <= 12 and 1 <= dia <= 31:
            return f"{dia:02d}/{mes:02d}/{2000 + ano2:04d}"

    try:
        dt = pd.to_datetime(s, dayfirst=True, errors="coerce")
        if pd.notna(dt):
            return dt.strftime("%d/%m/%Y")
    except Exception:
        pass
    return default_str


def _norm_brand(b) -> str:
    bn = _norm_text(b)
    if "MASTER" in bn or "MAESTRO" in bn:
        return "Master"
    if "VISA" in bn:
        return "Visa"
    if "ELO" in bn:
        return "Elo"
    if "AMEX" in bn or "AMERICAN" in bn:
        return "Amex"
    if "HIPER" in bn:
        return "Hiper"
    if "DINERS" in bn:
        return "Diners"
    raw = _safe_str(b)
    return raw.title() if raw else "Outro"


def _norm_adquirente(acq) -> str:
    an = _norm_text(acq)
    if not an:
        return ""
    if "GET" in an:
        return "GetNet"
    if "STONE" in an:
        return "Stone"
    if "PAGAR" in an:
        return "Pagarme"
    if "PAYGO" in an:
        return "PayGo"
    return _safe_str(acq).title()


def _classify_status(raw_status) -> str:
    st_norm = _norm_text(raw_status)
    if not st_norm:
        return "Confirmada"
    if any(k in st_norm for k in ("NEGAD", "RECUS", "DECLIN", "PENDENT", "FALH", "ERRO")):
        return ""
    if any(k in st_norm for k in ("CANCEL", "REFUND", "ESTORN", "CHARGEBACK", "DESFEIT")):
        return "Cancelada"
    if any(k in st_norm for k in ("CONFIRM", "APROV", "TRANSACAO EXECUTADA COM SUCESSO", "PAID", "AUTHORIZ", "LIQUID", "CONCILI")):
        return "Confirmada"
    return "Confirmada"


def _get_row_val(row, *candidates, contains_keywords=None) -> str:
    for c in candidates:
        if c in row.index:
            val = _safe_str(row.get(c))
            if val != "":
                return val
    norm_map = {_norm_text(col): col for col in row.index}
    for c in candidates:
        nc = _norm_text(c)
        if nc in norm_map:
            val = _safe_str(row.get(norm_map[nc]))
            if val != "":
                return val
    if contains_keywords:
        for norm_col, orig_col in norm_map.items():
            if all(kw in norm_col for kw in contains_keywords):
                val = _safe_str(row.get(orig_col))
                if val != "":
                    return val
    return ""


def _extract_card(row) -> str:
    direct_card = _get_row_val(
        row,
        "CARTAO",
        "CARTÃO",
        "NÚMERO DO CARTÃO",
        "NUMERO DO CARTAO",
        "Nº DO CARTÃO",
        "N DO CARTAO",
        "Card_Number",
        "Card Number",
        "Masked_Card_Number",
        "Numero Cartao",
        contains_keywords=["CARTAO"],
    )
    if not direct_card:
        direct_card = _get_row_val(row, contains_keywords=["CARD", "NUMBER"])
    if not direct_card:
        direct_card = _get_row_val(row, contains_keywords=["MASKED"])

    p6 = _clean_digits(
        _get_row_val(
            row,
            "Card_First_Six_Digits",
            "First_Six_Digits",
            "BIN",
            "Primeiros 6 dígitos",
            contains_keywords=["FIRST", "SIX"],
        )
    )
    p4 = _clean_digits(
        _get_row_val(
            row,
            "Card_Last_Four_Digits",
            "Last_Four_Digits",
            "Final do cartão",
            "Últimos 4 dígitos",
            contains_keywords=["LAST", "FOUR"],
        )
    )
    if p6 and p4:
        return f"{p6}******{p4}"
    if direct_card:
        dc = _safe_str(direct_card)
        digs = _clean_digits(dc)
        if "*" in dc or "X" in dc.upper():
            return dc
        if len(digs) == 4:
            return f"{p6}******{digs}" if p6 else f"******{digs}"
        if len(digs) >= 10:
            return f"{digs[:6]}******{digs[-4:]}"
        return dc
    if p4:
        return f"******{p4}"
    return ""


def _cards_match(card_a: str, card_b: str) -> bool:
    da = _clean_digits(card_a)
    db = _clean_digits(card_b)
    if not da or not db:
        return True
    if da == db:
        return True
    if len(da) >= 4 and len(db) >= 4 and da[-4:] == db[-4:]:
        if len(da) >= 8 and len(db) >= 8:
            return da[:4] == db[:4]
        return True
    return False


def _nsu_match(eq: dict, alvo: dict) -> bool:
    """Confirma NSU usando os mesmos critérios já utilizados na busca do registro."""
    nsu_principais = eq.get("nsus_equals") or ([eq.get("nsu", "")] if eq.get("nsu") else [])
    nsus_alvo = [alvo.get("nsu", ""), alvo.get("nsu_alt", "")]

    for nsu_eq in nsu_principais:
        if not nsu_eq:
            continue
        nsu_eq = _clean_digits(nsu_eq)
        nsu_eq_sem_zero = nsu_eq.lstrip("0")
        for nsu_alvo in nsus_alvo:
            nsu_alvo = _clean_digits(nsu_alvo)
            if not nsu_alvo:
                continue
            if nsu_alvo == nsu_eq or (
                nsu_eq_sem_zero and nsu_alvo.lstrip("0") == nsu_eq_sem_zero
            ):
                return True
            if len(nsu_alvo) >= 6 and len(nsu_eq) >= 6 and (
                nsu_alvo.startswith(nsu_eq[:10]) or nsu_eq.startswith(nsu_alvo[:10])
            ):
                return True
    return False


def _autorizacao_match_par(eq: dict, alvo: dict) -> bool:
    """Confirma a autorização entre Equals e a linha localizada na base de destino."""
    auth_eq = eq.get("auth", "")
    auth_alvo = [alvo.get("auth", ""), alvo.get("cod_autorizacao", ""), alvo.get("pedidos", "")]
    return bool(auth_eq and any(_auth_match(auth_eq, auth) for auth in auth_alvo if auth))


def _detect_csv_format(file_bytes: bytes):
    for enc in ("utf-8-sig", "cp1252", "latin1"):
        try:
            sample = file_bytes[:8192].decode(enc)
            first_line = next((ln for ln in sample.splitlines() if ln.strip()), "")
            sep = ";" if first_line.count(";") >= first_line.count(",") else ","
            return enc, sep
        except Exception:
            continue
    return "utf-8-sig", ";"


def _read_csv_preserve(file_bytes: bytes):
    enc, sep = _detect_csv_format(file_bytes)
    try:
        df = pd.read_csv(io.BytesIO(file_bytes), sep=sep, dtype=str, keep_default_na=False, encoding=enc)
        return df, enc, sep
    except Exception:
        for e_alt in ("utf-8-sig", "cp1252", "latin1"):
            try:
                df = pd.read_csv(io.BytesIO(file_bytes), sep=None, engine="python", dtype=str, keep_default_na=False, encoding=e_alt)
                return df, e_alt, ";"
            except Exception:
                continue
    return pd.DataFrame(), "utf-8-sig", ";"


def _fast_read_excel_xml(
    file_bytes: bytes,
    sheet_name: str = None,
    sheet_idx: int = 1,
    header_row: int = 1,
    auto_header_keywords: list = None,
) -> pd.DataFrame:
    with zipfile.ZipFile(io.BytesIO(file_bytes), "r") as z:
        shared = []
        if "xl/sharedStrings.xml" in z.namelist():
            with z.open("xl/sharedStrings.xml") as f:
                ctx = ET.iterparse(f, events=("start", "end"))
                _, root = next(ctx)
                for ev, el in ctx:
                    if ev == "end" and el.tag.endswith("}si"):
                        shared.append("".join(t.text or "" for t in el.iter() if t.tag.endswith("}t")))
                        root.clear()

        sheet_target = f"xl/worksheets/sheet{sheet_idx}.xml"
        if sheet_name:
            wb_xml = ET.fromstring(z.read("xl/workbook.xml"))
            rels_xml = ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))
            rid_map = {rel.attrib["Id"]: rel.attrib["Target"] for rel in rels_xml}
            for el in wb_xml.iter():
                if el.tag.endswith("}sheet") and _norm_text(el.attrib.get("name")) == _norm_text(sheet_name):
                    rid = el.attrib.get("{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id")
                    t = rid_map[rid].lstrip("/")
                    sheet_target = t if t.startswith("xl/") else "xl/" + t
                    break

        all_rows = []
        max_col = 0
        with z.open(sheet_target) as f:
            ctx = ET.iterparse(f, events=("start", "end"))
            _, root = next(ctx)
            cur_row = {}
            seq_idx = 0
            for ev, el in ctx:
                if ev == "end" and el.tag.endswith("}c"):
                    seq_idx += 1
                    ref = el.attrib.get("r", "")
                    col_str = "".join(ch for ch in ref if ch.isalpha())
                    if col_str:
                        col_idx = 0
                        for ch in col_str:
                            col_idx = col_idx * 26 + (ord(ch) - 64)
                    else:
                        col_idx = seq_idx
                    if col_idx > max_col:
                        max_col = col_idx
                    t = el.attrib.get("t", "")
                    v_el = next((ch for ch in el if ch.tag.endswith("}v")), None)
                    is_el = next((ch for ch in el if ch.tag.endswith("}is")), None)
                    val = None
                    if t == "s" and v_el is not None and v_el.text is not None:
                        val = shared[int(v_el.text)]
                    elif t == "inlineStr" and is_el is not None:
                        val = "".join(x.text or "" for x in is_el.iter() if x.tag.endswith("}t"))
                    elif v_el is not None and v_el.text is not None:
                        val = v_el.text
                    elif is_el is not None:
                        val = "".join(x.text or "" for x in is_el.iter() if x.tag.endswith("}t"))
                    cur_row[col_idx] = val
                elif ev == "end" and el.tag.endswith("}row"):
                    r_num = _parse_int_safe(el.attrib.get("r"), len(all_rows) + 1)
                    if cur_row:
                        all_rows.append((r_num, dict(cur_row)))
                    cur_row = {}
                    seq_idx = 0
                    root.clear()

    if not all_rows:
        return pd.DataFrame()

    resolved_header_row = header_row
    if auto_header_keywords:
        for r_num, r_dict in all_rows[:35]:
            row_joined = " | ".join(_norm_text(v) for v in r_dict.values() if _safe_str(v))
            if any(kw in row_joined for kw in auto_header_keywords):
                resolved_header_row = r_num
                break

    header_vals = None
    records = []
    for r_num, r_dict in all_rows:
        if r_num < resolved_header_row:
            continue
        if r_num == resolved_header_row:
            header_vals = [_safe_str(r_dict.get(c, None)) or f"col_{c - 1}" for c in range(1, max_col + 1)]
            continue
        if header_vals is not None:
            records.append([r_dict.get(c, None) for c in range(1, max_col + 1)])

    if header_vals is None or not records:
        return pd.DataFrame()
    return pd.DataFrame(records, columns=header_vals)


# ==============================================================================
# MOTOR DE EXTRAÇÃO E VALIDAÇÃO CRUZADA (EQUALS × XLSM × ADQUIRENTES)
# ==============================================================================
def _extrair_transacoes_equals(df_eq: pd.DataFrame, nome_arquivo: str) -> list:
    """Extrai linhas da Equals e agrupa por Código de Autorização somando Valor e consolidando Parcelas."""
    linhas_raw = []
    if df_eq is None or df_eq.empty:
        return linhas_raw

    for idx, r in df_eq.iterrows():
        st_raw = _get_row_val(
            r,
            "STATUS",
            "SITUACAO",
            "SITUAÇÃO",
            "STATUS TRANSACAO",
            "STATUS DA TRANSACAO",
            contains_keywords=["STATUS"],
        )
        st_class = _classify_status(st_raw)
        if not st_class:
            continue

        auth = _clean_auth(
            _get_row_val(
                r,
                "CODIGO DE AUTORIZACAO",
                "CÓDIGO DE AUTORIZAÇÃO",
                "COD. AUTORIZACAO",
                "COD. AUTORIZAÇÃO",
                "COD AUTORIZACAO",
                "AUTORIZACAO",
                "AUTORIZAÇÃO",
                "NUMERO DE AUTORIZACAO",
                "NÚMERO DE AUTORIZAÇÃO",
                "AUT",
                contains_keywords=["AUTORIZ"],
            )
        )
        nsu = _clean_digits(
            _get_row_val(
                r,
                "NSU",
                "NSU HOST",
                "NSU/TID",
                "CV",
                "COMPROVANTE",
                "COMPROVANTE DE VENDA",
                "NUMERO DO COMPROVANTE",
                contains_keywords=["NSU"],
            )
        )
        if not nsu:
            nsu = _clean_digits(_get_row_val(r, contains_keywords=["COMPROVANTE"]))

        dt_venda = _format_date_br(
            _get_row_val(
                r,
                "DATA DA VENDA",
                "DATA VENDA",
                "DATA TRANSACAO",
                "DATA DA TRANSACAO",
                "DATA/HORA DA VENDA",
                "DATA",
                contains_keywords=["DATA"],
            ),
            "",
        )
        valor = round(
            abs(
                _parse_brl_float(
                    _get_row_val(
                        r,
                        "VALOR BRUTO",
                        "VALOR",
                        "VALOR VENDA",
                        "VALOR DA VENDA",
                        "VALOR TOTAL",
                        contains_keywords=["VALOR"],
                    )
                )
            ),
            2,
        )
        bandeira = _norm_brand(
            _get_row_val(r, "BANDEIRA", "PRODUTO", "ARRANJO", contains_keywords=["BANDEIRA"])
        )
        parcelas = _parse_int_safe(
            _get_row_val(
                r,
                "PARCELAS",
                "QTD PARCELAS",
                "QTD. PARCELAS",
                "TOTAL PARCELAS",
                "NUMERO DE PARCELAS",
                "N DE PARCELAS",
                contains_keywords=["PARCELA"],
            ),
            default=1,
        )
        cartao = _extract_card(r)
        adq = _norm_adquirente(
            _get_row_val(r, "ADQUIRENTE", "OPERADORA", "REDE ADQUIRENTE", contains_keywords=["ADQUIRENTE"])
            or _get_row_val(r, contains_keywords=["OPERADORA"])
        )

        if not auth and not nsu and valor <= 0:
            continue

        linhas_raw.append({
            "__id": f"EQUALS|{nome_arquivo}|{idx + 2}",
            "origem_arquivo": nome_arquivo,
            "linha": idx + 2,
            "adquirente": adq,
            "data_venda": dt_venda,
            "auth": auth,
            "nsu": nsu,
            "bandeira": bandeira,
            "parcelas": parcelas,
            "valor": valor,
            "cartao": cartao,
            "status": st_class,
        })

    agrupados = {}
    sem_auth = []

    for item in linhas_raw:
        if not item["auth"]:
            sem_auth.append({
                **item,
                "qtd_linhas_equals": 1,
                "linhas_origem": [item["linha"]],
                "nsus_equals": [item["nsu"]] if item["nsu"] else [],
            })
            continue

        chave_grp = item["auth"]
        if chave_grp not in agrupados:
            agrupados[chave_grp] = {
                "__id": item.get("__id", ""),
                "origem_arquivo": item["origem_arquivo"],
                "linha": item["linha"],
                "linhas_origem": [item["linha"]],
                "qtd_linhas_equals": 1,
                "adquirente": item["adquirente"],
                "data_venda": item["data_venda"],
                "auth": item["auth"],
                "nsu": item["nsu"],
                "nsus_equals": [item["nsu"]] if item["nsu"] else [],
                "bandeira": item["bandeira"],
                "parcelas": item["parcelas"],
                "valor": item["valor"],
                "cartao": item["cartao"],
                "status": item["status"],
            }
        else:
            grp = agrupados[chave_grp]
            grp["qtd_linhas_equals"] += 1
            grp["linhas_origem"].append(item["linha"])
            grp["valor"] = round(grp["valor"] + item["valor"], 2)
            if item["parcelas"] > grp["parcelas"]:
                grp["parcelas"] = item["parcelas"]
            elif grp["qtd_linhas_equals"] > 1 and item["parcelas"] == 1 and grp["parcelas"] == 1:
                grp["parcelas"] = grp["qtd_linhas_equals"]
            if not grp["nsu"] and item["nsu"]:
                grp["nsu"] = item["nsu"]
            if item["nsu"] and item["nsu"] not in grp["nsus_equals"]:
                grp["nsus_equals"].append(item["nsu"])
            if not grp["data_venda"] and item["data_venda"]:
                grp["data_venda"] = item["data_venda"]
            if not grp["cartao"] and item["cartao"]:
                grp["cartao"] = item["cartao"]
            if grp["bandeira"] == "Outro" and item["bandeira"] != "Outro":
                grp["bandeira"] = item["bandeira"]
            if not grp["adquirente"] and item["adquirente"]:
                grp["adquirente"] = item["adquirente"]
            if item["origem_arquivo"] not in grp["origem_arquivo"]:
                grp["origem_arquivo"] = f"{grp['origem_arquivo']}, {item['origem_arquivo']}"

    return list(agrupados.values()) + sem_auth


def _extrair_transacoes_xlsm(df_xlsm: pd.DataFrame) -> list:
    """Lê colunas Pedidos, Cod. Autorização, Bandeira, Valor e Parcelas do .XLSM."""
    itens = []
    if df_xlsm is None or df_xlsm.empty:
        return itens

    for idx, r in df_xlsm.iterrows():
        # A página Equals deve considerar exclusivamente a coluna Status = Creditar.
        # Não usar STATUS TRANSACAO como substituto: a planilha pode conter outros status.
        status_credito = _norm_text(_get_row_val(r, "STATUS"))
        if status_credito != "CREDITAR":
            continue

        pedidos = _clean_auth(_get_row_val(r, "PEDIDOS", "PEDIDO", contains_keywords=["PEDIDO"]))
        cod_aut = _clean_auth(
            _get_row_val(
                r,
                "COD. AUTORIZAÇÃO",
                "COD. AUTORIZACAO",
                "COD AUTORIZACAO",
                "CÓDIGO DE AUTORIZAÇÃO",
                "CODIGO DE AUTORIZACAO",
                "AUTORIZACAO",
                "AUTORIZAÇÃO",
                contains_keywords=["AUTORIZ"],
            )
        )
        auth = cod_aut or pedidos

        nsu1 = _clean_digits(_get_row_val(r, "REF. HOST", "REF HOST"))
        nsu2 = _clean_digits(_get_row_val(r, "REF. HOST2", "REF HOST2"))
        nsu = nsu1 or nsu2
        dt_venda = _format_date_br(_get_row_val(r, "TRANSACAO", "DATA DA VENDA", contains_keywords=["TRANSACAO"]), "")
        valor = round(abs(_parse_brl_float(_get_row_val(r, "VALOR", contains_keywords=["VALOR"]))), 2)
        bandeira = _norm_brand(_get_row_val(r, "BANDEIRA", contains_keywords=["BANDEIRA"]))
        parcelas = _parse_int_safe(_get_row_val(r, "PARCELAS", contains_keywords=["PARCELA"]), default=1)
        cartao = _extract_card(r)
        adq = _norm_adquirente(_get_row_val(r, "ADQUIRENTE", contains_keywords=["ADQUIRENTE"]))
        st_raw = _get_row_val(r, "STATUS TRANSACAO", "STATUS")
        st_class = _classify_status(st_raw) or "Confirmada"

        if not auth and not nsu and valor <= 0:
            continue

        itens.append({
            "__id": f"XLSM|{idx + 5}",
            "linha": idx + 5,
            "pedidos": pedidos,
            "cod_autorizacao": cod_aut,
            "adquirente": adq,
            "data_venda": dt_venda,
            "auth": auth,
            "nsu": nsu,
            "nsu_alt": nsu2 if nsu2 != nsu else "",
            "bandeira": bandeira,
            "parcelas": parcelas,
            "valor": valor,
            "cartao": cartao,
            "status": st_class,
            "matched": False,
        })
    return itens


def _extrair_transacoes_adquirentes(
    df_getnet: pd.DataFrame,
    pagarme_files: list,
    df_stone: pd.DataFrame,
) -> list:
    itens = []

    # 1. GetNet (CARTÕES)
    if df_getnet is not None and not df_getnet.empty:
        for idx, r in df_getnet.iterrows():
            st_class = _classify_status(
                _get_row_val(r, "STATUS DA TRANSAÇÃO", "STATUS DA TRANSACAO", "STATUS", contains_keywords=["STATUS"])
            )
            if not st_class:
                continue
            auth = _clean_auth(
                _get_row_val(
                    r,
                    "NÚMERO DE AUTORIZAÇÃO (AUT)",
                    "NUMERO DE AUTORIZACAO (AUT)",
                    "NÚMERO DE AUTORIZAÇÃO",
                    "AUTORIZAÇÃO",
                    contains_keywords=["AUTORIZACAO"],
                )
            )
            nsu = _clean_digits(
                _get_row_val(
                    r,
                    "NÚMERO DO COMPROVANTE DE VENDAS (CV)",
                    "NUMERO DO COMPROVANTE DE VENDAS (CV)",
                    "COMPROVANTE DE VENDAS",
                    "CV",
                    "NSU",
                    contains_keywords=["COMPROVANTE"],
                )
            )
            dt_venda = _format_date_br(
                _get_row_val(r, "DATA/HORA DA VENDA", "DATA DA VENDA", contains_keywords=["DATA", "VENDA"]),
                "",
            )
            valor = round(
                abs(_parse_brl_float(_get_row_val(r, "VALOR BRUTO", "VALOR", contains_keywords=["VALOR", "BRUTO"]))),
                2,
            )
            bandeira = _norm_brand(_get_row_val(r, "BANDEIRA", contains_keywords=["BANDEIRA"]))
            parcelas = _parse_int_safe(_get_row_val(r, "PARCELAS", contains_keywords=["PARCELA"]), default=1)
            cartao = _extract_card(r)
            if not auth and not nsu and valor <= 0:
                continue
            itens.append({
                "__id": f"ADQ|GetNet|{idx + 2}",
                "adquirente": "GetNet",
                "linha": idx + 2,
                "data_venda": dt_venda,
                "auth": auth,
                "nsu": nsu,
                "bandeira": bandeira,
                "parcelas": parcelas,
                "valor": valor,
                "cartao": cartao,
                "status": st_class,
                "matched": False,
            })

    # 2. Pagar.me Filiais (CSVs)
    for fp in pagarme_files:
        df_pm, _, _ = _read_csv_preserve(fp.getvalue())
        if df_pm.empty:
            continue
        for idx, r in df_pm.iterrows():
            st_class = _classify_status(_get_row_val(r, "Status", "STATUS", contains_keywords=["STATUS"]))
            if not st_class:
                continue
            auth = _clean_auth(
                _get_row_val(
                    r,
                    "Acquirer_Authorization_Code",
                    "Authorization_Code",
                    "Autorização",
                    "Código de Autorização",
                    contains_keywords=["AUTORIZ"],
                )
            )
            nsu = _clean_digits(_get_row_val(r, "NSU", "TID", contains_keywords=["NSU"]))
            dt_venda = _format_date_br(
                _get_row_val(r, "Created_Date", "Data da Venda", "Data", contains_keywords=["DATE"]),
                "",
            )
            if not dt_venda:
                dt_venda = _format_date_br(_get_row_val(r, contains_keywords=["DATA"]), "")

            paid_cents = abs(_parse_brl_float(_get_row_val(r, "Paid_Amount_In_Cents")))
            amt_cents = abs(_parse_brl_float(_get_row_val(r, "Amount_In_Cents")))
            if paid_cents > 0:
                valor = round(paid_cents / 100.0, 2)
            elif amt_cents > 0:
                valor = round(amt_cents / 100.0, 2)
            else:
                valor = round(
                    abs(_parse_brl_float(_get_row_val(r, "Amount", "Valor", "Valor Bruto", contains_keywords=["VALOR"]))),
                    2,
                )

            bandeira = _norm_brand(_get_row_val(r, "Card_Brand", "Bandeira", contains_keywords=["BRAND"]))
            if bandeira == "Outro":
                bandeira = _norm_brand(_get_row_val(r, contains_keywords=["BANDEIRA"]))

            parcelas = _parse_int_safe(
                _get_row_val(r, "Installments", "Parcelas", contains_keywords=["INSTALLMENT"]),
                default=1,
            )
            if parcelas == 1:
                parcelas = _parse_int_safe(_get_row_val(r, contains_keywords=["PARCELA"]), default=1)

            cartao = _extract_card(r)
            if not auth and not nsu and valor <= 0:
                continue
            itens.append({
                "__id": f"ADQ|Pagarme|{fp.name}|{idx + 2}",
                "adquirente": "Pagarme",
                "linha": idx + 2,
                "data_venda": dt_venda,
                "auth": auth,
                "nsu": nsu,
                "bandeira": bandeira,
                "parcelas": parcelas,
                "valor": valor,
                "cartao": cartao,
                "status": st_class,
                "matched": False,
            })

    # 3. Stone (Report)
    if df_stone is not None and not df_stone.empty:
        for idx, r in df_stone.iterrows():
            st_class = _classify_status(_get_row_val(r, "ULTIMO STATUS", "STATUS", contains_keywords=["STATUS"]))
            if not st_class:
                continue
            auth = _clean_auth(
                _get_row_val(r, "CÓDIGO DE AUTORIZAÇÃO", "CODIGO DE AUTORIZACAO", "AUTORIZACAO", contains_keywords=["AUTORIZ"])
            )
            nsu = _clean_digits(_get_row_val(r, "STONE ID", "NSU", contains_keywords=["STONE"]))
            if not nsu:
                nsu = _clean_digits(_get_row_val(r, contains_keywords=["NSU"]))
            dt_venda = _format_date_br(_get_row_val(r, "DATA DA VENDA", "DATA", contains_keywords=["DATA"]), "")
            valor = round(abs(_parse_brl_float(_get_row_val(r, "VALOR BRUTO", "VALOR", contains_keywords=["VALOR"]))), 2)
            bandeira = _norm_brand(_get_row_val(r, "BANDEIRA", contains_keywords=["BANDEIRA"]))
            parcelas = _parse_int_safe(
                _get_row_val(r, "N DE PARCELAS", "Nº DE PARCELAS", "PARCELAS", contains_keywords=["PARCELA"]),
                default=1,
            )
            cartao = _extract_card(r)
            if not auth and not nsu and valor <= 0:
                continue
            itens.append({
                "__id": f"ADQ|Stone|{idx + 2}",
                "adquirente": "Stone",
                "linha": idx + 2,
                "data_venda": dt_venda,
                "auth": auth,
                "nsu": nsu,
                "bandeira": bandeira,
                "parcelas": parcelas,
                "valor": valor,
                "cartao": cartao,
                "status": st_class,
                "matched": False,
            })

    return itens


def _buscar_par_registro(eq: dict, pool: list):
    """
    Valida priorizando Código de Autorização (com fallback quando o NSU difere):
      1) Código de Autorização compatível + NSU compatível;
      2) Código de Autorização compatível mesmo com NSU diferente;
      3) Fallback por NSU quando não há código de autorização.
    """
    if not pool:
        return None, "Base não carregada"

    auth_eq = eq["auth"]
    nsu_eq = eq["nsu"]
    nsus_eq = eq.get("nsus_equals") or ([nsu_eq] if nsu_eq else [])

    def _auth_ok(cand):
        if not auth_eq:
            return False
        if _auth_match(auth_eq, cand.get("auth", "")):
            return True
        if _auth_match(auth_eq, cand.get("cod_autorizacao", "")):
            return True
        if _auth_match(auth_eq, cand.get("pedidos", "")):
            return True
        return False

    def _nsu_ok(cand):
        cands_nsu = [cand.get("nsu", ""), cand.get("nsu_alt", "")]
        for n_eq in nsus_eq:
            if not n_eq:
                continue
            n_eq_nz = n_eq.lstrip("0")
            for cn in cands_nsu:
                if not cn:
                    continue
                if cn == n_eq or (n_eq_nz and cn.lstrip("0") == n_eq_nz):
                    return True
                if len(cn) >= 6 and len(n_eq) >= 6 and (cn.startswith(n_eq[:10]) or n_eq.startswith(cn[:10])):
                    return True
        return False

    cands_auth = [c for c in pool if not c["matched"] and _auth_ok(c)]
    if cands_auth:
        scored = []
        for c in cands_auth:
            nsu_rank = 0 if _nsu_ok(c) else 1
            val_rank = 0 if abs(c["valor"] - eq["valor"]) <= 0.05 else 1
            brand_rank = 0 if (eq["bandeira"] == "Outro" or c["bandeira"] == "Outro" or eq["bandeira"] == c["bandeira"]) else 1
            parc_rank = 0 if c["parcelas"] == eq["parcelas"] else 1
            dt_rank = 0 if (not eq["data_venda"] or not c["data_venda"] or c["data_venda"] == eq["data_venda"]) else 1
            card_rank = 0 if _cards_match(eq["cartao"], c["cartao"]) else 1
            scored.append((nsu_rank, val_rank, brand_rank, parc_rank, dt_rank, card_rank, c["linha"], c))
        scored.sort(key=lambda x: x[:7])
        best = scored[0][7]
        best["matched"] = True
        modo = "Cod. Autorização + NSU" if scored[0][0] == 0 else "Cod. Autorização (NSU diferente)"
        return best, modo

    if nsus_eq:
        cands_nsu = [c for c in pool if not c["matched"] and _nsu_ok(c)]
        if cands_nsu:
            scored = []
            for c in cands_nsu:
                val_rank = 0 if abs(c["valor"] - eq["valor"]) <= 0.05 else 1
                brand_rank = 0 if (eq["bandeira"] == "Outro" or c["bandeira"] == "Outro" or eq["bandeira"] == c["bandeira"]) else 1
                parc_rank = 0 if c["parcelas"] == eq["parcelas"] else 1
                scored.append((val_rank, brand_rank, parc_rank, c["linha"], c))
            scored.sort(key=lambda x: x[:4])
            best = scored[0][4]
            best["matched"] = True
            return best, "NSU (Cod. Autorização ausente/divergente)"

    return None, "Não localizado"


def _conferir_atributos(eq: dict, alvo: dict, nome_base: str) -> list:
    diffs = []
    if abs(eq["valor"] - alvo["valor"]) > 0.05:
        diffs.append(f"{nome_base} Valor (Equals: {eq['valor']:.2f} vs {alvo['valor']:.2f})")
    if eq["bandeira"] != "Outro" and alvo["bandeira"] != "Outro" and eq["bandeira"] != alvo["bandeira"]:
        diffs.append(f"{nome_base} Bandeira (Equals: {eq['bandeira']} vs {alvo['bandeira']})")
    if eq["parcelas"] != alvo["parcelas"]:
        diffs.append(f"{nome_base} Parcelas (Equals: {eq['parcelas']}x vs {alvo['parcelas']}x)")
    if eq["data_venda"] and alvo["data_venda"] and eq["data_venda"] != alvo["data_venda"]:
        diffs.append(f"{nome_base} Data (Equals: {eq['data_venda']} vs {alvo['data_venda']})")
    if eq["auth"] and alvo["auth"] and not _auth_match(eq["auth"], alvo["auth"]):
        diffs.append(f"{nome_base} Cod. Autorização (Equals: {eq['auth']} vs {alvo['auth']})")

    cartao_divergente = not _cards_match(eq.get("cartao", ""), alvo.get("cartao", ""))
    if cartao_divergente:
        # Única exceção: autorização e NSU precisam coincidir e todas as demais
        # validações existentes precisam estar aprovadas. Nenhum outro critério
        # é flexibilizado; nesse cenário, prevalece o cartão da adquirente.
        autorizacao_ok = _autorizacao_match_par(eq, alvo)
        nsu_ok = _nsu_match(eq, alvo)
        if not (autorizacao_ok and nsu_ok and not diffs):
            diffs.append(
                f"{nome_base} Cartão (Equals: {eq.get('cartao') or '-'} vs {alvo.get('cartao') or '-'})"
            )

    return diffs


def _df_to_xlsx_bytes(df: pd.DataFrame, sheet_name: str = "Divergencias") -> bytes:
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name=sheet_name)
    return buf.getvalue()


# ==============================================================================
# ACESSO À PASTA DE REDE E INFORMAÇÕES DOS ARQUIVOS EQUALS
# ==============================================================================
EQUALS_PASTA_REDE = r"Z:\Relatorios_SAP\Conciliadora\Venda"
EQUALS_VPN_SESSION_KEY = "mb_equals_vpn_confirmada"


def _dialogo_acesso_pasta_equals():
    """Exibe a orientação de VPN antes de liberar o seletor dos CSVs Equals.

    Por segurança do navegador, o Streamlit não consegue abrir diretamente uma
    unidade mapeada Z: no computador do usuário. O modal informa o caminho e
    orienta a abrir a pasta pelo Explorador de Arquivos antes do upload.
    """
    def _conteudo_dialogo():
        st.warning(
            "Está trabalhando em Home Office? Conecte primeiro a VPN corporativa "
            "da S.I.N. Sem a VPN, a unidade de rede Z: não ficará disponível."
        )
        st.markdown("**Pasta dos relatórios Equals:**")
        st.code(EQUALS_PASTA_REDE, language=None)
        st.markdown(
            "1. Conecte a VPN, caso esteja fora da rede corporativa.\n"
            "2. Abra o Explorador de Arquivos do Windows (`Win + E`).\n"
            "3. Cole o caminho acima na barra de endereço e pressione Enter.\n"
            "4. Selecione os CSVs da semana e carregue-os no campo abaixo."
        )
        st.info(
            "Regra D+1: o arquivo do movimento de 07/12 deve terminar em `20261208`; "
            "o arquivo do movimento de 08/12 deve terminar em `20261209`. "
            "Sempre utilize a data do dia seguinte no final do nome do arquivo."
        )
        if st.button(
            "VPN/rede conferida — liberar upload",
            type="primary",
            key="mb_equals_confirmar_vpn",
            use_container_width=True,
        ):
            st.session_state[EQUALS_VPN_SESSION_KEY] = True
            st.rerun()

    if hasattr(st, "dialog"):
        @st.dialog("Antes de selecionar os arquivos Equals")
        def _modal():
            _conteudo_dialogo()
        _modal()
    else:
        # Compatibilidade com versões antigas do Streamlit sem st.dialog.
        with st.expander("Atenção: acesso à rede S.I.N.", expanded=True):
            _conteudo_dialogo()


# ============================================================================
# CONTROLES DE ARQUIVOS DA VALIDAÇÃO EQUALS
# ============================================================================
def _limpar_selecao_validacao_equals() -> None:
    """Limpa somente a seleção da página Equals; mantém intactas as fontes da Montagem."""
    st.session_state["mb_usa_bases_montagem"] = False
    st.session_state["mb_upload_generation"] = int(st.session_state.get("mb_upload_generation", 0)) + 1
    chaves_upload = (
        "mb_equals_files", "mb_xlsm_file", "mb_getnet_file", "mb_stone_file", "mb_pagarme_files",
    )
    for chave in chaves_upload:
        st.session_state.pop(chave, None)
    st.session_state.pop("mb_ultimo_resultado", None)
    st.session_state.pop("mb_equals_csv_compilado", None)
    # As decisões/correções são específicas dos arquivos da semana anterior.
    for chave in list(st.session_state.keys()):
        if chave.startswith("validacao_equals_"):
            st.session_state.pop(chave, None)


def _reutilizar_bases_montagem_equals() -> None:
    """Volta às bases oficiais da Montagem e inicia uma seleção Equals limpa."""
    st.session_state["mb_usa_bases_montagem"] = True
    st.session_state["mb_upload_generation"] = int(st.session_state.get("mb_upload_generation", 0)) + 1
    for chave in ("mb_equals_files", "mb_xlsm_file", "mb_getnet_file", "mb_stone_file", "mb_pagarme_files"):
        st.session_state.pop(chave, None)
    st.session_state.pop("mb_ultimo_resultado", None)
    for chave in list(st.session_state.keys()):
        if chave.startswith("validacao_equals_"):
            st.session_state.pop(chave, None)


def _solicitar_reprocessamento_equals_com_justificativas() -> None:
    """Solicita nova leitura das mesmas bases antes de liberar a próxima etapa com ressalvas."""
    st.session_state["validacao_equals_reprocessamento_justificativas_pendente"] = True
    st.session_state["validacao_equals_force_reprocess"] = True
    st.session_state.pop("validacao_equals_reprocessamento_justificativas_token", None)


def _recuperar_arquivo_da_montagem(chave: str, aceitar_multiplos: bool = False):
    """Recupera um upload oficial da etapa Montagem pela persistência ou sessão atual."""
    arquivo = None
    try:
        arquivo = registrar_upload(
            "montar_dados", chave, None, aceitar_multiplos=aceitar_multiplos
        )
    except Exception:
        arquivo = None
    if not arquivo:
        arquivo = st.session_state.get(chave)
    if aceitar_multiplos:
        if not arquivo:
            return []
        return arquivo if isinstance(arquivo, (list, tuple)) else [arquivo]
    return arquivo


def _resumo_arquivo_equals(rotulo: str, arquivos) -> bool:
    """Exibe o nome dos arquivos reaproveitados e informa se a fonte está disponível."""
    lista = arquivos if isinstance(arquivos, (list, tuple)) else ([arquivos] if arquivos else [])
    if not lista:
        st.warning(f"{rotulo}: não localizado na Montagem Relatório Semanal.")
        return False
    nomes = ", ".join(str(getattr(item, "name", "arquivo carregado")) for item in lista)
    st.success(f"{rotulo}: {nomes}")
    return True


def _montar_tabela_dinamica_equals_adquirente_bandeira(conciliados_rows, divergencias_abertas):
    """Monta um resumo exclusivamente visual, agrupado por adquirente e bandeira."""
    colunas_saida = [
        "Adquirente", "Bandeira", "Transações conciliadas", "Linhas Equals",
        "Valor conciliado (R$)", "Divergências abertas", "Valor em divergência (R$)",
    ]

    def preparar_registros(registros):
        df = pd.DataFrame(registros or [])
        if df.empty:
            return pd.DataFrame(columns=[
                "Adquirente", "Bandeira", "Valor_num", "Linhas_num"
            ])

        def numero_seguro(valor):
            if valor is None or pd.isna(valor):
                return 0.0
            try:
                return float(valor)
            except (TypeError, ValueError):
                try:
                    return float(_parse_brl_float(valor) or 0.0)
                except Exception:
                    return 0.0

        def normalizar_adquirente(valor):
            texto = _safe_str(valor)
            chave = _norm_text(texto)
            if "GETNET" in chave:
                return "GetNet"
            if "STONE" in chave:
                return "Stone"
            if "PAGARME" in chave or "PAGAR ME" in chave or "PAGAR.ME" in chave:
                return "Pagar.me Filiais"
            return texto or "Não identificada"

        df["Adquirente"] = df.get("Adquirente", pd.Series(index=df.index, dtype="object")).map(normalizar_adquirente)
        df["Bandeira"] = (
            df.get("Bandeira", pd.Series(index=df.index, dtype="object"))
            .fillna("").astype(str).str.strip().replace("", "Não identificada")
        )
        df["Valor_num"] = df.get("Valor", pd.Series(0, index=df.index)).map(numero_seguro)
        df["Linhas_num"] = pd.to_numeric(
            df.get("Linhas_Equals", pd.Series(0, index=df.index)), errors="coerce"
        ).fillna(0)
        return df[["Adquirente", "Bandeira", "Valor_num", "Linhas_num"]]

    df_ok = preparar_registros(conciliados_rows)
    df_div = preparar_registros(divergencias_abertas)

    if df_ok.empty and df_div.empty:
        return pd.DataFrame(columns=colunas_saida)

    if not df_ok.empty:
        resumo_ok = (
            df_ok.groupby(["Adquirente", "Bandeira"], dropna=False)
            .agg(
                **{
                    "Transações conciliadas": ("Valor_num", "size"),
                    "Linhas Equals": ("Linhas_num", "sum"),
                    "Valor conciliado (R$)": ("Valor_num", "sum"),
                }
            )
        )
    else:
        resumo_ok = pd.DataFrame(columns=[
            "Transações conciliadas", "Linhas Equals", "Valor conciliado (R$)"
        ], index=pd.MultiIndex.from_arrays([[], []], names=["Adquirente", "Bandeira"]))

    if not df_div.empty:
        resumo_div = (
            df_div.groupby(["Adquirente", "Bandeira"], dropna=False)
            .agg(
                **{
                    "Divergências abertas": ("Valor_num", "size"),
                    "Valor em divergência (R$)": ("Valor_num", "sum"),
                }
            )
        )
    else:
        resumo_div = pd.DataFrame(columns=[
            "Divergências abertas", "Valor em divergência (R$)"
        ], index=pd.MultiIndex.from_arrays([[], []], names=["Adquirente", "Bandeira"]))

    resumo = resumo_ok.join(resumo_div, how="outer").reset_index()
    colunas_numericas = [
        "Transações conciliadas", "Linhas Equals", "Valor conciliado (R$)",
        "Divergências abertas", "Valor em divergência (R$)",
    ]
    for coluna in colunas_numericas:
        if coluna not in resumo:
            resumo[coluna] = 0
        resumo[coluna] = pd.to_numeric(resumo[coluna], errors="coerce").fillna(0)
    resumo["Transações conciliadas"] = resumo["Transações conciliadas"].astype(int)
    resumo["Linhas Equals"] = resumo["Linhas Equals"].astype(int)
    resumo["Divergências abertas"] = resumo["Divergências abertas"].astype(int)

    # Linhas de detalhe por bandeira, subtotal por adquirente e total geral.
    linhas_tabela = []
    for adquirente in sorted(resumo["Adquirente"].astype(str).unique()):
        grupo = resumo[resumo["Adquirente"].astype(str) == adquirente].sort_values("Bandeira")
        for _, item in grupo.iterrows():
            linhas_tabela.append({
                "Adquirente": adquirente,
                "Bandeira": str(item["Bandeira"]),
                **{coluna: int(item[coluna]) if coluna in ("Transações conciliadas", "Linhas Equals", "Divergências abertas") else float(item[coluna]) for coluna in colunas_numericas},
            })
        subtotal = {coluna: grupo[coluna].sum() for coluna in colunas_numericas}
        linhas_tabela.append({
            "Adquirente": adquirente,
            "Bandeira": "TOTAL ADQUIRENTE",
            **{coluna: int(subtotal[coluna]) if coluna in ("Transações conciliadas", "Linhas Equals", "Divergências abertas") else float(subtotal[coluna]) for coluna in colunas_numericas},
        })

    total = {coluna: resumo[coluna].sum() for coluna in colunas_numericas}
    linhas_tabela.append({
        "Adquirente": "TOTAL GERAL",
        "Bandeira": "—",
        **{coluna: int(total[coluna]) if coluna in ("Transações conciliadas", "Linhas Equals", "Divergências abertas") else float(total[coluna]) for coluna in colunas_numericas},
    })
    return pd.DataFrame(linhas_tabela, columns=colunas_saida)


# ============================================================================
# RENDERIZAÇÃO DA PÁGINA — VALIDAÇÃO DOS ARQUIVOS EQUALS
# ============================================================================
def render_pagina_conciliacao_multibase():
    exigir_etapa("validacao_equals")
    _render_sin_header(
        titulo="Validação dos Arquivos Equals",
        subtitulo=(
            "Conferência semanal dos CSVs Equals contra o Relatório Semanal consolidado "
            "e os relatórios oficiais de GetNet, Stone e Pagar.me Filiais. Ao concluir, "
            "os arquivos diários da Equals são reunidos em um único CSV, preservando "
            "a estrutura original para utilização no SAP."
        ),
    )
    renderizar_aviso_recuperacao()
    renderizar_resumo_operacional(
        "Os arquivos XLSM, GetNet, Stone e Pagar.me Filiais são reaproveitados automaticamente "
        "da página Montar Dados Adquirentes. Carregue somente os CSVs diários da Equals da semana; "
        "use Limpar tudo apenas quando precisar selecionar manualmente as bases de comparação."
    )
    # Manual posicionado no conteúdo principal, logo abaixo do título e do resumo,
    # conforme o padrão visual da página Montar Dados Adquirentes.
    renderizar_botao_instrucoes("validacao_equals")
    st.info(
        "Critério de conclusão: as transações Equals devem ser conferidas com o XLSM "
        "e com as adquirentes correspondentes. A compilação reúne todos os dias enviados "
        "em um único CSV, sem alterar a ordem ou a estrutura original das colunas. "
        "A liberação automática exige 100% de conciliação e zero divergências. "
        "Como alternativa, após justificar todas as divergências remanescentes e confirmar o reprocessamento, "
        "a próxima etapa poderá ser liberada com ressalvas registradas para auditoria."
    )

    # Identifica a execução/semana da Montagem para não recuperar CSV Equals de outra semana.
    dados_montagem = st.session_state.get("montagem_dados_ultimo_resultado", {}) or {}
    contexto_montagem = contexto_execucao() or {}
    periodo_equals = None
    try:
        _ini_equals = str(dados_montagem.get("periodo_inicio") or contexto_montagem.get("periodo_inicio") or "")[:10]
        _fim_equals = str(dados_montagem.get("periodo_fim") or contexto_montagem.get("periodo_fim") or "")[:10]
        if _ini_equals and _fim_equals:
            periodo_equals = (datetime.date.fromisoformat(_ini_equals), datetime.date.fromisoformat(_fim_equals))
    except Exception:
        periodo_equals = None
    ref_montagem = "|".join(str(
        dados_montagem.get(k) or contexto_montagem.get(k, "")
    ) for k in ("periodo_inicio", "periodo_fim", "semana_ref"))
    if not ref_montagem.strip("|"):
        ref_montagem = "montagem_sem_referencia"
    ref_semana_equals = hashlib.sha1(ref_montagem.encode("utf-8", errors="replace")).hexdigest()[:12]

    # Se a Montagem foi refeita para outro período/entrada, a página volta ao modo automático.
    ref_anterior = st.session_state.get("mb_ref_montagem_equals")
    if ref_anterior != ref_semana_equals:
        st.session_state["mb_ref_montagem_equals"] = ref_semana_equals
        st.session_state["mb_usa_bases_montagem"] = True
        st.session_state["mb_upload_generation"] = 0
        for chave in ("mb_equals_files", "mb_xlsm_file", "mb_getnet_file", "mb_stone_file", "mb_pagarme_files"):
            st.session_state.pop(chave, None)
        st.session_state.pop("mb_ultimo_resultado", None)
        for chave in list(st.session_state.keys()):
            if chave.startswith("validacao_equals_"):
                st.session_state.pop(chave, None)

    usar_bases_montagem = bool(st.session_state.get("mb_usa_bases_montagem", True))
    geracao_upload = int(st.session_state.get("mb_upload_generation", 0))
    sufixo_persistencia = f"{ref_semana_equals}_{geracao_upload}"

    topo_limpar, topo_status = st.columns([1, 3], gap="medium")
    with topo_limpar:
        st.button(
            "Limpar tudo",
            key="mb_btn_limpar_tudo",
            help=(
                "Limpa os arquivos e resultados desta página e libera o envio manual do XLSM e dos relatórios das adquirentes. "
                "Não apaga os arquivos originais da página Montar Dados Adquirentes."
            ),
            on_click=_limpar_selecao_validacao_equals,
            use_container_width=True,
        )
        if not usar_bases_montagem:
            st.button(
                "Reutilizar arquivos da Montagem",
                key="mb_btn_reutilizar_montagem",
                help="Descarta a seleção manual desta página e volta a utilizar o XLSM e as adquirentes da etapa Montagem.",
                on_click=_reutilizar_bases_montagem_equals,
                use_container_width=True,
            )
    with topo_status:
        if usar_bases_montagem:
            st.info(
                "Modo automático: o XLSM aprovado e os relatórios oficiais GetNet, Stone e Pagar.me Filiais "
                "serão reaproveitados da página **Montar Dados Adquirentes**. Nesta página, carregue somente os CSVs Equals da semana."
            )
        else:
            st.warning(
                "Modo manual: os arquivos desta página foram limpos. Carregue os CSVs Equals, o XLSM aprovado e os relatórios "
                "GetNet, Stone e Pagar.me Filiais abaixo."
            )

    # Recupera a planilha final gerada na Montagem, não a planilha-modelo original.
    f_xlsm_mb = None
    f_getnet_mb = None
    f_stone_mb = None
    f_pagarme_mb = []
    if usar_bases_montagem:
        xlsm_memoria = (dados_montagem or {}).get("xlsm_out")
        if xlsm_memoria:
            f_xlsm_mb = io.BytesIO(xlsm_memoria)
            f_xlsm_mb.name = "Relatorio_Semanal_Consolidado.xlsm"
        if not f_xlsm_mb:
            try:
                f_xlsm_mb = recuperar_upload_artefato("montagem_relatorio_xlsm")
            except Exception:
                f_xlsm_mb = None
        f_getnet_mb = _recuperar_arquivo_da_montagem("montagem_upload_getnet")
        f_stone_mb = _recuperar_arquivo_da_montagem("montagem_upload_stone")
        f_pagarme_mb = _recuperar_arquivo_da_montagem(
            "montagem_upload_pagarme_filiais", aceitar_multiplos=True
        )

    c1, c2, c3 = st.columns(3, gap="medium")

    # 1. ARQUIVOS EQUALS DA SEMANA — único upload de arquivos no modo automático.
    with c1:
        st.markdown('<div class="sin-col-heading">1. Arquivos Equals da Semana</div>', unsafe_allow_html=True)
        st.caption("Extratos diários em CSV — selecione todos os dias que compõem a semana.")
        if st.button(
            "Acessar orientação da pasta de rede",
            key="mb_equals_abrir_orientacao_rede",
            use_container_width=True,
        ):
            _dialogo_acesso_pasta_equals()

        vpn_confirmada = bool(st.session_state.get(EQUALS_VPN_SESSION_KEY, False))
        f_equals_list = registrar_upload(
            "validacao_equals", f"mb_equals_files_{sufixo_persistencia}",
            st.file_uploader(
                "Arquivos Equals da Semana (.csv)", type=["csv"],
                accept_multiple_files=True, key="mb_equals_files",
                disabled=not vpn_confirmada,
                help=(
                    "Use os CSVs diários da semana, disponíveis na pasta de rede "
                    "Z:\\Relatorios_SAP\\Conciliadora\\Venda. Em Home Office, conecte a VPN antes. "
                    "A extração segue D+1. Selecione todos os dias da semana para compilação em um único CSV."
                ),
            ), aceitar_multiplos=True,
        )
        st.caption(f"Pasta de origem: `{EQUALS_PASTA_REDE}`")
        if not vpn_confirmada:
            st.caption("O upload será liberado após confirmar a orientação de VPN/rede.")

    # 2. XLSM: automático usa o resultado aprovado; manual permite selecionar a mesma planilha.
    with c2:
        st.markdown('<div class="sin-col-heading">2. Relatório Semanal Consolidado</div>', unsafe_allow_html=True)
        if usar_bases_montagem:
            st.caption("XLSM final gerado e aprovado na página Montar Dados Adquirentes.")
            xlsm_disponivel = _resumo_arquivo_equals("XLSM", f_xlsm_mb)
        else:
            st.caption("Selecione o mesmo XLSM aprovado na página Montar Dados Adquirentes.")
            f_xlsm_mb = registrar_upload(
                "validacao_equals", f"mb_manual_xlsm_{sufixo_persistencia}",
                st.file_uploader(
                    "Relatório Semanal Consolidado aprovado (.xlsm / .xlsx)",
                    type=["xlsm", "xlsx"], key="mb_xlsm_file",
                    help="Selecione o mesmo XLSM aprovado na página Montar Dados Adquirentes.",
                ),
            )

    # 3. ADQUIRENTES: no modo automático os mesmos arquivos da Montagem são reaproveitados.
    with c3:
        st.markdown('<div class="sin-col-heading">3. Adquirentes Principais</div>', unsafe_allow_html=True)
        if usar_bases_montagem:
            st.caption("Reaproveitamento automático das fontes oficiais da etapa Montagem.")
            getnet_disponivel = _resumo_arquivo_equals("GetNet", f_getnet_mb)
            stone_disponivel = _resumo_arquivo_equals("Stone", f_stone_mb)
            pagarme_disponivel = _resumo_arquivo_equals("Pagar.me Filiais", f_pagarme_mb)
            fontes_faltantes = [
                nome for nome, ok in (
                    ("XLSM", xlsm_disponivel), ("GetNet", getnet_disponivel),
                    ("Stone", stone_disponivel), ("Pagar.me Filiais", pagarme_disponivel),
                ) if not ok
            ]
            if fontes_faltantes:
                st.warning(
                    "Não foi possível recuperar automaticamente: " + ", ".join(fontes_faltantes) +
                    ". Use Limpar tudo para selecionar manualmente os arquivos."
                )
        else:
            st.caption("Selecione os relatórios oficiais do mesmo período dos arquivos Equals.")
            f_getnet_mb = registrar_upload(
                "validacao_equals", f"mb_manual_getnet_{sufixo_persistencia}",
                st.file_uploader(
                    "Relatório GetNet — CARTÕES (.xlsx)", type=["xlsx"], key="mb_getnet_file",
                    help="Relatório GetNet do mesmo período dos CSVs Equals.",
                ),
            )
            st.markdown("[Acessar portal GetNet](https://minhaconta.getnet.com.br/login)")
            f_stone_mb = registrar_upload(
                "validacao_equals", f"mb_manual_stone_{sufixo_persistencia}",
                st.file_uploader(
                    "Relatório Stone — Report (.xlsx)", type=["xlsx"], key="mb_stone_file",
                    help="Relatório Stone do mesmo período dos CSVs Equals.",
                ),
            )
            st.markdown("[Acessar portal Stone](https://conta.stone.com.br/login)")
            f_pagarme_mb = registrar_upload(
                "validacao_equals", f"mb_manual_pagarme_{sufixo_persistencia}",
                st.file_uploader(
                    "Relatórios Pagar.me Filiais (.csv)", type=["csv"],
                    accept_multiple_files=True, key="mb_pagarme_files",
                    help="Selecione todos os CSVs das filiais Pagar.me do mesmo período.",
                ),
                aceitar_multiplos=True,
            )
            st.markdown("[Acessar portal Pagar.me](https://id.pagar.me/signin)")

    if st.button("Validar Bases e Compilar CSV Equals", type="primary", key="mb_btn_processar") or botao_retomar_etapa("validacao_equals") or consumir_reprocessamento("validacao_equals"):
        solicitacao_justificativas_pendente = bool(
            st.session_state.get("validacao_equals_reprocessamento_justificativas_pendente", False)
        )
        if not solicitacao_justificativas_pendente:
            # Uma nova validação normal exige nova confirmação explícita para avançar com ressalvas.
            st.session_state.pop("validacao_equals_reprocessamento_justificativas_token", None)
        iniciar_etapa("validacao_equals", "Cruzamento dos extratos Equals com XLSM e adquirentes iniciado.")
        if not f_equals_list:
            st.error("Envie ao menos um arquivo CSV da Equals para iniciar a validação e compilação.")
            return
        if not f_xlsm_mb:
            st.error("O XLSM consolidado não está disponível. No modo automático, volte à Montagem e conclua a geração; no modo manual, selecione o XLSM aprovado.")
            return
        xlsm_etapa_anterior = st.session_state.get("montagem_dados_ultimo_resultado", {}).get("xlsm_out")
        if not xlsm_etapa_anterior:
            try:
                artefato_etapa_anterior = recuperar_upload_artefato("montagem_relatorio_xlsm")
                xlsm_etapa_anterior = artefato_etapa_anterior.getvalue() if artefato_etapa_anterior else None
            except Exception:
                xlsm_etapa_anterior = None
        if xlsm_etapa_anterior and f_xlsm_mb.getvalue() != xlsm_etapa_anterior:
            registrar_etapa(
                "validacao_equals", False,
                "O XLSM enviado não corresponde ao arquivo aprovado na Montagem de Dados.",
                gerar_token_execucao(f_xlsm_mb.getvalue()), periodo=periodo_equals,
            )
            st.error("O XLSM carregado não é o arquivo liberado pela página Montar Dados Adquirentes. Baixe novamente o XLSM consolidado aprovado e carregue-o aqui.")
            return

        with st.spinner("Validando Equals × .XLSM × Adquirentes e compilando arquivos CSV da Equals..."):
            dfs_equals_raw = []
            colunas_referencia = None
            enc_saida = "utf-8-sig"
            sep_saida = ";"
            erros_estrutura = []
            transacoes_equals = []

            for feq in f_equals_list:
                df_part, enc_f, sep_f = _read_csv_preserve(feq.getvalue())
                if df_part.empty:
                    erros_estrutura.append(f"Arquivo '{feq.name}' está vazio ou ilegível.")
                    continue

                if colunas_referencia is None:
                    colunas_referencia = list(df_part.columns)
                    enc_saida = enc_f
                    sep_saida = sep_f
                else:
                    if list(df_part.columns) != colunas_referencia:
                        if set(df_part.columns) == set(colunas_referencia):
                            df_part = df_part[colunas_referencia]
                        else:
                            erros_estrutura.append(
                                f"Arquivo '{feq.name}' possui colunas diferentes do padrão ({len(df_part.columns)} vs {len(colunas_referencia)} colunas)."
                            )

                dfs_equals_raw.append(df_part)
                transacoes_equals.extend(_extrair_transacoes_equals(df_part, feq.name))

            if erros_estrutura:
                for err in erros_estrutura:
                    st.error(err)
                return

            df_equals_compilado = pd.concat(dfs_equals_raw, ignore_index=True) if dfs_equals_raw else pd.DataFrame()
            csv_compilado_bytes = df_equals_compilado.to_csv(
                index=False,
                sep=sep_saida,
                lineterminator="\r\n",
            ).encode(enc_saida, errors="replace")

            pool_xlsm = []
            if f_xlsm_mb:
                df_xlsm_raw = _fast_read_excel_xml(
                    f_xlsm_mb.getvalue(),
                    sheet_name="Dados_Adquirentes",
                    sheet_idx=1,
                    header_row=4,
                    auto_header_keywords=["PLATAFORMA", "PEDIDOS", "ADQUIRENTE", "VALOR"],
                )
                if df_xlsm_raw is None or df_xlsm_raw.empty:
                    df_xlsm_raw = _fast_read_excel_xml(f_xlsm_mb.getvalue(), sheet_idx=1, header_row=1)
                if not any(_norm_text(col) == "STATUS" for col in df_xlsm_raw.columns):
                    st.error(
                        "A planilha XLSM carregada não possui a coluna 'Status' na aba Dados_Adquirentes. "
                        "A Validação Equals exige essa coluna para filtrar exclusivamente os registros 'Creditar'."
                    )
                    return
                pool_xlsm = _extrair_transacoes_xlsm(df_xlsm_raw)

            df_getnet_raw = (
                _fast_read_excel_xml(
                    f_getnet_mb.getvalue(),
                    sheet_name="CARTÕES",
                    sheet_idx=1,
                    header_row=8,
                    auto_header_keywords=["AUTORIZACAO", "COMPROVANTE DE VENDAS", "VALOR BRUTO"],
                )
                if f_getnet_mb
                else pd.DataFrame()
            )
            df_stone_raw = (
                _fast_read_excel_xml(
                    f_stone_mb.getvalue(),
                    sheet_name="Report",
                    sheet_idx=1,
                    header_row=1,
                )
                if f_stone_mb
                else pd.DataFrame()
            )
            pool_adq = _extrair_transacoes_adquirentes(
                df_getnet=df_getnet_raw,
                pagarme_files=f_pagarme_mb or [],
                df_stone=df_stone_raw,
            )

            # Correções selecionadas na tela são reaplicadas aos mesmos registros
            # extraídos e a validação é executada novamente.
            overrides_mb = obter_correcoes("validacao_equals")
            mapa_campos_mb = {
                "Autorização": "auth", "NSU": "nsu", "Cartão": "cartao",
                "Data": "data_venda", "Valor": "valor", "Bandeira": "bandeira", "Parcelas": "parcelas",
            }
            for lista_itens in (transacoes_equals, pool_xlsm, pool_adq):
                for item in lista_itens:
                    ajustes_item = obter_campos_correcao("validacao_equals", item.get("__id", ""))
                    for campo_composto, valor_ov in ajustes_item.items():
                        campo_base = campo_composto.split(" · ")[-1] if " · " in campo_composto else ""
                        alvo = mapa_campos_mb.get(campo_base)
                        if not alvo or str(valor_ov).strip() == "":
                            continue
                        if alvo == "valor":
                            try:
                                valor_ov = round(abs(_parse_brl_float(valor_ov)), 2)
                            except Exception:
                                pass
                        elif alvo == "parcelas":
                            valor_ov = _parse_int_safe(valor_ov, default=1)
                        elif alvo in ("auth", "nsu"):
                            valor_ov = _clean_auth(valor_ov) if alvo == "auth" else _clean_digits(valor_ov)
                        elif alvo == "bandeira":
                            valor_ov = _norm_brand(valor_ov)
                        elif alvo == "data_venda":
                            valor_ov = _format_date_br(valor_ov, "")
                        item[alvo] = valor_ov

            # XLSM conta como fonte carregada mesmo quando nenhum registro possui
            # Status = Creditar; nesse caso a comparação deve sinalizar as ausências.
            tem_xlsm = bool(f_xlsm_mb)
            tem_adq = len(pool_adq) > 0

            conciliados_rows = []
            divergencias_rows = []

            for eq in transacoes_equals:
                hit_xlsm, chave_xlsm = _buscar_par_registro(eq, pool_xlsm) if tem_xlsm else (None, "Não carregado")
                hit_adq, chave_adq = _buscar_par_registro(eq, pool_adq) if tem_adq else (None, "Não carregado")

                motivos = []
                if tem_xlsm:
                    if not hit_xlsm:
                        motivos.append("Ausente no .XLSM (Dados_Adquirentes)")
                    else:
                        motivos.extend(_conferir_atributos(eq, hit_xlsm, "XLSM"))

                if tem_adq:
                    if not hit_adq:
                        motivos.append("Ausente nas Adquirentes (GetNet / Pagar.me Filiais / Stone)")
                    else:
                        motivos.extend(_conferir_atributos(eq, hit_adq, f"Adquirente ({hit_adq['adquirente']})"))

                adq_display = (
                    (hit_adq["adquirente"] if hit_adq else "")
                    or (hit_xlsm["adquirente"] if hit_xlsm else "")
                    or eq["adquirente"]
                    or "-"
                )

                # Para exibição na validação, priorizar sempre o cartão vindo da
                # adquirente; na ausência, usar o registro XLSM e por último Equals.
                cartao_adquirente = (
                    (hit_adq.get("cartao", "") if hit_adq else "")
                    or (hit_xlsm.get("cartao", "") if hit_xlsm else "")
                    or eq.get("cartao", "")
                )

                base_info = {
                    "__id": eq.get("__id", f"EQUALS|{eq.get('origem_arquivo', '')}|{eq.get('linha', 0)}"),
                    "__id_equals": eq.get("__id", f"EQUALS|{eq.get('origem_arquivo', '')}|{eq.get('linha', 0)}"),
                    "__id_xlsm": hit_xlsm.get("__id", "") if hit_xlsm else "",
                    "__id_adq": hit_adq.get("__id", "") if hit_adq else "",
                    "Arquivo_Equals": eq["origem_arquivo"],
                    "Linhas_Equals": eq.get("qtd_linhas_equals", 1),
                    "Adquirente": adq_display,
                    "Data_Venda": eq["data_venda"],
                    "Cod_Autorizacao": eq["auth"],
                    "NSU_Equals": eq["nsu"],
                    "NSU_Adquirente": hit_adq["nsu"] if hit_adq else (hit_xlsm["nsu"] if hit_xlsm else "-"),
                    "Bandeira": eq["bandeira"],
                    "Parcelas": eq["parcelas"],
                    "Cartao": cartao_adquirente,
                    "Valor": eq["valor"],
                    "Chave_XLSM": chave_xlsm,
                    "Chave_Adquirente": chave_adq,
                }

                if motivos:
                    base_info["Divergencias"] = "; ".join(motivos)
                    divergencias_rows.append(base_info)
                else:
                    conciliados_rows.append(base_info)

            if tem_xlsm:
                for x_sobra in pool_xlsm:
                    if not x_sobra["matched"]:
                        divergencias_rows.append({
                            "__id": x_sobra.get("__id", f"XLSM|{x_sobra.get('linha', 0)}"),
                            "Arquivo_Equals": "-",
                            "Linhas_Equals": 0,
                            "Adquirente": x_sobra["adquirente"] or "-",
                            "Data_Venda": x_sobra["data_venda"],
                            "Cod_Autorizacao": x_sobra["auth"],
                            "NSU_Equals": "-",
                            "NSU_Adquirente": x_sobra["nsu"],
                            "Bandeira": x_sobra["bandeira"],
                            "Parcelas": x_sobra["parcelas"],
                            "Cartao": x_sobra["cartao"],
                            "Valor": x_sobra["valor"],
                            "Chave_XLSM": f"Linha {x_sobra['linha']}",
                            "Chave_Adquirente": "-",
                            "Divergencias": "Presente no .XLSM, mas ausente nos arquivos CSV da Equals",
                        })

            if tem_adq:
                for a_sobra in pool_adq:
                    if not a_sobra["matched"]:
                        divergencias_rows.append({
                            "__id": a_sobra.get("__id", f"ADQ|{a_sobra.get('adquirente', '')}|{a_sobra.get('linha', 0)}"),
                            "Arquivo_Equals": "-",
                            "Linhas_Equals": 0,
                            "Adquirente": a_sobra["adquirente"],
                            "Data_Venda": a_sobra["data_venda"],
                            "Cod_Autorizacao": a_sobra["auth"],
                            "NSU_Equals": "-",
                            "NSU_Adquirente": a_sobra["nsu"],
                            "Bandeira": a_sobra["bandeira"],
                            "Parcelas": a_sobra["parcelas"],
                            "Cartao": a_sobra["cartao"],
                            "Valor": a_sobra["valor"],
                            "Chave_XLSM": "-",
                            "Chave_Adquirente": f"Linha {a_sobra['linha']}",
                            "Divergencias": f"Presente na Adquirente ({a_sobra['adquirente']}), mas ausente nos arquivos CSV da Equals",
                        })

            total_eq = len(transacoes_equals)
            qtd_ok = len(conciliados_rows)
            qtd_div = len(divergencias_rows)
            val_total_eq = sum(item["valor"] for item in transacoes_equals)
            perc_ok = (qtd_ok / total_eq * 100.0) if total_eq > 0 else 0.0
            stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M")
            run_token_mb = gerar_token_execucao(
                [feq.getvalue() for feq in f_equals_list],
                f_xlsm_mb.getvalue() if f_xlsm_mb else b"",
                f_getnet_mb.getvalue() if f_getnet_mb else b"",
                [fp.getvalue() for fp in (f_pagarme_mb or [])],
                f_stone_mb.getvalue() if f_stone_mb else b"",
            )
            st.session_state["mb_ultimo_resultado"] = {
                "total_eq": total_eq,
                "qtd_ok": qtd_ok,
                "qtd_div": qtd_div,
                "val_total_eq": val_total_eq,
                "perc_ok": perc_ok,
                "arquivos_compilados": len(dfs_equals_raw),
                "linhas_compiladas": len(df_equals_compilado),
                "csv_compilado_bytes": csv_compilado_bytes,
                "conciliados_rows": conciliados_rows,
                "divergencias_rows": divergencias_rows,
                "stamp": stamp,
                "run_token": run_token_mb,
            }
            if solicitacao_justificativas_pendente:
                decisoes_snapshot = st.session_state.get("validacao_equals_decisoes", {}) or {}
                ids_resultado_snapshot = [
                    str(item.get("__id", "")) for item in divergencias_rows if item.get("__id")
                ]
                assinatura_justificativas = gerar_token_execucao({
                    id_item: decisoes_snapshot.get(id_item, {}) for id_item in sorted(ids_resultado_snapshot)
                })
                st.session_state["validacao_equals_reprocessamento_justificativas_token"] = {
                    "run_token": run_token_mb,
                    "assinatura_justificativas": assinatura_justificativas,
                }
                st.session_state["validacao_equals_reprocessamento_justificativas_pendente"] = False
            salvar_artefato(
                "validacao_equals", "equals_csv_compilado",
                f"Equals_Consolidado_{stamp}.csv", csv_compilado_bytes, "text/csv",
            )

    resultado_mb = st.session_state.get("mb_ultimo_resultado")
    if resultado_mb:
        total_eq = resultado_mb["total_eq"]
        conciliados_rows = resultado_mb["conciliados_rows"]
        divergencias_rows = resultado_mb["divergencias_rows"]
        df_div_out = pd.DataFrame(divergencias_rows)
        df_div_ativas = df_div_out.copy()
        if not df_div_ativas.empty:
            df_div_ativas = renderizar_painel_tratamento(
                df_div_ativas,
                chave_pagina="validacao_equals",
                campos_corrigiveis=lambda row: (
                    (["Equals · Autorização", "Equals · NSU", "Equals · Cartão", "Equals · Data", "Equals · Valor", "Equals · Bandeira", "Equals · Parcelas"]
                     + (["XLSM · Autorização", "XLSM · NSU", "XLSM · Cartão", "XLSM · Data", "XLSM · Valor", "XLSM · Bandeira", "XLSM · Parcelas"] if row.get("__id_xlsm") else [])
                     + (["Adquirente · Autorização", "Adquirente · NSU", "Adquirente · Cartão", "Adquirente · Data", "Adquirente · Valor", "Adquirente · Bandeira", "Adquirente · Parcelas"] if row.get("__id_adq") else []))
                    if str(row.get("__id", "")).startswith("EQUALS|") else
                    (["XLSM · Autorização", "XLSM · NSU", "XLSM · Cartão", "XLSM · Data", "XLSM · Valor", "XLSM · Bandeira", "XLSM · Parcelas"]
                     if str(row.get("__id", "")).startswith("XLSM|") else
                     ["Adquirente · Autorização", "Adquirente · NSU", "Adquirente · Cartão", "Adquirente · Data", "Adquirente · Valor", "Adquirente · Bandeira", "Adquirente · Parcelas"])
                ),
                colunas_resumo=["Cod_Autorizacao", "Adquirente", "Divergencias"],
            )
        qtd_div_ativas = len(df_div_ativas)

        k1, k2, k3, k4 = st.columns(4)
        k1.metric("Arquivos Equals Compilados", f"{resultado_mb['arquivos_compilados']} ({resultado_mb['linhas_compiladas']} linhas)")
        k2.metric("100% Conciliados", f"{resultado_mb['qtd_ok']} / {total_eq} ({resultado_mb['perc_ok']:.1f}%)")
        k3.metric("Valor Total Equals", f"R$ {resultado_mb['val_total_eq']:,.2f}")
        k4.metric("Divergências em aberto", f"{qtd_div_ativas}")

        # Visão gerencial em formato de tabela dinâmica: adquirente × bandeira.
        # Este bloco apenas consolida os dados já produzidos pelo motor de validação.
        tabela_adquirente_bandeira = _montar_tabela_dinamica_equals_adquirente_bandeira(
            conciliados_rows, df_div_ativas.to_dict("records") if not df_div_ativas.empty else []
        )
        st.markdown("#### Fechamento por adquirente e bandeira")
        st.caption(
            "Resumo agrupado por adquirente e bandeira, com quantidade de transações conciliadas, "
            "linhas de origem Equals, valores conciliados e divergências ainda em aberto. "
            "Os subtotais são apresentados por adquirente e no total geral."
        )
        if not tabela_adquirente_bandeira.empty:
            cfg = {
                "Transações conciliadas": st.column_config.NumberColumn("Transações conciliadas", format="%d"),
                "Linhas Equals": st.column_config.NumberColumn("Linhas Equals", format="%d"),
                "Valor conciliado (R$)": st.column_config.NumberColumn("Valor conciliado (R$)", format="R$ %.2f"),
                "Divergências abertas": st.column_config.NumberColumn("Divergências abertas", format="%d"),
                "Valor em divergência (R$)": st.column_config.NumberColumn("Valor em divergência (R$)", format="R$ %.2f"),
            }
            st.dataframe(
                tabela_adquirente_bandeira,
                column_config=cfg,
                use_container_width=True,
                hide_index=True,
            )
        else:
            st.info("Ainda não há dados para montar o fechamento por adquirente e bandeira.")

        qtd_div_original = int(resultado_mb.get("qtd_div", 0) or 0)
        ids_divergencias_resultado = (
            set(df_div_out["__id"].astype(str).tolist())
            if not df_div_out.empty and "__id" in df_div_out.columns else set()
        )
        ids_justificados_sessao = ids_justificados("validacao_equals")
        ids_justificados_resultado = ids_divergencias_resultado & ids_justificados_sessao
        todas_divergencias_justificadas = (
            qtd_div_original > 0
            and len(ids_divergencias_resultado) == qtd_div_original
            and ids_divergencias_resultado.issubset(ids_justificados_sessao)
        )
        decisoes_snapshot_atual = st.session_state.get("validacao_equals_decisoes", {}) or {}
        assinatura_justificativas_atual = gerar_token_execucao({
            id_item: decisoes_snapshot_atual.get(id_item, {})
            for id_item in sorted(ids_divergencias_resultado)
        })
        autorizacao_reprocessamento = st.session_state.get(
            "validacao_equals_reprocessamento_justificativas_token", {}
        ) or {}
        reprocessamento_com_justificativas_confirmado = (
            isinstance(autorizacao_reprocessamento, dict)
            and autorizacao_reprocessamento.get("run_token") == resultado_mb.get("run_token")
            and autorizacao_reprocessamento.get("assinatura_justificativas") == assinatura_justificativas_atual
        )
        liberar_com_justificativas = (
            total_eq > 0
            and qtd_div_original > 0
            and qtd_div_ativas == 0
            and todas_divergencias_justificadas
            and reprocessamento_com_justificativas_confirmado
            and bool(resultado_mb.get("run_token"))
        )

        if qtd_div_ativas == 0 and total_eq > 0:
            st.success("✅ Nenhuma divergência em aberto. Confira também as justificativas registradas nesta sessão, quando houver.")
        elif qtd_div_ativas > 0:
            st.warning(f"⚠️ Foram encontradas {qtd_div_ativas} divergência(s) em aberto entre Equals, XLSM e adquirentes.")

        if todas_divergencias_justificadas and not liberar_com_justificativas:
            st.info(
                f"As {len(ids_justificados_resultado)} divergência(s) do resultado atual estão justificadas. "
                "Clique abaixo para reprocessar as mesmas bases e solicitar a liberação da próxima página. "
                "As justificativas permanecerão registradas e não serão contabilizadas como conciliações automáticas."
            )
            st.button(
                "🔄 Reprocessar validação e liberar próxima etapa",
                type="primary",
                key="mb_btn_reprocessar_com_justificativas",
                on_click=_solicitar_reprocessamento_equals_com_justificativas,
                use_container_width=True,
            )

        st.download_button(
            label=f"⬇️ Baixar Arquivo Equals Consolidado (.csv) — {resultado_mb['linhas_compiladas']} registros",
            data=resultado_mb["csv_compilado_bytes"],
            file_name=f"Equals_Consolidado_{resultado_mb['stamp']}.csv",
            mime="text/csv",
            type="primary",
            key="mb_dl_equals_csv",
        )

        tab_ok, tab_div = st.tabs([
            f"✅ Transações Validadas ({len(conciliados_rows)})",
            f"⚠️ Divergências ({qtd_div_ativas})",
        ])
        with tab_ok:
            if conciliados_rows:
                st.dataframe(pd.DataFrame(conciliados_rows).drop(columns=["__id"], errors="ignore"), use_container_width=True)
            else:
                st.info("Nenhuma transação validada sem divergências.")
        with tab_div:
            if not df_div_ativas.empty:
                st.dataframe(df_div_ativas.drop(columns=[c for c in df_div_ativas.columns if c.startswith("__")], errors="ignore"), use_container_width=True)
                st.download_button(
                    label=f"⬇️ Baixar Relatório de Divergências (.xlsx) — {qtd_div_ativas} registros",
                    data=_df_to_xlsx_bytes(df_div_ativas.drop(columns=[c for c in df_div_ativas.columns if c.startswith("__")], errors="ignore"), sheet_name="Divergencias_Equals"),
                    file_name=f"Divergencias_Equals_{resultado_mb['stamp']}.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    key="mb_dl_div_xlsx",
                )
            else:
                st.success("Nenhuma divergência pendente na fila de análise.")
                if qtd_div_original > 0:
                    st.caption(
                        "As divergências justificadas continuam identificadas no histórico. "
                        "A liberação com ressalvas depende do reprocessamento explícito pelo botão acima."
                    )

        # Caminho normal: 100% conciliado e sem divergências originais.
        equals_100 = (
            total_eq > 0
            and qtd_div_original == 0
            and len(conciliados_rows) == total_eq
            and qtd_div_ativas == 0
            and bool(resultado_mb.get("run_token"))
        )
        etapa_equals_liberada = equals_100 or liberar_com_justificativas
        if liberar_com_justificativas:
            decisoes = st.session_state.get("validacao_equals_decisoes", {}) or {}
            justificativas_auditoria = {
                id_item: decisoes.get(id_item, {}).get("justificativa", "")
                for id_item in sorted(ids_divergencias_resultado)
            }
            token_fluxo_equals = gerar_token_execucao(
                resultado_mb.get("run_token"), justificativas_auditoria
            )
            detalhe_fluxo_equals = (
                f"Validação reprocessada; {len(ids_justificados_resultado)} divergência(s) "
                "mantida(s) como justificadas, sem pendências em aberto. Liberação da etapa seguinte "
                "confirmada pelo operador, com ressalvas registradas para auditoria."
            )
        else:
            token_fluxo_equals = resultado_mb.get("run_token")
            detalhe_fluxo_equals = (
                "Equals, XLSM e adquirentes conciliados sem divergências."
                if equals_100 else
                f"Resultado com {qtd_div_original} divergência(s) original(is), "
                f"das quais {qtd_div_ativas} permanecem em aberto."
            )
        registrar_etapa(
            "validacao_equals",
            etapa_equals_liberada,
            detalhe=detalhe_fluxo_equals,
            token=token_fluxo_equals,
            periodo=periodo_equals,
        )
        try:
            from historico_central import registrar_evento_etapa, _date_iso
            data_inicio_equals = _date_iso(dados_montagem.get("periodo_inicio") or contexto_montagem.get("periodo_inicio"))
            data_fim_equals = _date_iso(dados_montagem.get("periodo_fim") or contexto_montagem.get("periodo_fim"))
            if data_inicio_equals and data_fim_equals:
                registrar_evento_etapa(
                    etapa="validacao_equals", evento="resultado_validacao_equals",
                    status=("conciliado_100" if equals_100 else "liberado_com_ressalvas" if liberar_com_justificativas else "com_divergencias"),
                    data_inicio=__import__("datetime").date.fromisoformat(data_inicio_equals),
                    data_fim=__import__("datetime").date.fromisoformat(data_fim_equals),
                    run_token=str(token_fluxo_equals or ""),
                    usuario=str(st.session_state.get("usuario_logado", "")),
                    detalhe=detalhe_fluxo_equals,
                    dados={"total_equals": total_eq, "conciliados": len(conciliados_rows),
                           "divergencias_originais": qtd_div_original, "divergencias_ativas": qtd_div_ativas,
                           "justificadas": len(ids_justificados_resultado)},
                )
        except Exception as exc_historico:
            st.caption(f"Histórico central Equals não atualizado nesta execução: {exc_historico}")
        if equals_100:
            st.success("✅ Validação Equals concluída em 100%. Validação de Baixa Automática está liberada.")
        elif liberar_com_justificativas:
            st.success(
                f"✅ Validação reprocessada. A etapa está registrada com "
                f"{len(ids_justificados_resultado)} divergência(s) justificadas e registradas."
            )
            st.caption(
                "A liberação com ressalvas não altera o resultado original da conciliação: "
                "os itens continuam identificados como divergências justificadas, não como transações conciliadas."
            )
        else:
            st.warning(
                "A Validação Equals ainda possui divergências. A navegação para as demais páginas continua disponível; "
                "corrija ou justifique os itens e use o botão de reprocessamento para atualizar o resultado desta etapa."
            )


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

render_pagina_conciliacao_multibase()
renderizar_rodape_sin("S.I.N. Implant System • Contas a Receber • Conciliação Multi-Base")
