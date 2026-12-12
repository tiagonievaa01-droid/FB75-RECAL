"""Autenticação interna do portal FB75-RECAL.

Cadastro controlado por lista de e-mails autorizados em st.secrets e persistência
somente no Supabase. Não há fallback permissivo em memória.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import os
import re
import time
from datetime import datetime, timezone
from typing import Any

import requests
import streamlit as st

from tema_sin import aplicar_tema_sin, obter_logo_sin_html


_AUTH_VERSION = "email-pbkdf2-v1"
_PBKDF2_ITERATIONS = 600_000
_MIN_PASSWORD_LENGTH = 12
_SESSION_TTL_SECONDS = 30 * 60
_LOGIN_WINDOW_SECONDS = 15 * 60
_MAX_LOGIN_ATTEMPTS = 5
_EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")


@st.cache_resource
def _login_attempts() -> dict[str, list[float]]:
    """Contador simples por e-mail, compartilhado entre sessões deste processo."""
    return {}


def _get_auth_config() -> dict[str, Any]:
    """Lê os e-mails autorizados dos Secrets do Codespaces ou Streamlit.

    As duas fontes são combinadas para evitar que uma lista local válida seja
    ignorada quando existir um Secret de ambiente desatualizado.
    """
    emails: list[str] = []
    raw_env = os.getenv("FB75_ALLOWED_EMAILS", "").strip()
    if raw_env:
        emails.extend(item.strip().strip('"').strip("'") for item in raw_env.replace(";", ",").split(","))

    try:
        cfg = st.secrets.get("auth", {})
        raw_local = cfg.get("allowed_emails", []) if cfg else []
        if isinstance(raw_local, str):
            raw_local = [raw_local]
        if isinstance(raw_local, (list, tuple, set)):
            emails.extend(str(item).strip().strip('"').strip("'") for item in raw_local)
    except Exception:
        pass

    return {"allowed_emails": emails}


def _allowed_emails() -> set[str]:
    """Lista explícita e normalizada de e-mails autorizados pelo administrador."""
    cfg = _get_auth_config()
    raw = cfg.get("allowed_emails", [])
    if isinstance(raw, str):
        raw = [raw]
    if not isinstance(raw, (list, tuple, set)):
        return set()
    return {
        _normalizar_email(str(email))
        for email in raw
        if _EMAIL_RE.match(_normalizar_email(str(email)))
    }


def _email_autorizado(email: str) -> bool:
    """Compara e-mail informado com a lista de autorização normalizada."""
    return bool(_EMAIL_RE.match(_normalizar_email(email))) and _normalizar_email(email) in _allowed_emails()


def _diagnostico_autorizacao(email: str) -> dict[str, Any]:
    """Diagnóstico sem revelar e-mails completos ou credenciais."""
    alvo = _normalizar_email(email)
    raw_env = os.getenv("FB75_ALLOWED_EMAILS", "").strip()
    env_emails = {
        _normalizar_email(item.strip().strip('"').strip("'"))
        for item in raw_env.replace(";", ",").replace("\n", ",").split(",")
        if item.strip()
    }
    local_emails: set[str] = set()
    try:
        cfg = st.secrets.get("auth", {})
        raw_local = cfg.get("allowed_emails", []) if cfg else []
        if isinstance(raw_local, str):
            raw_local = [raw_local]
        if isinstance(raw_local, (list, tuple, set)):
            local_emails = {_normalizar_email(str(item)) for item in raw_local}
    except Exception:
        pass
    return {
        "formato_email_valido": bool(_EMAIL_RE.match(alvo)),
        "secret_codespaces_disponivel": bool(raw_env),
        "quantidade_no_secret_codespaces": len(env_emails),
        "email_encontrado_no_secret_codespaces": alvo in env_emails,
        "secrets_toml_disponivel": bool(local_emails),
        "quantidade_no_secrets_toml": len(local_emails),
        "email_encontrado_no_secrets_toml": alvo in local_emails,
        "email_encontrado_na_lista_final": alvo in _allowed_emails(),
        "modulo_auth": __file__,
    }


def _supabase_config() -> tuple[str, str] | None:
    """Obtém credenciais do ambiente seguro do Codespaces ou de Streamlit Secrets.

    Variáveis de ambiente têm prioridade para evitar depender de um arquivo
    secrets.toml no Codespaces. O arquivo local continua suportado para testes.
    """
    url_env = os.getenv("SUPABASE_URL", "").strip().rstrip("/")
    key_env = os.getenv("SUPABASE_KEY", "").strip()
    if url_env and key_env:
        return url_env, key_env

    try:
        cfg = st.secrets.get("supabase", {})
        url = str(cfg.get("url", "")).strip().rstrip("/")
        key = str(cfg.get("key", "")).strip()
        if url and key:
            return url, key
    except Exception:
        pass
    return None


def _require_supabase_config() -> tuple[str, str]:
    cfg = _supabase_config()
    if not cfg:
        raise RuntimeError(
            "O acesso está bloqueado porque a conexão com o banco de autenticação "
            "não está configurada. Solicite à TI a configuração do Supabase."
        )
    return cfg


def _supabase_headers(key: str) -> dict[str, str]:
    """Monta cabeçalhos sem tratar as novas API keys como JWT.

    As chaves novas sb_secret_ não são JWTs: devem ser enviadas apenas
    no cabeçalho apikey. Para a antiga service_role (JWT), mantemos
    Authorization: Bearer por compatibilidade.
    """
    headers = {
        "apikey": key,
        "Content-Type": "application/json",
        "Prefer": "return=representation",
    }
    if not key.startswith("sb_secret_"):
        headers["Authorization"] = f"Bearer {key}"
    return headers


def _normalizar_email(email: str) -> str:
    return (email or "").strip().lower()


def _gerar_hash_senha(senha: str, salt_hex: str | None = None) -> tuple[str, str]:
    """Retorna salt e hash PBKDF2-HMAC-SHA256, adequado para armazenamento."""
    salt = bytes.fromhex(salt_hex) if salt_hex else os.urandom(16)
    derived = hashlib.pbkdf2_hmac(
        "sha256", senha.encode("utf-8"), salt, _PBKDF2_ITERATIONS
    )
    return salt.hex(), f"pbkdf2_sha256${_PBKDF2_ITERATIONS}${derived.hex()}"


def _verificar_hash_senha(senha: str, salt_hex: str, stored_hash: str) -> tuple[bool, bool]:
    """Retorna (senha_correta, hash_legado_sha256)."""
    if stored_hash.startswith("pbkdf2_sha256$"):
        try:
            _, iterations_raw, expected_hex = stored_hash.split("$", 2)
            iterations = int(iterations_raw)
            salt = bytes.fromhex(salt_hex)
            actual = hashlib.pbkdf2_hmac(
                "sha256", senha.encode("utf-8"), salt, iterations
            ).hex()
            return hmac.compare_digest(actual, expected_hex), False
        except (ValueError, TypeError):
            return False, False

    # Compatibilidade temporária com contas antigas; após login válido, o hash é atualizado.
    legacy = hashlib.sha256(f"{salt_hex}:{senha}".encode("utf-8")).hexdigest()
    return hmac.compare_digest(legacy, stored_hash), True


def buscar_usuario_supabase(email: str) -> dict[str, Any] | None:
    url, key = _require_supabase_config()
    endpoint = f"{url}/rest/v1/usuarios_fb75"
    response = requests.get(
        endpoint,
        headers=_supabase_headers(key),
        params={
            "usuario": f"eq.{_normalizar_email(email)}",
            "select": "usuario,salt,senha_hash",
            "limit": "1",
        },
        timeout=12,
    )
    response.raise_for_status()
    rows = response.json()
    return rows[0] if rows else None


def salvar_senha_supabase(email: str, salt: str, senha_hash: str) -> None:
    url, key = _require_supabase_config()
    endpoint = f"{url}/rest/v1/usuarios_fb75"
    headers = _supabase_headers(key)
    headers["Prefer"] = "resolution=merge-duplicates,return=representation"
    payload = {
        "usuario": _normalizar_email(email),
        "salt": salt,
        "senha_hash": senha_hash,
        "atualizado_em": datetime.now(timezone.utc).isoformat(),
    }
    response = requests.post(
        endpoint,
        headers=headers,
        params={"on_conflict": "usuario"},
        json=payload,
        timeout=12,
    )
    response.raise_for_status()


def _registrar_falha(email: str) -> bool:
    now = time.time()
    attempts = _login_attempts()
    recent = [t for t in attempts.get(email, []) if now - t < _LOGIN_WINDOW_SECONDS]
    recent.append(now)
    attempts[email] = recent
    return len(recent) >= _MAX_LOGIN_ATTEMPTS


def _bloqueado(email: str) -> bool:
    now = time.time()
    attempts = _login_attempts()
    recent = [t for t in attempts.get(email, []) if now - t < _LOGIN_WINDOW_SECONDS]
    attempts[email] = recent
    return len(recent) >= _MAX_LOGIN_ATTEMPTS


def _limpar_autenticacao(limpar_modo_cadastro: bool = False) -> None:
    """Limpa apenas dados de autenticação; preserva o fluxo de cadastro.

    Na tela pública de login, _sessao_valida() é chamada a cada rerun. Se a
    ausência de sessão também apagasse modo_cadastro, o clique em "Criar minha
    conta" nunca avançaria para o formulário.
    """
    for key in (
        "autenticado", "authenticated", "logged_in", "logado", "auth_ok",
        "usuario_logado", "auth_version", "auth_last_activity",
    ):
        st.session_state.pop(key, None)
    if limpar_modo_cadastro:
        st.session_state.pop("modo_cadastro", None)


def _iniciar_sessao(email: str) -> None:
    st.session_state["autenticado"] = True
    st.session_state["authenticated"] = True
    st.session_state["usuario_logado"] = email
    st.session_state["auth_version"] = _AUTH_VERSION
    st.session_state["auth_last_activity"] = time.time()
    st.session_state.pop("modo_cadastro", None)


def _sessao_valida() -> bool:
    if st.session_state.get("auth_version") != _AUTH_VERSION:
        _limpar_autenticacao()
        return False
    email = _normalizar_email(str(st.session_state.get("usuario_logado", "")))
    if not _email_autorizado(email):
        _limpar_autenticacao()
        return False
    last = float(st.session_state.get("auth_last_activity", 0) or 0)
    if not last or time.time() - last > _SESSION_TTL_SECONDS:
        _limpar_autenticacao()
        st.warning("Sua sessão expirou por inatividade. Entre novamente.")
        return False
    st.session_state["auth_last_activity"] = time.time()
    return True


def _blindar_icones_streamlit() -> None:
    st.markdown(
        """<style>
        [data-testid="stIconMaterial"], .material-symbols-rounded,
        .material-symbols-outlined, .material-icons {
            font-family: "Material Symbols Rounded", "Material Symbols Outlined", "Material Icons" !important;
            font-weight: normal !important; font-style: normal !important;
            letter-spacing: normal !important; text-transform: none !important;
            white-space: nowrap !important; font-feature-settings: "liga" 1 !important;
        }
        </style>""",
        unsafe_allow_html=True,
    )


def _injetar_estilo_portal_login() -> None:
    aplicar_tema_sin()
    _blindar_icones_streamlit()
    st.markdown(
        """<style>
        section[data-testid="stSidebar"], [data-testid="stSidebarCollapsedControl"] {display:none !important;}
        .block-container {max-width:1240px !important; padding-top:.75rem !important; padding-bottom:1rem !important;}
        .sin-portal-hero {
            min-height:max(580px, calc(100svh - 24px)); height:auto;
            width:calc(100% + clamp(64px, 8vw, 112px));
            margin-left:calc(-1 * clamp(64px, 8vw, 112px)); box-sizing:border-box;
            padding:clamp(34px, 4.5vh, 54px) 36px 28px clamp(40px, calc(24px + 3vw), 64px);
            display:flex; flex-direction:column; justify-content:center; position:relative; overflow:hidden;
            color:#fff; border-radius:2px 18px 18px 2px; border-top:4px solid #ED8C00;
            background:radial-gradient(circle at 82% 92%,rgba(194,0,25,.26),transparent 34%),
                       linear-gradient(135deg,#075A8C 0%,#343A45 54%,#3B3B43 100%);
            box-shadow:0 10px 28px rgba(25,28,35,.13);
        }
        .sin-portal-brand {display:flex; align-items:center; gap:10px; width:max-content; min-height:60px; margin:0 0 12px;}
        .sin-portal-logo-symbol-wrap {width:58px; height:64px; display:flex; align-items:center; justify-content:center; flex:0 0 58px; transform-origin:50% 50%; animation:sin-symbol-loop 3.2s ease-in-out infinite !important; will-change:transform;}
        .sin-portal-logo-symbol {height:52px; width:auto; object-fit:contain; display:block; filter:drop-shadow(0 0 9px rgba(237,140,0,.28));}
        .sin-portal-logo-wordmark {height:25px; width:auto; max-width:112px; object-fit:contain; display:block;}
        .sin-portal-video-brand {width:min(100%, 310px); margin:0 0 10px; margin-left:0; margin-right:auto; padding:0; line-height:0; overflow:visible; border:0 !important; border-radius:0 !important; background:transparent !important; box-shadow:none !important; outline:0 !important;}
        .sin-portal-login-animation {display:block; width:100%; max-width:100%; height:auto; aspect-ratio:16/9; object-fit:contain; object-position:left center; padding:0; margin:0; background:transparent !important; border:0 !important; border-radius:0 !important; outline:0 !important; box-shadow:none !important; filter:none;}
        @keyframes sin-symbol-loop {0%,100% {transform:translateY(0) rotate(0deg) scale(1);} 24% {transform:translateY(-6px) rotate(7deg) scale(1.06);} 50% {transform:translateY(0) rotate(0deg) scale(1);} 76% {transform:translateY(-3px) rotate(-6deg) scale(1.035);}}
        .sin-portal-acronimo {display:block; width:max-content; max-width:100%; margin-top:6px; font-size:13px; font-weight:800; letter-spacing:1.25px; line-height:1.4; color:#E6E8EC; text-transform:uppercase; text-align:left;}
        .sin-portal-titulo {margin:26px 0 8px;font-size:30px;font-weight:800;line-height:1.2;color:#fff !important;}
        .sin-portal-desc {margin:0 0 28px;font-size:14px;line-height:1.55;color:#E1E4E8 !important;}
        .sin-portal-feature {display:flex;align-items:center;gap:13px;padding:12px 14px;margin:0 0 10px;border:1px solid rgba(255,255,255,.15);border-radius:11px;background:rgba(255,255,255,.06);}
        .sin-portal-icon {width:38px;height:38px;min-width:38px;display:flex;align-items:center;justify-content:center;border-radius:9px;background:rgba(237,140,0,.17);border:1px solid rgba(237,140,0,.45);font-size:17px;}
        .sin-portal-feat-title {margin:0;color:#fff !important;font-size:14px;font-weight:800;}
        .sin-portal-feat-sub {margin:2px 0 0;color:#E1E4E8 !important;font-size:12px;}
        .sin-portal-copy {margin-top:24px;padding-top:14px;border-top:1px solid rgba(255,255,255,.16);font-size:11px;color:#BBC1C9 !important;}
        .sin-portal-info-card {padding:17px 20px 12px;margin:5px 0 16px;background:#fff;border:1px solid #E1DCD5;border-top:4px solid #ED8C00;border-radius:15px;box-shadow:0 7px 20px rgba(84,88,96,.07);}
        .sin-portal-info-head {display:flex;align-items:center;gap:12px;}
        .sin-portal-info-badge {width:42px;height:42px;min-width:42px;display:flex;align-items:center;justify-content:center;border:1px solid rgba(237,140,0,.34);border-radius:50%;background:rgba(237,140,0,.10);font-size:19px;}
        .sin-portal-info-title {font-size:17px;font-weight:800;color:#545860;}
        .sin-portal-info-sub {margin-top:2px;font-size:12px;line-height:1.4;color:#6E737D;}
        .sin-portal-welcome {text-align:center;margin:4px 0 16px;}
        .sin-portal-welcome h2 {margin:0;font-size:24px;font-weight:800;color:#545860 !important;}
        .sin-portal-welcome p {margin:4px 0 0;font-size:13px;color:#6E737D !important;}
        div[data-testid="stForm"] {padding:18px 22px 20px;background:#fff;border:1px solid #E1DCD5;border-top:4px solid #ED8C00;border-radius:15px;box-shadow:0 7px 20px rgba(84,88,96,.06);}
        div[data-testid="stTextInput"] label {font-weight:700;color:#545860 !important;}
        div[data-testid="stTextInput"] input {min-height:44px;border-radius:8px;}
        div.stButton > button, div[data-testid="stFormSubmitButton"] > button {min-height:44px;border-radius:8px;font-weight:800;}
        div.stButton > button[kind="primary"], div[data-testid="stFormSubmitButton"] > button[kind="primary"] {background:#ED8C00;border-color:#ED8C00;color:#fff;}
        div.stButton > button[kind="primary"]:hover, div[data-testid="stFormSubmitButton"] > button[kind="primary"]:hover {background:#D77E00;border-color:#D77E00;color:#fff;}
        @media(max-width:850px){.sin-portal-hero{min-height:auto;height:auto;width:100%;margin-left:0;padding:30px 24px;border-radius:14px;margin-bottom:16px}.sin-portal-brand{margin-bottom:12px}.sin-portal-logo-symbol{height:48px}.block-container{padding-top:1rem !important}.sin-portal-titulo{margin-top:22px;font-size:26px}}
        </style>""",
        unsafe_allow_html=True,
    )


@st.cache_data(show_spinner=False)
def _carregar_video_login_base64(caminho: str, mtime_ns: int, tamanho: int) -> str:
    """Carrega o vídeo uma vez e mantém o conteúdo em cache entre reruns."""
    with open(caminho, "rb") as arquivo:
        return base64.b64encode(arquivo.read()).decode("ascii")


def _logo_portal_login_animado_html() -> str:
    """Exibe o vídeo S.I.N. em WebM, com transparência real e loop contínuo."""
    pasta = os.path.dirname(os.path.abspath(__file__))
    caminho_animacao = os.path.join(pasta, "sin_login_animation.webm")

    try:
        info = os.stat(caminho_animacao)
        animacao_b64 = _carregar_video_login_base64(
            caminho_animacao, info.st_mtime_ns, info.st_size
        )
        return (
            '<div class="sin-portal-video-brand" aria-label="Animação da marca S.I.N. sem fundo">'
            '<video class="sin-portal-login-animation" autoplay muted loop playsinline '
            'webkit-playsinline preload="auto" disablepictureinpicture '
            'aria-label="Marca S.I.N. animada em vídeo com fundo transparente">'
            f'<source src="data:video/webm;base64,{animacao_b64}" type="video/webm">'
            '</video>'
            '</div>'
        )
    except OSError:
        # Fallback mantém o acesso disponível se o vídeo não estiver junto ao módulo.
        def _data_uri(nome: str) -> str:
            caminho = os.path.join(pasta, nome)
            with open(caminho, "rb") as arquivo:
                conteudo = base64.b64encode(arquivo.read()).decode("ascii")
            return f"data:image/png;base64,{conteudo}"

        try:
            simbolo = _data_uri("sin_logo_simbolo_branco.png")
            texto = _data_uri("sin_logo_texto_branco.png")
            return (
                '<div class="sin-portal-brand" aria-label="S.I.N. Implant System">'
                f'<span class="sin-portal-logo-symbol-wrap"><img class="sin-portal-logo-symbol" src="{simbolo}" alt="Símbolo S.I.N."></span>'
                f'<img class="sin-portal-logo-wordmark" src="{texto}" alt="S.I.N.">'
                '</div>'
            )
        except OSError:
            return obter_logo_sin_html(altura_px=58, variante="branco")


def _renderizar_painel_esquerdo_portal() -> None:
    logo_branco = _logo_portal_login_animado_html()
    html = "\n".join(
        [
            '<div class="sin-portal-hero" data-login-layout-version="2026-12-12-concilia-layout-v2">',
            logo_branco,
            '<div class="sin-portal-acronimo">SOLUÇÕES <span style="color:#ED8C00">+</span> INOVAÇÕES <span style="color:#ED8C00">=</span> NOVOS SORRISOS</div>',
            '<h1 class="sin-portal-titulo">S.I.N. Concilia</h1>',
            '<p class="sin-portal-desc">Automação de Cartão em um só lugar.</p>',
            '<div class="sin-portal-feature"><div class="sin-portal-icon">🛡️</div><div><p class="sin-portal-feat-title">Acesso seguro</p><p class="sin-portal-feat-sub">Acesso individual para pessoas autorizadas.</p></div></div>',
            '<div class="sin-portal-feature"><div class="sin-portal-icon">💳</div><div><p class="sin-portal-feat-title">Conciliação de cartões</p><p class="sin-portal-feat-sub">Validação de adquirentes, recebimentos e tarifas.</p></div></div>',
            '<div class="sin-portal-feature"><div class="sin-portal-icon">⚙️</div><div><p class="sin-portal-feat-title">Automação SAP ECC</p><p class="sin-portal-feat-sub">Apoio aos processos de baixa e lançamento financeiro.</p></div></div>',
            '<div class="sin-portal-copy">© 2026 S.I.N. Implant System • Uso interno</div>',
            '</div>',
        ]
    )
    st.markdown(html, unsafe_allow_html=True)


def _renderizar_cartao_novo_usuario() -> None:
    st.markdown(
        """<div class="sin-portal-info-card">
            <div class="sin-portal-info-head">
                <div class="sin-portal-info-badge">👤</div>
                <div><div class="sin-portal-info-title">Novo por aqui?</div>
                <div class="sin-portal-info-sub">Crie sua conta e tenha acesso às ferramentas do portal, após autorização do administrador.</div></div>
            </div></div>""",
        unsafe_allow_html=True,
    )
    if st.button("♧  Criar minha conta de acesso     ›", use_container_width=True, type="primary", key="btn_abrir_cadastro"):
        st.session_state["modo_cadastro"] = True
        st.rerun()


def verificar_autenticacao() -> bool:
    """Login por e-mail corporativo. Falha fechado se allowlist/Supabase faltarem."""
    if _sessao_valida():
        aplicar_tema_sin()
        _blindar_icones_streamlit()
        return True

    _injetar_estilo_portal_login()
    col_esq, col_dir = st.columns([1.12, 1.0], gap="large", vertical_alignment="center")
    with col_esq:
        _renderizar_painel_esquerdo_portal()

    with col_dir:
        _renderizar_cartao_novo_usuario()
        modo_cadastro = bool(st.session_state.get("modo_cadastro"))

        if modo_cadastro:
            st.markdown(
                '<div class="sin-portal-welcome"><h2>Criar minha conta</h2><p>Use seu e-mail corporativo autorizado.</p></div>',
                unsafe_allow_html=True,
            )
            with st.form("form_cadastro_email", clear_on_submit=False):
                email = st.text_input("E-mail corporativo", placeholder="nome.sobrenome@empresa.com.br").strip().lower()
                senha1 = st.text_input("Criar senha", type="password", placeholder="Mínimo de 12 caracteres")
                senha2 = st.text_input("Confirmar senha", type="password", placeholder="Repita sua senha")
                criar = st.form_submit_button("Criar conta e acessar", use_container_width=True, type="primary")
            if criar:
                if not _EMAIL_RE.match(email):
                    st.error("Informe um endereço de e-mail válido.")
                elif not _email_autorizado(email):
                    st.error("Este e-mail ainda não foi autorizado. Solicite ao administrador a inclusão na lista de acesso do portal.")
                    with st.expander("Diagnóstico técnico da autorização (sem exibir credenciais)"):
                        for nome, valor in _diagnostico_autorizacao(email).items():
                            st.write(f"**{nome}:** {valor}")
                elif len(senha1) < _MIN_PASSWORD_LENGTH:
                    st.error(f"A senha deve ter pelo menos {_MIN_PASSWORD_LENGTH} caracteres.")
                elif not hmac.compare_digest(senha1, senha2):
                    st.error("As senhas não conferem.")
                else:
                    try:
                        if buscar_usuario_supabase(email):
                            st.error("Este e-mail já possui uma conta. Utilize o formulário de acesso.")
                        else:
                            salt, password_hash = _gerar_hash_senha(senha1)
                            salvar_senha_supabase(email, salt, password_hash)
                            _iniciar_sessao(email)
                            st.success("Conta criada com sucesso.")
                            st.rerun()
                    except requests.RequestException:
                        st.error("Não foi possível salvar sua conta. Verifique a conexão com o serviço ou solicite apoio à TI.")
                    except Exception as exc:
                        st.error(str(exc))
            if st.button("Voltar ao login", use_container_width=True, key="btn_voltar_login_cadastro"):
                st.session_state["modo_cadastro"] = False
                st.rerun()
            return False

        st.markdown(
            '<div class="sin-portal-welcome"><h2>Bem-vindo</h2><p>Entre com suas credenciais para acessar o portal</p></div>',
            unsafe_allow_html=True,
        )
        with st.form("form_login_email", clear_on_submit=False):
            email_login = st.text_input("E-mail corporativo", placeholder="nome.sobrenome@empresa.com.br").strip().lower()
            senha_login = st.text_input("Senha", type="password", placeholder="Digite sua senha")
            entrar = st.form_submit_button("↪  Entrar", use_container_width=True, type="primary")

        if entrar:
            if not _EMAIL_RE.match(email_login):
                st.error("Informe seu e-mail corporativo.")
            elif not _email_autorizado(email_login):
                st.error("E-mail não autorizado. Solicite acesso ao administrador do portal.")
            elif _bloqueado(email_login):
                st.error("Muitas tentativas de acesso. Aguarde 15 minutos e tente novamente.")
            elif not senha_login:
                st.error("Informe sua senha.")
            else:
                try:
                    reg = buscar_usuario_supabase(email_login)
                    if not reg:
                        st.error("Conta ainda não criada. Utilize ‘Criar minha conta de acesso’ após autorização do administrador.")
                    else:
                        ok, legacy = _verificar_hash_senha(senha_login, str(reg.get("salt", "")), str(reg.get("senha_hash", "")))
                        if not ok:
                            locked = _registrar_falha(email_login)
                            if locked:
                                st.error("Limite de tentativas atingido. Aguarde 15 minutos.")
                            else:
                                st.error("E-mail ou senha inválidos.")
                        else:
                            _login_attempts().pop(email_login, None)
                            if legacy:
                                new_salt, new_hash = _gerar_hash_senha(senha_login)
                                salvar_senha_supabase(email_login, new_salt, new_hash)
                            _iniciar_sessao(email_login)
                            st.rerun()
                except requests.RequestException:
                    st.error("Não foi possível consultar o serviço de autenticação. Tente novamente ou contate a TI.")
                except Exception as exc:
                    st.error(str(exc))

        st.caption("Acesso restrito a e-mails previamente autorizados pela administração do portal.")

    return False


def renderizar_controle_usuario_sidebar() -> None:
    email = _normalizar_email(str(st.session_state.get("usuario_logado", "")))
    if not email or st.session_state.get("auth_version") != _AUTH_VERSION:
        return

    with st.sidebar:
        st.markdown(f"**Acesso:** `{email}`")
        with st.expander("Alterar minha senha"):
            with st.form("form_alterar_senha_sidebar"):
                nova = st.text_input("Nova senha", type="password", key="auth_nova_senha")
                confirma = st.text_input("Confirmar nova senha", type="password", key="auth_confirma_senha")
                atualizar = st.form_submit_button("Atualizar senha", use_container_width=True)
            if atualizar:
                if len(nova) < _MIN_PASSWORD_LENGTH:
                    st.error(f"A senha deve ter pelo menos {_MIN_PASSWORD_LENGTH} caracteres.")
                elif not hmac.compare_digest(nova, confirma):
                    st.error("As senhas não conferem.")
                else:
                    try:
                        salt, password_hash = _gerar_hash_senha(nova)
                        salvar_senha_supabase(email, salt, password_hash)
                        st.success("Senha atualizada.")
                    except Exception:
                        st.error("Não foi possível atualizar a senha. Contate a TI.")

        if st.button("Sair", use_container_width=True, key="auth_logout"):
            _limpar_autenticacao(limpar_modo_cadastro=True)
            st.rerun()
