import base64
import os
import streamlit as st


def _encontrar_logo(preferencia: tuple[str, ...]) -> str | None:
    """Localiza o arquivo oficial de logo da S.I.N. no repositório."""
    for raiz, pastas, arquivos in os.walk("."):
        pastas[:] = [p for p in pastas if not p.startswith(".")]
        mapa = {a.lower(): os.path.join(raiz, a) for a in arquivos}
        for alvo in preferencia:
            if alvo in mapa:
                return mapa[alvo]
    return None


def obter_logo_sin_html(altura_px: int = 48, variante: str = "colorido") -> str:
    """
    Retorna o HTML do logotipo S.I.N. conforme o Brandbook (p. 25 e p. 44):
    - 'colorido': versão Prioritária horizontal (sobre fundos claros/brancos)
    - 'branco': versão Auxiliar 1 horizontal (sobre fundos escuros/coloridos)
    """
    if variante == "branco":
        preferencia = ("s.i.n.-logo-rgb-branco.png", "s.i.n.-logo-rgb-colorido.png")
    else:
        preferencia = ("s.i.n.-logo-rgb-colorido.png", "s.i.n.-logo-rgb-azul.png")

    caminho = _encontrar_logo(preferencia)
    if caminho:
        ext = os.path.splitext(caminho)[1].lower().replace(".", "")
        mime = "svg+xml" if ext == "svg" else ("jpeg" if ext in ("jpg", "jpeg") else "png")
        with open(caminho, "rb") as f:
            b64 = base64.b64encode(f.read()).decode("utf-8")
        return (
            f'<img src="data:image/{mime};base64,{b64}" '
            f'alt="S.I.N. Implant System" '
            f'style="height:{altura_px}px; min-width:85px; width:auto; object-fit:contain; display:block;">'
        )

    largura_px = max(85, int(altura_px * 3.1))
    if variante == "branco":
        return (
            f'<svg width="{largura_px}" height="{altura_px}" viewBox="0 0 280 90" xmlns="http://www.w3.org/2000/svg" style="display:block;">'
            '<path d="M50 8 L66 24 C72 30 72 40 66 46 L38 74 C26 74 16 64 16 52 C16 45 19 39 24 34 L50 8 Z" fill="#FFFFFF"/>'
            '<path d="M23 54 L38 69 L52 55 L64 67 C52 79 33 79 21 67 C18 63 20 57 23 54 Z" fill="#D8D4D7"/>'
            '<path d="M50 82 L34 66 C28 60 28 50 34 44 L62 16 C74 16 84 26 84 38 C84 45 81 51 76 56 L50 82 Z" fill="#FFFFFF"/>'
            '<rect x="41" y="36" width="18" height="18" transform="rotate(45 50 45)" fill="#22262F"/>'
            '<text x="102" y="61" font-family="Aller, Trebuchet MS, sans-serif" font-size="46" font-weight="800" fill="#FFFFFF" letter-spacing="1.5">S.I.N.</text>'
            "</svg>"
        )

    return (
        f'<svg width="{largura_px}" height="{altura_px}" viewBox="0 0 280 90" xmlns="http://www.w3.org/2000/svg" style="display:block;">'
        '<path d="M50 8 L66 24 C72 30 72 40 66 46 L38 74 C26 74 16 64 16 52 C16 45 19 39 24 34 L50 8 Z" fill="#ED8C00"/>'
        '<path d="M23 54 L38 69 L52 55 L64 67 C52 79 33 79 21 67 C18 63 20 57 23 54 Z" fill="#B86B0E"/>'
        '<path d="M50 82 L34 66 C28 60 28 50 34 44 L62 16 C74 16 84 26 84 38 C84 45 81 51 76 56 L50 82 Z" fill="#C20019"/>'
        '<path d="M77 36 L62 21 L48 35 L36 23 C48 11 67 11 79 23 C82 27 80 33 77 36 Z" fill="#8E0012"/>'
        '<rect x="41" y="36" width="18" height="18" transform="rotate(45 50 45)" fill="#FFFFFF"/>'
        '<text x="102" y="61" font-family="Aller, Trebuchet MS, sans-serif" font-size="46" font-weight="800" fill="#00629D" letter-spacing="1.5">S.I.N.</text>'
        "</svg>"
    )


