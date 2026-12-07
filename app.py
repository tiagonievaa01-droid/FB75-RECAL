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
section[data-testid="stSidebar"] [data-testid="stRadio"] label p,
section[data-testid="stSidebar"] [data-testid="stRadio"] label span,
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
# MOTOR DE CONCILIAÇÃO E GERAÇÃO DE VBSCRIPT PARA TRANSAÇÃO SAP FB75
# ==============================================================================
def fb75_remover_acentos(texto: str) -> str:
    nfkd = unicodedata.normalize("NFKD", str(texto))
    return "".join(c for c in nfkd if not unicodedata.combining(c))


def fb75_normalizar_chave_coluna(valor) -> str:
    txt = fb75_remover_acentos(str(valor)).strip().upper()
    return re.sub(r"\s+", " ", txt)


def fb75_normalizar_id_cliente(valor) -> str:
    if pd.isna(valor):
        return ""
    txt = str(valor).strip()
    if txt.endswith(".0"):
        txt = txt[:-2]
    return re.sub(r"\D", "", txt)


def fb75_normalizar_texto(valor) -> str:
    if pd.isna(valor):
        return ""
    txt = str(valor).strip()
    return txt[:-2] if txt.endswith(".0") else txt


def fb75_normalizar_codigo_chave(valor) -> str:
    """Normaliza códigos como Pedido e Número de Autorização."""
    txt = fb75_normalizar_texto(valor).upper()
    txt = re.sub(r"\s+", "", txt)
    return txt


def fb75_chave_sem_zeros(valor) -> str:
    txt = fb75_normalizar_codigo_chave(valor)
    sem_zeros = txt.lstrip("0")
    return sem_zeros if sem_zeros else txt


def fb75_interpretar_comprovante_10(valor) -> dict:
    """
    Lê REF. HOST2 (XLSM) ou N° DO COMPROVANTE DE VENDAS (CSV), mesmo em notação
    científica (ex.: 4,35E+13), extraindo até os 10 primeiros caracteres da esquerda para a direita.
    """
    if pd.isna(valor):
        return {"raw": "", "prefixo_10": "", "sig_digits": "", "total_len": 0, "is_sci_trunc": False}

    if isinstance(valor, (int, float)):
        if isinstance(valor, float) and valor.is_integer():
            txt = f"{int(valor)}"
        else:
            txt = str(valor).strip()
    else:
        txt = str(valor).strip()

    if not txt:
        return {"raw": "", "prefixo_10": "", "sig_digits": "", "total_len": 0, "is_sci_trunc": False}

    txt_sci = txt.replace(" ", "").replace(",", ".")
    match_sci = re.match(r"^([+-]?\d+(?:\.\d+)?)[eE]([+-]?\d+)$", txt_sci)
    if match_sci:
        try:
            mantissa_str = match_sci.group(1).lstrip("+")
            exp_val = int(match_sci.group(2))
            dec_val = Decimal(txt_sci)
            inteiro_str = format(dec_val.quantize(Decimal("1")), "f")
            digitos_reais = re.sub(r"\D", "", inteiro_str)
            sig_digits = re.sub(r"\D", "", mantissa_str)
            total_len = len(digitos_reais)
            prefixo_10 = digitos_reais[:10]
            is_sci_trunc = (exp_val >= 0) and (len(sig_digits) < min(10, total_len))
            return {
                "raw": txt,
                "prefixo_10": prefixo_10,
                "sig_digits": sig_digits[:10],
                "total_len": total_len,
                "is_sci_trunc": is_sci_trunc,
            }
        except Exception:
            pass

    if re.match(r"^\d+\.0+$", txt):
        txt = txt.split(".")[0]

    limpo = re.sub(r"\s+", "", txt).upper()
    return {
        "raw": txt,
        "prefixo_10": limpo[:10],
        "sig_digits": limpo[:10],
        "total_len": len(limpo),
        "is_sci_trunc": False,
    }


def fb75_comprovantes_batem(info_xlsm: dict, info_csv: dict) -> bool:
    """Compara os 10 primeiros caracteres da esquerda para a direita entre REF. HOST2 e Comprovante CSV."""
    p_xlsm = info_xlsm["prefixo_10"]
    p_csv = info_csv["prefixo_10"]
    if not p_xlsm or not p_csv:
        return False

    if p_xlsm == p_csv:
        return True

    if info_csv["is_sci_trunc"] and info_csv["sig_digits"]:
        if info_xlsm["total_len"] == info_csv["total_len"] and p_xlsm.startswith(info_csv["sig_digits"]):
            return True

    if info_xlsm["is_sci_trunc"] and info_xlsm["sig_digits"]:
        if info_xlsm["total_len"] == info_csv["total_len"] and p_csv.startswith(info_xlsm["sig_digits"]):
            return True

    return False


def fb75_normalizar_adquirente(valor) -> str:
    """Normaliza operadora/adquirente em maiúsculo sem pontos ou traços (ex.: GETNET, PAGARME, STONE)."""
    txt = fb75_remover_acentos(fb75_normalizar_texto(valor)).upper()
    txt = re.sub(r"[^A-Z0-9]", "", txt)
    if "GETNET" in txt:
        return "GETNET"
    if "STONE" in txt:
        return "STONE"
    if "PAGARME" in txt:
        return "PAGARME"
    if "REDE" in txt:
        return "REDE"
    if "CIELO" in txt:
        return "CIELO"
    return txt[:50]


def fb75_normalizar_bandeira(valor) -> str:
    """Normaliza BANDEIRA (XLSM) e PRODUTO (CSV) para o padrão contábil."""
    b = fb75_remover_acentos(fb75_normalizar_texto(valor)).upper()
    if "AMEX" in b or "AMERICAN" in b:
        return "AMEX"
    if "VISA" in b:
        return "VISA"
    if "MASTER" in b:
        return "MASTER"
    if "ELO" in b:
        return "ELO"
    if "HIPER" in b:
        return "HIPERCARD"
    return b


def fb75_extrair_total_parcelas_csv(serie_parcelas: pd.Series) -> int | None:
    """Interpreta coluna PARCELA do CSV (ex.: '1/3, 2/3, 3/3', '1, 2, 3' ou '3')."""
    valores = [fb75_normalizar_texto(v) for v in serie_parcelas if fb75_normalizar_texto(v)]
    if not valores:
        return None
    totais_barra = []
    numeros_simples = []
    for v in valores:
        if "/" in v:
            partes = v.split("/")
            dig = re.sub(r"\D", "", partes[-1])
            if dig:
                totais_barra.append(int(dig))
        else:
            dig = re.sub(r"\D", "", v)
            if dig:
                numeros_simples.append(int(dig))
    if totais_barra:
        return max(totais_barra)
    if numeros_simples:
        return max(numeros_simples)
    return None


def fb75_limpar_valor_brl(valor) -> float:
    if pd.isna(valor):
        return 0.0
    if isinstance(valor, (int, float)):
        return round(float(valor), 2)
    texto = str(valor).replace("R$", "").strip()
    if not texto:
        return 0.0
    if "," in texto and "." in texto:
        if texto.rfind(",") > texto.rfind("."):
            texto = texto.replace(".", "").replace(",", ".")
        else:
            texto = texto.replace(",", "")
    elif "," in texto:
        texto = texto.replace(",", ".")
    try:
        return round(float(texto), 2)
    except ValueError:
        return 0.0


def fb75_formatar_valor_brl(valor: float) -> str:
    """Formata no padrão brasileiro com milhar e 2 casas decimais: ex. 1.000,00."""
    return f"{valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def fb75_converter_data_segura(valor):
    if pd.isna(valor):
        return pd.NaT
    if isinstance(valor, (datetime.datetime, pd.Timestamp)):
        return pd.Timestamp(valor)
    txt = str(valor).strip()
    if not txt:
        return pd.NaT
    if re.match(r"^\d{4}-\d{2}-\d{2}", txt):
        return pd.to_datetime(txt, errors="coerce")
    return pd.to_datetime(txt, dayfirst=True, errors="coerce")


def fb75_resumir_parcelas_brl(parcelas_lista: list[float]) -> str:
    qtd = len(parcelas_lista)
    if qtd == 1:
        return f"1x de {fb75_formatar_valor_brl(parcelas_lista[0])}"
    if len(set(parcelas_lista)) == 1:
        return f"{qtd}x de {fb75_formatar_valor_brl(parcelas_lista[0])}"
    valores_fmt = " | ".join(fb75_formatar_valor_brl(v) for v in parcelas_lista)
    return f"{qtd}x ({valores_fmt})"


