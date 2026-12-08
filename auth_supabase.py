import os
import hmac
import hashlib
from datetime import datetime, timezone

import requests
import streamlit as st
from tema_sin import aplicar_tema_sin, obter_logo_sin_html, renderizar_logo_sidebar

LOGO_SIN = "s.i.n.-logo-rgb-colorido.png"


@st.cache_resource
def _cofre_ram_fallback() -> dict:
    """Fallback em RAM caso o app rode localmente sem [supabase] configurado."""
    return {}


def _gerar_hash_senha(senha: str, salt_hex: str | None = None) -> tuple[str, str]:
    salt = salt_hex or os.urandom(16).hex()
    digest = hashlib.sha256(f"{salt}:{senha}".encode("utf-8")).hexdigest()
    return salt, digest


def _obter_config_supabase() -> tuple[str, str] | None:
    try:
        if "supabase" in st.secrets:
            url = str(st.secrets["supabase"].get("url", "")).strip().rstrip("/")
            key = str(st.secrets["supabase"].get("key", "")).strip()
            if url and key:
                return url, key
    except Exception:
        pass
    return None


def _headers_supabase(key: str) -> dict:
    return {
        "apikey": key,
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json",
        "Prefer": "return=representation",
    }


def buscar_usuario_supabase(usuario: str) -> dict | None:
    cfg = _obter_config_supabase()
    if not cfg:
        return _cofre_ram_fallback().get(usuario)

    url, key = cfg
    endpoint = f"{url}/rest/v1/usuarios_fb75"
    resp = requests.get(
        endpoint,
        headers=_headers_supabase(key),
        params={"usuario": f"eq.{usuario}", "select": "usuario,salt,senha_hash"},
        timeout=10,
    )
    resp.raise_for_status()
    dados = resp.json()
    return dados[0] if dados else None


def salvar_senha_supabase(usuario: str, salt: str, senha_hash: str) -> None:
    cfg = _obter_config_supabase()
    if not cfg:
        _cofre_ram_fallback()[usuario] = {
            "usuario": usuario,
            "salt": salt,
            "senha_hash": senha_hash,
        }
        return

    url, key = cfg
    endpoint = f"{url}/rest/v1/usuarios_fb75"
    headers = _headers_supabase(key)
    headers["Prefer"] = "resolution=merge-duplicates,return=representation"
    payload = {
        "usuario": usuario,
        "salt": salt,
        "senha_hash": senha_hash,
        "atualizado_em": datetime.now(timezone.utc).isoformat(),
    }
    resp = requests.post(
        endpoint,
        headers=headers,
        params={"on_conflict": "usuario"},
        json=payload,
        timeout=10,
    )
    resp.raise_for_status()


def _blindar_icones_streamlit() -> None:
    """Restaura a fonte Material Symbols dos ícones nativos do Streamlit (olho da senha, expanders, upload, sidebar)."""
    st.markdown(
        """
        <style>
            html body .stApp [data-testid="stIconMaterial"],
            html body [data-testid="stSidebar"] [data-testid="stIconMaterial"],
            html body [data-testid="stExpander"] [data-testid="stIconMaterial"],
            html body [data-testid="stExpanderToggleIcon"] span,
            html body [data-testid="stFileUploader"] [data-testid="stIconMaterial"],
            html body [data-baseweb="input"] button span,
            html body [data-baseweb="input"] [role="button"] span,
            html body [data-testid="stSidebarCollapseButton"] span,
            html body [data-testid="collapsedControl"] span,
            html body .material-symbols-rounded,
            html body .material-symbols-outlined,
            html body .material-icons {
                font-family: "Material Symbols Rounded", "Material Symbols Outlined", "Material Icons" !important;
                font-weight: normal !important;
                font-style: normal !important;
                letter-spacing: normal !important;
                text-transform: none !important;
                white-space: nowrap !important;
                font-feature-settings: "liga" 1 !important;
                -webkit-font-feature-settings: "liga" 1 !important;
                -webkit-font-smoothing: antialiased !important;
            }
        </style>
        """,
        unsafe_allow_html=True,
    )


