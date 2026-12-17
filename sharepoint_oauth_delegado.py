"""Autenticação Microsoft Graph delegada por usuário para o S.I.N. Portal CAR.

Usa MSAL (Authorization Code com validação de state e nonce pela MSAL), salva o token cache por usuário no
Supabase e criptografa o conteúdo com AES-GCM antes de persistir. Nenhum token
ou segredo é enviado ao navegador.
"""
from __future__ import annotations

import base64
import datetime as dt
import hashlib
import json
import os
from typing import Any

import msal
import requests
import streamlit as st
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

GRAPH_BASE = "https://graph.microsoft.com/v1.0"
SCOPES = ["User.Read", "Files.ReadWrite"]
TABELA_OAUTH_STATES = "portal_car_sharepoint_oauth_states"
TABELA_OAUTH_TOKENS = "portal_car_sharepoint_tokens"
STATE_TTL_MINUTES = 10


class SharePointOAuthError(RuntimeError):
    """Erro controlado no fluxo de autenticação Microsoft."""


def _config() -> dict[str, str]:
    raw: dict[str, Any] = {}
    try:
        raw = dict(st.secrets.get("sharepoint", {}) or {})
    except Exception:
        raw = {}
    out = {
        "tenant_id": str(raw.get("tenant_id") or os.getenv("SHAREPOINT_TENANT_ID", "")).strip(),
        "client_id": str(raw.get("client_id") or os.getenv("SHAREPOINT_CLIENT_ID", "")).strip(),
        "client_secret": str(raw.get("client_secret") or os.getenv("SHAREPOINT_CLIENT_SECRET", "")).strip(),
        "redirect_uri": str(raw.get("redirect_uri") or os.getenv("SHAREPOINT_REDIRECT_URI", "https://sin-concilia.streamlit.app/")).strip(),
        "folder_share_url": str(
            raw.get("folder_share_url") or raw.get("evidence_folder_share_url")
            or os.getenv("SHAREPOINT_EVIDENCE_FOLDER_URL", "")
        ).strip(),
    }
    return out


def _validar_config() -> dict[str, str]:
    cfg = _config()
    faltantes = [k for k in ("tenant_id", "client_id", "client_secret", "redirect_uri", "folder_share_url") if not cfg.get(k)]
    if faltantes:
        raise SharePointOAuthError("Configuração SharePoint incompleta no Streamlit Secrets: " + ", ".join(faltantes))
    if cfg["redirect_uri"].rstrip("/") != "https://sin-concilia.streamlit.app":
        raise SharePointOAuthError("O redirect_uri precisa coincidir exatamente com a URI Web cadastrada no Microsoft Entra.")
    return cfg


def _supabase():
    try:
        from historico_relatorio_semanal import _config_supabase, _headers_json
        base_url, key = _config_supabase()
        return base_url.rstrip("/"), _headers_json(key)
    except Exception as exc:
        raise SharePointOAuthError(
            "Não foi possível acessar o Supabase privado para armazenar o vínculo Microsoft. "
            "Confira [supabase].service_role_key nos Secrets do Streamlit."
        ) from exc


def _rest(method: str, table: str, *, params=None, payload=None, prefer: str | None = None) -> list[dict[str, Any]]:
    base_url, base_headers = _supabase()
    headers = dict(base_headers)
    if prefer:
        headers["Prefer"] = prefer
    response = requests.request(
        method,
        f"{base_url}/rest/v1/{table}",
        headers=headers,
        params=params,
        json=payload,
        timeout=25,
    )
    if not response.ok:
        detail = ""
        try:
            body = response.json()
            detail = str(body.get("message") or body.get("details") or "")
        except Exception:
            detail = (response.text or "")[:250]
        if response.status_code == 404:
            raise SharePointOAuthError(
                "As tabelas de autenticação SharePoint ainda não existem no Supabase. "
                "Execute o SQL portal_car_sharepoint_oauth.sql entregue neste pacote."
            )
        raise SharePointOAuthError(f"Falha no armazenamento seguro do Supabase (HTTP {response.status_code}). {detail}")
    if not response.content:
        return []
    try:
        data = response.json()
        return data if isinstance(data, list) else []
    except Exception:
        return []


def _encryption_key(cfg: dict[str, str] | None = None) -> bytes:
    cfg = cfg or _validar_config()
    material = (
        "SIN_PORTAL_CAR_SHAREPOINT_MSAL_CACHE|"
        + cfg["tenant_id"] + "|" + cfg["client_id"] + "|" + cfg["client_secret"]
    ).encode("utf-8")
    return hashlib.sha256(material).digest()


