"""Fechamentos semanais/mensais e pacote de evidências do S.I.N. Portal CAR.

Usa a tabela de eventos do histórico central já existente; não exige tabela SQL nova.
Os arquivos binários são guardados no bucket privado portal-car-recuperacao.
"""
from __future__ import annotations

import csv
import datetime as dt
import hashlib
import io
import json
import re
import uuid
import zipfile
from typing import Any

from historico_central import (
    agora_sao_paulo,
    consultar_eventos_periodo,
    consultar_transacoes_periodo,
    registrar_evento_etapa,
    listar_periodos_central,
    listar_eventos_mes,
)
from historico_relatorio_semanal import (
    baixar_relatorio_historico,
    consultar_historico,
    periodo_semanal_mes,
)

EVENTO_FECHAMENTO_SEMANAL = "fechamento_semanal_check"
EVENTO_FECHAMENTO_MENSAL = "fechamento_mensal"
EVENTO_ASSINATURA_SEMANAL = "assinatura_fechamento_semanal"
EVENTO_ASSINATURA_FERNANDA = "assinatura_fechamento_mensal_fernanda"
# Mantido apenas para leitura de registros antigos; a aprovação mensal atual é da Gerente Financeira.
EVENTO_ASSINATURA_ANDRESSA_LEGADO = "assinatura_fechamento_mensal_andressa"
EMAIL_FERNANDA = "fernanda.sousa@sinimplantsystem.com"
APROVADORES_SEMANAIS = (
    {"etapa": "tiago", "nome": "Tiago Nieva", "cargo": "Contas a Receber", "email": "tiago.nieva@sinimplantsystem.com"},
    {"etapa": "vitor", "nome": "Vitor Noronha", "cargo": "Contas a Receber", "email": "vitor.noronha@sinimplantsystem.com"},
    {"etapa": "andressa", "nome": "Andressa Porto", "cargo": "Supervisora Contas a Receber", "email": "andressa.porto@sinimplantsystem.com"},
)


def _ordenar_eventos(eventos: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return sorted(eventos or [], key=lambda x: str(x.get("criado_em") or ""))


def consultar_eventos_semana(data_inicio: dt.date, data_fim: dt.date) -> list[dict[str, Any]]:
    """Consulta eventos da semana, incluindo registros antigos com datas de vendas."""
    try:
        eventos = listar_eventos_mes(data_inicio.year, data_inicio.month, limite=10000)
        return [e for e in eventos if _evento_da_semana(e, data_inicio, data_fim)]
    except Exception:
        return consultar_eventos_periodo(data_inicio, data_fim, limite=5000)


def consultar_fechamento_semanal(data_inicio: dt.date, data_fim: dt.date) -> dict[str, Any] | None:
    eventos = consultar_eventos_semana(data_inicio, data_fim)
    candidatos = [e for e in eventos if e.get("evento") == EVENTO_FECHAMENTO_SEMANAL]
    return _ordenar_eventos(candidatos)[-1] if candidatos else None


def _nome_exibicao_usuario(usuario: str) -> str:
    """Converte o identificador autenticado em nome de exibição sem perder o e-mail."""
    local = str(usuario or "").strip().split("@", 1)[0]
    partes = [p for p in re.split(r"[._-]+", local) if p]
    return " ".join(p[:1].upper() + p[1:].lower() for p in partes) or "Usuário autenticado"


def registrar_fechamento_semanal(
    *, data_inicio: dt.date, data_fim: dt.date, concluido: bool, usuario: str,
) -> dict[str, Any]:
    instante = agora_sao_paulo()
    usuario_email = str(usuario or "").strip().lower()
    usuario_nome = _nome_exibicao_usuario(usuario_email)
    status = "fechamento_concluido" if concluido else "fechamento_pendente"
    run_token = hashlib.sha256(
        f"{data_inicio}|{data_fim}|{status}|{usuario_email}|{instante}|{uuid.uuid4().hex}".encode("utf-8")
    ).hexdigest()
    return registrar_evento_etapa(
        etapa="validacao_sap", evento=EVENTO_FECHAMENTO_SEMANAL, status=status,
        data_inicio=data_inicio, data_fim=data_fim, run_token=run_token,
        usuario=usuario_email,
        detalhe=(f"Fechamento semanal marcado como concluído por {usuario_nome}." if concluido
                 else f"Fechamento semanal reaberto e marcado como pendente por {usuario_nome}."),
        dados={
            "fechamento": "Concluído" if concluido else "Pendente",
            "registrado_em": instante, "usuario_nome": usuario_nome,
            "usuario_email": usuario_email,
        },
    )


def _timestamp_evento(evento: dict[str, Any] | None) -> str:
    evento = evento or {}
    dados = evento.get("dados") if isinstance(evento.get("dados"), dict) else {}
    return str(evento.get("criado_em") or dados.get("registrado_em") or dados.get("assinado_em") or "")


def _ultimo_evento(eventos: list[dict[str, Any]], evento_nome: str, etapa: str | None = None) -> dict[str, Any] | None:
    candidatos = [
        e for e in eventos
        if e.get("evento") == evento_nome and (etapa is None or e.get("etapa") == etapa)
    ]
    return _ordenar_eventos(candidatos)[-1] if candidatos else None


def _ultimo_evento_opcoes(
    eventos: list[dict[str, Any]], opcoes: tuple[tuple[str, str], ...],
) -> dict[str, Any] | None:
    """Retorna o evento mais recente entre nomes/etapas equivalentes e auditáveis."""
    candidatos = [
        e for e in eventos
        if (str(e.get("etapa") or ""), str(e.get("evento") or "")) in opcoes
    ]
    return _ordenar_eventos(candidatos)[-1] if candidatos else None


def consultar_assinaturas_semanais(
    data_inicio: dt.date, data_fim: dt.date,
    eventos: list[dict[str, Any]] | None = None,
) -> dict[str, dict[str, Any]]:
    """Retorna a última assinatura válida de cada aprovador após o último fechamento."""
    eventos = eventos if eventos is not None else consultar_eventos_semana(data_inicio, data_fim)
    fechamento = _ultimo_evento(eventos, EVENTO_FECHAMENTO_SEMANAL, "validacao_sap")
    marco_fechamento = _timestamp_evento(fechamento)
    assinaturas: dict[str, dict[str, Any]] = {}
    for evento in _ordenar_eventos(eventos):
        if evento.get("evento") != EVENTO_ASSINATURA_SEMANAL:
            continue
        dados = evento.get("dados") if isinstance(evento.get("dados"), dict) else {}
        etapa = str(dados.get("etapa_aprovacao") or "").strip().lower()
        if etapa not in {x["etapa"] for x in APROVADORES_SEMANAIS}:
            continue
        # Reabrir e fechar novamente a semana invalida as aprovações da rodada anterior.
        if marco_fechamento and _timestamp_evento(evento) < marco_fechamento:
            continue
        if evento.get("status") == "assinado":
            assinaturas[etapa] = evento
    return assinaturas


def proxima_etapa_semana(eventos: list[dict[str, Any]]) -> tuple[str, str]:
    """Identifica o primeiro passo ainda não concluído para orientar a retomada."""
    evento_exc = next((e for e in _ordenar_eventos(eventos) if e.get("evento") == "excecao_historica_semana_reconhecida" and e.get("status") == "reconhecida"), None)
    if evento_exc:
        try:
            inicio_exc = dt.date.fromisoformat(str(evento_exc.get("periodo_inicio"))[:10])
            fim_exc = dt.date.fromisoformat(str(evento_exc.get("periodo_fim"))[:10])
            if _excecao_historica_semana(eventos, inicio_exc, fim_exc):
                return "concluido", "Semana reconhecida por exceção histórica; aguardando aprovações"
        except Exception:
            pass
    montagem = _ultimo_evento(eventos, "montagem_concluida_snapshot", "montar_dados")
    equals = _ultimo_evento(eventos, "resultado_validacao_equals", "validacao_equals")
    baixa = _ultimo_evento(eventos, "resultado_validacao_fbl5n", "validacao_baixa_automatica")
    # Só a auditoria pós-execução comprova o lançamento FB75; a pré-validação
    # isolada não representa documento SAP criado.
    fb75 = _ultimo_evento_opcoes(eventos, (("fb75_auditoria", "baixa_manual_confirmada"),))
    check = _ultimo_evento(eventos, "check_baixas_sap_concluido", "validacao_sap")
    recalendarizacao = _ultimo_evento_opcoes(eventos, (
        ("recalendarizacao", "recalendarizacao_confirmada"),
        ("recalendarizacao", "recalendarizacao_recuperada_lote_certificado"),
    ))
    adq = _ultimo_evento(eventos, "resultado_validacao_sap_adq", "validacao_sap_adq")

    if not montagem or montagem.get("status") != "snapshot_registrado":
        return "montar_dados", "Montar Dados Adquirentes"
    if not equals or equals.get("status") not in {"conciliado_100", "liberado_com_ressalvas"}:
        return "validacao_equals", "Validação Equals"
    baixa_dados = baixa.get("dados") if baixa and isinstance(baixa.get("dados"), dict) else {}
    if not baixa or baixa.get("status") != "baixa_automatica_confirmada" or not bool(baixa_dados.get("baixa_100")):
        return "validacao_baixa_automatica", "Validação de Baixa Automática (FBL5N)"
    dados_fb75 = fb75.get("dados") if fb75 and isinstance(fb75.get("dados"), dict) else {}
    if not fb75 or fb75.get("status") != "baixa_manual_confirmada" or int(dados_fb75.get("alteradas") or 0) <= 0:
        return "fb75", "Lançamento SAP (FB75)"
    if not check or check.get("status") != "conciliado_100":
        return "validacao_sap", "Check das Baixas SAP (FBL3N + FBL5N)"
    fechamento = _ultimo_evento(eventos, EVENTO_FECHAMENTO_SEMANAL, "validacao_sap")
    if not fechamento or fechamento.get("status") != "fechamento_concluido":
        return "validacao_sap", "Check das Baixas SAP — concluir fechamento semanal"
    recal_status = str(recalendarizacao.get("status") or "") if recalendarizacao else ""
    if not recalendarizacao or recal_status not in {"confirmada_pelo_operador", "reconhecida_por_lote_certificado"}:
        return "recalendarizacao", "Recalendarização"
    if not adq or adq.get("status") != "conciliado_100":
        return "validacao_sap_adq", "Validação SAP x ADQ"
    return "concluido", "Etapas operacionais concluídas; aguardando aprovações semanais"


def resumo_financeiro_semana(data_inicio: dt.date, data_fim: dt.date) -> dict[str, Any]:
    """Monta totais do período com transações centrais; fallback para XLSM histórico."""
    registros: list[dict[str, Any]] = []
    try:
        registros = consultar_transacoes_periodo(data_inicio, data_fim)
    except Exception:
        registros = []
    if not registros:
        try:
            historicos = consultar_historico(data_ref=data_inicio, abrangencia="Semana")
            historicos = [h for h in historicos if str(h.get("data_inicio"))[:10] == data_inicio.isoformat()
                          and str(h.get("data_fim"))[:10] == data_fim.isoformat()]
            historicos.sort(key=lambda h: str(h.get("gerado_em") or ""), reverse=True)
            if historicos and historicos[0].get("storage_path"):
                conteudo = baixar_relatorio_historico(historicos[0]["storage_path"])
                from historico_central import _ler_xml_planilha, _date_iso
                linhas = _ler_xml_planilha(conteudo, "Dados_Adquirentes")
                for linha in linhas:
                    data_txt = _date_iso(linha.get("TRANSACAO") or linha.get("DATA VENDA") or linha.get("DATA DA VENDA"))
                    if data_txt and data_inicio.isoformat() <= data_txt <= data_fim.isoformat():
                        registros.append({"payload": linha, "status_atual": linha.get("STATUS", "")})
        except Exception:
            registros = []

    total_centavos = 0
    status_qtd: dict[str, int] = {}
    por_adquirente: dict[str, dict[str, Any]] = {}
    datas_com_venda: set[str] = set()
    chaves = set()
    for idx, registro in enumerate(registros):
        payload = registro.get("payload") if isinstance(registro.get("payload"), dict) else {}
        valor_centavos = registro.get("valor_centavos")
        try:
            centavos = int(valor_centavos) if valor_centavos is not None else None
        except Exception:
            centavos = None
        if centavos is None:
            bruto = payload.get("VALOR", registro.get("valor", 0))
            texto = str(bruto or "").replace("R$", "").replace(" ", "")
            if "," in texto:
                texto = texto.replace(".", "").replace(",", ".")
            try:
                from decimal import Decimal, ROUND_HALF_UP
                centavos = int((Decimal(texto or "0").quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)) * 100)
            except Exception:
                centavos = 0
        total_centavos += centavos
        status = str(registro.get("status_atual") or payload.get("STATUS") or "Não informado")
        status_qtd[status] = status_qtd.get(status, 0) + 1
        adquirente = str(payload.get("ADQUIRENTE") or registro.get("adquirente") or "Não informado")
        atual = por_adquirente.setdefault(adquirente, {"quantidade": 0, "valor_centavos": 0})
        atual["quantidade"] += 1
        atual["valor_centavos"] += centavos
        data_txt = str(registro.get("data_venda") or payload.get("TRANSACAO") or "")[:10]
        if data_txt:
            datas_com_venda.add(data_txt)
        chave = registro.get("transacao_key") or payload.get("PEDIDOS") or (adquirente, data_txt, centavos, idx)
        chaves.add(str(chave))
    return {
        "quantidade": len(registros), "valor_centavos": total_centavos,
        "valor_total": total_centavos / 100.0, "status": status_qtd,
        "por_adquirente": por_adquirente, "datas_com_venda": sorted(datas_com_venda),
    }




