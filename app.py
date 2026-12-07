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
# IDENTIDADE VISUAL OFICIAL — BRANDBOOK S.I.N. IMPLANT SYSTEM (PT-BR)
# Cores Oficiais (Pág. 42):
#   - Azul S.I.N.:         #00629D (PANTONE 7692 C)
#   - Laranja S.I.N.:      #ED8C00 (PANTONE 144 C)
#   - Vermelho S.I.N.:     #C20019 (PANTONE 3517 C)
#   - Cinza Claro S.I.N.:  #D8D4D7 (PANTONE Warm Gray C)
#   - Cinza Chumbo S.I.N.: #545860 (PANTONE Cool Gray 11 C)
# Tipografia (Págs. 46-48): Aller / Brandon Grotesque / Trebuchet MS
# ==============================================================================
SIN_COLORS = {
    "azul": "#00629D",
    "azul_hover": "#004D7A",
    "laranja": "#ED8C00",
    "vermelho": "#C20019",
    "cinza_claro": "#D8D4D7",
    "cinza_chumbo": "#545860",
    "texto_escuro": "#23272D",
    "fundo_app": "#F5F5F6",
    "branco": "#FFFFFF",
}

SIN_CSS = f"""
<style>
html, body, [class*="css"], .stApp,
[data-testid="stAppViewContainer"],
[data-testid="stMain"] {{
    font-family: 'Aller', 'Brandon Grotesque', 'Trebuchet MS', sans-serif !important;
    background-color: {SIN_COLORS["fundo_app"]} !important;
    color: {SIN_COLORS["cinza_chumbo"]} !important;
}}

header[data-testid="stHeader"] {{
    background: transparent !important;
}}

.block-container {{
    padding-top: 2.0rem !important;
    padding-bottom: 2.5rem !important;
    max-width: 1220px;
}}

/* Textos nítidos em Cinza Chumbo S.I.N. (#545860) na área principal */
[data-testid="stMain"] p,
[data-testid="stMain"] span,
[data-testid="stMain"] label,
[data-testid="stMain"] li,
[data-testid="stMain"] h1,
[data-testid="stMain"] h2,
[data-testid="stMain"] h3,
[data-testid="stMain"] h4,
[data-testid="stMain"] [data-testid="stWidgetLabel"],
[data-testid="stMain"] [data-testid="stWidgetLabel"] p,
[data-testid="stMain"] [data-testid="stMarkdownContainer"] p {{
    color: {SIN_COLORS["cinza_chumbo"]};
}}

[data-testid="stMain"] [data-testid="stCaptionContainer"],
[data-testid="stMain"] [data-testid="stCaptionContainer"] p {{
    color: {SIN_COLORS["cinza_chumbo"]} !important;
    opacity: 0.85;
}}

/* ============================================================================
   BARRA LATERAL — AZUL S.I.N. (#00629D) + BRANDBOOK POSIÇÃO 1 E CONTRASTE
   ============================================================================ */
section[data-testid="stSidebar"] {{
    background-color: {SIN_COLORS["azul"]} !important;
    border-right: 1px solid {SIN_COLORS["azul_hover"]};
}}

/* Cabeçalho da Sidebar: Logo Auxiliar 1 Branca (Posição 1) + Botão Recolher */
[data-testid="stSidebarHeader"] {{
    padding: 16px 14px 14px 18px !important;
    margin-bottom: 6px !important;
    border-bottom: 1px solid rgba(255, 255, 255, 0.22) !important;
    align-items: center !important;
}}

[data-testid="stSidebarHeader"] img,
[data-testid="stLogo"] {{
    height: 36px !important;
    min-width: 112px !important;
    width: auto !important;
    max-width: 175px !important;
    object-fit: contain !important;
}}

[data-testid="stSidebarHeader"] button,
[data-testid="stSidebarCollapseButton"] button {{
    color: {SIN_COLORS["branco"]} !important;
    background: transparent !important;
}}

[data-testid="stSidebarHeader"] svg,
[data-testid="stSidebarCollapseButton"] svg {{
    fill: {SIN_COLORS["branco"]} !important;
    color: {SIN_COLORS["branco"]} !important;
}}

/* Fallback se st.logo não estiver disponível */
.sin-sidebar-logo {{
    padding: 14px 16px 18px 16px;
    margin-bottom: 8px;
    border-bottom: 1px solid rgba(255, 255, 255, 0.25);
    display: flex;
    align-items: center;
    justify-content: flex-start;
}}

.sin-sidebar-logo img {{
    min-width: 110px;
    height: 36px;
    width: auto;
    object-fit: contain;
    display: block;
}}

/* Menu de Navegação Lateral (Páginas) — Alto Contraste */
[data-testid="stSidebarNav"] {{
    padding-top: 6px !important;
    padding-bottom: 8px !important;
}}

[data-testid="stSidebarNav"] ul,
[data-testid="stSidebarNavItems"] {{
    padding: 0 10px !important;
    gap: 4px !important;
}}

[data-testid="stSidebarNav"] a,
[data-testid="stSidebarNavLink"],
[data-testid="stSidebarNavItems"] a {{
    border-radius: 8px !important;
    padding: 10px 14px !important;
    margin: 2px 0 !important;
    background-color: transparent !important;
    border-left: 4px solid transparent !important;
    transition: all 0.18s ease !important;
    text-decoration: none !important;
}}

[data-testid="stSidebarNav"] a *,
[data-testid="stSidebarNavLink"] *,
[data-testid="stSidebarNavItems"] a * {{
    color: {SIN_COLORS["branco"]} !important;
    font-size: 14px !important;
    font-weight: 500 !important;
    letter-spacing: 0.01em !important;
}}

[data-testid="stSidebarNav"] a:hover,
[data-testid="stSidebarNavLink"]:hover,
[data-testid="stSidebarNavItems"] a:hover {{
    background-color: rgba(255, 255, 255, 0.16) !important;
}}

/* Página Selecionada: Cartão Branco + Laranja S.I.N. (#ED8C00) + Texto Azul S.I.N. (#00629D) */
[data-testid="stSidebarNav"] a[aria-current="page"],
[data-testid="stSidebarNavLink"][aria-current="page"],
[data-testid="stSidebarNavItems"] a[aria-current="page"] {{
    background-color: {SIN_COLORS["branco"]} !important;
    border-left: 4px solid {SIN_COLORS["laranja"]} !important;
    box-shadow: 0 2px 8px rgba(0, 45, 75, 0.25) !important;
}}

[data-testid="stSidebarNav"] a[aria-current="page"] *,
[data-testid="stSidebarNavLink"][aria-current="page"] *,
[data-testid="stSidebarNavItems"] a[aria-current="page"] * {{
    color: {SIN_COLORS["azul"]} !important;
    font-weight: 700 !important;
}}

[data-testid="stSidebarNavSeparator"] {{
    border-bottom: 1px solid rgba(255, 255, 255, 0.22) !important;
    margin: 8px 16px !important;
}}

/* Textos diretamente sobre o fundo Azul S.I.N. (#00629D) na área inferior da sidebar */
section[data-testid="stSidebar"] [data-testid="stWidgetLabel"] p,
section[data-testid="stSidebar"] [data-testid="stWidgetLabel"] label,
section[data-testid="stSidebar"] [data-testid="stCheckbox"] label span,
section[data-testid="stSidebar"] h1,
section[data-testid="stSidebar"] h2,
section[data-testid="stSidebar"] h3 {{
    color: {SIN_COLORS["branco"]} !important;
}}

section[data-testid="stSidebar"] [data-testid="stSidebarUserContent"] [data-testid="stMarkdownContainer"] > p,
section[data-testid="stSidebar"] [data-testid="stSidebarUserContent"] [data-testid="stMarkdownContainer"] > strong,
section[data-testid="stSidebar"] [data-testid="stCaptionContainer"] p {{
    color: {SIN_COLORS["branco"]} !important;
}}

section[data-testid="stSidebar"] hr {{
    border-color: rgba(255, 255, 255, 0.22) !important;
}}

/* Cartões, caixas brancas, alertas e expanders dentro da Sidebar -> Texto escuro de alto contraste */
section[data-testid="stSidebar"] div[style*="background"],
section[data-testid="stSidebar"] [data-testid="stVerticalBlockBorderWrapper"],
section[data-testid="stSidebar"] [data-testid="stAlert"],
section[data-testid="stSidebar"] [data-testid="stExpander"],
section[data-testid="stSidebar"] [data-testid="stForm"] {{
    background-color: {SIN_COLORS["branco"]} !important;
    color: {SIN_COLORS["texto_escuro"]} !important;
    border-radius: 10px !important;
}}

section[data-testid="stSidebar"] div[style*="background"] p,
section[data-testid="stSidebar"] div[style*="background"] span,
section[data-testid="stSidebar"] div[style*="background"] div,
section[data-testid="stSidebar"] div[style*="background"] label,
section[data-testid="stSidebar"] div[style*="background"] small,
section[data-testid="stSidebar"] [data-testid="stVerticalBlockBorderWrapper"] p,
section[data-testid="stSidebar"] [data-testid="stVerticalBlockBorderWrapper"] span,
section[data-testid="stSidebar"] [data-testid="stVerticalBlockBorderWrapper"] label,
section[data-testid="stSidebar"] [data-testid="stAlert"] p,
section[data-testid="stSidebar"] [data-testid="stAlert"] span,
section[data-testid="stSidebar"] [data-testid="stAlert"] div,
section[data-testid="stSidebar"] [data-testid="stExpander"] summary,
section[data-testid="stSidebar"] [data-testid="stExpander"] summary span,
section[data-testid="stSidebar"] [data-testid="stExpander"] label,
section[data-testid="stSidebar"] [data-testid="stExpander"] p,
section[data-testid="stSidebar"] [data-testid="stForm"] p,
section[data-testid="stSidebar"] [data-testid="stForm"] span,
section[data-testid="stSidebar"] [data-testid="stForm"] label {{
    color: {SIN_COLORS["texto_escuro"]} !important;
}}

section[data-testid="stSidebar"] div[style*="background"] strong,
section[data-testid="stSidebar"] div[style*="background"] h1,
section[data-testid="stSidebar"] div[style*="background"] h2,
section[data-testid="stSidebar"] div[style*="background"] h3,
section[data-testid="stSidebar"] div[style*="background"] h4,
section[data-testid="stSidebar"] [data-testid="stVerticalBlockBorderWrapper"] strong {{
    color: {SIN_COLORS["azul"]} !important;
}}

/* Inputs dentro da Sidebar (fundo branco e texto escuro nítido) */
section[data-testid="stSidebar"] input,
section[data-testid="stSidebar"] [data-baseweb="select"] > div {{
    background-color: {SIN_COLORS["branco"]} !important;
    color: {SIN_COLORS["texto_escuro"]} !important;
    border: 1px solid {SIN_COLORS["cinza_claro"]} !important;
}}

section[data-testid="stSidebar"] [data-baseweb="select"] span {{
    color: {SIN_COLORS["texto_escuro"]} !important;
}}

/* Botões da Sidebar (Alterar senha = branco + Laranja/Vermelho S.I.N.; Sair = Vermelho S.I.N.) */
section[data-testid="stSidebar"] button[kind="secondary"],
section[data-testid="stSidebar"] [data-testid="baseButton-secondary"] {{
    background-color: {SIN_COLORS["branco"]} !important;
    color: {SIN_COLORS["azul"]} !important;
    border: none !important;
    border-top: 3px solid {SIN_COLORS["laranja"]} !important;
    border-bottom: 3px solid {SIN_COLORS["vermelho"]} !important;
    border-radius: 8px !important;
    font-weight: 700 !important;
}}

section[data-testid="stSidebar"] button[kind="secondary"] *,
section[data-testid="stSidebar"] [data-testid="baseButton-secondary"] * {{
    color: {SIN_COLORS["azul"]} !important;
}}

section[data-testid="stSidebar"] button[kind="primary"],
section[data-testid="stSidebar"] [data-testid="baseButton-primary"] {{
    background-color: {SIN_COLORS["vermelho"]} !important;
    color: {SIN_COLORS["branco"]} !important;
    border: none !important;
    border-radius: 8px !important;
    font-weight: 700 !important;
}}

section[data-testid="stSidebar"] button[kind="primary"] *,
section[data-testid="stSidebar"] [data-testid="baseButton-primary"] * {{
    color: {SIN_COLORS["branco"]} !important;
}}

/* ============================================================================
   CABEÇALHO INSTITUCIONAL S.I.N. — LOGO PRIORITÁRIO POSIÇÃO 3 (PÁGS. 24-34)
   ============================================================================ */
.sin-header-card {{
    background-color: {SIN_COLORS["branco"]};
    border: 1px solid {SIN_COLORS["cinza_claro"]};
    border-top: 4px solid {SIN_COLORS["laranja"]};
    border-bottom: 4px solid {SIN_COLORS["vermelho"]};
    border-radius: 14px;
    padding: 24px 32px 20px 32px;
    margin-bottom: 24px;
    box-shadow: 0 3px 14px rgba(84, 88, 96, 0.07);
}}

.sin-header-top {{
    display: flex;
    align-items: flex-start;
    justify-content: space-between;
    gap: 24px;
    flex-wrap: wrap;
}}

.sin-header-info {{
    flex: 1 1 560px;
}}

.sin-badge {{
    display: inline-block;
    border: 1.5px solid {SIN_COLORS["laranja"]};
    color: {SIN_COLORS["laranja"]} !important;
    background-color: {SIN_COLORS["branco"]};
    border-radius: 999px;
    padding: 4px 14px;
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 0.05em;
    text-transform: uppercase;
    margin-bottom: 14px;
}}

/* Hierarquia Tipográfica Brandbook (Pág. 49): Headline 27px Bold */
.sin-title {{
    color: {SIN_COLORS["azul"]} !important;
    font-size: 27px;
    font-weight: 700;
    line-height: 1.22;
    margin: 0 0 8px 0;
    letter-spacing: 0;
}}

.sin-subtitle {{
    color: {SIN_COLORS["cinza_chumbo"]} !important;
    font-size: 14px;
    font-weight: 400;
    margin: 0;
}}

/* Posição 3 (Topo Direito) com Margem de Segurança (100% Shield) e Redução >= 85px */
.sin-logo-wrap {{
    padding: 12px 16px;
    display: flex;
    align-items: center;
    justify-content: flex-end;
    flex-shrink: 0;
}}

.sin-logo-wrap img {{
    min-width: 125px;
    height: 44px;
    width: auto;
    object-fit: contain;
    display: block;
}}

.sin-acronym-bar {{
    margin-top: 14px;
    padding-top: 10px;
    border-top: 1px solid {SIN_COLORS["cinza_claro"]};
    display: flex;
    align-items: center;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 8px;
    font-size: 12px;
    color: {SIN_COLORS["cinza_chumbo"]} !important;
}}

.sin-acronym-text {{
    font-weight: 700;
    color: {SIN_COLORS["azul"]} !important;
    letter-spacing: 0.02em;
}}

.sin-acronym-text span.plus {{
    color: {SIN_COLORS["laranja"]} !important;
}}

.sin-acronym-text span.eq {{
    color: {SIN_COLORS["vermelho"]} !important;
}}

/* ============================================================================
   TÍTULOS DE SEÇÃO (SUBTÍTULOS 18px) E CAIXAS DE UPLOAD
   ============================================================================ */
.sin-col-heading {{
    color: {SIN_COLORS["azul"]} !important;
    font-size: 18px;
    font-weight: 700;
    margin: 4px 0 12px 0;
    line-height: 1.25;
}}

[data-testid="stFileUploaderDropzone"] {{
    background-color: {SIN_COLORS["branco"]} !important;
    border: 1px solid {SIN_COLORS["cinza_claro"]} !important;
    border-top: 3px solid {SIN_COLORS["laranja"]} !important;
    border-bottom: 3px solid {SIN_COLORS["vermelho"]} !important;
    border-radius: 10px !important;
    padding: 18px 16px !important;
    display: flex !important;
    flex-direction: column !important;
    align-items: center !important;
    justify-content: center !important;
    text-align: center !important;
    box-shadow: 0 2px 8px rgba(84, 88, 96, 0.05) !important;
}}

[data-testid="stFileUploaderDropzone"]:hover {{
    background-color: #FAFAFB !important;
}}

[data-testid="stFileUploaderDropzoneInstructions"] {{
    display: flex !important;
    flex-direction: column !important;
    align-items: center !important;
    text-align: center !important;
}}

[data-testid="stFileUploaderDropzoneInstructions"] div,
[data-testid="stFileUploaderDropzoneInstructions"] span {{
    color: {SIN_COLORS["cinza_chumbo"]} !important;
    font-weight: 600 !important;
}}

[data-testid="stFileUploaderDropzoneInstructions"] small {{
    color: {SIN_COLORS["cinza_chumbo"]} !important;
    font-weight: 600 !important;
    font-size: 12px !important;
}}

[data-testid="stFileUploaderDropzone"] button {{
    background-color: #F4F4F5 !important;
    color: {SIN_COLORS["cinza_chumbo"]} !important;
    border: 1px solid {SIN_COLORS["cinza_claro"]} !important;
    border-radius: 6px !important;
    font-weight: 600 !important;
    padding: 5px 16px !important;
    margin-bottom: 6px !important;
}}

[data-testid="stFileUploaderDropzone"] button:hover {{
    background-color: {SIN_COLORS["azul"]} !important;
    color: {SIN_COLORS["branco"]} !important;
    border-color: {SIN_COLORS["azul"]} !important;
}}

[data-testid="stFileUploaderFile"] {{
    background-color: {SIN_COLORS["branco"]} !important;
    border: 1px solid {SIN_COLORS["cinza_claro"]} !important;
    border-radius: 8px !important;
    padding: 6px 10px !important;
}}

[data-testid="stFileUploaderFileName"],
[data-testid="stFileUploaderFile"] small {{
    color: {SIN_COLORS["cinza_chumbo"]} !important;
}}

/* ============================================================================
   LOGIN, INPUTS, BOTÕES PRINCIPAIS, ABAS E MÉTRICAS
   ============================================================================ */
div[data-testid="stForm"] {{
    background-color: {SIN_COLORS["branco"]} !important;
    border: 1px solid {SIN_COLORS["cinza_claro"]} !important;
    border-top: 3px solid {SIN_COLORS["laranja"]} !important;
    border-bottom: 3px solid {SIN_COLORS["vermelho"]} !important;
    border-radius: 12px;
    padding: 24px 26px;
    box-shadow: 0 2px 10px rgba(84, 88, 96, 0.05);
}}

div[data-testid="stTextInput"] input {{
    background-color: {SIN_COLORS["branco"]} !important;
    color: {SIN_COLORS["texto_escuro"]} !important;
    border: 1px solid {SIN_COLORS["cinza_claro"]} !important;
    border-radius: 8px !important;
}}

div[data-testid="stTextInput"] input:focus {{
    border-color: {SIN_COLORS["azul"]} !important;
    box-shadow: 0 0 0 2px rgba(0, 98, 157, 0.18) !important;
}}

[data-testid="stMain"] button[kind="primary"],
[data-testid="stMain"] [data-testid="baseButton-primary"],
[data-testid="stMain"] [data-testid="stFormSubmitButton"] button,
[data-testid="stMain"] [data-testid="stDownloadButton"] button {{
    background-color: {SIN_COLORS["azul"]} !important;
    color: {SIN_COLORS["branco"]} !important;
    border: none !important;
    border-bottom: 3px solid {SIN_COLORS["vermelho"]} !important;
    border-radius: 8px !important;
    font-weight: 700 !important;
    padding: 0.55rem 1.2rem !important;
    transition: all 0.2s ease !important;
}}

[data-testid="stMain"] button[kind="primary"] *,
[data-testid="stMain"] [data-testid="baseButton-primary"] *,
[data-testid="stMain"] [data-testid="stFormSubmitButton"] button *,
[data-testid="stMain"] [data-testid="stDownloadButton"] button * {{
    color: {SIN_COLORS["branco"]} !important;
}}

[data-testid="stMain"] button[kind="primary"]:hover,
[data-testid="stMain"] [data-testid="baseButton-primary"]:hover,
[data-testid="stMain"] [data-testid="stFormSubmitButton"] button:hover,
[data-testid="stMain"] [data-testid="stDownloadButton"] button:hover {{
    background-color: {SIN_COLORS["azul_hover"]} !important;
    border-bottom-color: {SIN_COLORS["laranja"]} !important;
}}

/* Abas (Tabs) */
button[data-baseweb="tab"] {{
    font-weight: 700 !important;
    color: {SIN_COLORS["cinza_chumbo"]} !important;
}}

button[data-baseweb="tab"] * {{
    color: inherit !important;
}}

button[data-baseweb="tab"][aria-selected="true"] {{
    color: {SIN_COLORS["azul"]} !important;
}}

div[data-baseweb="tab-highlight"] {{
    background-color: {SIN_COLORS["laranja"]} !important;
}}

/* Métricas e Alertas — Fonte proporcional para exibir valores inteiros sem corte */
[data-testid="stMetric"] {{
    background-color: {SIN_COLORS["branco"]} !important;
    border: 1px solid {SIN_COLORS["cinza_claro"]} !important;
    border-top: 3px solid {SIN_COLORS["laranja"]} !important;
    border-bottom: 3px solid {SIN_COLORS["vermelho"]} !important;
    border-radius: 10px !important;
    padding: 12px 14px !important;
}}

[data-testid="stMetricLabel"],
[data-testid="stMetricLabel"] p {{
    color: {SIN_COLORS["cinza_chumbo"]} !important;
    font-size: 0.85rem !important;
    font-weight: 700 !important;
}}

[data-testid="stMetricValue"],
[data-testid="stMetricValue"] div {{
    color: {SIN_COLORS["azul"]} !important;
    font-size: 1.35rem !important;
    font-weight: 800 !important;
    line-height: 1.25 !important;
    white-space: nowrap !important;
    overflow: visible !important;
    text-overflow: unset !important;
}}

[data-testid="stMetricDelta"],
[data-testid="stMetricDelta"] div {{
    font-size: 0.8rem !important;
}}

[data-testid="stAlert"] p,
[data-testid="stAlert"] span {{
    color: {SIN_COLORS["texto_escuro"]} !important;
}}
</style>
"""
st.markdown(SIN_CSS, unsafe_allow_html=True)


