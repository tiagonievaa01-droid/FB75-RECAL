"""Histórico central por período e transação do S.I.N. Portal CAR.

Camada de auditoria independente dos motores de conciliação. As integrações devem
ser chamadas em modo best-effort: indisponibilidade do histórico nunca interrompe
uma validação, baixa ou lançamento operacional.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import re
import unicodedata
import zipfile
import xml.etree.ElementTree as ET
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any

import requests

TABELA_TRANSACOES = "portal_car_transacoes"
TABELA_EVENTOS = "portal_car_eventos"


# Tabelas de estado global e lotes colaborativos da Recalendarização.
TABELA_FLUXO_ETAPAS = "portal_car_fluxo_etapas"
TABELA_FLUXO_CONTROLE = "portal_car_fluxo_controle"
TABELA_RECAL_LOTES = "portal_car_recal_lotes"
TABELA_RECAL_DOCS = "portal_car_recal_docs"


def _rest_get_local(tabela: str, params: dict[str, Any]) -> list[dict[str, Any]]:
    base_url, key = _supabase_config_local()
    response = requests.get(
        f"{base_url}/rest/v1/{tabela}",
        headers=_headers_json_local(key), params=params, timeout=25,
    )
    if not response.ok:
        raise RuntimeError(f"Falha ao consultar {tabela} no Supabase (HTTP {response.status_code}).")
    resultado = response.json()
    return resultado if isinstance(resultado, list) else []


def _rest_upsert_local(tabela: str, payload: dict[str, Any], conflito: str) -> list[dict[str, Any]]:
    base_url, key = _supabase_config_local()
    headers = _headers_json_local(key)
    headers["Prefer"] = "resolution=merge-duplicates,return=representation"
    response = requests.post(
        f"{base_url}/rest/v1/{tabela}", headers=headers,
        params={"on_conflict": conflito}, json=payload, timeout=35,
    )
    if not response.ok:
        raise RuntimeError(f"Falha ao gravar {tabela} no Supabase (HTTP {response.status_code}). Execute o SQL de sincronização compartilhada.")
    resultado = response.json() if response.content else []
    return resultado if isinstance(resultado, list) else []


def _descobrir_ultimo_periodo_com_historico() -> dict[str, Any] | None:
    """Recupera o último período persistido quando ainda não existe ponte global."""
    try:
        eventos = _rest_get_local(TABELA_EVENTOS, {
            "select": "periodo_inicio,periodo_fim,usuario,criado_em",
            "etapa": "eq.montar_dados",
            "evento": "eq.montagem_concluida_snapshot",
            "status": "eq.snapshot_registrado",
            "order": "criado_em.desc", "limit": "1",
        })
        if eventos:
            return eventos[0]
    except Exception:
        pass
    # Compatibilidade com o histórico semanal legado, caso o evento central
    # ainda não tenha sido gravado na versão anterior do portal.
    try:
        rows = _rest_get_local("historico_relatorios_semanais", {
            "select": "data_inicio,data_fim,usuario,gerado_em",
            "order": "gerado_em.desc", "limit": "1",
        })
        if rows:
            item = rows[0]
            return {
                "periodo_inicio": item.get("data_inicio"),
                "periodo_fim": item.get("data_fim"),
                "atualizado_por": item.get("usuario", ""),
                "atualizado_em": item.get("gerado_em", ""),
            }
    except Exception:
        pass
    return None


def consultar_periodo_ativo_global() -> dict[str, Any] | None:
    """Retorna o período operacional global; reconstitui legado se necessário."""
    rows = _rest_get_local(TABELA_FLUXO_CONTROLE, {
        "select": "id,periodo_inicio,periodo_fim,data_ref,atualizado_por,atualizado_em",
        "id": "eq.principal", "limit": "1",
    })
    if rows:
        return rows[0]
    legado = _descobrir_ultimo_periodo_com_historico()
    if not legado:
        return None
    try:
        inicio = dt.date.fromisoformat(str(legado.get("periodo_inicio"))[:10])
        fim = dt.date.fromisoformat(str(legado.get("periodo_fim"))[:10])
        if fim < inicio:
            return None
        return salvar_periodo_ativo_global(
            data_inicio=inicio, data_fim=fim,
            usuario=str(legado.get("usuario") or legado.get("atualizado_por") or ""),
        )
    except Exception:
        return None


def salvar_periodo_ativo_global(
    *, data_inicio: dt.date, data_fim: dt.date, usuario: str = "", data_ref: dt.date | None = None,
) -> dict[str, Any]:
    """Publica no banco o período que governa os cadeados para todos os usuários."""
    if not data_inicio or not data_fim or data_fim < data_inicio:
        raise ValueError("Período global inválido.")
    row = {
        "id": "principal", "periodo_inicio": data_inicio.isoformat(),
        "periodo_fim": data_fim.isoformat(), "data_ref": (data_ref or data_inicio).isoformat(),
        "atualizado_por": (usuario or "").strip().lower(), "atualizado_em": agora_sao_paulo(),
    }
    rows = _rest_upsert_local(TABELA_FLUXO_CONTROLE, row, "id")
    return rows[0] if rows else row


def salvar_estado_etapa_periodo(
    *, data_inicio: dt.date, data_fim: dt.date, etapa: str, concluida: bool,
    token: str = "", detalhe: str = "", usuario: str = "",
) -> dict[str, Any]:
    """Upsert transacional do estado de uma etapa no período operacional."""
    if not etapa or data_fim < data_inicio:
        raise ValueError("Etapa ou período inválido para o fluxo compartilhado.")
    row = {
        "periodo_inicio": data_inicio.isoformat(), "periodo_fim": data_fim.isoformat(),
        "etapa": str(etapa), "concluida": bool(concluida), "token": token or "",
        "detalhe": detalhe or "", "usuario": (usuario or "").strip().lower(),
        "atualizado_em": agora_sao_paulo(),
    }
    rows = _rest_upsert_local(TABELA_FLUXO_ETAPAS, row, "periodo_inicio,periodo_fim,etapa")
    return rows[0] if rows else row


def consultar_estado_etapas_periodo(data_inicio: dt.date, data_fim: dt.date) -> dict[str, dict[str, Any]]:
    """Consulta em uma única leitura as etapas compartilhadas do período."""
    rows = _rest_get_local(TABELA_FLUXO_ETAPAS, {
        "select": "etapa,concluida,token,detalhe,usuario,atualizado_em",
        "periodo_inicio": f"eq.{data_inicio.isoformat()}",
        "periodo_fim": f"eq.{data_fim.isoformat()}",
        "limit": "100",
    })
    return {str(row.get("etapa")): row for row in rows if row.get("etapa")}


_MAPA_EVENTOS_FLUXO = {
    "montar_dados": (("montar_dados", "montagem_concluida_snapshot"),),
    "validacao_equals": (("validacao_equals", "resultado_validacao_equals"),),
    "validacao_baixa_automatica": (("validacao_baixa_automatica", "resultado_validacao_fbl5n"),),
    # Somente a auditoria pós-execução confirma FB75. A pré-validação não é lançamento SAP.
    "fb75": (("fb75_auditoria", "baixa_manual_confirmada"),),
    "validacao_sap": (("validacao_sap", "check_baixas_sap_concluido"),),
    "recalendarizacao": (
        ("recalendarizacao", "recalendarizacao_confirmada"),
        ("recalendarizacao", "recalendarizacao_recuperada_lote_certificado"),
    ),
    "validacao_sap_adq": (("validacao_sap_adq", "resultado_validacao_sap_adq"),),
}


def _evento_confirma_etapa(nome_etapa: str, evento: dict[str, Any]) -> bool:
    status = str(evento.get("status") or "").strip().lower()
    dados = evento.get("dados") or {}
    if not isinstance(dados, dict):
        dados = {}
    if nome_etapa == "montar_dados":
        return status == "snapshot_registrado"
    if nome_etapa == "validacao_equals":
        # O motor atual permite liberação com ressalvas após justificativas
        # explícitas e reprocessamento, sem apagar o registro das divergências.
        return status in {"conciliado_100", "liberado_com_ressalvas"}
    if nome_etapa == "validacao_baixa_automatica":
        return status == "baixa_automatica_confirmada" and bool(dados.get("baixa_100"))
    if nome_etapa == "fb75":
        # A pré-validação FB75 só libera a execução; a confirmação real vem da auditoria.
        return (
            str(evento.get("etapa") or "") == "fb75_auditoria"
            and status == "baixa_manual_confirmada"
            and _inteiro_recal(dados.get("alteradas")) is not None
            and _inteiro_recal(dados.get("alteradas")) > 0
        )
    if nome_etapa == "validacao_sap":
        return status == "conciliado_100"
    if nome_etapa == "recalendarizacao":
        if evento.get("evento") == "recalendarizacao_recuperada_lote_certificado":
            return status == "reconhecida_por_lote_certificado" and bool(dados.get("lote_id"))
        return status == "confirmada_pelo_operador"
    if nome_etapa == "validacao_sap_adq":
        return status == "conciliado_100"
    return False


def _instante_evento_fluxo(evento: dict[str, Any]) -> float:
    """Converte o timestamp ISO do evento para comparação cronológica segura."""
    bruto = str(evento.get("criado_em") or "").strip()
    if not bruto:
        return 0.0
    try:
        valor = dt.datetime.fromisoformat(bruto.replace("Z", "+00:00"))
        if valor.tzinfo is None:
            valor = valor.replace(tzinfo=dt.timezone.utc)
        return valor.timestamp()
    except Exception:
        return 0.0


def sincronizar_estado_fluxo_com_eventos(
    data_inicio: dt.date, data_fim: dt.date,
) -> dict[str, dict[str, Any]]:
    """Reconstrói somente etapas ausentes usando eventos imutáveis já gravados.

    Um registro de etapa que já existe (inclusive concluida=False) prevalece.
    Para estados legados ainda ausentes, a conclusão só é recuperada quando o
    evento da etapa foi confirmado e nenhum evento posterior de etapa anterior
    tornou aquela conclusão obsoleta. Isso impede que uma validação antiga
    reabra etapas após uma nova montagem/revalidação do fluxo.
    """
    existentes = consultar_estado_etapas_periodo(data_inicio, data_fim)
    ausentes = set(_MAPA_EVENTOS_FLUXO) - set(existentes)
    if not ausentes:
        return existentes
    eventos = consultar_eventos_periodo(data_inicio, data_fim, limite=5000)
    por_etapa: dict[str, dict[str, Any]] = {}
    for item in eventos:
        etapa_evento = str(item.get("etapa") or "")
        evento_nome = str(item.get("evento") or "")
        for nome, especificacoes in _MAPA_EVENTOS_FLUXO.items():
            if nome not in ausentes:
                continue
            if (etapa_evento, evento_nome) not in especificacoes:
                continue
            # A consulta é cronológica; a ocorrência mais recente de qualquer
            # evento reconhecido para a etapa governa a reconstrução.
            anterior = por_etapa.get(nome)
            if anterior is None or _instante_evento_fluxo(item) >= _instante_evento_fluxo(anterior):
                por_etapa[nome] = item

    ordem = list(_MAPA_EVENTOS_FLUXO)
    for nome, evento in por_etapa.items():
        concluida = _evento_confirma_etapa(nome, evento)
        detalhe = str(evento.get("detalhe") or "Estado reconstruído do histórico central.")
        if concluida:
            indice = ordem.index(nome)
            instante_atual = _instante_evento_fluxo(evento)
            for anterior in ordem[:indice]:
                evento_anterior = por_etapa.get(anterior)
                if evento_anterior is not None:
                    anterior_ok = _evento_confirma_etapa(anterior, evento_anterior)
                    instante_anterior = _instante_evento_fluxo(evento_anterior)
                else:
                    registro_anterior = existentes.get(anterior) or {}
                    anterior_ok = bool(registro_anterior.get("concluida"))
                    instante_anterior = _instante_evento_fluxo({"criado_em": registro_anterior.get("atualizado_em")})
                if not anterior_ok:
                    concluida = False
                    detalhe = f"Conclusão não recuperada: falta confirmação válida da etapa anterior ({anterior})."
                    break
                if instante_atual and instante_anterior and instante_anterior > instante_atual:
                    concluida = False
                    detalhe = f"Conclusão antiga invalidada por nova execução posterior da etapa ({anterior})."
                    break
        salvar_estado_etapa_periodo(
            data_inicio=data_inicio, data_fim=data_fim, etapa=nome,
            concluida=concluida,
            token=str(evento.get("run_token") or ""),
            detalhe=detalhe,
            usuario=str(evento.get("usuario") or ""),
        )
    return consultar_estado_etapas_periodo(data_inicio, data_fim)


def _validar_caminho_recal(path: str) -> list[str]:
    partes = [p for p in str(path or "").strip("/").split("/") if p]
    if not partes or partes[0] != "lotes" or len(partes) > 4:
        raise ValueError("Caminho de armazenamento da Recalendarização inválido.")
    if any(not re.fullmatch(r"[A-Za-z0-9_.-]{1,100}", p) for p in partes):
        raise ValueError("Identificador inválido no armazenamento da Recalendarização.")
    if len(partes) >= 3 and partes[2] not in {"linhas", "feito"}:
        raise ValueError("Coleção inválida no armazenamento da Recalendarização.")
    return partes


def _recal_lote(id_lote: str) -> dict[str, Any] | None:
    rows = _rest_get_local(TABELA_RECAL_LOTES, {"select": "id,dados,criado_em,atualizado_em", "id": f"eq.{id_lote}", "limit": "1"})
    if not rows:
        return None
    dados = rows[0].get("dados") or {}
    return dados if isinstance(dados, dict) else {}


def _recal_lista_docs(id_lote: str, colecao: str) -> list[dict[str, Any]]:
    rows = _rest_get_local(TABELA_RECAL_DOCS, {
        "select": "documento_id,dados", "lote_id": f"eq.{id_lote}",
        "colecao": f"eq.{colecao}", "order": "documento_id.asc", "limit": "20000",
    })
    return [{"id": str(r.get("documento_id", "")), "data": r.get("dados") or {}} for r in rows]


def _decimal_recal_centavos(valor: Any) -> int | None:
    """Converte valores de lote/transação para centavos sem tolerância financeira."""
    if valor is None or isinstance(valor, bool):
        return None
    bruto = str(valor).strip().replace("R$", "").replace(" ", "")
    if not bruto:
        return None
    if "," in bruto and "." in bruto:
        if bruto.rfind(",") > bruto.rfind("."):
            bruto = bruto.replace(".", "").replace(",", ".")
        else:
            bruto = bruto.replace(",", "")
    elif "," in bruto:
        bruto = bruto.replace(",", ".")
    try:
        decimal = Decimal(bruto).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        return int(decimal * 100)
    except (InvalidOperation, ValueError):
        return None


def _inteiro_recal(valor: Any) -> int | None:
    if valor is None:
        return None
    try:
        numero = Decimal(str(valor).strip().replace(",", "."))
        if numero != numero.to_integral_value():
            return None
        return int(numero)
    except (InvalidOperation, ValueError):
        return None


def _linhas_lote_recal(docs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Expande os documentos da coleção `linhas` sem alterar o armazenamento."""
    linhas: list[dict[str, Any]] = []
    for documento in docs:
        dados = documento.get("data") or {}
        if not isinstance(dados, dict):
            continue
        rows = dados.get("rows")
        if isinstance(rows, list):
            linhas.extend(row for row in rows if isinstance(row, dict))
        elif any(chave in dados for chave in ("rf", "d", "t", "v")):
            linhas.append(dados)
    return linhas