def _excecao_historica_semana(eventos: list[dict[str, Any]], inicio: dt.date, fim: dt.date) -> dict[str, Any] | None:
    """Aceita somente a exceção controlada da Semana 1 após confirmação de leitura do banco."""
    if inicio != dt.date(2026, 12, 1) or fim != dt.date(2026, 12, 6):
        return None
    evento = _ultimo_evento(eventos, "excecao_historica_semana_reconhecida", "importacao_historica")
    if not evento or evento.get("status") != "reconhecida":
        return None
    dados = evento.get("dados") if isinstance(evento.get("dados"), dict) else {}
    tx = dados.get("transacoes_confirmadas_supabase") if isinstance(dados.get("transacoes_confirmadas_supabase"), dict) else {}
    arquivos = dados.get("arquivos_importados") if isinstance(dados.get("arquivos_importados"), list) else []
    pacote_original = next((x for x in arquivos if isinstance(x, dict) and x.get("categoria") == "Pacote_Original"), None)
    try:
        quantidade_ok = int(tx.get("quantidade_confirmada_leitura", 0)) == int(tx.get("quantidade_esperada", -1)) and int(tx.get("quantidade_esperada", 0)) > 0
    except Exception:
        quantidade_ok = False
    if not quantidade_ok or not pacote_original or str(pacote_original.get("sha256") or "") != str(evento.get("arquivo_hash") or ""):
        return None
    run_token = str(evento.get("run_token") or "")
    etapas_confirmadas = []
    for item in eventos:
        dados_item = item.get("dados") if isinstance(item.get("dados"), dict) else {}
        if run_token and item.get("run_token") == run_token and dados_item.get("etapa_reconhecida_por_excecao") is True:
            etapas_confirmadas.append(item)
    if len(etapas_confirmadas) < 8:
        return None
    return evento