# ==============================================================================
# CARREGAMENTO DAS LOGOS OFICIAIS DO REPOSITÓRIO (BRANDBOOK PÁGS. 24-31 & 44)
# - Prioritária (Colorida Horizontal): fundos claros (#FFFFFF / #D8D4D7)
# - Auxiliar 1 (Branca Horizontal):    fundos coloridos (#00629D Azul S.I.N.)
# - Auxiliar 2 (Azul Horizontal):      fundos claros alternativos
# - Auxiliar 3 (Cinza Horizontal):     fundos claros monocromáticos
# ==============================================================================
LOGO_MAP_BRANDBOOK = {
    "colorido": [
        "s.i.n.-logo-rgb-colorido.png",
        "s.i.n.-logo-rgb-colorido (1).png",
        "s.i.n.-logo-rgb-azul (1).png",
    ],
    "branco": [
        "s.i.n.-logo-rgb-branco.png",
        "s.i.n.-logo-rgb-branco-vert.png",
    ],
    "azul": [
        "s.i.n.-logo-rgb-azul (1).png",
        "s.i.n.-logo-rgb-azul-vert.png",
    ],
    "cinza": [
        "s.i.n.-logo-rgb-cinza.png",
        "s.i.n.-logo-rgb-cinza-vert.png",
    ],
}


@st.cache_data(show_spinner=False)
def get_repo_logo_path(variante: str = "branco") -> str:
    """Retorna o caminho físico do arquivo original da logo S.I.N. no repositório."""
    preferred = LOGO_MAP_BRANDBOOK.get(variante, LOGO_MAP_BRANDBOOK["branco"])
    search_dirs = [".", "assets", "images", "img", "static", "pages"]

    for fname in preferred:
        for d in search_dirs:
            path = os.path.join(d, fname) if d != "." else fname
            if os.path.isfile(path):
                return path

    exts = (".png", ".jpg", ".jpeg", ".svg", ".webp")
    for d in search_dirs:
        if not os.path.isdir(d):
            continue
        for fname in sorted(os.listdir(d)):
            low = fname.lower()
            if low.endswith(exts) and ("s.i.n." in low or "sin" in low or "logo" in low):
                return os.path.join(d, fname)
    return ""


@st.cache_data(show_spinner=False)
def get_repo_logo_data_uri(variante: str = "colorido") -> str:
    """Carrega o arquivo original da logo S.I.N. em Base64 conforme o contraste do fundo."""
    path = get_repo_logo_path(variante)
    if not path or not os.path.isfile(path):
        return ""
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
        return ""


def get_repo_logo_html() -> str:
    uri = get_repo_logo_data_uri("colorido")
    if uri:
        return f'<div class="sin-logo-wrap"><img src="{uri}" alt="S.I.N. Implant System"></div>'
    return (
        f'<div class="sin-logo-wrap">'
        f'<span style="font-weight:800;font-size:18px;color:{SIN_COLORS["azul"]};letter-spacing:0.08em;">S. I. N.</span>'
        f'</div>'
    )


def render_sidebar_logo():
    uri = get_repo_logo_data_uri("branco")
    if uri:
        st.sidebar.markdown(
            f'<div class="sin-sidebar-logo"><img src="{uri}" alt="S.I.N. Implant System"></div>',
            unsafe_allow_html=True,
        )


