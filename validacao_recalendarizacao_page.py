from pathlib import Path
import streamlit as st
from instrucoes_uso import renderizar_botao_instrucoes
import streamlit.components.v1 as components
from auth_supabase import renderizar_controle_usuario_sidebar, verificar_autenticacao
from tema_sin import (
    aplicar_tema_sin,
    renderizar_cabecalho_sin,
    renderizar_logo_sidebar,
    renderizar_rodape_sin,
)
from fluxo_sequencial import exigir_etapa, confirmar_recalendarizacao, invalidar_fluxo_desde
from recuperacao_execucao import iniciar_etapa, renderizar_aviso_recuperacao

try:
    st.set_page_config(
        page_title="S.I.N. Implant System | Validação Recalendarização",
        page_icon="favicon_sin.png",
        layout="wide",
    )
except Exception:
    pass

aplicar_tema_sin()
if not verificar_autenticacao():
    aplicar_tema_sin()
    st.stop()
exigir_etapa("recalendarizacao")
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
renderizar_aviso_recuperacao()
fluxo_inicio_recal = st.session_state.get("sin_portal_car_fluxo_sequencial", {})
if not bool(fluxo_inicio_recal.get("recalendarizacao", {}).get("concluida")):
    iniciar_etapa("recalendarizacao", "Módulo de recalendarização aberto; aguardando confirmação operacional.")
renderizar_botao_instrucoes("recalendarizacao")


# ==============================================================================
# AUTOMAÇÃO — VALIDAÇÃO RECALENDARIZAÇÃO
# Carrega sempre o HTML oficial do módulo. Evita selecionar cópias antigas com
# nomes alternativos e evita cache de conteúdo HTML após atualização do arquivo.
# ==============================================================================
_BASE_DIR = Path(__file__).resolve().parent
_HTML_RECALENDARIZACAO = _BASE_DIR / "Recalendarizacao_SIN.html"

_HTML_RECALENDARIZACAO_EXTERNO = """
<div style="font-family: Aller, 'Trebuchet MS', 'Segoe UI', sans-serif; color: #545860; background: #FFFFFF; padding: 24px; border: 1px solid #D8D4D7; border-top: 4px solid #00629D; border-radius: 12px;">
    <h3 style="margin-top: 0; color: #00629D;">Validação Recalendarização</h3>
    <p>O arquivo HTML da automação não foi localizado. Verifique se <strong>Recalendarizacao_SIN.html</strong> está na raiz do projeto.</p>
</div>
"""

