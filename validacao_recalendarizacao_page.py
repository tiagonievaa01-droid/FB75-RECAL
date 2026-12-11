from pathlib import Path
import streamlit as st
import streamlit.components.v1 as components
from auth_supabase import renderizar_controle_usuario_sidebar, verificar_autenticacao
from tema_sin import (
    aplicar_tema_sin,
    renderizar_cabecalho_sin,
    renderizar_logo_sidebar,
    renderizar_rodape_sin,
)

try:
    st.set_page_config(
        page_title="S.I.N. Implant System | Validação Recalendarização",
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

st.markdown(
    """
    <style>
        .block-container {
            padding-top: 0.85rem !important;
            padding-bottom: 0.5rem !important;
            max-width: 100% !important;
        }
        iframe {
            border: none !important;
            border-radius: 12px !important;
            width: 100% !important;
        }
    </style>
    """,
    unsafe_allow_html=True,
)

renderizar_cabecalho_sin(
    titulo="Recalendarização de Cartões • Validação",
    subtitulo="Automação de validação de recalendarização de cartões",
    badge="S.I.N. Implant System • Recalendarização de Cartões",
    mostrar_stepper=False,
)

# ==============================================================================
# AUTOMAÇÃO — VALIDAÇÃO RECALENDARIZAÇÃO (INSERIR HTML EXTERNO AQUI)
# ==============================================================================
_BASE_DIR = Path(__file__).resolve().parent
_CANDIDATOS_HTML_RECAL = (
    _BASE_DIR / "Validacao_Recalendarizacao_SIN.html",
    _BASE_DIR / "Recalendarizacao_SIN.html",
)

_HTML_RECALENDARIZACAO_EXTERNO = """
<!-- Conteúdo de contingência no padrão visual S.I.N. -->
<div style="font-family: Aller, 'Trebuchet MS', 'Segoe UI', sans-serif; color: #545860; background: #FFFFFF; padding: 24px; border: 1px solid #D8D4D7; border-top: 4px solid #00629D; border-radius: 12px;">
    <h3 style="margin-top: 0; color: #00629D;">Validação Recalendarização</h3>
    <p>O arquivo HTML da automação não foi localizado. Verifique se <strong>Recalendarizacao_SIN.html</strong> está na raiz do projeto.</p>
</div>
"""


@st.cache_data(show_spinner=False)
def _carregar_html_recalendarizacao() -> str:
    for caminho in _CANDIDATOS_HTML_RECAL:
        if caminho.is_file():
            return caminho.read_text(encoding="utf-8")
    return _HTML_RECALENDARIZACAO_EXTERNO


components.html(_carregar_html_recalendarizacao(), height=1750, scrolling=True)

renderizar_rodape_sin()

with st.sidebar:
    renderizar_logo_sidebar(altura_px=44)
    renderizar_controle_usuario_sidebar()