def render_sin_header(titulo: str, subtitulo: str):
    logo_html = get_repo_logo_html()
    html_card = (
        f'<div class="sin-header-card">'
        f'<div class="sin-header-top">'
        f'<div class="sin-header-info">'
        f'<div class="sin-badge">S.I.N. IMPLANT SYSTEM &bull; CONTAS A RECEBER</div>'
        f'<h1 class="sin-title">{titulo}</h1>'
        f'<p class="sin-subtitle">{subtitulo}</p>'
        f'</div>'
        f'{logo_html}'
        f'</div>'
        f'<div class="sin-acronym-bar">'
        f'<div class="sin-acronym-text">'
        f'Soluções <span class="plus">+</span> Inovações <span class="eq">=</span> Novos Sorrisos'
        f'</div>'
        f'<div>Portal Financeiro &bull; Uso Interno</div>'
        f'</div>'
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

DEPARA_CONTAS_PADRAO = {
    "AMEX": "112023",
    "VISA": "112025",
    "MASTER": "112026",
    "ELO": "112028",
}

# Estabelecimentos Comerciais (EC) e Terminais conhecidos da GetNet
EC_GETNET_PAYGO = "1426773"
EC_GETNET_BAURU_FILIAIS = "4374425"
EC_GETNET_GATEWAY_9529899 = "9529899"
KNOWN_GETNET_ECS = (EC_GETNET_PAYGO, EC_GETNET_BAURU_FILIAIS, EC_GETNET_GATEWAY_9529899)
TERMINAL_GETNET_TESTE_16292261 = "16292261"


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
    - 'Confirmada' para Confirmada, Aprovada, Paid, Authorized e Transação executada com sucesso.
    - 'Cancelada' para Cancelada, Canceled, Cancelled, Refunded, Estornada e Chargeback.
    - '' para tentativas negadas, recusadas ou pendentes (ignoradas).
    """
    st_norm = norm_text(raw_status)
    if not st_norm:
        return ""
    if any(k in st_norm for k in ("CANCEL", "REFUND", "ESTORN", "CHARGEBACK", "DESFEIT")):
        return "Cancelada"
    if any(k in st_norm for k in ("CONFIRM", "APROV", "TRANSACAO EXECUTADA COM SUCESSO", "PAID", "AUTHORIZ")):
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
    s_sci = s.replace(",", ".")
    if re.fullmatch(r"[+-]?\d+(?:\.\d+)?[eE][+-]?\d+", s_sci):
        try:
            s = f"{int(Decimal(s_sci))}"
        except Exception:
            pass
    elif s.endswith(".0") or s.endswith(",0"):
        s = s[:-2]
    return re.sub(r"\D", "", s)


def parse_scientific_id_parts(v) -> tuple:
    """
    Decodifica identificadores longos em notação científica (ex.: '4,38...+13' ou '6,12...+17')
    retornando (exact_digits, significant_prefix, expected_total_len).
    """
    s = safe_str(v)
    if not s:
        return "", "", 0
    s_sci = s.replace(",", ".")
    m = re.fullmatch(r"[+-]?(\d+)(?:\.(\d+))?[eE]\+?(\d+)", s_sci)
    if m:
        int_part = m.group(1)
        frac_part = m.group(2) or ""
        exp_val = int(m.group(3))
        sig_prefix = int_part + frac_part
        total_len = len(int_part) + exp_val
        try:
            exact_digits = f"{int(Decimal(s_sci))}"
        except Exception:
            exact_digits = sig_prefix.ljust(total_len, "0") if total_len >= len(sig_prefix) else sig_prefix
        return exact_digits, sig_prefix, total_len
    digits = clean_digits(s)
    return digits, digits, len(digits)


def clean_auth(v) -> str:
    s = safe_str(v)
    if not s:
        return ""
    if s.endswith(".0"):
        s = s[:-2]
    return re.sub(r"\s+", "", s).upper()


def extract_pagarme_card(r) -> str:
    """Extrai e formata o número do cartão nos relatórios CSV da Pagar.me (Matriz e Filiais)."""
    direct_card = get_row_val(
        r,
        "Card_Number",
        "Card Number",
        "Masked_Card_Number",
        "Card_Masked_Number",
        "Número do cartão",
        "Numero do cartao",
        "Nº do cartão",
        "N° do cartão",
        "N do cartao",
        "Cartão",
        "Cartao",
        "Card",
        contains_keywords=["CARTAO"],
    )
    if not direct_card:
        direct_card = get_row_val(r, contains_keywords=["CARD", "NUMBER"])
    if not direct_card:
        direct_card = get_row_val(r, contains_keywords=["MASKED"])

    p6 = clean_digits(
        get_row_val(
            r,
            "Card_First_Six_Digits",
            "Card First Six Digits",
            "First_Six_Digits",
            "First Six Digits",
            "Card_Bin",
            "Bin",
            "Primeiros 6 dígitos",
            "Primeiros 6 digitos",
            contains_keywords=["FIRST", "SIX"],
        )
    )
    if not p6:
        p6 = clean_digits(get_row_val(r, contains_keywords=["PRIMEIROS"]))

    p4 = clean_digits(
        get_row_val(
            r,
            "Card_Last_Four_Digits",
            "Card Last Four Digits",
            "Last_Four_Digits",
            "Last Four Digits",
            "Card_Last4",
            "Last4",
            "Últimos 4 dígitos",
            "Ultimos 4 digitos",
            "Final do cartão",
            "Final do cartao",
            contains_keywords=["LAST", "FOUR"],
        )
    )
    if not p4:
        p4 = clean_digits(get_row_val(r, contains_keywords=["ULTIMOS"]))
    if not p4:
        p4 = clean_digits(get_row_val(r, contains_keywords=["FINAL", "CARTAO"]))

    if p6 and p4:
        return f"{p6}******{p4}"

    if direct_card:
        dc_clean = safe_str(direct_card)
        digits_only = clean_digits(dc_clean)
        if "*" in dc_clean or "X" in dc_clean.upper():
            return dc_clean
        if len(digits_only) == 4:
            return f"{p6}******{digits_only}" if p6 else f"******{digits_only}"
        if len(digits_only) >= 10:
            return f"{digits_only[:6]}******{digits_only[-4:]}"
        return dc_clean

    if p4:
        return f"******{p4}"
    if p6:
        return f"{p6}******"
    return ""


def card_match_score(card_a: str, card_b: str) -> int:
    """
    Compara dois números de cartão mascarados:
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


def parse_brl_decimal(v) -> Decimal:
    if v is None:
        return Decimal("0.00")
    if isinstance(v, Decimal):
        return v
    if isinstance(v, (int, float)):
        val = float(v)
        if math.isnan(val) or math.isinf(val):
            return Decimal("0.00")
        return Decimal(str(round(val, 2)))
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


def format_sap_brl(val: Decimal) -> str:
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

    resolved_header_row = header_row
    if auto_header_keywords:
        for r_num, r_dict in all_rows[:35]:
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
    """
    Retorna (by_auth, by_nsu, entries_list):
      - by_auth e by_nsu: indexam Autorização e NSU/TID (incluindo decodificação de notação científica).
      - entries_list: usado para prefixo científico em NSU/TID e fallback do EC 1426773.
    """
    df_cp = fast_read_excel_xml(cp_bytes, sheet_idx=1, header_row=1)
    by_auth, by_nsu, entries = {}, {}, []
    if df_cp is None or df_cp.empty:
        return by_auth, by_nsu, entries

    for idx, r in df_cp.iterrows():
        au = clean_auth(get_row_val(r, "Token/ Referência", "Token/Referência", "Autorização"))
        nsu = clean_digits(get_row_val(r, "NSU/TID", "NSU", contains_keywords=["NSU"]))
        cli_raw = get_row_val(r, "Cliente")
        m_doc = re.search(r"\(([\d\.\-\/]+)\)\s*(.*)", cli_raw)
        doc_cp = clean_digits(m_doc.group(1)) if m_doc else clean_digits(get_row_val(r, "CPF/CNPJ", "Documento"))
        nom_cp = m_doc.group(2).strip() if m_doc else cli_raw.strip()
        card_cp = extract_pagarme_card(r)

        val_cp = round(abs(parse_brl_float(get_row_val(r, "Valor", "Valor Bruto", "Valor Total", contains_keywords=["VALOR"]))), 2)
        brand_cp = norm_brand(get_row_val(r, "Bandeira", "Produto", "Forma de Pagamento", contains_keywords=["BANDEIRA"]))
        parc_cp = max(1, parse_int_safe(get_row_val(r, "Parcelas", "Qtd. Parcelas", "Nº Parcelas", contains_keywords=["PARCELA"]), default=1))
        dt_cp = format_date_br(get_row_val(r, "Data", "Data da Venda", "Data Transação", contains_keywords=["DATA"]), "")
        ec_cp = extract_known_ec(get_row_val(r, "Estabelecimento", "EC", contains_keywords=["ESTABELECIMENTO"]))

        ent = {
            "idx": idx,
            "doc": doc_cp,
            "nome": nom_cp,
            "card": card_cp,
            "auth": au,
            "nsu": nsu,
            "val": val_cp,
            "brand": brand_cp,
            "parcelas": parc_cp,
            "dt_br": dt_cp,
            "ec": ec_cp,
            "used_ec1426773": False,
        }
        entries.append(ent)
        if au:
            by_auth[au] = ent
            by_auth[au.lstrip("0")] = ent
        if nsu:
            by_nsu[nsu] = ent
            by_nsu[nsu.lstrip("0")] = ent
    return by_auth, by_nsu, entries


def match_controlpay_by_paygo_refhost(
    ref_host_raw: str,
    cp_nsu: dict,
    cp_entries: list,
    val: float = None,
    dt_br: str = "",
):
    """
    Cruza a coluna REF.HOST da PayGo (ex.: 4,38...+13 ou 6,12...+17) com NSU/TID do ControlPay:
      1) Match exato dos dígitos completos decodificados;
      2) Match por prefixo significativo + mesmo comprimento total caso o CSV tenha
         sido salvo com arredondamento de exibição científica do Excel.
    """
    exact_digits, sig_prefix, total_len = parse_scientific_id_parts(ref_host_raw)
    if not exact_digits:
        return None

    hit = cp_nsu.get(exact_digits) or cp_nsu.get(exact_digits.lstrip("0"))
    if hit:
        return hit

    if len(sig_prefix) >= 3 and len(sig_prefix) < total_len and cp_entries:
        cands = []
        val_abs = round(abs(val), 2) if val is not None else None
        for ent in cp_entries:
            ent_nsu = ent.get("nsu", "")
            if not ent_nsu or len(ent_nsu) != total_len:
                continue
            if not ent_nsu.startswith(sig_prefix):
                continue
            val_rank = 0 if (val_abs is not None and abs(ent["val"] - val_abs) <= 0.05) else 1
            dt_rank = 0 if (dt_br and ent["dt_br"] == dt_br) else 1
            cands.append((val_rank, dt_rank, ent["idx"], ent))
        if cands:
            cands.sort(key=lambda x: x[:3])
            return cands[0][3]

    return None


def match_controlpay_ec1426773(cp_entries: list, val: float, brand: str, parcelas, dt_br: str = ""):
    """
    Regra exclusiva para EC 1426773 (GetNet x PayGo):
    Cruza ControlPay x PayGo x Base ID SAP por Valor + Bandeira + Parcelas.
    """
    if not cp_entries:
        return None
    val_abs = round(abs(val), 2)
    if val_abs <= 0:
        return None
    brand_target = norm_brand(brand)
    parc_target = max(1, parse_int_safe(parcelas, default=1))

    cands = []
    for ent in cp_entries:
        if not (ent["doc"] or ent["nome"]):
            continue
        val_diff = abs(ent["val"] - val_abs)
        if val_diff > 0.05:
            continue
        if brand_target != "Outro" and ent["brand"] != "Outro" and ent["brand"] != brand_target:
            continue
        if ent["parcelas"] != parc_target:
            continue

        used_rank = 1 if ent["used_ec1426773"] else 0
        ec_rank = 0 if ent["ec"] == EC_GETNET_PAYGO else 1
        date_rank = 0 if (dt_br and ent["dt_br"] == dt_br) else 1
        exact_val_rank = 0 if val_diff <= 0.01 else 1
        cands.append((used_rank, ec_rank, exact_val_rank, date_rank, ent["idx"], ent))

    if not cands:
        return None
    cands.sort(key=lambda x: x[:5])
    best = cands[0][5]
    best["used_ec1426773"] = True
    return best


class AcquirerReconciler:
    """
    Indexa estritamente os registros reais (Confirmados e Cancelados) de Stone (Report)
    e GetNet (CARTÕES). Respeita os ECs e Terminais da GetNet:
      - 1426773 -> PayGo (cruza com PayGo por Valor + Bandeira + Número do Cartão)
      - 4374425 -> Filiais Bauru (SAP 800921)
      - 9529899 -> PayGo (quando na base PayGo) ou Pagar.Me Matriz (quando na base Pagar.Me)
      - Terminal 16292261 -> Transação de teste (considerar como cliente SAP 800921)
    """

    def __init__(self, df_stone: pd.DataFrame, df_getnet: pd.DataFrame, default_date: str = ""):
        self.items = []
        self.by_acq_auth_nsu = {}
        self.by_acq_auth_dt_val = {}
        self.by_acq_nsu_dt_val = {}
        self.by_acq_auth = {}
        self.by_acq_nsu = {}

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
                    "terminal": "",
                    "is_bauru_4374425": False,
                    "is_terminal_teste_16292261": False,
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

                terminal_raw = get_row_val(
                    r,
                    "NÚMERO DO TERMINAL",
                    "NUMERO DO TERMINAL",
                    "Nº DO TERMINAL",
                    "N° DO TERMINAL",
                    "N DO TERMINAL",
                    "TERMINAL",
                    "CÓDIGO DO TERMINAL",
                    "CODIGO DO TERMINAL",
                    contains_keywords=["TERMINAL"],
                )
                terminal_val = clean_digits(terminal_raw)
                is_terminal_teste_16292261 = (terminal_val.lstrip("0") == TERMINAL_GETNET_TESTE_16292261)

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
                    "terminal": terminal_val,
                    "is_bauru_4374425": is_bauru_4374425,
                    "is_terminal_teste_16292261": is_terminal_teste_16292261,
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
    def _pick_unmatched(cands, source_platform: str, st_class: str = "", val: float = None, allow_ec_1426773_for_pagarme: bool = False):
        if not cands:
            return None

        valid = []
        for c in cands:
            if c["matched"] or c["is_bauru_4374425"]:
                continue
            if source_platform == "Pagar.Me" and not allow_ec_1426773_for_pagarme and c["ec"] == EC_GETNET_PAYGO:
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
        auth_only_mode: bool = False,
    ):
        acqs_to_check = [acq_required] if acq_required in ("Stone", "GetNet") else (
            ["GetNet", "Stone"] if source_platform == "Pagar.Me" else []
        )
        if not acqs_to_check:
            return None

        auths = []
        for a in auth_candidates:
            ca = clean_auth(a)
            if ca and ca not in ("0", "00", "000000") and ca not in auths:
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

        for acq_curr in acqs_to_check:
            if auth_only_mode:
                for a in auths:
                    hit = self._pick_unmatched(
                        self.by_acq_auth.get((acq_curr, a)),
                        source_platform,
                        st_class,
                        val_abs,
                        allow_ec_1426773_for_pagarme=True,
                    )
                    if hit:
                        break
                if hit:
                    break
                continue

            for a in auths:
                for n in nsus:
                    hit = self._pick_unmatched(
                        self.by_acq_auth_nsu.get((acq_curr, a, n)),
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
                        self.by_acq_auth_dt_val.get((acq_curr, a, dt_br, val_abs)),
                        source_platform,
                        st_class,
                        val_abs,
                    )
                    if hit:
                        break

            if not hit and dt_br and val_abs is not None:
                for n in nsus:
                    hit = self._pick_unmatched(
                        self.by_acq_nsu_dt_val.get((acq_curr, n, dt_br, val_abs)),
                        source_platform,
                        st_class,
                        val_abs,
                    )
                    if hit:
                        break

            if not hit and not strict_only:
                for a in auths:
                    hit = self._pick_unmatched(
                        self.by_acq_auth.get((acq_curr, a)),
                        source_platform,
                        st_class,
                        val_abs,
                        allow_ec_1426773_for_pagarme=(source_platform == "Pagar.Me"),
                    )
                    if hit:
                        break

            if not hit and not strict_only:
                for n in nsus:
                    hit = self._pick_unmatched(
                        self.by_acq_nsu.get((acq_curr, n)),
                        source_platform,
                        st_class,
                        val_abs,
                    )
                    if hit:
                        break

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

    def get_unmatched_getnet_teste_16292261(self):
        res = []
        for it in self.items:
            if not it["matched"] and it["acq"] == "GetNet" and it["is_terminal_teste_16292261"]:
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

    ped_final = clean_auth(auth_code)
    ref1_final = clean_auth(nsu)
    ref2_final = clean_auth(ref_host2_override) or ref1_final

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
# MOTOR DE BATIMENTO E GERAÇÃO DE VBSCRIPT PARA TRANSAÇÃO SAP FB75
# ==============================================================================
def _vbs_escape(s: str) -> str:
    return safe_str(s).replace('"', '""').replace("\r", " ").replace("\n", " ")