def _injetar_estilo_portal_login() -> None:
    aplicar_tema_sin()
    _blindar_icones_streamlit()
    st.markdown(
        """
        <style>
            html body section[data-testid="stSidebar"],
            html body [data-testid="stSidebarCollapsedControl"] {
                display: none !important;
            }

            html body .block-container {
                max-width: 1180px !important;
                padding-top: 2.2rem !important;
                padding-bottom: 2rem !important;
            }

            .sin-portal-hero {
                background: radial-gradient(circle at 22% 86%, rgba(237, 140, 0, 0.22) 0%, transparent 48%),
                            radial-gradient(circle at 18% 14%, rgba(0, 98, 157, 0.34) 0%, transparent 52%),
                            linear-gradient(160deg, #262B35 0%, #1B1E26 100%);
                border-radius: 18px;
                border-top: 4px solid #ED8C00;
                border-left: 1px solid rgba(216, 212, 215, 0.14);
                border-right: 1px solid rgba(216, 212, 215, 0.14);
                border-bottom: 1px solid rgba(216, 212, 215, 0.14);
                padding: 38px 36px 30px 36px;
                color: #FFFFFF;
                box-shadow: 0 14px 36px rgba(25, 28, 35, 0.18);
                position: relative;
                overflow: hidden;
            }

            .sin-portal-acronimo {
                margin-top: 16px;
                font-size: 11px;
                font-weight: 700;
                letter-spacing: 2px;
                color: #D8D4D7;
                text-transform: uppercase;
            }

            .sin-portal-titulo {
                margin: 26px 0 8px 0;
                font-size: 30px;
                font-weight: 800;
                color: #FFFFFF !important;
                line-height: 1.2;
            }

            .sin-portal-desc {
                margin: 0 0 26px 0;
                font-size: 14px;
                color: #D8D4D7 !important;
                line-height: 1.5;
            }

            .sin-portal-feature {
                display: flex;
                align-items: center;
                gap: 14px;
                background: rgba(255, 255, 255, 0.05);
                border: 1px solid rgba(216, 212, 215, 0.14);
                border-radius: 12px;
                padding: 13px 16px;
                margin-bottom: 12px;
            }

            .sin-portal-icon {
                width: 38px;
                height: 38px;
                min-width: 38px;
                border-radius: 10px;
                background: rgba(237, 140, 0, 0.16);
                border: 1px solid rgba(237, 140, 0, 0.42);
                display: flex;
                align-items: center;
                justify-content: center;
                font-size: 17px;
            }

            .sin-portal-feat-title {
                font-size: 14px;
                font-weight: 700;
                color: #FFFFFF !important;
                margin: 0;
            }

            .sin-portal-feat-sub {
                font-size: 12px;
                color: #D8D4D7 !important;
                margin: 2px 0 0 0;
            }

            .sin-portal-copy {
                margin-top: 26px;
                padding-top: 14px;
                border-top: 1px solid rgba(216, 212, 215, 0.14);
                font-size: 11px;
                color: #9DA2AE !important;
            }

            .sin-portal-info-card {
                background: #FFFFFF;
                border-radius: 16px;
                border: 1px solid #D8D4D7;
                border-top: 4px solid #ED8C00;
                padding: 18px 24px;
                margin-bottom: 16px;
                box-shadow: 0 8px 24px rgba(84, 88, 96, 0.07);
                display: flex;
                align-items: center;
                gap: 14px;
            }

            .sin-portal-info-badge {
                width: 42px;
                height: 42px;
                min-width: 42px;
                border-radius: 50%;
                background: rgba(237, 140, 0, 0.12);
                border: 1px solid rgba(237, 140, 0, 0.35);
                display: flex;
                align-items: center;
                justify-content: center;
                font-size: 18px;
            }

            .sin-portal-welcome {
                text-align: center;
                margin-bottom: 14px;
            }

            .sin-portal-welcome h2 {
                margin: 0;
                font-size: 24px;
                font-weight: 800;
                color: #545860 !important;
            }

            .sin-portal-welcome p {
                margin: 4px 0 0 0;
                font-size: 13px;
                color: #6E737D !important;
            }

            .sin-mini-stepper {
                display: flex;
                align-items: center;
                justify-content: center;
                gap: 10px;
                margin-bottom: 16px;
            }
            .sin-mini-step {
                width: 28px;
                height: 28px;
                border-radius: 50%;
                background: #00629D;
                color: #FFFFFF !important;
                font-weight: 800;
                font-size: 12px;
                display: flex;
                align-items: center;
                justify-content: center;
                box-shadow: 0 0 0 4px rgba(0, 98, 157, 0.14);
            }
            .sin-mini-step.inactive {
                background: #D8D4D7;
                color: #545860 !important;
                box-shadow: none;
            }
            .sin-mini-line {
                width: 36px;
                height: 2px;
                background: #D8D4D7;
            }
        </style>
        """,
        unsafe_allow_html=True,
    )