def validar_lote_recalendarizacao_certificado(
    data_inicio: dt.date, data_fim: dt.date, *, limite_lotes: int = 100,
) -> dict[str, Any]:
    """Localiza e valida um lote certificado já existente para uma semana.

    A associação do lote ao período não depende de um campo de período no lote
    (essa informação não existe no esquema atual). Ela é comprovada relacionando
    cada pedido do lote à transação da mesma adquirente no período informado,
    conferindo unicidade, número de parcelas e soma exata em centavos.

    A função é somente leitura. Não grava, reaplica ou altera documentos/lotes.
    """
    if not isinstance(data_inicio, dt.date) or not isinstance(data_fim, dt.date) or data_fim < data_inicio:
        raise ValueError("Período inválido para validar a Recalendarização.")

    transacoes = consultar_transacoes_periodo(data_inicio, data_fim, limite=50000)
    if not transacoes:
        return {"validado": False, "motivo": "Nenhuma transação histórica foi encontrada para o período informado."}

    transacoes_por_chave: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for transacao in transacoes:
        payload = transacao.get("payload") or {}
        if not isinstance(payload, dict):
            continue
        adquirente = _normalizar_texto(payload.get("ADQUIRENTE") or transacao.get("adquirente"))
        pedido = _normalizar_texto(payload.get("PEDIDOS") or transacao.get("pedido"))
        if not adquirente or not pedido:
            continue
        transacoes_por_chave.setdefault((adquirente, pedido), []).append(transacao)

    lotes = _rest_get_local(TABELA_RECAL_LOTES, {
        "select": "id,dados,criado_em,atualizado_em,criado_por",
        "order": "criado_em.desc", "limit": str(max(1, min(int(limite_lotes), 500))),
    })
    aprovados: list[dict[str, Any]] = []
    candidatos_certificados = 0

    for cabecalho in lotes:
        lote_id = str(cabecalho.get("id") or "").strip()
        dados_lote = cabecalho.get("dados") or {}
        if not lote_id or not isinstance(dados_lote, dict):
            continue
        if _normalizar_texto(dados_lote.get("status")) != "CERTIFICADO":
            continue
        candidatos_certificados += 1

        docs = _recal_lista_docs(lote_id, "linhas")
        linhas = _linhas_lote_recal(docs)
        conf = dados_lote.get("conf") if isinstance(dados_lote.get("conf"), dict) else {}
        grupos = dados_lote.get("C") if isinstance(dados_lote.get("C"), list) else []
        erros = conf.get("erros") if isinstance(conf.get("erros"), list) else []
        reaplicar = conf.get("reaplicar") if isinstance(conf.get("reaplicar"), list) else []
        manual = dados_lote.get("manual") if isinstance(dados_lote.get("manual"), list) else []

        # A certificação precisa cobrir exatamente todos os documentos guardados.
        if not linhas or not grupos:
            continue
        qtd_linhas = len(linhas)
        if _inteiro_recal(conf.get("ok")) != qtd_linhas:
            continue
        if any(_inteiro_recal(conf.get(campo)) != 0 for campo in ("faltando", "diferentes", "naoAlteradas")):
            continue
        if erros or reaplicar or manual:
            continue
        if _inteiro_recal(dados_lote.get("feitos")) != len(grupos):
            continue

        documentos_sap: list[str] = []
        grupos_lote: dict[str, dict[str, Any]] = {}
        pedidos_lote: dict[tuple[str, str], dict[str, Any]] = {}
        estrutura_ok = True
        for linha in linhas:
            adquirente = _normalizar_texto(linha.get("t"))
            pedido = _normalizar_texto(linha.get("rf"))
            documento = _normalizar_texto(linha.get("d"))
            valor_centavos = _decimal_recal_centavos(linha.get("v"))
            if not adquirente or not pedido or not documento or valor_centavos is None:
                estrutura_ok = False
                break
            documentos_sap.append(documento)
            chave = (adquirente, pedido)
            grupo = pedidos_lote.setdefault(chave, {"linhas": 0, "valor_centavos": 0, "documentos": []})
            grupo["linhas"] += 1
            grupo["valor_centavos"] += valor_centavos
            grupo["documentos"].append(documento)
            resumo_adq = grupos_lote.setdefault(adquirente, {"linhas": 0, "valor_centavos": 0, "pedidos": set(), "documentos": []})
            resumo_adq["linhas"] += 1
            resumo_adq["valor_centavos"] += valor_centavos
            resumo_adq["pedidos"].add(pedido)
            resumo_adq["documentos"].append(documento)
        if not estrutura_ok or len(set(documentos_sap)) != qtd_linhas:
            continue

        # Confere também os totais gravados nos grupos C1/C2/C3 do próprio lote.
        grupos_certificados: dict[str, dict[str, Any]] = {}
        for grupo in grupos:
            if not isinstance(grupo, dict):
                estrutura_ok = False
                break
            adquirente = _normalizar_texto(grupo.get("adq"))
            if not adquirente or adquirente in grupos_certificados:
                estrutura_ok = False
                break
            grupos_certificados[adquirente] = grupo
        if not estrutura_ok or set(grupos_certificados) != set(grupos_lote):
            continue
        for adquirente, resumo in grupos_lote.items():
            grupo_certificado = grupos_certificados[adquirente]
            docs_grupo = grupo_certificado.get("docs") if isinstance(grupo_certificado.get("docs"), list) else []
            valor_grupo = _decimal_recal_centavos(grupo_certificado.get("valor"))
            docs_lote_grupo = {str(x).strip() for x in resumo["documentos"]}
            docs_certificados_grupo = {str(x).strip() for x in docs_grupo}
            if (
                _inteiro_recal(grupo_certificado.get("linhas")) != resumo["linhas"]
                or len(docs_grupo) != resumo["linhas"]
                or len(docs_certificados_grupo) != len(docs_grupo)
                or docs_certificados_grupo != docs_lote_grupo
                or valor_grupo != resumo["valor_centavos"]
            ):
                estrutura_ok = False
                break
        if not estrutura_ok:
            continue

        divergencias: list[str] = []
        for (adquirente, pedido), resumo in pedidos_lote.items():
            correspondentes = transacoes_por_chave.get((adquirente, pedido), [])
            if len(correspondentes) != 1:
                divergencias.append(f"Pedido {pedido}: {len(correspondentes)} transação(ões) correspondente(s).")
                continue
            payload = correspondentes[0].get("payload") or {}
            if not isinstance(payload, dict):
                divergencias.append(f"Pedido {pedido}: payload da transação inválido.")
                continue
            valor_transacao = _decimal_recal_centavos(payload.get("VALOR"))
            parcelas = _inteiro_recal(payload.get("PARCELAS"))
            if parcelas != resumo["linhas"]:
                divergencias.append(
                    f"Pedido {pedido}: {resumo['linhas']} linha(s) no lote versus {parcelas!r} parcela(s) na transação."
                )
            if valor_transacao != resumo["valor_centavos"]:
                divergencias.append(
                    f"Pedido {pedido}: valor do lote {resumo['valor_centavos']} centavos versus transação {valor_transacao!r}."
                )

        if divergencias:
            continue

        total_centavos = sum(item["valor_centavos"] for item in pedidos_lote.values())
        resumo_lote = dados_lote.get("resumo") if isinstance(dados_lote.get("resumo"), dict) else {}
        valor_resumo = _decimal_recal_centavos(resumo_lote.get("valor"))
        linhas_resumo = _inteiro_recal(resumo_lote.get("linhas"))
        vendas_resumo = _inteiro_recal(resumo_lote.get("vendas"))
        resumo_inconsistente = (
            valor_resumo != total_centavos
            or linhas_resumo != qtd_linhas
            or vendas_resumo != len(pedidos_lote)
        )
        aprovados.append({
            "validado": True,
            "lote_id": lote_id,
            "status": "certificado",
            "criado_em": cabecalho.get("criado_em") or dados_lote.get("criadoEm"),
            "atualizado_em": cabecalho.get("atualizado_em"),
            "criado_por": cabecalho.get("criado_por") or dados_lote.get("criadoPor"),
            "ultimo": dados_lote.get("ultimo") if isinstance(dados_lote.get("ultimo"), dict) else {},
            "periodo_inicio": data_inicio.isoformat(),
            "periodo_fim": data_fim.isoformat(),
            "quantidade_pedidos": len(pedidos_lote),
            "quantidade_linhas": qtd_linhas,
            "quantidade_documentos_unicos": len(set(documentos_sap)),
            "valor_total_centavos": total_centavos,
            "valor_total": float(Decimal(total_centavos) / Decimal(100)),
            "adquirentes": {
                nome: {
                    "pedidos": len(item["pedidos"]),
                    "linhas": item["linhas"],
                    "valor_centavos": item["valor_centavos"],
                    "valor": float(Decimal(item["valor_centavos"]) / Decimal(100)),
                }
                for nome, item in grupos_lote.items()
            },
            "conferencias": {
                "status_certificado": True,
                "confirmacoes": _inteiro_recal(conf.get("ok")) or 0,
                "faltando": _inteiro_recal(conf.get("faltando")) or 0,
                "diferentes": _inteiro_recal(conf.get("diferentes")) or 0,
                "nao_alteradas": _inteiro_recal(conf.get("naoAlteradas")) or 0,
                "erros": 0,
                "pedidos_com_transacao_unica": len(pedidos_lote),
                "pedidos_com_parcelas_conferentes": len(pedidos_lote),
                "pedidos_com_valores_conferentes": len(pedidos_lote),
                "documentos_unicos": len(set(documentos_sap)),
            },
            "resumo_original_inconsistente": bool(resumo_inconsistente),
            "resumo_original": {
                "valor_centavos": valor_resumo,
                "linhas": linhas_resumo,
                "vendas": vendas_resumo,
            },
        })

    if len(aprovados) == 1:
        return aprovados[0]
    if len(aprovados) > 1:
        return {
            "validado": False,
            "motivo": "Mais de um lote certificado corresponde integralmente às transações deste período. A recuperação automática foi bloqueada por ambiguidade.",
            "lotes_candidatos": [item["lote_id"] for item in aprovados],
        }
    return {
        "validado": False,
        "motivo": (
            "Nenhum lote certificado passou em todas as verificações para este período."
            if candidatos_certificados else
            "Não há lotes certificados disponíveis no histórico compartilhado."
        ),
        "lotes_certificados_analisados": candidatos_certificados,
    }