def _normalizar_nsu_10_digitos_fb75(v) -> tuple:
    """
    Decodifica NSU / Comprovante inclusive em notação científica (ex.: '4,38621E+13',
    '4.386214158E+13', 43862141580000.0) e retorna (nsu_10_digitos, sig_prefix, total_len).
    """
    s = safe_str(v)
    if not s:
        return "", "", 0
    exact_digits, sig_prefix, total_len = parse_scientific_id_parts(s)
    s_sci = s.replace(",", ".")
    is_sci_or_float = bool(re.search(r"[eE][+-]?\d+", s_sci)) or ("." in s_sci)
    if not is_sci_or_float and s.isdigit():
        return s[:10], s, len(s)
    return (exact_digits[:10] if exact_digits else ""), sig_prefix, total_len


def _nsu_match_fb75(
    xlsm_nsu10: str,
    xlsm_sig: str,
    xlsm_len: int,
    ext_nsu10: str,
    ext_sig: str = "",
    ext_len: int = 0,
) -> bool:
    """Compara NSU em 10 dígitos com suporte a zeros à esquerda e arredondamento científico."""
    if not xlsm_nsu10 or not ext_nsu10:
        return False
    if xlsm_nsu10 == ext_nsu10 or xlsm_nsu10.lstrip("0") == ext_nsu10.lstrip("0"):
        return True
    # Suporte a truncamento/arredondamento de exibição científica no Excel/CSV
    if xlsm_sig and len(xlsm_sig) >= 4 and xlsm_len == ext_len:
        sig_cmp = xlsm_sig[:10]
        if ext_nsu10.startswith(sig_cmp):
            return True
    if ext_sig and len(ext_sig) >= 4 and xlsm_len == ext_len:
        sig_cmp = ext_sig[:10]
        if xlsm_nsu10.startswith(sig_cmp):
            return True
    return False


def _date_sort_key_br(dt_str: str) -> tuple:
    s = safe_str(dt_str)
    parts = s.split("/")
    if len(parts) == 3 and all(p.isdigit() for p in parts):
        return (int(parts[2]), int(parts[1]), int(parts[0]))
    return (9999, 12, 31)


