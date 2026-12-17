"""Captura, comparação financeira e arquivamento de evidências da FBL5N.

O upload ao SharePoint usa Microsoft Graph com autenticação delegada por usuário
(MSAL Authorization Code com validação de state e nonce). O token cache fica criptografado no Supabase;
a imagem é enviada diretamente ao SharePoint e apenas metadados/links entram no
histórico central após confirmação do Graph.
"""
from __future__ import annotations

import base64
import datetime as dt
import hashlib
import os
import re
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from urllib.parse import quote, urlparse
from zoneinfo import ZoneInfo
from typing import Any

import requests
import streamlit as st

from historico_central import registrar_evento_etapa, consultar_eventos_periodo
from sharepoint_oauth_delegado import (
    obter_access_token_graph, renderizar_conexao_sharepoint,
)

GRAPH_BASE = "https://graph.microsoft.com/v1.0"
MAX_IMAGE_BYTES = 20 * 1024 * 1024
EXPECTED_SHAREPOINT_HOST = "sinimplante.sharepoint.com"


class SharePointEvidenceError(RuntimeError):
    """Erro controlado no arquivamento de evidências no SharePoint."""


def _sp_config() -> dict[str, str]:
    cfg: dict[str, Any] = {}
    try:
        raw = st.secrets.get("sharepoint", {})
        if raw:
            cfg = dict(raw)
    except Exception:
        cfg = {}
    out = {
        "tenant_id": str(cfg.get("tenant_id") or os.getenv("SHAREPOINT_TENANT_ID", "")).strip(),
        "client_id": str(cfg.get("client_id") or os.getenv("SHAREPOINT_CLIENT_ID", "")).strip(),
        "client_secret": str(cfg.get("client_secret") or os.getenv("SHAREPOINT_CLIENT_SECRET", "")).strip(),
        "redirect_uri": str(cfg.get("redirect_uri") or os.getenv("SHAREPOINT_REDIRECT_URI", "https://sin-concilia.streamlit.app/")).strip(),
        # Compatibilidade com a chave folder_share_url que o usuário já cadastrou.
        "evidence_folder_share_url": str(
            cfg.get("folder_share_url") or cfg.get("evidence_folder_share_url")
            or os.getenv("SHAREPOINT_EVIDENCE_FOLDER_URL", "")
        ).strip(),
    }
    return out


def sharepoint_config_status() -> tuple[bool, list[str]]:
    cfg = _sp_config()
    faltantes = [
        campo for campo in ("tenant_id", "client_id", "client_secret", "redirect_uri", "evidence_folder_share_url")
        if not cfg.get(campo)
    ]
    if cfg.get("evidence_folder_share_url"):
        host = (urlparse(cfg["evidence_folder_share_url"]).hostname or "").lower()
        if host != EXPECTED_SHAREPOINT_HOST:
            faltantes.append("evidence_folder_share_url (domínio SharePoint não reconhecido)")
    return not faltantes, faltantes


def _share_id_from_url(sharing_url: str) -> str:
    parsed = urlparse(sharing_url)
    if parsed.scheme != "https" or (parsed.hostname or "").lower() != EXPECTED_SHAREPOINT_HOST:
        raise SharePointEvidenceError("O link configurado não pertence ao SharePoint corporativo esperado.")
    encoded = base64.urlsafe_b64encode(sharing_url.encode("utf-8")).decode("ascii").rstrip("=")
    return "u!" + encoded


def _graph_error(response: requests.Response, etapa: str) -> SharePointEvidenceError:
    detalhe = ""
    try:
        payload = response.json()
        detalhe = str((payload.get("error") or {}).get("message") or "")
    except Exception:
        detalhe = (response.text or "")[:500]
    if response.status_code in (401, 403):
        return SharePointEvidenceError(
            f"Microsoft Graph negou o acesso ({response.status_code}) durante {etapa}. "
            "Confirme se o usuário conectado tem permissão de edição na pasta Financeiro e se "
            "Files.ReadWrite foi consentida para a conta Microsoft. "
            f"Detalhe: {detalhe or 'acesso não autorizado'}"
        )
    return SharePointEvidenceError(
        f"Falha no Microsoft Graph durante {etapa} (HTTP {response.status_code}): "
        f"{detalhe or 'sem detalhe retornado'}"
    )


def _obter_token_graph(email_usuario: str) -> str:
    """Obtém token delegado da conta Microsoft vinculada ao usuário do portal."""
    try:
        return obter_access_token_graph(email_usuario)
    except Exception as exc:
        raise SharePointEvidenceError(str(exc)) from exc