SIN_CSS = """
<style>
    /* =========================================================================
       IDENTIDADE VISUAL OFICIAL S.I.N. IMPLANT SYSTEM (BRANDBOOK + S.I.N. PORTAL)
       ========================================================================= */

    /* Tipografia Oficial sem afetar os ícones Material Symbols do Streamlit */
    html, body, .stApp, .stMarkdown, .stText, p, label, input, textarea, button,
    h1, h2, h3, h4, h5, h6 {
        font-family: 'Aller', 'Trebuchet MS', 'Segoe UI', sans-serif !important;
    }

    /* Preserva 100% os ícones nativos do Streamlit (olho da senha, setas, upload, sidebar) */
    html body [data-testid="stIconMaterial"],
    html body [data-testid="stExpanderToggleIcon"],
    html body [data-testid="stExpanderToggleIcon"] span,
    html body details[data-testid="stExpander"] summary span[aria-hidden="true"],
    html body details[data-testid="stExpander"] summary > span:first-child:not(:last-child),
    html body details[data-testid="stExpander"] summary > span:first-child:not(:last-child) span,
    html body [data-baseweb="input"] button span,
    html body [data-baseweb="input"] [role="button"] span,
    html body section[data-testid="stFileUploader"] button span[aria-hidden="true"],
    html body section[data-testid="stFileUploader"] button > span:first-child:not(:last-child),
    html body [data-testid="stFileUploaderDropzone"] button span[aria-hidden="true"],
    html body button span[aria-hidden="true"],
    html body span[aria-hidden="true"],
    html body [data-testid="stSidebarCollapseButton"] span,
    html body [data-testid="collapsedControl"] span,
    html body [data-testid="stSidebarCollapsedControl"] span,
    html body .material-symbols-rounded,
    html body .material-symbols-outlined,
    html body .material-icons,
    html body span[translate="no"] {
        font-family: "Material Symbols Rounded", "Material Symbols Outlined", "Material Icons", sans-serif !important;
        font-weight: normal !important;
        font-style: normal !important;
        font-feature-settings: "liga" 1 !important;
        -webkit-font-feature-settings: "liga" 1 !important;
        letter-spacing: normal !important;
        text-transform: none !important;
        white-space: nowrap !important;
        word-wrap: normal !important;
        direction: ltr !important;
        -webkit-font-smoothing: antialiased !important;
    }

    /* Fundo principal claro e limpo (estilo S.I.N. Portal) */
    html body .stApp,
    html body [data-testid="stAppViewContainer"],
    html body [data-testid="stMain"] {
        background: radial-gradient(circle at 92% 8%, rgba(237, 140, 0, 0.06) 0%, transparent 38%),
                    radial-gradient(circle at 8% 92%, rgba(0, 98, 157, 0.05) 0%, transparent 40%),
                    #F3F5F8 !important;
        color: #545860 !important;
    }

    /* Títulos de seção na área principal em Azul S.I.N. (#00629D) */
    html body [data-testid="stMain"] h2,
    html body [data-testid="stMain"] h3,
    .sin-section-title {
        color: #00629D !important;
        font-weight: 800 !important;
        letter-spacing: -0.2px !important;
    }

    /* Barra superior com filete Laranja S.I.N. (#ED8C00) */
    html body header[data-testid="stHeader"] {
        background-color: rgba(243, 245, 248, 0.88) !important;
        backdrop-filter: blur(8px) !important;
        border-top: 4px solid #ED8C00 !important;
    }

    /* =========================================================================
       SIDEBAR UNIFICADA (ESTILO PAINEL ESQUERDO DO S.I.N. PORTAL)
       ========================================================================= */
    html body section[data-testid="stSidebar"],
    html body section[data-testid="stSidebar"] > div:first-child,
    html body [data-testid="stSidebarContent"] {
        background: radial-gradient(circle at 22% 90%, rgba(237, 140, 0, 0.16) 0%, transparent 48%),
                    radial-gradient(circle at 85% 15%, rgba(0, 98, 157, 0.14) 0%, transparent 45%),
                    linear-gradient(180deg, #232730 0%, #191C23 100%) !important;
        border-right: 1px solid rgba(216, 212, 215, 0.14) !important;
        border-top: 4px solid #ED8C00 !important;
    }

    html body section[data-testid="stSidebar"] p,
    html body section[data-testid="stSidebar"] label,
    html body section[data-testid="stSidebar"] span:not([data-testid="stIconMaterial"]):not([aria-hidden="true"]):not(.material-symbols-rounded),
    html body section[data-testid="stSidebar"] div:not([data-baseweb="input"]):not([data-baseweb="base-input"]) {
        color: #D8D4D7 !important;
    }
    html body section[data-testid="stSidebar"] [data-testid="stIconMaterial"],
    html body section[data-testid="stSidebar"] details[data-testid="stExpander"] summary span[aria-hidden="true"] {
        color: #ED8C00 !important;
    }
    html body section[data-testid="stSidebar"] h1,
    html body section[data-testid="stSidebar"] h2,
    html body section[data-testid="stSidebar"] h3,
    html body section[data-testid="stSidebar"] strong {
        color: #FFFFFF !important;
    }

    /* =========================================================================
       MENU HIERÁRQUICO NA SIDEBAR (2 MENUS PRINCIPAIS + SUBITENS / SUBTÓPICOS)
       ========================================================================= */
    html body section[data-testid="stSidebar"] [data-testid="stSidebarNav"] {
        padding-top: 0.45rem !important;
        padding-bottom: 0.35rem !important;
    }

    /* Cabeçalhos dos Menus Principais */
    html body section[data-testid="stSidebar"] [data-testid="stNavSectionHeader"] {
        background: linear-gradient(90deg, rgba(255, 255, 255, 0.08) 0%, rgba(255, 255, 255, 0.03) 100%) !important;
        border: 1px solid rgba(216, 212, 215, 0.20) !important;
        border-left: 3.5px solid #ED8C00 !important;
        border-radius: 11px !important;
        padding: 10px 14px !important;
        margin: 10px 0 6px 0 !important;
        box-shadow: 0 3px 10px rgba(0, 0, 0, 0.16) !important;
        transition: all 0.2s ease !important;
        cursor: pointer !important;
    }
    html body section[data-testid="stSidebar"] [data-testid="stNavSectionHeader"]:hover {
        background: linear-gradient(90deg, rgba(237, 140, 0, 0.18) 0%, rgba(255, 255, 255, 0.04) 100%) !important;
        border-color: rgba(237, 140, 0, 0.65) !important;
    }
    html body section[data-testid="stSidebar"] [data-testid="stNavSectionHeader"] span:not([data-testid="stIconMaterial"]):not([aria-hidden="true"]):not(.material-symbols-rounded),
    html body section[data-testid="stSidebar"] [data-testid="stNavSectionHeader"] p {
        color: #FFFFFF !important;
        font-size: 12px !important;
        font-weight: 800 !important;
        letter-spacing: 0.85px !important;
        text-transform: uppercase !important;
    }

    /* Subitens em estilo Subtópicos */
    html body section[data-testid="stSidebar"] a[data-testid="stSidebarNavLink"] {
        position: relative !important;
        background-color: rgba(255, 255, 255, 0.035) !important;
        border: 1px solid rgba(216, 212, 215, 0.13) !important;
        border-radius: 10px !important;
        padding: 8px 12px 8px 25px !important;
        margin: 0 0 6px 14px !important;
        transition: all 0.2s ease !important;
    }
    html body section[data-testid="stSidebar"] a[data-testid="stSidebarNavLink"]::after {
        content: "";
        position: absolute;
        left: -9px;
        top: -4px;
        bottom: -4px;
        width: 1.5px;
        background-color: rgba(237, 140, 0, 0.34);
        pointer-events: none;
    }
    html body section[data-testid="stSidebar"] a[data-testid="stSidebarNavLink"]::before {
        content: "";
        position: absolute;
        left: 11px;
        top: 50%;
        transform: translateY(-50%);
        width: 5.5px;
        height: 5.5px;
        border-radius: 50%;
        background-color: rgba(216, 212, 215, 0.55);
        transition: all 0.2s ease;
    }
    html body section[data-testid="stSidebar"] a[data-testid="stSidebarNavLink"] span {
        color: #D8D4D7 !important;
        font-size: 13.5px !important;
        font-weight: 500 !important;
    }
    html body section[data-testid="stSidebar"] a[data-testid="stSidebarNavLink"]:hover {
        background-color: rgba(237, 140, 0, 0.13) !important;
        border-color: rgba(237, 140, 0, 0.55) !important;
        transform: translateX(2px);
    }
    html body section[data-testid="stSidebar"] a[data-testid="stSidebarNavLink"]:hover::before {
        background-color: #ED8C00 !important;
    }
    html body section[data-testid="stSidebar"] a[data-testid="stSidebarNavLink"]:hover span {
        color: #FFFFFF !important;
    }

    /* Subitem Ativo (Destaque Oficial Laranja S.I.N. #ED8C00) */
    html body section[data-testid="stSidebar"] a[data-testid="stSidebarNavLink"][aria-current="page"] {
        background: linear-gradient(90deg, rgba(237, 140, 0, 0.24) 0%, rgba(237, 140, 0, 0.08) 100%) !important;
        border: 1px solid #ED8C00 !important;
        border-left: 4px solid #ED8C00 !important;
        box-shadow: 0 4px 12px rgba(237, 140, 0, 0.16) !important;
    }
    html body section[data-testid="stSidebar"] a[data-testid="stSidebarNavLink"][aria-current="page"]::before {
        background-color: #ED8C00 !important;
        box-shadow: 0 0 6px #ED8C00;
        width: 6.5px;
        height: 6.5px;
    }
    html body section[data-testid="stSidebar"] a[data-testid="stSidebarNavLink"][aria-current="page"] span {
        color: #FFFFFF !important;
        font-weight: 700 !important;
    }

    /* Expanders na Sidebar */
    html body section[data-testid="stSidebar"] details[data-testid="stExpander"] {
        background-color: rgba(255, 255, 255, 0.05) !important;
        border: 1px solid rgba(216, 212, 215, 0.18) !important;
        border-radius: 10px !important;
        margin-bottom: 10px !important;
    }
    html body section[data-testid="stSidebar"] details[data-testid="stExpander"] summary {
        display: flex !important;
        align-items: center !important;
        gap: 8px !important;
        padding: 8px 12px !important;
    }

    /* Inputs e Radios na Sidebar */
    html body section[data-testid="stSidebar"] div[data-baseweb="input"],
    html body section[data-testid="stSidebar"] div[data-baseweb="base-input"] {
        background-color: #FFFFFF !important;
        border: 1px solid #D8D4D7 !important;
        border-radius: 10px !important;
    }
    html body section[data-testid="stSidebar"] input {
        background-color: #FFFFFF !important;
        color: #545860 !important;
        -webkit-text-fill-color: #545860 !important;
        font-weight: 700 !important;
    }
    html body section[data-testid="stSidebar"] code {
        background-color: rgba(237, 140, 0, 0.20) !important;
        color: #FFFFFF !important;
        font-weight: 700 !important;
        padding: 3px 9px !important;
        border-radius: 8px !important;
        border: 1px solid #ED8C00 !important;
    }
    html body section[data-testid="stSidebar"] div[data-baseweb="radio"] label {
        background-color: rgba(255, 255, 255, 0.05) !important;
        padding: 9px 12px !important;
        border-radius: 10px !important;
        margin-bottom: 6px !important;
        border: 1px solid rgba(216, 212, 215, 0.14) !important;
    }

    /* Botão Sair / Secundário na Sidebar em Vermelho S.I.N. (#C20019) */
    html body section[data-testid="stSidebar"] button {
        background-color: #C20019 !important;
        color: #FFFFFF !important;
        border: none !important;
        border-radius: 10px !important;
        font-weight: 700 !important;
        box-shadow: 0 3px 10px rgba(194, 0, 25, 0.28) !important;
    }
    html body section[data-testid="stSidebar"] button:hover {
        background-color: #9E0014 !important;
    }

    /* =========================================================================
       CABEÇALHO EXECUTIVO COM PADRONAGEM GEOMÉTRICA S.I.N.
       ========================================================================= */
    .sin-header-card {
        background: #FFFFFF !important;
        border-radius: 16px !important;
        padding: 22px 28px !important;
        margin-bottom: 16px !important;
        box-shadow: 0 8px 28px rgba(84, 88, 96, 0.07) !important;
        border: 1px solid #D8D4D7 !important;
        border-top: 4px solid #ED8C00 !important;
        border-bottom: 1px solid #D8D4D7 !important;
        position: relative;
        overflow: hidden;
    }
    .sin-header-pattern {
        position: absolute;
        top: 0;
        right: 0;
        bottom: 0;
        width: 250px;
        opacity: 0.13;
        pointer-events: none;
        background-image: url("__SIN_HEADER_PATTERN_DATA_URI__");
        background-size: 190px auto;
        background-position: right center;
        background-repeat: repeat;
    }
    .sin-header-flex {
        display: flex;
        align-items: center;
        justify-content: space-between;
        gap: 24px;
        position: relative;
        z-index: 1;
    }
    .sin-header-text {
        flex: 1 1 auto;
        min-width: 0;
    }
    .sin-header-logo {
        flex-shrink: 0;
        padding: 4px 6px;
    }
    @media (max-width: 768px) {
        .sin-header-flex {
            flex-wrap: wrap;
        }
    }
    .sin-badge {
        display: inline-flex;
        align-items: center;
        gap: 6px;
        background-color: rgba(237, 140, 0, 0.10);
        color: #B86B00;
        border: 1px solid rgba(237, 140, 0, 0.45);
        font-size: 11px;
        font-weight: 700;
        letter-spacing: 0.8px;
        padding: 4px 12px;
        border-radius: 999px;
        text-transform: uppercase;
        margin-bottom: 10px;
    }
    .sin-title {
        color: #545860 !important;
        font-size: 24px !important;
        font-weight: 800 !important;
        margin: 0 !important;
        line-height: 1.25 !important;
    }
    .sin-subtitle {
        color: #6E737D !important;
        font-size: 14px !important;
        margin: 6px 0 0 0 !important;
        line-height: 1.45 !important;
    }

    /* =========================================================================
       CARDS, PILLS E BLOCOS DE ETAPA NO TEMA CLARO S.I.N.
       (Substitui os containers escuros de Provisão, Extratos e Baixa)
       ========================================================================= */
    .sin-card {
        background: #FFFFFF !important;
        border: 1px solid #D8D4D7 !important;
        border-top: 4px solid #00629D !important;
        border-radius: 14px !important;
        padding: 20px 24px !important;
        margin-bottom: 16px !important;
        box-shadow: 0 4px 16px rgba(84, 88, 96, 0.05) !important;
        color: #545860 !important;
    }
    .sin-card.orange {
        border-top-color: #ED8C00 !important;
    }
    .sin-card-header {
        display: flex;
        align-items: center;
        justify-content: space-between;
        flex-wrap: wrap;
        gap: 12px;
        margin-bottom: 10px;
    }
    .sin-step-badge {
        display: inline-flex;
        align-items: center;
        justify-content: center;
        width: 26px;
        height: 26px;
        border-radius: 50%;
        background-color: #00629D;
        color: #FFFFFF !important;
        font-size: 13px;
        font-weight: 800;
        margin-right: 8px;
        box-shadow: 0 0 0 3px rgba(0, 98, 157, 0.14);
    }
    .sin-pill {
        display: inline-flex;
        align-items: center;
        padding: 3px 10px;
        border-radius: 999px;
        font-size: 11.5px;
        font-weight: 700;
    }
    .sin-pill.green {
        background-color: rgba(30, 142, 62, 0.10);
        color: #1E8E3E !important;
        border: 1px solid rgba(30, 142, 62, 0.35);
    }
    .sin-pill.blue {
        background-color: rgba(0, 98, 157, 0.10);
        color: #00629D !important;
        border: 1px solid rgba(0, 98, 157, 0.35);
    }
    .sin-pill.orange {
        background-color: rgba(237, 140, 0, 0.12);
        color: #B86B00 !important;
        border: 1px solid rgba(237, 140, 0, 0.40);
    }

    /* =========================================================================
       STEPPER HORIZONTAL (AZUL S.I.N. #00629D / LARANJA #ED8C00)
       ========================================================================= */
    .sin-stepper-card {
        background: #FFFFFF;
        border: 1px solid #D8D4D7;
        border-radius: 14px;
        padding: 13px 22px;
        margin-bottom: 18px;
        box-shadow: 0 3px 12px rgba(84, 88, 96, 0.04);
        display: flex;
        align-items: center;
        justify-content: space-between;
        flex-wrap: wrap;
        gap: 10px;
    }
    .sin-step-item {
        display: flex;
        align-items: center;
        gap: 10px;
    }
    .sin-step-circle {
        width: 28px;
        height: 28px;
        border-radius: 50%;
        background-color: #00629D;
        color: #FFFFFF !important;
        font-weight: 800;
        font-size: 12px;
        display: flex;
        align-items: center;
        justify-content: center;
        box-shadow: 0 0 0 4px rgba(0, 98, 157, 0.14);
    }
    .sin-step-circle.orange {
        background-color: #ED8C00;
        box-shadow: 0 0 0 4px rgba(237, 140, 0, 0.16);
    }
    .sin-step-label {
        font-size: 12px;
        font-weight: 700;
        color: #00629D;
    }
    .sin-step-label.orange {
        color: #B86B00;
    }
    .sin-step-line {
        flex: 1;
        min-width: 20px;
        height: 2px;
        background-color: #D8D4D7;
    }

    /* =========================================================================
       FORMULÁRIOS, INPUTS, EXPANDERS E UPLOADERS SEM SOBREPOSIÇÃO
       ========================================================================= */
    html body div[data-testid="stForm"],
    html body .sin-login-box {
        background: #FFFFFF !important;
        border-radius: 16px !important;
        padding: 26px 28px 22px 28px !important;
        box-shadow: 0 10px 30px rgba(84, 88, 96, 0.09) !important;
        border: 1px solid #D8D4D7 !important;
        border-top: 4px solid #ED8C00 !important;
        margin-bottom: 16px !important;
    }

    html body details[data-testid="stExpander"] {
        background-color: #FFFFFF !important;
        border: 1px solid #D8D4D7 !important;
        border-radius: 12px !important;
        box-shadow: 0 3px 12px rgba(84, 88, 96, 0.04) !important;
    }
    html body details[data-testid="stExpander"] summary {
        display: flex !important;
        align-items: center !important;
        gap: 10px !important;
        padding: 10px 14px !important;
    }

    /* Inputs e botão de visualizar senha (olho) */
    html body div[data-baseweb="input"],
    html body div[data-baseweb="base-input"],
    html body div[data-baseweb="select"] > div {
        background-color: #F7F8FA !important;
        border: 1px solid #D8D4D7 !important;
        border-radius: 10px !important;
    }
    html body div[data-baseweb="input"] input,
    html body div[data-baseweb="base-input"] input {
        color: #545860 !important;
        -webkit-text-fill-color: #545860 !important;
    }
    html body div[data-baseweb="input"]:focus-within,
    html body div[data-baseweb="base-input"]:focus-within {
        border-color: #ED8C00 !important;
        background-color: #FFFFFF !important;
        box-shadow: 0 0 0 3px rgba(237, 140, 0, 0.16) !important;
    }
    html body div[data-baseweb="input"] button {
        background: transparent !important;
        border: none !important;
        box-shadow: none !important;
        color: #545860 !important;
        padding: 0 8px !important;
        min-width: 34px !important;
    }
    html body div[data-baseweb="input"] button:hover {
        color: #ED8C00 !important;
    }

    /* =========================================================================
       CARDS DE KPIs EXECUTIVOS
       ========================================================================= */
    .sin-kpi-grid {
        display: grid;
        grid-template-columns: repeat(auto-fit, minmax(210px, 1fr));
        gap: 16px;
        margin: 16px 0 22px 0;
    }
    .sin-kpi {
        background: #FFFFFF;
        border-radius: 14px;
        padding: 18px 22px;
        border: 1px solid #D8D4D7;
        border-top: 4px solid #00629D;
        box-shadow: 0 4px 16px rgba(84, 88, 96, 0.05);
    }
    .sin-kpi.gold  { border-top-color: #ED8C00; }
    .sin-kpi.red   { border-top-color: #C20019; }
    .sin-kpi.blue  { border-top-color: #00629D; }
    .sin-kpi.green { border-top-color: #1E8E3E; }
    .sin-kpi-label {
        font-size: 11px;
        font-weight: 700;
        color: #6E737D;
        text-transform: uppercase;
        letter-spacing: 0.6px;
    }
    .sin-kpi-value {
        font-size: 23px;
        font-weight: 800;
        color: #545860;
        margin-top: 6px;
    }

    /* =========================================================================
       BOTÕES PRINCIPAIS EM LARANJA S.I.N. (#ED8C00) E SECUNDÁRIOS EM AZUL (#00629D)
       ========================================================================= */
    html body div.stDownloadButton > button,
    html body div[data-testid="stFormSubmitButton"] > button,
    html body div.stButton > button[kind="primary"] {
        background: linear-gradient(180deg, #F5960A 0%, #ED8C00 100%) !important;
        color: #FFFFFF !important;
        font-weight: 700 !important;
        font-size: 15px !important;
        padding: 12px 24px !important;
        border-radius: 12px !important;
        border: none !important;
        box-shadow: 0 5px 15px rgba(237, 140, 0, 0.30) !important;
        transition: all 0.2s ease !important;
        width: 100% !important;
    }
    html body div.stDownloadButton > button:hover,
    html body div[data-testid="stFormSubmitButton"] > button:hover,
    html body div.stButton > button[kind="primary"]:hover {
        background: linear-gradient(180deg, #ED8C00 0%, #D47B00 100%) !important;
        box-shadow: 0 7px 20px rgba(237, 140, 0, 0.38) !important;
    }

    html body [data-testid="stMain"] div.stButton > button[kind="secondary"] {
        background-color: #FFFFFF !important;
        color: #00629D !important;
        border: 1px solid #00629D !important;
        border-radius: 10px !important;
        font-weight: 700 !important;
        transition: all 0.2s ease !important;
    }
    html body [data-testid="stMain"] div.stButton > button[kind="secondary"]:hover {
        background-color: rgba(0, 98, 157, 0.08) !important;
    }

    /* Dropzone de Upload */
    html body section[data-testid="stFileUploader"] {
        background-color: #FFFFFF !important;
        border: 1.5px dashed #D8D4D7 !important;
        border-top: 4px solid #00629D !important;
        border-radius: 14px !important;
        padding: 16px !important;
        box-shadow: 0 4px 14px rgba(84, 88, 96, 0.04) !important;
    }
    html body section[data-testid="stFileUploader"] button {
        background-color: #F3F5F8 !important;
        color: #00629D !important;
        border: 1px solid #00629D !important;
        border-radius: 10px !important;
        font-weight: 700 !important;
    }

    /* Abas (Tabs) */
    html body button[data-baseweb="tab"][aria-selected="true"] {
        color: #545860 !important;
        font-weight: 800 !important;
    }
    html body div[data-baseweb="tab-highlight"] {
        background-color: #ED8C00 !important;
        height: 3px !important;
    }

    /* Tabelas */
    html body div[data-testid="stDataFrame"] {
        border: 1px solid #D8D4D7 !important;
        border-radius: 12px !important;
        overflow: hidden !important;
        background-color: #FFFFFF !important;
    }

    /* Corrige quebra de linha nos labels dos uploaders e checkboxes em colunas */
    html body [data-testid="column"],
    html body [data-testid="stColumn"] {
        min-width: 0 !important;
    }
    html body [data-testid="stWidgetLabel"],
    html body [data-testid="stWidgetLabel"] p,
    html body [data-testid="stWidgetLabel"] label,
    html body section[data-testid="stFileUploader"] label {
        white-space: normal !important;
        overflow-wrap: break-word !important;
        word-break: break-word !important;
        max-width: 100% !important;
        min-width: 0 !important;
        line-height: 1.35 !important;
    }

    /* Mantém os quadros de Upload alinhados mesmo quando um rótulo tem 2 linhas e o vizinho 1 */
    html body section[data-testid="stFileUploader"] [data-testid="stWidgetLabel"] {
        min-height: 2.9em;
        display: flex;
        align-items: flex-end;
    }

    /* Evita corte com "..." no checkbox da Coluna 3 */
    html body [data-testid="stCheckbox"] label p {
        white-space: normal !important;
        overflow: visible !important;
        text-overflow: unset !important;
        line-height: 1.35 !important;
    }

    /* Rodapé Institucional e Base das Páginas em Vermelho S.I.N. (#C20019) */
    html body .stApp,
    html body [data-testid="stAppViewContainer"] {
        border-bottom: 5px solid #C20019 !important;
    }

    .sin-footer {
        margin-top: 40px !important;
        padding: 14px 22px !important;
        background: linear-gradient(90deg, #C20019 0%, #9E0014 100%) !important;
        border-top: 3px solid #8E0012 !important;
        border-radius: 12px !important;
        text-align: center !important;
        color: #FFFFFF !important;
        font-size: 12.5px !important;
        font-weight: 700 !important;
        letter-spacing: 0.4px !important;
        box-shadow: 0 6px 18px rgba(194, 0, 25, 0.22) !important;
    }
</style>
"""