def validar_etapas_concluidas_semana(
    data_inicio: dt.date, data_fim: dt.date,
) -> dict[str, Any]:
    """Valida evidências preexistentes para restaurar apenas FB75, Check SAP e Recal.

    É somente leitura. Não reexecuta motores, não altera transações, documentos SAP
    ou lotes. A recuperação só é liberada se os eventos de auditoria/fechamento e
    o lote certificado passarem pelas conferências estruturais e financeiras.
    """
    if not isinstance(data_inicio, dt.date) or not isinstance(data_fim, dt.date) or data_fim < data_inicio:
        raise ValueError("Período inválido para recuperação das etapas concluídas.")

    eventos = consultar_eventos_periodo(data_inicio, data_fim, limite=5000)

    def ultimo(etapa: str, evento: str, status: str | None = None) -> dict[str, Any] | None:
        candidatos = [
            item for item in eventos
            if item.get("etapa") == etapa
            and item.get("evento") == evento
            and (status is None or str(item.get("status") or "").lower() == status)
        ]
        return max(candidatos, key=lambda x: str(x.get("criado_em") or "")) if candidatos else None

    fb75 = ultimo("fb75_auditoria", "baixa_manual_confirmada", "baixa_manual_confirmada")
    if not fb75:
        return {"validado": False, "motivo": "Não existe auditoria FB75 pós-execução confirmando os créditos manuais."}
    dados_fb75 = fb75.get("dados") if isinstance(fb75.get("dados"), dict) else {}
    alteradas = _inteiro_recal(dados_fb75.get("alteradas")) or 0
    credito_manual = _inteiro_recal(dados_fb75.get("credito_manual")) or 0
    if alteradas <= 0 or credito_manual != alteradas or not str(fb75.get("run_token") or "").strip():
        return {"validado": False, "motivo": "A auditoria FB75 não comprova integralmente as linhas manuais atualizadas."}

    check = ultimo("validacao_sap", "check_baixas_sap_concluido", "conciliado_100")
    if not check:
        return {"validado": False, "motivo": "Não existe evento do Check das Baixas SAP com status conciliado_100."}
    if not str(check.get("run_token") or "").strip():
        return {"validado": False, "motivo": "O evento do Check SAP não contém token de execução auditável."}
    if str(check.get("criado_em") or "") < str(fb75.get("criado_em") or ""):
        return {"validado": False, "motivo": "O Check SAP é anterior à auditoria FB75; não é possível comprovar que inclui os lançamentos manuais."}
    dados_check = check.get("dados") if isinstance(check.get("dados"), dict) else {}
    totais = dados_check.get("totais") if isinstance(dados_check.get("totais"), dict) else {}
    def numero(campo: str) -> Decimal | None:
        bruto = totais.get(campo)
        if bruto is None:
            return None
        try:
            return Decimal(str(bruto)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        except Exception:
            return None
    chaves_financeiras = ("val_3n", "val_5n", "val_adq", "val_sap")
    if any(numero(campo) is None for campo in chaves_financeiras):
        return {"validado": False, "motivo": "O evento do Check SAP não contém todos os totais financeiros necessários."}
    total_sap = numero("val_3n") + numero("val_5n")
    if (
        total_sap != numero("val_sap")
        or numero("val_sap") != numero("val_adq")
        or _inteiro_recal(totais.get("dif_sap_adq")) != 0
        or _inteiro_recal(dados_check.get("divergencias")) != 0
        or _inteiro_recal(totais.get("auth_adq")) != _inteiro_recal(totais.get("auth_sap"))
        or _inteiro_recal(totais.get("auth_3n")) is None
        or _inteiro_recal(totais.get("auth_5n")) is None
        or _inteiro_recal(totais.get("auth_3n")) + _inteiro_recal(totais.get("auth_5n")) != _inteiro_recal(totais.get("auth_sap"))
        or _inteiro_recal(totais.get("parc_adq")) != _inteiro_recal(totais.get("parc_sap"))
        or _inteiro_recal(totais.get("parc_3n")) is None
        or _inteiro_recal(totais.get("parc_5n")) is None
        or _inteiro_recal(totais.get("parc_3n")) + _inteiro_recal(totais.get("parc_5n")) != _inteiro_recal(totais.get("parc_sap"))
    ):
        return {"validado": False, "motivo": "Os totais ou as quantidades registradas no Check SAP não comprovam conciliação integral."}

    fechamento = ultimo("validacao_sap", "fechamento_semanal_check", "fechamento_concluido")
    if not fechamento:
        return {"validado": False, "motivo": "O evento de fechamento semanal concluído não foi encontrado."}
    if str(fechamento.get("criado_em") or "") < str(check.get("criado_em") or ""):
        return {"validado": False, "motivo": "O fechamento semanal é anterior ao Check SAP conciliado; recuperação bloqueada."}

    lote = validar_lote_recalendarizacao_certificado(data_inicio, data_fim)
    if not lote.get("validado"):
        return {"validado": False, "motivo": lote.get("motivo") or "O lote certificado não passou na conferência integral."}
    if (
        lote.get("quantidade_pedidos") != 62
        or lote.get("quantidade_linhas") != 357
        or lote.get("valor_total_centavos") != 38601907
    ):
        return {"validado": False, "motivo": "O lote encontrado não corresponde ao conjunto de 62 pedidos, 357 documentos e R$ 386.019,07 já auditado para a Semana 2."}

    evento_recal_existente = ultimo(
        "recalendarizacao", "recalendarizacao_recuperada_lote_certificado",
        "reconhecida_por_lote_certificado",
    )
    if evento_recal_existente and str(evento_recal_existente.get("run_token") or "") != str(lote.get("lote_id") or ""):
        return {"validado": False, "motivo": "Já existe evento de recuperação associado a outro lote certificado; revisão manual necessária."}

    return {
        "validado": True,
        "fb75": {
            "evento_id": fb75.get("id"), "run_token": fb75.get("run_token"),
            "criado_em": fb75.get("criado_em"), "usuario": fb75.get("usuario"),
            "alteradas": alteradas, "credito_manual": credito_manual,
        },
        "check": {
            "evento_id": check.get("id"), "run_token": check.get("run_token"),
            "criado_em": check.get("criado_em"), "usuario": check.get("usuario"),
            "totais": {k: float(numero(k)) for k in chaves_financeiras},
            "divergencias": _inteiro_recal(dados_check.get("divergencias")) or 0,
        },
        "fechamento": {
            "evento_id": fechamento.get("id"), "run_token": fechamento.get("run_token"),
            "criado_em": fechamento.get("criado_em"), "usuario": fechamento.get("usuario"),
        },
        "lote": lote,
        "recal_evento_existente": bool(evento_recal_existente),
    }


def recuperar_etapas_concluidas_semana(
    data_inicio: dt.date, data_fim: dt.date, *, usuario: str,
) -> dict[str, Any]:
    """Restaura os estados perdidos usando apenas evidências reais já existentes.

    Recupera FB75, Check SAP e Recalendarização; não altera Montagem, Equals,
    Baixa Automática, SAP x ADQ, transações, documentos SAP ou lotes.
    Faz leitura de retorno de evento e das três linhas de fluxo antes de retornar ok.
    """
    usuario = str(usuario or "").strip().lower()
    if not usuario:
        raise ValueError("Usuário autenticado não identificado; recuperação não executada.")

    evidencias = validar_etapas_concluidas_semana(data_inicio, data_fim)
    if not evidencias.get("validado"):
        return {"ok": False, "motivo": evidencias.get("motivo") or "As evidências não passaram na validação."}

    lote = evidencias["lote"]
    lote_id = str(lote["lote_id"])
    eventos = consultar_eventos_periodo(data_inicio, data_fim, limite=5000)
    ja_evento = next((
        e for e in eventos
        if e.get("etapa") == "recalendarizacao"
        and e.get("evento") == "recalendarizacao_recuperada_lote_certificado"
        and e.get("status") == "reconhecida_por_lote_certificado"
        and str(e.get("run_token") or "") == lote_id
    ), None)
    if not ja_evento:
        registrar_evento_etapa(
            etapa="recalendarizacao",
            evento="recalendarizacao_recuperada_lote_certificado",
            status="reconhecida_por_lote_certificado",
            data_inicio=data_inicio, data_fim=data_fim,
            run_token=lote_id, usuario=usuario,
            detalhe=(
                f"Execução já realizada reconhecida a partir do lote certificado {lote_id}; "
                f"{lote['quantidade_pedidos']} pedidos, {lote['quantidade_linhas']} documentos e "
                f"R$ {lote['valor_total']:,.2f}. Nenhum documento foi reaplicado."
            ),
            dados={
                "origem": "lote_certificado_preexistente",
                "lote_id": lote_id,
                "execucao_original_em": lote.get("criado_em"),
                "execucao_original_por": lote.get("criado_por"),
                "quantidade_pedidos": lote.get("quantidade_pedidos"),
                "quantidade_documentos": lote.get("quantidade_linhas"),
                "quantidade_documentos_unicos": lote.get("quantidade_documentos_unicos"),
                "valor_total_centavos": lote.get("valor_total_centavos"),
                "valor_total": lote.get("valor_total"),
                "adquirentes": lote.get("adquirentes"),
                "conferencias": lote.get("conferencias"),
                "resumo_original_inconsistente": lote.get("resumo_original_inconsistente"),
                "resumo_original": lote.get("resumo_original"),
                "eventos_origem": {
                    "fb75_auditoria_id": evidencias["fb75"].get("evento_id"),
                    "check_sap_id": evidencias["check"].get("evento_id"),
                    "fechamento_semanal_id": evidencias["fechamento"].get("evento_id"),
                },
                "reconhecido_por": usuario,
                "modo": "recuperacao_auditavel_sem_reexecucao",
            },
        )

    definicoes = (
        {
            "etapa": "fb75", "token": evidencias["fb75"]["run_token"],
            "detalhe": (
                f"Estado recuperado da auditoria FB75 original (evento {evidencias['fb75'].get('evento_id')}): "
                f"{evidencias['fb75']['alteradas']} créditos manuais confirmados por log de sucesso e conferência FBL3N."
            ),
        },
        {
            "etapa": "validacao_sap", "token": evidencias["check"]["run_token"],
            "detalhe": (
                f"Check SAP recuperado do evento {evidencias['check'].get('evento_id')} e fechamento "
                f"{evidencias['fechamento'].get('evento_id')}: conciliado_100, diferença zero e totais SAP/ADQ iguais."
            ),
        },
        {
            "etapa": "recalendarizacao", "token": lote_id,
            "detalhe": (
                f"Execução existente reconhecida do lote certificado {lote_id}: "
                f"{lote['quantidade_pedidos']} pedidos, {lote['quantidade_linhas']} documentos, "
                f"R$ {lote['valor_total']:,.2f}; validação por pedido, parcelas e centavos sem divergências."
            ),
        },
    )
    for item in definicoes:
        salvar_estado_etapa_periodo(
            data_inicio=data_inicio, data_fim=data_fim,
            etapa=item["etapa"], concluida=True,
            token=item["token"], detalhe=item["detalhe"], usuario=usuario,
        )

    # Leitura de retorno obrigatória: não anuncia sucesso apenas com base no POST.
    estados = consultar_estado_etapas_periodo(data_inicio, data_fim)
    eventos_retorno = consultar_eventos_periodo(data_inicio, data_fim, limite=5000)
    evento_recal_confirmado = any(
        e.get("etapa") == "recalendarizacao"
        and e.get("evento") == "recalendarizacao_recuperada_lote_certificado"
        and e.get("status") == "reconhecida_por_lote_certificado"
        and str(e.get("run_token") or "") == lote_id
        for e in eventos_retorno
    )
    faltantes = [
        item["etapa"] for item in definicoes
        if not bool((estados.get(item["etapa"]) or {}).get("concluida"))
        or str((estados.get(item["etapa"]) or {}).get("token") or "") != str(item["token"])
    ]
    if faltantes or not evento_recal_confirmado:
        return {
            "ok": False,
            "motivo": "A gravação foi solicitada, mas a leitura de retorno não confirmou todos os estados.",
            "etapas_nao_confirmadas": faltantes,
            "evento_recalendarizacao_confirmado": evento_recal_confirmado,
            "estados_lidos": estados,
        }

    return {
        "ok": True,
        "periodo_inicio": data_inicio.isoformat(),
        "periodo_fim": data_fim.isoformat(),
        "etapas_restauradas": ["fb75", "validacao_sap", "recalendarizacao"],
        "evidencias": evidencias,
        "estados_lidos": estados,
        "evento_recalendarizacao_confirmado": True,
        "observacao": (
            "Montagem, Equals e Baixa Automática não foram alteradas; permanecem conforme seus próprios registros e pendências."
        ),
    }


def _recal_salvar_doc(id_lote: str, colecao: str, id_doc: str, dados: dict[str, Any]) -> None:
    row = {"lote_id": id_lote, "colecao": colecao, "documento_id": id_doc, "dados": dados, "atualizado_em": agora_sao_paulo()}
    _rest_upsert_local(TABELA_RECAL_DOCS, row, "lote_id,colecao,documento_id")


def _recal_excluir_doc(id_lote: str, colecao: str, id_doc: str) -> None:
    base_url, key = _supabase_config_local()
    response = requests.delete(
        f"{base_url}/rest/v1/{TABELA_RECAL_DOCS}", headers=_headers_json_local(key),
        params={"lote_id": f"eq.{id_lote}", "colecao": f"eq.{colecao}", "documento_id": f"eq.{id_doc}"},
        timeout=25,
    )
    if not response.ok:
        raise RuntimeError(f"Falha ao excluir registro de Recalendarização (HTTP {response.status_code}).")


def processar_comando_recalendarizacao(comando: dict[str, Any], usuario: str = "") -> dict[str, Any]:
    """API interna da página HTML: só o servidor usa a credencial privada do Supabase."""
    op = str(comando.get("op") or "")
    partes = _validar_caminho_recal(str(comando.get("path") or ""))
    payload = comando.get("data") or {}
    if not isinstance(payload, dict):
        raise ValueError("Dados inválidos no comando de Recalendarização.")

    if len(partes) == 1:  # coleção lotes
        if op != "listCollection":
            raise ValueError("Operação não permitida na coleção principal.")
        rows = _rest_get_local(TABELA_RECAL_LOTES, {"select": "id,dados", "order": "criado_em.desc", "limit": "30"})
        return {"docs": [{"id": str(r["id"]), "data": r.get("dados") or {}} for r in rows], "size": len(rows)}

    id_lote = partes[1]
    if len(partes) == 2:
        if op == "getDoc":
            dados = _recal_lote(id_lote)
            return {"exists": dados is not None, "data": dados or {}}
        if op == "setDoc":
            row = {"id": id_lote, "dados": payload, "criado_em": payload.get("criadoEm") or agora_sao_paulo(), "atualizado_em": agora_sao_paulo(), "criado_por": (usuario or "").strip().lower()}
            _rest_upsert_local(TABELA_RECAL_LOTES, row, "id")
            return {"ok": True}
        if op == "updateDoc":
            atual = _recal_lote(id_lote)
            if atual is None:
                raise ValueError("O lote não existe mais no histórico compartilhado.")
            novo = {**atual, **payload}
            # Recalcula o total a partir dos registros atômicos de grupos feitos,
            # evitando contagem perdida quando dois usuários marcam grupos simultaneamente.
            if "feitos" in payload:
                docs_feitos = _recal_lista_docs(id_lote, "feito")
                novo["feitos"] = len(docs_feitos)
                if docs_feitos:
                    ultimo = max((d.get("data") or {} for d in docs_feitos), key=lambda d: str(d.get("em") or ""))
                    if ultimo.get("em"):
                        novo["ultimo"] = {"grupo": "atualização compartilhada", "por": ultimo.get("por", ""), "em": ultimo.get("em")}
            row = {"id": id_lote, "dados": novo, "criado_em": novo.get("criadoEm") or agora_sao_paulo(), "atualizado_em": agora_sao_paulo(), "criado_por": (usuario or "").strip().lower()}
            _rest_upsert_local(TABELA_RECAL_LOTES, row, "id")
            return {"ok": True, "data": novo}
        if op == "deleteDoc":
            base_url, key = _supabase_config_local()
            response = requests.delete(f"{base_url}/rest/v1/{TABELA_RECAL_LOTES}", headers=_headers_json_local(key), params={"id": f"eq.{id_lote}"}, timeout=30)
            if not response.ok:
                raise RuntimeError(f"Falha ao excluir lote (HTTP {response.status_code}).")
            return {"ok": True}
        raise ValueError("Operação não permitida no lote.")

    colecao = partes[2]
    if len(partes) == 3:
        if op != "listCollection":
            raise ValueError("Operação não permitida na coleção do lote.")
        docs = _recal_lista_docs(id_lote, colecao)
        return {"docs": docs, "size": len(docs)}

    id_doc = partes[3]
    if op == "getDoc":
        docs = _rest_get_local(TABELA_RECAL_DOCS, {"select": "dados", "lote_id": f"eq.{id_lote}", "colecao": f"eq.{colecao}", "documento_id": f"eq.{id_doc}", "limit": "1"})
        return {"exists": bool(docs), "data": (docs[0].get("dados") or {}) if docs else {}}
    if op == "setDoc":
        _recal_salvar_doc(id_lote, colecao, id_doc, payload)
        return {"ok": True}
    if op == "updateDoc":
        docs = _rest_get_local(TABELA_RECAL_DOCS, {"select": "dados", "lote_id": f"eq.{id_lote}", "colecao": f"eq.{colecao}", "documento_id": f"eq.{id_doc}", "limit": "1"})
        if not docs:
            raise ValueError("Registro do lote não encontrado.")
        atual = docs[0].get("dados") or {}
        _recal_salvar_doc(id_lote, colecao, id_doc, {**atual, **payload})
        return {"ok": True}
    if op == "deleteDoc":
        _recal_excluir_doc(id_lote, colecao, id_doc)
        return {"ok": True}
    raise ValueError("Operação não permitida no documento do lote.")
_NS_MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
_NS_REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"


def agora_sao_paulo() -> str:
    try:
        from zoneinfo import ZoneInfo
        return dt.datetime.now(ZoneInfo("America/Sao_Paulo")).isoformat()
    except Exception:
        return dt.datetime.now().astimezone().isoformat()


def _normalizar_texto(valor: Any) -> str:
    bruto = unicodedata.normalize("NFKD", str(valor or ""))
    bruto = "".join(c for c in bruto if not unicodedata.combining(c))
    return re.sub(r"[^A-Z0-9]+", "", bruto.upper())


def _texto(valor: Any) -> str:
    if valor is None:
        return ""
    return str(valor).strip()


def mascarar_cartao(valor: Any) -> str:
    """Mantém somente os quatro últimos dígitos no histórico de consulta."""
    digitos = re.sub(r"\D", "", _texto(valor))
    return f"•••• •••• •••• {digitos[-4:]}" if len(digitos) >= 4 else ("••••" if digitos else "")


def sanitizar_registro_dashboard(item: dict[str, Any]) -> dict[str, Any]:
    """Remove identificadores pessoais e mascara cartão antes de exibir/persistir."""
    resultado = {}
    for chave, valor in item.items():
        chave_norm = _normalizar_texto(chave)
        if chave_norm in {"NOMECLIENTE", "CPFCNPJ"} or chave.startswith("__"):
            continue
        if chave_norm == "CARTAO":
            resultado[chave] = mascarar_cartao(valor)
        else:
            resultado[chave] = valor
    return resultado


def _date_iso(valor: Any) -> str | None:
    bruto = _texto(valor)
    if not bruto:
        return None
    for formato in ("%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y", "%Y/%m/%d"):
        try:
            return dt.datetime.strptime(bruto[:10], formato).date().isoformat()
        except Exception:
            pass
    try:
        numero = float(bruto.replace(",", "."))
        if 20000 <= numero <= 80000:
            return (dt.datetime(1899, 12, 30) + dt.timedelta(days=numero)).date().isoformat()
    except Exception:
        pass
    return None


def _centavos(valor: Any) -> int:
    bruto = _texto(valor)
    if not bruto:
        return 0
    bruto = bruto.replace("R$", "").replace(" ", "")
    if "," in bruto:
        bruto = bruto.replace(".", "").replace(",", ".")
    try:
        return int((Decimal(bruto).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP) * 100).to_integral_value())
    except (InvalidOperation, ValueError):
        return 0