def _graph_request(method: str, url: str, token: str, etapa: str, **kwargs) -> dict[str, Any]:
    headers = dict(kwargs.pop("headers", {}) or {})
    headers["Authorization"] = f"Bearer {token}"
    response = requests.request(method, url, headers=headers, timeout=60, **kwargs)
    if not response.ok:
        raise _graph_error(response, etapa)
    if not response.content:
        return {}
    try:
        return response.json()
    except Exception:
        return {}


def _resolver_pasta_compartilhada(token: str, sharing_url: str) -> tuple[str, str, str]:
    share_id = quote(_share_id_from_url(sharing_url), safe="")
    item = _graph_request(
        "GET", f"{GRAPH_BASE}/shares/{share_id}/driveItem", token,
        "resolução da pasta compartilhada",
        headers={"Prefer": "redeemSharingLink"},
    )
    if "folder" not in item or item.get("folder") is None:
        raise SharePointEvidenceError("O link do SharePoint não aponta para uma pasta.")
    drive_id = (item.get("parentReference") or {}).get("driveId")
    folder_id = item.get("id")
    if not drive_id or not folder_id:
        raise SharePointEvidenceError("O Microsoft Graph não retornou os identificadores da pasta compartilhada.")
    return str(drive_id), str(folder_id), str(item.get("webUrl") or sharing_url)


def _listar_filhos(token: str, drive_id: str, folder_id: str) -> list[dict[str, Any]]:
    url = f"{GRAPH_BASE}/drives/{quote(drive_id, safe='')}/items/{quote(folder_id, safe='')}/children"
    params = {"$select": "id,name,folder,webUrl", "$top": "200"}
    itens: list[dict[str, Any]] = []
    while url:
        data = _graph_request("GET", url, token, "consulta das pastas de evidência", params=params)
        params = None
        itens.extend(data.get("value") or [])
        url = data.get("@odata.nextLink")
    return itens


def _obter_ou_criar_pasta_usuario(
    token: str, drive_id: str, parent_id: str, nome_pasta: str,
) -> tuple[str, str]:
    itens = _listar_filhos(token, drive_id, parent_id)
    for item in itens:
        if item.get("name") == nome_pasta and item.get("folder") is not None:
            return str(item["id"]), str(item.get("webUrl") or "")

    url = f"{GRAPH_BASE}/drives/{quote(drive_id, safe='')}/items/{quote(parent_id, safe='')}/children"
    criado = _graph_request(
        "POST", url, token, "criação da pasta diária do usuário",
        json={
            "name": nome_pasta,
            "folder": {},
            "@microsoft.graph.conflictBehavior": "fail",
        },
    )
    if not criado.get("id"):
        raise SharePointEvidenceError("O Microsoft Graph não confirmou a criação da pasta diária.")
    return str(criado["id"]), str(criado.get("webUrl") or "")


def _upload_arquivo(
    token: str, drive_id: str, folder_id: str, filename: str, content: bytes, mime: str,
) -> dict[str, Any]:
    url = (
        f"{GRAPH_BASE}/drives/{quote(drive_id, safe='')}/items/{quote(folder_id, safe='')}"
        f":/{quote(filename, safe='')}:/content"
    )
    return _graph_request(
        "PUT", url, token, "envio da imagem",
        headers={"Content-Type": mime}, data=content,
    )


def _nome_seguro(texto: str, limite: int = 70) -> str:
    texto = re.sub(r"[^A-Za-z0-9_-]+", "_", texto or "")
    texto = re.sub(r"_+", "_", texto).strip("_-")
    return (texto or "Usuario")[:limite]


def _nome_usuario_pasta(email: str) -> str:
    local = (email or "usuario").split("@", 1)[0]
    return _nome_seguro(local.replace(".", "_"), 60)


