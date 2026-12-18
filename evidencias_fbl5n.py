"""Arquivo privado e auditável de evidências FBL5N via Supabase Storage.

Este módulo mantém a assinatura pública usada pelo app.py, mas não depende
Microsoft Graph, OAuth, SharePoint ou consentimento administrativo. Os binários
são enviados ao bucket privado já utilizado pelo Portal CAR; o histórico só é
marcado após confirmação do Storage e gravação do evento central.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import os
import re
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any

import streamlit as st

from historico_central import agora_sao_paulo, registrar_evento_etapa, consultar_eventos_periodo

MAX_IMAGE_BYTES = 20 * 1024 * 1024
EXTENSOES_MIME = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg"}
EVENTO_EVIDENCIA_PORTAL = "evidencia_fbl5n_supabase_arquivada"
EVENTOS_EVIDENCIA_LEGADOS = {"evidencia_fbl5n_sharepoint_arquivada"}


class EvidenceArchiveError(RuntimeError):
    """Falha controlada no arquivo privado ou no índice de auditoria."""


def _nome_seguro(texto: str, limite: int = 100) -> str:
    nome = os.path.basename(str(texto or "arquivo.png"))
    nome = re.sub(r"[^A-Za-z0-9._-]+", "_", nome).strip("._")
    return (nome or "evidencia.png")[:limite]


def upload_evidencia_fbl5n(
    *, conteudo: bytes, nome_original: str, mime: str, email_usuario: str,
    data_inicio: dt.date, data_fim: dt.date, run_token: str,
    comparacao: dict[str, Any], validacao_100: bool,
) -> dict[str, Any]:
    """Grava a imagem no Storage privado e registra seu evento auditável."""
    if not conteudo:
        raise EvidenceArchiveError("A imagem enviada está vazia.")
    if len(conteudo) > MAX_IMAGE_BYTES:
        raise EvidenceArchiveError("Cada captura deve ter no máximo 20 MB.")
    nome_original = _nome_seguro(nome_original)
    ext = os.path.splitext(nome_original)[1].lower()
    if ext not in EXTENSOES_MIME:
        raise EvidenceArchiveError("Formato de imagem não permitido. Utilize PNG ou JPG.")
    mime = EXTENSOES_MIME[ext]
    usuario = str(email_usuario or "").strip().lower()
    if not usuario or "@" not in usuario:
        raise EvidenceArchiveError("Não foi possível identificar o usuário autenticado do Portal CAR.")
    if not isinstance(data_inicio, dt.date) or not isinstance(data_fim, dt.date) or data_fim < data_inicio:
        raise EvidenceArchiveError("Período inválido para arquivar a evidência.")

    digest = hashlib.sha256(conteudo).hexdigest()
    _, _, semana = _periodo_semana(data_inicio)
    storage_path = (
        f"evidencias_sap/{data_inicio:%Y/%m}/semana_{semana:02d}/FBL5N/"
        f"{digest}_{nome_original}"
    )
    agora = agora_sao_paulo()
    from recuperacao_execucao import _upload_storage, _download_storage
    try:
        _upload_storage(storage_path, conteudo, mime)
        bytes_confirmados = _download_storage(storage_path)
        if hashlib.sha256(bytes_confirmados).hexdigest() != digest:
            raise RuntimeError("O SHA-256 do arquivo recuperado do Storage não coincide com o original.")
    except Exception as exc:
        raise EvidenceArchiveError(f"O Supabase Storage não confirmou a gravação por leitura de retorno. A evidência não foi registrada: {exc}") from exc

    evidencia = {
        "arquivo_nome": nome_original,
        "arquivo_hash": digest,
        "storage_path": storage_path,
        "storage_bucket": "portal-car-recuperacao",
        "mime": mime,
        "size": len(conteudo),
        "data_upload_sao_paulo": agora,
        "usuario": usuario,
        "periodo_inicio": data_inicio.isoformat(),
        "periodo_fim": data_fim.isoformat(),
        "run_token_validacao": str(run_token or ""),
        "validacao_100": bool(validacao_100),
        "comparacao": comparacao or {},
        "destino": "Supabase Storage privado; nenhum envio ao SharePoint foi realizado.",
    }
    token_evento = hashlib.sha256(
        f"{data_inicio}|{data_fim}|FBL5N|{digest}".encode("utf-8")
    ).hexdigest()
    try:
        evento = registrar_evento_etapa(
            etapa="validacao_baixa_automatica",
            evento=EVENTO_EVIDENCIA_PORTAL,
            status="evidencia_arquivada_100" if validacao_100 else "evidencia_arquivada_com_pendencias",
            data_inicio=data_inicio, data_fim=data_fim,
            run_token=token_evento, usuario=usuario,
            detalhe=(
                "Captura FBL5N arquivada no Storage privado do Portal CAR após comparação aprovada."
                if validacao_100 else
                "Captura FBL5N arquivada no Storage privado do Portal CAR; a validação possui ressalvas ou pendências."
            ),
            arquivo_nome=nome_original, arquivo_hash=digest,
            dados=evidencia,
        )
    except Exception as exc:
        raise EvidenceArchiveError(
            "O arquivo foi confirmado no Storage privado, mas o evento do histórico central não foi confirmado. "
            f"Caminho preservado para tentativa idempotente: {storage_path}. Erro: {exc}"
        ) from exc
    evidencia["evento_historico"] = evento
    evidencia["historico_confirmado"] = True
    return evidencia


def _periodo_semana(data: dt.date) -> tuple[dt.date, dt.date, int]:
    from historico_relatorio_semanal import periodo_semanal_mes
    return periodo_semanal_mes(data)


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
    """Interface compatível com app.py; evidências são privadas e independem do SharePoint."""
    st.markdown("---")
    st.markdown("### Evidência SAP e auditoria — FBL5N")
    st.caption(
        "Anexe a captura da tela do SAP FBL5N referente ao mesmo período. "
        "O arquivo será salvo no Storage privado do Portal CAR/Supabase; não depende de autorização Microsoft nem é enviado ao SharePoint."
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
            "Todos os grupos FBL5N foram conciliados e os valores reconhecidos coincidem até o centavo."
        )
    elif valores_exatos:
        st.warning("Os valores dos grupos correspondentes coincidem, mas a validação geral não atingiu 100% ou ainda existem divergências. A evidência será arquivada sem certificação de fechamento.")
    else:
        st.error("A comparação financeira não está aprovada. A evidência poderá ser arquivada, mas não marcará a etapa como 100%. " + f"Diferença apurada: {_moeda_centavos(diferenca)}.")

    st.caption(
        f"Período: {data_inicio:%d/%m/%Y} a {data_fim:%d/%m/%Y} | "
        f"Grupos FBL5N: {qtd_conciliados}/{qtd_grupos} | "
        f"Vendas com correspondência: {len(encontrados)} | Usuário: {email_usuario or 'não identificado'}"
    )

    run_token = str(resultado.get("run_token") or "sem-token")[:32]
    arquivos = st.file_uploader(
        "Anexar print(s) da tela SAP FBL5N",
        type=["png", "jpg", "jpeg"], accept_multiple_files=True,
        key=f"evidencia_fbl5n_upload_{run_token}_{data_inicio.isoformat()}_{data_fim.isoformat()}",
        help="Capturas feitas no SAP, com o período correspondente. Até 20 MB por imagem.",
    )
    if arquivos:
        for arquivo in arquivos:
            if arquivo.size > MAX_IMAGE_BYTES:
                st.error(f"{arquivo.name}: arquivo acima do limite de 20 MB.")
            else:
                st.image(arquivo, caption=arquivo.name, use_container_width=True)

    enviar = st.button(
        "📤 Salvar evidência no Portal CAR (Storage privado)",
        type="primary", use_container_width=True,
        disabled=not bool(arquivos) or not bool(email_usuario),
        key=f"evidencia_fbl5n_enviar_{run_token}_{data_inicio.isoformat()}_{data_fim.isoformat()}",
    )
    if enviar:
        comparacao = {
            "data_inicio": data_inicio.isoformat(), "data_fim": data_fim.isoformat(),
            "valor_xlsm_centavos": total_xlsm, "valor_fbl5n_centavos": total_fbl5n,
            "diferenca_centavos": diferenca, "grupos_fbl5n": qtd_grupos,
            "grupos_conciliados": qtd_conciliados, "cobertura_percentual": cobertura,
            "vendas_com_correspondencia": len(encontrados),
            "comparacao_valores_exatos": valores_exatos,
            "validacao_100": certificado, "erro_leitura_valores": erro_leitura_valores,
        }
        salvos = 0
        falhas = []
        with st.spinner("Salvando evidências no Storage privado e registrando o histórico do período..."):
            for arquivo in arquivos:
                if int(getattr(arquivo, "size", 0) or 0) > MAX_IMAGE_BYTES:
                    falhas.append(f"{arquivo.name}: limite de 20 MB excedido.")
                    continue
                try:
                    evidencia = upload_evidencia_fbl5n(
                        conteudo=arquivo.getvalue(), nome_original=arquivo.name,
                        mime=arquivo.type or "image/png", email_usuario=email_usuario,
                        data_inicio=data_inicio, data_fim=data_fim,
                        run_token=run_token, comparacao=comparacao,
                        validacao_100=certificado,
                    )
                    salvos += 1
                    st.success(f"Evidência arquivada e indexada no histórico: {evidencia['arquivo_nome']}.")
                    st.caption(f"SHA-256: {evidencia['arquivo_hash']} · Storage: {evidencia['storage_path']}")
                except Exception as exc:
                    falhas.append(f"{arquivo.name}: {exc}")
        if salvos:
            st.success(f"{salvos} evidência(s) efetivamente confirmada(s) no Storage e no histórico central.")
        for falha in falhas:
            st.error(falha)

    with st.expander("Histórico de evidências FBL5N deste período", expanded=False):
        try:
            eventos = consultar_eventos_periodo(data_inicio, data_fim, limite=5000)
            evidencias = [
                e for e in eventos
                if e.get("etapa") == "validacao_baixa_automatica"
                and e.get("evento") in ({EVENTO_EVIDENCIA_PORTAL} | EVENTOS_EVIDENCIA_LEGADOS)
            ]
            if not evidencias:
                st.info("Ainda não existem capturas arquivadas para este período.")
            else:
                evidencias.sort(key=lambda x: str(x.get("criado_em") or ""), reverse=True)
                from recuperacao_execucao import _download_storage
                for idx, item in enumerate(evidencias):
                    dados = item.get("dados") if isinstance(item.get("dados"), dict) else {}
                    st.markdown(f"**{item.get('arquivo_nome', 'Evidência FBL5N')}** — {item.get('usuario', 'Usuário não identificado')} — {item.get('criado_em', '')}")
                    if item.get("status") == "evidencia_arquivada_100" or dados.get("validacao_100"):
                        st.success("Comparação registrada como 100% conciliada nesta execução.")
                    else:
                        st.warning("Evidência arquivada com pendências de validação; não certifica fechamento em 100%.")
                    storage_path = str(dados.get("storage_path") or "")
                    if storage_path:
                        try:
                            conteudo = _download_storage(storage_path)
                            st.download_button(
                                "⬇️ Baixar evidência arquivada", data=conteudo,
                                file_name=str(item.get("arquivo_nome") or "Evidencia_FBL5N.png"),
                                mime=str(dados.get("mime") or "image/png"),
                                key=f"evid_fbl5n_download_{item.get('event_key', idx)}",
                            )
                        except Exception as exc:
                            st.error(f"Arquivo consta no histórico, mas não foi possível baixá-lo do Storage: {exc}")
                    elif (dados.get("sharepoint_web_url") or ""):
                        st.link_button("Abrir registro legado no SharePoint", dados["sharepoint_web_url"], key=f"evid_fbl5n_legacy_{item.get('event_key', idx)}")
        except Exception as exc:
            st.warning(f"Não foi possível consultar o histórico de evidências: {exc}")
