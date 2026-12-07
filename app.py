import os
import io
import re
import hmac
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
# IDENTIDADE VISUAL CORPORATIVA — PADRÃO IDÊNTICO À PÁGINA 2 (S.I.N.)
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

/* Cartão branco da Logo S.I.N. na Sidebar (igual à Página 2) */
.sin-sidebar-logo-box {
    background-color: #FFFFFF;
    border-radius: 10px;
    padding: 14px 16px;
    margin: 6px 0 14px 0;
    display: flex;
    align-items: center;
    justify-content: center;
    box-shadow: 0 2px 6px rgba(0, 0, 0, 0.12);
}

.sin-sidebar-logo-box img {
    height: 30px;
    width: auto;
    object-fit: contain;
    display: block;
}

.sin-sidebar-user-row {
    display: flex;
    align-items: center;
    gap: 8px;
    margin-bottom: 14px;
    font-size: 14px;
    font-weight: 600;
    color: #FFFFFF !important;
}

.sin-sidebar-user-badge {
    background-color: rgba(255, 255, 255, 0.18);
    border: 1px solid rgba(255, 255, 255, 0.28);
    border-radius: 6px;
    padding: 2px 10px;
    font-size: 13px;
    font-weight: 600;
    color: #FFFFFF !important;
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
.sin-login-header {
    color: #0B1E36 !important;
    font-size: 22px;
    font-weight: 700;
    margin-bottom: 10px;
}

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


def get_repo_logo_html(in_sidebar: bool = False) -> str:
    uri = get_repo_logo_data_uri()
    if uri:
        if in_sidebar:
            return f'<div class="sin-sidebar-logo-box"><img src="{uri}" alt="S.I.N."></div>'
        return f'<div class="sin-logo-wrap"><img src="{uri}" alt="S.I.N."></div>'
    if in_sidebar:
        return '<div class="sin-sidebar-logo-box"><span style="font-weight:800;font-size:17px;color:#00457C;letter-spacing:0.06em;">S. I. N.</span></div>'
    return '<div class="sin-logo-wrap"><span style="font-weight:800;font-size:16px;color:#00457C;letter-spacing:0.06em;">S. I. N.</span></div>'


def render_sin_header(titulo: str, subtitulo: str):
    logo_html = get_repo_logo_html(in_sidebar=False)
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
# AUTENTICAÇÃO E BARRA LATERAL IDÊNTICA À PÁGINA 2
# ==============================================================================
def get_configured_users() -> dict:
    users = {}
    try:
        if "auth" in st.secrets:
            auth_sec = st.secrets["auth"]
            if "users" in auth_sec and isinstance(auth_sec["users"], dict):
                for k, v in auth_sec["users"].items():
                    users[str(k).strip().lower()] = str(v)
            else:
                for k, v in auth_sec.items():
                    if isinstance(v, (str, int, float)):
                        users[str(k).strip().lower()] = str(v)
    except Exception:
        pass
    return users


def render_sidebar_usuario_sin(usr: str):
    with st.sidebar:
        st.markdown("---")
        st.markdown(get_repo_logo_html(in_sidebar=True), unsafe_allow_html=True)
        st.markdown(
            f'<div class="sin-sidebar-user-row"><span>Usuário:</span>'
            f'<span class="sin-sidebar-user-badge">{usr}</span></div>',
            unsafe_allow_html=True,
        )
        if st.button("Alterar minha senha", key="btn_alterar_senha_p1", use_container_width=True):
            st.session_state["alterando_senha_p1"] = not st.session_state.get("alterando_senha_p1", False)

        if st.session_state.get("alterando_senha_p1", False):
            with st.form("form_troca_senha_sidebar"):
                s1 = st.text_input("Nova senha", type="password")
                s2 = st.text_input("Confirmar senha", type="password")
                if st.form_submit_button("Salvar", use_container_width=True):
                    if len(s1.strip()) < 4:
                        st.error("Mínimo de 4 caracteres.")
                    elif not hmac.compare_digest(s1, s2):
                        st.error("Senhas não coincidem.")
                    else:
                        st.session_state["senhas_primeiro_acesso"][usr.lower()] = s1
                        st.session_state["alterando_senha_p1"] = False
                        st.success("Senha atualizada!")

        if st.button("Sair / Limpar Sessão", key="btn_sair_p1", type="primary", use_container_width=True):
            for k in ["autenticado", "usuario_logado", "aguardando_nova_senha", "alterando_senha_p1"]:
                st.session_state[k] = False if k in ("autenticado", "alterando_senha_p1") else ""
            st.rerun()


def verificar_autenticacao(render_sidebar: bool = True):
    # Sincroniza caso o usuário já tenha autenticado pelo auth_supabase na Página 2
    for key_usr in ("usuario_logado", "username", "user", "usuario"):
        val = st.session_state.get(key_usr)
        if isinstance(val, str) and val.strip():
            st.session_state["autenticado"] = True
            st.session_state["usuario_logado"] = val.strip()
            break

    if "autenticado" not in st.session_state:
        st.session_state["autenticado"] = False
    if "usuario_logado" not in st.session_state:
        st.session_state["usuario_logado"] = ""
    if "senhas_primeiro_acesso" not in st.session_state:
        st.session_state["senhas_primeiro_acesso"] = {}
    if "aguardando_nova_senha" not in st.session_state:
        st.session_state["aguardando_nova_senha"] = ""

    if st.session_state["autenticado"]:
        if render_sidebar:
            render_sidebar_usuario_sin(st.session_state["usuario_logado"])
        return

    render_sin_header(
        titulo="Portal de Montagem Dados Adquirentes — XLSM",
        subtitulo="Acesso Restrito • Departamento Financeiro / Contas a Receber",
    )

    _, col_center, _ = st.columns([1, 1.35, 1])
    with col_center:
        if st.session_state["aguardando_nova_senha"]:
            usr_novo = st.session_state["aguardando_nova_senha"]
            with st.form("form_primeiro_acesso"):
                st.markdown('<div class="sin-login-header">Primeiro Acesso — Definir Senha</div>', unsafe_allow_html=True)
                st.caption(f"Usuário: **{usr_novo}**")
                nova_senha = st.text_input("Cadastre sua senha de acesso", type="password")
                conf_senha = st.text_input("Confirme sua senha", type="password")
                c_ok, c_voltar = st.columns(2)
                btn_salvar = c_ok.form_submit_button("Salvar e Entrar", type="primary", use_container_width=True)
                btn_cancelar = c_voltar.form_submit_button("Voltar", use_container_width=True)

                if btn_cancelar:
                    st.session_state["aguardando_nova_senha"] = ""
                    st.rerun()
                if btn_salvar:
                    if len(nova_senha.strip()) < 4:
                        st.error("Defina uma senha com pelo menos 4 caracteres.")
                    elif not hmac.compare_digest(nova_senha, conf_senha):
                        st.error("As senhas digitadas não coincidem.")
                    else:
                        st.session_state["senhas_primeiro_acesso"][usr_novo.lower()] = nova_senha
                        st.session_state["autenticado"] = True
                        st.session_state["usuario_logado"] = usr_novo
                        st.session_state["aguardando_nova_senha"] = ""
                        st.rerun()
        else:
            with st.form("form_login_corporativo"):
                st.markdown('<div class="sin-login-header">Autenticação Corporativa</div>', unsafe_allow_html=True)
                usuario_in = st.text_input("Usuário")
                senha_in = st.text_input("Senha (deixe em branco no 1º acesso)", type="password")
                submit_login = st.form_submit_button(
                    "Acessar Painel de Conciliação",
                    type="primary",
                    use_container_width=True,
                )

                if submit_login:
                    usr_clean = usuario_in.strip()
                    usr_key = usr_clean.lower()
                    if not usr_clean:
                        st.error("Informe o seu usuário corporativo.")
                    else:
                        secrets_users = get_configured_users()
                        local_users = st.session_state["senhas_primeiro_acesso"]

                        if secrets_users:
                            if usr_key not in secrets_users:
                                st.error("Usuário não autorizado no cofre corporativo.")
                            else:
                                expected = secrets_users[usr_key]
                                if expected == "" and senha_in == "":
                                    st.session_state["aguardando_nova_senha"] = usr_clean
                                    st.rerun()
                                elif hmac.compare_digest(senha_in, expected):
                                    st.session_state["autenticado"] = True
                                    st.session_state["usuario_logado"] = usr_clean
                                    st.rerun()
                                else:
                                    st.error("Senha inválida para este usuário.")
                        else:
                            if usr_key in local_users:
                                if hmac.compare_digest(senha_in, local_users[usr_key]):
                                    st.session_state["autenticado"] = True
                                    st.session_state["usuario_logado"] = usr_clean
                                    st.rerun()
                                else:
                                    st.error("Senha incorreta.")
                            elif senha_in == "":
                                st.session_state["aguardando_nova_senha"] = usr_clean
                                st.rerun()
                            else:
                                st.session_state["senhas_primeiro_acesso"][usr_key] = senha_in
                                st.session_state["autenticado"] = True
                                st.session_state["usuario_logado"] = usr_clean
                                st.rerun()

    st.stop()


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

CONTAS_BANDEIRAS_FBL5N = {"123321", "123324", "123326", "123323"}  # Master, Visa, Elo, Amex


def norm_text(s) -> str:
    if pd.isna(s) or s is None:
        return ""
    txt = unicodedata.normalize("NFKD", str(s)).encode("ASCII", "ignore").decode("ASCII")
    return re.sub(r"\s+", " ", txt).strip().upper()


def clean_digits(v) -> str:
    if pd.isna(v) or v is None:
        return ""
    s = str(v).strip()
    if "e+" in s.lower():
        try:
            s = f"{int(Decimal(s))}"
        except Exception:
            pass
    if s.endswith(".0"):
        s = s[:-2]
    return re.sub(r"\D", "", s)


def clean_auth(v) -> str:
    if pd.isna(v) or v is None:
        return ""
    s = str(v).strip()
    if s.endswith(".0"):
        s = s[:-2]
    return re.sub(r"\s+", "", s).upper()


def parse_brl_float(v) -> float:
    if pd.isna(v) or v is None:
        return 0.0
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).replace("R$", "").replace(" ", "").strip()
    if not s or s == "-":
        return 0.0
    if "," in s and "." in s:
        s = s.replace(".", "").replace(",", ".") if s.rfind(",") > s.rfind(".") else s.replace(",", "")
    elif "," in s:
        s = s.replace(",", ".")
    try:
        return float(s)
    except Exception:
        return 0.0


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
    return str(b or "").strip().title() or "Outro"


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
                if el.tag.endswith("}sheet") and el.attrib.get("name") == sheet_name:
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
                    r_num = int(el.attrib.get("r", 0))
                    if (r_num == 0 or r_num >= header_row) and cur_row:
                        rows.append(dict(cur_row))
                    cur_row = {}
                    seq_idx = 0
                    root.clear()

    if not rows:
        return pd.DataFrame()
    matrix = [[r.get(c, None) for c in range(1, max_col + 1)] for r in rows]
    hdr = [str(c).strip() if c is not None else f"col_{i}" for i, c in enumerate(matrix[0])]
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
        if not cli:
            continue
        try:
            cli_int = int(float(cli))
        except Exception:
            continue
        dc = clean_digits(r.get("CPF/CNPJ")) or clean_digits(r.get("CNPJ"))
        dp = dc.zfill(11) if 0 < len(dc) <= 11 else (dc.zfill(14) if 11 < len(dc) <= 14 else dc)
        nn = norm_text(r.get("Nome 1"))
        em = str(r.get("Endereço de e-mail") or "").strip().upper()
        info = (
            cli_int,
            str(r.get("Nome 1") or "").strip(),
            dp,
            str(r.get("Local") or "-").strip(),
            UF_MAP.get(str(r.get("Rg") or "").strip().upper(), "-"),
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
    em = str(email or "").strip().upper()
    if "@" in em and em in s_em:
        return s_em[em], "E-mail"
    return (800921, nome or "CLIENTE NÃO LOCALIZADO", dp, "-", "-"), "ALERTA_800921"


def index_controlpay(cp_bytes: bytes):
    df_cp = fast_read_excel_xml(cp_bytes, sheet_idx=1, header_row=1)
    by_auth, by_nsu = {}, {}
    for _, r in df_cp.iterrows():
        au = clean_auth(r.get("Token/ Referência", ""))
        nsu = clean_digits(r.get("NSU/TID", ""))
        cli_raw = str(r.get("Cliente") or "")
        m_doc = re.search(r"\(([\d\.\-\/]+)\)\s*(.*)", cli_raw)
        doc_cp = clean_digits(m_doc.group(1)) if m_doc else ""
        nom_cp = m_doc.group(2).strip() if m_doc else cli_raw.strip()
        ent = {"doc": doc_cp, "nome": nom_cp, "auth": au}
        if au:
            by_auth[au] = ent
            by_auth[au.lstrip("0")] = ent
        if nsu:
            by_nsu[nsu] = ent
    return by_auth, by_nsu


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
            if val is None or (isinstance(val, float) and pd.isna(val)) or str(val).strip() == "":
                return c
            if isinstance(val, (int, float)) and not isinstance(val, bool):
                v = ET.SubElement(c, f"{{{ns_main}}}v")
                v.text = str(val)
            else:
                c.attrib["t"] = "inlineStr"
                is_el = ET.SubElement(c, f"{{{ns_main}}}is")
                t_el = ET.SubElement(is_el, f"{{{ns_main}}}t")
                t_el.text = str(val)
            return c

        if overwrite_status_map is not None:
            for row_el in list(sheet_data):
                r_num = int(row_el.attrib.get("r", 0))
                if r_num <= 4:
                    continue
                pedido_val = ""
                status_cell = None
                for c_el in list(row_el):
                    ref = c_el.attrib.get("r", "")
                    c_letters = "".join(ch for ch in ref if ch.isalpha())
                    if c_letters == "C":
                        t = c_el.attrib.get("t", "")
                        v_el = next((x for x in c_el if x.tag.endswith("}v")), None)
                        is_el = next((x for x in c_el if x.tag.endswith("}is")), None)
                        if t == "s" and v_el is not None:
                            pedido_val = shared[int(v_el.text)]
                        elif t == "inlineStr" and is_el is not None:
                            pedido_val = "".join(x.text or "" for x in is_el.iter() if x.tag.endswith("}t"))
                        elif v_el is not None:
                            pedido_val = v_el.text or ""
                    elif c_letters == "O":
                        status_cell = c_el

                auth_key = clean_auth(pedido_val)
                if auth_key:
                    novo_status = (
                        "Baixa Automatica"
                        if (auth_key in overwrite_status_map or auth_key.lstrip("0") in overwrite_status_map)
                        else "Creditar"
                    )
                    new_c = make_inline_cell(f"O{r_num}", novo_status)
                    if status_cell is not None:
                        row_el.remove(status_cell)
                    row_el.append(new_c)

        if df_novos is not None and not df_novos.empty:
            existing_rows = [int(r.attrib.get("r", 0)) for r in sheet_data]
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
    parcelas, metodo_pgto, sap_idx, doc_val="", nom_val="", em_val="", data_lanc=""
):
    (sap_id, sap_nome, sap_doc, cidade, estado), origem_match = resolve_sap_id(sap_idx, doc_val, nom_val, em_val)
    br_norm = norm_brand(bandeira)
    acq_norm = str(adquirente or "").strip().title()
    id_acq = 3 if "STONE" in acq_norm.upper() else (2 if "GET" in acq_norm.upper() else 1)
    id_br = 3 if br_norm == "Master" else (2 if br_norm == "Visa" else (4 if br_norm == "Elo" else 1))

    alerta = None
    if sap_id == 800921:
        alerta = {
            "Plataforma": plataforma,
            "Adquirente": acq_norm,
            "Cod_Autorizacao": auth_code,
            "NSU": nsu,
            "Cliente_Extrato": nom_val or "NÃO IDENTIFICADO",
            "CPF_CNPJ": doc_val,
            "Bandeira": br_norm,
            "Valor": round(valor, 2),
            "ID_Atribuido": 800921,
        }

    reg = {
        "PLATAFORMA": plataforma,
        "TRANSACAO": str(data_venda or "")[:10],
        "PEDIDOS": auth_code,
        "ADQUIRENTE": acq_norm,
        "VALOR": round(valor, 2),
        "REF. HOST": nsu,
        "REF. HOST2": nsu,
        "BANDEIRA": br_norm,
        "CARTAO": str(cartao or "").strip(),
        "STATUS TRANSACAO": "Confirmada",
        "PARCELAS": max(1, int(float(parcelas or 1))),
        "NOME CLIENTE": sap_nome,
        "CPF/CNPJ": sap_doc or doc_val,
        "SAP": sap_id,
        "STATUS": "Creditar",
        "LANÇAMENTO": data_lanc,
        "OBS": auth_code,
        "METODO PGTO": norm_method(metodo_pgto),
        "OBSERVAÇÃO LOCAL": cidade,
        "DESCRIÇÃO": "-" if sap_id != 800921 else "NÃO LOCALIZADO BASE SAP (800921)",
        "MÊS": "Dezembro",
        "SEMANAS": "Semana 1",
        "ID_ADQUIRENTE": id_acq,
        "ID_BANDEIRA": id_br,
        "ESTADO": estado,
    }
    return reg, alerta


