import os
import io
import re
import math
import base64
import zipfile
import unicodedata
import datetime
from decimal import Decimal
import xml.etree.ElementTree as ET
import pandas as pd
import streamlit as st
from auth_supabase import verificar_autenticacao, renderizar_controle_usuario_sidebar

st.set_page_config(
    page_title="Conciliação Adquirentes x SAP — S.I.N.",
    page_icon="🔷",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ==============================================================================
# IDENTIDADE VISUAL CORPORATIVA — PADRÃO UNIFICADO S.I.N. IMPLANT SYSTEM
# ==============================================================================
SIN_CSS = """
<style>
.stApp,
[data-testid="stAppViewContainer"],
[data-testid="stMain"] {
    background-color: #F4F6F9 !important;
    color: #0B1E36 !important;
}

header[data-testid="stHeader"] {
    background: transparent !important;
}

.block-container {
    padding-top: 2.2rem !important;
    padding-bottom: 2.5rem !important;
    max-width: 1220px;
}

/* Textos escuros nítidos na área principal */
[data-testid="stMain"] p,
[data-testid="stMain"] span,
[data-testid="stMain"] label,
[data-testid="stMain"] li,
[data-testid="stMain"] h1,
[data-testid="stMain"] h2,
[data-testid="stMain"] h3,
[data-testid="stMain"] h4,
[data-testid="stWidgetLabel"],
[data-testid="stWidgetLabel"] p,
[data-testid="stMarkdownContainer"] p {
    color: #0B1E36;
}

[data-testid="stCaptionContainer"],
[data-testid="stCaptionContainer"] p {
    color: #475569 !important;
}

/* ============================================================================
   BARRA LATERAL AZUL CORPORATIVO S.I.N.
   ============================================================================ */
section[data-testid="stSidebar"] {
    background-color: #00457C !important;
    border-right: 1px solid #00335E;
}

section[data-testid="stSidebar"] p,
section[data-testid="stSidebar"] span,
section[data-testid="stSidebar"] label,
section[data-testid="stSidebar"] a,
section[data-testid="stSidebar"] h1,
section[data-testid="stSidebar"] h2,
section[data-testid="stSidebar"] h3,
section[data-testid="stSidebar"] strong {
    color: #FFFFFF !important;
}

[data-testid="stSidebarNav"] a,
[data-testid="stSidebarNavItems"] a {
    border-radius: 8px;
    margin: 3px 10px;
    padding: 8px 12px;
    transition: background 0.2s ease;
}

[data-testid="stSidebarNav"] a:hover,
[data-testid="stSidebarNavItems"] a:hover {
    background-color: rgba(255, 255, 255, 0.14) !important;
}

[data-testid="stSidebarNav"] a[aria-current="page"],
[data-testid="stSidebarNavItems"] a[aria-current="page"] {
    background-color: rgba(255, 255, 255, 0.20) !important;
    font-weight: 600 !important;
}

/* Botões da Sidebar (Alterar minha senha = branco com bordas laranja/vermelha; Sair = vermelho) */
section[data-testid="stSidebar"] button[kind="secondary"],
section[data-testid="stSidebar"] [data-testid="baseButton-secondary"] {
    background-color: #FFFFFF !important;
    color: #00457C !important;
    border: none !important;
    border-top: 3px solid #F37021 !important;
    border-bottom: 3px solid #D01E28 !important;
    border-radius: 8px !important;
    font-weight: 700 !important;
}

section[data-testid="stSidebar"] button[kind="secondary"] *,
section[data-testid="stSidebar"] [data-testid="baseButton-secondary"] * {
    color: #00457C !important;
}

section[data-testid="stSidebar"] button[kind="primary"],
section[data-testid="stSidebar"] [data-testid="baseButton-primary"] {
    background-color: #C81E2B !important;
    color: #FFFFFF !important;
    border: none !important;
    border-radius: 8px !important;
    font-weight: 700 !important;
}

section[data-testid="stSidebar"] button[kind="primary"] *,
section[data-testid="stSidebar"] [data-testid="baseButton-primary"] * {
    color: #FFFFFF !important;
}

/* ============================================================================
   CARTÃO DE CABEÇALHO CORPORATIVO S.I.N.
   ============================================================================ */
.sin-header-card {
    background-color: #FFFFFF;
    border-top: 4px solid #F37021;
    border-bottom: 4px solid #D01E28;
    border-radius: 14px;
    padding: 26px 34px 22px 34px;
    margin-bottom: 26px;
    box-shadow: 0 3px 14px rgba(11, 30, 54, 0.06);
}

.sin-badge {
    display: inline-block;
    border: 1px solid #F37021;
    color: #F37021 !important;
    background-color: #FFFFFF;
    border-radius: 999px;
    padding: 4px 14px;
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 0.05em;
    text-transform: uppercase;
    margin-bottom: 16px;
}

.sin-title {
    color: #0B1E36 !important;
    font-size: 28px;
    font-weight: 800;
    line-height: 1.2;
    margin: 0 0 10px 0;
    letter-spacing: -0.01em;
}

.sin-subtitle {
    color: #64748B !important;
    font-size: 13px;
    font-weight: 500;
    margin: 0 0 16px 0;
}

.sin-logo-wrap {
    margin-top: 4px;
    display: flex;
    align-items: center;
}

.sin-logo-wrap img {
    height: 34px;
    width: auto;
    object-fit: contain;
    display: block;
}

/* ============================================================================
   TÍTULOS DE SEÇÃO E CAIXAS DE UPLOAD (EXATAMENTE IGUAIS À PÁGINA 2)
   ============================================================================ */
.sin-col-heading {
    color: #0B1E36 !important;
    font-size: 21px;
    font-weight: 800;
    margin: 4px 0 14px 0;
    line-height: 1.25;
}

[data-testid="stFileUploaderDropzone"] {
    background-color: #FFFFFF !important;
    border: 1px solid #E2E8F0 !important;
    border-top: 3px solid #F37021 !important;
    border-bottom: 3px solid #D01E28 !important;
    border-radius: 10px !important;
    padding: 18px 16px !important;
    display: flex !important;
    flex-direction: column !important;
    align-items: center !important;
    justify-content: center !important;
    text-align: center !important;
    box-shadow: 0 2px 8px rgba(11, 30, 54, 0.04) !important;
}

[data-testid="stFileUploaderDropzone"]:hover {
    background-color: #F8FAFC !important;
}

[data-testid="stFileUploaderDropzoneInstructions"] {
    display: flex !important;
    flex-direction: column !important;
    align-items: center !important;
    text-align: center !important;
}

[data-testid="stFileUploaderDropzoneInstructions"] div,
[data-testid="stFileUploaderDropzoneInstructions"] span {
    color: #0B1E36 !important;
    font-weight: 600 !important;
}

[data-testid="stFileUploaderDropzoneInstructions"] small {
    color: #0B1E36 !important;
    font-weight: 600 !important;
    font-size: 12.5px !important;
}

[data-testid="stFileUploaderDropzone"] button {
    background-color: #F1F5F9 !important;
    color: #0B1E36 !important;
    border: 1px solid #CBD5E1 !important;
    border-radius: 6px !important;
    font-weight: 600 !important;
    padding: 5px 16px !important;
    margin-bottom: 6px !important;
}

[data-testid="stFileUploaderDropzone"] button:hover {
    background-color: #00457C !important;
    color: #FFFFFF !important;
    border-color: #00457C !important;
}

[data-testid="stFileUploaderFile"] {
    background-color: #FFFFFF !important;
    border: 1px solid #CBD5E1 !important;
    border-radius: 8px !important;
    padding: 6px 10px !important;
}

[data-testid="stFileUploaderFileName"],
[data-testid="stFileUploaderFile"] small {
    color: #0B1E36 !important;
}

/* ============================================================================
   LOGIN, INPUTS, BOTÕES PRINCIPAIS, ABAS E MÉTRICAS
   ============================================================================ */
div[data-testid="stForm"] {
    background-color: #FFFFFF !important;
    border: 1px solid #E2E8F0 !important;
    border-top: 3px solid #F37021 !important;
    border-bottom: 3px solid #D01E28 !important;
    border-radius: 12px;
    padding: 24px 26px;
    box-shadow: 0 2px 10px rgba(11, 30, 54, 0.04);
}

div[data-testid="stTextInput"] input {
    background-color: #FFFFFF !important;
    color: #0B1E36 !important;
    border: 1px solid #CBD5E1 !important;
    border-radius: 8px !important;
}

div[data-testid="stTextInput"] input:focus {
    border-color: #00457C !important;
    box-shadow: 0 0 0 2px rgba(0, 69, 124, 0.15) !important;
}

[data-testid="stMain"] button[kind="primary"],
[data-testid="stMain"] [data-testid="baseButton-primary"],
[data-testid="stMain"] [data-testid="stFormSubmitButton"] button,
[data-testid="stMain"] [data-testid="stDownloadButton"] button {
    background-color: #00457C !important;
    color: #FFFFFF !important;
    border: none !important;
    border-bottom: 3px solid #D01E28 !important;
    border-radius: 8px !important;
    font-weight: 600 !important;
    padding: 0.55rem 1.2rem !important;
    transition: all 0.2s ease !important;
}

[data-testid="stMain"] button[kind="primary"] *,
[data-testid="stMain"] [data-testid="baseButton-primary"] *,
[data-testid="stMain"] [data-testid="stFormSubmitButton"] button *,
[data-testid="stMain"] [data-testid="stDownloadButton"] button * {
    color: #FFFFFF !important;
}

[data-testid="stMain"] button[kind="primary"]:hover,
[data-testid="stMain"] [data-testid="baseButton-primary"]:hover,
[data-testid="stMain"] [data-testid="stFormSubmitButton"] button:hover,
[data-testid="stMain"] [data-testid="stDownloadButton"] button:hover {
    background-color: #00335E !important;
    border-bottom-color: #F37021 !important;
}

/* Abas (Tabs) */
button[data-baseweb="tab"] {
    font-weight: 600 !important;
    color: #475569 !important;
}

button[data-baseweb="tab"] * {
    color: inherit !important;
}

button[data-baseweb="tab"][aria-selected="true"] {
    color: #00457C !important;
}

div[data-baseweb="tab-highlight"] {
    background-color: #F37021 !important;
}

/* Métricas e Alertas */
[data-testid="stMetric"] {
    background-color: #FFFFFF !important;
    border: 1px solid #E2E8F0 !important;
    border-top: 3px solid #F37021 !important;
    border-bottom: 3px solid #D01E28 !important;
    border-radius: 10px !important;
    padding: 14px 18px !important;
}

[data-testid="stMetricLabel"] p {
    color: #64748B !important;
    font-weight: 600 !important;
}

[data-testid="stMetricValue"] div {
    color: #0B1E36 !important;
    font-weight: 800 !important;
}

[data-testid="stAlert"] p,
[data-testid="stAlert"] span {
    color: #0B1E36 !important;
}
</style>
"""
st.markdown(SIN_CSS, unsafe_allow_html=True)


@st.cache_data(show_spinner=False)
def get_repo_logo_data_uri() -> str:
    """Localiza a logo oficial da S.I.N. salva no repositório."""
    exts = (".png", ".jpg", ".jpeg", ".svg", ".webp")
    search_dirs = [".", "assets", "images", "img", "static", "pages"]
    candidates = []

    for d in search_dirs:
        if not os.path.isdir(d):
            continue
        for fname in os.listdir(d):
            low = fname.lower()
            if low.endswith(exts):
                full_path = os.path.join(d, fname)
                priority = 0 if ("sin" in low or "logo" in low) else 1
                candidates.append((priority, len(fname), full_path))

    candidates.sort()
    for _, _, path in candidates:
        try:
            with open(path, "rb") as f:
                raw = f.read()
            ext = os.path.splitext(path)[1].lower()
            mime = (
                "image/svg+xml"
                if ext == ".svg"
                else ("image/jpeg" if ext in (".jpg", ".jpeg") else f"image/{ext.lstrip('.')}")
            )
            b64 = base64.b64encode(raw).decode("ascii")
            return f"data:{mime};base64,{b64}"
        except Exception:
            continue
    return ""


def get_repo_logo_html() -> str:
    uri = get_repo_logo_data_uri()
    if uri:
        return f'<div class="sin-logo-wrap"><img src="{uri}" alt="S.I.N."></div>'
    return '<div class="sin-logo-wrap"><span style="font-weight:800;font-size:16px;color:#00457C;letter-spacing:0.06em;">S. I. N.</span></div>'


def render_sin_header(titulo: str, subtitulo: str):
    logo_html = get_repo_logo_html()
    html_card = (
        f'<div class="sin-header-card">'
        f'<div class="sin-badge">S.I.N. IMPLANT SYSTEM &bull; CONTAS A RECEBER</div>'
        f'<h1 class="sin-title">{titulo}</h1>'
        f'<p class="sin-subtitle">{subtitulo}</p>'
        f'{logo_html}'
        f'</div>'
    )
    st.markdown(html_card, unsafe_allow_html=True)


# ==============================================================================
# MOTOR DE CONCILIAÇÃO MULTI-BASE, VÍNCULO ID SAP E PÓS-PROCESSAMENTO FBL5N
# ==============================================================================
UF_MAP = {
    "AC": "Acre", "AL": "Alagoas", "AP": "Amapá", "AM": "Amazonas", "BA": "Bahia",
    "CE": "Ceará", "DF": "Distrito Federal", "ES": "Espírito Santo", "GO": "Goiás",
    "MA": "Maranhão", "MT": "Mato Grosso", "MS": "Mato Grosso do Sul", "MG": "Minas Gerais",
    "PA": "Pará", "PB": "Paraíba", "PR": "Paraná", "PE": "Pernambuco", "PI": "Piauí",
    "RJ": "Rio de Janeiro", "RN": "Rio Grande do Norte", "RS": "Rio Grande do Sul",
    "RO": "Rondônia", "RR": "Roraima", "SC": "Santa Catarina", "SP": "São Paulo",
    "SE": "Sergipe", "TO": "Tocantins",
}

MESES_PT = {
    1: "Janeiro", 2: "Fevereiro", 3: "Março", 4: "Abril",
    5: "Maio", 6: "Junho", 7: "Julho", 8: "Agosto",
    9: "Setembro", 10: "Outubro", 11: "Novembro", 12: "Dezembro",
}

CONTAS_BANDEIRAS_FBL5N = {"123321", "123324", "123326", "123323"}  # Master, Visa, Elo, Amex


def safe_str(v) -> str:
    """Retorna string limpa e nunca converte NaN/None do Pandas em 'Nan' ou 'None'."""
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


def norm_text(s) -> str:
    raw = safe_str(s)
    if not raw:
        return ""
    txt = unicodedata.normalize("NFKD", raw).encode("ASCII", "ignore").decode("ASCII")
    return re.sub(r"\s+", " ", txt).strip().upper()


def classify_transaction_status(raw_status) -> str:
    """
    Classifica o status da transação nas adquirentes:
    - Retorna 'Confirmada' para Confirmada, Aprovada, Paid e Transação executada com sucesso.
    - Retorna 'Cancelada' para Cancelada, Canceled, Refunded e Estornada.
    - Retorna '' para transações negadas, recusadas ou pendentes (ignoradas).
    """
    st_norm = norm_text(raw_status)
    if not st_norm:
        return ""
    if any(k in st_norm for k in ("CANCEL", "REFUND", "ESTORN")):
        return "Cancelada"
    if any(k in st_norm for k in ("CONFIRM", "APROV", "TRANSACAO EXECUTADA COM SUCESSO", "PAID")):
        return "Confirmada"
    return ""


def get_row_val(row, *candidates):
    """Busca coluna de forma tolerante a acentos, espaços e maiúsculas/minúsculas."""
    for c in candidates:
        if c in row.index:
            val = safe_str(row.get(c))
            if val != "":
                return val
    norm_map = {norm_text(col): col for col in row.index}
    for c in candidates:
        nc = norm_text(c)
        if nc in norm_map:
            val = safe_str(row.get(norm_map[nc]))
            if val != "":
                return val
    return ""


def clean_digits(v) -> str:
    s = safe_str(v)
    if not s:
        return ""
    if "e+" in s.lower():
        try:
            s = f"{int(Decimal(s))}"
        except Exception:
            pass
    if s.endswith(".0"):
        s = s[:-2]
    return re.sub(r"\D", "", s)


def clean_auth(v) -> str:
    s = safe_str(v)
    if not s:
        return ""
    if s.endswith(".0"):
        s = s[:-2]
    return re.sub(r"\s+", "", s).upper()


def format_date_br(v, default_str: str = "") -> str:
    """Padroniza qualquer data (ISO, serial Excel, DD-MM-YYYY, datetime) para dd/mm/aaaa."""
    if v is None:
        return default_str
    if isinstance(v, (datetime.datetime, datetime.date, pd.Timestamp)):
        return v.strftime("%d/%m/%Y")

    s = safe_str(v)
    if not s:
        return default_str

    # 1. Serial numérico do Excel (ex.: 46361 ou 46361.5892)
    if re.fullmatch(r"\d{5}(?:\.\d+)?", s):
        try:
            serial_days = float(s)
            if 30000 <= serial_days <= 80000:
                dt = datetime.datetime(1899, 12, 30) + datetime.timedelta(days=serial_days)
                return dt.strftime("%d/%m/%Y")
        except Exception:
            pass

    # 2. Formato ISO no início (YYYY-MM-DD ou YYYY/MM/DD, com ou sem horário)
    m_iso = re.match(r"^(\d{4})[-/](\d{1,2})[-/](\d{1,2})", s)
    if m_iso:
        ano, mes, dia = int(m_iso.group(1)), int(m_iso.group(2)), int(m_iso.group(3))
        if 1 <= mes <= 12 and 1 <= dia <= 31:
            return f"{dia:02d}/{mes:02d}/{ano:04d}"

    # 3. Formato brasileiro no início (DD/MM/YYYY, DD-MM-YYYY ou DD.MM.YYYY)
    m_br = re.match(r"^(\d{1,2})[-/.](\d{1,2})[-/.](\d{4})", s)
    if m_br:
        dia, mes, ano = int(m_br.group(1)), int(m_br.group(2)), int(m_br.group(3))
        if 1 <= mes <= 12 and 1 <= dia <= 31:
            return f"{dia:02d}/{mes:02d}/{ano:04d}"

    # 4. Formato curto com ano em 2 dígitos (DD/MM/YY)
    m_short = re.match(r"^(\d{1,2})[-/.](\d{1,2})[-/.](\d{2})(?:\s|T|$)", s)
    if m_short:
        dia, mes, ano2 = int(m_short.group(1)), int(m_short.group(2)), int(m_short.group(3))
        if 1 <= mes <= 12 and 1 <= dia <= 31:
            return f"{dia:02d}/{mes:02d}/{2000 + ano2:04d}"

    # 5. Fallback via pandas
    try:
        dt = pd.to_datetime(s, dayfirst=True, errors="coerce")
        if pd.notna(dt):
            return dt.strftime("%d/%m/%Y")
    except Exception:
        pass

    return default_str


def parse_brl_float(v) -> float:
    if v is None:
        return 0.0
    if isinstance(v, (int, float)):
        val = float(v)
        return 0.0 if (math.isnan(val) or math.isinf(val)) else val
    s = safe_str(v).replace("R$", "").replace(" ", "")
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


def parse_int_safe(v, default: int = 1) -> int:
    """Converte parcelas ou inteiros de forma segura, imune a NaN, vazios ou textos como '1x'."""
    if v is None:
        return default
    if isinstance(v, (int, float)):
        val = float(v)
        if math.isnan(val) or math.isinf(val):
            return default
        return int(val)
    s = safe_str(v)
    if not s or s == "-":
        return default
    try:
        val = float(s.replace(",", "."))
        if math.isnan(val) or math.isinf(val):
            return default
        return int(val)
    except Exception:
        digits = re.sub(r"\D", "", s)
        return int(digits) if digits else default


def norm_adquirente(acq) -> str:
    raw = safe_str(acq)
    if not raw:
        return "GetNet"
    an = norm_text(raw)
    if "GET" in an:
        return "GetNet"
    if "STONE" in an:
        return "Stone"
    if "PAGAR" in an:
        return "Pagarme"
    if "PAYGO" in an:
        return "PayGo"
    if "REDE" in an:
        return "Rede"
    if "CIELO" in an:
        return "Cielo"
    return raw.title()


def norm_brand(b) -> str:
    bn = norm_text(b)
    if "MASTER" in bn:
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
    raw = safe_str(b)
    return raw.title() if raw else "Outro"


def norm_method(m) -> str:
    mn = norm_text(m)
    if "DEBIT" in mn or "DÉBIT" in mn:
        return "Débito"
    return "Crédito"


def fast_read_excel_xml(file_bytes: bytes, sheet_name: str = None, sheet_idx: int = 1, header_row: int = 1) -> pd.DataFrame:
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
                if el.tag.endswith("}sheet") and norm_text(el.attrib.get("name")) == norm_text(sheet_name):
                    rid = el.attrib.get("{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id")
                    t = rid_map[rid].lstrip("/")
                    sheet_target = t if t.startswith("xl/") else "xl/" + t
                    break

        rows = []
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
                    r_num = parse_int_safe(el.attrib.get("r"), 0)
                    if (r_num == 0 or r_num >= header_row) and cur_row:
                        rows.append(dict(cur_row))
                    cur_row = {}
                    seq_idx = 0
                    root.clear()

    if not rows:
        return pd.DataFrame()
    matrix = [[r.get(c, None) for c in range(1, max_col + 1)] for r in rows]
    hdr = [safe_str(c) if safe_str(c) else f"col_{i}" for i, c in enumerate(matrix[0])]
    return pd.DataFrame(matrix[1:], columns=hdr)


def read_csv_smart(file_bytes: bytes) -> pd.DataFrame:
    for enc in ("utf-8-sig", "cp1252", "latin1"):
        try:
            return pd.read_csv(io.BytesIO(file_bytes), sep=None, engine="python", encoding=enc)
        except Exception:
            continue
    return pd.DataFrame()


@st.cache_data(show_spinner=False)
def build_sap_index(sap_bytes: bytes):
    df_sap = fast_read_excel_xml(sap_bytes, sheet_idx=1, header_row=1)
    s_doc, s_nom, s_n35, s_em = {}, {}, {}, {}
    for _, r in df_sap.iterrows():
        cli = r.get("Cliente")
        if not safe_str(cli):
            continue
        cli_int = parse_int_safe(cli, 0)
        if cli_int <= 0:
            continue
        dc = clean_digits(r.get("CPF/CNPJ")) or clean_digits(r.get("CNPJ"))
        dp = dc.zfill(11) if 0 < len(dc) <= 11 else (dc.zfill(14) if 11 < len(dc) <= 14 else dc)
        nn = norm_text(r.get("Nome 1"))
        em = safe_str(r.get("Endereço de e-mail")).upper()
        info = (
            cli_int,
            safe_str(r.get("Nome 1")),
            dp,
            safe_str(r.get("Local")) or "-",
            UF_MAP.get(safe_str(r.get("Rg")).upper(), "-"),
        )
        if dp and dp not in s_doc:
            s_doc[dp] = info
        if nn and nn not in s_nom:
            s_nom[nn] = info
        if len(nn) >= 12 and nn[:35] not in s_n35:
            s_n35[nn[:35]] = info
        if "@" in em and em not in s_em:
            s_em[em] = info
    return s_doc, s_nom, s_n35, s_em


def resolve_sap_id(sap_index, doc="", nome="", email=""):
    s_doc, s_nom, s_n35, s_em = sap_index
    dc = clean_digits(doc)
    dp = dc.zfill(11) if 0 < len(dc) <= 11 else (dc.zfill(14) if 11 < len(dc) <= 14 else dc)
    if dp and dp in s_doc:
        return s_doc[dp], "CPF/CNPJ Exato"
    nn = norm_text(nome)
    if nn and nn in s_nom:
        return s_nom[nn], "Nome Exato"
    if len(nn) >= 12 and nn[:35] in s_n35:
        return s_n35[nn[:35]], "Nome SAP (35 chars)"
    em = safe_str(email).upper()
    if "@" in em and em in s_em:
        return s_em[em], "E-mail"
    return (800921, safe_str(nome) or "CLIENTE NÃO LOCALIZADO", dp, "-", "-"), "ALERTA_800921"


def index_controlpay(cp_bytes: bytes):
    df_cp = fast_read_excel_xml(cp_bytes, sheet_idx=1, header_row=1)
    by_auth, by_nsu = {}, {}
    for _, r in df_cp.iterrows():
        au = clean_auth(get_row_val(r, "Token/ Referência", "Token/Referência", "Autorização"))
        nsu = clean_digits(get_row_val(r, "NSU/TID", "NSU"))
        cli_raw = get_row_val(r, "Cliente")
        m_doc = re.search(r"\(([\d\.\-\/]+)\)\s*(.*)", cli_raw)
        doc_cp = clean_digits(m_doc.group(1)) if m_doc else ""
        nom_cp = m_doc.group(2).strip() if m_doc else cli_raw.strip()
        ent = {"doc": doc_cp, "nome": nom_cp, "auth": au}
        if au:
            by_auth[au] = ent
            by_auth[au.lstrip("0")] = ent
        if nsu:
            by_nsu[nsu] = ent
            by_nsu[nsu.lstrip("0")] = ent
    return by_auth, by_nsu


def index_adquirentes_cartoes(df_stone: pd.DataFrame, df_getnet: pd.DataFrame):
    """
    Indexa os números de cartão dos arquivos das adquirentes Stone e GetNet
    por (NSU + Número de Autorização) e chaves individuais de fallback.
    """
    by_pair = {}
    by_acq_auth = {}
    by_auth = {}
    by_nsu = {}

    def register_card(acq_name: str, nsu_raw: str, auth_raw: str, card_raw: str):
        card = safe_str(card_raw)
        if not card:
            return
        nsu = clean_digits(nsu_raw)
        auth = clean_auth(auth_raw)
        nsu_nz = nsu.lstrip("0")
        auth_nz = auth.lstrip("0")

        if nsu and auth:
            by_pair[(nsu, auth)] = card
            by_pair[(nsu_nz, auth_nz)] = card
        if auth:
            by_acq_auth[(acq_name, auth)] = card
            by_acq_auth[(acq_name, auth_nz)] = card
            by_auth[auth] = card
            by_auth[auth_nz] = card
        if nsu:
            by_nsu[nsu] = card
            by_nsu[nsu_nz] = card

    if df_stone is not None and not df_stone.empty:
        for _, r in df_stone.iterrows():
            auth_st = clean_auth(get_row_val(r, "CÓDIGO DE AUTORIZAÇÃO", "CODIGO DE AUTORIZACAO", "AUTORIZACAO"))
            nsu_st = clean_digits(get_row_val(r, "STONE ID", "NSU"))
            card_st = get_row_val(r, "N DO CARTAO", "Nº DO CARTÃO", "NUMERO DO CARTAO", "CARTAO")
            register_card("Stone", nsu_st, auth_st, card_st)

    if df_getnet is not None and not df_getnet.empty:
        for _, r in df_getnet.iterrows():
            auth_gt = clean_auth(get_row_val(r, "NÚMERO DE AUTORIZAÇÃO (AUT)", "NUMERO DE AUTORIZACAO (AUT)", "AUTORIZAÇÃO", "AUTORIZACAO"))
            nsu_gt = clean_digits(get_row_val(r, "NÚMERO DO COMPROVANTE DE VENDAS (CV)", "NUMERO DO COMPROVANTE DE VENDAS (CV)", "CV", "NSU"))
            card_gt = get_row_val(r, "NÚMERO DO CARTÃO", "Nº DO CARTÃO", "NUMERO DO CARTAO", "CARTÃO", "CARTAO")
            register_card("GetNet", nsu_gt, auth_gt, card_gt)

    return by_pair, by_acq_auth, by_auth, by_nsu


def lookup_cartao_adquirente(card_index, acq_norm: str, nsu_val: str, auth_val: str, fallback_card: str = "") -> str:
    """Resolve o cartão prioritariamente via NSU + Autorização nas bases Stone/GetNet."""
    by_pair, by_acq_auth, by_auth, by_nsu = card_index
    nsu = clean_digits(nsu_val)
    auth = clean_auth(auth_val)
    nsu_nz = nsu.lstrip("0")
    auth_nz = auth.lstrip("0")

    if nsu and auth:
        hit = by_pair.get((nsu, auth)) or by_pair.get((nsu_nz, auth_nz))
        if hit:
            return hit
    if auth:
        hit = (
            by_acq_auth.get((acq_norm, auth))
            or by_acq_auth.get((acq_norm, auth_nz))
            or by_auth.get(auth)
            or by_auth.get(auth_nz)
        )
        if hit:
            return hit
    if nsu:
        hit = by_nsu.get(nsu) or by_nsu.get(nsu_nz)
        if hit:
            return hit
    return safe_str(fallback_card)


def update_xlsm_dados_adquirentes(xlsm_bytes: bytes, df_novos: pd.DataFrame = None, overwrite_status_map: dict = None) -> bytes:
    ns_main = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    ET.register_namespace("", ns_main)
    in_mem = io.BytesIO()

    with zipfile.ZipFile(io.BytesIO(xlsm_bytes), "r") as zin:
        wb_xml = ET.fromstring(zin.read("xl/workbook.xml"))
        rels_xml = ET.fromstring(zin.read("xl/_rels/workbook.xml.rels"))
        rid_map = {rel.attrib["Id"]: rel.attrib["Target"] for rel in rels_xml}
        target_sheet = None
        for el in wb_xml.iter():
            if el.tag.endswith("}sheet") and el.attrib.get("name") == "Dados_Adquirentes":
                rid = el.attrib.get("{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id")
                t = rid_map[rid].lstrip("/")
                target_sheet = t if t.startswith("xl/") else "xl/" + t
                break

        shared = []
        if "xl/sharedStrings.xml" in zin.namelist():
            s_root = ET.fromstring(zin.read("xl/sharedStrings.xml"))
            for si in s_root.iter():
                if si.tag.endswith("}si"):
                    shared.append("".join(t.text or "" for t in si.iter() if t.tag.endswith("}t")))

        sheet_root = ET.fromstring(zin.read(target_sheet))
        sheet_data = next(el for el in sheet_root.iter() if el.tag.endswith("}sheetData"))

        def col_letter(idx: int) -> str:
            res = ""
            while idx > 0:
                idx, rem = divmod(idx - 1, 26)
                res = chr(65 + rem) + res
            return res

        def make_inline_cell(ref: str, val):
            c = ET.Element(f"{{{ns_main}}}c", {"r": ref})
            if val is None or (isinstance(val, float) and (pd.isna(val) or math.isnan(val) or math.isinf(val))) or safe_str(val) == "":
                return c
            if isinstance(val, (int, float)) and not isinstance(val, bool):
                v = ET.SubElement(c, f"{{{ns_main}}}v")
                v.text = str(val)
            else:
                c.attrib["t"] = "inlineStr"
                is_el = ET.SubElement(c, f"{{{ns_main}}}is")
                t_el = ET.SubElement(is_el, f"{{{ns_main}}}t")
                t_el.text = safe_str(val)
            return c

        def read_cell_text(c_el) -> str:
            t = c_el.attrib.get("t", "")
            v_el = next((x for x in c_el if x.tag.endswith("}v")), None)
            is_el = next((x for x in c_el if x.tag.endswith("}is")), None)
            if t == "s" and v_el is not None:
                return shared[int(v_el.text)]
            if t == "inlineStr" and is_el is not None:
                return "".join(x.text or "" for x in is_el.iter() if x.tag.endswith("}t"))
            if v_el is not None:
                return v_el.text or ""
            return ""

        if overwrite_status_map is not None:
            for row_el in list(sheet_data):
                r_num = parse_int_safe(row_el.attrib.get("r"), 0)
                if r_num <= 4:
                    continue
                pedido_val = ""
                status_trans_val = ""
                status_atual_val = ""
                status_cell = None
                for c_el in list(row_el):
                    ref = c_el.attrib.get("r", "")
                    c_letters = "".join(ch for ch in ref if ch.isalpha())
                    if c_letters == "C":
                        pedido_val = read_cell_text(c_el)
                    elif c_letters == "J":
                        status_trans_val = read_cell_text(c_el)
                    elif c_letters == "O":
                        status_atual_val = read_cell_text(c_el)
                        status_cell = c_el

                auth_key = clean_auth(pedido_val)
                if auth_key:
                    is_cancelada = (
                        norm_text(status_trans_val) == "CANCELADA"
                        or norm_text(status_atual_val) == "CANCELADA"
                    )
                    matched_fbl5n = (
                        auth_key in overwrite_status_map
                        or auth_key.lstrip("0") in overwrite_status_map
                    )
                    if matched_fbl5n:
                        novo_status = "Baixa Automatica"
                    else:
                        novo_status = "Cancelada" if is_cancelada else "Creditar"

                    new_c = make_inline_cell(f"O{r_num}", novo_status)
                    if status_cell is not None:
                        row_el.remove(status_cell)
                    row_el.append(new_c)

        if df_novos is not None and not df_novos.empty:
            existing_rows = [parse_int_safe(r.attrib.get("r"), 0) for r in sheet_data]
            next_r = max(existing_rows) + 1 if existing_rows else 5
            cols_order = [
                "PLATAFORMA", "TRANSACAO", "PEDIDOS", "ADQUIRENTE", "VALOR", "REF. HOST",
                "REF. HOST2", "BANDEIRA", "CARTAO", "STATUS TRANSACAO", "PARCELAS",
                "NOME CLIENTE", "CPF/CNPJ", "SAP", "STATUS", "LANÇAMENTO", "OBS",
                "METODO PGTO", "OBSERVAÇÃO LOCAL", "DESCRIÇÃO", "MÊS", "SEMANAS",
                "ID_ADQUIRENTE", "ID_BANDEIRA", "ESTADO",
            ]
            for _, row_data in df_novos.iterrows():
                r_el = ET.SubElement(sheet_data, f"{{{ns_main}}}row", {"r": str(next_r)})
                for c_idx, col_name in enumerate(cols_order, start=1):
                    r_el.append(make_inline_cell(f"{col_letter(c_idx)}{next_r}", row_data.get(col_name, "")))
                next_r += 1

        updated_sheet_xml = ET.tostring(sheet_root, encoding="utf-8", xml_declaration=True)
        with zipfile.ZipFile(in_mem, "w", zipfile.ZIP_DEFLATED) as zout:
            for item in zin.infolist():
                if item.filename == target_sheet:
                    zout.writestr(item, updated_sheet_xml)
                else:
                    zout.writestr(item, zin.read(item.filename))

    return in_mem.getvalue()


def build_registro(
    plataforma, data_venda, auth_code, adquirente, valor, nsu, bandeira, cartao,
    parcelas, metodo_pgto, sap_idx, doc_val="", nom_val="", em_val="", data_lanc="",
    ref_host2_override="", status_transacao="Confirmada"
):
    (sap_id, sap_nome, sap_doc, cidade, estado), _ = resolve_sap_id(sap_idx, doc_val, nom_val, em_val)
    br_norm = norm_brand(bandeira)
    acq_norm = norm_adquirente(adquirente)

    # Sempre que Adquirente for Pagarme, Plataforma é Filiais
    plat_norm = "Filiais" if norm_text(acq_norm) == "PAGARME" else safe_str(plataforma)

    # Garante preenchimento consistente de PEDIDOS, REF. HOST e REF. HOST2
    ped_final = clean_auth(auth_code)
    ref1_final = clean_auth(nsu) or ped_final
    ref2_final = clean_auth(ref_host2_override) or ref1_final or ped_final
    if not ped_final:
        ped_final = ref1_final or ref2_final

    # Datas sempre no padrão dd/mm/aaaa
    data_lanc_br = format_date_br(data_lanc, datetime.date.today().strftime("%d/%m/%Y"))
    data_venda_br = format_date_br(data_venda, data_lanc_br)

    mes_nome = "Dezembro"
    try:
        mes_num = int(data_venda_br.split("/")[1])
        mes_nome = MESES_PT.get(mes_num, "Dezembro")
    except Exception:
        pass

    id_acq = 3 if "STONE" in norm_text(acq_norm) else (2 if "GET" in norm_text(acq_norm) else 1)
    id_br = 3 if br_norm == "Master" else (2 if br_norm == "Visa" else (4 if br_norm == "Elo" else 1))

    is_cancelada = (norm_text(status_transacao) == "CANCELADA")
    st_trans_final = "Cancelada" if is_cancelada else "Confirmada"
    st_contabil_final = "Cancelada" if is_cancelada else "Creditar"

    desc_final = "-"
    if sap_id == 800921 and is_cancelada:
        desc_final = "ESTORNO/CANCELADA — NÃO LOCALIZADO BASE SAP (800921)"
    elif sap_id == 800921:
        desc_final = "NÃO LOCALIZADO BASE SAP (800921)"
    elif is_cancelada:
        desc_final = "ESTORNO / TRANSAÇÃO CANCELADA"

    alerta = None
    if sap_id == 800921:
        alerta = {
            "Plataforma": plat_norm,
            "Adquirente": acq_norm,
            "Status_Transacao": st_trans_final,
            "Cod_Autorizacao": ped_final,
            "NSU": ref1_final,
            "Cliente_Extrato": safe_str(nom_val) or "NÃO IDENTIFICADO",
            "CPF_CNPJ": safe_str(doc_val),
            "Bandeira": br_norm,
            "Valor": round(valor, 2),
            "ID_Atribuido": 800921,
        }

    reg = {
        "PLATAFORMA": plat_norm,
        "TRANSACAO": data_venda_br,
        "PEDIDOS": ped_final,
        "ADQUIRENTE": acq_norm,
        "VALOR": round(valor, 2),
        "REF. HOST": ref1_final,
        "REF. HOST2": ref2_final,
        "BANDEIRA": br_norm,
        "CARTAO": safe_str(cartao),
        "STATUS TRANSACAO": st_trans_final,
        "PARCELAS": max(1, parse_int_safe(parcelas, default=1)),
        "NOME CLIENTE": sap_nome,
        "CPF/CNPJ": sap_doc or safe_str(doc_val),
        "SAP": sap_id,
        "STATUS": st_contabil_final,
        "LANÇAMENTO": data_lanc_br,
        "OBS": ped_final,
        "METODO PGTO": norm_method(metodo_pgto),
        "OBSERVAÇÃO LOCAL": cidade,
        "DESCRIÇÃO": desc_final,
        "MÊS": mes_nome,
        "SEMANAS": "Semana 1",
        "ID_ADQUIRENTE": id_acq,
        "ID_BANDEIRA": id_br,
        "ESTADO": estado,
    }
    return reg, alerta


# ==============================================================================
# PÁGINA 1: MONTAR DADOS ADQUIRENTES
# ==============================================================================
def pagina_montar_dados_adquirentes():
    render_sin_header(
        titulo="Portal de Montagem Dados Adquirentes — XLSM",
        subtitulo="Consolidação Multi-Base (Pagar.me, PayGo, Stone, GetNet) × Base ID SAP × Validação FBL5N",
    )

    aba1, aba2 = st.tabs([
        "Etapa 1 - Montagem Dados Adquirentes",
        "Etapa 2 - Validação de Baixa Automática",
    ])

    with aba1:
        c1, c2, c3 = st.columns(3)
        with c1:
            st.markdown('<div class="sin-col-heading">1. Bases Fundamentais</div>', unsafe_allow_html=True)
            f_xlsm = st.file_uploader("Planilha Base (.xlsm)", type=["xlsm"])
            f_sap = st.file_uploader("Base ID SAP (.xlsx)", type=["xlsx"])
        with c2:
            st.markdown('<div class="sin-col-heading">2. Adquirentes Principais</div>', unsafe_allow_html=True)
            f_pagarme = st.file_uploader("Extratos Pagar.me (Matriz + Filiais .csv)", type=["csv"], accept_multiple_files=True)
            f_paygo = st.file_uploader("Extrato PayGo (.csv)", type=["csv"])
        with c3:
            st.markdown('<div class="sin-col-heading">3. Demais Adquirentes & Apoio</div>', unsafe_allow_html=True)
            f_stone = st.file_uploader("Extrato Stone (Report .xlsx)", type=["xlsx"])
            f_getnet = st.file_uploader("Extrato GetNet (CARTÕES .xlsx)", type=["xlsx"])
            f_cp = st.file_uploader("ControlPay (Vendas Analítico .xlsx)", type=["xlsx"])

        if st.button("Processar Bases e Gerar .XLSM", type="primary"):
            if not (f_xlsm and f_sap):
                st.error("Envie ao menos a planilha base .xlsm e a Base ID SAP (.xlsx).")
            else:
                with st.spinner("Lendo bases, vinculando ID SAP e consolidando transações..."):
                    sap_idx = build_sap_index(f_sap.getvalue())
                    cp_auth, cp_nsu = index_controlpay(f_cp.getvalue()) if f_cp else ({}, {})

                    # Lê Stone e GetNet previamente para indexar todos os números de cartão
                    df_st = (
                        fast_read_excel_xml(f_stone.getvalue(), sheet_name="Report", sheet_idx=1, header_row=1)
                        if f_stone
                        else pd.DataFrame()
                    )
                    df_get = (
                        fast_read_excel_xml(f_getnet.getvalue(), sheet_name="CARTÕES", sheet_idx=1, header_row=8)
                        if f_getnet
                        else pd.DataFrame()
                    )
                    card_index = index_adquirentes_cartoes(df_st, df_get)

                    registros = []
                    alertas_800921 = []
                    chaves_vistas = set()
                    data_lanc = datetime.date.today().strftime("%d/%m/%Y")

                    def add_if_unique(reg, alerta):
                        auth_k = clean_auth(reg["PEDIDOS"])
                        nsu_k = clean_digits(reg["REF. HOST"])
                        val_k = round(reg["VALOR"], 2)
                        dt_k = reg["TRANSACAO"]
                        st_k = reg["STATUS TRANSACAO"]
                        chave = (auth_k, dt_k, val_k, st_k) if auth_k else (nsu_k, dt_k, val_k, st_k)
                        if chave in chaves_vistas and chave[0]:
                            return
                        chaves_vistas.add(chave)
                        registros.append(reg)
                        if alerta:
                            alertas_800921.append(alerta)

                    # 1. Pagar.me (Matriz e Filiais)
                    for fp in f_pagarme:
                        df_p = read_csv_smart(fp.getvalue())
                        for _, r in df_p.iterrows():
                            st_class = classify_transaction_status(get_row_val(r, "Status"))
                            if not st_class:
                                continue
                            auth_code = clean_auth(get_row_val(r, "Acquirer_Authorization_Code", "Authorization_Code"))
                            nsu_val = clean_digits(get_row_val(r, "NSU"))
                            doc_val = clean_digits(get_row_val(r, "Customer_Document"))
                            nom_val = get_row_val(r, "Customer_Name")
                            em_val = get_row_val(r, "Customer_Email")

                            cp_hit = cp_auth.get(auth_code) or cp_auth.get(auth_code.lstrip("0")) or cp_nsu.get(nsu_val)
                            if cp_hit:
                                doc_val = doc_val or cp_hit["doc"]
                                nom_val = nom_val or cp_hit["nome"]

                            raw_paid = get_row_val(r, "Paid_Amount_In_Cents") or get_row_val(r, "Amount_In_Cents")
                            valor = parse_brl_float(raw_paid) / 100.0

                            acq_raw = get_row_val(r, "Acquirer") or "Pagarme"
                            acq_norm = norm_adquirente(acq_raw)
                            plat_pg = "Filiais" if norm_text(acq_norm) == "PAGARME" else "Pagar.Me"

                            p6 = clean_digits(get_row_val(r, "Card_First_Six_Digits"))
                            p4 = clean_digits(get_row_val(r, "Card_Last_Four_Digits"))
                            fallback_pg_card = f"{p6}******{p4}" if (p6 or p4) else ""
                            cartao = lookup_cartao_adquirente(card_index, acq_norm, nsu_val, auth_code, fallback_pg_card)

                            reg, alerta = build_registro(
                                plataforma=plat_pg,
                                data_venda=get_row_val(r, "Created_Date") or data_lanc,
                                auth_code=auth_code,
                                adquirente=acq_norm,
                                valor=valor,
                                nsu=nsu_val,
                                bandeira=get_row_val(r, "Card_Brand"),
                                cartao=cartao,
                                parcelas=get_row_val(r, "Installments"),
                                metodo_pgto=get_row_val(r, "Payment_Method"),
                                sap_idx=sap_idx,
                                doc_val=doc_val,
                                nom_val=nom_val,
                                em_val=em_val,
                                data_lanc=data_lanc,
                                status_transacao=st_class,
                            )
                            add_if_unique(reg, alerta)

                    # 2. PayGo
                    if f_paygo:
                        df_pg = read_csv_smart(f_paygo.getvalue())
                        for _, r in df_pg.iterrows():
                            st_class = classify_transaction_status(get_row_val(r, "STATUS TRANSACAO", "STATUS"))
                            if not st_class:
                                continue
                            ref_h1 = clean_auth(get_row_val(r, "REF. HOST", "REF HOST"))
                            ref_h2 = clean_auth(get_row_val(r, "REF. HOST2", "REF HOST2"))
                            pedido_pg = clean_auth(get_row_val(r, "PEDIDO", "PEDIDOS"))
                            nsu_pg = clean_digits(get_row_val(r, "NSU", "NSU HOST")) or clean_digits(ref_h1) or clean_digits(pedido_pg)
                            nom_val = get_row_val(r, "NOME CLIENTE")
                            doc_val = ""

                            # Quando ADQUIRENTE vem vazio (NaN) no PayGo, trata-se de GetNet
                            acq_raw_pg = get_row_val(r, "ADQUIRENTE")
                            is_nan_getnet = (acq_raw_pg == "")
                            acq_norm_pg = "GetNet" if is_nan_getnet else norm_adquirente(acq_raw_pg)

                            # Para GetNet / Nan, os pedidos correspondem a REF. HOST e REF. HOST2
                            if is_nan_getnet or acq_norm_pg == "GetNet":
                                ref1_final = ref_h1 or ref_h2 or pedido_pg
                                ref2_final = ref_h2 or ref_h1 or pedido_pg
                                auth_code = ref1_final
                            else:
                                auth_code = ref_h1 or pedido_pg
                                ref1_final = ref_h1 or pedido_pg
                                ref2_final = ref_h2 or ref1_final

                            cp_hit = (
                                cp_auth.get(auth_code)
                                or cp_auth.get(auth_code.lstrip("0"))
                                or cp_auth.get(pedido_pg)
                                or cp_nsu.get(nsu_pg)
                            )
                            if cp_hit:
                                doc_val = cp_hit["doc"]
                                if norm_text(nom_val) in ("", "SINIMPLANTE"):
                                    nom_val = cp_hit["nome"]

                            cartao = lookup_cartao_adquirente(
                                card_index,
                                acq_norm_pg,
                                nsu_pg,
                                auth_code,
                                get_row_val(r, "CARTAO"),
                            )

                            reg, alerta = build_registro(
                                plataforma="PayGo",
                                data_venda=get_row_val(r, "TRANSACAO") or data_lanc,
                                auth_code=auth_code,
                                adquirente=acq_norm_pg,
                                valor=parse_brl_float(get_row_val(r, "VALOR")),
                                nsu=ref1_final,
                                bandeira=get_row_val(r, "BANDEIRA"),
                                cartao=cartao,
                                parcelas=get_row_val(r, "PARCELAS"),
                                metodo_pgto=get_row_val(r, "METODO PGTO") or get_row_val(r, "PRODUTO"),
                                sap_idx=sap_idx,
                                doc_val=doc_val,
                                nom_val=nom_val,
                                data_lanc=data_lanc,
                                ref_host2_override=ref2_final,
                                status_transacao=st_class,
                            )
                            add_if_unique(reg, alerta)

                    # 3. Extrato Stone (.xlsx -> aba Report)
                    if not df_st.empty:
                        for _, r in df_st.iterrows():
                            st_class = classify_transaction_status(get_row_val(r, "ULTIMO STATUS", "STATUS"))
                            if not st_class:
                                continue
                            auth_code = clean_auth(get_row_val(r, "CÓDIGO DE AUTORIZAÇÃO", "CODIGO DE AUTORIZACAO", "AUTORIZACAO"))
                            nsu_val = clean_digits(get_row_val(r, "STONE ID", "NSU"))
                            doc_val = clean_digits(get_row_val(r, "DOCUMENTO"))
                            nom_val = ""

                            cp_hit = cp_auth.get(auth_code) or cp_auth.get(auth_code.lstrip("0")) or cp_nsu.get(nsu_val)
                            if cp_hit:
                                nom_val = cp_hit["nome"]
                                if len(doc_val) != 11 and cp_hit["doc"]:
                                    doc_val = cp_hit["doc"]

                            card_st = get_row_val(r, "N DO CARTAO", "Nº DO CARTÃO", "NUMERO DO CARTAO", "CARTAO")
                            cartao = lookup_cartao_adquirente(card_index, "Stone", nsu_val, auth_code, card_st)

                            reg, alerta = build_registro(
                                plataforma="Stone",
                                data_venda=get_row_val(r, "DATA DA VENDA") or data_lanc,
                                auth_code=auth_code,
                                adquirente="Stone",
                                valor=parse_brl_float(get_row_val(r, "VALOR BRUTO")),
                                nsu=nsu_val,
                                bandeira=get_row_val(r, "BANDEIRA"),
                                cartao=cartao,
                                parcelas=get_row_val(r, "N DE PARCELAS", "Nº DE PARCELAS", "PARCELAS"),
                                metodo_pgto=get_row_val(r, "PRODUTO"),
                                sap_idx=sap_idx,
                                doc_val=doc_val,
                                nom_val=nom_val,
                                data_lanc=data_lanc,
                                status_transacao=st_class,
                            )
                            add_if_unique(reg, alerta)

                    # 4. Extrato GetNet (.xlsx -> aba CARTÕES, header na linha 8)
                    if not df_get.empty:
                        for _, r in df_get.iterrows():
                            st_class = classify_transaction_status(get_row_val(r, "STATUS DA TRANSAÇÃO", "STATUS DA TRANSACAO", "STATUS"))
                            if not st_class:
                                continue
                            auth_code = clean_auth(get_row_val(r, "NÚMERO DE AUTORIZAÇÃO (AUT)", "NUMERO DE AUTORIZACAO (AUT)", "AUTORIZAÇÃO", "AUTORIZACAO"))
                            nsu_val = clean_digits(get_row_val(r, "NÚMERO DO COMPROVANTE DE VENDAS (CV)", "NUMERO DO COMPROVANTE DE VENDAS (CV)", "CV", "NSU"))
                            doc_val = ""
                            nom_val = ""

                            cp_hit = cp_auth.get(auth_code) or cp_auth.get(auth_code.lstrip("0")) or cp_nsu.get(nsu_val)
                            if cp_hit:
                                doc_val = cp_hit["doc"]
                                nom_val = cp_hit["nome"]

                            card_gt = get_row_val(r, "NÚMERO DO CARTÃO", "Nº DO CARTÃO", "NUMERO DO CARTAO", "CARTÃO", "CARTAO")
                            cartao = lookup_cartao_adquirente(card_index, "GetNet", nsu_val, auth_code, card_gt)

                            reg, alerta = build_registro(
                                plataforma="GetNet",
                                data_venda=get_row_val(r, "DATA/HORA DA VENDA", "DATA DA VENDA") or data_lanc,
                                auth_code=auth_code,
                                adquirente="GetNet",
                                valor=parse_brl_float(get_row_val(r, "VALOR BRUTO")),
                                nsu=nsu_val,
                                bandeira=get_row_val(r, "BANDEIRA"),
                                cartao=cartao,
                                parcelas=get_row_val(r, "PARCELAS"),
                                metodo_pgto=get_row_val(r, "MODALIDADE"),
                                sap_idx=sap_idx,
                                doc_val=doc_val,
                                nom_val=nom_val,
                                data_lanc=data_lanc,
                                status_transacao=st_class,
                            )
                            add_if_unique(reg, alerta)

                    df_novos = pd.DataFrame(registros)
                    xlsm_out = update_xlsm_dados_adquirentes(f_xlsm.getvalue(), df_novos=df_novos)

                    qtd_conf = int((df_novos["STATUS TRANSACAO"] == "Confirmada").sum()) if not df_novos.empty else 0
                    qtd_canc = int((df_novos["STATUS TRANSACAO"] == "Cancelada").sum()) if not df_novos.empty else 0
                    val_conf = float(df_novos.loc[df_novos["STATUS TRANSACAO"] == "Confirmada", "VALOR"].sum()) if not df_novos.empty else 0.0

                    m1, m2, m3, m4 = st.columns(4)
                    m1.metric("Confirmadas / Aprovadas", f"{qtd_conf}")
                    m2.metric("Canceladas (Estornos)", f"{qtd_canc}")
                    m3.metric("Valor Bruto (Aprovadas)", f"R$ {val_conf:,.2f}")
                    m4.metric("Alertas ID 800921", f"{len(alertas_800921)}")

                    if alertas_800921:
                        st.warning(
                            f"⚠️ {len(alertas_800921)} transação(ões) sem vínculo na Base ID SAP receberam o ID **800921**. "
                            "Confira os Códigos de Autorização abaixo:"
                        )
                        st.dataframe(pd.DataFrame(alertas_800921), use_container_width=True)

                    st.download_button(
                        label="⬇️ Baixar .XLSM Consolidado (Etapa 1)",
                        data=xlsm_out,
                        file_name="Indicadores_SAP_x_Adquirentes_Consolidado.xlsm",
                        mime="application/vnd.ms-excel.sheet.macroEnabled.12",
                    )

    with aba2:
        c_e1, c_e2 = st.columns(2)
        with c_e1:
            st.markdown('<div class="sin-col-heading">1. Arquivo Consolidado (Etapa 1)</div>', unsafe_allow_html=True)
            f_xlsm_etapa1 = st.file_uploader("Arquivo .XLSM gerado na Etapa 1", type=["xlsm"], key="xlsm_e2")
        with c_e2:
            st.markdown('<div class="sin-col-heading">2. Relatório SAP FBL5N (Bandeiras)</div>', unsafe_allow_html=True)
            f_fbl5n = st.file_uploader("Exportação SAP FBL5N (123321, 123324, 123326, 123323)", type=["xlsx", "xls", "csv"], key="fbl5n_e2")

        if st.button("Validar Baixa Automática e Atualizar .XLSM", type="primary"):
            if not (f_xlsm_etapa1 and f_fbl5n):
                st.error("Carregue o arquivo .xlsm da Etapa 1 e a exportação FBL5N.")
            else:
                df_fbl5n = (
                    read_csv_smart(f_fbl5n.getvalue())
                    if f_fbl5n.name.lower().endswith(".csv")
                    else fast_read_excel_xml(f_fbl5n.getvalue(), sheet_idx=1, header_row=1)
                )

                col_conta = next((c for c in df_fbl5n.columns if norm_text(c) in ("CONTA", "CLIENTE", "ACCOUNT")), None)
                if col_conta:
                    df_f = df_fbl5n[df_fbl5n[col_conta].apply(lambda x: clean_digits(x) in CONTAS_BANDEIRAS_FBL5N)]
                    if not df_f.empty:
                        df_fbl5n = df_f

                cols_chave = [
                    c for c in df_fbl5n.columns
                    if norm_text(c) in ("ATRIBUICAO", "REFERENCIA", "TEXTO", "ZUONR", "XBLNR", "SGTXT")
                ] or list(df_fbl5n.columns)

                auth_fbl5n_set = set()
                for col in cols_chave:
                    for val in df_fbl5n[col].dropna():
                        token = clean_auth(val)
                        if token:
                            auth_fbl5n_set.add(token)
                            auth_fbl5n_set.add(token.lstrip("0"))
                        for m in re.findall(r"[A-Z0-9]{5,12}", norm_text(val)):
                            auth_fbl5n_set.add(m)
                            auth_fbl5n_set.add(m.lstrip("0"))

                xlsm_final = update_xlsm_dados_adquirentes(
                    f_xlsm_etapa1.getvalue(),
                    df_novos=None,
                    overwrite_status_map={k: True for k in auth_fbl5n_set},
                )

                st.success(f"Validação concluída! {len(auth_fbl5n_set)} chaves de autorização indexadas a partir da FBL5N.")
                st.download_button(
                    label="⬇️ Baixar .XLSM Final (Baixa Automática / Creditar Atualizados)",
                    data=xlsm_final,
                    file_name="Indicadores_SAP_x_Adquirentes_FINAL_FBL5N.xlsm",
                    mime="application/vnd.ms-excel.sheet.macroEnabled.12",
                )


# ==============================================================================
# ROTEAMENTO E AUTENTICAÇÃO UNIFICADA VIA SUPABASE
# ==============================================================================
pag_principal = st.Page(pagina_montar_dados_adquirentes, title="Montar Dados Adquirentes", default=True)
paginas = [pag_principal]

if os.path.isdir("pages"):
    for fname in sorted(os.listdir("pages")):
        if fname.endswith(".py") and not fname.startswith("__"):
            titulo_pag = re.sub(r"^\d+[_\s-]+", "", fname[:-3]).replace("_", " ")
            paginas.append(st.Page(os.path.join("pages", fname), title=titulo_pag))

nav = st.navigation(paginas)

# Valida o acesso via Supabase antes de abrir qualquer página
verificar_autenticacao()

# Renderiza os controles laterais do usuário na Página 1 (a Página 2 já chama o seu próprio)
if nav == pag_principal:
    renderizar_controle_usuario_sidebar()

nav.run()