def fb75_carregar_aba_com_cabecalho(arquivo, nome_aba: str) -> pd.DataFrame:
    """Detecta automaticamente em qual linha está o cabeçalho real da tabela no Excel."""
    df_bruto = pd.read_excel(arquivo, sheet_name=nome_aba, header=None)
    linha_cabecalho = 0
    for i in range(min(30, len(df_bruto))):
        valores_linha = {fb75_normalizar_chave_coluna(v) for v in df_bruto.iloc[i].tolist() if pd.notna(v)}
        if {"STATUS", "PEDIDOS", "VALOR"}.issubset(valores_linha):
            linha_cabecalho = i
            break

    colunas = []
    vistas = set()
    for idx, c in enumerate(df_bruto.iloc[linha_cabecalho]):
        nome = fb75_normalizar_chave_coluna(c) if pd.notna(c) else f"COL_{idx}"
        if nome in vistas:
            nome = f"{nome}_{idx}"
        vistas.add(nome)
        colunas.append(nome)

    df_dados = df_bruto.iloc[linha_cabecalho + 1 :].copy()
    df_dados.columns = colunas
    df_dados = df_dados.dropna(how="all")
    return df_dados


def fb75_carregar_csv_inteligente(arquivo_csv) -> pd.DataFrame:
    """Lê CSV (ou XLSX de operadora) detectando automaticamente codificação e separador (; ou ,)."""
    nome_arq = getattr(arquivo_csv, "name", "").lower()
    if nome_arq.endswith((".xlsx", ".xls", ".xlsm")):
        df_ext = pd.read_excel(arquivo_csv, dtype=str)
        colunas = []
        vistas = set()
        for idx, c in enumerate(df_ext.columns):
            nome = fb75_normalizar_chave_coluna(c) if str(c).strip() else f"COL_{idx}"
            if nome in vistas:
                nome = f"{nome}_{idx}"
            vistas.add(nome)
            colunas.append(nome)
        df_ext.columns = colunas
        return df_ext.dropna(how="all")

    raw_bytes = arquivo_csv.getvalue()
    texto_decodificado = None
    for enc in ("utf-8-sig", "utf-8", "cp1252", "latin1"):
        try:
            texto_decodificado = raw_bytes.decode(enc)
            break
        except UnicodeDecodeError:
            continue

    if texto_decodificado is None:
        texto_decodificado = raw_bytes.decode("latin1", errors="replace")

    primeiras_linhas = [ln for ln in texto_decodificado.splitlines()[:10] if ln.strip()]
    amostra = "\n".join(primeiras_linhas)
    sep = ";" if amostra.count(";") >= amostra.count(",") else ","

    df_csv = pd.read_csv(io.StringIO(texto_decodificado), sep=sep, dtype=str)
    colunas = []
    vistas = set()
    for idx, c in enumerate(df_csv.columns):
        nome = fb75_normalizar_chave_coluna(c) if str(c).strip() else f"COL_{idx}"
        if nome in vistas:
            nome = f"{nome}_{idx}"
        vistas.add(nome)
        colunas.append(nome)

    df_csv.columns = colunas
    df_csv = df_csv.dropna(how="all")
    return df_csv


def fb75_localizar_coluna_padrao(colunas_disponiveis: list[str], candidatos: list[str]) -> int:
    for cand in candidatos:
        cand_norm = fb75_normalizar_chave_coluna(cand)
        if cand_norm in colunas_disponiveis:
            return colunas_disponiveis.index(cand_norm)
    for cand in candidatos:
        cand_norm = fb75_normalizar_chave_coluna(cand)
        for i, col in enumerate(colunas_disponiveis):
            if cand_norm in col:
                return i
    return 0


def fb75_encontrar_coluna_xlsm(colunas_xlsm: list[str], candidatos: list[str]) -> str | None:
    for cand in candidatos:
        cand_norm = fb75_normalizar_chave_coluna(cand)
        if cand_norm in colunas_xlsm:
            return cand_norm
    for cand in candidatos:
        cand_norm = fb75_normalizar_chave_coluna(cand)
        for col in colunas_xlsm:
            if cand_norm in col:
                return col
    return None


def fb75_gerar_excel_divergencias(df_div: pd.DataFrame) -> bytes:
    """Gera planilha Excel formatada com os lançamentos que não bateram para investigação."""
    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        df_div.to_excel(writer, index=False, sheet_name="Divergencias_Conciliacao")
        ws = writer.sheets["Divergencias_Conciliacao"]
        for col_cells in ws.columns:
            max_len = max(len(str(cell.value or "")) for cell in col_cells)
            ws.column_dimensions[col_cells[0].column_letter].width = min(max_len + 4, 52)
    return buffer.getvalue()


def fb75_esc_vbs(texto: str) -> str:
    return str(texto).replace('"', '""')