def _criptografar(texto: str, aad: str, cfg: dict[str, str] | None = None) -> str:
    nonce = os.urandom(12)
    ciphertext = AESGCM(_encryption_key(cfg)).encrypt(nonce, texto.encode("utf-8"), aad.encode("utf-8"))
    return base64.urlsafe_b64encode(nonce + ciphertext).decode("ascii")


def _descriptografar(valor: str, aad: str, cfg: dict[str, str] | None = None) -> str:
    try:
        raw = base64.urlsafe_b64decode(valor.encode("ascii"))
        return AESGCM(_encryption_key(cfg)).decrypt(raw[:12], raw[12:], aad.encode("utf-8")).decode("utf-8")
    except Exception as exc:
        raise SharePointOAuthError(
            "Não foi possível abrir o vínculo Microsoft salvo. Se o Client Secret foi substituído, "
            "será necessário conectar novamente a conta Microsoft."
        ) from exc


def _authority(cfg: dict[str, str]) -> str:
    return f"https://login.microsoftonline.com/{cfg['tenant_id']}"


def _criar_msal_app(cfg: dict[str, str], cache: msal.SerializableTokenCache | None = None):
    return msal.ConfidentialClientApplication(
        client_id=cfg["client_id"],
        authority=_authority(cfg),
        client_credential=cfg["client_secret"],
        token_cache=cache,
    )


def _sha_state(state: str) -> str:
    return hashlib.sha256(state.encode("utf-8")).hexdigest()


def iniciar_autorizacao_microsoft(email_portal: str) -> str:
    email = (email_portal or "").strip().lower()
    if not email or "@" not in email:
        raise SharePointOAuthError("Não foi possível identificar o usuário autenticado no Portal CAR.")
    cfg = _validar_config()
    flow = _criar_msal_app(cfg).initiate_auth_code_flow(
        scopes=SCOPES,
        redirect_uri=cfg["redirect_uri"],
        prompt="select_account",
        response_mode="query",
    )
    if not flow or flow.get("error") or not flow.get("auth_uri") or not flow.get("state"):
        raise SharePointOAuthError(str((flow or {}).get("error_description") or (flow or {}).get("error") or "Não foi possível iniciar a autenticação Microsoft."))

    state_hash = _sha_state(str(flow["state"]))
    agora = dt.datetime.now(dt.timezone.utc)
    payload = {
        "state_hash": state_hash,
        "portal_user": email,
        "auth_flow_enc": _criptografar(json.dumps(flow, separators=(",", ":")), "oauth-flow:" + state_hash, cfg),
        "redirect_uri": cfg["redirect_uri"],
        "created_at": agora.isoformat(),
        "expires_at": (agora + dt.timedelta(minutes=STATE_TTL_MINUTES)).isoformat(),
    }
    _rest("POST", TABELA_OAUTH_STATES, params={"on_conflict": "state_hash"}, payload=payload, prefer="resolution=merge-duplicates,return=representation")
    return str(flow["auth_uri"])


def _buscar_estado(state: str) -> dict[str, Any] | None:
    rows = _rest("GET", TABELA_OAUTH_STATES, params={
        "select": "state_hash,portal_user,auth_flow_enc,redirect_uri,expires_at",
        "state_hash": f"eq.{_sha_state(state)}",
        "limit": "1",
    })
    return rows[0] if rows else None


def _remover_estado(state_hash: str) -> None:
    _rest("DELETE", TABELA_OAUTH_STATES, params={"state_hash": f"eq.{state_hash}"})


def _graph_profile(access_token: str) -> dict[str, Any]:
    response = requests.get(
        f"{GRAPH_BASE}/me",
        headers={"Authorization": f"Bearer {access_token}", "Accept": "application/json"},
        params={"$select": "id,displayName,mail,userPrincipalName"},
        timeout=25,
    )
    if not response.ok:
        raise SharePointOAuthError(f"Microsoft Graph não confirmou a conta autenticada (HTTP {response.status_code}).")
    return response.json()