def upload_evidencia_fbl5n(
    *, conteudo: bytes, nome_original: str, mime: str, email_usuario: str,
    data_inicio: dt.date, data_fim: dt.date, run_token: str,
    comparacao: dict[str, Any], validacao_100: bool,
) -> dict[str, Any]:
    cfg = _sp_config()
    ok, faltantes = sharepoint_config_status()
    if not ok:
        raise SharePointEvidenceError(
            "O envio automático ao SharePoint ainda não está configurado no Streamlit Secrets. "
            "Campos ausentes/inválidos: " + ", ".join(faltantes)
        )
    if not conteudo:
        raise SharePointEvidenceError("A imagem enviada está vazia.")
    if len(conteudo) > MAX_IMAGE_BYTES:
        raise SharePointEvidenceError("Cada captura deve ter no máximo 20 MB.")
    ext = os.path.splitext(nome_original or "")[1].lower()
    permitidos = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg"}
    if ext not in permitidos:
        raise SharePointEvidenceError("Formato de imagem não permitido. Utilize PNG ou JPG.")
    mime = permitidos[ext]

    agora = dt.datetime.now(ZoneInfo("America/Sao_Paulo"))
    usuario_pasta = _nome_usuario_pasta(email_usuario)
    nome_pasta = f"{agora:%d-%m-%Y}_{usuario_pasta}"
    hash_imagem = hashlib.sha256(conteudo).hexdigest()
    periodo = f"{data_inicio:%d-%m-%Y}_a_{data_fim:%d-%m-%Y}"
    id_upload = os.urandom(4).hex()
    filename = f"FBL5N_{periodo}_{agora:%H%M%S}_{hash_imagem[:8]}_{id_upload}{ext}"

    token = _obter_token_graph(email_usuario)
    drive_id, parent_id, parent_url = _resolver_pasta_compartilhada(
        token, cfg["evidence_folder_share_url"]
    )
    folder_user_id, folder_user_url = _obter_ou_criar_pasta_usuario(
        token, drive_id, parent_id, nome_pasta
    )
    nome_pasta_periodo = f"Semana_{data_inicio:%d-%m-%Y}_a_{data_fim:%d-%m-%Y}"
    folder_id, folder_url = _obter_ou_criar_pasta_usuario(
        token, drive_id, folder_user_id, nome_pasta_periodo
    )
    uploaded = _upload_arquivo(token, drive_id, folder_id, filename, conteudo, mime)
    if not uploaded.get("id") or not uploaded.get("webUrl"):
        raise SharePointEvidenceError("O SharePoint não retornou a confirmação e o link do arquivo enviado.")

    evidencia = {
        "arquivo_nome": filename,
        "arquivo_hash": hash_imagem,
        "sharepoint_web_url": uploaded.get("webUrl"),
        "sharepoint_folder_url": folder_url or folder_user_url or parent_url,
        "sharepoint_folder_name": nome_pasta + "/" + nome_pasta_periodo,
        "sharepoint_item_id": uploaded.get("id"),
        "sharepoint_drive_id": drive_id,
        "data_upload_sao_paulo": agora.isoformat(),
        "usuario": email_usuario,
        "periodo_inicio": data_inicio.isoformat(),
        "periodo_fim": data_fim.isoformat(),
        "run_token_validacao": run_token,
        "validacao_100": bool(validacao_100),
        "comparacao": comparacao,
    }
    token_evento = hashlib.sha256(
        f"{run_token}|{hash_imagem}|{filename}".encode("utf-8")
    ).hexdigest()
    try:
        registrar_evento_etapa(
            etapa="validacao_baixa_automatica",
            evento="evidencia_fbl5n_sharepoint_arquivada",
            status="evidencia_arquivada_100" if validacao_100 else "evidencia_arquivada_com_pendencias",
            data_inicio=data_inicio, data_fim=data_fim,
            run_token=token_evento, usuario=email_usuario,
            detalhe=(
                "Captura FBL5N arquivada no SharePoint após validação financeira de 100%."
                if validacao_100 else
                "Captura FBL5N arquivada no SharePoint; validação possui divergências ou não atingiu 100%."
            ),
            arquivo_nome=filename, arquivo_hash=hash_imagem,
            dados=evidencia,
        )
    except Exception as exc:
        # Não esconder o fato de que o arquivo foi enviado: a falha é somente
        # no índice de auditoria do Supabase, e a URL do SharePoint continua válida.
        evidencia["historico_supabase_erro"] = str(exc)
    return evidencia


def _centavos(valor: Any) -> int:
    """Converte número ou moeda BR/US para centavos sem perda de precisão."""
    if valor is None or str(valor).strip() == "":
        return 0
    try:
        if isinstance(valor, (int, float, Decimal)) and not isinstance(valor, bool):
            texto = str(valor)
        else:
            texto = str(valor).strip()
            texto = texto.replace("R$", "").replace("\u00a0", "").replace(" ", "")
            if "," in texto and "." in texto:
                # O separador mais à direita é tratado como decimal.
                if texto.rfind(",") > texto.rfind("."):
                    texto = texto.replace(".", "").replace(",", ".")
                else:
                    texto = texto.replace(",", "")
            elif "," in texto:
                texto = texto.replace(",", ".")
        d = Decimal(texto).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        return int(d * 100)
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise ValueError(f"Valor monetário inválido para comparação: {valor!r}") from exc