def _int(valor: Any) -> int:
    try:
        return int(Decimal(_texto(valor).replace(",", ".")))
    except Exception:
        return 0


def _ler_xml_planilha(xlsm_bytes: bytes, nome_aba: str = "Dados_Adquirentes") -> list[dict[str, Any]]:
    """Lê a aba indicada diretamente do pacote OOXML sem abrir/salvar o XLSM."""
    with zipfile.ZipFile(__import__("io").BytesIO(xlsm_bytes), "r") as zf:
        nomes = set(zf.namelist())
        workbook = ET.fromstring(zf.read("xl/workbook.xml"))
        rels = ET.fromstring(zf.read("xl/_rels/workbook.xml.rels"))
        rel_map = {r.attrib["Id"]: r.attrib["Target"] for r in rels}
        sheet_target = None
        for sheet in workbook.iter():
            if sheet.tag.endswith("}sheet") and _normalizar_texto(sheet.attrib.get("name")) == _normalizar_texto(nome_aba):
                rid = sheet.attrib.get("{" + _NS_REL + "}id")
                target = rel_map.get(rid, "")
                target = target.lstrip("/")
                sheet_target = target if target.startswith("xl/") else "xl/" + target
                break
        if not sheet_target or sheet_target not in nomes:
            raise ValueError(f"A aba {nome_aba} não foi localizada no XLSM.")

        shared: list[str] = []
        if "xl/sharedStrings.xml" in nomes:
            ss_root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
            shared = [
                "".join(t.text or "" for t in si.iter() if t.tag.endswith("}t"))
                for si in ss_root.iter() if si.tag.endswith("}si")
            ]

        sheet_root = ET.fromstring(zf.read(sheet_target))
        all_rows: list[tuple[int, dict[int, Any]]] = []
        max_col = 0
        for row in sheet_root.iter():
            if not row.tag.endswith("}row"):
                continue
            try:
                row_num = int(row.attrib.get("r", "0"))
            except Exception:
                continue
            cells: dict[int, Any] = {}
            for cell in row:
                if not cell.tag.endswith("}c"):
                    continue
                ref = cell.attrib.get("r", "")
                letters = "".join(ch for ch in ref if ch.isalpha())
                col_num = 0
                for ch in letters:
                    col_num = col_num * 26 + ord(ch.upper()) - 64
                if not col_num:
                    continue
                max_col = max(max_col, col_num)
                v = next((ch for ch in cell if ch.tag.endswith("}v")), None)
                inline = next((ch for ch in cell if ch.tag.endswith("}is")), None)
                cell_type = cell.attrib.get("t", "")
                value: Any = None
                if cell_type == "s" and v is not None and v.text:
                    try:
                        value = shared[int(v.text)]
                    except Exception:
                        value = v.text
                elif cell_type == "inlineStr" and inline is not None:
                    value = "".join(t.text or "" for t in inline.iter() if t.tag.endswith("}t"))
                elif v is not None:
                    value = v.text or ""
                cells[col_num] = value
            if cells:
                all_rows.append((row_num, cells))

    header_row = next((n for n, _ in all_rows if n == 4), None)
    if header_row is None:
        raise ValueError("A aba Dados_Adquirentes não possui cabeçalho na linha 4.")
    header_values: dict[int, str] = {}
    for n, cells in all_rows:
        if n == header_row:
            header_values = {col: _texto(cells.get(col)) for col in range(1, max_col + 1)}
            break
    if not any(_normalizar_texto(v) == "STATUS" for v in header_values.values()):
        raise ValueError("A coluna STATUS não foi localizada na aba Dados_Adquirentes.")

    registros = []
    for n, cells in all_rows:
        if n <= header_row:
            continue
        item = {header_values.get(col, f"COL_{col}"): cells.get(col) for col in range(1, max_col + 1) if header_values.get(col)}
        if any(_texto(v) for v in item.values()):
            item["__linha_excel"] = n
            registros.append(item)
    return registros