def avaliar_fechamento_semanal(data_inicio: dt.date, data_fim: dt.date) -> dict[str, Any]:
    eventos = consultar_eventos_semana(data_inicio, data_fim)
    fechamento = _ultimo_evento(eventos, EVENTO_FECHAMENTO_SEMANAL, "validacao_sap")
    check = _ultimo_evento(eventos, "check_baixas_sap_concluido", "validacao_sap")
    recalendarizacao = _ultimo_evento_opcoes(eventos, (
        ("recalendarizacao", "recalendarizacao_confirmada"),
        ("recalendarizacao", "recalendarizacao_recuperada_lote_certificado"),
    ))
    adq = _ultimo_evento(eventos, "resultado_validacao_sap_adq", "validacao_sap_adq")
    assinaturas = consultar_assinaturas_semanais(data_inicio, data_fim, eventos)
    resumo = resumo_financeiro_semana(data_inicio, data_fim)
    excecao = _excecao_historica_semana(eventos, data_inicio, data_fim)
    dados_excecao = excecao.get("dados") if excecao and isinstance(excecao.get("dados"), dict) else {}
    fechamento_ok = bool(fechamento and fechamento.get("status") == "fechamento_concluido")
    check_ok = bool(check and (check.get("status") == "conciliado_100" or (excecao and check.get("status") == "excecao_historica_reconhecida")))
    recalendarizacao_ok = bool(
        recalendarizacao
        and recalendarizacao.get("status") in {"confirmada_pelo_operador", "reconhecida_por_lote_certificado"}
    )
    adq_ok = bool(adq and (adq.get("status") == "conciliado_100" or (excecao and adq.get("status") == "excecao_historica_reconhecida")))
    if excecao:
        # A exceção libera assinatura com ressalvas; ela NÃO converte divergências em 100%.
        fechamento_ok = bool(fechamento_ok and check_ok and recalendarizacao_ok and adq_ok)
    assinaturas_ok = all(x["etapa"] in assinaturas for x in APROVADORES_SEMANAIS)
    pronto_assinatura = fechamento_ok and check_ok and recalendarizacao_ok and adq_ok
    return {
        "periodo_inicio": data_inicio.isoformat(), "periodo_fim": data_fim.isoformat(),
        "eventos": eventos, "fechamento": fechamento, "check": check,
        "recalendarizacao": recalendarizacao, "adq": adq,
        "fechamento_ok": fechamento_ok, "check_ok": check_ok,
        "recalendarizacao_ok": recalendarizacao_ok, "adq_ok": adq_ok,
        "excecao_historica": bool(excecao), "evento_excecao_historica": excecao,
        "dados_excecao_historica": dados_excecao,
        "assinaturas": assinaturas, "assinaturas_ok": assinaturas_ok,
        "pronto_assinatura": pronto_assinatura,
        "pronto_mensal": pronto_assinatura and assinaturas_ok,
        "resumo": resumo, "proxima_etapa": proxima_etapa_semana(eventos),
    }


def _gerar_pdf_aprovacao_semanal(
    avaliacao: dict[str, Any], usuario: str = "", instante: str = "",
    assinaturas: dict[str, dict[str, Any]] | None = None,
) -> bytes | None:
    """Gera o demonstrativo semanal para aprovação interna em sequência."""
    try:
        from fpdf import FPDF
        resumo = avaliacao.get("resumo") if isinstance(avaliacao.get("resumo"), dict) else {}
        assinaturas = assinaturas or avaliacao.get("assinaturas") or {}
        def safe(valor: Any) -> str:
            return str(valor or "").replace("—", "-").replace("–", "-").encode("latin-1", errors="replace").decode("latin-1")
        inicio = dt.date.fromisoformat(str(avaliacao["periodo_inicio"])[:10])
        fim = dt.date.fromisoformat(str(avaliacao["periodo_fim"])[:10])
        _, _, semana = periodo_semanal_mes(inicio)
        pdf = FPDF(orientation="P", unit="mm", format="A4")
        pdf.set_margins(15, 15, 15)
        pdf.set_auto_page_break(auto=True, margin=15)
        pdf.add_page()
        largura = pdf.w - pdf.l_margin - pdf.r_margin
        pdf.set_font("Helvetica", "B", 16)
        pdf.multi_cell(largura, 9, safe("S.I.N. IMPLANT SYSTEM"), align="C")
        pdf.set_font("Helvetica", "B", 13)
        pdf.multi_cell(largura, 8, safe(f"TERMO DE APROVACAO SEMANAL — SEMANA {semana}"), align="C")
        pdf.ln(2)
        pdf.set_font("Helvetica", "", 10)
        pdf.multi_cell(largura, 6, safe(f"Periodo: {inicio:%d/%m/%Y} a {fim:%d/%m/%Y}"))
        pdf.multi_cell(largura, 6, safe(f"Gerado por: {usuario or 'Portal CAR'}"))
        pdf.multi_cell(largura, 6, safe(f"Data/hora (America/Sao_Paulo): {instante or agora_sao_paulo()}"))
        pdf.ln(3)
        pdf.set_font("Helvetica", "B", 11)
        pdf.cell(largura, 7, safe("INDICADORES DA SEMANA"), new_x="LMARGIN", new_y="NEXT")
        pdf.set_font("Helvetica", "", 10)
        pdf.multi_cell(largura, 6, safe(f"Vendas registradas: {int(resumo.get('quantidade') or 0)}"))
        pdf.multi_cell(largura, 6, safe(f"Valor total: R$ {float(resumo.get('valor_total') or 0):,.2f}"))
        for adquirente, dados in sorted((resumo.get("por_adquirente") or {}).items()):
            pdf.multi_cell(largura, 5, safe(f"{adquirente}: {dados.get('quantidade', 0)} venda(s) | R$ {int(dados.get('valor_centavos', 0))/100:,.2f}"))
        pdf.ln(3)
        pdf.set_font("Helvetica", "B", 10)
        pdf.cell(largura, 7, safe("VALIDACOES E FECHAMENTO"), new_x="LMARGIN", new_y="NEXT")
        pdf.set_font("Helvetica", "", 9)
        for label, ok in (("Fechamento semanal", avaliacao.get("fechamento_ok")), ("Check das Baixas SAP", avaliacao.get("check_ok")), ("Recalendarizacao", avaliacao.get("recalendarizacao_ok")), ("Validacao SAP x ADQ", avaliacao.get("adq_ok"))):
            if avaliacao.get("excecao_historica") and ok:
                status_linha = "RECONHECIDA POR EXCECAO HISTORICA — NAO REEXECUTADA NESTA IMPORTACAO"
            else:
                status_linha = "CONCLUIDO / 100%" if ok else "PENDENTE"
            pdf.multi_cell(largura, 5, safe(f"{label}: {status_linha}"))
        if avaliacao.get("excecao_historica"):
            dados_exc = avaliacao.get("dados_excecao_historica") or {}
            pdf.ln(2)
            pdf.set_font("Helvetica", "B", 10)
            pdf.cell(largura, 6, safe("RESSALVAS DA EXCECAO HISTORICA"), new_x="LMARGIN", new_y="NEXT")
            pdf.set_font("Helvetica", "", 8)
            pdf.multi_cell(largura, 4, safe("As etapas foram reconhecidas por declaracao do responsavel autenticado. Este termo nao afirma que os motores foram reexecutados nesta importacao nem transforma divergencias documentais em conciliacao de 100%."))
            for alerta in dados_exc.get("alertas_auditoria") or []:
                if isinstance(alerta, dict):
                    pdf.multi_cell(largura, 4, safe("- " + str(alerta.get("mensagem") or alerta.get("codigo") or alerta)))
            auditoria = dados_exc.get("auditoria_sap") or {}
            fbl3n = auditoria.get("FBL3N") if isinstance(auditoria, dict) else {}
            if fbl3n:
                pdf.multi_cell(largura, 4, safe(f"FBL3N: {fbl3n.get('linhas_adicionais_no_relatorio', 0)} linha(s) adicional(is), diferenca de R$ {float(fbl3n.get('diferenca') or 0):,.2f}."))
            eq = dados_exc.get("auditoria_equals") or {}
            abertos = sum(int(v or 0) for k, v in (eq.get("status") or {}).items() if "ABERTO" in str(k).upper() or "PENDENTE" in str(k).upper())
            if abertos:
                pdf.multi_cell(largura, 4, safe(f"Equals: {abertos} registro(s) em aberto no arquivo recebido."))
            pdf.multi_cell(largura, 4, safe(f"Importado por: {dados_exc.get('importado_por', '')} em {dados_exc.get('importado_em', '')}."))
        pdf.ln(3)
        pdf.set_font("Helvetica", "B", 10)
        pdf.cell(largura, 7, safe("APROVACOES SEMANAIS"), new_x="LMARGIN", new_y="NEXT")
        for aprovador in APROVADORES_SEMANAIS:
            assinatura = assinaturas.get(aprovador["etapa"])
            pdf.set_font("Helvetica", "B", 9)
            pdf.cell(largura, 6, safe(f"{aprovador['nome']} — {aprovador['cargo']}"), new_x="LMARGIN", new_y="NEXT")
            pdf.set_font("Helvetica", "", 9)
            if assinatura:
                dados = assinatura.get("dados") if isinstance(assinatura.get("dados"), dict) else {}
                pdf.multi_cell(largura, 5, safe(f"ASSINADO: {dados.get('email_autenticado') or assinatura.get('usuario')} | {dados.get('assinado_em') or assinatura.get('criado_em')}"))
                pdf.multi_cell(largura, 5, safe(f"Hash SHA-256: {dados.get('pdf_sha256') or assinatura.get('arquivo_hash') or 'registrado no historico'}"))
            else:
                pdf.multi_cell(largura, 5, safe("AGUARDANDO ASSINATURA ELETRONICA INTERNA"))
                pdf.ln(3)
        pdf.ln(3)
        pdf.set_font("Helvetica", "I", 8)
        pdf.multi_cell(largura, 5, safe("A aprovacao e um registro eletronico interno vinculado ao login autenticado e a data/hora no historico do portal. Nao equivale a assinatura digital ICP-Brasil."))
        return bytes(pdf.output())
    except Exception:
        return None


