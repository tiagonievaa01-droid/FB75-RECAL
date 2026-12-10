from pathlib import Path
import sys
import streamlit as st
import streamlit.components.v1 as components

# Garante que a pasta atual e a raiz do projeto estejam no sys.path
_BASE_DIR = Path(__file__).resolve().parent
_ROOT_DIR = _BASE_DIR.parent
for _dir in (str(_BASE_DIR), str(_ROOT_DIR)):
    if _dir not in sys.path:
        sys.path.insert(0, _dir)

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

# ==============================================================================
# AUTOMAÇÃO — PROVISÃO DE TARIFAS DE CARTÃO (HTML 100% INTACTO EM DISCO)
# ==============================================================================
_NOMES_HTML = (
    "Provisao_Tarifas_SIN_3.html",
    "Provisao_Tarifas_SIN_2.html",
    "Provisao_Tarifas_SIN.html",
)

_DIRETORIOS_BUSCA = (
    _BASE_DIR,
    _ROOT_DIR,
    Path.cwd(),
)

# Ajuste dinâmico de altura do iframe em memória (sem alterar o HTML original)
_SCRIPT_AUTO_ALTURA = """
<script>
(function () {
  function ajustarAlturaStreamlit() {
    const body = document.body;
    const html = document.documentElement;
    if (!body || !html) return;
    const altura = Math.max(
      body.scrollHeight,
      body.offsetHeight,
      html.clientHeight,
      html.scrollHeight,
      html.offsetHeight
    );
    window.parent.postMessage(
      {
        isStreamlitMessage: true,
        type: "streamlit:setFrameHeight",
        height: altura + 24
      },
      "*"
    );
  }

  window.addEventListener("load", ajustarAlturaStreamlit);
  window.addEventListener("resize", ajustarAlturaStreamlit);

  if (typeof ResizeObserver !== "undefined") {
    const ro = new ResizeObserver(ajustarAlturaStreamlit);
    ro.observe(document.documentElement);
  }

  if (typeof MutationObserver !== "undefined") {
    const mo = new MutationObserver(ajustarAlturaStreamlit);
    mo.observe(document.documentElement, {
      attributes: true,
      childList: true,
      subtree: true
    });
  }

  setTimeout(ajustarAlturaStreamlit, 150);
  setTimeout(ajustarAlturaStreamlit, 600);
})();
</script>
"""


def _localizar_arquivo_html() -> Path:
    caminhos_verificados = []
    for diretorio in _DIRETORIOS_BUSCA:
        for nome in _NOMES_HTML:
            candidato = (diretorio / nome).resolve()
            if candidato not in caminhos_verificados:
                caminhos_verificados.append(candidato)
                if candidato.is_file():
                    return candidato

    detalhes = "\n".join(f" - {c}" for c in caminhos_verificados)
    raise FileNotFoundError(
        "Arquivo 'Provisao_Tarifas_SIN_3.html' não encontrado.\n"
        f"Caminhos verificados:\n{detalhes}"
    )


@st.cache_data(show_spinner=False)
def _carregar_html_automacao(caminho_str: str, mtime: float) -> str:
    html_original = Path(caminho_str).read_text(encoding="utf-8")
    if "</body>" in html_original:
        return html_original.replace("</body>", f"{_SCRIPT_AUTO_ALTURA}\n</body>", 1)
    return html_original + _SCRIPT_AUTO_ALTURA


try:
    _arquivo_html = _localizar_arquivo_html()
    _html_render = _carregar_html_automacao(
        str(_arquivo_html),
        _arquivo_html.stat().st_mtime,
    )
    components.html(_html_render, height=1100, scrolling=True)
except FileNotFoundError as exc:
    st.error(
        "Não foi possível carregar a automação **Provisão de Tarifas de Cartão**.\n\n"
        "Salve o arquivo **`Provisao_Tarifas_SIN_3.html`** na raiz do projeto "
        "(ou na mesma pasta do arquivo `provisao_tarifas_cartao_page.py`)."
    )
    with st.expander("Detalhes técnicos"):
        st.code(str(exc))

with st.sidebar:
    renderizar_logo_sidebar(altura_px=44)
    renderizar_controle_usuario_sidebar()