def _campo(item: dict[str, Any], *nomes: str) -> Any:
    mapa = {_normalizar_texto(k): v for k, v in item.items()}
    for nome in nomes:
        chave = _normalizar_texto(nome)
        if chave in mapa:
            return mapa[chave]
    return ""


def chave_transacao(item: dict[str, Any]) -> str:
    """Identidade composta, nunca baseada somente na data da venda."""
    campos = [
        _campo(item, "ADQUIRENTE"),
        _date_iso(_campo(item, "TRANSACAO", "DATA VENDA", "DATA DA VENDA")) or _texto(_campo(item, "TRANSACAO")),
        _campo(item, "PEDIDOS"),
        _campo(item, "REF. HOST"),
        _campo(item, "REF. HOST2"),
        _campo(item, "PEDIDO", "ID TRANSAÇÃO", "ID TRANSACAO"),
        _campo(item, "AUTORIZACAO", "COD AUTORIZACAO", "COD. AUTORIZACAO"),
        _campo(item, "NSU"),
        str(_centavos(_campo(item, "VALOR"))),
        str(_int(_campo(item, "PARCELAS"))),
        _campo(item, "BANDEIRA"),
        re.sub(r"\D", "", _texto(_campo(item, "CARTAO"))),
    ]
    serial = "|".join(_normalizar_texto(v) if i not in (1, 8, 9, 11) else str(v) for i, v in enumerate(campos))
    return hashlib.sha256(serial.encode("utf-8", errors="replace")).hexdigest()


