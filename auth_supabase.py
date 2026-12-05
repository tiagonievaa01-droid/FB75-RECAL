import os
import hmac
import hashlib
from datetime import datetime, timezone

import requests
import streamlit as st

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


def _renderizar_topo_login(subtitulo: str) -> None:
    c_logo, c_tit = st.columns([1.2, 5.8])
    with c_logo:
        if os.path.exists(LOGO_SIN):
            st.image(LOGO_SIN, use_container_width=True)
    with c_tit:
        st.markdown(
            f"""
            <div style="background: linear-gradient(90deg, #1667AE 0%, #1A75C4 85%, #F9942E 100%);
                        padding: 16px 24px; border-radius: 10px; color: #FFFFFF; margin-bottom: 18px;">
                <h2 style="color:#FFFFFF; margin:0; font-size:1.4rem;">Portal de Conciliação e Baixa SAP ECC — FB75</h2>
                <p style="color:#EEF5FC; margin:4px 0 0 0; font-size:0.88rem;">{subtitulo}</p>
            </div>
            """,
            unsafe_allow_html=True,
        )


def verificar_autenticacao() -> bool:
    """
    Fluxo hibrido TOML + Supabase:
    1. Lista branca de usuarios autorizados fica em st.secrets["auth"] (TOML).
    2. Se o usuario estiver com "" no TOML e ainda nao existir no Supabase,
       exibe a tela de Primeiro Acesso para criar e gravar a senha no Supabase.
    3. Nos proximos acessos (mesmo apos reiniciar o Streamlit), valida o hash salvo no Supabase.
    """
    chaves_ok = ("autenticado", "authenticated", "logged_in", "logado", "auth_ok")
    if any(bool(st.session_state.get(k)) for k in chaves_ok):
        return True

    try:
        has_auth_dict = "auth" in st.secrets and hasattr(st.secrets["auth"], "items")
    except Exception:
        return True

    if not has_auth_dict:
        return True

    auth_map = {str(k).strip().lower(): str(v).strip() for k, v in st.secrets["auth"].items()}

    _renderizar_topo_login("Acesso Restrito • Departamento Financeiro / Contas a Receber")
    _, c_form, _ = st.columns([1.5, 2, 1.5])

    with c_form:
        usuario_pendente = st.session_state.get("primeiro_acesso_usuario")

        # TELA 2: CADASTRO DE SENHA NO PRIMEIRO ACESSO (SALVA NO SUPABASE)
        if usuario_pendente:
            with st.form("form_criar_senha_supabase"):
                st.subheader("Primeiro Acesso • Criar Senha")
                st.info(f"Usuário autorizado: **{usuario_pendente}**. Defina sua senha permanente:")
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

        # TELA 1: LOGIN PADRÃO
        with st.form("form_login_supabase"):
            st.subheader("Autenticação Corporativa")
            usuario = st.text_input("Usuário")
            senha = st.text_input("Senha (deixe em branco no 1º acesso)", type="password")
            entrar = st.form_submit_button("Acessar Painel SAP FB75", use_container_width=True)

            if entrar:
                u_lower = usuario.strip().lower()
                s_clean = senha.strip()

                if u_lower not in auth_map:
                    st.error("Usuário não autorizado no TOML.")
                    return False

                senha_toml = auth_map[u_lower]

                # Caso 1: Senha fixa definida diretamente no TOML
                if senha_toml:
                    if hmac.compare_digest(s_clean, senha_toml) or hmac.compare_digest(senha, senha_toml):
                        st.session_state["autenticado"] = True
                        st.session_state["authenticated"] = True
                        st.session_state["usuario_logado"] = u_lower
                        st.rerun()
                    else:
                        st.error("Usuário ou senha inválidos.")
                    return False

                # Caso 2: Usuario com "" no TOML -> consulta Supabase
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
    """Exibe usuario logado, opcao de redefinir senha no Supabase e botao de sair."""
    u = st.session_state.get("usuario_logado")
    if not u:
        return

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