def _salvar_token_cache(
    email_portal: str,
    profile: dict[str, Any],
    cache: msal.SerializableTokenCache,
    scopes: list[str] | None = None,
) -> None:
    cfg = _validar_config()
    serialized = cache.serialize()
    email_ms = str(profile.get("mail") or profile.get("userPrincipalName") or "").strip().lower()
    now = dt.datetime.now(dt.timezone.utc).isoformat()
    payload = {
        "portal_user": email_portal,
        "microsoft_user_id": str(profile.get("id") or ""),
        "microsoft_email": email_ms,
        "display_name": str(profile.get("displayName") or ""),
        "token_cache_enc": _criptografar(serialized, "token-cache:" + email_portal, cfg),
        "scopes": scopes or SCOPES,
        "connected_at": now,
        "updated_at": now,
    }
    _rest("POST", TABELA_OAUTH_TOKENS, params={"on_conflict": "portal_user"}, payload=payload, prefer="resolution=merge-duplicates,return=representation")


def processar_retorno_oauth_microsoft() -> None:
    """Processa callback no root do app, antes do roteamento e da autenticação local."""
    params = dict(st.query_params)
    code = str(params.get("code") or "")
    state = str(params.get("state") or "")
    oauth_error = str(params.get("error") or "")
    error_description = str(params.get("error_description") or oauth_error)
    if not (code or oauth_error):
        return
    try:
        st.query_params.clear()
    except Exception:
        pass

    try:
        if oauth_error:
            raise SharePointOAuthError("A Microsoft não concluiu a autorização: " + error_description[:600])
        if not code or not state:
            raise SharePointOAuthError("Retorno Microsoft incompleto: faltou o código ou o estado OAuth.")

        cfg = _validar_config()
        state_hash = _sha_state(state)
        registro = _buscar_estado(state)
        if not registro:
            raise SharePointOAuthError("Solicitação OAuth não encontrada ou já utilizada. Inicie a conexão novamente pelo Portal CAR.")
        expira = dt.datetime.fromisoformat(str(registro.get("expires_at")).replace("Z", "+00:00"))
        if expira.tzinfo is None:
            expira = expira.replace(tzinfo=dt.timezone.utc)
        if expira <= dt.datetime.now(dt.timezone.utc):
            _remover_estado(state_hash)
            raise SharePointOAuthError("A solicitação de conexão expirou. Inicie novamente a conexão Microsoft.")

        flow_json = _descriptografar(str(registro["auth_flow_enc"]), "oauth-flow:" + state_hash, cfg)
        flow = json.loads(flow_json)
        if str(flow.get("state") or "") != state:
            raise SharePointOAuthError("O estado de segurança OAuth não corresponde à solicitação original.")

        cache = msal.SerializableTokenCache()
        app = _criar_msal_app(cfg, cache)
        auth_response = {k: str(v) for k, v in params.items()}
        result = app.acquire_token_by_auth_code_flow(flow, auth_response)
        if not result or not result.get("access_token"):
            detail = (result or {}).get("error_description") or (result or {}).get("error") or "Não foi possível obter o token Microsoft."
            raise SharePointOAuthError(str(detail)[:700])

        profile = _graph_profile(str(result["access_token"]))
        portal_email = str(registro.get("portal_user") or "").strip().lower()
        emails_microsoft = {
            str(profile.get("mail") or "").strip().lower(),
            str(profile.get("userPrincipalName") or "").strip().lower(),
        } - {""}
        if portal_email not in emails_microsoft:
            informados = ", ".join(sorted(emails_microsoft)) or "sem e-mail informado"
            raise SharePointOAuthError(
                "A conta Microsoft autenticada (" + informados +
                ") é diferente do usuário conectado no Portal CAR (" + portal_email +"). "
                "Entre com a mesma conta corporativa usada no Portal CAR."
            )
        # Usa o e-mail do portal como chave canônica após validar mail/UPN do Graph.
        profile = {**profile, "mail": portal_email}
        _salvar_token_cache(portal_email, profile, cache, SCOPES)
        _remover_estado(state_hash)
        st.success("Conta Microsoft conectada com sucesso: " + portal_email)
    except SharePointOAuthError as exc:
        st.error(str(exc))
    except ValueError as exc:
        st.error("Não foi possível validar a resposta de segurança OAuth. Inicie novamente a conexão Microsoft. " + str(exc)[:300])
    except Exception as exc:
        st.error("Falha ao concluir a conexão Microsoft. Consulte os Logs do Streamlit. Detalhe: " + str(exc)[:400])


def obter_conta_conectada(email_portal: str) -> dict[str, Any] | None:
    email = (email_portal or "").strip().lower()
    if not email:
        return None
    rows = _rest("GET", TABELA_OAUTH_TOKENS, params={
        "select": "portal_user,microsoft_email,display_name,connected_at,updated_at",
        "portal_user": f"eq.{email}",
        "limit": "1",
    })
    return rows[0] if rows else None