def aplicar_tema_sin():
    css = SIN_CSS.replace(
        "__SIN_HEADER_PATTERN_DATA_URI__",
        "data:image/png;base64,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",
    )
    st.markdown(css, unsafe_allow_html=True)


def preparar_html_embutido_sin(html: str) -> str:
    """Aplica o padrão visual S.I.N. a telas HTML exibidas dentro do portal."""
    estilo = """
    <style id="sin-embedded-theme">
        :root {
            color-scheme: light !important;
            --blue: #00629D !important;
            --orange: #ED8C00 !important;
            --red: #C20019 !important;
            --bg: #FFFFFF !important;
            --ink: #545860 !important;
            --mute: #6E737D !important;
            --line: #D8D4D7 !important;
            --soft: #F3F5F8 !important;
            --acc: #00629D !important;
            --ok: #15803D !important;
            --bad: #C20019 !important;
            --warn: #ED8C00 !important;
            --panel: #FFFFFF !important;
        }
        html, body {
            background: #F3F5F8 !important;
            color: #545860 !important;
        }
        body, input, select, textarea, button {
            font-family: 'Aller', 'Trebuchet MS', 'Segoe UI', sans-serif !important;
        }
        header.brand, header.top, .stripe, .bar {
            display: none !important;
        }
        .wrap {
            width: 100% !important;
            max-width: none !important;
            padding: 18px 20px 12px !important;
            box-sizing: border-box !important;
        }
    </style>
    """
    if "</head>" in html:
        return html.replace("</head>", estilo + "</head>", 1)
    return estilo + html