def gerar_pdf_aprovacao_semanal(data_inicio: dt.date, data_fim: dt.date, usuario: str = "") -> dict[str, Any]:
    avaliacao = avaliar_fechamento_semanal(data_inicio, data_fim)
    if not avaliacao["pronto_assinatura"]:
        raise RuntimeError("O PDF semanal só é liberado após Fechamento Semanal, Check SAP, Recalendarização e SAP x ADQ estarem confirmados; para a Semana 1, a exceção histórica precisa estar registrada e conferida no Supabase.")
    nome = f"Aprovacao_Semanal_SIN_{data_inicio:%Y_%m}_Semana_{periodo_semanal_mes(data_inicio)[2]}.pdf"
    conteudo = _gerar_pdf_aprovacao_semanal(avaliacao, usuario=usuario)
    if not conteudo:
        raise RuntimeError("Não foi possível gerar o PDF de aprovação semanal.")
    return {"nome": nome, "bytes": conteudo, "avaliacao": avaliacao}


def assinar_fechamento_semanal(data_inicio: dt.date, data_fim: dt.date, usuario: str) -> dict[str, Any]:
    """Registra a próxima assinatura semanal permitida e persiste o PDF atualizado."""
    email = str(usuario or "").strip().lower()
    avaliacao = avaliar_fechamento_semanal(data_inicio, data_fim)
    if not avaliacao["pronto_assinatura"]:
        raise RuntimeError("A semana ainda não está liberada: conclua o fechamento, o Check SAP, a Recalendarização e a validação SAP x ADQ; exceções históricas só são aceitas após registro verificado.")
    assinaturas = avaliacao["assinaturas"]
    proximo = next((x for x in APROVADORES_SEMANAIS if x["etapa"] not in assinaturas), None)
    if proximo is None:
        raise RuntimeError("As três aprovações semanais já foram registradas.")
    if email != proximo["email"]:
        raise PermissionError(f"A próxima assinatura pertence a {proximo['nome']} ({proximo['cargo']}).")
    instante = agora_sao_paulo()
    termo = {
        "tipo": "Assinatura eletrônica interna do Portal CAR",
        "etapa_aprovacao": proximo["etapa"], "aprovador": proximo["nome"],
        "cargo": proximo["cargo"], "email_autenticado": email,
        "assinado_em": instante, "periodo_inicio": data_inicio.isoformat(),
        "periodo_fim": data_fim.isoformat(),
        "observacao": "Aceite interno vinculado ao login; não é assinatura digital ICP-Brasil.",
    }
    assinaturas_atualizadas = dict(assinaturas)
    assinaturas_atualizadas[proximo["etapa"]] = {"status": "assinado", "usuario": email, "dados": termo, "criado_em": instante}
    conteudo_pdf = _gerar_pdf_aprovacao_semanal(avaliacao, usuario=email, instante=instante, assinaturas=assinaturas_atualizadas)
    if not conteudo_pdf:
        raise RuntimeError("Não foi possível atualizar o PDF da aprovação semanal.")
    digest = hashlib.sha256(conteudo_pdf).hexdigest()
    nome = f"Aprovacao_Semanal_SIN_{data_inicio:%Y_%m}_Semana_{periodo_semanal_mes(data_inicio)[2]}_{proximo['etapa'].upper()}.pdf"
    caminho = f"aprovacoes_semanais/{data_inicio:%Y/%m}/{data_inicio:%d}_{data_fim:%d}/{uuid.uuid4().hex}_{nome}"
    from recuperacao_execucao import _upload_storage
    _upload_storage(caminho, conteudo_pdf, "application/pdf")
    token = hashlib.sha256(f"assinatura-semanal|{data_inicio}|{data_fim}|{proximo['etapa']}|{email}|{digest}|{instante}".encode("utf-8")).hexdigest()
    evento = registrar_evento_etapa(
        etapa="aprovacao_semanal", evento=EVENTO_ASSINATURA_SEMANAL, status="assinado",
        data_inicio=data_inicio, data_fim=data_fim, run_token=token,
        usuario=email, detalhe=f"{proximo['nome']} assinou a aprovação da semana.",
        arquivo_nome=nome, arquivo_hash=digest,
        dados={**termo, "storage_path": caminho, "arquivo_nome": nome, "pdf_sha256": digest},
    )
    return {"nome": nome, "bytes": conteudo_pdf, "storage_path": caminho, "evento": evento, "aprovador": proximo}


def _sobrepoe_periodo(evento: dict[str, Any], inicio: dt.date, fim: dt.date) -> bool:
    try:
        e_ini = dt.date.fromisoformat(str(evento.get("periodo_inicio"))[:10])
        e_fim = dt.date.fromisoformat(str(evento.get("periodo_fim"))[:10])
        return e_ini <= fim and e_fim >= inicio
    except Exception:
        return False


def _ultimo_evento_etapa(eventos: list[dict[str, Any]], etapa: str, evento_nome: str) -> dict[str, Any] | None:
    candidatos = [e for e in eventos if e.get("etapa") == etapa and e.get("evento") == evento_nome]
    return _ordenar_eventos(candidatos)[-1] if candidatos else None


def _periodo_canonico(data: dt.date) -> tuple[dt.date, dt.date, int]:
    return periodo_semanal_mes(data)


def _evento_da_semana(evento: dict[str, Any], inicio: dt.date, fim: dt.date) -> bool:
    """Aceita eventos exatos ou intervalos legados totalmente contidos na semana."""
    try:
        e_ini = dt.date.fromisoformat(str(evento.get("periodo_inicio"))[:10])
        e_fim = dt.date.fromisoformat(str(evento.get("periodo_fim"))[:10])
        ini_canonico, fim_canonico, _ = _periodo_canonico(e_ini)
        fim_ini, fim_fim, _ = _periodo_canonico(e_fim)
        return ini_canonico == inicio and fim_canonico == fim and fim_ini == inicio and fim_fim == fim and e_ini <= e_fim
    except Exception:
        return False