def obter_access_token_graph(email_portal: str) -> str:
    """Obtém token delegado silenciosamente, renovando via cache MSAL por usuário."""
    email = (email_portal or "").strip().lower()
    if not email:
        raise SharePointOAuthError("Usuário do Portal CAR não identificado.")
    cfg = _validar_config()
    rows = _rest("GET", TABELA_OAUTH_TOKENS, params={
        "select": "microsoft_email,token_cache_enc",
        "portal_user": f"eq.{email}",
        "limit": "1",
    })
    if not rows:
        raise SharePointOAuthError("Sua conta Microsoft ainda não está conectada. Clique em Conectar minha conta Microsoft 365.")
    email_ms = str(rows[0].get("microsoft_email") or "").strip().lower()
    if email_ms != email:
        raise SharePointOAuthError("A conta Microsoft vinculada não corresponde ao usuário atual do Portal CAR. Reconecte a conta.")

    cache_data = _descriptografar(str(rows[0]["token_cache_enc"]), "token-cache:" + email, cfg)
    cache = msal.SerializableTokenCache()
    cache.deserialize(cache_data)
    app = _criar_msal_app(cfg, cache)
    accounts = app.get_accounts()
    account = next((a for a in accounts if str(a.get("username") or "").lower() == email_ms), None)
    if account is None and len(accounts) == 1:
        account = accounts[0]
    if account is None:
        raise SharePointOAuthError("A sessão Microsoft não possui uma conta disponível. Conecte novamente.")

    result = app.acquire_token_silent(SCOPES, account=account)
    if not result or not result.get("access_token"):
        detail = (result or {}).get("error_description") or "A sessão Microsoft expirou ou precisa de nova autorização."
        raise SharePointOAuthError(str(detail)[:600] + " Clique em Conectar minha conta Microsoft 365 para renovar o acesso.")

    if cache.has_state_changed:
        payload = {
            "portal_user": email,
            "microsoft_email": email_ms,
            "token_cache_enc": _criptografar(cache.serialize(), "token-cache:" + email, cfg),
            "updated_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        }
        _rest("POST", TABELA_OAUTH_TOKENS, params={"on_conflict": "portal_user"}, payload=payload, prefer="resolution=merge-duplicates,return=minimal")
    return str(result["access_token"])


def renderizar_conexao_sharepoint(email_portal: str) -> bool:
    """Mostra o vínculo Microsoft do usuário atual. Retorna True se conectado."""
    email = (email_portal or "").strip().lower()
    st.markdown("#### Conexão Microsoft 365 — SharePoint")
    if not email:
        st.warning("Não foi possível identificar o e-mail do usuário autenticado no Portal CAR.")
        return False
    try:
        _validar_config()
        conta = obter_conta_conectada(email)
    except Exception as exc:
        st.error(str(exc))
        return False

    if conta:
        st.success(f"Microsoft 365 conectado: {conta.get('microsoft_email') or email}")
        st.caption("O envio utilizará as permissões delegadas desta conta Microsoft.")
        return True

    st.info("Conecte sua conta corporativa Microsoft para habilitar o envio direto das evidências ao SharePoint.")
    suffix = hashlib.sha256(email.encode()).hexdigest()[:12]
    if st.button("🔐 Conectar minha conta Microsoft 365", key="sp_oauth_iniciar_" + suffix, type="primary"):
        try:
            st.session_state["sp_oauth_url_" + suffix] = iniciar_autorizacao_microsoft(email)
        except Exception as exc:
            st.error(str(exc))
    auth_url = st.session_state.get("sp_oauth_url_" + suffix)
    if auth_url:
        # Microsoft Entra bloqueia formulários de autenticação interativos em iframes.
        # st.link_button abre a URL em uma nova aba de nível superior e não força rerun
        # da sessão atual do Streamlit durante o início do OAuth.
        st.link_button(
            "Continuar para Microsoft 365 (abre nova aba)",
            str(auth_url),
            key="sp_oauth_continuar_" + suffix,
            use_container_width=False,
        )
        st.caption(
            "A autenticação Microsoft será aberta em uma nova aba. Entre com o mesmo "
            "e-mail utilizado no Portal CAR. Após autorizar, a Microsoft retornará ao portal."
        )
    return False