def fb75_gerar_script_vbs(itens_prontos: list[dict], pre_editar: bool, usuario_painel: str) -> bytes:
    modo_str = "True" if pre_editar else "False"
    linhas = [
        "Option Explicit",
        "",
        "Dim SapGuiAuto, application, connection, session",
        "Dim fso, logFile, scriptDir, totalOk, totalErro, listaDocsMsg",
        "Dim dtAgora, stampArq, nomeRelatorio, usuarioSapAtivo, ambienteSap",
        f"Dim preEditar : preEditar = {modo_str}",
        f'Dim usuarioPainel : usuarioPainel = "{fb75_esc_vbs(usuario_painel.upper())}"',
        'totalOk = 0 : totalErro = 0 : listaDocsMsg = ""',
        "",
        "On Error Resume Next",
        'Set SapGuiAuto = GetObject("SAPGUI")',
        "If Err.Number <> 0 Or SapGuiAuto Is Nothing Then",
        '    MsgBox "SAP Logon nao encontrado. Abra o SAP e faca login antes de rodar.", vbCritical, "Erro SAP"',
        "    WScript.Quit",
        "End If",
        "Set application = SapGuiAuto.GetScriptingEngine",
        "Set connection = application.Children(0)",
        "Set session = connection.Children(0)",
        'usuarioSapAtivo = "" : ambienteSap = ""',
        "usuarioSapAtivo = UCase(Trim(session.Info.User))",
        'ambienteSap = session.Info.SystemName & "-" & session.Info.Client',
        'If usuarioSapAtivo = "" Then usuarioSapAtivo = usuarioPainel',
        "Err.Clear",
        "On Error GoTo 0",
        "",
        'Set fso = CreateObject("Scripting.FileSystemObject")',
        "scriptDir = fso.GetParentFolderName(WScript.ScriptFullName)",
        "dtAgora = Now()",
        'stampArq = Year(dtAgora) & Right("0" & Month(dtAgora), 2) & Right("0" & Day(dtAgora), 2) & "_" & Right("0" & Hour(dtAgora), 2) & Right("0" & Minute(dtAgora), 2) & Right("0" & Second(dtAgora), 2)',
        'nomeRelatorio = "resultado_fb75_" & stampArq & ".txt"',
        'Set logFile = fso.CreateTextFile(scriptDir & "\\" & nomeRelatorio, True, False)',
        'logFile.WriteLine "Usuario_SAP;Ambiente_SAP;Linha_Excel;Cliente;Referencia_Pedido;Valor_Total;Parcelas;Numero_Documento_SAP;Status;Detalhe_SAP"',
        "",
        "Function ExtrairNumDocumento(textoMsg)",
        "    Dim regex, matches",
        '    ExtrairNumDocumento = ""',
        "    On Error Resume Next",
        '    Set regex = CreateObject("VBScript.RegExp")',
        '    regex.Pattern = "\\b\\d{7,12}\\b"',
        "    regex.Global = False",
        "    Set matches = regex.Execute(textoMsg)",
        "    If matches.Count > 0 Then",
        "        ExtrairNumDocumento = matches(0).Value",
        "    End If",
        "    On Error GoTo 0",
        "End Function",
        "",
        "Sub ConfirmarAvisos()",
        "    Dim k, mType",
        "    On Error Resume Next",
        "    For k = 1 To 3",
        '        If session.ActiveWindow.Name = "wnd[1]" Then',
        '            session.findById("wnd[1]").sendVKey 0',
        "        End If",
        '        mType = UCase(session.findById("wnd[0]/sbar").MessageType)',
        '        If mType = "W" Or mType = "I" Then',
        '            session.findById("wnd[0]").sendVKey 0',
        "        Else",
        "            Exit For",
        "        End If",
        "    Next",
        "    Err.Clear",
        "    On Error GoTo 0",
        "End Sub",
        "",
        "Function FindControlByName(container, partName)",
        "    Dim i, cnt, cName, found",
        "    Set FindControlByName = Nothing",
        "    If container Is Nothing Then Exit Function",
        "    On Error Resume Next",
        "    Err.Clear",
        "    cName = container.Name",
        "    If Err.Number = 0 Then",
        "        If InStr(1, cName, partName, vbTextCompare) > 0 Then",
        "            Set FindControlByName = container",
        "            On Error GoTo 0",
        "            Exit Function",
        "        End If",
        "    End If",
        "    Err.Clear",
        "    cnt = -1",
        "    cnt = container.Children.Count",
        "    If Err.Number = 0 And cnt > 0 Then",
        "        For i = 0 To cnt - 1",
        "            Set found = FindControlByName(container.Children.ElementAt(i), partName)",
        "            If Not found Is Nothing Then",
        "                Set FindControlByName = found",
        "                On Error GoTo 0",
        "                Exit Function",
        "            End If",
        "        Next",
        "    End If",
        "    Err.Clear",
        "    On Error GoTo 0",
        "End Function",
        "",
        "Function SelectTabByText(container, titlePart)",
        "    Dim i, cnt, cType, cText",
        "    SelectTabByText = False",
        "    If container Is Nothing Then Exit Function",
        "    On Error Resume Next",
        "    Err.Clear",
        "    cType = container.Type",
        "    cText = container.Text",
        '    If Err.Number = 0 And cType = "GuiTab" Then',
        "        If InStr(1, cText, titlePart, vbTextCompare) > 0 Then",
        "            container.select",
        "            SelectTabByText = (Err.Number = 0)",
        "            Err.Clear",
        "            On Error GoTo 0",
        "            Exit Function",
        "        End If",
        "    End If",
        "    Err.Clear",
        "    cnt = -1",
        "    cnt = container.Children.Count",
        "    If Err.Number = 0 And cnt > 0 Then",
        "        For i = 0 To cnt - 1",
        "            If SelectTabByText(container.Children.ElementAt(i), titlePart) Then",
        "                SelectTabByText = True",
        "                On Error GoTo 0",
        "                Exit Function",
        "            End If",
        "        Next",
        "    End If",
        "    Err.Clear",
        "    On Error GoTo 0",
        "End Function",
        "",
        "Function OpenTab(tabCode, titlePart)",
        "    Dim usrObj, tabCtrl",
        '    Set usrObj = session.findById("wnd[0]/usr")',
        "    Set tabCtrl = FindControlByName(usrObj, tabCode)",
        "    If Not tabCtrl Is Nothing Then",
        "        On Error Resume Next",
        "        Err.Clear",
        "        tabCtrl.select",
        "        If Err.Number = 0 Then",
        "            OpenTab = True",
        "            On Error GoTo 0",
        "            Exit Function",
        "        End If",
        "        Err.Clear",
        "        On Error GoTo 0",
        "    End If",
        "    OpenTab = SelectTabByText(usrObj, titlePart)",
        "End Function",
        "",
        "Function FindEditableField(container, partName)",
        "    Dim i, cnt, cName, cId, isChangeable, found",
        "    Set FindEditableField = Nothing",
        "    If container Is Nothing Then Exit Function",
        "    On Error Resume Next",
        "    Err.Clear",
        "    cName = container.Name",
        "    cId = container.Id",
        "    isChangeable = False",
        "    isChangeable = container.Changeable",
        "    If Err.Number = 0 And isChangeable Then",
        "        If InStr(1, cName, partName, vbTextCompare) > 0 Or InStr(1, cId, partName, vbTextCompare) > 0 Then",
        "            Set FindEditableField = container",
        "            On Error GoTo 0",
        "            Exit Function",
        "        End If",
        "    End If",
        "    Err.Clear",
        "    cnt = -1",
        "    cnt = container.Children.Count",
        "    If Err.Number = 0 And cnt > 0 Then",
        "        For i = 0 To cnt - 1",
        "            Set found = FindEditableField(container.Children.ElementAt(i), partName)",
        "            If Not found Is Nothing Then",
        "                Set FindEditableField = found",
        "                On Error GoTo 0",
        "                Exit Function",
        "            End If",
        "        Next",
        "    End If",
        "    Err.Clear",
        "    On Error GoTo 0",
        "End Function",
        "",
        "Function SetFieldText(container, partName, valText)",
        "    Dim ctrl",
        "    Set ctrl = FindEditableField(container, partName)",
        "    If Not ctrl Is Nothing Then",
        "        On Error Resume Next",
        "        Err.Clear",
        "        ctrl.text = valText",
        "        SetFieldText = (Err.Number = 0)",
        "        Err.Clear",
        "        On Error GoTo 0",
        "    Else",
        "        SetFieldText = False",
        "    End If",
        "End Function",
        "",
        "Function DumpVisibleCols(tbl, rowIdx)",
        "    Dim c, cellObj, colObj, cTitle, cName, res",
        '    res = ""',
        "    On Error Resume Next",
        "    For c = 0 To tbl.Columns.Count - 1",
        "        Err.Clear",
        '        cTitle = "" : cName = ""',
        "        Set colObj = tbl.Columns.ElementAt(c)",
        "        If Err.Number = 0 And Not colObj Is Nothing Then cTitle = Trim(colObj.Title)",
        "        Err.Clear",
        "        Set cellObj = tbl.GetCell(rowIdx, c)",
        "        If Err.Number = 0 And Not cellObj Is Nothing Then",
        "            cName = cellObj.Name",
        '            res = res & "[" & c & ":" & cTitle & "=" & cName & "]"',
        "        End If",
        "    Next",
        "    On Error GoTo 0",
        "    DumpVisibleCols = res",
        "End Function",
        "",
        "Function SetCellDirect(tbl, techName, rowIdx, valText)",
        "    Dim cellObj, c, colObj, cTitle, cName, cId, canEdit",
        "    On Error Resume Next",
        "    ' 1. Busca em todas as colunas visiveis pelo ID tecnico exato (prefixo txt ou ctxt)",
        "    For c = 0 To tbl.Columns.Count - 1",
        "        Err.Clear",
        '        Set cellObj = session.findById(tbl.Id & "/txt" & techName & "[" & c & "," & rowIdx & "]")',
        "        If Err.Number = 0 And Not cellObj Is Nothing Then",
        "            cellObj.text = valText",
        "            If Err.Number = 0 Then",
        "                SetCellDirect = True",
        "                On Error GoTo 0",
        "                Exit Function",
        "            End If",
        "        End If",
        "        Err.Clear",
        '        Set cellObj = session.findById(tbl.Id & "/ctxt" & techName & "[" & c & "," & rowIdx & "]")',
        "        If Err.Number = 0 And Not cellObj Is Nothing Then",
        "            cellObj.text = valText",
        "            If Err.Number = 0 Then",
        "                SetCellDirect = True",
        "                On Error GoTo 0",
        "                Exit Function",
        "            End If",
        "        End If",
        "    Next",
        "    ' 2. Busca via GetCell(rowIdx, c) inspecionando Name/Id do controle editavel",
        "    For c = 0 To tbl.Columns.Count - 1",
        "        Err.Clear",
        "        Set cellObj = tbl.GetCell(rowIdx, c)",
        "        If Err.Number = 0 And Not cellObj Is Nothing Then",
        '            canEdit = False : cName = "" : cId = ""',
        "            canEdit = cellObj.Changeable",
        "            cName = cellObj.Name",
        "            cId = cellObj.Id",
        "            If canEdit And (InStr(1, cName, techName, vbTextCompare) > 0 Or InStr(1, cId, techName, vbTextCompare) > 0) Then",
        "                cellObj.text = valText",
        "                If Err.Number = 0 Then",
        "                    SetCellDirect = True",
        "                    On Error GoTo 0",
        "                    Exit Function",
        "                End If",
        "            End If",
        "        End If",
        "    Next",
        "    SetCellDirect = False",
        "    On Error GoTo 0",
        "End Function",
        "",
        "Function SetTextoItemCell(tbl, rowIdx, valText)",
        "    Dim c, cellObj, colObj, cTitle, cName, cId, canEdit, colDtEfetiva, nextCell, nName, nCanEdit",
        "    ' NUNCA preenche Dt. efetiva (VALUT) nem Domicilio fiscal (TXJCD) - apenas Texto (SGTXT) ao lado de Dt. efetiva",
        '    If SetCellDirect(tbl, "ACGL_ITEM-SGTXT", rowIdx, valText) Then',
        "        SetTextoItemCell = True",
        "        Exit Function",
        "    End If",
        "    On Error Resume Next",
        "    ' Busca pelo titulo exato da coluna 'Texto' (ignorando 'Texto breve') ou pelo sufixo SGTXT",
        "    For c = 0 To tbl.Columns.Count - 1",
        "        Err.Clear",
        "        Set cellObj = tbl.GetCell(rowIdx, c)",
        "        If Err.Number = 0 And Not cellObj Is Nothing Then",
        '            canEdit = False : cName = "" : cId = "" : cTitle = ""',
        "            canEdit = cellObj.Changeable",
        "            cName = cellObj.Name",
        "            cId = cellObj.Id",
        "            Set colObj = tbl.Columns.ElementAt(c)",
        "            If Not colObj Is Nothing Then cTitle = Trim(colObj.Title)",
        '            If canEdit And InStr(1, cName, "TXJCD", vbTextCompare) = 0 And InStr(1, cName, "VALUT", vbTextCompare) = 0 Then',
        '                If InStr(1, cName, "SGTXT", vbTextCompare) > 0 Or InStr(1, cId, "SGTXT", vbTextCompare) > 0 Or LCase(cTitle) = "texto" Then',
        "                    cellObj.text = valText",
        "                    If Err.Number = 0 Then",
        "                        SetTextoItemCell = True",
        "                        On Error GoTo 0",
        "                        Exit Function",
        "                    End If",
        "                End If",
        "            End If",
        "        End If",
        "    Next",
        "    ' Busca pela posicao imediatamente a direita de Dt. efetiva (VALUT), pulando Dt. efetiva sem preencher",
        "    colDtEfetiva = -1",
        "    For c = 0 To tbl.Columns.Count - 1",
        "        Err.Clear",
        "        Set cellObj = tbl.GetCell(rowIdx, c)",
        "        If Err.Number = 0 And Not cellObj Is Nothing Then",
        '            cName = cellObj.Name : cTitle = ""',
        "            Set colObj = tbl.Columns.ElementAt(c)",
        "            If Not colObj Is Nothing Then cTitle = Trim(colObj.Title)",
        '            If InStr(1, cName, "VALUT", vbTextCompare) > 0 Or InStr(1, LCase(cTitle), "efetiva") > 0 Then',
        "                colDtEfetiva = c",
        "                Exit For",
        "            End If",
        "        End If",
        "    Next",
        "    If colDtEfetiva >= 0 And (colDtEfetiva + 1) < tbl.Columns.Count Then",
        "        Err.Clear",
        "        Set nextCell = tbl.GetCell(rowIdx, colDtEfetiva + 1)",
        "        If Err.Number = 0 And Not nextCell Is Nothing Then",
        '            nCanEdit = False : nName = ""',
        "            nCanEdit = nextCell.Changeable",
        "            nName = nextCell.Name",
        '            If nCanEdit And InStr(1, nName, "TXJCD", vbTextCompare) = 0 And InStr(1, nName, "VALUT", vbTextCompare) = 0 Then',
        "                nextCell.text = valText",
        "                If Err.Number = 0 Then",
        "                    SetTextoItemCell = True",
        "                    On Error GoTo 0",
        "                    Exit Function",
        "                End If",
        "            End If",
        "        End If",
        "    End If",
        "    SetTextoItemCell = False",
        "    On Error GoTo 0",
        "End Function",
        "",
        "Sub SetComboDebito(tbl, rowIdx)",
        "    Dim fullId, cmbObj, c",
        "    On Error Resume Next",
        "    For c = 0 To tbl.Columns.Count - 1",
        "        Err.Clear",
        '        fullId = tbl.Id & "/cmbACGL_ITEM-SHKZG[" & c & "," & rowIdx & "]"',
        "        Set cmbObj = session.findById(fullId)",
        "        If Err.Number = 0 And Not cmbObj Is Nothing Then",
        '            cmbObj.key = "S"',
        "            Err.Clear",
        "            On Error GoTo 0",
        "            Exit Sub",
        "        End If",
        "    Next",
        "    Err.Clear",
        "    On Error GoTo 0",
        "End Sub",
        "",
        "Sub ProcessarFB75(linhaEx, empresa, cliente, dd, mm, aaaa, refPed, valTotStr, txtCab, ctaRazao, parcelasLista, atribuicoesLista, textosItensLista)",
        "    On Error Resume Next",
        "    Err.Clear",
        '    session.findById("wnd[0]/tbar[0]/okcd").text = "/nFB75"',
        '    session.findById("wnd[0]").sendVKey 0',
        "",
        '    If session.ActiveWindow.Name = "wnd[1]" Then',
        "        Dim campoEmp",
        '        Set campoEmp = FindEditableField(session.findById("wnd[1]"), "BUKRS")',
        "        If campoEmp Is Nothing Then",
        '            session.findById("wnd[1]/usr/btnSPOP-OPTION1").press',
        "            If Err.Number <> 0 Then",
        "                Err.Clear",
        '                session.findById("wnd[1]").sendVKey 0',
        "            End If",
        "        End If",
        "    End If",
        "",
        '    If session.ActiveWindow.Name = "wnd[1]" Then',
        '        session.findById("wnd[1]/usr/ctxtBKPF-BUKRS").text = empresa',
        '        session.findById("wnd[1]").sendVKey 0',
        "    End If",
        "",
        "    Dim usr, ctrlBudat, dataTela, sep, dataSap",
        "    Dim okCli, okRef, okValCab, okTxt",
        '    Set usr = session.findById("wnd[0]/usr")',
        '    Set ctrlBudat = FindEditableField(usr, "INVFO-BUDAT")',
        '    dataTela = ""',
        "    If Not ctrlBudat Is Nothing Then dataTela = Trim(ctrlBudat.text)",
        '    If InStr(dataTela, "/") > 0 Then sep = "/" Else sep = "."',
        "    dataSap = dd & sep & mm & sep & aaaa",
        "",
        "    ' 1. Aba Dados Basicos (Cabecalho -> Texto = CREDITO <BANDEIRA>)",
        '    okCli = SetFieldText(usr, "INVFO-ACCNT", cliente)',
        '    Call SetFieldText(usr, "INVFO-BLDAT", dataSap)',
        '    okRef = SetFieldText(usr, "INVFO-XBLNR", refPed)',
        '    Call SetFieldText(usr, "INVFO-BUDAT", dataSap)',
        '    okValCab = SetFieldText(usr, "INVFO-WRBTR", valTotStr)',
        '    Call SetFieldText(usr, "INVFO-WAERS", "BRL")',
        '    okTxt = SetFieldText(usr, "INVFO-SGTXT", txtCab)',
        "",
        "    If (Not okCli) Or (Not okRef) Or (Not okValCab) Or (Not okTxt) Then",
        '        logFile.WriteLine usuarioSapAtivo & ";" & ambienteSap & ";" & linhaEx & ";" & cliente & ";" & refPed & ";" & valTotStr & ";0;;ERRO_CABECALHO;CliOk=" & okCli & " | RefOk=" & okRef & " | MontanteOk=" & okValCab & " | TextoOk=" & okTxt',
        "        totalErro = totalErro + 1",
        "        On Error GoTo 0",
        "        Exit Sub",
        "    End If",
        "",
        "    Dim chkIva",
        '    Set chkIva = FindEditableField(usr, "INVFO-XMWST")',
        "    If Not chkIva Is Nothing Then",
        "        If chkIva.Selected Then chkIva.Selected = False",
        "    End If",
        "",
        "    ' 2. Grade de Itens (SAPLFSKBTABLE): Atribuicao = Previsao Pagto | Pula Dt. efetiva | Texto = Operadora CSV",
        "    Dim tbl, visRows, idx, linVis, arrParc, arrAtrib, arrTxtItem, hPosOrig",
        "    Dim okCta, okVal, okAtrib, okTxtItem",
        '    Set tbl = FindControlByName(usr, "SAPLFSKBTABLE")',
        "    If tbl Is Nothing Then",
        '        logFile.WriteLine usuarioSapAtivo & ";" & ambienteSap & ";" & linhaEx & ";" & cliente & ";" & refPed & ";" & valTotStr & ";0;;ERRO_GRADE;Tabela SAPLFSKBTABLE nao localizada"',
        "        totalErro = totalErro + 1",
        "        On Error GoTo 0",
        "        Exit Sub",
        "    End If",
        "",
        "    visRows = tbl.VisibleRowCount",
        "    If visRows <= 0 Then visRows = 4",
        '    arrParc = Split(parcelasLista, "|")',
        '    arrAtrib = Split(atribuicoesLista, "|")',
        '    arrTxtItem = Split(textosItensLista, "|")',
        "",
        "    For idx = 0 To UBound(arrParc)",
        "        If idx > 0 And (idx Mod visRows = 0) Then",
        '            session.findById("wnd[0]").sendVKey 0',
        '            Set usr = session.findById("wnd[0]/usr")',
        '            Set tbl = FindControlByName(usr, "SAPLFSKBTABLE")',
        "            tbl.verticalScrollbar.Position = idx",
        '            Set tbl = FindControlByName(usr, "SAPLFSKBTABLE")',
        "        End If",
        "        linVis = idx - tbl.verticalScrollbar.Position",
        "",
        '        okCta = SetCellDirect(tbl, "ACGL_ITEM-HKONT", linVis, ctaRazao)',
        "        Call SetComboDebito(tbl, linVis)",
        '        okVal = SetCellDirect(tbl, "ACGL_ITEM-WRBTR", linVis, arrParc(idx))',
        '        okAtrib = SetCellDirect(tbl, "ACGL_ITEM-ZUONR", linVis, arrAtrib(idx))',
        "        ' Pula Dt. efetiva (VALUT) e preenche Texto (ACGL_ITEM-SGTXT) com a operadora do CSV",
        "        okTxtItem = SetTextoItemCell(tbl, linVis, arrTxtItem(idx))",
        "        If Not okTxtItem Then",
        "            Err.Clear",
        "            hPosOrig = tbl.horizontalScrollbar.Position",
        "            tbl.horizontalScrollbar.Position = hPosOrig + 3",
        '            Set usr = session.findById("wnd[0]/usr")',
        '            Set tbl = FindControlByName(usr, "SAPLFSKBTABLE")',
        "            okTxtItem = SetTextoItemCell(tbl, linVis, arrTxtItem(idx))",
        "            tbl.horizontalScrollbar.Position = hPosOrig",
        '            Set usr = session.findById("wnd[0]/usr")',
        '            Set tbl = FindControlByName(usr, "SAPLFSKBTABLE")',
        "        End If",
        "",
        "        If (Not okCta) Or (Not okVal) Or (Not okAtrib) Or (Not okTxtItem) Then",
        '            logFile.WriteLine usuarioSapAtivo & ";" & ambienteSap & ";" & linhaEx & ";" & cliente & ";" & refPed & ";" & valTotStr & ";" & (UBound(arrParc) + 1) & ";;ERRO_CELULA;Parcela=" & (idx + 1) & " | CtaOk=" & okCta & " | ValOk=" & okVal & " | AtribOk=" & okAtrib & " | TextoItemOk=" & okTxtItem & " | Cols=" & DumpVisibleCols(tbl, linVis)',
        "            totalErro = totalErro + 1",
        "            On Error GoTo 0",
        "            Exit Sub",
        "        End If",
        "    Next",
        "",
        "    ' 3. Valida no SAP (Enter) e confirma avisos amarelos (W/I)",
        '    session.findById("wnd[0]").sendVKey 0',
        "    Call ConfirmarAvisos()",
        "",
        "    ' 4. Verifica semaforo verde (S_TL_G)",
        '    Set usr = session.findById("wnd[0]/usr")',
        "    Dim ctrlAmpel, iconTxt, tipTxt, msgSap, msgType, verdeOk, numDoc",
        '    Set ctrlAmpel = FindControlByName(usr, "AMPEL")',
        '    iconTxt = "" : tipTxt = ""',
        "    If Not ctrlAmpel Is Nothing Then",
        "        iconTxt = UCase(ctrlAmpel.IconName)",
        "        tipTxt = LCase(ctrlAmpel.Tooltip)",
        "    End If",
        "",
        '    If InStr(iconTxt, "S_TL_G") = 0 And InStr(iconTxt, "GREEN") = 0 Then',
        '        session.findById("wnd[0]").sendVKey 0',
        "        Call ConfirmarAvisos()",
        '        Set usr = session.findById("wnd[0]/usr")',
        '        Set ctrlAmpel = FindControlByName(usr, "AMPEL")',
        "        If Not ctrlAmpel Is Nothing Then",
        "            iconTxt = UCase(ctrlAmpel.IconName)",
        "            tipTxt = LCase(ctrlAmpel.Tooltip)",
        "        End If",
        "    End If",
        "",
        '    msgSap = session.findById("wnd[0]/sbar").Text',
        '    msgType = UCase(session.findById("wnd[0]/sbar").MessageType)',
        '    verdeOk = (InStr(iconTxt, "S_TL_G") > 0 Or InStr(iconTxt, "GREEN") > 0 Or InStr(iconTxt, "08") > 0 Or InStr(tipTxt, "verde") > 0 Or InStr(tipTxt, "green") > 0)',
        "",
        '    If verdeOk And (msgType <> "E") Then',
        "        ' 5. Aba Pagamentos -> FrmPgto = 8 (habilita somente apos semaforo verde)",
        "        Dim okAbaPag, okFrmPgto",
        '        okAbaPag = OpenTab("tabpPAYM", "Pagament")',
        "        Call ConfirmarAvisos()",
        '        Set usr = session.findById("wnd[0]/usr")',
        '        okFrmPgto = SetFieldText(usr, "INVFO-ZLSCH", "8")',
        "",
        "        If (Not okAbaPag) Or (Not okFrmPgto) Then",
        '            msgSap = session.findById("wnd[0]/sbar").Text',
        '            logFile.WriteLine usuarioSapAtivo & ";" & ambienteSap & ";" & linhaEx & ";" & cliente & ";" & refPed & ";" & valTotStr & ";" & (UBound(arrParc) + 1) & ";;ERRO_ABA_PAGAMENTOS;AbaPagOk=" & okAbaPag & " | FrmPgtoOk=" & okFrmPgto & " | Msg=" & msgSap',
        "            totalErro = totalErro + 1",
        "            On Error GoTo 0",
        "            Exit Sub",
        "        End If",
        "",
        "        ' 6. Aba Detalhe -> Atribuicao = CONCILIACAO CAR",
        "        Dim okAbaDet, okAtribDet",
        '        okAbaDet = OpenTab("tabpDETAIL", "Detalh")',
        "        Call ConfirmarAvisos()",
        '        Set usr = session.findById("wnd[0]/usr")',
        '        okAtribDet = SetFieldText(usr, "INVFO-ZUONR", "CONCILIAÇÃO CAR")',
        "",
        "        If (Not okAbaDet) Or (Not okAtribDet) Then",
        '            msgSap = session.findById("wnd[0]/sbar").Text',
        '            logFile.WriteLine usuarioSapAtivo & ";" & ambienteSap & ";" & linhaEx & ";" & cliente & ";" & refPed & ";" & valTotStr & ";" & (UBound(arrParc) + 1) & ";;ERRO_ABA_DETALHE;AbaDetOk=" & okAbaDet & " | AtribDetOk=" & okAtribDet & " | Msg=" & msgSap',
        "            totalErro = totalErro + 1",
        "            On Error GoTo 0",
        "            Exit Sub",
        "        End If",
        "",
        "        ' 7. Salva com Ctrl+S (sendVKey 11) ou Pre-editar",
        "        If preEditar Then",
        '            session.findById("wnd[0]/tbar[1]/btn[13]").press',
        "        Else",
        '            session.findById("wnd[0]").sendVKey 11',
        "        End If",
        "",
        "        Call ConfirmarAvisos()",
        '        msgSap = session.findById("wnd[0]/sbar").Text',
        '        msgType = UCase(session.findById("wnd[0]/sbar").MessageType)',
        "        numDoc = ExtrairNumDocumento(msgSap)",
        "",
        '        If msgType <> "E" And (numDoc <> "" Or InStr(LCase(msgSap), "gravado") > 0 Or InStr(LCase(msgSap), "posted") > 0) Then',
        '            logFile.WriteLine usuarioSapAtivo & ";" & ambienteSap & ";" & linhaEx & ";" & cliente & ";" & refPed & ";" & valTotStr & ";" & (UBound(arrParc) + 1) & ";" & numDoc & ";SUCESSO;" & msgSap',
        "            totalOk = totalOk + 1",
        "            If totalOk <= 15 Then",
        '                listaDocsMsg = listaDocsMsg & vbCrLf & "Cliente " & cliente & " | Pedido " & refPed & " -> Doc: " & numDoc',
        "            End If",
        "        Else",
        '            logFile.WriteLine usuarioSapAtivo & ";" & ambienteSap & ";" & linhaEx & ";" & cliente & ";" & refPed & ";" & valTotStr & ";" & (UBound(arrParc) + 1) & ";;ERRO_AO_SALVAR;Icone=" & iconTxt & " | Msg=" & msgSap',
        "            totalErro = totalErro + 1",
        "        End If",
        "    Else",
        '        logFile.WriteLine usuarioSapAtivo & ";" & ambienteSap & ";" & linhaEx & ";" & cliente & ";" & refPed & ";" & valTotStr & ";" & (UBound(arrParc) + 1) & ";;BLOQUEADO_SEMAFORO;Icone=" & iconTxt & " | Msg=" & msgSap',
        "        totalErro = totalErro + 1",
        "    End If",
        "    On Error GoTo 0",
        "End Sub",
        "",
        "' === INICIO DO LOTE ===",
    ]

    for item in itens_prontos:
        dt = item["data_venda_dt"]
        parcelas_str = "|".join(fb75_formatar_valor_brl(v) for v in item["parcelas_lista"])
        atribuicoes_str = "|".join(fb75_esc_vbs(a) for a in item["atribuicoes_lista"])
        textos_itens_str = "|".join(fb75_esc_vbs(t) for t in item["textos_itens_lista"])
        chamada = (
            f'ProcessarFB75 "{item["Linha_Excel"]}", '
            f'"{fb75_esc_vbs(item["empresa"])}", '
            f'"{fb75_esc_vbs(item["cliente_sap"])}", '
            f'"{dt.strftime("%d")}", "{dt.strftime("%m")}", "{dt.strftime("%Y")}", '
            f'"{fb75_esc_vbs(item["referencia"][:16])}", '
            f'"{fb75_formatar_valor_brl(item["valor_total_num"])}", '
            f'"{fb75_esc_vbs(item["texto"][:50])}", '
            f'"{fb75_esc_vbs(item["conta_razao"])}", '
            f'"{parcelas_str}", '
            f'"{atribuicoes_str}", '
            f'"{textos_itens_str}"'
        )
        linhas.append(chamada)

    linhas.extend(
        [
            "",
            "logFile.Close",
            'MsgBox "Processamento concluido!" & vbCrLf & "Usuario SAP: " & usuarioSapAtivo & " (" & ambienteSap & ")" & vbCrLf & "Sucesso: " & totalOk & vbCrLf & "Bloqueados/Erros: " & totalErro & listaDocsMsg & vbCrLf & vbCrLf & "Relatorio salvo em: " & nomeRelatorio, vbInformation, "Automacao FB75"',
        ]
    )

    return "\r\n".join(linhas).encode("cp1252", errors="replace")