def _renderizar_painel_esquerdo_portal() -> None:
    logo_branco = obter_logo_sin_html(altura_px=52, variante="branco")
    html = "\n".join(
        [
            '<div class="sin-portal-hero">',
            f"{logo_branco}",
            '<div class="sin-portal-acronimo">',
            'SOLUÇÕES <span style="color:#ED8C00;">•</span> INOVAÇÕES <span style="color:#ED8C00;">•</span> NOVOS SORRISOS',
            "</div>",
            '<h1 class="sin-portal-titulo">S.I.N. Portal • CAR</h1>',
            '<p class="sin-portal-desc">Conciliação de adquirentes, conferência de parcelas e geração de scripts SAP ECC num só lugar, com segurança.</p>',
            '<div class="sin-portal-feature">',
            '<div class="sin-portal-icon">🛡️</div>',
            "<div>",
            '<p class="sin-portal-feat-title">Acesso seguro</p>',
            '<p class="sin-portal-feat-sub">Autenticação corporativa e senha criptografada via Supabase</p>',
            "</div>",
            "</div>",
            '<div class="sin-portal-feature">',
            '<div class="sin-portal-icon">💳</div>',
            "<div>",
            '<p class="sin-portal-feat-title">Conciliação e Baixas FB75</p>',
            '<p class="sin-portal-feat-sub">Cruzamento Dados_Adquirentes (.xlsm) × Extrato Operadora (.csv)</p>',
            "</div>",
            "</div>",
            '<div class="sin-portal-feature">',
            '<div class="sin-portal-icon">⚡</div>',
            "<div>",
            '<p class="sin-portal-feat-title">Automação SAP ECC (.VBS)</p>',
            '<p class="sin-portal-feat-sub">Validação com trava de semáforo verde e log de auditoria</p>',
            "</div>",
            "</div>",
            '<div class="sin-portal-copy">© 2026 S.I.N. Implant System • Departamento Financeiro / Contas a Receber</div>',
            "</div>",
        ]
    )
    st.markdown(html, unsafe_allow_html=True)