def _moeda_centavos(valor: int) -> str:
    return "R$ " + f"{valor / 100:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def renderizar_evidencias_fbl5n(
    *, resultado: dict[str, Any], data_inicio: dt.date, data_fim: dt.date,
    email_usuario: str, validacao_100: bool,
) -> None:
    st.markdown("---")
    st.markdown("### Evidência SAP e auditoria — FBL5N")
    st.caption(
        "Após validar e atualizar o XLSM, anexe a captura da tela do SAP FBL5N "
        "com o mesmo período selecionado. O portal registra os valores conciliados e arquiva a imagem."
    )

    encontrados = resultado.get("encontrados") or []
    erro_leitura_valores = ""
    try:
        total_xlsm = sum(_centavos(item.get("Valor XLSM")) for item in encontrados)
        total_fbl5n = sum(_centavos(item.get("Valor FBL5N")) for item in encontrados)
        diferenca = total_xlsm - total_fbl5n
        valores_exatos = diferenca == 0 and len(encontrados) > 0
    except (ValueError, TypeError) as exc:
        total_xlsm = total_fbl5n = diferenca = 0
        valores_exatos = False
        erro_leitura_valores = str(exc)
    certificado = bool(validacao_100 and valores_exatos and not erro_leitura_valores)
    qtd_grupos = int(resultado.get("qtd_chaves", 0) or 0)
    qtd_conciliados = int(resultado.get("qtd_chaves_conciliadas", 0) or 0)
    cobertura = float(resultado.get("cobertura_fbl", 0) or 0)

    st.markdown("#### Comparação do resultado processado")
    c1, c2, c3, c4 = st.columns(4)
    if erro_leitura_valores:
        c1.metric("XLSM — vendas reconhecidas", "Não disponível")
        c2.metric("FBL5N — grupos correspondentes", "Não disponível")
        c3.metric("Diferença", "Não calculada")
    else:
        c1.metric("XLSM — vendas reconhecidas", _moeda_centavos(total_xlsm))
        c2.metric("FBL5N — grupos correspondentes", _moeda_centavos(total_fbl5n))
        c3.metric("Diferença", _moeda_centavos(diferenca))
    c4.metric("Correspondência por grupos", f"{cobertura:.2f}%")
    if erro_leitura_valores:
        st.error("Não foi possível interpretar todos os valores monetários do resultado. A evidência não será certificada. " + erro_leitura_valores)
    elif certificado:
        st.success(
            f"Comparação aprovada em 100% para {data_inicio:%d/%m/%Y} a {data_fim:%d/%m/%Y}. "
            "Todos os grupos FBL5N foram conciliados e os valores dos grupos reconhecidos coincidem até o centavo."
        )
    elif valores_exatos:
        st.warning(
            "Os valores dos grupos correspondentes coincidem, mas a validação geral não atingiu 100% "
            "ou ainda existem divergências. A evidência será registrada sem certificação de fechamento."
        )
    else:
        st.error(
            "A comparação financeira não está aprovada. Não é possível marcar esta execução como 100% conciliada. "
            f"Diferença apurada: {_moeda_centavos(diferenca)}."
        )

    st.caption(
        f"Período validado: {data_inicio:%d/%m/%Y} a {data_fim:%d/%m/%Y} | "
        f"Grupos FBL5N: {qtd_conciliados}/{qtd_grupos} | "
        f"Vendas com correspondência: {len(encontrados)} | "
        f"Executor: {email_usuario or 'usuário não identificado'}"
    )

    config_ok, faltantes = sharepoint_config_status()
    conectado = False
    if not config_ok:
        st.warning(
            "O destino SharePoint já está definido, mas faltam configurações no Streamlit Secrets: "
            + ", ".join(faltantes) + "."
        )
    else:
        conectado = renderizar_conexao_sharepoint(email_usuario)

    run_token = str(resultado.get("run_token") or "sem-token")[:20]
    arquivos = st.file_uploader(
        "Anexar print(s) da tela SAP FBL5N",
        type=["png", "jpg", "jpeg"],
        accept_multiple_files=True,
        key=f"evidencia_fbl5n_upload_{run_token}_{data_inicio.isoformat()}_{data_fim.isoformat()}",
        help="Anexe capturas feitas no computador após consultar a FBL5N no SAP, com o mesmo período da validação. Máximo de 20 MB por imagem.",
    )
    if arquivos:
        for arquivo in arquivos:
            if arquivo.size > MAX_IMAGE_BYTES:
                st.error(f"{arquivo.name}: arquivo acima do limite de 20 MB.")
            else:
                st.image(arquivo, caption=arquivo.name, use_container_width=True)

    col_upload, col_folder = st.columns([2, 1])
    with col_upload:
        enviar = st.button(
            "📤 Registrar evidência e salvar no SharePoint",
            type="primary", use_container_width=True,
            disabled=not bool(arquivos) or not config_ok or not conectado,
            key=f"evidencia_fbl5n_enviar_{run_token}_{data_inicio.isoformat()}_{data_fim.isoformat()}",
        )
    with col_folder:
        folder_url = _sp_config().get("evidence_folder_share_url", "")
        if folder_url:
            st.link_button("📂 Abrir pasta SharePoint", folder_url, use_container_width=True)

    if arquivos and (not config_ok or not conectado):
        for arquivo in arquivos:
            st.download_button(
                f"Baixar para envio manual: {arquivo.name}",
                data=arquivo.getvalue(), file_name=arquivo.name,
                mime=arquivo.type or "application/octet-stream",
                key=f"evidencia_fbl5n_manual_{run_token}_{hashlib.sha256(arquivo.getvalue()).hexdigest()[:8]}",
            )

    if enviar:
        sucesso = 0
        falhas = []
        comparacao = {
            "data_inicio": data_inicio.isoformat(),
            "data_fim": data_fim.isoformat(),
            "valor_xlsm_centavos": total_xlsm,
            "valor_fbl5n_centavos": total_fbl5n,
            "diferenca_centavos": diferenca,
            "grupos_fbl5n": qtd_grupos,
            "grupos_conciliados": qtd_conciliados,
            "cobertura_percentual": cobertura,
            "vendas_com_correspondencia": len(encontrados),
            "comparacao_valores_exatos": valores_exatos,
            "erro_leitura_valores": erro_leitura_valores,
        }
        with st.spinner("Enviando evidências ao SharePoint e registrando o histórico..."):
            for arquivo in arquivos:
                try:
                    evidencia = upload_evidencia_fbl5n(
                        conteudo=arquivo.getvalue(), nome_original=arquivo.name,
                        mime=arquivo.type or "image/png", email_usuario=email_usuario,
                        data_inicio=data_inicio, data_fim=data_fim,
                        run_token=run_token, comparacao=comparacao,
                        validacao_100=certificado,
                    )
                    sucesso += 1
                    st.success(f"Evidência enviada ao SharePoint: {evidencia['arquivo_nome']}")
                    st.link_button("Abrir imagem no SharePoint", evidencia["sharepoint_web_url"], key=f"evid_fbl5n_link_{evidencia['arquivo_hash'][:10]}")
                    if evidencia.get("historico_supabase_erro"):
                        st.warning(
                            "O arquivo está salvo no SharePoint, mas o índice do histórico central não foi atualizado: "
                            + str(evidencia["historico_supabase_erro"])
                        )
                    else:
                        st.caption("Metadados e link registrados no histórico central do período.")
                except Exception as exc:
                    falhas.append(f"{arquivo.name}: {exc}")
        if sucesso:
            st.success(f"{sucesso} evidência(s) enviada(s) e registrada(s) no histórico central.")
        for falha in falhas:
            st.error(falha)

    with st.expander("Histórico de evidências FBL5N deste período", expanded=False):
        try:
            eventos = consultar_eventos_periodo(data_inicio, data_fim, limite=5000)
            evidencias = [
                e for e in eventos
                if e.get("etapa") == "validacao_baixa_automatica"
                and e.get("evento") == "evidencia_fbl5n_sharepoint_arquivada"
            ]
            if not evidencias:
                st.info("Ainda não existem capturas arquivadas para este período.")
            else:
                evidencias.sort(key=lambda x: str(x.get("criado_em") or ""), reverse=True)
                for item in evidencias:
                    dados = item.get("dados") if isinstance(item.get("dados"), dict) else {}
                    st.markdown(
                        f"**{item.get('arquivo_nome', 'Evidência FBL5N')}** — "
                        f"{item.get('usuario', 'Usuário não identificado')} — {item.get('criado_em', '')}"
                    )
                    if dados.get("validacao_100"):
                        st.success("Validação registrada como 100% conciliada.")
                    else:
                        st.warning("Evidência arquivada com pendências de validação.")
                    url = dados.get("sharepoint_web_url")
                    if url:
                        st.link_button("Abrir evidência", url, key=f"evid_fbl5n_hist_link_{item.get('event_key', item.get('arquivo_hash', 'evid'))}")
        except Exception as exc:
            st.warning(f"Não foi possível consultar o histórico de evidências: {exc}")