def _fb75_obter_usuario_sessao() -> str:
    for k in ("usuario_logado", "user_email", "email", "usuario", "username", "user"):
        val = st.session_state.get(k)
        if val and isinstance(val, str):
            return val.split("@")[0].strip().lower()
    return "sin_user"


# ==============================================================================
# PÁGINA 3: LANÇAMENTO FB75 (SAP ECC — VBScript)
# ==============================================================================
def pagina_lancamento_fb75():
    render_sin_header(
        titulo="Automação SAP ECC — Conciliação & Baixa de Cartões (FB75)",
        subtitulo="Cruzamento Dados_Adquirentes (.xlsm) × Extrato Operadora (.csv) com atribuição por previsão de pagamento e trava de semáforo verde",
    )

    # --- BARRA LATERAL (PARÂMETROS SAP ECC) ---
    with st.sidebar:
        st.markdown("---")
        st.markdown("### ⚙️ Parâmetros SAP ECC")
        empresa = st.text_input("Empresa", value="1000", key="fb75_empresa")
        filtro_status = st.text_input("Filtrar coluna STATUS por", value="Creditar", key="fb75_filtro_status")
        apenas_confirmadas = st.checkbox("Exigir STATUS TRANSACAO = Confirmada", value=True, key="fb75_apenas_conf")
        modo_acao = st.radio(
            "Ação após Bola Verde",
            ["Gravar definitivo (Ctrl+S)", "Pré-editar (conferência)"],
            key="fb75_modo_acao",
        )

    # --- DE-PARA FBL3N ---
    with st.expander("🏦 Contas do Razão (FBL3N) por Bandeira", expanded=False):
        df_de_para = st.data_editor(
            pd.DataFrame(
                [
                    {"BANDEIRA": "AMEX", "CONTA_RAZAO": "112023"},
                    {"BANDEIRA": "VISA", "CONTA_RAZAO": "112025"},
                    {"BANDEIRA": "MASTER", "CONTA_RAZAO": "112026"},
                    {"BANDEIRA": "ELO", "CONTA_RAZAO": "112028"},
                ]
            ),
            num_rows="dynamic",
            use_container_width=True,
            key="fb75_de_para_editor",
        )

    mapa_contas = {
        fb75_normalizar_bandeira(r["BANDEIRA"]): fb75_normalizar_id_cliente(r["CONTA_RAZAO"])
        for _, r in df_de_para.iterrows()
        if fb75_normalizar_bandeira(r["BANDEIRA"])
    }

    # --- CARREGAMENTO DOS DOIS ARQUIVOS ---
    col_up1, col_up2 = st.columns(2)
    with col_up1:
        st.markdown('<div class="sin-col-heading">1. Planilha Excel Adquirentes (.xlsm / .xlsx)</div>', unsafe_allow_html=True)
        arquivo_xlsm = st.file_uploader(
            "Carregue a planilha Dados_Adquirentes (.xlsm / .xlsx)",
            type=["xlsx", "xls", "xlsm"],
            key="fb75_up_xlsm",
        )
    with col_up2:
        st.markdown('<div class="sin-col-heading">2. Arquivo CSV da Operadora (.csv)</div>', unsafe_allow_html=True)
        arquivo_csv = st.file_uploader(
            "Carregue o extrato analítico da operadora (.csv)",
            type=["csv", "xlsx", "xls"],
            key="fb75_up_csv",
        )

    if arquivo_xlsm and not arquivo_csv:
        st.info("Carregue também o **Arquivo CSV da Operadora (.csv)** ao lado para iniciar o batimento e liberar a baixa.")

    if arquivo_xlsm and arquivo_csv:
        excel = pd.ExcelFile(arquivo_xlsm)

        idx_padrao = 0
        for i, nome_aba in enumerate(excel.sheet_names):
            nome_limpo = nome_aba.strip().lower().replace("_", " ")
            if "dados" in nome_limpo and "adquirente" in nome_limpo:
                idx_padrao = i
                break
            if "adquirente" in nome_limpo:
                idx_padrao = i

        aba_selecionada = st.selectbox("Aba de origem no Excel", excel.sheet_names, index=idx_padrao, key="fb75_aba_excel")
        df_adq = fb75_carregar_aba_com_cabecalho(arquivo_xlsm, aba_selecionada)
        df_csv_raw = fb75_carregar_csv_inteligente(arquivo_csv)

        colunas_obrigatorias_xlsm = {"STATUS", "SAP", "VALOR", "PEDIDOS", "BANDEIRA", "PARCELAS", "TRANSACAO"}
        faltantes_xlsm = colunas_obrigatorias_xlsm - set(df_adq.columns)
        if faltantes_xlsm:
            st.error(
                f"A aba '{aba_selecionada}' não contém as colunas esperadas: {', '.join(sorted(faltantes_xlsm))}. "
                f"Selecione a aba 'Dados_Adquirentes' acima."
            )
            return

        cols_xlsm_list = list(df_adq.columns)
        col_xlsm_adquirente = fb75_encontrar_coluna_xlsm(cols_xlsm_list, ["ADQUIRENTE"])
        col_xlsm_ref_host2 = fb75_encontrar_coluna_xlsm(cols_xlsm_list, ["REF. HOST2", "REF HOST2", "REF.HOST2"])

        # Mapeamento automatico das 8 colunas do CSV conforme De-Para oficial
        cols_csv = list(df_csv_raw.columns)
        with st.expander("🔗 Mapeamento de Colunas do CSV (Automático — ajuste apenas se necessário)", expanded=False):
            r1c1, r1c2, r1c3, r1c4 = st.columns(4)
            col_csv_data_venda = r1c1.selectbox(
                "DATA DA VENDA ↔ TRANSACAO",
                cols_csv,
                index=fb75_localizar_coluna_padrao(cols_csv, ["DATA DA VENDA", "DATA VENDA"]),
                key="fb75_map_dt_venda",
            )
            col_csv_operadora = r1c2.selectbox(
                "OPERADORA DO CARTÃO ↔ ADQUIRENTE",
                cols_csv,
                index=fb75_localizar_coluna_padrao(cols_csv, ["OPERADORA DO CARTAO", "OPERADORA"]),
                key="fb75_map_operadora",
            )
            col_csv_autorizacao = r1c3.selectbox(
                "NÚMERO DE AUTORIZAÇÃO ↔ PEDIDOS",
                cols_csv,
                index=fb75_localizar_coluna_padrao(cols_csv, ["NUMERO DE AUTORIZACAO", "NUMERO AUTORIZACAO", "AUTORIZACAO"]),
                key="fb75_map_auth",
            )
            col_csv_comprovante = r1c4.selectbox(
                "Nº COMPROVANTE DE VENDAS ↔ REF. HOST2",
                cols_csv,
                index=fb75_localizar_coluna_padrao(
                    cols_csv,
                    [
                        "NO DO COMPROVANTE DE VENDAS",
                        "N DO COMPROVANTE DE VENDAS",
                        "NUMERO DO COMPROVANTE DE VENDAS",
                        "COMPROVANTE DE VENDAS",
                        "COMPROVANTE",
                    ],
                ),
                key="fb75_map_comp",
            )

            r2c1, r2c2, r2c3, r2c4 = st.columns(4)
            col_csv_parcela = r2c1.selectbox(
                "PARCELA ↔ PARCELAS",
                cols_csv,
                index=fb75_localizar_coluna_padrao(cols_csv, ["PARCELA", "PARCELAS"]),
                key="fb75_map_parcela",
            )
            col_csv_produto = r2c2.selectbox(
                "PRODUTO ↔ BANDEIRA",
                cols_csv,
                index=fb75_localizar_coluna_padrao(cols_csv, ["PRODUTO", "BANDEIRA"]),
                key="fb75_map_produto",
            )
            col_csv_valor_bruto = r2c3.selectbox(
                "VALOR BRUTO ↔ VALOR",
                cols_csv,
                index=fb75_localizar_coluna_padrao(cols_csv, ["VALOR BRUTO", "VALOR"]),
                key="fb75_map_valor",
            )
            col_csv_prev_pagto = r2c4.selectbox(
                "PREVISÃO DE PAGAMENTO → Atribuição FB75",
                cols_csv,
                index=fb75_localizar_coluna_padrao(cols_csv, ["PREVISAO DE PAGAMENTO", "PREVISAO PAGAMENTO"]),
                key="fb75_map_prev",
            )

        # Pre-processamento e indexacao do CSV
        df_csv_proc = df_csv_raw.copy()
        df_csv_proc["_AUTH_EXATA"] = df_csv_proc[col_csv_autorizacao].apply(fb75_normalizar_codigo_chave)
        df_csv_proc["_AUTH_SEM_ZERO"] = df_csv_proc[col_csv_autorizacao].apply(fb75_chave_sem_zeros)
        df_csv_proc["_COMP_INFO"] = df_csv_proc[col_csv_comprovante].apply(fb75_interpretar_comprovante_10)
        df_csv_proc["_COMP_10"] = df_csv_proc["_COMP_INFO"].apply(lambda d: d["prefixo_10"])
        df_csv_proc["_DT_VENDA"] = df_csv_proc[col_csv_data_venda].apply(fb75_converter_data_segura)
        df_csv_proc["_DT_PREV"] = df_csv_proc[col_csv_prev_pagto].apply(fb75_converter_data_segura)
        df_csv_proc["_VALOR_NUM"] = df_csv_proc[col_csv_valor_bruto].apply(fb75_limpar_valor_brl)
        df_csv_proc["_OPERADORA_NORM"] = df_csv_proc[col_csv_operadora].apply(fb75_normalizar_adquirente)
        df_csv_proc["_OPERADORA_RAW"] = df_csv_proc[col_csv_operadora].apply(fb75_normalizar_texto)
        df_csv_proc["_PRODUTO_NORM"] = df_csv_proc[col_csv_produto].apply(fb75_normalizar_bandeira)
        df_csv_proc["_PRODUTO_RAW"] = df_csv_proc[col_csv_produto].apply(fb75_normalizar_texto)

        # Filtra linhas elegiveis no XLSM
        mask = df_adq["STATUS"].apply(fb75_normalizar_chave_coluna) == fb75_normalizar_chave_coluna(filtro_status)
        if apenas_confirmadas and "STATUS TRANSACAO" in df_adq.columns:
            mask = mask & (df_adq["STATUS TRANSACAO"].apply(fb75_normalizar_chave_coluna) == "CONFIRMADA")

        df_filtrado = df_adq[mask].copy()

        lote_conciliado = []
        lote_divergente = []

        for idx, row in df_filtrado.iterrows():
            linha_excel = idx + 1
            cliente = fb75_normalizar_id_cliente(row["SAP"])
            valor_xlsm = fb75_limpar_valor_brl(row["VALOR"])
            band_xlsm_raw = fb75_normalizar_texto(row["BANDEIRA"])
            band_norm = fb75_normalizar_bandeira(band_xlsm_raw)
            qtd_parcelas = max(1, int(fb75_normalizar_id_cliente(row["PARCELAS"]) or "1"))

            pedido_raw = fb75_normalizar_texto(row["PEDIDOS"])
            auth_exata = fb75_normalizar_codigo_chave(row["PEDIDOS"])
            auth_sem_zero = fb75_chave_sem_zeros(row["PEDIDOS"])

            info_host2 = (
                fb75_interpretar_comprovante_10(row[col_xlsm_ref_host2])
                if col_xlsm_ref_host2
                else {"raw": "", "prefixo_10": "", "sig_digits": "", "total_len": 0, "is_sci_trunc": False}
            )
            ref_host2_10 = info_host2["prefixo_10"]

            dt_venda_xlsm = fb75_converter_data_segura(row["TRANSACAO"])
            data_venda_xlsm_br = dt_venda_xlsm.strftime("%d/%m/%Y") if pd.notna(dt_venda_xlsm) else ""

            adq_xlsm_raw = fb75_normalizar_texto(row[col_xlsm_adquirente]) if col_xlsm_adquirente else ""
            adq_xlsm_norm = fb75_normalizar_adquirente(adq_xlsm_raw) if col_xlsm_adquirente else ""
            conta_razao = mapa_contas.get(band_norm, "")

            # 1. Busca no CSV por NUMERO DE AUTORIZACAO == PEDIDOS
            grupo_auth = df_csv_proc[df_csv_proc["_AUTH_EXATA"] == auth_exata].copy() if auth_exata else pd.DataFrame()
            if grupo_auth.empty and auth_sem_zero:
                grupo_auth = df_csv_proc[df_csv_proc["_AUTH_SEM_ZERO"] == auth_sem_zero].copy()

            motivos = []

            if not cliente:
                motivos.append("Código do cliente SAP ausente no XLSM")
            if not conta_razao:
                motivos.append(f"Bandeira '{band_norm}' sem Conta do Razão mapeada")
            if not auth_exata:
                motivos.append("Número do pedido/autorização vazio no XLSM")
            if valor_xlsm <= 0:
                motivos.append("Valor inválido ou zerado no XLSM")

            if grupo_auth.empty:
                motivos.append("PEDIDOS / Nº de autorização não encontrado no CSV")
                lote_divergente.append(
                    {
                        "Linha_Excel": linha_excel,
                        "Cliente_SAP": cliente,
                        "Pedido_Autorizacao": pedido_raw,
                        "Ref_Host2_XLSM_10": ref_host2_10,
                        "Comprovante_CSV_10": "Não encontrado",
                        "Adquirente_XLSM": adq_xlsm_raw,
                        "Operadora_CSV": "Não encontrado",
                        "Bandeira_XLSM": band_xlsm_raw,
                        "Produto_CSV": "Não encontrado",
                        "Data_Venda_XLSM": data_venda_xlsm_br,
                        "Data_Venda_CSV": "Não encontrado",
                        "Valor_XLSM": valor_xlsm,
                        "Valor_Somado_CSV": 0.0,
                        "Diferenca_Valor": round(valor_xlsm, 2),
                        "Parcelas_XLSM": qtd_parcelas,
                        "Parcelas_CSV": 0,
                        "Datas_Previsao_CSV": "",
                        "Motivo_Divergencia": " | ".join(motivos),
                    }
                )
                continue

            # 2. Conferencia Nº DO COMPROVANTE DE VENDAS (CSV) == REF. HOST2 (XLSM) (10 primeiros caracteres)
            grupo_csv = grupo_auth.copy()
            if col_xlsm_ref_host2 and ref_host2_10:
                mask_comp = grupo_auth["_COMP_INFO"].apply(lambda d: fb75_comprovantes_batem(info_host2, d))
                sub_comp = grupo_auth[mask_comp].copy()
                if not sub_comp.empty:
                    grupo_csv = sub_comp
                else:
                    comp_csv_encontrados = ", ".join(sorted({c for c in grupo_auth["_COMP_10"] if c}))
                    motivos.append(
                        f"Comprovante divergente nos 10 primeiros caracteres (REF. HOST2 XLSM: '{ref_host2_10}' vs CSV: '{comp_csv_encontrados or 'Vazio'}')"
                    )

            comp_csv_10_str = ", ".join(sorted({c for c in grupo_csv["_COMP_10"] if c}))

            # 3. Conferencia DATA DA VENDA (CSV) == TRANSACAO (XLSM)
            datas_csv_validas = grupo_csv["_DT_VENDA"].dropna()
            datas_csv_unicas = sorted({d.strftime("%d/%m/%Y") for d in datas_csv_validas})
            data_venda_csv_str = ", ".join(datas_csv_unicas) if datas_csv_unicas else "Inválida"

            if pd.isna(dt_venda_xlsm) or datas_csv_validas.empty:
                motivos.append(f"Data da venda ausente ou inválida (XLSM: {data_venda_xlsm_br} | CSV: {data_venda_csv_str})")
            elif len(datas_csv_unicas) > 1 or datas_csv_validas.iloc[0].date() != dt_venda_xlsm.date():
                motivos.append(f"Data da venda divergente (TRANSACAO XLSM: {data_venda_xlsm_br} vs CSV: {data_venda_csv_str})")

            # 4. Conferencia OPERADORA DO CARTÃO (CSV) == ADQUIRENTE (XLSM)
            operadoras_csv_norm = sorted({op for op in grupo_csv["_OPERADORA_NORM"] if op})
            operadoras_csv_raw = ", ".join(sorted({op for op in grupo_csv["_OPERADORA_RAW"] if op}))
            if col_xlsm_adquirente and adq_xlsm_norm:
                if not operadoras_csv_norm or any(op != adq_xlsm_norm for op in operadoras_csv_norm):
                    motivos.append(
                        f"Adquirente divergente (XLSM: {adq_xlsm_raw} vs CSV: {operadoras_csv_raw or 'Vazio'})"
                    )

            # 5. Conferencia PRODUTO (CSV) == BANDEIRA (XLSM)
            produtos_csv_norm = sorted({pr for pr in grupo_csv["_PRODUTO_NORM"] if pr})
            produtos_csv_raw = ", ".join(sorted({pr for pr in grupo_csv["_PRODUTO_RAW"] if pr}))
            if band_norm:
                if not produtos_csv_norm or any(pr != band_norm for pr in produtos_csv_norm):
                    motivos.append(
                        f"Produto/Bandeira divergente (BANDEIRA XLSM: {band_xlsm_raw} vs PRODUTO CSV: {produtos_csv_raw or 'Vazio'})"
                    )

            # 6. Conferencia VALOR BRUTO somado (CSV) == VALOR (XLSM)
            soma_csv = round(float(grupo_csv["_VALOR_NUM"].sum()), 2)
            diferenca_val = round(valor_xlsm - soma_csv, 2)
            if abs(diferenca_val) > 0.01:
                motivos.append(
                    f"Valor divergente (XLSM: R$ {fb75_formatar_valor_brl(valor_xlsm)} vs Soma CSV: R$ {fb75_formatar_valor_brl(soma_csv)})"
                )

            # 7. Conferencia PARCELA (CSV) == PARCELAS (XLSM) e ordenacao pela PREVISÃO DE PAGAMENTO
            grupo_csv = grupo_csv.sort_values(by=["_DT_PREV"], na_position="last")
            datas_prev_dt = list(grupo_csv["_DT_PREV"])
            datas_prev_br = [d.strftime("%d/%m/%Y") if pd.notna(d) else "" for d in datas_prev_dt]

            if any(not d for d in datas_prev_br):
                motivos.append("Existe parcela sem data de PREVISÃO DE PAGAMENTO válida no CSV")

            total_parc_col_csv = fb75_extrair_total_parcelas_csv(grupo_csv[col_csv_parcela])
            if len(grupo_csv) != qtd_parcelas:
                motivos.append(
                    f"Quantidade de parcelas divergente (PARCELAS XLSM: {qtd_parcelas}x vs linhas CSV: {len(grupo_csv)}x)"
                )
            elif total_parc_col_csv is not None and total_parc_col_csv != qtd_parcelas:
                motivos.append(
                    f"Coluna PARCELA do CSV ({total_parc_col_csv}x) diverge de PARCELAS do XLSM ({qtd_parcelas}x)"
                )

            if motivos:
                lote_divergente.append(
                    {
                        "Linha_Excel": linha_excel,
                        "Cliente_SAP": cliente,
                        "Pedido_Autorizacao": pedido_raw,
                        "Ref_Host2_XLSM_10": ref_host2_10,
                        "Comprovante_CSV_10": comp_csv_10_str,
                        "Adquirente_XLSM": adq_xlsm_raw,
                        "Operadora_CSV": operadoras_csv_raw,
                        "Bandeira_XLSM": band_xlsm_raw,
                        "Produto_CSV": produtos_csv_raw,
                        "Data_Venda_XLSM": data_venda_xlsm_br,
                        "Data_Venda_CSV": data_venda_csv_str,
                        "Valor_XLSM": valor_xlsm,
                        "Valor_Somado_CSV": soma_csv,
                        "Diferenca_Valor": diferenca_val,
                        "Parcelas_XLSM": qtd_parcelas,
                        "Parcelas_CSV": len(grupo_csv),
                        "Datas_Previsao_CSV": " | ".join(d for d in datas_prev_br if d),
                        "Motivo_Divergencia": " | ".join(motivos),
                    }
                )
                continue

            # Define valores das parcelas usando os valores do CSV ordenados pela Previsao de Pagamento
            parcelas_csv_vals = [round(float(v), 2) for v in grupo_csv["_VALOR_NUM"].tolist()]
            if round(sum(parcelas_csv_vals), 2) != valor_xlsm:
                ajuste_centavos = round(valor_xlsm - sum(parcelas_csv_vals), 2)
                parcelas_csv_vals[-1] = round(parcelas_csv_vals[-1] + ajuste_centavos, 2)

            # Operadora CSV em maiusculas, sem pontos ou tracos (ex.: GETNET, PAGARME, STONE) para coluna Texto das parcelas
            operadoras_itens_lista = [
                op if op else adq_xlsm_norm for op in grupo_csv["_OPERADORA_NORM"].tolist()
            ]
            operadora_exibicao = ", ".join(sorted(set(operadoras_itens_lista)))
            texto_cabecalho = f"CRÉDITO {band_norm}"[:50]

            lote_conciliado.append(
                {
                    "Linha_Excel": linha_excel,
                    "empresa": empresa,
                    "cliente_sap": cliente,
                    "adquirente": operadora_exibicao,
                    "comprovante_10_chars": ref_host2_10 or comp_csv_10_str,
                    "data_venda_dt": dt_venda_xlsm,
                    "data_doc_e_lcto": data_venda_xlsm_br,
                    "referencia": pedido_raw,
                    "valor_total": fb75_formatar_valor_brl(valor_xlsm),
                    "valor_total_num": valor_xlsm,
                    "texto_cabecalho": texto_cabecalho,
                    "texto": texto_cabecalho,
                    "conta_razao": conta_razao,
                    "dc": "Débito",
                    "qtd_parcelas": qtd_parcelas,
                    "valores_parcelas": fb75_resumir_parcelas_brl(parcelas_csv_vals),
                    "parcelas_lista": parcelas_csv_vals,
                    "atribuicao_parcelas": " | ".join(datas_prev_br),
                    "atribuicoes_lista": datas_prev_br,
                    "texto_parcelas_csv": operadora_exibicao,
                    "textos_itens_lista": operadoras_itens_lista,
                    "frm_pgto": "8",
                    "atrib_detalhe": "CONCILIAÇÃO CAR",
                    "Status_Conciliacao": "OK - Batido",
                }
            )

        df_ok = pd.DataFrame(lote_conciliado)
        df_div = pd.DataFrame(lote_divergente)

        total_avaliados = len(df_ok) + len(df_div)
        if total_avaliados == 0:
            st.info(f"Nenhuma linha encontrada com STATUS = '{filtro_status}' na aba '{aba_selecionada}'.")
        else:
            soma_ok = float(df_ok["valor_total_num"].sum()) if not df_ok.empty else 0.0
            total_linhas_sap = int(df_ok["qtd_parcelas"].sum()) if not df_ok.empty else 0

            k1, k2, k3, k4 = st.columns(4)
            k1.metric("Conciliados (Batem 100%)", f"{len(df_ok)} de {total_avaliados}")
            k2.metric("Divergências (Não Batem)", f"{len(df_div)}")
            k3.metric("Valor Total Aprovado p/ SAP", f"R$ {fb75_formatar_valor_brl(soma_ok)}")
            k4.metric("Parcelas (Linhas SAP)", f"{total_linhas_sap}")

            aba_aprovados, aba_divergencias = st.tabs(
                [
                    f"✅ Conciliados — Prontos para SAP FB75 ({len(df_ok)})",
                    f"⚠️ Divergências — Não Batem ({len(df_div)})",
                ]
            )

            stamp_now = datetime.datetime.now().strftime("%Y%m%d_%H%M")

            with aba_aprovados:
                if df_ok.empty:
                    st.warning("Nenhum lançamento bateu 100% entre o Excel e o CSV. Verifique a aba de Divergências ao lado.")
                else:
                    cols_ocultar = {
                        "data_venda_dt",
                        "parcelas_lista",
                        "atribuicoes_lista",
                        "textos_itens_lista",
                        "valor_total_num",
                        "texto",
                    }
                    cols_exibir_ok = [c for c in df_ok.columns if c not in cols_ocultar]
                    st.dataframe(df_ok[cols_exibir_ok], use_container_width=True)

                    itens_validos = [r.to_dict() for _, r in df_ok.iterrows()]
                    vbs_bytes = fb75_gerar_script_vbs(
                        itens_validos,
                        pre_editar=modo_acao.startswith("Pré-editar"),
                        usuario_painel=_fb75_obter_usuario_sessao(),
                    )
                    st.download_button(
                        label=f"⬇️ Baixar Robô SAP Pronto ({len(itens_validos)} lançamentos conciliados) — executar_fb75.vbs",
                        data=vbs_bytes,
                        file_name=f"executar_fb75_{stamp_now}.vbs",
                        mime="application/octet-stream",
                        type="primary",
                    )

            with aba_divergencias:
                if df_div.empty:
                    st.success("Nenhuma divergência encontrada! Todos os registros avaliados bateram entre o XLSM e o CSV.")
                else:
                    st.warning(
                        f"Foram encontrados **{len(df_div)}** registro(s) com divergência. "
                        "Esses itens foram bloqueados do robô SAP. Exporte a planilha abaixo para investigar os motivos."
                    )
                    st.dataframe(df_div, use_container_width=True)

                    excel_div_bytes = fb75_gerar_excel_divergencias(df_div)
                    st.download_button(
                        label=f"📊 Exportar Divergências em Excel ({len(df_div)} registros) — divergencias_conciliacao.xlsx",
                        data=excel_div_bytes,
                        file_name=f"divergencias_conciliacao_{stamp_now}.xlsx",
                        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        type="primary",
                    )

# ==============================================================================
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