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
   TÍTULOS DE SEÇÃO E CAIXAS DE UPLOAD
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

# Estabelecimentos Comerciais (EC) conhecidos da GetNet
EC_GETNET_PAYGO = "1426773"
EC_GETNET_BAURU_FILIAIS = "4374425"
EC_GETNET_GATEWAY_9529899 = "9529899"
KNOWN_GETNET_ECS = (EC_GETNET_PAYGO, EC_GETNET_BAURU_FILIAIS, EC_GETNET_GATEWAY_9529899)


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
    Classifica o status da transação:
    - 'Confirmada' para Confirmada, Aprovada, Paid e Transação executada com sucesso.
    - 'Cancelada' para Cancelada, Canceled, Cancelled, Refunded, Estornada e Chargeback.
    - '' para tentativas negadas, recusadas ou pendentes (ignoradas).
    """
    st_norm = norm_text(raw_status)
    if not st_norm:
        return ""
    if any(k in st_norm for k in ("CANCEL", "REFUND", "ESTORN", "CHARGEBACK", "DESFEIT")):
        return "Cancelada"
    if any(k in st_norm for k in ("CONFIRM", "APROV", "TRANSACAO EXECUTADA COM SUCESSO", "PAID")):
        return "Confirmada"
    return ""


def get_row_val(row, *candidates, contains_keywords=None):
    """Busca coluna de forma tolerante a acentos, quebras de linha, espaços e maiúsculas."""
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
    if contains_keywords:
        for norm_col, orig_col in norm_map.items():
            if all(kw in norm_col for kw in contains_keywords):
                val = safe_str(row.get(orig_col))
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


def card_match_score(card_a: str, card_b: str) -> int:
    """
    Compara dois números de cartão mascarados (ex.: '544731******1234' vs '544731XXXXXX1234' ou '****1234'):
      - 100: sequência completa de dígitos visíveis idêntica (BIN + últimos 4 dígitos)
      - 80: primeiros 4 dígitos + últimos 4 dígitos idênticos
      - 60: últimos 4 dígitos idênticos
      - 0: incompatível ou vazio
    """
    da = clean_digits(card_a)
    db = clean_digits(card_b)
    if not da or not db:
        return 0
    if da == db and len(da) >= 6:
        return 100
    if len(da) >= 8 and len(db) >= 8 and da[:4] == db[:4] and da[-4:] == db[-4:]:
        return 80
    if len(da) >= 4 and len(db) >= 4 and da[-4:] == db[-4:]:
        return 60
    return 0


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
        return ""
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


def extract_known_ec(text: str) -> str:
    digits = clean_digits(text)
    for ec in KNOWN_GETNET_ECS:
        if ec in digits:
            return ec
    return ""


def fast_read_excel_xml(
    file_bytes: bytes,
    sheet_name: str = None,
    sheet_idx: int = 1,
    header_row: int = 1,
    auto_header_keywords: list = None,
    track_section_ec: bool = False,
):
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
                    r_num = parse_int_safe(el.attrib.get("r"), len(all_rows) + 1)
                    if cur_row:
                        all_rows.append((r_num, dict(cur_row)))
                    cur_row = {}
                    seq_idx = 0
                    root.clear()

    if not all_rows:
        return pd.DataFrame()

    # Detecta automaticamente a linha de cabeçalho (ex.: GetNet CARTÕES)
    resolved_header_row = header_row
    if auto_header_keywords:
        for r_num, r_dict in all_rows[:30]:
            row_joined = " | ".join(norm_text(v) for v in r_dict.values() if safe_str(v))
            if any(kw in row_joined for kw in auto_header_keywords):
                resolved_header_row = r_num
                break

    current_section_ec = ""
    header_vals = None
    records = []

    for r_num, r_dict in all_rows:
        row_joined = " ".join(safe_str(v) for v in r_dict.values() if safe_str(v))
        if track_section_ec and row_joined:
            found_ec = extract_known_ec(row_joined)
            if found_ec and r_num <= resolved_header_row:
                current_section_ec = found_ec
            elif found_ec and any(k in norm_text(row_joined) for k in ("ESTABELECIMENTO", "EC", "FILIAL", "TOTAL")):
                current_section_ec = found_ec

        if r_num < resolved_header_row:
            continue
        if r_num == resolved_header_row:
            header_vals = [safe_str(r_dict.get(c, None)) or f"col_{c - 1}" for c in range(1, max_col + 1)]
            continue

        if header_vals is not None:
            row_list = [r_dict.get(c, None) for c in range(1, max_col + 1)]
            if track_section_ec:
                row_list.append(current_section_ec)
            records.append(row_list)

    if header_vals is None or not records:
        return pd.DataFrame()

    cols = list(header_vals) + (["__SECTION_EC__"] if track_section_ec else [])
    return pd.DataFrame(records, columns=cols)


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


class ControlPayIndex:
    """
    Indexa o relatório analítico ControlPay para enriquecer o cliente (CPF/CNPJ e Nome)
    antes de consultar a Base ID SAP:
      1. Por Token/Referência (Autorização)
      2. Por NSU/TID
      3. Por Valor + Bandeira + Parcelas (essencial para as 6 vendas GetNet/PayGo EC 1426773
         que chegam no PayGo como 'SINIMPLANTE' sem vínculo direto por código).
    """

    def __init__(self, cp_bytes: bytes = None):
        self.by_auth = {}
        self.by_nsu = {}
        self.entries = []

        if not cp_bytes:
            return

        df_cp = fast_read_excel_xml(cp_bytes, sheet_idx=1, header_row=1)
        if df_cp is None or df_cp.empty:
            return

        for idx, r in df_cp.iterrows():
            au = clean_auth(
                get_row_val(
                    r,
                    "Token/ Referência",
                    "Token/Referência",
                    "Token / Referência",
                    "Autorização",
                    "Código de Autorização",
                    contains_keywords=["TOKEN"],
                )
            )
            nsu = clean_digits(get_row_val(r, "NSU/TID", "NSU", "TID", contains_keywords=["NSU"]))
            cli_raw = get_row_val(r, "Cliente", "Sacado", "Comprador", contains_keywords=["CLIENTE"])
            m_doc = re.search(r"\(([\d\.\-\/]+)\)\s*(.*)", cli_raw)
            if m_doc:
                doc_cp = clean_digits(m_doc.group(1))
                nom_cp = m_doc.group(2).strip()
            else:
                doc_cp = clean_digits(get_row_val(r, "CPF/CNPJ", "Documento", "CPF", "CNPJ", contains_keywords=["CPF"]))
                nom_cp = cli_raw.strip()

            val_cp = round(
                abs(
                    parse_brl_float(
                        get_row_val(
                            r,
                            "Valor",
                            "Valor Bruto",
                            "Valor Total",
                            "Valor da Transação",
                            "Valor Venda",
                            contains_keywords=["VALOR"],
                        )
                    )
                ),
                2,
            )
            brand_cp = norm_brand(
                get_row_val(
                    r,
                    "Bandeira",
                    "Forma de Pagamento",
                    "Produto",
                    "Cartão",
                    contains_keywords=["BANDEIRA"],
                )
            )
            parc_cp = max(
                1,
                parse_int_safe(
                    get_row_val(
                        r,
                        "Parcelas",
                        "Qtd. Parcelas",
                        "Nº Parcelas",
                        "Numero Parcelas",
                        "Plano",
                        contains_keywords=["PARCELA"],
                    ),
                    default=1,
                ),
            )
            dt_cp = format_date_br(
                get_row_val(
                    r,
                    "Data",
                    "Data da Venda",
                    "Data Transação",
                    "Data/Hora",
                    contains_keywords=["DATA"],
                ),
                "",
            )
            st_cp = classify_transaction_status(get_row_val(r, "Status", "Situação", contains_keywords=["STATUS"]))

            ent = {
                "idx": idx,
                "doc": doc_cp,
                "nome": nom_cp,
                "auth": au,
                "nsu": nsu,
                "val": val_cp,
                "brand": brand_cp,
                "parcelas": parc_cp,
                "dt_br": dt_cp,
                "status": st_cp,
                "used_val_match": False,
            }
            self.entries.append(ent)

            if au:
                self.by_auth[au] = ent
                self.by_auth[au.lstrip("0")] = ent
            if nsu:
                self.by_nsu[nsu] = ent
                self.by_nsu[nsu.lstrip("0")] = ent

    def find_by_auth_or_nsu(self, auth_candidates: list, nsu_candidates: list):
        for a in auth_candidates:
            ca = clean_auth(a)
            if not ca:
                continue
            hit = self.by_auth.get(ca) or self.by_auth.get(ca.lstrip("0"))
            if hit and (hit["doc"] or hit["nome"]):
                return hit
        for n in nsu_candidates:
            cn = clean_digits(n)
            if not cn:
                continue
            hit = self.by_nsu.get(cn) or self.by_nsu.get(cn.lstrip("0"))
            if hit and (hit["doc"] or hit["nome"]):
                return hit
        return None

    def find_by_val_brand_parc(self, val: float, brand: str, parcelas: int, dt_br: str = ""):
        """
        Cruza ControlPay x PayGo x XLSM por:
          - Valor (tolerância de R$ 0,05)
          - Bandeira (Visa, Master, Elo, Amex...)
          - Parcelas (quantidade exata de parcelas)
        """
        val_abs = round(abs(val), 2)
        if val_abs <= 0:
            return None

        brand_target = norm_brand(brand)
        parc_target = max(1, parse_int_safe(parcelas, default=1))
        candidates = []

        for ent in self.entries:
            if not (ent["doc"] or ent["nome"]):
                continue
            if ent["status"] == "Cancelada":
                continue

            val_diff = abs(ent["val"] - val_abs)
            if val_diff > 0.05:
                continue

            # Bandeira deve coincidir quando ambos estiverem preenchidos
            if brand_target != "Outro" and ent["brand"] != "Outro":
                if ent["brand"] != brand_target:
                    continue

            # Parcelas devem coincidir
            if ent["parcelas"] != parc_target:
                continue

            used_rank = 1 if ent["used_val_match"] else 0
            date_rank = 0 if (dt_br and ent["dt_br"] == dt_br) else 1
            exact_val_rank = 0 if val_diff <= 0.01 else 1
            candidates.append((used_rank, exact_val_rank, date_rank, ent["idx"], ent))

        if not candidates:
            return None

        candidates.sort(key=lambda x: x[:4])
        best = candidates[0][4]
        best["used_val_match"] = True
        return best


class AcquirerReconciler:
    """
    Indexa estritamente os registros reais (Confirmados e Cancelados) de Stone (Report)
    e GetNet (CARTÕES). Respeita os ECs da GetNet:
      - 1426773 -> PayGo (cruza com PayGo por Valor + Bandeira + Número do Cartão, pois não há NSU/AUT no PayGo)
      - 4374425 -> Filiais Bauru (SAP 800921)
      - 9529899 -> PayGo (quando na base PayGo) ou Pagar.Me Matriz (quando na base Pagar.Me)
    """

    def __init__(self, df_stone: pd.DataFrame, df_getnet: pd.DataFrame, default_date: str = ""):
        self.items = []
        self.by_acq_auth_nsu = {}
        self.by_acq_auth_dt_val = {}
        self.by_acq_nsu_dt_val = {}
        self.by_acq_auth = {}
        self.by_acq_nsu = {}

        # 1. Indexa Stone (Report) — Confirmadas e Canceladas
        if df_stone is not None and not df_stone.empty:
            for _, r in df_stone.iterrows():
                st_class = classify_transaction_status(get_row_val(r, "ULTIMO STATUS", "STATUS"))
                if not st_class:
                    continue
                auth = clean_auth(get_row_val(r, "CÓDIGO DE AUTORIZAÇÃO", "CODIGO DE AUTORIZACAO", "AUTORIZACAO"))
                nsu = clean_digits(get_row_val(r, "STONE ID", "NSU"))
                card = get_row_val(r, "N DO CARTAO", "Nº DO CARTÃO", "NUMERO DO CARTAO", "CARTAO", contains_keywords=["CARTAO"])
                doc = clean_digits(get_row_val(r, "DOCUMENTO", "CPF/CNPJ"))
                dt_br = format_date_br(get_row_val(r, "DATA DA VENDA", "DATA"), default_date)
                val = round(abs(parse_brl_float(get_row_val(r, "VALOR BRUTO", "VALOR"))), 2)
                if not auth and not nsu and val <= 0:
                    continue
                bandeira_raw = get_row_val(r, "BANDEIRA")
                item = {
                    "idx": len(self.items),
                    "acq": "Stone",
                    "ec": "",
                    "is_bauru_4374425": False,
                    "auth": auth,
                    "nsu": nsu,
                    "cv": nsu,
                    "card": card,
                    "doc": doc,
                    "dt_br": dt_br,
                    "val": val,
                    "bandeira": bandeira_raw,
                    "brand_norm": norm_brand(bandeira_raw),
                    "modalidade": get_row_val(r, "PRODUTO", "MODALIDADE"),
                    "parcelas": get_row_val(r, "N DE PARCELAS", "Nº DE PARCELAS", "PARCELAS"),
                    "status": st_class,
                    "matched": False,
                }
                self._add_item(item)

        # 2. Indexa GetNet (CARTÕES) — Confirmadas e Canceladas reais do arquivo
        if df_getnet is not None and not df_getnet.empty:
            for _, r in df_getnet.iterrows():
                st_class = classify_transaction_status(
                    get_row_val(
                        r,
                        "STATUS DA TRANSAÇÃO",
                        "STATUS DA TRANSACAO",
                        "STATUS",
                        contains_keywords=["STATUS"],
                    )
                )
                if not st_class:
                    continue

                ec_col_raw = get_row_val(
                    r,
                    "ESTABELECIMENTO",
                    "ESTABELECIMENTO COMERCIAL",
                    "CÓDIGO DO ESTABELECIMENTO",
                    "CODIGO DO ESTABELECIMENTO",
                    "NÚMERO DO ESTABELECIMENTO",
                    "NUMERO DO ESTABELECIMENTO",
                    "EC",
                    "FILIAL",
                    contains_keywords=["ESTABELECIMENTO"],
                )
                ec_sec_raw = safe_str(r.get("__SECTION_EC__")) if "__SECTION_EC__" in r.index else ""
                ec_val = extract_known_ec(ec_col_raw) or clean_digits(ec_col_raw) or extract_known_ec(ec_sec_raw)
                if not ec_val:
                    for col_name in r.index:
                        if col_name != "__SECTION_EC__":
                            cand_ec = extract_known_ec(r.get(col_name))
                            if cand_ec:
                                ec_val = cand_ec
                                break

                is_bauru_4374425 = (EC_GETNET_BAURU_FILIAIS in ec_val)

                auth = clean_auth(
                    get_row_val(
                        r,
                        "NÚMERO DE AUTORIZAÇÃO (AUT)",
                        "NUMERO DE AUTORIZACAO (AUT)",
                        "Nº DE AUTORIZAÇÃO (AUT)",
                        "AUTORIZAÇÃO (AUT)",
                        "AUTORIZACAO (AUT)",
                        "NÚMERO DE AUTORIZAÇÃO",
                        "NUMERO DE AUTORIZACAO",
                        "AUTORIZAÇÃO",
                        "AUTORIZACAO",
                        contains_keywords=["AUTORIZACAO"],
                    )
                )
                cv = clean_digits(
                    get_row_val(
                        r,
                        "NÚMERO DO COMPROVANTE DE VENDAS (CV)",
                        "NUMERO DO COMPROVANTE DE VENDAS (CV)",
                        "Nº DO COMPROVANTE DE VENDAS (CV)",
                        "COMPROVANTE DE VENDAS (CV)",
                        "COMPROVANTE DE VENDAS",
                        "CV",
                        "NSU",
                        contains_keywords=["COMPROVANTE"],
                    )
                )
                card = get_row_val(
                    r,
                    "NÚMERO DO CARTÃO",
                    "Nº DO CARTÃO",
                    "NUMERO DO CARTAO",
                    "CARTÃO",
                    "CARTAO",
                    contains_keywords=["CARTAO"],
                )
                dt_br = format_date_br(
                    get_row_val(
                        r,
                        "DATA/HORA DA VENDA",
                        "DATA DA VENDA",
                        "DATA VENDA",
                        contains_keywords=["DATA", "VENDA"],
                    ),
                    default_date,
                )
                val = round(
                    abs(
                        parse_brl_float(
                            get_row_val(
                                r,
                                "VALOR BRUTO",
                                "VALOR",
                                contains_keywords=["VALOR", "BRUTO"],
                            )
                        )
                    ),
                    2,
                )
                bandeira_raw = get_row_val(r, "BANDEIRA", contains_keywords=["BANDEIRA"])

                if not auth and not cv and val <= 0 and not card:
                    continue

                item = {
                    "idx": len(self.items),
                    "acq": "GetNet",
                    "ec": ec_val,
                    "is_bauru_4374425": is_bauru_4374425,
                    "auth": auth,
                    "nsu": cv,
                    "cv": cv,
                    "card": card,
                    "doc": "",
                    "dt_br": dt_br,
                    "val": val,
                    "bandeira": bandeira_raw,
                    "brand_norm": norm_brand(bandeira_raw),
                    "modalidade": get_row_val(r, "MODALIDADE", "PRODUTO", contains_keywords=["MODALIDADE"]),
                    "parcelas": get_row_val(r, "PARCELAS", "QTD. PARCELAS", contains_keywords=["PARCELA"]),
                    "status": st_class,
                    "matched": False,
                }
                self._add_item(item)

    def _add_item(self, item: dict):
        self.items.append(item)
        if item["is_bauru_4374425"]:
            return

        acq = item["acq"]
        auth = item["auth"]
        auth_nz = auth.lstrip("0")
        nsu = item["nsu"]
        nsu_nz = nsu.lstrip("0")
        dt_br = item["dt_br"]
        val = item["val"]

        if auth and nsu:
            self.by_acq_auth_nsu.setdefault((acq, auth, nsu), []).append(item)
            self.by_acq_auth_nsu.setdefault((acq, auth_nz, nsu_nz), []).append(item)
            if len(nsu) > 10:
                self.by_acq_auth_nsu.setdefault((acq, auth, nsu[:10]), []).append(item)
                self.by_acq_auth_nsu.setdefault((acq, auth_nz, nsu[:10]), []).append(item)

        if auth and dt_br:
            self.by_acq_auth_dt_val.setdefault((acq, auth, dt_br, val), []).append(item)
            self.by_acq_auth_dt_val.setdefault((acq, auth_nz, dt_br, val), []).append(item)

        if nsu and dt_br:
            self.by_acq_nsu_dt_val.setdefault((acq, nsu, dt_br, val), []).append(item)
            self.by_acq_nsu_dt_val.setdefault((acq, nsu_nz, dt_br, val), []).append(item)
            if len(nsu) > 10:
                self.by_acq_nsu_dt_val.setdefault((acq, nsu[:10], dt_br, val), []).append(item)

        if auth:
            self.by_acq_auth.setdefault((acq, auth), []).append(item)
            self.by_acq_auth.setdefault((acq, auth_nz), []).append(item)

        if nsu:
            self.by_acq_nsu.setdefault((acq, nsu), []).append(item)
            self.by_acq_nsu.setdefault((acq, nsu_nz), []).append(item)
            if len(nsu) > 10:
                self.by_acq_nsu.setdefault((acq, nsu[:10]), []).append(item)

    @staticmethod
    def _pick_unmatched(cands, source_platform: str, st_class: str = "", val: float = None):
        if not cands:
            return None

        valid = []
        for c in cands:
            if c["matched"] or c["is_bauru_4374425"]:
                continue
            if source_platform == "Pagar.Me" and c["ec"] == EC_GETNET_PAYGO:
                continue
            valid.append(c)

        if not valid:
            return None

        def ec_priority(c):
            if c["acq"] != "GetNet":
                return 0
            if source_platform == "PayGo":
                return 0 if c["ec"] == EC_GETNET_PAYGO else (1 if c["ec"] == "" else 2)
            if source_platform == "Pagar.Me":
                return 0 if c["ec"] == EC_GETNET_GATEWAY_9529899 else (1 if c["ec"] == "" else 2)
            return 1

        valid.sort(key=ec_priority)

        for c in valid:
            if st_class and c["status"] != st_class:
                continue
            if val is not None and abs(c["val"] - abs(val)) > 0.05:
                continue
            return c
        for c in valid:
            if val is not None and abs(c["val"] - abs(val)) > 0.05:
                continue
            return c
        for c in valid:
            if st_class and c["status"] != st_class:
                continue
            return c
        return valid[0]

    def match(
        self,
        acq_required: str,
        source_platform: str,
        auth_candidates: list,
        nsu_candidates: list,
        dt_br: str = "",
        val: float = None,
        st_class: str = "",
        strict_only: bool = False,
    ):
        if acq_required not in ("Stone", "GetNet"):
            return None

        auths = []
        for a in auth_candidates:
            ca = clean_auth(a)
            if ca and ca not in auths:
                auths.append(ca)
                if ca.lstrip("0") and ca.lstrip("0") not in auths:
                    auths.append(ca.lstrip("0"))

        nsus = []
        for n in nsu_candidates:
            cn = clean_digits(n)
            if cn and cn not in nsus:
                nsus.append(cn)
                if cn.lstrip("0") and cn.lstrip("0") not in nsus:
                    nsus.append(cn.lstrip("0"))
                if len(cn) > 10 and cn[:10] not in nsus:
                    nsus.append(cn[:10])

        val_abs = round(abs(val), 2) if val is not None else None
        hit = None

        for a in auths:
            for n in nsus:
                hit = self._pick_unmatched(
                    self.by_acq_auth_nsu.get((acq_required, a, n)),
                    source_platform,
                    st_class,
                    val_abs,
                )
                if hit:
                    break
            if hit:
                break

        if not hit and dt_br and val_abs is not None:
            for a in auths:
                hit = self._pick_unmatched(
                    self.by_acq_auth_dt_val.get((acq_required, a, dt_br, val_abs)),
                    source_platform,
                    st_class,
                    val_abs,
                )
                if hit:
                    break

        if not hit and dt_br and val_abs is not None:
            for n in nsus:
                hit = self._pick_unmatched(
                    self.by_acq_nsu_dt_val.get((acq_required, n, dt_br, val_abs)),
                    source_platform,
                    st_class,
                    val_abs,
                )
                if hit:
                    break

        if strict_only:
            if hit:
                hit["matched"] = True
            return hit

        if not hit:
            for a in auths:
                hit = self._pick_unmatched(
                    self.by_acq_auth.get((acq_required, a)),
                    source_platform,
                    st_class,
                    val_abs,
                )
                if hit:
                    break

        if not hit:
            for n in nsus:
                hit = self._pick_unmatched(
                    self.by_acq_nsu.get((acq_required, n)),
                    source_platform,
                    st_class,
                    val_abs,
                )
                if hit:
                    break

        if hit:
            hit["matched"] = True
        return hit

    def match_getnet_by_val_brand_card(
        self,
        val: float,
        brand: str,
        card: str,
        dt_br: str = "",
        st_class: str = "",
        prefer_ec_1426773: bool = True,
    ):
        """
        Regra específica EC 1426773 (GetNet) x PayGo:
        Cruza sempre por Valor + Bandeira + Número do Cartão.
        """
        val_abs = round(abs(val), 2)
        brand_target = norm_brand(brand)
        scored_candidates = []

        for it in self.items:
            if it["matched"] or it["acq"] != "GetNet" or it["is_bauru_4374425"]:
                continue
            if prefer_ec_1426773 and it["ec"] not in (EC_GETNET_PAYGO, ""):
                continue

            val_diff = abs(it["val"] - val_abs)
            if val_diff > 0.05:
                continue

            if brand_target != "Outro" and it["brand_norm"] != "Outro":
                if it["brand_norm"] != brand_target:
                    continue

            c_score = card_match_score(card, it["card"])
            if c_score <= 0:
                continue

            ec_rank = 0 if it["ec"] == EC_GETNET_PAYGO else 1
            date_rank = 0 if (dt_br and it["dt_br"] == dt_br) else 1
            status_rank = 0 if (st_class and it["status"] == st_class) else 1
            exact_val_rank = 0 if val_diff <= 0.01 else 1
            scored_candidates.append(
                (ec_rank, -c_score, exact_val_rank, date_rank, status_rank, it["idx"], it)
            )

        if not scored_candidates:
            return None

        scored_candidates.sort(key=lambda x: x[:6])
        best = scored_candidates[0][6]
        best["matched"] = True
        return best

    def get_unmatched_getnet_bauru(self):
        res = []
        for it in self.items:
            if not it["matched"] and it["acq"] == "GetNet" and it["is_bauru_4374425"]:
                it["matched"] = True
                res.append(it)
        return res

    def get_unmatched_acquirer_items(self):
        return [it for it in self.items if not it["matched"]]


def update_xlsm_dados_adquirentes(
    xlsm_bytes: bytes,
    df_novos: pd.DataFrame = None,
    overwrite_status_map: dict = None,
    cp_index: ControlPayIndex = None,
    sap_idx=None,
) -> bytes:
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

        def set_row_cell(row_el, col_let: str, r_num: int, val):
            ref_target = f"{col_let}{r_num}"
            for existing_c in list(row_el):
                if existing_c.attrib.get("r") == ref_target:
                    row_el.remove(existing_c)
                    break
            row_el.append(make_inline_cell(ref_target, val))

        # Enriquecimento retroativo de linhas existentes na aba Dados_Adquirentes que estejam com SAP 800921 / SINIMPLANTE
        if cp_index is not None and sap_idx is not None:
            for row_el in list(sheet_data):
                r_num = parse_int_safe(row_el.attrib.get("r"), 0)
                if r_num <= 4:
                    continue
                vals_map = {}
                for c_el in list(row_el):
                    ref = c_el.attrib.get("r", "")
                    c_let = "".join(ch for ch in ref if ch.isalpha())
                    vals_map[c_let] = read_cell_text(c_el)

                plat_v = norm_text(vals_map.get("A", ""))
                nome_v = norm_text(vals_map.get("L", ""))
                sap_v = clean_digits(vals_map.get("N", ""))
                if plat_v == "PAYGO" and (sap_v == "800921" or nome_v in ("", "SINIMPLANTE", "CLIENTE NAO LOCALIZADO")):
                    val_f = parse_brl_float(vals_map.get("E", "0"))
                    brand_v = vals_map.get("H", "")
                    parc_v = parse_int_safe(vals_map.get("K", "1"), default=1)
                    dt_v = format_date_br(vals_map.get("B", ""), "")
                    auth_v = vals_map.get("C", "")
                    nsu_v = vals_map.get("F", "")

                    cp_hit = cp_index.find_by_auth_or_nsu([auth_v], [nsu_v]) or cp_index.find_by_val_brand_parc(
                        val=val_f, brand=brand_v, parcelas=parc_v, dt_br=dt_v
                    )
                    if cp_hit:
                        (new_sap, new_nome, new_doc, new_cid, new_est), _ = resolve_sap_id(
                            sap_idx, cp_hit["doc"], cp_hit["nome"], ""
                        )
                        if new_sap != 800921:
                            set_row_cell(row_el, "L", r_num, new_nome)
                            set_row_cell(row_el, "M", r_num, new_doc or cp_hit["doc"])
                            set_row_cell(row_el, "N", r_num, new_sap)
                            set_row_cell(row_el, "S", r_num, new_cid)
                            set_row_cell(row_el, "T", r_num, "-")
                            set_row_cell(row_el, "Y", r_num, new_est)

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
    plataforma,
    data_venda,
    auth_code,
    adquirente,
    valor,
    nsu,
    bandeira,
    cartao,
    parcelas,
    metodo_pgto,
    sap_idx,
    doc_val="",
    nom_val="",
    em_val="",
    data_lanc="",
    ref_host2_override="",
    status_transacao="Confirmada",
    force_sap_800921=False,
    override_nome="",
    override_cidade="",
    override_estado="",
    desc_prefix="",
):
    if force_sap_800921:
        sap_id = 800921
        sap_nome = override_nome or safe_str(nom_val) or "FILIAIS BAURU - EC 4374425"
        sap_doc = safe_str(doc_val)
        cidade = override_cidade or "Bauru"
        estado = override_estado or "São Paulo"
    else:
        (sap_id, sap_nome, sap_doc, cidade, estado), _ = resolve_sap_id(sap_idx, doc_val, nom_val, em_val)

    br_norm = norm_brand(bandeira)
    acq_norm = norm_adquirente(adquirente)

    # Sempre que Adquirente for Pagarme, Plataforma é Filiais
    plat_norm = "Filiais" if norm_text(acq_norm) == "PAGARME" else safe_str(plataforma)

    # Preserva exatamente os códigos reais (nunca inventa número para PEDIDOS)
    ped_final = clean_auth(auth_code)
    ref1_final = clean_auth(nsu)
    ref2_final = clean_auth(ref_host2_override) or ref1_final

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
    valor_final = round(abs(valor), 2)

    partes_desc = []
    if desc_prefix:
        partes_desc.append(desc_prefix)
    if is_cancelada:
        partes_desc.append("ESTORNO / TRANSAÇÃO CANCELADA")
    if sap_id == 800921 and not force_sap_800921:
        partes_desc.append("NÃO LOCALIZADO BASE SAP (800921)")
    desc_final = " — ".join(partes_desc) if partes_desc else "-"

    alerta = None
    if sap_id == 800921 and not force_sap_800921:
        alerta = {
            "Plataforma": plat_norm,
            "Adquirente": acq_norm,
            "Status_Transacao": st_trans_final,
            "Cod_Autorizacao": ped_final,
            "NSU": ref1_final,
            "Cliente_Extrato": safe_str(nom_val) or "NÃO IDENTIFICADO",
            "CPF_CNPJ": safe_str(doc_val),
            "Bandeira": br_norm,
            "Valor": valor_final,
            "ID_Atribuido": 800921,
        }

    reg = {
        "PLATAFORMA": plat_norm,
        "TRANSACAO": data_venda_br,
        "PEDIDOS": ped_final,
        "ADQUIRENTE": acq_norm,
        "VALOR": valor_final,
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
                with st.spinner("Lendo bases, realizando batimentos por EC/adquirente e vinculando ID SAP..."):
                    sap_idx = build_sap_index(f_sap.getvalue())
                    cp_index = ControlPayIndex(f_cp.getvalue() if f_cp else None)
                    data_lanc = datetime.date.today().strftime("%d/%m/%Y")

                    df_st = (
                        fast_read_excel_xml(f_stone.getvalue(), sheet_name="Report", sheet_idx=1, header_row=1)
                        if f_stone
                        else pd.DataFrame()
                    )
                    df_get = (
                        fast_read_excel_xml(
                            f_getnet.getvalue(),
                            sheet_name="CARTÕES",
                            sheet_idx=1,
                            header_row=8,
                            auto_header_keywords=["AUTORIZACAO", "COMPROVANTE DE VENDAS", "VALOR BRUTO"],
                            track_section_ec=True,
                        )
                        if f_getnet
                        else pd.DataFrame()
                    )

                    reconciler = AcquirerReconciler(
                        df_stone=df_st,
                        df_getnet=df_get,
                        default_date=data_lanc,
                    )

                    registros = []
                    alertas_800921 = []
                    divergencias_batimento = []
                    chaves_vistas = set()

                    def add_if_unique(reg, alerta, unique_token=""):
                        auth_k = clean_auth(reg["PEDIDOS"])
                        nsu_k = clean_digits(reg["REF. HOST"])
                        val_k = round(reg["VALOR"], 2)
                        dt_k = reg["TRANSACAO"]
                        st_k = reg["STATUS TRANSACAO"]
                        acq_k = reg["ADQUIRENTE"]
                        chave = unique_token or (
                            (acq_k, auth_k, nsu_k, dt_k, val_k, st_k)
                            if (auth_k or nsu_k)
                            else None
                        )
                        if chave and chave in chaves_vistas:
                            return
                        if chave:
                            chaves_vistas.add(chave)
                        registros.append(reg)
                        if alerta:
                            alertas_800921.append(alerta)

                    # ==========================================================
                    # ETAPA A: PREPARAÇÃO DAS TRANSAÇÕES PAYGO E PAGAR.ME MATRIZ
                    # ==========================================================
                    paygo_rows = []
                    if f_paygo:
                        df_pg = read_csv_smart(f_paygo.getvalue())
                        for _, r in df_pg.iterrows():
                            st_class = classify_transaction_status(get_row_val(r, "STATUS TRANSACAO", "STATUS"))
                            if not st_class:
                                continue

                            ref_h1 = clean_auth(get_row_val(r, "REF. HOST", "REF HOST"))
                            ref_h2 = clean_auth(get_row_val(r, "REF. HOST2", "REF HOST2"))
                            pedido_pg = clean_auth(get_row_val(r, "PEDIDO", "PEDIDOS"))
                            nsu_col = clean_digits(get_row_val(r, "NSU", "NSU HOST"))
                            nom_val = get_row_val(r, "NOME CLIENTE")
                            dt_venda_br = format_date_br(get_row_val(r, "TRANSACAO"), data_lanc)
                            valor = abs(parse_brl_float(get_row_val(r, "VALOR")))
                            bandeira_pg = get_row_val(r, "BANDEIRA") or get_row_val(r, "PRODUTO")
                            parcelas_pg = get_row_val(r, "PARCELAS")
                            cartao_pg = get_row_val(
                                r,
                                "CARTAO",
                                "CARTÃO",
                                "N DO CARTAO",
                                "Nº DO CARTÃO",
                                "NUMERO DO CARTAO",
                                "NÚMERO DO CARTÃO",
                                contains_keywords=["CARTAO"],
                            )

                            acq_raw_pg = get_row_val(r, "ADQUIRENTE")
                            acq_req = "GetNet" if acq_raw_pg == "" else norm_adquirente(acq_raw_pg)

                            paygo_rows.append({
                                "raw": r,
                                "st_class": st_class,
                                "acq_req": acq_req,
                                "auth_cands": [ref_h1, pedido_pg, ref_h2],
                                "nsu_cands": [nsu_col, ref_h2, ref_h1],
                                "ref_h1": ref_h1,
                                "ref_h2": ref_h2,
                                "pedido_pg": pedido_pg,
                                "nom_val": nom_val,
                                "dt_venda_br": dt_venda_br,
                                "valor": valor,
                                "bandeira_pg": bandeira_pg,
                                "parcelas_pg": parcelas_pg,
                                "cartao_pg": cartao_pg,
                                "hit": None,
                            })

                    pagarme_matriz_rows = []
                    for fp in f_pagarme:
                        df_p = read_csv_smart(fp.getvalue())
                        fname_is_filial = "FILIAL" in norm_text(fp.name)

                        for _, r in df_p.iterrows():
                            st_class = classify_transaction_status(get_row_val(r, "Status"))
                            if not st_class:
                                continue

                            auth_code = clean_auth(get_row_val(r, "Acquirer_Authorization_Code", "Authorization_Code"))
                            nsu_val = clean_digits(get_row_val(r, "NSU"))
                            doc_val = clean_digits(get_row_val(r, "Customer_Document"))
                            nom_val = get_row_val(r, "Customer_Name")
                            em_val = get_row_val(r, "Customer_Email")
                            dt_venda_br = format_date_br(get_row_val(r, "Created_Date"), data_lanc)

                            raw_paid = get_row_val(r, "Paid_Amount_In_Cents") or get_row_val(r, "Amount_In_Cents")
                            valor = abs(parse_brl_float(raw_paid)) / 100.0

                            acq_raw = get_row_val(r, "Acquirer")
                            acq_norm_csv = norm_adquirente(acq_raw) if acq_raw else ("Pagarme" if fname_is_filial else "")
                            is_pagarme_filiais = fname_is_filial or (norm_text(acq_norm_csv) == "PAGARME")

                            cp_hit = cp_index.find_by_auth_or_nsu([auth_code], [nsu_val])
                            if cp_hit:
                                doc_val = doc_val or cp_hit["doc"]
                                nom_val = nom_val or cp_hit["nome"]

                            p6 = clean_digits(get_row_val(r, "Card_First_Six_Digits"))
                            p4 = clean_digits(get_row_val(r, "Card_Last_Four_Digits"))
                            card_csv = f"{p6}******{p4}" if (p6 or p4) else ""

                            if is_pagarme_filiais:
                                reg, alerta = build_registro(
                                    plataforma="Filiais",
                                    data_venda=dt_venda_br,
                                    auth_code=auth_code,
                                    adquirente="Pagarme",
                                    valor=valor,
                                    nsu=nsu_val,
                                    bandeira=get_row_val(r, "Card_Brand"),
                                    cartao=card_csv,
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
                            else:
                                pagarme_matriz_rows.append({
                                    "raw": r,
                                    "st_class": st_class,
                                    "acq_req": acq_norm_csv,
                                    "auth_code": auth_code,
                                    "nsu_val": nsu_val,
                                    "doc_val": doc_val,
                                    "nom_val": nom_val,
                                    "em_val": em_val,
                                    "dt_venda_br": dt_venda_br,
                                    "valor": valor,
                                    "card_csv": card_csv,
                                    "hit": None,
                                })

                    # PASS 1 (Estrito): PayGo e Pagar.Me Matriz buscam par exato por Auth/NSU
                    for item_pg in paygo_rows:
                        item_pg["hit"] = reconciler.match(
                            acq_required=item_pg["acq_req"],
                            source_platform="PayGo",
                            auth_candidates=item_pg["auth_cands"],
                            nsu_candidates=item_pg["nsu_cands"],
                            dt_br=item_pg["dt_venda_br"],
                            val=item_pg["valor"],
                            st_class=item_pg["st_class"],
                            strict_only=True,
                        )
                    for item_pm in pagarme_matriz_rows:
                        item_pm["hit"] = reconciler.match(
                            acq_required=item_pm["acq_req"],
                            source_platform="Pagar.Me",
                            auth_candidates=[item_pm["auth_code"]],
                            nsu_candidates=[item_pm["nsu_val"]],
                            dt_br=item_pm["dt_venda_br"],
                            val=item_pm["valor"],
                            st_class=item_pm["st_class"],
                            strict_only=True,
                        )

                    # PASS 2 (Fallback Auth/NSU isolado)
                    for item_pg in paygo_rows:
                        if item_pg["hit"] is None:
                            item_pg["hit"] = reconciler.match(
                                acq_required=item_pg["acq_req"],
                                source_platform="PayGo",
                                auth_candidates=item_pg["auth_cands"],
                                nsu_candidates=item_pg["nsu_cands"],
                                dt_br=item_pg["dt_venda_br"],
                                val=item_pg["valor"],
                                st_class=item_pg["st_class"],
                                strict_only=False,
                            )
                    for item_pm in pagarme_matriz_rows:
                        if item_pm["hit"] is None:
                            item_pm["hit"] = reconciler.match(
                                acq_required=item_pm["acq_req"],
                                source_platform="Pagar.Me",
                                auth_candidates=[item_pm["auth_code"]],
                                nsu_candidates=[item_pm["nsu_val"]],
                                dt_br=item_pm["dt_venda_br"],
                                val=item_pm["valor"],
                                st_class=item_pm["st_class"],
                                strict_only=False,
                            )

                    # PASS 3 (Regra EC 1426773 GetNet x PayGo):
                    # Cruza sempre por Valor + Bandeira + Número do Cartão.
                    for item_pg in paygo_rows:
                        if item_pg["hit"] is None and item_pg["acq_req"] == "GetNet":
                            item_pg["hit"] = reconciler.match_getnet_by_val_brand_card(
                                val=item_pg["valor"],
                                brand=item_pg["bandeira_pg"],
                                card=item_pg["cartao_pg"],
                                dt_br=item_pg["dt_venda_br"],
                                st_class=item_pg["st_class"],
                                prefer_ec_1426773=True,
                            )
                            if item_pg["hit"] is None:
                                item_pg["hit"] = reconciler.match_getnet_by_val_brand_card(
                                    val=item_pg["valor"],
                                    brand=item_pg["bandeira_pg"],
                                    card=item_pg["cartao_pg"],
                                    dt_br=item_pg["dt_venda_br"],
                                    st_class=item_pg["st_class"],
                                    prefer_ec_1426773=False,
                                )

                    # ==========================================================
                    # ETAPA B: CONSOLIDAÇÃO PAYGO (PLATAFORMA = 'PayGo' SEMPRE)
                    # Cruza também com ControlPay por Autorização/NSU e, quando
                    # ausente (caso das 6 vendas GetNet EC 1426773 / SINIMPLANTE),
                    # cruza ControlPay x PayGo x XLSM x Base ID SAP por:
                    #   Valor + Bandeira + Parcelas
                    # ==========================================================
                    for item_pg in paygo_rows:
                        r = item_pg["raw"]
                        acq_hit = item_pg["hit"]
                        if not acq_hit:
                            divergencias_batimento.append({
                                "Origem": "PayGo",
                                "Adquirente_PayGo": item_pg["acq_req"] or "Vazia",
                                "Data_Venda": item_pg["dt_venda_br"],
                                "Cod_Autorizacao": item_pg["ref_h1"] or item_pg["pedido_pg"],
                                "NSU": item_pg["ref_h2"] or item_pg["ref_h1"],
                                "Cartao": item_pg["cartao_pg"],
                                "Bandeira": norm_brand(item_pg["bandeira_pg"]),
                                "Valor": round(item_pg["valor"], 2),
                                "Status": item_pg["st_class"],
                                "Motivo": "Ausente no extrato Stone / GetNet (não lançado no XLSM)",
                            })
                            continue

                        acq_final = acq_hit["acq"]  # "GetNet" ou "Stone"
                        auth_search = item_pg["ref_h1"] or item_pg["pedido_pg"] or item_pg["ref_h2"]
                        auth_final = acq_hit["auth"] or auth_search
                        cartao_final = acq_hit["card"] or item_pg["cartao_pg"]
                        ref1_final = acq_hit["cv"] or item_pg["ref_h1"]
                        ref2_final = acq_hit["cv"] or item_pg["ref_h2"] or ref1_final
                        bandeira_final = acq_hit["bandeira"] or item_pg["bandeira_pg"]
                        parcelas_final = acq_hit["parcelas"] or item_pg["parcelas_pg"]
                        dt_final = acq_hit["dt_br"] or item_pg["dt_venda_br"]
                        doc_val = acq_hit["doc"]
                        nom_val = item_pg["nom_val"]
                        st_final = (
                            "Cancelada"
                            if (item_pg["st_class"] == "Cancelada" or acq_hit["status"] == "Cancelada")
                            else "Confirmada"
                        )

                        # 1º: Tenta ControlPay por Código de Autorização / NSU
                        cp_hit = cp_index.find_by_auth_or_nsu(
                            [auth_final, auth_search, item_pg["pedido_pg"]],
                            [ref1_final, ref2_final],
                        )
                        # 2º: Fallback obrigatório para as 6 vendas GetNet/PayGo (SINIMPLANTE):
                        # Cruza ControlPay por Valor + Bandeira + Parcelas para localizar o cliente e o ID SAP
                        if not cp_hit or norm_text(nom_val) in ("", "SINIMPLANTE"):
                            cp_val_hit = cp_index.find_by_val_brand_parc(
                                val=item_pg["valor"],
                                brand=bandeira_final,
                                parcelas=parcelas_final,
                                dt_br=dt_final,
                            )
                            if cp_val_hit:
                                cp_hit = cp_val_hit

                        if cp_hit:
                            doc_val = doc_val or cp_hit["doc"]
                            if norm_text(nom_val) in ("", "SINIMPLANTE") and cp_hit["nome"]:
                                nom_val = cp_hit["nome"]

                        reg, alerta = build_registro(
                            plataforma="PayGo",
                            data_venda=dt_final,
                            auth_code=auth_final,
                            adquirente=acq_final,
                            valor=item_pg["valor"],
                            nsu=ref1_final,
                            bandeira=bandeira_final,
                            cartao=cartao_final,
                            parcelas=parcelas_final,
                            metodo_pgto=acq_hit["modalidade"] or get_row_val(r, "METODO PGTO") or get_row_val(r, "PRODUTO"),
                            sap_idx=sap_idx,
                            doc_val=doc_val,
                            nom_val=nom_val,
                            data_lanc=data_lanc,
                            ref_host2_override=ref2_final,
                            status_transacao=st_final,
                        )
                        add_if_unique(reg, alerta, unique_token=f"ACQ_{acq_hit['idx']}")

                    # ==========================================================
                    # ETAPA C: CONSOLIDAÇÃO PAGAR.ME MATRIZ (PLATAFORMA = 'Pagar.Me')
                    # ==========================================================
                    for item_pm in pagarme_matriz_rows:
                        r = item_pm["raw"]
                        acq_hit = item_pm["hit"]
                        if not acq_hit:
                            divergencias_batimento.append({
                                "Origem": "Pagar.me (Matriz)",
                                "Adquirente_CSV": item_pm["acq_req"] or "Não informada",
                                "Data_Venda": item_pm["dt_venda_br"],
                                "Cod_Autorizacao": item_pm["auth_code"],
                                "NSU": item_pm["nsu_val"],
                                "Cartao": item_pm["card_csv"],
                                "Bandeira": norm_brand(get_row_val(r, "Card_Brand")),
                                "Valor": round(item_pm["valor"], 2),
                                "Status": item_pm["st_class"],
                                "Motivo": "Ausente no extrato Stone / GetNet (não lançado no XLSM)",
                            })
                            continue

                        acq_final = acq_hit["acq"]
                        auth_final = acq_hit["auth"] if acq_final == "GetNet" else (acq_hit["auth"] or item_pm["auth_code"])
                        cartao_final = acq_hit["card"] or item_pm["card_csv"]
                        ref1_final = acq_hit["cv"] or item_pm["nsu_val"]
                        ref2_final = acq_hit["cv"] or ref1_final
                        doc_final = item_pm["doc_val"] or acq_hit["doc"]
                        nom_final = item_pm["nom_val"]
                        bandeira_final = acq_hit["bandeira"] or get_row_val(r, "Card_Brand")
                        parcelas_final = acq_hit["parcelas"] or get_row_val(r, "Installments")
                        dt_final = acq_hit["dt_br"] or item_pm["dt_venda_br"]
                        st_final = (
                            "Cancelada"
                            if (item_pm["st_class"] == "Cancelada" or acq_hit["status"] == "Cancelada")
                            else "Confirmada"
                        )

                        # Se ainda não localizou na Base ID SAP, tenta fallback no ControlPay por Valor + Bandeira + Parcelas
                        (sap_check, _, _, _, _), _ = resolve_sap_id(sap_idx, doc_final, nom_final, item_pm["em_val"])
                        if sap_check == 800921:
                            cp_val_hit = cp_index.find_by_val_brand_parc(
                                val=item_pm["valor"],
                                brand=bandeira_final,
                                parcelas=parcelas_final,
                                dt_br=dt_final,
                            )
                            if cp_val_hit:
                                doc_final = cp_val_hit["doc"] or doc_final
                                nom_final = cp_val_hit["nome"] or nom_final

                        reg, alerta = build_registro(
                            plataforma="Pagar.Me",
                            data_venda=dt_final,
                            auth_code=auth_final,
                            adquirente=acq_final,
                            valor=item_pm["valor"],
                            nsu=ref1_final,
                            bandeira=bandeira_final,
                            cartao=cartao_final,
                            parcelas=parcelas_final,
                            metodo_pgto=acq_hit["modalidade"] or get_row_val(r, "Payment_Method"),
                            sap_idx=sap_idx,
                            doc_val=doc_final,
                            nom_val=nom_final,
                            em_val=item_pm["em_val"],
                            data_lanc=data_lanc,
                            ref_host2_override=ref2_final,
                            status_transacao=st_final,
                        )
                        add_if_unique(reg, alerta, unique_token=f"ACQ_{acq_hit['idx']}")

                    # ==========================================================
                    # ETAPA D: GETNET — ESTABELECIMENTO COMERCIAL 4374425 (FILIAIS BAURU)
                    # ==========================================================
                    for bauru_item in reconciler.get_unmatched_getnet_bauru():
                        auth_b = bauru_item["auth"]
                        cv_b = bauru_item["cv"]
                        reg, alerta = build_registro(
                            plataforma="Filiais",
                            data_venda=bauru_item["dt_br"] or data_lanc,
                            auth_code=auth_b,
                            adquirente="GetNet",
                            valor=bauru_item["val"],
                            nsu=cv_b,
                            bandeira=bauru_item["bandeira"],
                            cartao=bauru_item["card"],
                            parcelas=bauru_item["parcelas"],
                            metodo_pgto=bauru_item["modalidade"],
                            sap_idx=sap_idx,
                            data_lanc=data_lanc,
                            ref_host2_override=cv_b,
                            status_transacao=bauru_item["status"],
                            force_sap_800921=True,
                            override_nome="FILIAIS BAURU - EC 4374425",
                            override_cidade="Bauru",
                            override_estado="São Paulo",
                        )
                        add_if_unique(reg, alerta, unique_token=f"ACQ_{bauru_item['idx']}")

                    # Eventuais vendas reais da Stone ou GetNet (fora EC 4374425) que não bateram com PayGo/Pagar.me
                    for sobra in reconciler.get_unmatched_acquirer_items():
                        divergencias_batimento.append({
                            "Origem": f"Extrato {sobra['acq']}" + (f" (EC {sobra['ec']})" if sobra.get("ec") else ""),
                            "Adquirente_CSV": sobra["acq"],
                            "Data_Venda": sobra["dt_br"],
                            "Cod_Autorizacao": sobra["auth"],
                            "NSU": sobra["cv"],
                            "Cartao": sobra["card"],
                            "Bandeira": sobra["brand_norm"],
                            "Valor": round(sobra["val"], 2),
                            "Status": sobra["status"],
                            "Motivo": "Presente na adquirente, mas ausente no PayGo e Pagar.me Matriz",
                        })

                    df_novos = pd.DataFrame(registros)
                    xlsm_out = update_xlsm_dados_adquirentes(
                        f_xlsm.getvalue(),
                        df_novos=df_novos,
                        cp_index=cp_index,
                        sap_idx=sap_idx,
                    )

                    qtd_conf = int((df_novos["STATUS TRANSACAO"] == "Confirmada").sum()) if not df_novos.empty else 0
                    qtd_canc = int((df_novos["STATUS TRANSACAO"] == "Cancelada").sum()) if not df_novos.empty else 0
                    val_conf = float(df_novos.loc[df_novos["STATUS TRANSACAO"] == "Confirmada", "VALOR"].sum()) if not df_novos.empty else 0.0
                    val_canc = float(df_novos.loc[df_novos["STATUS TRANSACAO"] == "Cancelada", "VALOR"].sum()) if not df_novos.empty else 0.0

                    m1, m2, m3, m4 = st.columns(4)
                    m1.metric("Confirmadas / Aprovadas", f"{qtd_conf}")
                    m2.metric(
                        "Canceladas (Estornos)",
                        f"{qtd_canc}",
                        delta=f"R$ {val_canc:,.2f}" if qtd_canc else None,
                        delta_color="off",
                    )
                    m3.metric("Valor Bruto (Aprovadas)", f"R$ {val_conf:,.2f}")
                    m4.metric("Alertas ID 800921", f"{len(alertas_800921)}")

                    if divergencias_batimento:
                        st.warning(
                            f"🔎 {len(divergencias_batimento)} divergência(s) de batimento (não lançadas no XLSM por falta de par exato):"
                        )
                        st.dataframe(pd.DataFrame(divergencias_batimento), use_container_width=True)

                    if alertas_800921:
                        st.warning(
                            f"⚠️ {len(alertas_800921)} transação(ões) sem vínculo na Base ID SAP receberam o ID **800921** "
                            "(além das vendas da GetNet EC 4374425 - Filiais Bauru):"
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