# ==============================================================================
# PÁGINA 1: MONTAR DADOS ADQUIRENTES (MESMA FORMATAÇÃO DA PÁGINA 2)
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

                    registros = []
                    alertas_800921 = []
                    chaves_vistas = set()
                    data_lanc = datetime.date.today().strftime("%d/%m/%Y")

                    def add_if_unique(reg, alerta):
                        chave = (clean_auth(reg["PEDIDOS"]), clean_digits(reg["REF. HOST"]), round(reg["VALOR"], 2))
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
                            if str(r.get("Status", "")).lower() != "paid":
                                continue
                            auth_code = clean_auth(r.get("Acquirer_Authorization_Code", ""))
                            nsu_val = clean_digits(r.get("NSU", ""))
                            doc_val = clean_digits(r.get("Customer_Document", ""))
                            nom_val = str(r.get("Customer_Name") or "").strip()
                            em_val = str(r.get("Customer_Email") or "").strip()

                            cp_hit = cp_auth.get(auth_code) or cp_auth.get(auth_code.lstrip("0")) or cp_nsu.get(nsu_val)
                            if cp_hit:
                                doc_val = doc_val or cp_hit["doc"]
                                nom_val = nom_val or cp_hit["nome"]

                            valor = float(r.get("Paid_Amount_In_Cents") or r.get("Amount_In_Cents") or 0) / 100.0
                            cartao = f"{clean_digits(r.get('Card_First_Six_Digits',''))}******{clean_digits(r.get('Card_Last_Four_Digits',''))}"
                            reg, alerta = build_registro(
                                plataforma="Pagar.Me",
                                data_venda=r.get("Created_Date", data_lanc),
                                auth_code=auth_code,
                                adquirente=r.get("Acquirer") or "Pagarme",
                                valor=valor,
                                nsu=nsu_val,
                                bandeira=r.get("Card_Brand"),
                                cartao=cartao,
                                parcelas=r.get("Installments"),
                                metodo_pgto=r.get("Payment_Method"),
                                sap_idx=sap_idx,
                                doc_val=doc_val,
                                nom_val=nom_val,
                                em_val=em_val,
                                data_lanc=data_lanc,
                            )
                            add_if_unique(reg, alerta)

                    # 2. PayGo
                    if f_paygo:
                        df_pg = read_csv_smart(f_paygo.getvalue())
                        for _, r in df_pg.iterrows():
                            if "CONFIRM" not in norm_text(r.get("STATUS TRANSACAO", "")):
                                continue
                            auth_code = clean_auth(r.get("REF. HOST", ""))
                            pedido_pg = clean_auth(r.get("PEDIDO", ""))
                            nom_val = str(r.get("NOME CLIENTE") or "").strip()
                            doc_val = ""

                            cp_hit = cp_auth.get(auth_code) or cp_auth.get(auth_code.lstrip("0")) or cp_auth.get(pedido_pg)
                            if cp_hit:
                                doc_val = cp_hit["doc"]
                                if norm_text(nom_val) in ("", "SINIMPLANTE"):
                                    nom_val = cp_hit["nome"]

                            reg, alerta = build_registro(
                                plataforma="PayGo",
                                data_venda=r.get("TRANSACAO", data_lanc),
                                auth_code=auth_code or pedido_pg,
                                adquirente=r.get("ADQUIRENTE") or "PayGo",
                                valor=parse_brl_float(r.get("VALOR", 0)),
                                nsu=auth_code,
                                bandeira=r.get("BANDEIRA"),
                                cartao=r.get("CARTAO"),
                                parcelas=r.get("PARCELAS"),
                                metodo_pgto=r.get("METODO PGTO") or r.get("PRODUTO"),
                                sap_idx=sap_idx,
                                doc_val=doc_val,
                                nom_val=nom_val,
                                data_lanc=data_lanc,
                            )
                            add_if_unique(reg, alerta)

                    # 3. Extrato Stone (.xlsx -> aba Report)
                    if f_stone:
                        df_st = fast_read_excel_xml(f_stone.getvalue(), sheet_name="Report", sheet_idx=1, header_row=1)
                        for _, r in df_st.iterrows():
                            st_status = norm_text(r.get("ULTIMO STATUS", ""))
                            if st_status and "APROV" not in st_status and "CONFIRM" not in st_status:
                                continue
                            auth_code = clean_auth(r.get("CÓDIGO DE AUTORIZAÇÃO", ""))
                            nsu_val = clean_digits(r.get("STONE ID", ""))
                            doc_val = clean_digits(r.get("DOCUMENTO", ""))
                            nom_val = ""

                            cp_hit = cp_auth.get(auth_code) or cp_auth.get(auth_code.lstrip("0")) or cp_nsu.get(nsu_val)
                            if cp_hit:
                                nom_val = cp_hit["nome"]
                                if len(doc_val) != 11 and cp_hit["doc"]:
                                    doc_val = cp_hit["doc"]

                            reg, alerta = build_registro(
                                plataforma="Stone",
                                data_venda=r.get("DATA DA VENDA", data_lanc),
                                auth_code=auth_code,
                                adquirente="Stone",
                                valor=parse_brl_float(r.get("VALOR BRUTO", 0)),
                                nsu=nsu_val,
                                bandeira=r.get("BANDEIRA"),
                                cartao=r.get("N DO CARTAO"),
                                parcelas=r.get("N DE PARCELAS"),
                                metodo_pgto=r.get("PRODUTO"),
                                sap_idx=sap_idx,
                                doc_val=doc_val,
                                nom_val=nom_val,
                                data_lanc=data_lanc,
                            )
                            add_if_unique(reg, alerta)

                    # 4. Extrato GetNet (.xlsx -> aba CARTÕES, header na linha 8)
                    if f_getnet:
                        df_get = fast_read_excel_xml(f_getnet.getvalue(), sheet_name="CARTÕES", sheet_idx=1, header_row=8)
                        for _, r in df_get.iterrows():
                            st_get = norm_text(r.get("STATUS DA TRANSAÇÃO", ""))
                            if "APROV" not in st_get and "CONFIRM" not in st_get:
                                continue
                            auth_code = clean_auth(r.get("NÚMERO DE AUTORIZAÇÃO (AUT)", ""))
                            nsu_val = clean_digits(r.get("NÚMERO DO COMPROVANTE DE VENDAS (CV)", ""))
                            doc_val = ""
                            nom_val = ""

                            cp_hit = cp_auth.get(auth_code) or cp_auth.get(auth_code.lstrip("0")) or cp_nsu.get(nsu_val)
                            if cp_hit:
                                doc_val = cp_hit["doc"]
                                nom_val = cp_hit["nome"]

                            reg, alerta = build_registro(
                                plataforma="GetNet",
                                data_venda=r.get("DATA/HORA DA VENDA", data_lanc),
                                auth_code=auth_code,
                                adquirente="GetNet",
                                valor=parse_brl_float(r.get("VALOR BRUTO", 0)),
                                nsu=nsu_val,
                                bandeira=r.get("BANDEIRA"),
                                cartao=r.get("NÚMERO DO CARTÃO"),
                                parcelas=r.get("PARCELAS"),
                                metodo_pgto=r.get("MODALIDADE"),
                                sap_idx=sap_idx,
                                doc_val=doc_val,
                                nom_val=nom_val,
                                data_lanc=data_lanc,
                            )
                            add_if_unique(reg, alerta)

                    df_novos = pd.DataFrame(registros)
                    xlsm_out = update_xlsm_dados_adquirentes(f_xlsm.getvalue(), df_novos=df_novos)

                    m1, m2, m3 = st.columns(3)
                    m1.metric("Transações Consolidadas", f"{len(df_novos)}")
                    m2.metric("Valor Bruto Total", f"R$ {df_novos['VALOR'].sum():,.2f}" if not df_novos.empty else "R$ 0,00")
                    m3.metric("Alertas ID 800921", f"{len(alertas_800921)}")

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
# ROTEAMENTO E MENU LATERAL UNIFICADO
# ==============================================================================
pag_principal = st.Page(pagina_montar_dados_adquirentes, title="Montar Dados Adquirentes", default=True)
paginas = [pag_principal]

if os.path.isdir("pages"):
    for fname in sorted(os.listdir("pages")):
        if fname.endswith(".py") and not fname.startswith("__"):
            titulo_pag = re.sub(r"^\d+[_\s-]+", "", fname[:-3]).replace("_", " ")
            paginas.append(st.Page(os.path.join("pages", fname), title=titulo_pag))

nav = st.navigation(paginas)

# Renderiza o bloco lateral de usuário apenas na Página 1 (a Página 2 já possui o seu próprio)
verificar_autenticacao(render_sidebar=(nav == pag_principal))

nav.run()