def _rateio_parcelas_decimal(valor_total: Decimal, qtd_parcelas: int) -> list:
    n = max(1, int(qtd_parcelas))
    total_q = abs(valor_total).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    if total_q <= Decimal("0.00"):
        return []
    base_parc = (total_q / Decimal(n)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    parcelas_list = [base_parc] * n
    soma_parcial = sum(parcelas_list[:-1], Decimal("0.00"))
    ultima = (total_q - soma_parcial).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    parcelas_list[-1] = ultima
    return parcelas_list


def _indexar_extrato_operadora_fb75(df_ext: pd.DataFrame) -> tuple:
    """
    Indexa o arquivo Equals / extrato analítico (CSV/XLSX) por:
      - Cód. Autorização (chave principal)
      - NSU / Comprovante 10 dígitos (decodificando notação científica, para último caso)
      - Lista completa de registros (para busca científica em último caso)
    Extraindo: Cód. Autorização, Valor Bruto, Data da Venda, Previsão de Pagamento,
    Bandeira, Adquirente e NSU 10 dígitos.
    """
    by_auth = {}
    by_cv10 = {}
    all_items = []
    if df_ext is None or df_ext.empty:
        return by_auth, by_cv10, all_items

    for _, r in df_ext.iterrows():
        auth = clean_auth(
            get_row_val(
                r,
                "NÚMERO DE AUTORIZAÇÃO",
                "NUMERO DE AUTORIZACAO",
                "NÚMERO DE AUTORIZAÇÃO (AUT)",
                "CÓDIGO DE AUTORIZAÇÃO",
                "CODIGO DE AUTORIZACAO",
                "AUTORIZAÇÃO",
                "AUTORIZACAO",
                "Acquirer_Authorization_Code",
                "Authorization_Code",
                "PEDIDOS",
                contains_keywords=["AUTORIZACAO"],
            )
        )

        cv_raw = get_row_val(
            r,
            "Nº DO COMPROVANTE DE VENDAS",
            "NUMERO DO COMPROVANTE DE VENDAS",
            "NÚMERO DO COMPROVANTE DE VENDAS (CV)",
            "COMPROVANTE DE VENDAS",
            "STONE ID",
            "NSU",
            "REF. HOST2",
            "REF. HOST",
            "CV",
            contains_keywords=["COMPROVANTE"],
        )
        if not cv_raw:
            cv_raw = get_row_val(r, contains_keywords=["NSU"])
        cv10, cv_sig, cv_len = _normalizar_nsu_10_digitos_fb75(cv_raw)

        dt_venda = format_date_br(
            get_row_val(
                r,
                "DATA DA VENDA",
                "DATA/HORA DA VENDA",
                "DATA VENDA",
                "Created_Date",
                "TRANSACAO",
                contains_keywords=["DATA", "VENDA"],
            ),
            "",
        )
        prev_pgto = format_date_br(
            get_row_val(
                r,
                "PREVISÃO DE PAGAMENTO",
                "PREVISAO DE PAGAMENTO",
                "DATA PREVISTA",
                "DATA DE PAGAMENTO",
                "VENCIMENTO",
                contains_keywords=["PREVISAO"],
            ),
            dt_venda,
        )
        operadora = norm_text(
            norm_adquirente(
                get_row_val(
                    r,
                    "OPERADORA DO CARTÃO",
                    "OPERADORA DO CARTAO",
                    "OPERADORA",
                    "ADQUIRENTE",
                    "Acquirer",
                    contains_keywords=["OPERADORA"],
                )
            )
        )
        bandeira = norm_text(
            norm_brand(
                get_row_val(
                    r,
                    "BANDEIRA",
                    "BANDEIRA DO CARTÃO",
                    "BANDEIRA DO CARTAO",
                    "PRODUTO",
                    "Card_Brand",
                    contains_keywords=["BANDEIRA"],
                )
            )
        )
        if any(b in bandeira for b in ("MAESTRO", "MASTER", "MASTRO")):
            bandeira = "MASTER"
        val_bruto = parse_brl_decimal(
            get_row_val(r, "VALOR BRUTO", "VALOR DA PARCELA", "VALOR", contains_keywords=["VALOR"])
        )
        if val_bruto == Decimal("0.00"):
            cents_raw = get_row_val(r, "Paid_Amount_In_Cents", "Amount_In_Cents")
            if cents_raw:
                val_bruto = (parse_brl_decimal(cents_raw) / Decimal("100")).quantize(
                    Decimal("0.01"), rounding=ROUND_HALF_UP
                )

        if not auth and not cv10 and val_bruto == Decimal("0.00"):
            continue

        item = {
            "auth": auth,
            "cv10": cv10,
            "cv_sig": cv_sig,
            "cv_len": cv_len,
            "dt_venda": dt_venda,
            "prev_pgto": prev_pgto or dt_venda,
            "operadora": operadora,
            "bandeira": bandeira,
            "val_bruto": abs(val_bruto),
        }
        all_items.append(item)
        if auth:
            by_auth.setdefault(auth, []).append(item)
            if auth.lstrip("0") and auth.lstrip("0") != auth:
                by_auth.setdefault(auth.lstrip("0"), []).append(item)
        if cv10:
            by_cv10.setdefault(cv10, []).append(item)
            if cv10.lstrip("0") and cv10.lstrip("0") != cv10:
                by_cv10.setdefault(cv10.lstrip("0"), []).append(item)

    return by_auth, by_cv10, all_items


def build_fb75_lote_e_vbs(
    df_dados: pd.DataFrame,
    df_extrato_ext: pd.DataFrame = None,
    empresa_sap: str = "1000",
    status_alvo: str = "Creditar",
    exigir_confirmada: bool = True,
    modo_execucao: str = "Gravar Definitivo (Ctrl+S)",
    depara_contas: dict = None,
):
    contas_map = {norm_text(k): safe_str(v) for k, v in (depara_contas or DEPARA_CONTAS_PADRAO).items()}
    usar_batimento_ext = df_extrato_ext is not None and not df_extrato_ext.empty
    ext_by_auth, ext_by_cv10, ext_all_items = (
        _indexar_extrato_operadora_fb75(df_extrato_ext) if usar_batimento_ext else ({}, {}, [])
    )

    lotes_validos = []
    divergencias = []
    total_linhas_grade = 0
    valor_total_lote = Decimal("0.00")

    for idx, r in df_dados.iterrows():
        linha_num = idx + 1
        st_contabil = get_row_val(r, "STATUS")
        st_trans = get_row_val(r, "STATUS TRANSACAO")
        sap_raw = get_row_val(r, "SAP")
        sap_id = parse_int_safe(sap_raw, 0)
        pedido = clean_auth(get_row_val(r, "PEDIDOS"))[:16]
        val_dec = parse_brl_decimal(get_row_val(r, "VALOR"))
        bandeira_raw = get_row_val(r, "BANDEIRA")
        brand_key = norm_text(norm_brand(bandeira_raw))
        conta_razao = contas_map.get(brand_key, "")
        parcelas_qtd = max(1, parse_int_safe(get_row_val(r, "PARCELAS"), default=1))
        dt_trans = format_date_br(get_row_val(r, "TRANSACAO"), datetime.date.today().strftime("%d/%m/%Y"))
        adq_norm = norm_text(norm_adquirente(get_row_val(r, "ADQUIRENTE")))

        nsu_raw_xlsm = get_row_val(r, "REF. HOST2", "REF HOST2") or get_row_val(r, "REF. HOST", "REF HOST")
        ref_host2_10, ref_host2_sig, ref_host2_len = _normalizar_nsu_10_digitos_fb75(nsu_raw_xlsm)

        if status_alvo and norm_text(st_contabil) != norm_text(status_alvo):
            continue
        if exigir_confirmada and norm_text(st_trans) != "CONFIRMADA":
            continue

        motivos = []
        if sap_id <= 0:
            motivos.append("ID SAP inválido ou ausente")
        if not pedido and not (usar_batimento_ext and ref_host2_10):
            motivos.append("PEDIDOS vazio")
        if val_dec <= Decimal("0.00"):
            motivos.append("VALOR zerado ou inválido")
        if not conta_razao:
            motivos.append(f"Sem conta contábil para bandeira '{bandeira_raw or '-'}'")

        itens_fmt = []
        if not motivos and usar_batimento_ext:
            # 1) Busca pelas chaves principais (Cód. Autorização + Data da Venda + Adquirente + Bandeira)
            matches = []
            if pedido:
                matches = list(ext_by_auth.get(pedido) or ext_by_auth.get(pedido.lstrip("0")) or [])

            if matches:
                if dt_trans:
                    m_dt = [m for m in matches if not m["dt_venda"] or m["dt_venda"] == dt_trans]
                    if not m_dt:
                        motivos.append(f"Data da venda divergente (XLSM: {dt_trans})")
                    else:
                        matches = m_dt

                if not motivos and adq_norm:
                    m_op = [m for m in matches if not m["operadora"] or m["operadora"] == adq_norm]
                    if not m_op:
                        motivos.append(f"Adquirente divergente (XLSM: {adq_norm})")
                    else:
                        matches = m_op

                if not motivos and brand_key:
                    m_br = [
                        m for m in matches
                        if not m["bandeira"] or m["bandeira"] == "OUTRO" or m["bandeira"] == brand_key
                    ]
                    if not m_br:
                        motivos.append(f"Bandeira divergente (XLSM: {brand_key})")
                    else:
                        matches = m_br

                # 2) ÚLTIMO CASO (Desempate): se houver mais parcelas/linhas do que o esperado
                #    para a mesma Autorização + Data + Adquirente + Bandeira, desempata por NSU 10 dígitos
                if not motivos and len(matches) > parcelas_qtd and ref_host2_10:
                    m_nsu = [
                        m for m in matches
                        if _nsu_match_fb75(
                            ref_host2_10, ref_host2_sig, ref_host2_len,
                            m["cv10"], m["cv_sig"], m["cv_len"],
                        )
                    ]
                    if m_nsu:
                        matches = m_nsu
            else:
                # 3) ÚLTIMO CASO (Fallback): Cód. Autorização não localizado no Equals -> busca por NSU 10 dígitos
                #    (com leitura científica) + Data da Venda + Adquirente + Bandeira
                if ref_host2_10:
                    cands_nsu = list(
                        ext_by_cv10.get(ref_host2_10)
                        or ext_by_cv10.get(ref_host2_10.lstrip("0"))
                        or []
                    )
                    if not cands_nsu and ref_host2_sig:
                        cands_nsu = [
                            m for m in ext_all_items
                            if _nsu_match_fb75(
                                ref_host2_10, ref_host2_sig, ref_host2_len,
                                m["cv10"], m["cv_sig"], m["cv_len"],
                            )
                        ]
                    if cands_nsu and dt_trans:
                        cands_nsu = [m for m in cands_nsu if not m["dt_venda"] or m["dt_venda"] == dt_trans]
                    if cands_nsu and adq_norm:
                        cands_nsu = [m for m in cands_nsu if not m["operadora"] or m["operadora"] == adq_norm]
                    if cands_nsu and brand_key:
                        cands_nsu = [
                            m for m in cands_nsu
                            if not m["bandeira"] or m["bandeira"] == "OUTRO" or m["bandeira"] == brand_key
                        ]
                    if cands_nsu:
                        matches = cands_nsu

                if not matches:
                    motivos.append(
                        "Não localizado no Equals (Autorização/Data/Adquirente/Bandeira e fallback NSU 10 dígitos)"
                    )

            # 4) Validação de Parcelas (linhas somadas no Equals) e Valor Bruto (valores somados no Equals)
            #    + Ordenação pela Previsão de Pagamento do Equals para a grade inferior da FB75
            if not motivos and matches:
                matches_sorted = sorted(
                    matches,
                    key=lambda x: _date_sort_key_br(x["prev_pgto"] or dt_trans),
                )
                qtd_equals = len(matches_sorted)
                soma_ext = sum((m["val_bruto"] for m in matches_sorted), Decimal("0.00")).quantize(
                    Decimal("0.01"), rounding=ROUND_HALF_UP
                )

                if qtd_equals != parcelas_qtd:
                    motivos.append(
                        f"Divergência de parcelas (XLSM: {parcelas_qtd} vs Equals: {qtd_equals} linha(s))"
                    )
                elif abs(soma_ext - val_dec) > Decimal("0.05"):
                    motivos.append(
                        f"Soma bruta divergente (XLSM: {format_sap_brl(val_dec)} vs Equals: {format_sap_brl(soma_ext)})"
                    )
                else:
                    vals_list = [m["val_bruto"] for m in matches_sorted]
                    diff_cent = (val_dec - sum(vals_list, Decimal("0.00"))).quantize(
                        Decimal("0.01"), rounding=ROUND_HALF_UP
                    )
                    vals_list[-1] = (vals_list[-1] + diff_cent).quantize(
                        Decimal("0.01"), rounding=ROUND_HALF_UP
                    )
                    for p_idx, (m_it, p_val) in enumerate(zip(matches_sorted, vals_list), start=1):
                        prev_dt = format_date_br(m_it["prev_pgto"], dt_trans) or dt_trans
                        op_txt = m_it["operadora"] or adq_norm
                        itens_fmt.append({
                            "parcela_num": p_idx,
                            "conta": conta_razao,
                            "dc": "S",
                            "valor_fmt": format_sap_brl(p_val),
                            "prev_pgto": prev_dt,
                            "atribuicao": f"{brand_key or 'CARTAO'} {prev_dt}"[:18],
                            "texto_item": re.sub(r"[^A-Z0-9 ]", "", op_txt)[:50],
                        })

        if motivos:
            divergencias.append({
                "Linha": linha_num,
                "SAP": sap_raw,
                "PEDIDOS": pedido,
                "ADQUIRENTE": adq_norm,
                "BANDEIRA": bandeira_raw,
                "PARCELAS": parcelas_qtd,
                "VALOR": float(val_dec),
                "Motivo": "; ".join(motivos),
            })
            continue

        if not itens_fmt:
            prev_dt_xlsm = format_date_br(
                get_row_val(r, "PREVISÃO DE PAGAMENTO", "PREVISAO DE PAGAMENTO", contains_keywords=["PREVISAO"]),
                dt_trans,
            )
            itens_parc = _rateio_parcelas_decimal(val_dec, parcelas_qtd)
            for p_idx, p_val in enumerate(itens_parc, start=1):
                itens_fmt.append({
                    "parcela_num": p_idx,
                    "conta": conta_razao,
                    "dc": "S",
                    "valor_fmt": format_sap_brl(p_val),
                    "prev_pgto": prev_dt_xlsm,
                    "atribuicao": f"{brand_key or 'CARTAO'} {prev_dt_xlsm}"[:18],
                    "texto_item": re.sub(r"[^A-Z0-9 ]", "", adq_norm)[:50],
                })

        lotes_validos.append({
            "linha": linha_num,
            "cliente": str(sap_id),
            "data_doc": dt_trans,
            "data_lanc": dt_trans,
            "pedido": pedido or ref_host2_10[:16],
            "valor_dec": val_dec,
            "valor_fmt": format_sap_brl(val_dec),
            "bandeira": brand_key or "CARTAO",
            "texto_cab": f"CRÉDITO {brand_key or 'CARTAO'}"[:50],
            "parcelas": parcelas_qtd,
            "itens": itens_fmt,
        })
        total_linhas_grade += len(itens_fmt)
        valor_total_lote += val_dec

    is_pre_edit = "PRÉ-EDIT" in norm_text(modo_execucao)
    final_cmd = 'session.findById("wnd[0]/tbar[1]/btn[13]").press' if is_pre_edit else 'session.findById("wnd[0]").sendVKey 11'
    modo_label = "PRÉ-EDITAR" if is_pre_edit else "GRAVAR DEFINITIVO"
    emp_esc = _vbs_escape(empresa_sap)

    lines = [
        "' Gerado automaticamente — Conciliação Adquirentes x SAP (Transação FB75)",
        "' Empresa SAP: " + emp_esc + " | Modo: " + _vbs_escape(modo_label),
        "Option Explicit",
        "",
        "Dim SapGuiAuto, objGui, objApp, objConn, session, fso, logFile, logPath, ts",
        "Dim docCount, okCount, errCount",
        "",
        "On Error Resume Next",
        "Set SapGuiAuto = GetObject(\"SAPGUI\")",
        "If Err.Number <> 0 Or SapGuiAuto Is Nothing Then",
        "    MsgBox \"Não foi possível conectar ao SAP GUI. Verifique se o SAP Logon está aberto com Scripting habilitado.\", vbCritical, \"FB75 — S.I.N.\"",
        "    WScript.Quit 1",
        "End If",
        "Set objApp = SapGuiAuto.GetScriptingEngine",
        "If objApp Is Nothing Or objApp.Children.Count = 0 Then",
        "    MsgBox \"Nenhuma conexão ativa encontrada no SAP Logon.\", vbCritical, \"FB75 — S.I.N.\"",
        "    WScript.Quit 1",
        "End If",
        "Set objConn = objApp.Children(0)",
        "If objConn.Children.Count = 0 Then",
        "    MsgBox \"Nenhuma sessão SAP aberta na conexão ativa.\", vbCritical, \"FB75 — S.I.N.\"",
        "    WScript.Quit 1",
        "End If",
        "Set session = objConn.Children(0)",
        "On Error GoTo 0",
        "",
        "Set fso = CreateObject(\"Scripting.FileSystemObject\")",
        "ts = Year(Now) & Right(\"0\" & Month(Now), 2) & Right(\"0\" & Day(Now), 2) & \"_\" & Right(\"0\" & Hour(Now), 2) & Right(\"0\" & Minute(Now), 2) & Right(\"0\" & Second(Now), 2)",
        "logPath = fso.BuildPath(fso.GetParentFolderName(WScript.ScriptFullName), \"resultado_fb75_\" & ts & \".txt\")",
        "Set logFile = fso.CreateTextFile(logPath, True, True)",
        f'logFile.WriteLine "=== LOG EXECUÇÃO FB75 ({_vbs_escape(modo_label)}) - " & Now() & " ==="',
        "",
        "docCount = 0 : okCount = 0 : errCount = 0",
        "",
        "Function MatchFieldId(fullId, ctrlName, candidates)",
        "    Dim cand, upId, upName",
        "    MatchFieldId = False",
        "    upId = UCase(fullId)",
        "    upName = UCase(ctrlName)",
        "    For Each cand In candidates",
        "        If Len(cand) > 0 Then",
        "            If upName = cand Or Right(upId, Len(cand)) = cand Or Right(upId, Len(cand) + 1) = \"/\" & cand Then",
        "                MatchFieldId = True",
        "                Exit Function",
        "            End If",
        "        End If",
        "    Next",
        "End Function",
        "",
        "Function FindCtrlRecursive(root, candidates)",
        "    Dim i, child, found, cid, cname, ctype",
        "    Set FindCtrlRecursive = Nothing",
        "    If root Is Nothing Then Exit Function",
        "    On Error Resume Next",
        "    cid = root.Id",
        "    cname = root.Name",
        "    ctype = root.Type",
        "    If Err.Number = 0 Then",
        "        If ctype = \"GuiTextField\" Or ctype = \"GuiCTextField\" Or ctype = \"GuiCheckBox\" Or ctype = \"GuiComboBox\" Or ctype = \"GuiTableControl\" Or ctype = \"GuiShell\" Then",
        "            If MatchFieldId(cid, cname, candidates) Then",
        "                Set FindCtrlRecursive = root",
        "                Err.Clear",
        "                On Error GoTo 0",
        "                Exit Function",
        "            End If",
        "        End If",
        "    End If",
        "    Err.Clear",
        "    If root.Children.Count > 0 Then",
        "        For i = 0 To root.Children.Count - 1",
        "            Set child = root.Children(i)",
        "            Set found = FindCtrlRecursive(child, candidates)",
        "            If Not found Is Nothing Then",
        "                Set FindCtrlRecursive = found",
        "                Err.Clear",
        "                On Error GoTo 0",
        "                Exit Function",
        "            End If",
        "        Next",
        "    End If",
        "    Err.Clear",
        "    On Error GoTo 0",
        "End Function",
        "",
        "Function CollectAllInputs(root, ByRef arr, ByRef cnt)",
        "    Dim i, child, ctype",
        "    If root Is Nothing Then Exit Sub",
        "    On Error Resume Next",
        "    ctype = root.Type",
        "    If Err.Number = 0 Then",
        "        If ctype = \"GuiCTextField\" Or ctype = \"GuiTextField\" Or ctype = \"GuiComboBox\" Or ctype = \"GuiCheckBox\" Then",
        "            ReDim Preserve arr(cnt)",
        "            Set arr(cnt) = root",
        "            cnt = cnt + 1",
        "        End If",
        "    End If",
        "    Err.Clear",
        "    If root.Children.Count > 0 Then",
        "        For i = 0 To root.Children.Count - 1",
        "            Set child = root.Children(i)",
        "            CollectAllInputs child, arr, cnt",
        "        Next",
        "    End If",
        "    Err.Clear",
        "    On Error GoTo 0",
        "End Function",
        "",
        "Function GetFieldCtrl(candidates)",
        "    Dim arr(), cnt, i, ctrl, cid, cname, clbl, ctip, cand, upId, upName, upLbl, upTip",
        "    Set GetFieldCtrl = Nothing",
        "    cnt = 0",
        "    On Error Resume Next",
        "    CollectAllInputs session.findById(\"wnd[0]\"), arr, cnt",
        "    If cnt = 0 Then",
        "        Err.Clear",
        "        On Error GoTo 0",
        "        Exit Function",
        "    End If",
        "    For Each cand In candidates",
        "        If Len(cand) > 0 Then",
        "            For i = 0 To cnt - 1",
        "                Set ctrl = arr(i)",
        "                cid = \"\" : cname = \"\" : clbl = \"\" : ctip = \"\"",
        "                cid = UCase(ctrl.Id)",
        "                cname = UCase(ctrl.Name)",
        "                upId = cid : upName = cname",
        "                If upName = cand Or Right(upId, Len(cand)) = cand Or Right(upId, Len(cand) + 1) = \"/\" & cand Or InStr(upId, \"-\" & cand) > 0 Or InStr(upName, cand) > 0 Then",
        "                    Set GetFieldCtrl = ctrl",
        "                    Err.Clear",
        "                    On Error GoTo 0",
        "                    Exit Function",
        "                End If",
        "            Next",
        "        End If",
        "    Next",
        "    For Each cand In candidates",
        "        If Len(cand) > 0 Then",
        "            For i = 0 To cnt - 1",
        "                Set ctrl = arr(i)",
        "                clbl = UCase(ctrl.LeftLabel)",
        "                ctip = UCase(ctrl.Tooltip)",
        "                upLbl = clbl : upTip = ctip",
        "                If InStr(upLbl, cand) > 0 Or InStr(upTip, cand) > 0 Then",
        "                    Set GetFieldCtrl = ctrl",
        "                    Err.Clear",
        "                    On Error GoTo 0",
        "                    Exit Function",
        "                End If",
        "            Next",
        "        End If",
        "    Next",
        "    Err.Clear",
        "    On Error GoTo 0",
        "End Function",
        "",
        "Sub DumpScreenFields(logF, prefixTag)",
        "    Dim arr(), cnt, i, ctrl, infoStr",
        "    cnt = 0",
        "    On Error Resume Next",
        "    CollectAllInputs session.findById(\"wnd[0]\"), arr, cnt",
        "    logF.WriteLine prefixTag & \" | Qtd controles na tela: \" & cnt",
        "    For i = 0 To cnt - 1",
        "        Set ctrl = arr(i)",
        "        infoStr = \"  [\" & i & \"] Type=\" & ctrl.Type & \" | Name=\" & ctrl.Name & \" | Id=\" & ctrl.Id & \" | Lbl=\" & ctrl.LeftLabel & \" | Val=\" & ctrl.Text",
        "        logF.WriteLine infoStr",
        "    Next",
        "    Err.Clear",
        "    On Error GoTo 0",
        "End Sub",
        "",
        "Function SetFieldMulti(candidates, valor)",
        "    Dim ctrl",
        "    SetFieldMulti = False",
        "    Set ctrl = GetFieldCtrl(candidates)",
        "    If Not ctrl Is Nothing Then",
        "        On Error Resume Next",
        "        If ctrl.Type = \"GuiComboBox\" Then",
        "            ctrl.key = valor",
        "            If Err.Number <> 0 Then",
        "                Err.Clear",
        "                ctrl.value = valor",
        "            End If",
        "        Else",
        "            ctrl.SetFocus",
        "            ctrl.text = valor",
        "        End If",
        "        If Err.Number = 0 Then SetFieldMulti = True",
        "        Err.Clear",
        "        On Error GoTo 0",
        "    End If",
        "End Function",
        "",
        "Sub SetCheckMulti(candidates, flagVal)",
        "    Dim ctrl",
        "    Set ctrl = GetFieldCtrl(candidates)",
        "    If Not ctrl Is Nothing Then",
        "        On Error Resume Next",
        "        ctrl.selected = flagVal",
        "        Err.Clear",
        "        On Error GoTo 0",
        "    End If",
        "End Sub",
        "",
        "Sub FecharPopups()",
        "    Dim i, w, hasBukrs",
        "    For i = 5 To 1 Step -1",
        "        On Error Resume Next",
        "        Set w = session.findById(\"wnd[\" & i & \"]\")",
        "        If Err.Number = 0 And Not w Is Nothing Then",
        "            Set hasBukrs = FindCtrlRecursive(w, Array(\"CTXTBKPF-BUKRS\", \"CTXTINVFO-BUKRS\", \"BUKRS\"))",
        "            If hasBukrs Is Nothing Then",
        "                w.sendVKey 0",
        "            End If",
        "        End If",
        "        Err.Clear",
        "        On Error GoTo 0",
        "    Next",
        "End Sub",
        "",
        "Sub PrepararFB75()",
        "    Dim w1, bukrsCtrl",
        "    session.findById(\"wnd[0]/tbar[0]/okcd\").text = \"/nFB75\"",
        "    session.findById(\"wnd[0]\").sendVKey 0",
        "    On Error Resume Next",
        "    Set w1 = session.findById(\"wnd[1]\")",
        "    If Err.Number = 0 And Not w1 Is Nothing Then",
        "        Set bukrsCtrl = FindCtrlRecursive(w1, Array(\"CTXTBKPF-BUKRS\", \"CTXTINVFO-BUKRS\", \"BUKRS\"))",
        "        If Not bukrsCtrl Is Nothing Then",
        f'            bukrsCtrl.text = "{emp_esc}"',
        "            w1.sendVKey 0",
        "        End If",
        "    End If",
        "    Err.Clear",
        "    On Error GoTo 0",
        "    FecharPopups",
        "    On Error Resume Next",
        "    session.findById(\"wnd[0]/usr/tabsTAB_MAIN/tabpBASIC\").select",
        "    Err.Clear",
        "    On Error GoTo 0",
        "End Sub",
        "",
        "Function GetTabelaItens()",
        "    Dim tbl",
        "    Set GetTabelaItens = Nothing",
        "    On Error Resume Next",
        "    Set tbl = session.findById(\"wnd[0]/usr/tabsTAB_MAIN/tabpITEM/ssubITEM_SUB:SAPLFSKB:0100/tblSAPLFSKBTABLE\")",
        "    If Err.Number <> 0 Or tbl Is Nothing Then",
        "        Err.Clear",
        "        Set tbl = FindCtrlRecursive(session.findById(\"wnd[0]\"), Array(\"TBLSAPLFSKBTABLE\"))",
        "    End If",
        "    Set GetTabelaItens = tbl",
        "    Err.Clear",
        "    On Error GoTo 0",
        "End Function",
        "",
        "Sub PreencherCelulaGrade(techField, rowIdx, valor)",
        "    Dim tbl, c, colName, visCount, visRow",
        "    If InStr(UCase(techField), \"VALUT\") > 0 Or InStr(UCase(techField), \"TXJCD\") > 0 Then Exit Sub",
        "    On Error Resume Next",
        "    Set tbl = GetTabelaItens()",
        "    If Err.Number = 0 And Not tbl Is Nothing Then",
        "        visCount = tbl.VisibleRowCount",
        "        If visCount <= 0 Then visCount = 1",
        "        If rowIdx >= visCount Then",
        "            tbl.verticalScrollbar.position = rowIdx - visCount + 1",
        "            Set tbl = GetTabelaItens()",
        "            visRow = visCount - 1",
        "        Else",
        "            If tbl.verticalScrollbar.position <> 0 Then",
        "                tbl.verticalScrollbar.position = 0",
        "                Set tbl = GetTabelaItens()",
        "            End If",
        "            visRow = rowIdx",
        "        End If",
        "        For c = 0 To tbl.Columns.Count - 1",
        "            colName = UCase(tbl.Columns(c).Name)",
        "            If InStr(colName, UCase(techField)) > 0 And InStr(colName, \"VALUT\") = 0 And InStr(colName, \"TXJCD\") = 0 Then",
        "                If InStr(colName, \"SHKZG\") > 0 Then",
        "                    tbl.GetCell(visRow, c).key = valor",
        "                    If Err.Number <> 0 Then",
        "                        Err.Clear",
        "                        tbl.GetCell(visRow, c).text = valor",
        "                    End If",
        "                Else",
        "                    tbl.GetCell(visRow, c).text = valor",
        "                End If",
        "                Err.Clear",
        "                On Error GoTo 0",
        "                Exit Sub",
        "            End If",
        "        Next",
        "    End If",
        "    Err.Clear",
        "    On Error GoTo 0",
        "End Sub",
        "",
        "Function SemaforoVerde()",
        "    Dim ico, sb, sbTxt, sbType, ampelVal",
        "    SemaforoVerde = False",
        "    On Error Resume Next",
        "    Set sb = session.findById(\"wnd[0]/sbar\")",
        "    sbTxt = UCase(sb.Text)",
        "    sbType = UCase(sb.MessageType)",
        "    If sbType = \"E\" Or sbType = \"A\" Then",
        "        Err.Clear",
        "        On Error GoTo 0",
        "        Exit Function",
        "    End If",
        "    Set ico = session.findById(\"wnd[0]/usr/cntlD0100_CONTAINER/shellcont/shell/shellcont[0]/shell\")",
        "    If Err.Number = 0 And Not ico Is Nothing Then",
        "        ampelVal = UCase(ico.GetCellValue(0, \"AMPEL\"))",
        "        If InStr(ampelVal, \"S_TL_G\") > 0 Or InStr(ampelVal, \"GREEN\") > 0 Then",
        "            SemaforoVerde = True",
        "            Err.Clear",
        "            On Error GoTo 0",
        "            Exit Function",
        "        ElseIf InStr(ampelVal, \"S_TL_R\") > 0 Or InStr(ampelVal, \"RED\") > 0 Then",
        "            Err.Clear",
        "            On Error GoTo 0",
        "            Exit Function",
        "        End If",
        "    End If",
        "    If InStr(sbTxt, \"ERRO\") = 0 And InStr(sbTxt, \"BLOQUE\") = 0 And InStr(sbTxt, \"FECHAD\") = 0 And InStr(sbTxt, \"OBRIGAT\") = 0 And InStr(sbTxt, \"SALDO\") = 0 Then",
        "        SemaforoVerde = True",
        "    End If",
        "    Err.Clear",
        "    On Error GoTo 0",
        "End Function",
        "",
    ]

    for lote in lotes_validos:
        cli_esc = _vbs_escape(lote["cliente"])
        ped_esc = _vbs_escape(lote["pedido"])
        val_esc = _vbs_escape(lote["valor_fmt"])
        cab_esc = _vbs_escape(lote["texto_cab"])

        lines.append("' ------------------------------------------------------------------------")
        lines.append(f"' Linha {lote['linha']} | Cliente SAP {cli_esc} | Pedido {ped_esc} | Valor {val_esc}")
        lines.append("docCount = docCount + 1")
        lines.append("PrepararFB75")
        lines.append("On Error Resume Next")
        lines.append(f'If Not SetFieldMulti(Array("ACCNT", "KUNNR", "LIFNR", "KONTO", "ACCOUNT", "CLIENTE", "FORNECEDOR", "CONTA"), "{cli_esc}") Then')
        lines.append(f'    logFile.WriteLine "ERRO CAMPO CLIENTE | Linha {lote["linha"]} | Cliente {cli_esc} | Campo Cliente não localizado"')
        lines.append(f'    DumpScreenFields logFile, "MAPA_CAMPOS_LINHA_{lote["linha"]}"')
        lines.append("End If")
        lines.append(f'SetFieldMulti Array("CTXTINVFO-BLDAT", "INVFO-BLDAT", "BKPF-BLDAT", "BLDAT"), "{_vbs_escape(lote["data_doc"])}"')
        lines.append(f'SetFieldMulti Array("CTXTINVFO-BUDAT", "INVFO-BUDAT", "BKPF-BUDAT", "BUDAT"), "{_vbs_escape(lote["data_lanc"])}"')
        lines.append(f'SetFieldMulti Array("TXTINVFO-XBLNR", "INVFO-XBLNR", "BKPF-XBLNR", "XBLNR"), "{ped_esc}"')
        lines.append(f'SetFieldMulti Array("TXTINVFO-WRBTR", "INVFO-WRBTR", "BSEG-WRBTR", "WRBTR"), "{val_esc}"')
        lines.append('SetFieldMulti Array("CTXTINVFO-WAERS", "INVFO-WAERS", "BKPF-WAERS", "WAERS"), "BRL"')
        lines.append(f'SetFieldMulti Array("TXTINVFO-SGTXT", "INVFO-SGTXT", "BSEG-SGTXT", "SGTXT"), "{cab_esc}"')
        lines.append('SetCheckMulti Array("CHKINVFO-XMWST", "INVFO-XMWST", "XMWST"), False')
        lines.append('session.findById("wnd[0]").sendVKey 0')
        lines.append("FecharPopups")
        lines.append(f'SetFieldMulti Array("TXTINVFO-XBLNR", "INVFO-XBLNR", "BKPF-XBLNR", "XBLNR"), "{ped_esc}"')
        lines.append(f'SetFieldMulti Array("TXTINVFO-WRBTR", "INVFO-WRBTR", "BSEG-WRBTR", "WRBTR"), "{val_esc}"')
        lines.append(f'SetFieldMulti Array("TXTINVFO-SGTXT", "INVFO-SGTXT", "BSEG-SGTXT", "SGTXT"), "{cab_esc}"')
        lines.append('SetCheckMulti Array("CHKINVFO-XMWST", "INVFO-XMWST", "XMWST"), False')

        for it in lote["itens"]:
            r_i = it["parcela_num"] - 1
            lines.append(f'PreencherCelulaGrade "ACGL_ITEM-HKONT", {r_i}, "{_vbs_escape(it["conta"])}"')
            lines.append(f'PreencherCelulaGrade "ACGL_ITEM-SHKZG", {r_i}, "{_vbs_escape(it["dc"])}"')
            lines.append(f'PreencherCelulaGrade "ACGL_ITEM-WRBTR", {r_i}, "{_vbs_escape(it["valor_fmt"])}"')
            lines.append(f'PreencherCelulaGrade "ACGL_ITEM-ZUONR", {r_i}, "{_vbs_escape(it["atribuicao"])}"')
            lines.append(f'PreencherCelulaGrade "ACGL_ITEM-SGTXT", {r_i}, "{_vbs_escape(it["texto_item"])}"')

        lines.append('session.findById("wnd[0]").sendVKey 0')
        lines.append("FecharPopups")
        lines.append("If SemaforoVerde() Then")
        lines.append('    session.findById("wnd[0]/usr/tabsTAB_MAIN/tabpPAYM").select')
        lines.append('    SetFieldMulti Array("CTXTINVFO-ZLSCH", "INVFO-ZLSCH", "ZLSCH"), "8"')
        lines.append('    session.findById("wnd[0]/usr/tabsTAB_MAIN/tabpDETAIL").select')
        lines.append('    SetFieldMulti Array("TXTINVFO-ZUONR", "INVFO-ZUONR", "ZUONR"), "CONCILIAÇÃO CAR"')
        lines.append(f"    {final_cmd}")
        lines.append("    FecharPopups")
        lines.append(f'    logFile.WriteLine "OK | Linha {lote["linha"]} | Cliente {cli_esc} | Pedido {ped_esc} | Msg: " & session.findById("wnd[0]/sbar").Text')
        lines.append("    okCount = okCount + 1")
        lines.append("Else")
        lines.append(f'    logFile.WriteLine "BLOQUEADO (SEMÁFORO) | Linha {lote["linha"]} | Cliente {cli_esc} | Pedido {ped_esc} | Msg: " & session.findById("wnd[0]/sbar").Text')
        lines.append("    errCount = errCount + 1")
        lines.append("End If")
        lines.append("Err.Clear")
        lines.append("On Error GoTo 0")

    lines.extend([
        "",
        'logFile.WriteLine "=== FIM DO LOTE: Total=" & docCount & " | OK=" & okCount & " | Bloqueados=" & errCount & " ==="',
        "logFile.Close",
        'MsgBox "Execução FB75 concluída!" & vbCrLf & "Processados: " & docCount & " | Sucesso: " & okCount & " | Bloqueados: " & errCount & vbCrLf & "Log: " & logPath, vbInformation, "FB75 — S.I.N."',
    ])

    return {
        "vbs_text": "\r\n".join(lines),
        "lotes_validos": lotes_validos,
        "divergencias": divergencias,
        "total_linhas_grade": total_linhas_grade,
        "valor_total_lote": valor_total_lote,
        "modo_label": modo_label,
    }


def _df_to_xlsx_bytes(df: pd.DataFrame, sheet_name: str = "Divergencias") -> bytes:
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name=sheet_name)
    return buf.getvalue()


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
                    cp_auth, cp_nsu, cp_entries = index_controlpay(f_cp.getvalue()) if f_cp else ({}, {}, [])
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

                            ref_host_raw = get_row_val(
                                r,
                                "REF.HOST",
                                "REF. HOST",
                                "REF HOST",
                                contains_keywords=["REF", "HOST"],
                            )
                            ref_host_digits = clean_digits(ref_host_raw)
                            ref_h1 = ref_host_digits or clean_auth(ref_host_raw)
                            ref_h2_raw = get_row_val(r, "REF.HOST2", "REF. HOST2", "REF HOST2")
                            ref_h2 = clean_digits(ref_h2_raw) or clean_auth(ref_h2_raw)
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

                            acq_raw_pg = get_row_val(r, "ADQUIRENTE")
                            acq_req = "GetNet" if acq_raw_pg == "" else norm_adquirente(acq_raw_pg)

                            paygo_rows.append({
                                "raw": r,
                                "st_class": st_class,
                                "acq_req": acq_req,
                                "auth_cands": [pedido_pg, ref_h1, ref_h2],
                                "nsu_cands": [nsu_col, ref_h2, ref_h1],
                                "ref_host_raw": ref_host_raw,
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

                            auth_acq = clean_auth(get_row_val(r, "Acquirer_Authorization_Code"))
                            auth_gen = clean_auth(get_row_val(r, "Authorization_Code"))
                            auth_pt = clean_auth(
                                get_row_val(r, "Autorização", "Código de Autorização", contains_keywords=["AUTORIZ"])
                            )
                            auth_cands_pm = []
                            for a_cand in (auth_acq, auth_gen, auth_pt):
                                if a_cand and a_cand not in ("0", "00", "000000") and a_cand not in auth_cands_pm:
                                    auth_cands_pm.append(a_cand)
                            auth_code = auth_cands_pm[0] if auth_cands_pm else (auth_acq or auth_gen or auth_pt)

                            nsu_val = clean_digits(get_row_val(r, "NSU"))
                            doc_val = clean_digits(get_row_val(r, "Customer_Document"))
                            nom_val = get_row_val(r, "Customer_Name")
                            em_val = get_row_val(r, "Customer_Email")
                            dt_venda_br = format_date_br(get_row_val(r, "Created_Date"), data_lanc)

                            paid_cents = abs(parse_brl_float(get_row_val(r, "Paid_Amount_In_Cents")))
                            amt_cents = abs(parse_brl_float(get_row_val(r, "Amount_In_Cents")))
                            if paid_cents > 0:
                                valor = paid_cents / 100.0
                            elif amt_cents > 0:
                                valor = amt_cents / 100.0
                            else:
                                valor = abs(
                                    parse_brl_float(
                                        get_row_val(r, "Amount", "Valor", "Valor Bruto", contains_keywords=["VALOR"])
                                    )
                                )

                            acq_raw = get_row_val(r, "Acquirer")
                            acq_norm_csv = norm_adquirente(acq_raw) if acq_raw else ("Pagarme" if fname_is_filial else "")
                            is_pagarme_filiais = fname_is_filial or (norm_text(acq_norm_csv) == "PAGARME")

                            cp_hit = None
                            for a_cand in auth_cands_pm:
                                cp_hit = cp_auth.get(a_cand) or cp_auth.get(a_cand.lstrip("0"))
                                if cp_hit:
                                    break
                            if not cp_hit and nsu_val:
                                cp_hit = cp_nsu.get(nsu_val) or cp_nsu.get(nsu_val.lstrip("0"))

                            if cp_hit:
                                doc_val = doc_val or cp_hit["doc"]
                                nom_val = nom_val or cp_hit["nome"]

                            card_csv = extract_pagarme_card(r)
                            if not card_csv and cp_hit:
                                card_csv = cp_hit.get("card", "")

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
                                    "auth_cands": auth_cands_pm,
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

                    # PASS 1 (Estrito): PayGo e Pagar.Me Matriz buscam par exato por Auth/NSU ou Data+Valor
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
                            auth_candidates=item_pm["auth_cands"],
                            nsu_candidates=[item_pm["nsu_val"]],
                            dt_br=item_pm["dt_venda_br"],
                            val=item_pm["valor"],
                            st_class=item_pm["st_class"],
                            strict_only=True,
                        )

                    # PASS 2A (Prioridade Código de Autorização Pagar.Me Matriz -> GetNet/Stone,
                    # inclusive venda de R$ 1,00 na GetNet mesmo com NSU diferente)
                    for item_pm in pagarme_matriz_rows:
                        if item_pm["hit"] is None:
                            item_pm["hit"] = reconciler.match(
                                acq_required=item_pm["acq_req"],
                                source_platform="Pagar.Me",
                                auth_candidates=item_pm["auth_cands"],
                                nsu_candidates=[item_pm["nsu_val"]],
                                dt_br=item_pm["dt_venda_br"],
                                val=item_pm["valor"],
                                st_class=item_pm["st_class"],
                                auth_only_mode=True,
                            )

                    # PASS 2B (Fallback Auth/NSU isolado para PayGo)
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
                    # - Cruzamento REF.HOST (PayGo: 4,38...+13 / 6,12...+17) com
                    #   NSU/TID (ControlPay) -> traz Nome Cliente, CPF/CNPJ e ID SAP
                    # - Terminal GetNet 16292261 -> considerar como cliente 800921
                    # ==========================================================
                    for item_pg in paygo_rows:
                        r = item_pg["raw"]
                        acq_hit = item_pg["hit"]
                        if not acq_hit:
                            divergencias_batimento.append({
                                "Origem": "PayGo",
                                "Adquirente_PayGo": item_pg["acq_req"] or "Vazia",
                                "Data_Venda": item_pg["dt_venda_br"],
                                "Cod_Autorizacao": item_pg["pedido_pg"] or item_pg["ref_h1"],
                                "NSU": item_pg["ref_h1"] or item_pg["ref_h2"],
                                "Cartao": item_pg["cartao_pg"],
                                "Bandeira": norm_brand(item_pg["bandeira_pg"]),
                                "Valor": round(item_pg["valor"], 2),
                                "Status": item_pg["st_class"],
                                "Motivo": "Ausente no extrato Stone / GetNet (não lançado no XLSM)",
                            })
                            continue

                        acq_final = acq_hit["acq"]
                        auth_search = item_pg["pedido_pg"] or item_pg["ref_h1"] or item_pg["ref_h2"]
                        auth_final = acq_hit["auth"] or auth_search
                        cartao_final = acq_hit["card"] or item_pg["cartao_pg"]
                        ref1_final = acq_hit["cv"] or item_pg["ref_h1"]
                        ref2_final = acq_hit["cv"] or item_pg["ref_h2"] or ref1_final
                        bandeira_final = acq_hit["bandeira"] or item_pg["bandeira_pg"]
                        parcelas_final = acq_hit["parcelas"] or get_row_val(r, "PARCELAS")
                        dt_final = acq_hit["dt_br"] or item_pg["dt_venda_br"]
                        doc_val = acq_hit["doc"]
                        nom_val = item_pg["nom_val"]
                        st_final = (
                            "Cancelada"
                            if (item_pg["st_class"] == "Cancelada" or acq_hit["status"] == "Cancelada")
                            else "Confirmada"
                        )

                        # 1) Cruzamento direto REF.HOST (PayGo) == NSU/TID (ControlPay)
                        cp_hit = match_controlpay_by_paygo_refhost(
                            ref_host_raw=item_pg["ref_host_raw"],
                            cp_nsu=cp_nsu,
                            cp_entries=cp_entries,
                            val=item_pg["valor"],
                            dt_br=dt_final,
                        )

                        # 2) Fallback pelas chaves originais de Autorização / NSU
                        if not cp_hit:
                            cp_hit = (
                                cp_auth.get(auth_final)
                                or cp_auth.get(auth_final.lstrip("0"))
                                or cp_auth.get(auth_search)
                                or cp_auth.get(item_pg["pedido_pg"])
                                or cp_nsu.get(clean_digits(ref2_final))
                            )

                        # 3) Regra exclusiva EC 1426773 (GetNet x PayGo)
                        is_ec_1426773 = (acq_final == "GetNet" and acq_hit.get("ec") == EC_GETNET_PAYGO)
                        if is_ec_1426773 and (not cp_hit or norm_text(nom_val) in ("", "SINIMPLANTE")):
                            cp_ec_hit = match_controlpay_ec1426773(
                                cp_entries=cp_entries,
                                val=item_pg["valor"],
                                brand=bandeira_final,
                                parcelas=parcelas_final,
                                dt_br=dt_final,
                            )
                            if cp_ec_hit:
                                cp_hit = cp_ec_hit

                        if cp_hit:
                            if cp_hit["doc"]:
                                doc_val = cp_hit["doc"]
                            if cp_hit["nome"]:
                                if norm_text(nom_val) in ("", "SINIMPLANTE", "SIN IMPLANTE", "SIN", "S I N"):
                                    nom_val = cp_hit["nome"]
                                else:
                                    # Se o nome do PayGo não localizar o cliente na Base SAP, usa o nome do ControlPay
                                    (sap_chk, _, _, _, _), _ = resolve_sap_id(sap_idx, doc_val, nom_val)
                                    if sap_chk == 800921:
                                        nom_val = cp_hit["nome"]

                        is_teste_term = bool(acq_hit.get("is_terminal_teste_16292261"))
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
                            force_sap_800921=is_teste_term,
                            override_nome=(safe_str(nom_val) or "TESTE GETNET - TERMINAL 16292261") if is_teste_term else "",
                            override_cidade="-" if is_teste_term else "",
                            override_estado="-" if is_teste_term else "",
                            desc_prefix="TESTE TERMINAL 16292261" if is_teste_term else "",
                        )
                        add_if_unique(reg, alerta, unique_token=f"ACQ_{acq_hit['idx']}")

                    # ==========================================================
                    # ETAPA C: CONSOLIDAÇÃO PAGAR.ME MATRIZ (PLATAFORMA = 'Pagar.Me')
                    # - Terminal GetNet 16292261 -> considerar como cliente 800921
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

                        is_teste_term = bool(acq_hit.get("is_terminal_teste_16292261"))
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
                            force_sap_800921=is_teste_term,
                            override_nome=(safe_str(item_pm["nom_val"]) or "TESTE GETNET - TERMINAL 16292261") if is_teste_term else "",
                            override_cidade="-" if is_teste_term else "",
                            override_estado="-" if is_teste_term else "",
                            desc_prefix="TESTE TERMINAL 16292261" if is_teste_term else "",
                        )
                        add_if_unique(reg, alerta, unique_token=f"ACQ_{acq_hit['idx']}")

                    # ==========================================================
                    # ETAPA D: GETNET — EC 4374425 (FILIAIS BAURU) E TERMINAL 16292261 (TESTE)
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

                    for teste_item in reconciler.get_unmatched_getnet_teste_16292261():
                        auth_t = teste_item["auth"]
                        cv_t = teste_item["cv"]
                        plat_t = (
                            "PayGo"
                            if teste_item.get("ec") == EC_GETNET_PAYGO
                            else ("Pagar.Me" if teste_item.get("ec") == EC_GETNET_GATEWAY_9529899 else "Filiais")
                        )
                        reg, alerta = build_registro(
                            plataforma=plat_t,
                            data_venda=teste_item["dt_br"] or data_lanc,
                            auth_code=auth_t,
                            adquirente="GetNet",
                            valor=teste_item["val"],
                            nsu=cv_t,
                            bandeira=teste_item["bandeira"],
                            cartao=teste_item["card"],
                            parcelas=teste_item["parcelas"],
                            metodo_pgto=teste_item["modalidade"],
                            sap_idx=sap_idx,
                            data_lanc=data_lanc,
                            ref_host2_override=cv_t,
                            status_transacao=teste_item["status"],
                            force_sap_800921=True,
                            override_nome="TESTE GETNET - TERMINAL 16292261",
                            override_cidade="-",
                            override_estado="-",
                            desc_prefix="TESTE TERMINAL 16292261",
                        )
                        add_if_unique(reg, alerta, unique_token=f"ACQ_{teste_item['idx']}")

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
                            "(além das vendas da GetNet EC 4374425 - Filiais Bauru e Terminal 16292261 - Teste):"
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
# ==============================================================================
# PÁGINA 3: LANÇAMENTO FB75 (SAP ECC — VBScript)
# ==============================================================================
def pagina_lancamento_fb75():
    render_sin_header(
        titulo="Lançamento SAP ECC — Transação FB75",
        subtitulo="Baixa de Status 'Creditar' (Dados_Adquirentes × Equals), Previsão de Pagamento na Grade e Robô VBScript (.vbs)",
    )

    with st.sidebar:
        st.markdown("### Parâmetros FB75")
        empresa_sap = st.text_input("Empresa SAP", value="1000", key="fb75_emp")
        status_alvo = st.text_input("Filtro de Status", value="Creditar", key="fb75_status")
        exigir_confirmada = st.checkbox("Exigir Status Transação Confirmada", value=True, key="fb75_conf")
        modo_execucao = st.selectbox(
            "Modo de Execução no SAP",
            options=["Gravar Definitivo (Ctrl+S)", "Pré-editar"],
            index=0,
            key="fb75_modo",
        )
        with st.expander("Contas do Razão (FBL3N)", expanded=False):
            c_amex = st.text_input("AMEX", value=DEPARA_CONTAS_PADRAO["AMEX"], key="fb75_c_amex")
            c_visa = st.text_input("VISA", value=DEPARA_CONTAS_PADRAO["VISA"], key="fb75_c_visa")
            c_master = st.text_input("MASTER", value=DEPARA_CONTAS_PADRAO["MASTER"], key="fb75_c_master")
            c_elo = st.text_input("ELO", value=DEPARA_CONTAS_PADRAO["ELO"], key="fb75_c_elo")

    depara_custom = {
        "AMEX": clean_digits(c_amex),
        "VISA": clean_digits(c_visa),
        "MASTER": clean_digits(c_master),
        "ELO": clean_digits(c_elo),
    }

    col_up1, col_up2 = st.columns(2)
    with col_up1:
        st.markdown('<div class="sin-col-heading">1. Planilha Dados_Adquirentes (Obrigatória)</div>', unsafe_allow_html=True)
        f_fb75 = st.file_uploader(
            "Planilha Consolidada (.xlsm ou .xlsx) — filtra Status 'Creditar'",
            type=["xlsm", "xlsx"],
            key="fb75_uploader",
        )
    with col_up2:
        st.markdown('<div class="sin-col-heading">2. Arquivo Equals / Extrato Analítico (Opcional)</div>', unsafe_allow_html=True)
        f_fb75_ext = st.file_uploader(
            "Arquivo Equals (.csv ou .xlsx) — valida Autorização, Valor, Parcelas, Data, Bandeira, Adquirente e Previsão",
            type=["csv", "xlsx"],
            key="fb75_ext_uploader",
        )

    if f_fb75:
        df_dados = fast_read_excel_xml(
            f_fb75.getvalue(),
            sheet_name="Dados_Adquirentes",
            sheet_idx=1,
            header_row=4,
            auto_header_keywords=["PLATAFORMA", "PEDIDOS", "ADQUIRENTE", "VALOR"],
        )
        if df_dados is None or df_dados.empty:
            df_dados = fast_read_excel_xml(f_fb75.getvalue(), sheet_idx=1, header_row=1)

        if df_dados is None or df_dados.empty:
            st.error("Não foi possível ler os dados da aba Dados_Adquirentes.")
            return

        df_ext_op = pd.DataFrame()
        if f_fb75_ext:
            if f_fb75_ext.name.lower().endswith(".csv"):
                df_ext_op = read_csv_smart(f_fb75_ext.getvalue())
            else:
                df_ext_op = fast_read_excel_xml(
                    f_fb75_ext.getvalue(),
                    sheet_idx=1,
                    header_row=1,
                    auto_header_keywords=["AUTORIZACAO", "COMPROVANTE DE VENDAS", "VALOR BRUTO", "PREVISAO"],
                )

        res = build_fb75_lote_e_vbs(
            df_dados=df_dados,
            df_extrato_ext=df_ext_op,
            empresa_sap=empresa_sap or "1000",
            status_alvo=status_alvo or "Creditar",
            exigir_confirmada=exigir_confirmada,
            modo_execucao=modo_execucao,
            depara_contas=depara_custom,
        )

        k1, k2, k3, k4 = st.columns(4)
        k1.metric("Lançamentos Prontos", f"{len(res['lotes_validos'])}")
        k2.metric("Valor Total Lote", f"R$ {float(res['valor_total_lote']):,.2f}")
        k3.metric("Parcelas / Linhas", f"{res['total_linhas_grade']}")
        k4.metric("Modo de Execução", res["modo_label"])

        tab_ok, tab_div = st.tabs([
            f"✅ Conciliados Prontos ({len(res['lotes_validos'])})",
            f"⚠️ Divergências ({len(res['divergencias'])})",
        ])

        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M")

        with tab_ok:
            if res["lotes_validos"]:
                preview_rows = [
                    {
                        "Linha": item["linha"],
                        "Cliente SAP": item["cliente"],
                        "Data Venda": item["data_doc"],
                        "Pedido": item["pedido"],
                        "Bandeira": item["bandeira"],
                        "Parcelas": item["parcelas"],
                        "Valor Total (SAP)": item["valor_fmt"],
                        "Conta Razão": item["itens"][0]["conta"] if item["itens"] else "",
                        "Previsão Pgto (Parc. 1)": item["itens"][0].get("prev_pgto", item["data_doc"]) if item["itens"] else "",
                        "Atribuição (Parcela 1)": item["itens"][0]["atribuicao"] if item["itens"] else "",
                        "Texto Item": item["itens"][0]["texto_item"] if item["itens"] else "",
                    }
                    for item in res["lotes_validos"]
                ]
                st.dataframe(pd.DataFrame(preview_rows), use_container_width=True)

                st.download_button(
                    label="⬇️ Baixar Robô SAP Pronto (.vbs)",
                    data=res["vbs_text"].encode("cp1252", errors="replace"),
                    file_name=f"executar_fb75_{stamp}.vbs",
                    mime="text/plain",
                    type="primary",
                )
            else:
                st.info("Nenhum lançamento elegível encontrado com os filtros atuais.")

        with tab_div:
            if res["divergencias"]:
                df_div = pd.DataFrame(res["divergencias"])
                st.warning(f"{len(df_div)} registro(s) isolado(s) por divergência cadastral ou de batimento:")
                st.dataframe(df_div, use_container_width=True)
                st.download_button(
                    label="⬇️ Baixar Planilha de Divergências (.xlsx)",
                    data=_df_to_xlsx_bytes(df_div, sheet_name="Divergencias_FB75"),
                    file_name=f"divergencias_conciliacao_{stamp}.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                )
            else:
                st.success("Nenhuma divergência encontrada neste lote.")


# 1) BARREIRA DE AUTENTICAÇÃO SEPARADA (EXIBE APENAS O LOGIN ANTES DO ACESSO)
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
    st.markdown(
        "<style>section[data-testid='stSidebar'] { display: none !important; }</style>",
        unsafe_allow_html=True,
    )
    st.stop()


# ==============================================================================
# 2) ROTEAMENTO DO PORTAL (EXECUTADO SOMENTE APÓS LOGIN CONFIRMADO)
# ==============================================================================
pag_principal = st.Page(pagina_montar_dados_adquirentes, title="Montar Dados Adquirentes", default=True)
pag_fb75 = st.Page(pagina_lancamento_fb75, title="Lançamento FB75")

paginas_pasta = []
if os.path.isdir("pages"):
    for fname in sorted(os.listdir("pages")):
        if fname.endswith(".py") and not fname.startswith("__"):
            titulo_pag = re.sub(r"^\d+[_\s-]+", "", fname[:-3]).replace("_", " ")
            paginas_pasta.append(st.Page(os.path.join("pages", fname), title=titulo_pag))

# Página 1: Montar Dados Adquirentes | Página 2: pages/* | Página 3: Lançamento FB75
paginas = [pag_principal, *paginas_pasta, pag_fb75]

nav = st.navigation(paginas)

# Renderiza a logo Auxiliar 1 branca na Posição 1 (topo esquerdo da barra lateral)
logo_branco_path = get_repo_logo_path("branco")
if logo_branco_path and hasattr(st, "logo"):
    st.logo(logo_branco_path)
else:
    render_sidebar_logo()

# Renderiza os controles laterais do Colaborador nas páginas internas do app.py
if nav in (pag_principal, pag_fb75):
    renderizar_controle_usuario_sidebar()

nav.run()