def listar_periodos_mes(ano: int, mes: int) -> list[dict[str, Any]]:
    """Lista TODAS as semanas-calendário do mês, inclusive as ainda sem histórico."""
    primeiro = dt.date(int(ano), int(mes), 1)
    ultimo_dia = (dt.date(int(ano) + 1, 1, 1) - dt.timedelta(days=1)) if mes == 12 else (dt.date(int(ano), mes + 1, 1) - dt.timedelta(days=1))
    por_chave: dict[tuple[str, str], dict[str, Any]] = {}
    prioridades = {"calendario": 0, "historico_eventos": 1, "historico_central": 2, "historico_relatorios_semanais": 3}

    def _registrar_data(data_txt: str, metadata: dict[str, Any]) -> None:
        try:
            data = dt.date.fromisoformat(str(data_txt)[:10])
            if data.year != int(ano) or data.month != int(mes):
                return
            ini, fim, semana = _periodo_canonico(data)
            chave = (ini.isoformat(), fim.isoformat())
            atual = por_chave.get(chave, {})
            if prioridades.get(metadata.get("origem"), 0) >= prioridades.get(atual.get("origem"), -1):
                por_chave[chave] = {
                    "periodo_inicio": ini.isoformat(), "periodo_fim": fim.isoformat(),
                    "semana_ref": semana, "registrado": metadata.get("origem") != "calendario", **metadata,
                }
        except Exception:
            return

    # Pré-cadastra a grade completa: semanas ausentes aparecem como pendentes e não somam valores.
    cursor = primeiro
    while cursor <= ultimo_dia:
        _registrar_data(cursor.isoformat(), {"origem": "calendario", "arquivo_nome": "Semana do calendário", "storage_path": "", "gerado_em": "", "registrado": False})
        ini, fim, _ = _periodo_canonico(cursor)
        cursor = fim + dt.timedelta(days=1)

    try:
        for row in consultar_historico(data_ref=primeiro, abrangencia="Mês"):
            _registrar_data(str(row.get("data_inicio") or ""), {
                "arquivo_nome": row.get("arquivo_nome") or "Relatório Semanal",
                "storage_path": row.get("storage_path") or "",
                "gerado_em": row.get("gerado_em") or "",
                "origem": "historico_relatorios_semanais",
            })
    except Exception:
        pass

    try:
        for row in listar_periodos_central(int(ano), int(mes)):
            _registrar_data(str(row.get("periodo_inicio") or ""), {
                "arquivo_nome": "Snapshot central", "storage_path": "",
                "gerado_em": row.get("atualizado_em") or "",
                "origem": "historico_central",
            })
    except Exception:
        pass

    eventos_semanais = {
        "montagem_concluida_snapshot", "check_baixas_sap_concluido",
        "resultado_validacao_sap_adq", "resultado_validacao_equals",
        "resultado_validacao_fbl5n", "snapshot_pos_fb75_auditoria",
        "snapshot_pos_fbl5n", "validacao_pre_lancamento_fb75",
        "recalendarizacao_confirmada", "baixa_manual_confirmada",
        "evidencia_fbl5n_sharepoint_arquivada", EVENTO_FECHAMENTO_SEMANAL,
        EVENTO_ASSINATURA_SEMANAL,
    }
    try:
        for evento in listar_eventos_mes(int(ano), int(mes), limite=10000):
            if str(evento.get("evento") or "") not in eventos_semanais:
                continue
            _registrar_data(str(evento.get("periodo_inicio") or ""), {
                "arquivo_nome": "Histórico de etapas", "storage_path": "",
                "gerado_em": evento.get("criado_em") or "",
                "origem": "historico_eventos",
            })
    except Exception:
        pass

    return sorted(por_chave.values(), key=lambda x: (x["periodo_inicio"], x["periodo_fim"]))


def avaliar_fechamento_mensal(ano: int, mes: int) -> dict[str, Any]:
    periodos = listar_periodos_mes(ano, mes)
    linhas = []
    try:
        eventos_mes = listar_eventos_mes(int(ano), int(mes), limite=10000)
        erro_historico = ""
    except Exception as exc:
        eventos_mes = []
        erro_historico = str(exc)

    for periodo in periodos:
        inicio = dt.date.fromisoformat(periodo["periodo_inicio"])
        fim = dt.date.fromisoformat(periodo["periodo_fim"])
        eventos = [e for e in eventos_mes if _evento_da_semana(e, inicio, fim)]
        if erro_historico:
            try:
                eventos = consultar_eventos_periodo(inicio, fim, limite=5000)
            except Exception:
                pass
        fechamento = _ultimo_evento_etapa(eventos, "validacao_sap", EVENTO_FECHAMENTO_SEMANAL)
        check = _ultimo_evento_etapa(eventos, "validacao_sap", "check_baixas_sap_concluido")
        recalendarizacao = _ultimo_evento_etapa(eventos, "recalendarizacao", "recalendarizacao_confirmada")
        adq = _ultimo_evento_etapa(eventos, "validacao_sap_adq", "resultado_validacao_sap_adq")
        assinaturas = consultar_assinaturas_semanais(inicio, fim, eventos)
        excecao = _excecao_historica_semana(eventos, inicio, fim)
        fechamento_ok = bool(fechamento and fechamento.get("status") == "fechamento_concluido")
        check_ok = bool(check and (check.get("status") == "conciliado_100" or (excecao and check.get("status") == "excecao_historica_reconhecida")))
        recalendarizacao_ok = bool(recalendarizacao and recalendarizacao.get("status") == "confirmada_pelo_operador")
        adq_ok = bool(adq and (adq.get("status") == "conciliado_100" or (excecao and adq.get("status") == "excecao_historica_reconhecida")))
        if excecao:
            fechamento_ok = bool(fechamento_ok and check_ok and recalendarizacao_ok and adq_ok)
        assinaturas_pendentes = [
            f"Assinatura de {aprovador['nome']} pendente"
            for aprovador in APROVADORES_SEMANAIS if aprovador["etapa"] not in assinaturas
        ]
        pendencias = []
        if not fechamento_ok:
            pendencias.append("Fechamento semanal pendente")
        if not check_ok:
            pendencias.append("Check das Baixas SAP não confirmado em 100%")
        if not recalendarizacao_ok:
            pendencias.append("Recalendarização não confirmada")
        if not adq_ok:
            pendencias.append("Validação SAP x ADQ não confirmada em 100%")
        pendencias.extend(assinaturas_pendentes)
        if erro_historico:
            pendencias.append(f"Histórico indisponível: {erro_historico}")
        historico_disponivel = bool(eventos or periodo.get("registrado") or periodo.get("storage_path"))
        linhas.append({
            **periodo, "eventos": eventos, "fechamento": fechamento, "check": check,
            "recalendarizacao": recalendarizacao, "adq": adq,
            "excecao_historica": bool(excecao),
            "assinaturas": assinaturas,
            "fechamento_ok": fechamento_ok, "check_ok": check_ok,
            "recalendarizacao_ok": recalendarizacao_ok, "adq_ok": adq_ok,
            "assinaturas_ok": len(assinaturas) == len(APROVADORES_SEMANAIS),
            "pronto": fechamento_ok and check_ok and recalendarizacao_ok and adq_ok and len(assinaturas) == len(APROVADORES_SEMANAIS) and not erro_historico,
            "historico_disponivel": historico_disponivel,
            "pendencias": pendencias,
        })
    return {
        "ano": int(ano), "mes": int(mes), "periodos": linhas,
        "pronto": bool(linhas) and all(x["pronto"] for x in linhas),
        "erro_historico": erro_historico,
    }


def _json_bytes(obj: Any) -> bytes:
    return json.dumps(obj, ensure_ascii=False, indent=2, default=str).encode("utf-8")


def _nome_semana(periodo: dict[str, Any]) -> str:
    try:
        semana = int(periodo.get("semana_ref") or 0)
    except Exception:
        semana = 0
    return f"Semana_{semana or 'NA'}_{str(periodo.get('periodo_inicio'))[:10]}_a_{str(periodo.get('periodo_fim'))[:10]}"


def _gerar_resumo_txt(avaliacao: dict[str, Any], usuario: str, instante: str, evidencias: list[dict[str, Any]]) -> str:
    linhas = [
        "S.I.N. IMPLANT SYSTEM — DOSSIÊ DE FECHAMENTO MENSAL",
        f"Mês: {avaliacao['mes']:02d}/{avaliacao['ano']}",
        f"Gerado por: {usuario}", f"Data/hora (America/Sao_Paulo): {instante}",
        "", "SEMANAS INCLUÍDAS:",
    ]
    for item in avaliacao["periodos"]:
        linha_semana = (
            f"- Semana {item.get('semana_ref')}: {item['periodo_inicio']} a {item['periodo_fim']} — "
            f"Fechamento: {'CONCLUÍDO' if item['fechamento_ok'] else 'PENDENTE'}; "
            f"Check SAP: {'RECONHECIDO POR EXCEÇÃO' if item.get('excecao_historica') else ('100%' if item['check_ok'] else 'PENDENTE')}; "
            f"Recalendarização: {'RECONHECIDA POR EXCEÇÃO' if item.get('excecao_historica') else ('CONCLUÍDA' if item.get('recalendarizacao_ok') else 'PENDENTE')}; "
            f"SAP x ADQ: {'RECONHECIDA POR EXCEÇÃO' if item.get('excecao_historica') else ('100%' if item['adq_ok'] else 'PENDENTE')}."
        )
        linhas.append(linha_semana)
        if item.get("excecao_historica"):
            eventos_exc = item.get("eventos") or []
            ev_exc = next((e for e in eventos_exc if e.get("evento") == "excecao_historica_semana_reconhecida"), {})
            dados_exc = ev_exc.get("dados") if isinstance(ev_exc.get("dados"), dict) else {}
            linhas.append(f"  IMPORTAÇÃO EXCEPCIONAL POR {dados_exc.get('importado_por', ev_exc.get('usuario', ''))} em {dados_exc.get('importado_em', ev_exc.get('criado_em', ''))}.")
            for alerta in dados_exc.get("alertas_auditoria") or []:
                if isinstance(alerta, dict):
                    linhas.append(f"  RESSALVA: {alerta.get('mensagem') or alerta.get('codigo')}")
    linhas += ["", "EVIDÊNCIAS VISUAIS:"]
    if evidencias:
        for ev in evidencias:
            dados = ev.get("dados") if isinstance(ev.get("dados"), dict) else {}
            destino_ev = (f"Storage privado: {dados.get('storage_path')}" if dados.get("storage_path") else (dados.get("sharepoint_web_url") or "Destino não registrado"))
            linhas.append(f"- {ev.get('periodo_inicio')} a {ev.get('periodo_fim')} | {ev.get('arquivo_nome') or 'Captura'} | {destino_ev}")
    else:
        linhas.append("- Nenhuma captura com link persistido foi localizada no histórico central.")
    linhas += [
        "", "ASSINATURA:",
        "Aguardando assinatura eletrônica interna de Fernanda Sousa — Gerente Financeira.",
        "A assinatura interna registra o usuário autenticado e a data/hora no histórico do portal; não substitui certificado ICP-Brasil.",
        "", "OBSERVAÇÃO SOBRE EVIDÊNCIAS:",
        "As evidências novas são guardadas no Storage privado do Portal CAR/Supabase, sem depender do SharePoint. "
        "Registros legados do SharePoint são preservados como links históricos quando existirem.",
    ]
    return "\n".join(linhas)


