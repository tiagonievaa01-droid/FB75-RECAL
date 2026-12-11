from pathlib import Path
import streamlit as st
import streamlit.components.v1 as components
from auth_supabase import renderizar_controle_usuario_sidebar, verificar_autenticacao
from tema_sin import (
    aplicar_tema_sin,
    renderizar_cabecalho_sin,
    renderizar_logo_sidebar,
    renderizar_rodape_sin,
    preparar_html_embutido_sin,
)

try:
    st.set_page_config(
        page_title="S.I.N. Implant System | Provisão de Tarifas de Cartão",
        page_icon="💠",
        layout="wide",
    )
except Exception:
    pass

aplicar_tema_sin()
if not verificar_autenticacao():
    aplicar_tema_sin()
    st.stop()
aplicar_tema_sin()

renderizar_cabecalho_sin(
    badge="S.I.N. Implant System • Contas a Receber",
    titulo="Provisão de Tarifas de Cartão",
    subtitulo="Getnet · Stone · PagarMe — consolidação de tarifas, estornos e geração de lançamentos para o SAP.",
    mostrar_stepper=False,
)

st.markdown(
    """
    <style>
        iframe {
            border: none !important;
            border-radius: 12px !important;
            width: 100% !important;
        }
    </style>
    """,
    unsafe_allow_html=True,
)

# ==============================================================================
# AUTOMAÇÃO — PROVISÃO DE TARIFAS DE CARTÃO (100% INTACTA DO HTML ORIGINAL)
# ==============================================================================
_BASE_DIR = Path(__file__).resolve().parent
_CANDIDATOS_HTML = (
    _BASE_DIR / "Provisao_Tarifas_SIN_2.html",
    _BASE_DIR / "Provisao_Tarifas_SIN.html",
)


@st.cache_data(show_spinner=False)
def _carregar_html_automacao() -> str:
    for caminho in _CANDIDATOS_HTML:
        if caminho.is_file():
            return caminho.read_text(encoding="utf-8")
    raise FileNotFoundError(
        "Arquivo 'Provisao_Tarifas_SIN_2.html' não encontrado na raiz do projeto."
    )


components.html(preparar_html_embutido_sin(_carregar_html_automacao()), height=1750, scrolling=True)

with st.sidebar:
    renderizar_logo_sidebar(altura_px=44)
    renderizar_controle_usuario_sidebar()
renderizar_rodape_sin("S.I.N. Implant System • Contas a Receber • Provisão de Tarifas")