def _periodo_semana(data_inicio: dt.date) -> int:
    primeiro = data_inicio.replace(day=1)
    if data_inicio.month == 12:
        primeiro_proximo = dt.date(data_inicio.year + 1, 1, 1)
    else:
        primeiro_proximo = dt.date(data_inicio.year, data_inicio.month + 1, 1)
    ultimo = primeiro_proximo - dt.timedelta(days=1)
    dias_ate_domingo = (6 - primeiro.weekday()) % 7
    fim_primeira = min(primeiro + dt.timedelta(days=dias_ate_domingo), ultimo)
    if data_inicio <= fim_primeira:
        return 1
    inicio_segunda = fim_primeira + dt.timedelta(days=1)
    return 2 + (data_inicio - inicio_segunda).days // 7


def _supabase_config_local():
    from historico_relatorio_semanal import _config_supabase
    return _config_supabase()


def _headers_json_local(key: str):
    from historico_relatorio_semanal import _headers_json
    return _headers_json(key)


def _registro_transacao(
    item: dict[str, Any], *, data_inicio: dt.date, data_fim: dt.date,
    run_token: str, nome_arquivo: str, hash_arquivo: str, usuario: str,
    etapa: str,
) -> dict[str, Any]:
    data_venda_iso = _date_iso(_campo(item, "TRANSACAO", "DATA VENDA", "DATA DA VENDA"))
    status = _texto(_campo(item, "STATUS"))
    status_norm = _normalizar_texto(status)
    baixa_auto = status_norm == "BAIXAAUTOMATICA"
    credito_manual = status_norm in {"CREDITOMANUAL", "CREDITOINTERNACIONAL"}
    return {
        "transacao_key": chave_transacao(item),
        "ano_ref": data_inicio.year,
        "mes_ref": data_inicio.month,
        "semana_ref": _periodo_semana(data_inicio),
        "periodo_inicio": data_inicio.isoformat(),
        "periodo_fim": data_fim.isoformat(),
        "plataforma": _texto(_campo(item, "PLATAFORMA")),
        "data_venda": data_venda_iso,
        "pedido": _texto(_campo(item, "PEDIDOS")),
        "adquirente": _texto(_campo(item, "ADQUIRENTE")),
        "autorizacao": _texto(_campo(item, "AUTORIZACAO", "COD AUTORIZACAO", "COD. AUTORIZACAO")),
        "nsu": _texto(_campo(item, "NSU")),
        "ref_host": _texto(_campo(item, "REF. HOST")),
        "ref_host2": _texto(_campo(item, "REF. HOST2")),
        "valor_centavos": _centavos(_campo(item, "VALOR")),
        "parcelas": _int(_campo(item, "PARCELAS")),
        "bandeira": _texto(_campo(item, "BANDEIRA")),
        "cartao": mascarar_cartao(_campo(item, "CARTAO")),
        "metodo_pgto": _texto(_campo(item, "METODO PGTO")),
        "status_atual": status,
        "status_confirmacao": "baixa_automatica_confirmada" if baixa_auto else (
            "credito_manual_confirmado" if credito_manual else "pendente"
        ),
        "lancamento": _texto(_campo(item, "LANÇAMENTO")),
        "sap_cliente": _texto(_campo(item, "SAP")),
        "observacao_local": _texto(_campo(item, "OBSERVAÇÃO LOCAL")),
        "estado": _texto(_campo(item, "ESTADO")),
        "etapa_origem": etapa,
        "run_token": run_token,
        "arquivo_origem": nome_arquivo,
        "arquivo_hash": hash_arquivo,
        "usuario_ultima_atualizacao": (usuario or "").strip().lower(),
        "payload": {
            str(k): (None if v is None else str(v))
            for k, v in sanitizar_registro_dashboard(item).items()
        },
        "atualizado_em": agora_sao_paulo(),
    }