def _gerar_pdf_fechamento_mensal(
    avaliacao: dict[str, Any], usuario: str, instante: str,
    assinatura: dict[str, Any] | None = None,
) -> bytes | None:
    """Gera folha de aprovação mensal; assinatura registrada é eletrônica interna."""
    try:
        from fpdf import FPDF
        def texto_seguro(valor: Any) -> str:
            texto = str(valor or "").replace("—", "-").replace("–", "-")
            # As fontes Helvetica/Arial internas do FPDF aceitam Latin-1, não Unicode completo.
            return texto.encode("latin-1", errors="replace").decode("latin-1")

        pdf = FPDF(orientation="P", unit="mm", format="A4")
        pdf.set_margins(15, 15, 15)
        pdf.set_auto_page_break(auto=True, margin=15)
        pdf.add_page()
        largura = pdf.w - pdf.l_margin - pdf.r_margin
        pdf.set_font("Helvetica", "B", 16)
        pdf.multi_cell(largura, 9, texto_seguro("S.I.N. IMPLANT SYSTEM"), align="C")
        pdf.set_font("Helvetica", "B", 13)
        pdf.multi_cell(largura, 8, texto_seguro("TERMO DE FECHAMENTO MENSAL"), align="C")
        pdf.ln(3)
        pdf.set_font("Helvetica", "", 10)
        pdf.multi_cell(largura, 6, texto_seguro(f"Mes de referencia: {avaliacao['mes']:02d}/{avaliacao['ano']}"))
        pdf.multi_cell(largura, 6, texto_seguro(f"Gerado por: {usuario}"))
        pdf.multi_cell(largura, 6, texto_seguro(f"Data/hora (America/Sao_Paulo): {instante}"))
        pdf.ln(3)
        pdf.set_font("Helvetica", "B", 10)
        pdf.cell(largura, 7, "CONFERENCIA DAS SEMANAS", new_x="LMARGIN", new_y="NEXT")
        pdf.set_font("Helvetica", "", 9)
        for item in avaliacao.get("periodos", []):
            status = (
                f"Semana {item.get('semana_ref')}: {item['periodo_inicio']} a {item['periodo_fim']} | "
                f"Fechamento: {'OK' if item.get('fechamento_ok') else 'PENDENTE'} | "
                f"Check SAP: {'EXCECAO HISTORICA' if item.get('excecao_historica') else ('100%' if item.get('check_ok') else 'PENDENTE')} | "
                f"Recalendarizacao: {'EXCECAO HISTORICA' if item.get('excecao_historica') else ('OK' if item.get('recalendarizacao_ok') else 'PENDENTE')} | "
                f"SAP x ADQ: {'EXCECAO HISTORICA' if item.get('excecao_historica') else ('100%' if item.get('adq_ok') else 'PENDENTE')}"
            )
            if item.get("excecao_historica"):
                status += " | Aprovacao sujeita as ressalvas do dossie de excecao."
            pdf.multi_cell(largura, 6, texto_seguro(status))
            if item.get("excecao_historica"):
                eventos_exc = item.get("eventos") or []
                ev_exc = next((e for e in eventos_exc if e.get("evento") == "excecao_historica_semana_reconhecida"), {})
                dados_exc = ev_exc.get("dados") if isinstance(ev_exc.get("dados"), dict) else {}
                pdf.set_font("Helvetica", "I", 8)
                pdf.multi_cell(largura, 4, texto_seguro("Excecao historica declarada pelo responsavel; etapas nao foram reexecutadas por este dossie."))
                for alerta in dados_exc.get("alertas_auditoria") or []:
                    if isinstance(alerta, dict):
                        pdf.multi_cell(largura, 4, texto_seguro("Ressalva: " + str(alerta.get("mensagem") or alerta.get("codigo") or alerta)))
                pdf.set_font("Helvetica", "", 9)
        pdf.ln(6)
        pdf.set_font("Helvetica", "B", 10)
        pdf.cell(largura, 7, "APROVACAO FINAL - GERENCIA FINANCEIRA", new_x="LMARGIN", new_y="NEXT")
        pdf.set_font("Helvetica", "", 10)
        if assinatura:
            pdf.multi_cell(largura, 6, "ASSINADO ELETRONICAMENTE NO S.I.N. PORTAL CAR")
            pdf.multi_cell(largura, 6, texto_seguro(f"Aprovadora: {assinatura.get('aprovadora', 'Fernanda Sousa')}"))
            pdf.multi_cell(largura, 6, texto_seguro(f"Login autenticado: {assinatura.get('email_autenticado', '')}"))
            pdf.multi_cell(largura, 6, texto_seguro(f"Data/hora: {assinatura.get('data_hora_sao_paulo', instante)}"))
            pdf.multi_cell(largura, 6, texto_seguro(f"Hash SHA-256 do dossie de origem: {assinatura.get('arquivo_origem_sha256', '')}"))
        else:
            pdf.multi_cell(largura, 6, "Aguardando assinatura final de Fernanda Sousa - Gerente Financeira.")
            pdf.ln(15)
            pdf.cell(largura, 6, "Assinatura / aceite:", new_x="LMARGIN", new_y="NEXT")
            pdf.ln(13)
            pdf.cell(largura, 6, "Fernanda Sousa - Gerente Financeira", new_x="LMARGIN", new_y="NEXT")
        pdf.ln(4)
        pdf.set_font("Helvetica", "I", 8)
        pdf.multi_cell(largura, 5, "Este documento registra a aprovacao no fluxo interno do portal. O aceite e vinculado a conta autenticada e a data/hora registradas no historico; nao e assinatura digital ICP-Brasil.")
        return bytes(pdf.output())
    except Exception:
        return None