def verificar_autenticacao() -> bool:
    chaves_ok = ("autenticado", "authenticated", "logged_in", "logado", "auth_ok")
    if any(bool(st.session_state.get(k)) for k in chaves_ok):
        aplicar_tema_sin()
        _blindar_icones_streamlit()
        return True

    try:
        has_auth_dict = "auth" in st.secrets and hasattr(st.secrets["auth"], "items")
    except Exception:
        aplicar_tema_sin()
        _blindar_icones_streamlit()
        return True

    if not has_auth_dict:
        aplicar_tema_sin()
        _blindar_icones_streamlit()
        return True

    auth_map = {str(k).strip().lower(): str(v).strip() for k, v in st.secrets["auth"].items()}

    _injetar_estilo_portal_login()
    c_esq, c_dir = st.columns([1.15, 1.0], gap="large")

    with c_esq:
        _renderizar_painel_esquerdo_portal()

    with c_dir:
        usuario_pendente = st.session_state.get("primeiro_acesso_usuario")

        st.markdown(
            """
            <div class="sin-portal-info-card">
                <div class="sin-portal-info-badge">👤</div>
                <div>
                    <div style="font-size:15px; font-weight:800; color:#545860;">Primeiro acesso ao portal?</div>
                    <div style="font-size:12.5px; color:#6E737D; margin-top:2px;">
                        Informe seu usuário autorizado com o campo <strong>Senha</strong> em branco para cadastrar sua senha permanente.
                    </div>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        if usuario_pendente:
            with st.form("form_criar_senha_supabase"):
                st.markdown(
                    """
                    <div class="sin-portal-welcome">
                        <h2>Criar Senha</h2>
                        <p>Defina sua senha permanente para acessar o Portal S.I.N.</p>
                    </div>
                    <div class="sin-mini-stepper">
                        <div class="sin-mini-step">✓</div>
                        <div class="sin-mini-line"></div>
                        <div class="sin-mini-step">2</div>
                        <div class="sin-mini-line"></div>
                        <div class="sin-mini-step inactive">3</div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
                st.info(f"Usuário autorizado: **{usuario_pendente}**")
                nova_senha = st.text_input("Nova senha (mínimo 6 caracteres)", type="password")
                confirma_senha = st.text_input("Confirmar nova senha", type="password")
                c1, c2 = st.columns(2)
                salvar = c1.form_submit_button("Salvar e Entrar", use_container_width=True)
                voltar = c2.form_submit_button("Voltar", use_container_width=True)

                if voltar:
                    st.session_state.pop("primeiro_acesso_usuario", None)
                    st.rerun()

                if salvar:
                    s1 = nova_senha.strip()
                    s2 = confirma_senha.strip()
                    if len(s1) < 6:
                        st.error("A senha deve ter pelo menos 6 caracteres.")
                    elif not hmac.compare_digest(s1, s2):
                        st.error("As senhas não conferem.")
                    else:
                        try:
                            salt, digest = _gerar_hash_senha(s1)
                            salvar_senha_supabase(usuario_pendente, salt, digest)
                            st.session_state.pop("primeiro_acesso_usuario", None)
                            st.session_state["autenticado"] = True
                            st.session_state["authenticated"] = True
                            st.session_state["usuario_logado"] = usuario_pendente
                            st.rerun()
                        except Exception as exc:
                            st.error(f"Erro ao gravar senha no Supabase: {exc}")
            return False

        with st.form("form_login_supabase"):
            st.markdown(
                """
                <div class="sin-portal-welcome">
                    <h2>Bem-vindo</h2>
                    <p>Entre com suas credenciais para acessar o portal</p>
                </div>
                """,
                unsafe_allow_html=True,
            )
            usuario = st.text_input("Usuário", placeholder="ex: tnieva")
            senha = st.text_input(
                "Senha",
                type="password",
                placeholder="Digite sua senha (vazio no 1º acesso)",
            )
            entrar = st.form_submit_button("Entrar no Portal SAP", use_container_width=True)

            if entrar:
                u_lower = usuario.strip().lower()
                s_clean = senha.strip()

                if u_lower not in auth_map:
                    st.error("Usuário não autorizado no TOML.")
                    return False

                senha_toml = auth_map[u_lower]

                if senha_toml:
                    if hmac.compare_digest(s_clean, senha_toml) or hmac.compare_digest(senha, senha_toml):
                        st.session_state["autenticado"] = True
                        st.session_state["authenticated"] = True
                        st.session_state["usuario_logado"] = u_lower
                        st.rerun()
                    else:
                        st.error("Usuário ou senha inválidos.")
                    return False

                try:
                    reg = buscar_usuario_supabase(u_lower)
                except Exception as exc:
                    st.error(f"Erro ao consultar Supabase: {exc}")
                    return False

                if not reg:
                    st.session_state["primeiro_acesso_usuario"] = u_lower
                    st.rerun()
                else:
                    if not s_clean:
                        st.warning("Este usuário já possui senha cadastrada. Informe sua senha.")
                        return False
                    _, digest_tentativa = _gerar_hash_senha(s_clean, reg["salt"])
                    if hmac.compare_digest(digest_tentativa, reg["senha_hash"]):
                        st.session_state["autenticado"] = True
                        st.session_state["authenticated"] = True
                        st.session_state["usuario_logado"] = u_lower
                        st.rerun()
                    else:
                        st.error("Senha incorreta.")
    return False


def renderizar_controle_usuario_sidebar() -> None:
    u = st.session_state.get("usuario_logado")
    if not u:
        return

    _blindar_icones_streamlit()
    with st.sidebar:
        st.markdown(f"**Usuário:** `{u}`")
        with st.expander("Alterar minha senha"):
            with st.form("form_alterar_senha_sidebar"):
                nova = st.text_input("Nova senha", type="password", key="sb_nova_senha")
                conf = st.text_input("Confirmar senha", type="password", key="sb_conf_senha")
                if st.form_submit_button("Atualizar Senha", use_container_width=True):
                    if len(nova.strip()) < 6:
                        st.error("Mínimo de 6 caracteres.")
                    elif not hmac.compare_digest(nova.strip(), conf.strip()):
                        st.error("As senhas não conferem.")
                    else:
                        try:
                            salt, digest = _gerar_hash_senha(nova.strip())
                            salvar_senha_supabase(u, salt, digest)
                            st.success("Senha atualizada no Supabase!")
                        except Exception as exc:
                            st.error(f"Falha ao atualizar: {exc}")

        if st.button("Sair / Limpar Sessão", use_container_width=True):
            st.session_state.clear()
            st.rerun()