def _post_upsert(tabela: str, rows: list[dict[str, Any]], conflito: str) -> None:
    if not rows:
        return
    base_url, key = _supabase_config_local()
    headers = _headers_json_local(key)
    headers["Prefer"] = "resolution=merge-duplicates,return=minimal"
    url = f"{base_url}/rest/v1/{tabela}"
    for inicio in range(0, len(rows), 250):
        response = requests.post(
            url,
            headers=headers,
            params={"on_conflict": conflito},
            json=rows[inicio:inicio + 250],
            timeout=60,
        )
        if not response.ok:
            raise RuntimeError(f"Falha ao gravar {tabela} no Supabase (HTTP {response.status_code}). Execute o SQL do histórico central.")


def registrar_evento_etapa(
    *, etapa: str, evento: str, status: str,
    data_inicio: dt.date, data_fim: dt.date,
    run_token: str, usuario: str = "", detalhe: str = "",
    arquivo_nome: str = "", arquivo_hash: str = "",
    dados: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Grava evento idempotente de uma etapa; não altera status dos motores."""
    if data_fim < data_inicio:
        raise ValueError("Período inválido para registro do evento.")
    payload = dados or {}
    # Normaliza datas e tipos NumPy/Pandas em valores JSON compatíveis com PostgREST.
    payload = json.loads(json.dumps(payload, ensure_ascii=False, default=str))
    chave = hashlib.sha256(
        "|".join((etapa, evento, data_inicio.isoformat(), data_fim.isoformat(), run_token or "sem-token")).encode("utf-8")
    ).hexdigest()
    row = {
        "event_key": chave,
        "ano_ref": data_inicio.year,
        "mes_ref": data_inicio.month,
        "semana_ref": _periodo_semana(data_inicio),
        "periodo_inicio": data_inicio.isoformat(),
        "periodo_fim": data_fim.isoformat(),
        "etapa": etapa,
        "evento": evento,
        "status": status,
        "run_token": run_token or "",
        "usuario": (usuario or "").strip().lower(),
        "detalhe": detalhe or "",
        "arquivo_nome": arquivo_nome or "",
        "arquivo_hash": arquivo_hash or "",
        "dados": payload,
        "criado_em": agora_sao_paulo(),
    }
    _post_upsert(TABELA_EVENTOS, [row], "event_key")
    return row


def _buscar_transacoes_existentes(chaves: list[str]) -> dict[str, dict[str, Any]]:
    """Lê status já confirmados para impedir regressão em cargas incrementais."""
    if not chaves:
        return {}
    base_url, key = _supabase_config_local()
    headers = _headers_json_local(key)
    existentes: dict[str, dict[str, Any]] = {}
    # As chaves são hashes hexadecimais gerados localmente; lotes pequenos
    # evitam URLs excessivamente longas no PostgREST.
    for inicio in range(0, len(chaves), 80):
        lote = chaves[inicio:inicio + 80]
        params = {
            "select": "transacao_key,status_atual,status_confirmacao,lancamento,sap_cliente,usuario_ultima_atualizacao",
            "transacao_key": "in.(" + ",".join(lote) + ")",
            "limit": str(len(lote)),
        }
        response = requests.get(
            f"{base_url}/rest/v1/{TABELA_TRANSACOES}",
            headers=headers, params=params, timeout=35,
        )
        if not response.ok:
            raise RuntimeError(f"Falha ao consultar confirmações anteriores (HTTP {response.status_code}).")
        resultado = response.json()
        if isinstance(resultado, list):
            for item in resultado:
                if item.get("transacao_key"):
                    existentes[str(item["transacao_key"])] = item
    return existentes


def sincronizar_snapshot_xlsm(
    *, xlsm_bytes: bytes, data_inicio: dt.date, data_fim: dt.date,
    run_token: str, usuario: str = "", nome_arquivo: str = "",
    etapa: str = "montar_dados", evento: str = "snapshot_transacoes_gravado",
) -> dict[str, Any]:
    """Upsert do snapshot transacional do XLSM, com histórico de origem e versão."""
    if not xlsm_bytes:
        raise ValueError("O XLSM está vazio; não há transações para registrar.")
    registros = _ler_xml_planilha(xlsm_bytes)
    hash_arquivo = hashlib.sha256(xlsm_bytes).hexdigest()
    registros_periodo: list[dict[str, Any]] = []
    linhas_fora_periodo = 0
    linhas_sem_data = 0
    for item in registros:
        data_venda = _date_iso(_campo(item, "TRANSACAO", "DATA VENDA", "DATA DA VENDA"))
        if not data_venda:
            linhas_sem_data += 1
            continue
        data_venda_obj = dt.date.fromisoformat(data_venda)
        if not (data_inicio <= data_venda_obj <= data_fim):
            linhas_fora_periodo += 1
            continue
        registros_periodo.append(item)
    rows = [
        _registro_transacao(
            item, data_inicio=data_inicio, data_fim=data_fim,
            run_token=run_token, nome_arquivo=nome_arquivo,
            hash_arquivo=hash_arquivo, usuario=usuario, etapa=etapa,
        )
        for item in registros_periodo
    ]
    anteriores = _buscar_transacoes_existentes([r["transacao_key"] for r in rows])
    for row in rows:
        anterior = anteriores.get(row["transacao_key"], {})
        status_anterior = _texto(anterior.get("status_confirmacao"))
        # Uma carga mais antiga ou um XLSM de entrada não pode reabrir uma venda
        # que já foi confirmada. Somente uma nova confirmação explícita pode
        # atualizar o estado de pendente para confirmado.
        if status_anterior in {"baixa_automatica_confirmada", "credito_manual_confirmado"} and row.get("status_confirmacao") == "pendente":
            row["status_confirmacao"] = status_anterior
            row["status_atual"] = anterior.get("status_atual") or row.get("status_atual")
            row["lancamento"] = anterior.get("lancamento") or row.get("lancamento")
            row["sap_cliente"] = anterior.get("sap_cliente") or row.get("sap_cliente")
    _post_upsert(TABELA_TRANSACOES, rows, "transacao_key")
    resumo = {
        "quantidade_registros": len(rows),
        "linhas_fora_do_periodo": linhas_fora_periodo,
        "linhas_sem_data": linhas_sem_data,
        "valor_total_centavos": sum(int(r.get("valor_centavos", 0) or 0) for r in rows),
        "status": {},
        "transacoes_confirmadas": sum(1 for r in rows if r["status_confirmacao"] != "pendente"),
    }
    for row in rows:
        s = row.get("status_atual") or "(vazio)"
        resumo["status"][s] = resumo["status"].get(s, 0) + 1
    registrar_evento_etapa(
        etapa=etapa, evento=evento, status="snapshot_registrado",
        data_inicio=data_inicio, data_fim=data_fim, run_token=run_token,
        usuario=usuario, detalhe=(
            f"Snapshot de {len(rows)} transações do período registrado; "
            f"{linhas_fora_periodo} linha(s) de outros períodos e {linhas_sem_data} sem data foram excluídas deste recorte."
        ),
        arquivo_nome=nome_arquivo, arquivo_hash=hash_arquivo, dados=resumo,
    )
    return resumo


def consultar_transacoes_periodo(data_inicio: dt.date, data_fim: dt.date, limite: int = 20000) -> list[dict[str, Any]]:
    """Consulta vendas pela data real da transação, incluindo cargas incrementais.

    O período de armazenamento pode refletir a janela do arquivo enviado (por exemplo,
    11–13/12) e não a semana calendário à qual a venda pertence (07–13/12). Por isso,
    a regra principal é data_venda dentro do intervalo. Registros legados sem data_venda
    continuam recuperáveis quando seu período armazenado coincide exatamente.
    """
    base_url, key = _supabase_config_local()
    inicio_iso = data_inicio.isoformat()
    fim_iso = data_fim.isoformat()
    filtro_or = (
        f"(and(data_venda.gte.{inicio_iso},data_venda.lte.{fim_iso}),"
        f"and(data_venda.is.null,periodo_inicio.eq.{inicio_iso},periodo_fim.eq.{fim_iso}))"
    )
    params = {
        "select": "*",
        "or": filtro_or,
        "order": "data_venda.asc,adquirente.asc",
        "limit": str(max(1, min(int(limite), 50000))),
    }
    response = requests.get(f"{base_url}/rest/v1/{TABELA_TRANSACOES}", headers=_headers_json_local(key), params=params, timeout=40)
    if not response.ok:
        raise RuntimeError(f"Não foi possível consultar as transações históricas (HTTP {response.status_code}).")
    resultado = response.json()
    if not isinstance(resultado, list):
        return []

    registros_validos: list[dict[str, Any]] = []
    for registro in resultado:
        if not isinstance(registro, dict):
            continue
        payload = registro.get("payload") if isinstance(registro.get("payload"), dict) else {}
        data_txt = (
            _date_iso(registro.get("data_venda"))
            or _date_iso(payload.get("TRANSACAO"))
            or _date_iso(payload.get("DATA VENDA"))
            or _date_iso(payload.get("DATA DA VENDA"))
        )
        if data_txt:
            if inicio_iso <= data_txt <= fim_iso:
                registros_validos.append(registro)
            continue

        # Compatibilidade somente para linhas realmente sem data de venda.
        periodo_ini = _date_iso(registro.get("periodo_inicio"))
        periodo_fim = _date_iso(registro.get("periodo_fim"))
        if periodo_ini == inicio_iso and periodo_fim == fim_iso:
            registros_validos.append(registro)

    return registros_validos


def consultar_eventos_periodo(data_inicio: dt.date, data_fim: dt.date, limite: int = 2000) -> list[dict[str, Any]]:
    base_url, key = _supabase_config_local()
    params = {
        "select": "*",
        "periodo_inicio": f"eq.{data_inicio.isoformat()}",
        "periodo_fim": f"eq.{data_fim.isoformat()}",
        "order": "criado_em.asc",
        "limit": str(max(1, min(int(limite), 10000))),
    }
    response = requests.get(f"{base_url}/rest/v1/{TABELA_EVENTOS}", headers=_headers_json_local(key), params=params, timeout=35)
    if not response.ok:
        raise RuntimeError(f"Não foi possível consultar os eventos históricos (HTTP {response.status_code}).")
    resultado = response.json()
    return resultado if isinstance(resultado, list) else []

def listar_eventos_mes(ano: int, mes: int, limite: int = 10000) -> list[dict[str, Any]]:
    """Lista eventos de um mês para reconstruir o histórico semanal sem depender de uploads."""
    base_url, key = _supabase_config_local()
    params = {
        "select": "*",
        "ano_ref": f"eq.{int(ano)}",
        "mes_ref": f"eq.{int(mes)}",
        "order": "criado_em.asc",
        "limit": str(max(1, min(int(limite), 10000))),
    }
    response = requests.get(
        f"{base_url}/rest/v1/{TABELA_EVENTOS}",
        headers=_headers_json_local(key), params=params, timeout=35,
    )
    if not response.ok:
        raise RuntimeError(f"Não foi possível consultar os eventos do mês (HTTP {response.status_code}).")
    resultado = response.json()
    return resultado if isinstance(resultado, list) else []


def periodo_tem_baixa_confirmada(data_inicio: dt.date, data_fim: dt.date) -> bool:
    """Retorna True apenas quando existe ao menos uma baixa confirmada no período."""
    base_url, key = _supabase_config_local()
    params = {
        "select": "transacao_key",
        "periodo_inicio": f"eq.{data_inicio.isoformat()}",
        "periodo_fim": f"eq.{data_fim.isoformat()}",
        "status_confirmacao": "in.(baixa_automatica_confirmada,credito_manual_confirmado)",
        "limit": "1",
    }
    response = requests.get(
        f"{base_url}/rest/v1/{TABELA_TRANSACOES}",
        headers=_headers_json_local(key), params=params, timeout=20,
    )
    if not response.ok:
        raise RuntimeError(f"Não foi possível verificar baixas confirmadas (HTTP {response.status_code}).")
    resultado = response.json()
    return bool(isinstance(resultado, list) and resultado)


def listar_periodos_central(ano: int, mes: int | None = None, limite: int = 50000) -> list[dict[str, Any]]:
    """Lista períodos já persistidos para permitir consulta sem novo upload."""
    base_url, key = _supabase_config_local()
    params: dict[str, str] = {
        "select": "ano_ref,mes_ref,semana_ref,periodo_inicio,periodo_fim,atualizado_em",
        "ano_ref": f"eq.{int(ano)}",
        "order": "periodo_inicio.asc",
        "limit": str(max(1, min(int(limite), 50000))),
    }
    if mes is not None:
        params["mes_ref"] = f"eq.{int(mes)}"
    response = requests.get(
        f"{base_url}/rest/v1/{TABELA_TRANSACOES}",
        headers=_headers_json_local(key), params=params, timeout=30,
    )
    if not response.ok:
        raise RuntimeError(f"Não foi possível listar períodos do histórico central (HTTP {response.status_code}).")
    resultado = response.json()
    return resultado if isinstance(resultado, list) else []