# O cabeçalho S.I.N. da página Streamlit já identifica a tela. Este CSS é
# aplicado dentro do iframe para remover títulos duplicados e alinhar o módulo
# ao layout claro utilizado pelas demais páginas do portal.
_CSS_PADRAO_PORTAL_RECAL = """
<style id="sin-recalendarizacao-layout">
    :root {
        color-scheme: light !important;
        --bg: #F3F5F8 !important;
        --panel: #FFFFFF !important;
        --ink: #545860 !important;
        --mute: #6E737D !important;
        --line: #D8D4D7 !important;
        --acc: #ED8C00 !important;
        --ok: #23834A !important;
        --warn: #B86B0E !important;
    }
    html, body {
        color-scheme: light !important;
        background: #F3F5F8 !important;
        color: #545860 !important;
        font-family: 'Aller', 'Trebuchet MS', 'Segoe UI', sans-serif !important;
    }
    body { margin: 0 !important; overflow-x: hidden !important; }
    .wrap {
        max-width: 100% !important;
        margin: 0 auto !important;
        padding: 8px 2px 28px !important;
        background: transparent !important;
    }
    /* O título e o subtítulo da tela já aparecem no cabeçalho Streamlit. */
    .wrap h1, body h1, .hero-title, .page-title { display: none !important; }
    .lead {
        color: #6E737D !important;
        background: #FFFFFF !important;
        border: 1px solid #D8D4D7 !important;
        border-left: 4px solid #00629D !important;
        border-radius: 10px !important;
        padding: 12px 16px !important;
        margin: 0 0 16px !important;
        box-shadow: 0 3px 12px rgba(84,88,96,.04) !important;
    }
    .step, section.step {
        background: #FFFFFF !important;
        color: #545860 !important;
        border: 1px solid #D8D4D7 !important;
        border-top: 4px solid #00629D !important;
        border-radius: 12px !important;
        padding: clamp(16px, 2.5vw, 26px) !important;
        margin: 0 0 14px !important;
        box-shadow: 0 4px 16px rgba(84,88,96,.05) !important;
    }
    .step h2, h2, h3 { color: #00629D !important; }
    .n { background: #00629D !important; color: #FFFFFF !important; }
    .step.done .n { background: #23834A !important; }
    .small, .files, .docs, .step p.h { color: #6E737D !important; }
    .drop {
        background: #F8FAFC !important;
        color: #6E737D !important;
        border: 1.5px dashed #D8D4D7 !important;
        border-radius: 10px !important;
    }
    .drop:hover, .drop.over {
        background: #FFF8ED !important;
        border-color: #ED8C00 !important;
        color: #545860 !important;
    }
    button, .btn {
        font-family: 'Aller', 'Trebuchet MS', 'Segoe UI', sans-serif !important;
        font-weight: 700 !important;
        border: 1px solid #ED8C00 !important;
        border-radius: 8px !important;
        background: #ED8C00 !important;
        color: #FFFFFF !important;
        box-shadow: 0 3px 10px rgba(237,140,0,.16) !important;
    }
    button.ghost {
        background: #FFFFFF !important;
        color: #00629D !important;
        border: 1px solid #00629D !important;
        box-shadow: none !important;
    }
    input[type=text], select, textarea {
        font-family: 'Aller', 'Trebuchet MS', 'Segoe UI', sans-serif !important;
        color: #545860 !important;
        background: #FFFFFF !important;
        border: 1px solid #D8D4D7 !important;
        border-radius: 8px !important;
    }
    .scroll {
        background: #FFFFFF !important;
        border: 1px solid #D8D4D7 !important;
        border-radius: 10px !important;
    }
    table { color: #545860 !important; }
    th { background: #EAF0F5 !important; color: #00629D !important; }
    td { border-bottom: 1px solid #E7E9ED !important; }
    .howto { background: #F3F5F8 !important; color: #545860 !important; border: 1px solid #D8D4D7 !important; border-left: 3px solid #00629D !important; }
    .onde { background: #FFFFFF !important; color: #545860 !important; border-left: 4px solid #ED8C00 !important; }
    .alerta { background: #FFF8E8 !important; color: #545860 !important; }
    @media (max-width: 600px) {
        .wrap { padding-left: 0 !important; padding-right: 0 !important; }
        .step { padding: 14px !important; }
    }
</style>
"""


def _carregar_html_recalendarizacao() -> str:
    """Lê a versão única do HTML e injeta o tema portal sem alterar o JavaScript."""
    if not _HTML_RECALENDARIZACAO.is_file():
        return _HTML_RECALENDARIZACAO_EXTERNO

    html = _HTML_RECALENDARIZACAO.read_text(encoding="utf-8")

    # Inserção de CSS de maior prioridade dentro do iframe, após os estilos
    # originais, para impedir tema escuro ou cabeçalho legado em cache/cópias.
    if "</head>" in html.lower():
        pos = html.lower().rfind("</head>")
        html = html[:pos] + _CSS_PADRAO_PORTAL_RECAL + html[pos:]
    else:
        html = _CSS_PADRAO_PORTAL_RECAL + html

    return html


components.html(_carregar_html_recalendarizacao(), height=1750, scrolling=True)

# O módulo de recalendarização roda em HTML/JavaScript dentro de iframe e não
# devolve ao Streamlit um resultado estruturado de conciliação. Por isso, a
# liberação da próxima tela exige confirmação explícita do operador.
fluxo_atual = st.session_state.get("sin_portal_car_fluxo_sequencial", {})
recal_concluida = bool(fluxo_atual.get("recalendarizacao", {}).get("concluida"))
if not recal_concluida:
    st.info("Após executar a recalendarização no módulo acima, confirme somente quando todas as linhas estiverem processadas e sem divergências.")
    if st.button("Confirmar recalendarização concluída em 100%", type="primary", key="recal_confirmar_fluxo"):
        confirmar_recalendarizacao()
        st.success("Recalendarização confirmada. Validação SAP x ADQ está liberada.")
        st.rerun()
else:
    st.success("✅ Recalendarização confirmada. Validação SAP x ADQ está liberada.")
    if st.button("Reabrir etapa de recalendarização", key="recal_reabrir_fluxo"):
        invalidar_fluxo_desde("recalendarizacao")
        st.rerun()

renderizar_rodape_sin()

with st.sidebar:
    renderizar_logo_sidebar(altura_px=44)
    renderizar_controle_usuario_sidebar()