def gerar_pacote_fechamento_mensal(ano: int, mes: int, usuario: str) -> dict[str, Any]:
    avaliacao = avaliar_fechamento_mensal(ano, mes)
    if not avaliacao["periodos"]:
        raise RuntimeError("Não há semanas registradas no histórico para o mês selecionado.")
    if not avaliacao["pronto"]:
        pendencias = [
            f"Semana {p.get('semana_ref')}: " + "; ".join(p["pendencias"])
            for p in avaliacao["periodos"] if not p["pronto"]
        ]
        raise RuntimeError("O mês ainda possui pendências. " + " | ".join(pendencias))

    instante = agora_sao_paulo()
    evidencias: list[dict[str, Any]] = []
    eventos_por_semana: dict[str, list[dict[str, Any]]] = {}
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("00_Avaliacao_Semanas.json", _json_bytes(avaliacao))
        pdf_aprovacao = _gerar_pdf_fechamento_mensal(avaliacao, usuario, instante)
        if pdf_aprovacao:
            zf.writestr("00_Termo_Aprovacao_Fechamento_Mensal.pdf", pdf_aprovacao)

        for item in avaliacao["periodos"]:
            inicio = dt.date.fromisoformat(item["periodo_inicio"])
            fim = dt.date.fromisoformat(item["periodo_fim"])
            pasta = _nome_semana(item)
            try:
                eventos_mes = listar_eventos_mes(int(ano), int(mes), limite=10000)
                eventos = [e for e in eventos_mes if _evento_da_semana(e, inicio, fim)]
            except Exception:
                eventos = consultar_eventos_periodo(inicio, fim, limite=5000)
            eventos_por_semana[pasta] = eventos
            zf.writestr(f"{pasta}/Eventos_e_Validacoes.json", _json_bytes(eventos))

            # Recupera os documentos anexados por importação retroativa. Assim,
            # o FBL5N, o FBL3N, os relatórios das adquirentes e o XLSM tratado
            # seguem no dossiê mensal mesmo que a semana não tenha sido executada
            # originalmente dentro do portal.
            for evento_importacao in eventos:
                if evento_importacao.get("evento") not in {"importacao_retroativa_registrada", "excecao_historica_semana_reconhecida"}:
                    continue
                dados_importacao = evento_importacao.get("dados") if isinstance(evento_importacao.get("dados"), dict) else {}
                arquivos_importados = dados_importacao.get("arquivos_importados") if isinstance(dados_importacao.get("arquivos_importados"), list) else []
                for idx_importado, arquivo_importado in enumerate(arquivos_importados, start=1):
                    if not isinstance(arquivo_importado, dict) or not arquivo_importado.get("storage_path"):
                        continue
                    try:
                        bytes_importados = baixar_pacote(str(arquivo_importado["storage_path"]))
                        categoria_importada = re.sub(r"[^A-Za-z0-9._-]+", "_", str(arquivo_importado.get("categoria") or "Documentos"))
                        nome_importado = re.sub(r"[^A-Za-z0-9._-]+", "_", str(arquivo_importado.get("nome") or f"arquivo_{idx_importado}.bin"))
                        if categoria_importada == "Relatorio_Semanal_XLSM":
                            destino_importado = f"{pasta}/Relatorio_Semanal_Consolidado_Importado/{nome_importado}"
                        else:
                            destino_importado = f"{pasta}/Importacao_Retroativa/{categoria_importada}/{nome_importado}"
                        zf.writestr(destino_importado, bytes_importados)
                    except Exception as exc_importado:
                        nome_aviso = re.sub(r"[^A-Za-z0-9._-]+", "_", str(arquivo_importado.get("nome") or f"arquivo_{idx_importado}"))
                        zf.writestr(f"{pasta}/Importacao_Retroativa/AVISO_{nome_aviso}.txt", str(exc_importado))

            # Preserva os PDFs assinados de cada semana dentro do dossiê mensal.
            for assinatura_semana in eventos:
                if assinatura_semana.get("evento") != EVENTO_ASSINATURA_SEMANAL:
                    continue
                dados_assinatura = assinatura_semana.get("dados") if isinstance(assinatura_semana.get("dados"), dict) else {}
                caminho_assinatura = str(dados_assinatura.get("storage_path") or "")
                if caminho_assinatura:
                    try:
                        pdf_semana = baixar_pacote(caminho_assinatura)
                        nome_pdf = str(dados_assinatura.get("arquivo_nome") or assinatura_semana.get("arquivo_nome") or "Aprovacao_Semanal.pdf")
                        zf.writestr(f"{pasta}/Assinaturas_Semanais/{nome_pdf}", pdf_semana)
                    except Exception as exc_pdf_semana:
                        zf.writestr(f"{pasta}/Assinaturas_Semanais/AVISO_{assinatura_semana.get('usuario','aprovador')}.txt", str(exc_pdf_semana))

            transacoes = consultar_transacoes_periodo(inicio, fim)
            zf.writestr(f"{pasta}/Transacoes_Historicas.json", _json_bytes(transacoes))

            # XLSM original da montagem semanal, quando disponível.
            try:
                historicos = consultar_historico(data_ref=inicio, abrangencia="Semana")
                historicos = [h for h in historicos if str(h.get("data_inicio"))[:10] == inicio.isoformat() and str(h.get("data_fim"))[:10] == fim.isoformat()]
                historicos.sort(key=lambda h: str(h.get("gerado_em") or ""), reverse=True)
                if historicos and historicos[0].get("storage_path"):
                    arquivo = baixar_relatorio_historico(historicos[0]["storage_path"])
                    zf.writestr(f"{pasta}/Relatorio_Semanal_Consolidado.xlsm", arquivo)
            except Exception as exc:
                zf.writestr(f"{pasta}/AVISO_XLSM.txt", str(exc))

            # Dossiê dos uploads e relatórios de todos os operadores que trabalharam
            # nesta semana. Cada arquivo mantém usuário, execução e etapa de origem.
            try:
                from recuperacao_execucao import recuperar_artefatos_historicos_periodo_global
                pacote_global = recuperar_artefatos_historicos_periodo_global(
                    inicio.isoformat(), fim.isoformat(),
                )
                zf.writestr(f"{pasta}/Execucoes_Origem.json", _json_bytes(pacote_global.get("execucoes", [])))
                for idx, item_arquivo in enumerate(pacote_global.get("arquivos", []), start=1):
                    nome_bruto = str(item_arquivo.get("nome") or f"arquivo_{idx}.bin")
                    nome_seguro = re.sub(r"[^A-Za-z0-9._-]+", "_", nome_bruto).strip("._") or f"arquivo_{idx}.bin"
                    usuario_seguro = re.sub(r"[^A-Za-z0-9._-]+", "_", str(item_arquivo.get("usuario") or "usuario"))
                    exec_seguro = re.sub(r"[^A-Za-z0-9._-]+", "_", str(item_arquivo.get("execucao_id") or "execucao"))
                    pasta_etapa = re.sub(r"[^A-Za-z0-9._-]+", "_", str(item_arquivo.get("etapa") or "Outros"))
                    categoria = "Uploads" if item_arquivo.get("tipo") == "upload" else "Artefatos"
                    destino = f"{pasta}/{categoria}/{pasta_etapa}/{usuario_seguro}/{exec_seguro}/{idx:03d}_{nome_seguro}"
                    zf.writestr(destino, item_arquivo.get("conteudo") or b"")
                if pacote_global.get("avisos"):
                    zf.writestr(f"{pasta}/AVISOS_ARQUIVOS_HISTORICOS.txt", "\n".join(pacote_global["avisos"]))
            except Exception as exc:
                zf.writestr(f"{pasta}/AVISO_ARQUIVOS_HISTORICOS.txt", str(exc))

            # Também preserva a recuperação já existente do Check como fallback
            # quando o repositório global não tiver os metadados de alguma execução.
            try:
                from recuperacao_execucao import recuperar_pacote_check_baixas_periodo
                pacote = recuperar_pacote_check_baixas_periodo(inicio.isoformat(), fim.isoformat())
                if pacote.get("resultado_historico"):
                    nome, conteudo = pacote["resultado_historico"]
                    zf.writestr(f"{pasta}/Resultado_Check/{nome}", conteudo)
                if pacote.get("resultado_sap_adq_historico"):
                    nome, conteudo = pacote["resultado_sap_adq_historico"]
                    zf.writestr(f"{pasta}/Resultado_SAP_ADQ/{nome}", conteudo)
            except Exception as exc:
                zf.writestr(f"{pasta}/AVISO_CHECK_HISTORICO.txt", str(exc))

            try:
                from historico_fb75 import consultar_historico_fb75
                historico_fb75 = consultar_historico_fb75(inicio, fim)
                zf.writestr(f"{pasta}/Historico_FB75.json", _json_bytes(historico_fb75))
            except Exception as exc:
                zf.writestr(f"{pasta}/AVISO_FB75.txt", str(exc))

            for ev in eventos:
                if ev.get("evento") in {"evidencia_fbl5n_sharepoint_arquivada", "evidencia_fbl5n_supabase_arquivada"}:
                    evidencias.append(ev)
                    dados_ev = ev.get("dados") if isinstance(ev.get("dados"), dict) else {}
                    caminho_ev = str(dados_ev.get("storage_path") or "")
                    if caminho_ev:
                        try:
                            bytes_ev = baixar_pacote(caminho_ev)
                            nome_ev = re.sub(r"[^A-Za-z0-9._-]+", "_", str(ev.get("arquivo_nome") or "Evidencia_FBL5N.png"))
                            zf.writestr(f"{pasta}/Evidencias_SAP_FBL5N/{nome_ev}", bytes_ev)
                        except Exception as exc_ev:
                            zf.writestr(f"{pasta}/Evidencias_SAP_FBL5N/AVISO_{ev.get('arquivo_hash','evidencia')[:12]}.txt", str(exc_ev))

        # Escreve resumo final novamente já com todos os links de evidências encontrados.
        zf.writestr("00_Resumo_Fechamento_Mensal.txt", _gerar_resumo_txt(avaliacao, usuario, instante, evidencias))
        linhas_evidencia = [
            {"periodo_inicio": e.get("periodo_inicio"), "periodo_fim": e.get("periodo_fim"),
             "arquivo_nome": e.get("arquivo_nome"), "usuario": e.get("usuario"),
             "criado_em": e.get("criado_em"),
             "storage_path": (e.get("dados") or {}).get("storage_path", ""),
             "sharepoint_web_url": (e.get("dados") or {}).get("sharepoint_web_url", "")}
            for e in evidencias
        ]
        zf.writestr("00_Indice_Evidencias.json", _json_bytes(linhas_evidencia))

    conteudo_zip = buffer.getvalue()
    digest = hashlib.sha256(conteudo_zip).hexdigest()
    nome = f"Dossie_Fechamento_Mensal_SIN_{ano}_{mes:02d}.zip"
    caminho = f"fechamentos_mensais/{ano}/{mes:02d}/{uuid.uuid4().hex}_{nome}"
    from recuperacao_execucao import _upload_storage
    _upload_storage(caminho, conteudo_zip, "application/zip")
    primeiro = dt.date(ano, mes, 1)
    ultimo = (dt.date(ano + 1, 1, 1) - dt.timedelta(days=1)) if mes == 12 else (dt.date(ano, mes + 1, 1) - dt.timedelta(days=1))
    token = hashlib.sha256(f"{ano}-{mes:02d}|{digest}|{usuario}|{instante}".encode("utf-8")).hexdigest()
    evento = registrar_evento_etapa(
        etapa="validacao_sap_adq", evento=EVENTO_FECHAMENTO_MENSAL,
        status="aguardando_assinatura_fernanda", data_inicio=primeiro, data_fim=ultimo,
        run_token=token, usuario=usuario,
        detalhe=f"Dossiê mensal {mes:02d}/{ano} gerado e disponibilizado para assinatura final de Fernanda Sousa.",
        arquivo_nome=nome, arquivo_hash=digest,
        dados={"storage_path": caminho, "arquivo_nome": nome, "sha256": digest,
               "registrado_em": instante, "periodos": [
                   {"periodo_inicio": p["periodo_inicio"], "periodo_fim": p["periodo_fim"], "semana_ref": p.get("semana_ref")}
                   for p in avaliacao["periodos"]
               ]},
    )
    return {"nome": nome, "storage_path": caminho, "sha256": digest,
            "bytes": conteudo_zip, "evento": evento, "avaliacao": avaliacao}