def renderizar_logo_sidebar(altura_px: int = 44):
    logo_branco = obter_logo_sin_html(altura_px=altura_px, variante="branco")
    st.markdown(
        '<div style="padding: 10px 6px 16px 6px; margin-bottom: 12px; border-bottom: 1px solid rgba(216, 212, 215, 0.16);">'
        f"{logo_branco}"
        '<div style="margin-top: 12px; font-size: 10px; font-weight: 700; letter-spacing: 1.3px; color: #D8D4D7; text-transform: uppercase;">'
        'SOLUÇÕES <span style="color:#ED8C00;">•</span> INOVAÇÕES <span style="color:#ED8C00;">•</span> NOVOS SORRISOS'
        "</div>"
        "</div>",
        unsafe_allow_html=True,
    )


def renderizar_stepper_sin(etapas: list[str] | None = None, etapa_ativa: int = 1):
    if not etapas:
        etapas = [
            "1. Upload das Bases",
            "2. Cruzamento & Trava",
            "3. Conferência",
            "4. Gerar Robô SAP (.VBS)",
        ]
    partes = ['<div class="sin-stepper-card">']
    for i, nome in enumerate(etapas, start=1):
        cls_extra = " orange" if i == etapa_ativa else ""
        partes.append(
            f'<div class="sin-step-item">'
            f'<div class="sin-step-circle{cls_extra}">{i}</div>'
            f'<div class="sin-step-label{cls_extra}">{nome}</div>'
            f"</div>"
        )
        if i < len(etapas):
            partes.append('<div class="sin-step-line"></div>')
    partes.append("</div>")
    st.markdown("".join(partes), unsafe_allow_html=True)


