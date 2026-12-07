import os
import io
import re
import math
import base64
import zipfile
import unicodedata
import datetime
from decimal import Decimal, ROUND_HALF_UP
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

SIN_LOGIN_ONLY_CSS = """
<style>
section[data-testid="stSidebar"],
[data-testid="collapsedControl"],
[data-testid="stSidebarCollapsedControl"] {
    display: none !important;
}

.block-container {
    max-width: 1180px !important;
    padding-top: 5.5rem !important;
    padding-bottom: 2.5rem !important;
}

/* Oculta cartões de cabeçalho externos na tela de login para exibir apenas o card de autenticação */
.sin-header-card,
[data-testid="stMainBlockContainer"] div[style*="border-top: 4px"],
[data-testid="stMainBlockContainer"] div[style*="border-top:4px"] {
    display: none !important;
}

/* Garante proporção equilibrada do card de login independente das colunas internas */
div[data-testid="stForm"] {
    width: 100% !important;
    min-width: 380px !important;
    max-width: 450px !important;
    margin: 0 auto !important;
    padding: 32px 32px 28px 32px !important;
    box-shadow: 0 8px 24px rgba(11, 30, 54, 0.08) !important;
}

div[data-testid="stForm"] h1,
div[data-testid="stForm"] h2,
div[data-testid="stForm"] h3 {
    font-size: 24px !important;
    line-height: 1.25 !important;
    white-space: nowrap !important;
    margin-bottom: 18px !important;
}

div[data-testid="stForm"] [data-testid="stFormSubmitButton"] button {
    width: 100% !important;
    margin-top: 0.5rem !important;
}

@media (max-width: 480px) {
    div[data-testid="stForm"] {
        min-width: 92vw !important;
        padding: 24px 20px !important;
    }
    div[data-testid="stForm"] h1,
    div[data-testid="stForm"] h2,
    div[data-testid="stForm"] h3 {
        font-size: 20px !important;
        white-space: normal !important;
    }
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
      - 100: sequência completa de dígitos visíveis idêntica (ex.: BIN 6 dígitos + últimos 4 dígitos)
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

                # Para EC 1426773 (PayGo), permite indexar mesmo sem AUT/CV desde que haja valor/cartão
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
        # EC 4374425 (Filiais Bauru) não entra nos índices de cruzamento PayGo / Pagar.Me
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
        """
        Seleciona candidato não pareado respeitando a afinidade do EC da GetNet:
          - PayGo -> prefere EC 1426773 (e evita roubar EC 9529899 se houver 1426773)
          - Pagar.Me -> prefere EC 9529899 (e não pega EC 1426773 que é exclusivo PayGo)
        """
        if not cands:
            return None

        valid = []
        for c in cands:
            if c["matched"] or c["is_bauru_4374425"]:
                continue
            # EC 1426773 é sempre PayGo (nunca Pagar.Me)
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

        # Nível 1 (Estrito): Adquirente + Auth + NSU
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

        # Nível 2 (Estrito): Adquirente + Auth + Data + Valor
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

        # Nível 3 (Estrito): Adquirente + NSU + Data + Valor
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

        # Nível 4 (Fallback): Adquirente + Auth (validando valor se disponível)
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

        # Nível 5 (Fallback): Adquirente + NSU (validando valor se disponível)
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
        Como não há NSU e Código de Autorização no PayGo para esse EC,
        cruza sempre por: Valor + Bandeira + Número do Cartão.
        """
        val_abs = round(abs(val), 2)
        brand_target = norm_brand(brand)
        scored_candidates = []

        for it in self.items:
            if it["matched"] or it["acq"] != "GetNet" or it["is_bauru_4374425"]:
                continue
            if prefer_ec_1426773 and it["ec"] not in (EC_GETNET_PAYGO, ""):
                continue

            # 1. Valor (tolerância de R$ 0,05)
            val_diff = abs(it["val"] - val_abs)
            if val_diff > 0.05:
                continue

            # 2. Bandeira normalizada (Master, Visa, Elo, Amex...)
            if brand_target != "Outro" and it["brand_norm"] != "Outro":
                if it["brand_norm"] != brand_target:
                    continue

            # 3. Número do cartão (BIN + últimos 4 ou últimos 4)
            c_score = card_match_score(card, it["card"])
            if c_score <= 0:
                continue

            # Pontuação para desempatar caso haja mais de um candidato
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
        """Retorna todas as vendas (Confirmadas e Canceladas) da GetNet EC 4374425 (Filiais Bauru)."""
        res = []
        for it in self.items:
            if not it["matched"] and it["acq"] == "GetNet" and it["is_bauru_4374425"]:
                it["matched"] = True
                res.append(it)
        return res

    def get_unmatched_acquirer_items(self):
        return [it for it in self.items if not it["matched"]]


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
                    cp_auth, cp_nsu = index_controlpay(f_cp.getvalue()) if f_cp else ({}, {})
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

                            # No PayGo: ADQUIRENTE vazia (NaN) ou GetNet = GetNet; Stone_v2 = Stone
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

                            cp_hit = cp_auth.get(auth_code) or cp_auth.get(auth_code.lstrip("0")) or cp_nsu.get(nsu_val)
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
                    # Como não há NSU e Código de Autorização no PayGo para esse EC,
                    # cruza sempre por Valor + Bandeira + Número do Cartão.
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
                    # - 6 vendas GetNet (EC 1426773 / 9529899) -> ADQUIRENTE = 'GetNet', PLATAFORMA = 'PayGo'
                    # - 12 vendas Stone_v2 -> ADQUIRENTE = 'Stone', PLATAFORMA = 'PayGo'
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
                        auth_final = (
                            acq_hit["auth"] or auth_search
                            if acq_final == "GetNet"
                            else (acq_hit["auth"] or auth_search)
                        )
                        cartao_final = acq_hit["card"] or item_pg["cartao_pg"]
                        ref1_final = acq_hit["cv"] or item_pg["ref_h1"]
                        ref2_final = acq_hit["cv"] or item_pg["ref_h2"] or ref1_final
                        doc_val = acq_hit["doc"]
                        nom_val = item_pg["nom_val"]
                        st_final = (
                            "Cancelada"
                            if (item_pg["st_class"] == "Cancelada" or acq_hit["status"] == "Cancelada")
                            else "Confirmada"
                        )

                        cp_hit = (
                            cp_auth.get(auth_final)
                            or cp_auth.get(auth_final.lstrip("0"))
                            or cp_auth.get(auth_search)
                            or cp_auth.get(item_pg["pedido_pg"])
                            or cp_nsu.get(clean_digits(ref2_final))
                        )
                        if cp_hit:
                            doc_val = doc_val or cp_hit["doc"]
                            if norm_text(nom_val) in ("", "SINIMPLANTE"):
                                nom_val = cp_hit["nome"]

                        reg, alerta = build_registro(
                            plataforma="PayGo",
                            data_venda=acq_hit["dt_br"] or item_pg["dt_venda_br"],
                            auth_code=auth_final,
                            adquirente=acq_final,
                            valor=item_pg["valor"],
                            nsu=ref1_final,
                            bandeira=acq_hit["bandeira"] or item_pg["bandeira_pg"],
                            cartao=cartao_final,
                            parcelas=acq_hit["parcelas"] or get_row_val(r, "PARCELAS"),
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
                    # Inclui adquirente GetNet (EC 9529899) e Stone com PLATAFORMA = 'Pagar.Me'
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
                        st_final = (
                            "Cancelada"
                            if (item_pm["st_class"] == "Cancelada" or acq_hit["status"] == "Cancelada")
                            else "Confirmada"
                        )

                        reg, alerta = build_registro(
                            plataforma="Pagar.Me",
                            data_venda=acq_hit["dt_br"] or item_pm["dt_venda_br"],
                            auth_code=auth_final,
                            adquirente=acq_final,
                            valor=item_pm["valor"],
                            nsu=ref1_final,
                            bandeira=acq_hit["bandeira"] or get_row_val(r, "Card_Brand"),
                            cartao=cartao_final,
                            parcelas=acq_hit["parcelas"] or get_row_val(r, "Installments"),
                            metodo_pgto=acq_hit["modalidade"] or get_row_val(r, "Payment_Method"),
                            sap_idx=sap_idx,
                            doc_val=doc_final,
                            nom_val=item_pm["nom_val"],
                            em_val=item_pm["em_val"],
                            data_lanc=data_lanc,
                            ref_host2_override=ref2_final,
                            status_transacao=st_final,
                        )
                        add_if_unique(reg, alerta, unique_token=f"ACQ_{acq_hit['idx']}")

                    # ==========================================================
                    # ETAPA D: GETNET — ESTABELECIMENTO COMERCIAL 4374425 (FILIAIS BAURU)
                    # Sempre ADQUIRENTE = 'GetNet', PLATAFORMA = 'Filiais', SAP = 800921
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
                    xlsm_out = update_xlsm_dados_adquirentes(f_xlsm.getvalue(), df_novos=df_novos)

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
# PÁGINA 3: LANÇAMENTO FB75 (CONCILIAÇÃO XLSM x CSV -> ROBÔ SAP VBSCRIPT)
# ==============================================================================
DEPARA_CONTAS_PADRAO_FB75 = {
    "AMEX": "112023",
    "VISA": "112025",
    "MASTER": "112026",
    "ELO": "112028",
}


def _fb75_vbs_escape(s: str) -> str:
    return safe_str(s).replace('"', '""').replace("\r", " ").replace("\n", " ")


def _fb75_parse_decimal(v) -> Decimal:
    if v is None:
        return Decimal("0.00")
    if isinstance(v, Decimal):
        return v.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    if isinstance(v, (int, float)):
        val = float(v)
        if math.isnan(val) or math.isinf(val):
            return Decimal("0.00")
        return Decimal(str(round(val, 2))).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    s = safe_str(v).replace("R$", "").replace(" ", "")
    if not s or s == "-":
        return Decimal("0.00")
    if "," in s and "." in s:
        s = s.replace(".", "").replace(",", ".") if s.rfind(",") > s.rfind(".") else s.replace(",", "")
    elif "," in s:
        s = s.replace(",", ".")
    try:
        return Decimal(s).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    except Exception:
        return Decimal("0.00")


def _fb75_format_sap_brl(val: Decimal) -> str:
    q = val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    neg = q < 0
    q_abs = abs(q)
    inteira, centavos = f"{q_abs:.2f}".split(".")
    partes = []
    while len(inteira) > 3:
        partes.append(inteira[-3:])
        inteira = inteira[:-3]
    partes.append(inteira)
    inteira_fmt = ".".join(reversed(partes))
    return f"-{inteira_fmt},{centavos}" if neg else f"{inteira_fmt},{centavos}"


def _fb75_decode_10_digits(v) -> str:
    s = safe_str(v)
    if not s:
        return ""
    if "e+" in s.lower() or "e-" in s.lower():
        try:
            s = f"{int(Decimal(s))}"
        except Exception:
            pass
    if s.endswith(".0"):
        s = s[:-2]
    digits = re.sub(r"\D", "", s)
    return digits[:10] if digits else ""


def _fb75_norm_operadora(op) -> str:
    txt = norm_text(op)
    txt_clean = re.sub(r"[^A-Z0-9]", "", txt)
    if not txt_clean:
        return ""
    if "GETNET" in txt_clean or "GET" in txt_clean:
        return "GETNET"
    if "STONE" in txt_clean:
        return "STONE"
    if "PAGARME" in txt_clean or "PAGAR" in txt_clean:
        return "PAGARME"
    if "REDE" in txt_clean:
        return "REDE"
    if "CIELO" in txt_clean:
        return "CIELO"
    if "PAYGO" in txt_clean:
        return "PAYGO"
    return txt_clean


def _fb75_parse_date_sort_key(dt_br: str):
    try:
        parts = dt_br.split("/")
        if len(parts) == 3:
            return datetime.date(int(parts[2]), int(parts[1]), int(parts[0]))
    except Exception:
        pass
    return datetime.date.max


def _fb75_read_csv_operadora(file_bytes: bytes) -> pd.DataFrame:
    for enc in ("utf-8-sig", "cp1252", "latin1"):
        for sep in (";", ",", "\t"):
            try:
                df = pd.read_csv(io.BytesIO(file_bytes), sep=sep, encoding=enc, dtype=str)
                if df is not None and len(df.columns) >= 4:
                    return df
            except Exception:
                continue
    return read_csv_smart(file_bytes)


def processar_conciliacao_fb75(
    df_excel: pd.DataFrame,
    csv_files: list,
    status_alvo: str = "Creditar",
    exigir_confirmada: bool = True,
    depara_contas: dict = None,
):
    contas_map = {norm_text(k): clean_digits(v) for k, v in (depara_contas or DEPARA_CONTAS_PADRAO_FB75).items()}

    # Indexa todas as linhas dos extratos CSV das operadoras por NÚMERO DE AUTORIZAÇÃO
    csv_by_auth = {}
    csv_by_auth_nz = {}
    total_csv_rows = 0

    for f_csv in csv_files:
        df_c = _fb75_read_csv_operadora(f_csv.getvalue())
        if df_c is None or df_c.empty:
            continue
        for c_idx, r in df_c.iterrows():
            total_csv_rows += 1
            auth_csv = clean_auth(
                get_row_val(
                    r,
                    "NÚMERO DE AUTORIZAÇÃO",
                    "NUMERO DE AUTORIZACAO",
                    "NÚMERO DE AUTORIZAÇÃO (AUT)",
                    "NUMERO DE AUTORIZACAO (AUT)",
                    "CÓDIGO DE AUTORIZAÇÃO",
                    "CODIGO DE AUTORIZACAO",
                    "AUTORIZAÇÃO",
                    "AUTORIZACAO",
                    contains_keywords=["AUTORIZACAO"],
                )
            )
            cv_csv = get_row_val(
                r,
                "Nº DO COMPROVANTE DE VENDAS",
                "N DO COMPROVANTE DE VENDAS",
                "NÚMERO DO COMPROVANTE DE VENDAS",
                "NUMERO DO COMPROVANTE DE VENDAS",
                "NÚMERO DO COMPROVANTE DE VENDAS (CV)",
                "COMPROVANTE DE VENDAS",
                "NSU",
                "STONE ID",
                contains_keywords=["COMPROVANTE"],
            )
            dt_venda_csv = format_date_br(
                get_row_val(r, "DATA DA VENDA", "DATA/HORA DA VENDA", "DATA VENDA", contains_keywords=["DATA", "VENDA"]),
                "",
            )
            prev_pgto_csv = format_date_br(
                get_row_val(
                    r,
                    "PREVISÃO DE PAGAMENTO",
                    "PREVISAO DE PAGAMENTO",
                    "DATA DE PAGAMENTO",
                    "DATA PREVISTA",
                    contains_keywords=["PREVISAO"],
                ),
                dt_venda_csv,
            )
            op_csv = _fb75_norm_operadora(
                get_row_val(
                    r,
                    "OPERADORA DO CARTÃO",
                    "OPERADORA DO CARTAO",
                    "OPERADORA",
                    "ADQUIRENTE",
                    contains_keywords=["OPERADORA"],
                )
            )
            val_bruto_csv = abs(
                _fb75_parse_decimal(
                    get_row_val(r, "VALOR BRUTO", "VALOR DA PARCELA", "VALOR", contains_keywords=["VALOR", "BRUTO"])
                )
            )
            parc_num_csv = parse_int_safe(
                get_row_val(r, "PARCELA", "Nº PARCELA", "NUMERO PARCELA"),
                default=c_idx + 1,
            )

            entry = {
                "auth": auth_csv,
                "cv_10": _fb75_decode_10_digits(cv_csv),
                "cv_raw": safe_str(cv_csv),
                "dt_venda": dt_venda_csv,
                "prev_pgto": prev_pgto_csv or dt_venda_csv,
                "operadora": op_csv,
                "val_bruto": val_bruto_csv,
                "parc_num": parc_num_csv,
                "row_order": total_csv_rows,
            }
            if auth_csv:
                csv_by_auth.setdefault(auth_csv, []).append(entry)
                az = auth_csv.lstrip("0")
                if az:
                    csv_by_auth_nz.setdefault(az, []).append(entry)

    conciliados = []
    divergencias = []
    total_linhas_grade = 0
    valor_total_lote = Decimal("0.00")

    for idx, r in df_excel.iterrows():
        linha_excel = idx + 1
        st_contabil = get_row_val(r, "STATUS")
        st_trans = get_row_val(r, "STATUS TRANSACAO")

        if status_alvo and norm_text(st_contabil) != norm_text(status_alvo):
            continue
        if exigir_confirmada and norm_text(st_trans) != "CONFIRMADA":
            continue

        sap_raw = get_row_val(r, "SAP")
        sap_id = parse_int_safe(sap_raw, 0)
        pedido = clean_auth(get_row_val(r, "PEDIDOS"))[:16]
        val_excel = abs(_fb75_parse_decimal(get_row_val(r, "VALOR")))
        bandeira_raw = get_row_val(r, "BANDEIRA")
        brand_key = norm_text(norm_brand(bandeira_raw))
        conta_razao = contas_map.get(brand_key, "")
        parcelas_excel = max(1, parse_int_safe(get_row_val(r, "PARCELAS"), default=1))
        dt_trans_excel = format_date_br(get_row_val(r, "TRANSACAO"), "")
        adq_excel = _fb75_norm_operadora(get_row_val(r, "ADQUIRENTE"))
        ref_host2_raw = get_row_val(r, "REF. HOST2", "REF HOST2")
        ref_host2_10 = _fb75_decode_10_digits(ref_host2_raw)

        def reg_div(etapa: str, motivo: str):
            divergencias.append({
                "Linha_Excel": linha_excel,
                "SAP": sap_raw,
                "PEDIDOS": pedido,
                "REF_HOST2_10": ref_host2_10,
                "TRANSACAO": dt_trans_excel,
                "ADQUIRENTE": adq_excel,
                "BANDEIRA": brand_key or bandeira_raw,
                "PARCELAS": parcelas_excel,
                "VALOR_EXCEL": float(val_excel),
                "Etapa_Falha": etapa,
                "Motivo_Divergencia": motivo,
            })

        # Etapa 1 — Integridade Cadastral
        erros_etapa1 = []
        if sap_id <= 0:
            erros_etapa1.append("ID SAP inválido ou ausente")
        if not pedido:
            erros_etapa1.append("PEDIDOS vazio")
        if val_excel <= Decimal("0.00"):
            erros_etapa1.append("VALOR zerado ou inválido")
        if not conta_razao:
            erros_etapa1.append(f"Bandeira '{bandeira_raw or '-'}' sem Conta do Razão mapeada")
        if erros_etapa1:
            reg_div("Etapa 1 - Integridade Cadastral", "; ".join(erros_etapa1))
            continue

        # Etapa 2 — Chave de Autorização (NÚMERO DE AUTORIZAÇÃO = PEDIDOS, fallback sem zeros à esquerda)
        matches_csv = list(csv_by_auth.get(pedido, []))
        if not matches_csv and pedido.lstrip("0"):
            matches_csv = list(csv_by_auth_nz.get(pedido.lstrip("0"), []))
        if not matches_csv:
            reg_div("Etapa 2 - Chave de Autorização", f"Autorização '{pedido}' não encontrada no CSV da operadora")
            continue

        # Etapa 3 — Comprovante em 10 Dígitos (REF. HOST2[:10] = Nº DO COMPROVANTE DE VENDAS[:10])
        if ref_host2_10:
            matches_cv = [m for m in matches_csv if m["cv_10"] == ref_host2_10]
            if not matches_cv:
                cvs_encontrados = sorted({m["cv_10"] for m in matches_csv if m["cv_10"]})
                reg_div(
                    "Etapa 3 - Comprovante 10 Dígitos",
                    f"REF. HOST2 ({ref_host2_10}) diverge do CSV ({', '.join(cvs_encontrados) or 'vazio'})",
                )
                continue
            matches_csv = matches_cv

        # Etapa 4 — Data da Venda Exata (TRANSACAO = DATA DA VENDA)
        if dt_trans_excel:
            matches_dt = [m for m in matches_csv if m["dt_venda"] == dt_trans_excel]
            if not matches_dt:
                dts_encontradas = sorted({m["dt_venda"] for m in matches_csv if m["dt_venda"]})
                reg_div(
                    "Etapa 4 - Data da Venda",
                    f"Data Excel ({dt_trans_excel}) diverge da Data Venda CSV ({', '.join(dts_encontradas) or 'vazia'})",
                )
                continue
            matches_csv = matches_dt

        # Etapa 5 — Operadora Normalizada (ADQUIRENTE = OPERADORA DO CARTÃO)
        if adq_excel:
            matches_op = [m for m in matches_csv if m["operadora"] == adq_excel]
            if not matches_op:
                ops_encontradas = sorted({m["operadora"] for m in matches_csv if m["operadora"]})
                reg_div(
                    "Etapa 5 - Operadora",
                    f"Adquirente Excel ({adq_excel}) diverge da Operadora CSV ({', '.join(ops_encontradas) or 'vazia'})",
                )
                continue
            matches_csv = matches_op

        # Etapas 6 e 7 — Ordenação por PREVISÃO DE PAGAMENTO, Qtd Parcelas, Valor Bruto e Ajuste de Centavos
        matches_csv.sort(key=lambda x: (_fb75_parse_date_sort_key(x["prev_pgto"]), x["parc_num"], x["row_order"]))

        if len(matches_csv) != parcelas_excel:
            reg_div(
                "Etapa 6 - Quantidade de Parcelas",
                f"Excel informa {parcelas_excel} parcela(s), mas CSV possui {len(matches_csv)} linha(s)",
            )
            continue

        soma_csv = sum((m["val_bruto"] for m in matches_csv), Decimal("0.00")).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        diff_total = abs(val_excel - soma_csv)
        if diff_total > Decimal("0.05"):
            reg_div(
                "Etapa 7 - Valor Bruto",
                f"Valor Excel (R$ {_fb75_format_sap_brl(val_excel)}) diverge da soma CSV (R$ {_fb75_format_sap_brl(soma_csv)})",
            )
            continue

        # Monta linhas da grade SAPLFSKBTABLE com ajuste residual de centavos na última parcela
        itens_grade = []
        soma_acumulada = Decimal("0.00")
        for idx_p, m_row in enumerate(matches_csv, start=1):
            if idx_p < len(matches_csv):
                val_item = m_row["val_bruto"].quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
                soma_acumulada += val_item
            else:
                val_item = (val_excel - soma_acumulada).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

            prev_dt = m_row["prev_pgto"] or dt_trans_excel
            atribuicao_item = f"{brand_key or 'CARTAO'} {prev_dt}".strip()[:18]
            texto_item = (m_row["operadora"] or adq_excel or "CARTAO")[:50]

            itens_grade.append({
                "parcela_num": idx_p,
                "conta": conta_razao,
                "dc": "S",
                "valor_dec": val_item,
                "valor_fmt": _fb75_format_sap_brl(val_item),
                "prev_pgto": prev_dt,
                "atribuicao": atribuicao_item,
                "texto_item": texto_item,
            })

        conciliados.append({
            "linha_excel": linha_excel,
            "cliente": str(sap_id),
            "data_doc": dt_trans_excel,
            "data_lanc": dt_trans_excel,
            "pedido": pedido,
            "ref_host2_10": ref_host2_10,
            "operadora": matches_csv[0]["operadora"] or adq_excel,
            "bandeira": brand_key or "CARTAO",
            "parcelas": parcelas_excel,
            "valor_dec": val_excel,
            "valor_fmt": _fb75_format_sap_brl(val_excel),
            "texto_cab": f"CRÉDITO {brand_key or 'CARTAO'}"[:50],
            "itens": itens_grade,
        })
        total_linhas_grade += len(itens_grade)
        valor_total_lote += val_excel

    return {
        "conciliados": conciliados,
        "divergencias": divergencias,
        "total_linhas_grade": total_linhas_grade,
        "valor_total_lote": valor_total_lote,
        "total_csv_rows": total_csv_rows,
    }


def gerar_vbscript_fb75(
    conciliados: list,
    empresa_sap: str = "1000",
    modo_execucao: str = "Gravar Definitivo (Ctrl+S)",
) -> str:
    is_pre_edit = "PRÉ-EDIT" in norm_text(modo_execucao)
    final_cmd = 'session.findById("wnd[0]/tbar[1]/btn[13]").press' if is_pre_edit else 'session.findById("wnd[0]").sendVKey 11'
    modo_label = "PRÉ-EDITAR" if is_pre_edit else "GRAVAR DEFINITIVO"

    lines = [
        "' ============================================================================",
        "' ROBÔ SAP GUI SCRIPTING — TRANSAÇÃO FB75 (S.I.N. IMPLANT SYSTEM)",
        f"' Empresa SAP: {_fb75_vbs_escape(empresa_sap)} | Modo: {_fb75_vbs_escape(modo_label)}",
        "' ============================================================================",
        "Option Explicit",
        "",
        "Dim SapGuiAuto, objApp, objConn, session, fso, logFile, logPath, ts",
        "Dim docCount, okCount, errCount",
        "",
        "On Error Resume Next",
        'Set SapGuiAuto = GetObject("SAPGUI")',
        "If Err.Number <> 0 Or SapGuiAuto Is Nothing Then",
        '    MsgBox "Não foi possível conectar ao SAP GUI. Abra o SAP Logon com Scripting habilitado.", vbCritical, "FB75 — S.I.N."',
        "    WScript.Quit 1",
        "End If",
        "Set objApp = SapGuiAuto.GetScriptingEngine",
        "If objApp Is Nothing Or objApp.Children.Count = 0 Then",
        '    MsgBox "Nenhuma conexão ativa encontrada no SAP Logon.", vbCritical, "FB75 — S.I.N."',
        "    WScript.Quit 1",
        "End If",
        "Set objConn = objApp.Children(0)",
        "If objConn.Children.Count = 0 Then",
        '    MsgBox "Nenhuma sessão SAP aberta na conexão ativa.", vbCritical, "FB75 — S.I.N."',
        "    WScript.Quit 1",
        "End If",
        "Set session = objConn.Children(0)",
        "On Error GoTo 0",
        "",
        'Set fso = CreateObject("Scripting.FileSystemObject")',
        'ts = Year(Now) & Right("0" & Month(Now), 2) & Right("0" & Day(Now), 2) & "_" & Right("0" & Hour(Now), 2) & Right("0" & Minute(Now), 2) & Right("0" & Second(Now), 2)',
        'logPath = fso.BuildPath(fso.GetParentFolderName(WScript.ScriptFullName), "resultado_fb75_" & ts & ".txt")',
        "Set logFile = fso.CreateTextFile(logPath, True, True)",
        f'logFile.WriteLine "=== EXECUÇÃO FB75 ({_fb75_vbs_escape(modo_label)}) - " & Now() & " ==="',
        "",
        "docCount = 0 : okCount = 0 : errCount = 0",
        "",
        "Sub FecharPopups()",
        "    Dim i, w",
        "    For i = 1 To 5",
        "        On Error Resume Next",
        '        Set w = session.findById("wnd[" & i & "]")',
        "        If Err.Number = 0 And Not w Is Nothing Then",
        '            If w.PopupDialogText <> "" Or InStr(UCase(w.Text), "EMPRESA") > 0 Then',
        "                w.sendVKey 0",
        "            End If",
        "        End If",
        "        Err.Clear",
        "        On Error GoTo 0",
        "    Next",
        "End Sub",
        "",
        "Sub PrepararFB75()",
        '    session.findById("wnd[0]/tbar[0]/okcd").text = "/nFB75"',
        '    session.findById("wnd[0]").sendVKey 0',
        "    FecharPopups",
        "    On Error Resume Next",
        '    If Not session.findById("wnd[1]/usr/ctxtBKPF-BUKRS") Is Nothing Then',
        f'        session.findById("wnd[1]/usr/ctxtBKPF-BUKRS").text = "{_fb75_vbs_escape(empresa_sap)}"',
        '        session.findById("wnd[1]").sendVKey 0',
        "    End If",
        "    Err.Clear",
        "    On Error GoTo 0",
        "    FecharPopups",
        "End Sub",
        "",
        "Function GetItemsTable()",
        "    On Error Resume Next",
        '    Set GetItemsTable = session.findById("wnd[0]/usr/tabsTAB_MAIN/tabpITEM/ssubITEM_SUB:SAPLFSKB:0100/tblSAPLFSKBTABLE")',
        "    On Error GoTo 0",
        "End Function",
        "",
        "Sub SetGridCellByField(rowIdx, fieldSuffix, cellValue, isKey)",
        "    Dim tbl, c, colName, visRow, cellObj",
        "    Set tbl = GetItemsTable()",
        "    If tbl Is Nothing Then Exit Sub",
        '    If UCase(fieldSuffix) = "VALUT" Or UCase(fieldSuffix) = "TXJCD" Then Exit Sub',
        "    On Error Resume Next",
        "    If rowIdx >= tbl.VisibleRowCount Then",
        "        tbl.verticalScrollbar.position = rowIdx",
        "        Set tbl = GetItemsTable()",
        "    End If",
        "    visRow = rowIdx - tbl.verticalScrollbar.position",
        "    If visRow < 0 Then visRow = 0",
        "    For c = 0 To tbl.Columns.Count - 1",
        "        colName = UCase(tbl.Columns(c).Name)",
        '        If InStr(colName, "VALUT") = 0 And InStr(colName, "TXJCD") = 0 Then',
        "            If InStr(colName, UCase(fieldSuffix)) > 0 Then",
        "                Set cellObj = tbl.GetCell(visRow, c)",
        "                If Not cellObj Is Nothing Then",
        "                    If isKey Then",
        "                        cellObj.key = cellValue",
        "                    Else",
        "                        cellObj.text = cellValue",
        "                    End If",
        "                End If",
        "                Exit For",
        "            End If",
        "        End If",
        "    Next",
        "    Err.Clear",
        "    On Error GoTo 0",
        "End Sub",
        "",
        "Function SemaforoVerde()",
        "    Dim ico, sbTxt",
        "    SemaforoVerde = False",
        "    On Error Resume Next",
        '    Set ico = session.findById("wnd[0]/usr/cntlD0100_CONTAINER/shellcont/shell/shellcont[0]/shell")',
        "    If Err.Number = 0 And Not ico Is Nothing Then",
        '        If InStr(UCase(ico.GetCellValue(0, "AMPEL")), "S_TL_G") > 0 Or InStr(UCase(ico.GetCellValue(0, "AMPEL")), "GREEN") > 0 Then',
        "            SemaforoVerde = True",
        "        End If",
        "    End If",
        "    If Not SemaforoVerde Then",
        '        sbTxt = UCase(session.findById("wnd[0]/sbar").Text)',
        '        If InStr(sbTxt, "ERRO") = 0 And InStr(sbTxt, "BLOQUE") = 0 And InStr(sbTxt, "FECHAD") = 0 And InStr(sbTxt, "DIFEREN") = 0 Then',
        "            SemaforoVerde = True",
        "        End If",
        "    End If",
        "    Err.Clear",
        "    On Error GoTo 0",
        "End Function",
        "",
    ]

    for doc in conciliados:
        lines.append("' ----------------------------------------------------------------------------")
        lines.append(
            f"' Linha Excel {doc['linha_excel']} | Cliente {doc['cliente']} | Pedido {doc['pedido']} | "
            f"Operadora {doc['operadora']} | Valor {doc['valor_fmt']}"
        )
        lines.append("docCount = docCount + 1")
        lines.append("PrepararFB75")
        lines.append("On Error Resume Next")
        lines.append(f'session.findById("wnd[0]/usr/ctxtINVFO-ACCNT").text = "{_fb75_vbs_escape(doc["cliente"])}"')
        lines.append(f'session.findById("wnd[0]/usr/ctxtINVFO-BLDAT").text = "{_fb75_vbs_escape(doc["data_doc"])}"')
        lines.append(f'session.findById("wnd[0]/usr/ctxtINVFO-BUDAT").text = "{_fb75_vbs_escape(doc["data_lanc"])}"')
        lines.append(f'session.findById("wnd[0]/usr/txtINVFO-XBLNR").text = "{_fb75_vbs_escape(doc["pedido"])}"')
        lines.append(f'session.findById("wnd[0]/usr/txtINVFO-WRBTR").text = "{_fb75_vbs_escape(doc["valor_fmt"])}"')
        lines.append('session.findById("wnd[0]/usr/ctxtINVFO-WAERS").text = "BRL"')
        lines.append(f'session.findById("wnd[0]/usr/txtINVFO-SGTXT").text = "{_fb75_vbs_escape(doc["texto_cab"])}"')
        lines.append('session.findById("wnd[0]/usr/chkINVFO-XMWST").selected = False')

        for it in doc["itens"]:
            r_i = it["parcela_num"] - 1
            lines.append(f'SetGridCellByField {r_i}, "HKONT", "{_fb75_vbs_escape(it["conta"])}", False')
            lines.append(f'SetGridCellByField {r_i}, "SHKZG", "{_fb75_vbs_escape(it["dc"])}", True')
            lines.append(f'SetGridCellByField {r_i}, "WRBTR", "{_fb75_vbs_escape(it["valor_fmt"])}", False')
            lines.append(f'SetGridCellByField {r_i}, "ZUONR", "{_fb75_vbs_escape(it["atribuicao"])}", False')
            lines.append(f'SetGridCellByField {r_i}, "SGTXT", "{_fb75_vbs_escape(it["texto_item"])}", False')

        lines.append('session.findById("wnd[0]").sendVKey 0')
        lines.append("FecharPopups")
        lines.append("If SemaforoVerde() Then")
        lines.append('    session.findById("wnd[0]/usr/tabsTAB_MAIN/tabpPAYM").select')
        lines.append('    session.findById("wnd[0]/usr/tabsTAB_MAIN/tabpPAYM/ssubPAYM_SUB:SAPLZFI_FB75:0200/ctxtINVFO-ZLSCH").text = "8"')
        lines.append('    session.findById("wnd[0]/usr/tabsTAB_MAIN/tabpDETAIL").select')
        lines.append('    session.findById("wnd[0]/usr/tabsTAB_MAIN/tabpDETAIL/ssubDETAIL_SUB:SAPLFSKB:0100/txtINVFO-ZUONR").text = "CONCILIAÇÃO CAR"')
        lines.append(f"    {final_cmd}")
        lines.append(
            f'    logFile.WriteLine "OK | Linha {doc["linha_excel"]} | Cliente {_fb75_vbs_escape(doc["cliente"])} | '
            f'Pedido {_fb75_vbs_escape(doc["pedido"])} | Msg: " & session.findById("wnd[0]/sbar").Text'
        )
        lines.append("    okCount = okCount + 1")
        lines.append("Else")
        lines.append(
            f'    logFile.WriteLine "BLOQUEADO | Linha {doc["linha_excel"]} | Cliente {_fb75_vbs_escape(doc["cliente"])} | '
            f'Pedido {_fb75_vbs_escape(doc["pedido"])} | Msg: " & session.findById("wnd[0]/sbar").Text'
        )
        lines.append("    errCount = errCount + 1")
        lines.append("End If")
        lines.append("Err.Clear")
        lines.append("On Error GoTo 0")

    lines.extend([
        "",
        'logFile.WriteLine "=== FIM DO LOTE: Total=" & docCount & " | OK=" & okCount & " | Bloqueados=" & errCount & " ==="',
        "logFile.Close",
        'MsgBox "Execução FB75 concluída!" & vbCrLf & "Processados: " & docCount & " | Sucesso: " & okCount & " | Bloqueados: " & errCount & vbCrLf & "Log salvo em: " & logPath, vbInformation, "FB75 — S.I.N."',
    ])

    return "\r\n".join(lines)


def gerar_excel_divergencias_fb75(divergencias: list) -> bytes:
    buf = io.BytesIO()
    df_div = pd.DataFrame(divergencias)
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        df_div.to_excel(writer, sheet_name="Divergencias_FB75", index=False)
    return buf.getvalue()


def pagina_lancamento_fb75():
    render_sin_header(
        titulo="Automação SAP ECC — Transação FB75 (Notas de Crédito)",
        subtitulo="Conciliação Cruzada Obrigatória (Dados_Adquirentes × Extrato CSV) × Rateio de Parcelas × Robô VBScript",
    )

    with st.sidebar:
        st.markdown("### Parâmetros SAP FB75")
        empresa_sap = st.text_input("Empresa SAP", value="1000", key="fb75_empresa")
        status_alvo = st.text_input("Filtro Status Excel", value="Creditar", key="fb75_status_alvo")
        exigir_confirmada = st.checkbox("Exigir Status Transação = Confirmada", value=True, key="fb75_exigir_conf")
        modo_execucao = st.selectbox(
            "Modo de Finalização no SAP",
            options=["Gravar Definitivo (Ctrl+S)", "Pré-editar"],
            index=0,
            key="fb75_modo_exec",
        )
        with st.expander("De-Para Contas FBL3N por Bandeira", expanded=False):
            c_amex = st.text_input("AMEX", value=DEPARA_CONTAS_PADRAO_FB75["AMEX"], key="fb75_c_amex")
            c_visa = st.text_input("VISA", value=DEPARA_CONTAS_PADRAO_FB75["VISA"], key="fb75_c_visa")
            c_master = st.text_input("MASTER", value=DEPARA_CONTAS_PADRAO_FB75["MASTER"], key="fb75_c_master")
            c_elo = st.text_input("ELO", value=DEPARA_CONTAS_PADRAO_FB75["ELO"], key="fb75_c_elo")

    depara_contas = {
        "AMEX": clean_digits(c_amex),
        "VISA": clean_digits(c_visa),
        "MASTER": clean_digits(c_master),
        "ELO": clean_digits(c_elo),
    }

    col_up1, col_up2 = st.columns(2)
    with col_up1:
        st.markdown('<div class="sin-col-heading">1. Controle Interno (Dados_Adquirentes)</div>', unsafe_allow_html=True)
        f_excel_fb75 = st.file_uploader(
            "Planilha Consolidada (.xlsm ou .xlsx)",
            type=["xlsm", "xlsx"],
            key="fb75_up_excel",
        )
    with col_up2:
        st.markdown('<div class="sin-col-heading">2. Extratos Analíticos das Operadoras (.csv)</div>', unsafe_allow_html=True)
        f_csvs_fb75 = st.file_uploader(
            "Extratos CSV das Adquirentes (GetNet, Stone, Pagar.me...)",
            type=["csv"],
            accept_multiple_files=True,
            key="fb75_up_csvs",
        )

    if f_excel_fb75 and f_csvs_fb75:
        df_excel = fast_read_excel_xml(
            f_excel_fb75.getvalue(),
            sheet_name="Dados_Adquirentes",
            sheet_idx=1,
            header_row=4,
            auto_header_keywords=["STATUS", "SAP", "VALOR", "PEDIDOS"],
        )
        if df_excel is None or df_excel.empty:
            df_excel = fast_read_excel_xml(
                f_excel_fb75.getvalue(),
                sheet_idx=1,
                header_row=1,
                auto_header_keywords=["STATUS", "SAP", "VALOR", "PEDIDOS"],
            )

        if df_excel is None or df_excel.empty:
            st.error("Não foi possível localizar os dados da aba 'Dados_Adquirentes' na planilha enviada.")
            return

        resultado = processar_conciliacao_fb75(
            df_excel=df_excel,
            csv_files=f_csvs_fb75,
            status_alvo=status_alvo or "Creditar",
            exigir_confirmada=exigir_confirmada,
            depara_contas=depara_contas,
        )

        conciliados = resultado["conciliados"]
        divergencias = resultado["divergencias"]

        k1, k2, k3, k4 = st.columns(4)
        k1.metric("Lançamentos Conciliados", f"{len(conciliados)}")
        k2.metric("Valor Total Lote (SAP)", f"R$ {float(resultado['valor_total_lote']):,.2f}")
        k3.metric("Parcelas / Linhas Grade", f"{resultado['total_linhas_grade']}")
        k4.metric("Divergências Bloqueadas", f"{len(divergencias)}")

        aba_ok, aba_div = st.tabs([
            f"✅ Conciliados para SAP ({len(conciliados)})",
            f"⚠️ Divergências de Conciliação ({len(divergencias)})",
        ])

        with aba_ok:
            if conciliados:
                df_prev_ok = pd.DataFrame([
                    {
                        "Linha_Excel": d["linha_excel"],
                        "Cliente_SAP": d["cliente"],
                        "Data_Doc": d["data_doc"],
                        "Pedido_XBLNR": d["pedido"],
                        "Comprovante_10": d["ref_host2_10"],
                        "Operadora": d["operadora"],
                        "Bandeira": d["bandeira"],
                        "Parcelas": d["parcelas"],
                        "Valor_Total": d["valor_fmt"],
                        "Conta_Razao": d["itens"][0]["conta"] if d["itens"] else "",
                        "1a_Atribuicao_ZUONR": d["itens"][0]["atribuicao"] if d["itens"] else "",
                    }
                    for d in conciliados
                ])
                st.dataframe(df_prev_ok, use_container_width=True)

                vbs_code = gerar_vbscript_fb75(
                    conciliados=conciliados,
                    empresa_sap=empresa_sap or "1000",
                    modo_execucao=modo_execucao,
                )
                stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M")
                st.download_button(
                    label="⬇️ Baixar Robô SAP Pronto (.vbs)",
                    data=vbs_code.encode("cp1252", errors="replace"),
                    file_name=f"executar_fb75_{stamp}.vbs",
                    mime="text/plain",
                    type="primary",
                )
            else:
                st.info("Nenhum lançamento 100% conciliado encontrado com os filtros e arquivos informados.")

        with aba_div:
            if divergencias:
                st.warning("As linhas abaixo falharam em uma das 7 etapas de batimento e foram bloqueadas do robô SAP:")
                st.dataframe(pd.DataFrame(divergencias), use_container_width=True)

                stamp_div = datetime.datetime.now().strftime("%Y%m%d_%H%M")
                xlsx_div = gerar_excel_divergencias_fb75(divergencias)
                st.download_button(
                    label="⬇️ Baixar Planilha de Divergências (.xlsx)",
                    data=xlsx_div,
                    file_name=f"divergencias_conciliacao_{stamp_div}.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                )
            else:
                st.success("Nenhuma divergência encontrada! 100% dos registros elegíveis bateram entre Excel e CSV.")
    else:
        st.info("Envie a planilha consolidada (`Dados_Adquirentes`) e pelo menos um extrato `.csv` da operadora para iniciar o batimento FB75.")


# ==============================================================================
# ROTEAMENTO E AUTENTICAÇÃO UNIFICADA VIA SUPABASE (PÁGINA EXCLUSIVA DE LOGIN)
# ==============================================================================
def _usuario_esta_autenticado(auth_retorno) -> bool:
    if isinstance(auth_retorno, bool):
        return auth_retorno
    if auth_retorno is not None and auth_retorno != "":
        return True
    chaves_auth = (
        "autenticado",
        "authenticated",
        "logged_in",
        "usuario_logado",
        "user_authenticated",
        "usuario",
        "user",
        "email_usuario",
        "user_email",
    )
    for k in chaves_auth:
        val = st.session_state.get(k)
        if isinstance(val, bool) and val:
            return True
        if isinstance(val, dict) and len(val) > 0:
            return True
        if isinstance(val, str) and val.strip() != "":
            return True
    return False


# 1. Exibe exclusivamente a tela de login proporcional antes de liberar as demais páginas
if not _usuario_esta_autenticado(None):
    st.markdown(SIN_LOGIN_ONLY_CSS, unsafe_allow_html=True)
    auth_resultado = verificar_autenticacao()
    if not _usuario_esta_autenticado(auth_resultado):
        st.stop()
    st.rerun()
else:
    verificar_autenticacao()

# 2. Usuário autenticado: registra e libera as 3 páginas no menu lateral
pag_principal = st.Page(pagina_montar_dados_adquirentes, title="Montar Dados Adquirentes", default=True)
paginas = [pag_principal]

if os.path.isdir("pages"):
    for fname in sorted(os.listdir("pages")):
        if fname.endswith(".py") and not fname.startswith("__"):
            titulo_pag = re.sub(r"^\d+[_\s-]+", "", fname[:-3]).replace("_", " ")
            paginas.append(st.Page(os.path.join("pages", fname), title=titulo_pag))

pag_fb75 = st.Page(pagina_lancamento_fb75, title="Lançamento FB75")
paginas.append(pag_fb75)

nav = st.navigation(paginas)

# Renderiza os controles laterais do usuário na Página 1 e Página 3 (a Página 2 já chama o seu próprio)
if nav in (pag_principal, pag_fb75):
    renderizar_controle_usuario_sidebar()

nav.run()