def consultar_fechamento_mensal(ano: int, mes: int) -> dict[str, Any] | None:
    primeiro = dt.date(int(ano), int(mes), 1)
    ultimo = (dt.date(int(ano) + 1, 1, 1) - dt.timedelta(days=1)) if mes == 12 else (dt.date(int(ano), int(mes) + 1, 1) - dt.timedelta(days=1))
    eventos = consultar_eventos_periodo(primeiro, ultimo, limite=5000)
    # A assinatura de Andressa era usada em versões antigas. A etapa final atual é Fernanda.
    candidatos = [e for e in eventos if e.get("evento") in {EVENTO_FECHAMENTO_MENSAL, EVENTO_ASSINATURA_FERNANDA}]
    return _ordenar_eventos(candidatos)[-1] if candidatos else None


def baixar_pacote(storage_path: str) -> bytes:
    from recuperacao_execucao import _download_storage
    return _download_storage(storage_path)


def assinar_fechamento_mensal(ano: int, mes: int, usuario: str) -> dict[str, Any]:
    email = str(usuario or "").strip().lower()
    if email != EMAIL_FERNANDA:
        raise PermissionError("A assinatura final do fechamento mensal está reservada ao login de Fernanda Sousa.")
    atual = consultar_fechamento_mensal(ano, mes)
    if not atual or atual.get("evento") != EVENTO_FECHAMENTO_MENSAL or atual.get("status") != "aguardando_assinatura_fernanda":
        raise RuntimeError("Não existe dossiê mensal aguardando assinatura final de Fernanda Sousa.")
    avaliacao_atual = avaliar_fechamento_mensal(ano, mes)
    if not avaliacao_atual.get("pronto"):
        raise RuntimeError("Há semanas sem fechamento e/ou sem as três aprovações semanais. O dossiê precisa ser revalidado antes da assinatura final.")
    dados = atual.get("dados") if isinstance(atual.get("dados"), dict) else {}
    caminho_origem = str(dados.get("storage_path") or "")
    if not caminho_origem:
        raise RuntimeError("O histórico não contém o endereço do dossiê mensal.")
    pacote = baixar_pacote(caminho_origem)
    instante = agora_sao_paulo()
    termo = {
        "tipo": "Assinatura eletrônica interna do Portal CAR",
        "aprovadora": "Fernanda Sousa", "cargo": "Gerente Financeira",
        "email_autenticado": email, "data_hora_sao_paulo": instante,
        "mes": int(mes), "ano": int(ano),
        "arquivo_origem_sha256": atual.get("arquivo_hash") or dados.get("sha256"),
        "observacao": "Registro de aceite realizado por usuário autenticado no portal. Não é assinatura ICP-Brasil.",
    }
    buffer = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(pacote), "r") as origem, zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as destino:
        for item in origem.infolist():
            if item.filename not in {"99_Termo_Assinatura_Fernanda.json", "99_Termo_Assinatura_Fernanda.txt"}:
                destino.writestr(item, origem.read(item.filename))
        destino.writestr("99_Termo_Assinatura_Fernanda.json", _json_bytes(termo))
        pdf_assinado = _gerar_pdf_fechamento_mensal(avaliacao_atual, email, instante, assinatura=termo)
        if pdf_assinado:
            destino.writestr("00_Termo_Aprovacao_Fechamento_Mensal_ASSINADO.pdf", pdf_assinado)
        destino.writestr(
            "99_Termo_Assinatura_Fernanda.txt",
            "ASSINADO ELETRONICAMENTE NO S.I.N. PORTAL CAR\n"
            f"Fernanda Sousa — Gerente Financeira\n{instante}\n{email}\n"
            "Registro interno por autenticação do portal; não é assinatura ICP-Brasil.\n",
        )
    conteudo_assinado = buffer.getvalue()
    digest = hashlib.sha256(conteudo_assinado).hexdigest()
    nome = f"Dossie_Fechamento_Mensal_SIN_{ano}_{mes:02d}_ASSINADO_FERNANDA.zip"
    caminho = f"fechamentos_mensais/{ano}/{mes:02d}/{uuid.uuid4().hex}_{nome}"
    from recuperacao_execucao import _upload_storage
    _upload_storage(caminho, conteudo_assinado, "application/zip")
    primeiro = dt.date(int(ano), int(mes), 1)
    ultimo = (dt.date(int(ano) + 1, 1, 1) - dt.timedelta(days=1)) if mes == 12 else (dt.date(int(ano), int(mes) + 1, 1) - dt.timedelta(days=1))
    token = hashlib.sha256(f"assinatura-fernanda|{ano}-{mes:02d}|{digest}|{instante}".encode("utf-8")).hexdigest()
    evento = registrar_evento_etapa(
        etapa="validacao_sap_adq", evento=EVENTO_ASSINATURA_FERNANDA, status="assinado",
        data_inicio=primeiro, data_fim=ultimo, run_token=token, usuario=email,
        detalhe="Fernanda Sousa assinou eletronicamente o fechamento mensal no Portal CAR.",
        arquivo_nome=nome, arquivo_hash=digest,
        dados={"storage_path": caminho, "arquivo_nome": nome, "sha256": digest,
               "assinado_em": instante, "aprovadora": "Fernanda Sousa", "email": email},
    )
    return {"nome": nome, "storage_path": caminho, "bytes": conteudo_assinado, "evento": evento}