def renderizar_cabecalho_sin(
    titulo: str = "S.I.N. Portal • Automação Contas a Receber",
    subtitulo: str = "Conciliação e conferência financeira corporativa",
    badge: str = "S.I.N. Implant System • Contas a Receber",
    mostrar_stepper: bool = True,
    etapas: list[str] | None = None,
    etapa_ativa: int = 1,
):
    logo_colorido = obter_logo_sin_html(altura_px=54, variante="colorido")
    html = "\n".join(
        [
            '<div class="sin-header-card">',
            '<div class="sin-header-pattern"></div>',
            '<div class="sin-header-flex">',
            '<div class="sin-header-text">',
            f'<span class="sin-badge">{badge}</span>',
            f'<h1 class="sin-title">{titulo}</h1>',
            f'<p class="sin-subtitle">{subtitulo}</p>',
            "</div>",
            f'<div class="sin-header-logo">{logo_colorido}</div>',
            "</div>",
            "</div>",
        ]
    )
    st.markdown(html, unsafe_allow_html=True)
    if mostrar_stepper:
        renderizar_stepper_sin(etapas=etapas, etapa_ativa=etapa_ativa)


def renderizar_titulo_secao_sin(
    titulo: str,
    numero: int | str | None = None,
    subtitulo: str | None = None,
    pill_texto: str | None = None,
    pill_cor: str = "green",
):
    """Renderiza título de seção padronizado em Azul S.I.N. (#00629D) com badge numérico e pill opcionais."""
    badge_num = f'<span class="sin-step-badge">{numero}</span>' if numero is not None else ""
    pill_html = f'<span class="sin-pill {pill_cor}">{pill_texto}</span>' if pill_texto else ""
    sub_html = (
        f'<p style="color:#6E737D; font-size:13.5px; margin:4px 0 12px 0;">{subtitulo}</p>'
        if subtitulo
        else ""
    )
    st.markdown(
        f'<div style="display:flex; align-items:center; gap:10px; flex-wrap:wrap; margin:8px 0 4px 0;">'
        f'<h3 class="sin-section-title" style="margin:0; font-size:18px; display:flex; align-items:center;">'
        f"{badge_num}{titulo}</h3>{pill_html}</div>{sub_html}",
        unsafe_allow_html=True,
    )


def renderizar_rodape_sin(
    texto: str = "S.I.N. Implant System • Soluções • Inovações • Novos Sorrisos",
):
    st.markdown(f'<div class="sin-footer">{texto}</div>', unsafe_allow_html=True)