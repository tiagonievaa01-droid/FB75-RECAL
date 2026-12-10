python -c '
import base64, zlib
from pathlib import Path

html_bytes = Path("Provisao_Tarifas_SIN_2.html").read_bytes()
b64 = base64.b64encode(zlib.compress(html_bytes, level=9)).decode("ascii")
b64_wrapped = "\n".join(b64[i:i+100] for i in range(0, len(b64), 100))

codigo = f"""import base64
import zlib
import streamlit as st
import streamlit.components.v1 as components
from auth_supabase import renderizar_controle_usuario_sidebar, verificar_autenticacao
from tema_sin import (
    aplicar_tema_sin,
    renderizar_logo_sidebar,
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

st.markdown(
    \"\"\"
    <style>
        .block-container {{
            padding-top: 0.85rem !important;
            padding-bottom: 0.5rem !important;
            max-width: 100% !important;
        }}
        iframe {{
            border: none !important;
            border-radius: 12px !important;
            width: 100% !important;
        }}
    </style>
    \"\"\",
    unsafe_allow_html=True,
)

# ==============================================================================
# AUTOMAÇÃO — PROVISÃO DE TARIFAS DE CARTÃO (100% INTACTA DO HTML ORIGINAL)
# ==============================================================================
_HTML_AUTOMACAO_ZLIB_B64 = \"\"\"
{b64_wrapped}
\"\"\"


@st.cache_data(show_spinner=False)
def _carregar_html_automacao() -> str:
    raw = zlib.decompress(base64.b64decode("".join(_HTML_AUTOMACAO_ZLIB_B64.split())))
    return raw.decode("utf-8")


components.html(_carregar_html_automacao(), height=1750, scrolling=True)

with st.sidebar:
    renderizar_logo_sidebar(altura_px=44)
    renderizar_controle_usuario_sidebar()
"""

Path("provisao_tarifas_cartao_page.py").write_text(codigo, encoding="utf-8")
print("provisao_tarifas_cartao_page.py gerado com sucesso!")
'