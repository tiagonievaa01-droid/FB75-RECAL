"""Importação excepcional da Semana 1/2026 para o S.I.N. Portal CAR.

A rotina é deliberadamente isolada do fluxo operacional: não executa motores,
 não atualiza transações existentes e não utiliza SharePoint. O comando é executado
pelo usuário autenticado e grava arquivos no Supabase Storage privado e eventos
no histórico central. A importação financeira é insert-only e verificada por leitura.
"""
from __future__ import annotations

import csv
import datetime as dt
import hashlib
import io
import json
import mimetypes
import os
import re
import unicodedata
import zipfile
import xml.etree.ElementTree as ET
from decimal import Decimal
from pathlib import Path, PurePosixPath
from typing import Any

import requests
import streamlit as st

from historico_central import (
    TABELA_TRANSACOES,
    _campo,
    _centavos,
    _date_iso,
    _headers_json_local,
    _ler_xml_planilha,
    _registro_transacao,
    _supabase_config_local,
    agora_sao_paulo,
    consultar_eventos_periodo,
    registrar_evento_etapa,
)

SEMANA1_INICIO = dt.date(2026, 12, 1)
SEMANA1_FIM = dt.date(2026, 12, 6)
SEMANA1_NUMERO = 1
EVENTO_EXCECAO_SEMANA1 = "excecao_historica_semana_reconhecida"
USUARIOS_AUTORIZADOS_EXCECAO = {"tiago.nieva@sinimplantsystem.com"}
BUCKET_EVIDENCIAS = "portal-car-recuperacao"
ARQUIVO_PACOTE = Path(__file__).resolve().parent / "dados_historicos" / "IMPORTACAO_SEMANA_1.zip"
MAX_ZIP_BYTES = 75 * 1024 * 1024
MAX_TOTAL_EXTRAIDO = 150 * 1024 * 1024
MAX_ARQUIVOS = 100


def _normalizar_nome(valor: Any) -> str:
    bruto = unicodedata.normalize("NFKD", str(valor or ""))
    bruto = "".join(ch for ch in bruto if not unicodedata.combining(ch))
    return re.sub(r"[^A-Z0-9]+", "", bruto.upper())


def _texto(valor: Any) -> str:
    return "" if valor is None else str(valor).strip()


def _centavos_seguro(valor: Any) -> int:
    texto = _texto(valor)
    if not texto:
        return 0
    if isinstance(valor, (int, float, Decimal)):
        return int((Decimal(str(valor)).quantize(Decimal("0.01")) * 100))
    texto = texto.replace("R$", "").replace("\u00a0", "").replace(" ", "")
    if "," in texto and "." in texto:
        if texto.rfind(",") > texto.rfind("."):
            texto = texto.replace(".", "").replace(",", ".")
        else:
            texto = texto.replace(",", "")
    elif "," in texto:
        texto = texto.replace(",", ".")
    return int((Decimal(texto).quantize(Decimal("0.01")) * 100))


def _arquivo_memoria(nome: str, conteudo: bytes, categoria: str, proveniencia: str) -> dict[str, Any]:
    mime = mimetypes.guess_type(nome)[0] or "application/octet-stream"
    return {
        "nome": nome,
        "conteudo": bytes(conteudo),
        "mime": mime,
        "categoria": categoria,
        "sha256": hashlib.sha256(conteudo).hexdigest(),
        "size": len(conteudo),
        "proveniencia": proveniencia,
    }


def _ler_xlsx_generico(conteudo: bytes) -> list[dict[str, Any]]:
    """Lê a primeira aba de um XLSX via OOXML, sem abrir/salvar o arquivo."""
    try:
        zf = zipfile.ZipFile(io.BytesIO(conteudo), "r")
    except Exception as exc:
        raise ValueError(f"Relatório SAP não é um XLSX válido: {exc}") from exc
    with zf:
        nomes = set(zf.namelist())
        if "xl/workbook.xml" not in nomes or "xl/_rels/workbook.xml.rels" not in nomes:
            raise ValueError("O arquivo não contém a estrutura OOXML esperada para XLSX.")
        workbook = ET.fromstring(zf.read("xl/workbook.xml"))
        rels = ET.fromstring(zf.read("xl/_rels/workbook.xml.rels"))
        rel_map = {r.attrib.get("Id"): r.attrib.get("Target", "") for r in rels}
        first_sheet = next((s for s in workbook.iter() if s.tag.endswith("}sheet")), None)
        if first_sheet is None:
            raise ValueError("O XLSX não contém uma aba de dados.")
        rid = first_sheet.attrib.get("{" + "http://schemas.openxmlformats.org/officeDocument/2006/relationships" + "}id")
        target = rel_map.get(rid, "")
        target = target.lstrip("/")
        if not target.startswith("xl/"):
            target = "xl/" + target
        if target not in nomes:
            raise ValueError("Não foi possível localizar a primeira aba do relatório SAP.")

        shared: list[str] = []
        if "xl/sharedStrings.xml" in nomes:
            ss_root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
            shared = [
                "".join(t.text or "" for t in si.iter() if t.tag.endswith("}t"))
                for si in ss_root.iter() if si.tag.endswith("}si")
            ]

        root = ET.fromstring(zf.read(target))
        rows: list[tuple[int, dict[int, Any]]] = []
        for row in root.iter():
            if not row.tag.endswith("}row"):
                continue
            try:
                rownum = int(row.attrib.get("r", "0"))
            except Exception:
                continue
            values: dict[int, Any] = {}
            for cell in row:
                if not cell.tag.endswith("}c"):
                    continue
                ref = cell.attrib.get("r", "")
                letters = "".join(c for c in ref if c.isalpha())
                col = 0
                for char in letters:
                    col = col * 26 + ord(char.upper()) - 64
                if not col:
                    continue
                v = next((x for x in cell if x.tag.endswith("}v")), None)
                inline = next((x for x in cell if x.tag.endswith("}is")), None)
                typ = cell.attrib.get("t", "")
                val: Any = None
                if typ == "s" and v is not None and v.text:
                    try:
                        val = shared[int(v.text)]
                    except Exception:
                        val = v.text
                elif typ == "inlineStr" and inline is not None:
                    val = "".join(t.text or "" for t in inline.iter() if t.tag.endswith("}t"))
                elif v is not None:
                    val = v.text or ""
                values[col] = val
            if values:
                rows.append((rownum, values))

    if not rows:
        raise ValueError("O relatório SAP está vazio.")
    # Localiza cabeçalho real na primeira dezena de linhas, sem assumir layout fixo.
    melhor = None
    melhor_pontos = -1
    for rownum, values in rows:
        if rownum > 20:
            break
        nomes = {_normalizar_nome(v) for v in values.values() if _texto(v)}
        pontos = sum(
            1 for alvo in ("NUMERODOCUMENTO", "MONTANTEEMMOEDAINTERNA", "DATADODOCUMENTO", "CONTA", "CLIENTE")
            if alvo in nomes
        )
        if pontos > melhor_pontos:
            melhor, melhor_pontos = (rownum, values), pontos
    if not melhor or melhor_pontos < 3:
        raise ValueError("Não foi possível identificar o cabeçalho SAP (documento, data e montante).")

    header_row, header_cells = melhor
    max_col = max(max(v.keys()) for _, v in rows)
    headers = {col: _texto(header_cells.get(col)) for col in range(1, max_col + 1)}
    resultado = []
    for rownum, values in rows:
        if rownum <= header_row:
            continue
        item = {headers.get(col) or f"COL_{col}": values.get(col) for col in range(1, max_col + 1) if headers.get(col)}
        if any(_texto(v) for v in item.values()):
            item["__linha_excel"] = rownum
            resultado.append(item)
    return resultado


def _extrair_pacote_semana1(conteudo_zip: bytes) -> dict[str, Any]:
    if not conteudo_zip:
        raise ValueError("O pacote embutido da Semana 1 está vazio.")
    if len(conteudo_zip) > MAX_ZIP_BYTES:
        raise ValueError("O pacote ZIP ultrapassa o limite interno de 75 MB.")
    try:
        zf = zipfile.ZipFile(io.BytesIO(conteudo_zip), "r")
    except Exception as exc:
        raise ValueError(f"O pacote da Semana 1 não é um ZIP válido: {exc}") from exc

    xlsm = []
    fbl5n = []
    fbl3n = []
    equals = []
    adquirentes = []
    evidencias = []
    todos = []
    with zf:
        entradas = [x for x in zf.infolist() if not x.is_dir()]
        if len(entradas) > MAX_ARQUIVOS:
            raise ValueError(f"O pacote contém {len(entradas)} arquivos; limite permitido: {MAX_ARQUIVOS}.")
        total = sum(int(x.file_size or 0) for x in entradas)
        if total > MAX_TOTAL_EXTRAIDO:
            raise ValueError("O conteúdo descompactado ultrapassa 150 MB.")
        for info in entradas:
            caminho = str(info.filename or "").replace("\\", "/")
            p = PurePosixPath(caminho)
            if p.is_absolute() or any(parte in {"..", "."} for parte in p.parts):
                raise ValueError(f"O ZIP contém caminho interno inseguro: {caminho}")
            nome = p.name
            if not nome or nome.startswith(".") or nome.lower() in {"thumbs.db", "desktop.ini"}:
                continue
            if info.flag_bits & 0x1:
                raise ValueError(f"O arquivo {nome} está protegido por senha.")
            if int(info.file_size or 0) > 75 * 1024 * 1024:
                raise ValueError(f"O arquivo {nome} ultrapassa 75 MB.")
            dados = zf.read(info)
            if not dados:
                continue
            norm = _normalizar_nome(nome)
            ext = Path(nome).suffix.lower()
            tabular = ext in {".xlsx", ".xls", ".csv"}
            categoria = "Outras_Evidencias"

            if ext == ".xlsm" and "RELATORIOSEMANALCONSOLIDADO" in norm:
                categoria = "Relatorio_Semanal_XLSM"
                xlsm.append(_arquivo_memoria(nome, dados, categoria, "XLSM tratado original recebido no pacote da Semana 1."))
            elif "FBL5N" in norm and tabular:
                categoria = "SAP_FBL5N"
                fbl5n.append(_arquivo_memoria(nome, dados, categoria, "Relatório SAP FBL5N original recebido no pacote."))
            elif "FBL3N" in norm and tabular:
                categoria = "SAP_FBL3N"
                fbl3n.append(_arquivo_memoria(nome, dados, categoria, "Relatório SAP FBL3N original recebido no pacote."))
            elif "FBL5N" in norm and ext in {".png", ".jpg", ".jpeg"}:
                categoria = "Evidencias_SAP_FBL5N"
                evidencias.append(_arquivo_memoria(nome, dados, categoria, "Captura de tela SAP FBL5N recebida no pacote."))
            elif "FBL3N" in norm and ext in {".png", ".jpg", ".jpeg"}:
                categoria = "Evidencias_SAP_FBL3N"
                evidencias.append(_arquivo_memoria(nome, dados, categoria, "Captura de tela SAP FBL3N recebida no pacote."))
            elif "EQUALS" in norm:
                categoria = "Evidencias_Equals"
                equals.append(_arquivo_memoria(nome, dados, categoria, "Consolidado Equals recebido no pacote; status preservados como encontrados."))
            elif "FB75" in norm:
                categoria = "Evidencias_FB75"
                evidencias.append(_arquivo_memoria(nome, dados, categoria, "Evidência relacionada ao lançamento FB75."))
            elif "RECALENDAR" in norm:
                categoria = "Evidencias_Recalendarizacao"
                evidencias.append(_arquivo_memoria(nome, dados, categoria, "Evidência relacionada à Recalendarização."))
            elif "SAPADQ" in norm or "VALIDACAOSAPXADQ" in norm:
                categoria = "Evidencias_SAP_ADQ"
                evidencias.append(_arquivo_memoria(nome, dados, categoria, "Evidência relacionada à validação SAP x ADQ."))
            elif "BASEIDSAP" in norm:
                categoria = "Base_ID_SAP"
                adquirentes.append(_arquivo_memoria(nome, dados, categoria, "Base de apoio de identificação SAP."))
            elif "CONTROLPAY" in norm:
                categoria = "ControlPay"
                adquirentes.append(_arquivo_memoria(nome, dados, categoria, "Base de apoio ControlPay."))
            elif "GETNET" in norm:
                categoria = "GetNet"
                adquirentes.append(_arquivo_memoria(nome, dados, categoria, "Relatório original da adquirente GetNet."))
            elif "STONE" in norm:
                categoria = "Stone"
                adquirentes.append(_arquivo_memoria(nome, dados, categoria, "Relatório original da adquirente Stone."))
            elif "PAGARMEFILIAIS" in norm:
                categoria = "Pagarme_Filiais"
                adquirentes.append(_arquivo_memoria(nome, dados, categoria, "Relatório original Pagar.me Filiais."))
            elif "PAGARMEMATRIZ" in norm:
                categoria = "Pagarme_Matriz"
                adquirentes.append(_arquivo_memoria(nome, dados, categoria, "Relatório original Pagar.me Matriz."))
            elif "PAYGO" in norm:
                categoria = "PayGo"
                adquirentes.append(_arquivo_memoria(nome, dados, categoria, "Arquivo de apoio PayGo."))
            elif "VENDAS" in norm or "CIELO" in norm:
                if "20261207" in norm or "01101" in norm:
                    categoria = "Arquivo_Fora_Periodo"
                    evidencias.append(_arquivo_memoria(nome, dados, categoria, "Arquivo diário fora do período da Semana 1; arquivado, mas não usado no cálculo."))
                else:
                    categoria = "Extrato_Diario_Cielo"
                    adquirentes.append(_arquivo_memoria(nome, dados, categoria, "Extrato diário Cielo recebido no pacote."))
            else:
                if ext in {".png", ".jpg", ".jpeg"}:
                    categoria = "Outras_Evidencias"
                    evidencias.append(_arquivo_memoria(nome, dados, categoria, "Evidência complementar recebida no pacote."))
                else:
                    adquirentes.append(_arquivo_memoria(nome, dados, categoria, "Arquivo de apoio recebido no pacote."))

            # O arquivo é arquivado exatamente uma vez, ainda que apareça em uma categoria de evidência.
            if xlsm and xlsm[-1]["nome"] == nome:
                todos.append(xlsm[-1])
            elif fbl5n and fbl5n[-1]["nome"] == nome:
                todos.append(fbl5n[-1])
            elif fbl3n and fbl3n[-1]["nome"] == nome:
                todos.append(fbl3n[-1])
            elif equals and equals[-1]["nome"] == nome:
                todos.append(equals[-1])
            else:
                candidatos = adquirentes + evidencias
                todos.append(next(x for x in reversed(candidatos) if x["nome"] == nome))

    if len(xlsm) != 1:
        raise ValueError(f"O pacote precisa conter exatamente um XLSM tratado; encontrados: {len(xlsm)}.")
    if len(fbl5n) != 1 or len(fbl3n) != 1:
        raise ValueError(
            f"O pacote precisa conter um relatório SAP tabular de cada tipo. FBL5N={len(fbl5n)}; FBL3N={len(fbl3n)}. "
            "Prints PNG/JPG são evidências e não contam como relatórios duplicados."
        )
    if not adquirentes:
        raise ValueError("O pacote não contém bases de adquirentes ou apoio.")
    return {
        "xlsm": xlsm[0], "fbl5n": fbl5n[0], "fbl3n": fbl3n[0],
        "equals": equals, "adquirentes": adquirentes, "evidencias": evidencias,
        "todos": todos,
        "pacote_sha256": hashlib.sha256(conteudo_zip).hexdigest(),
        "pacote_size": len(conteudo_zip),
    }


def _resumir_xlsm_semana(xlsm_bytes: bytes) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    registros = _ler_xml_planilha(xlsm_bytes, "Dados_Adquirentes")
    dentro = []
    dias: dict[str, int] = {}
    adquirentes: dict[str, dict[str, int]] = {}
    status: dict[str, int] = {}
    for linha in registros:
        data = _date_iso(_campo(linha, "TRANSACAO", "DATA VENDA", "DATA DA VENDA"))
        if not data:
            continue
        data_obj = dt.date.fromisoformat(data)
        if not (SEMANA1_INICIO <= data_obj <= SEMANA1_FIM):
            continue
        dentro.append(linha)
        dias[data] = dias.get(data, 0) + 1
        nome = _texto(_campo(linha, "ADQUIRENTE")) or "Não informado"
        g = adquirentes.setdefault(nome, {"quantidade": 0, "valor_centavos": 0})
        g["quantidade"] += 1
        g["valor_centavos"] += _centavos_seguro(_campo(linha, "VALOR"))
        st_linha = _texto(_campo(linha, "STATUS")) or "Não informado"
        status[st_linha] = status.get(st_linha, 0) + 1
    if not dentro:
        raise ValueError("A aba Dados_Adquirentes não possui vendas na Semana 1 (01 a 06/12/2026).")
    chaves = [hashlib.sha256(json.dumps({k: str(v) for k, v in r.items() if not str(k).startswith("__")}, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest() for r in dentro]
    if len(chaves) != len(set(chaves)):
        raise ValueError("O XLSM possui linhas integralmente duplicadas na Semana 1; importação cancelada para evitar duplicidade.")
    quantidade_total = len(dentro)
    valor_total = sum(_centavos_seguro(_campo(r, "VALOR")) for r in dentro)
    return dentro, {
        "quantidade_registros": quantidade_total,
        "valor_total_centavos": valor_total,
        "valor_total": valor_total / 100,
        "dias_com_registro": dict(sorted(dias.items())),
        "dias_sem_registro": [
            (SEMANA1_INICIO + dt.timedelta(days=i)).isoformat()
            for i in range((SEMANA1_FIM - SEMANA1_INICIO).days + 1)
            if (SEMANA1_INICIO + dt.timedelta(days=i)).isoformat() not in dias
        ],
        "por_adquirente": adquirentes,
        "status": status,
    }


def _auditar_relatorio_sap(arquivo: dict[str, Any], tipo: str, dados_sap_xlsm: list[dict[str, Any]]) -> dict[str, Any]:
    rows = _ler_xlsx_generico(arquivo["conteudo"])
    validos = []
    doc_contagem: dict[str, int] = {}
    doc_valores: dict[str, int] = {}
    for row in rows:
        doc = _texto(_campo(row, "Nº documento", "Numero documento", "Documento"))
        data = _date_iso(_campo(row, "Data do documento", "Data documento"))
        conta = _texto(_campo(row, "Conta", "Cliente"))
        if not doc or not data or not conta:
            continue
        if not (SEMANA1_INICIO <= dt.date.fromisoformat(data) <= SEMANA1_FIM):
            continue
        centavos = _centavos_seguro(_campo(row, "Montante em moeda interna", "Montante", "Valor"))
        validos.append(row)
        doc_contagem[doc] = doc_contagem.get(doc, 0) + 1
        doc_valores[doc] = doc_valores.get(doc, 0) + centavos
    filtrados_xlsm = [
        r for r in dados_sap_xlsm
        if _texto(_campo(r, "TRANSAÇÃO SAP", "TRANSACAO SAP")).upper() == tipo
        and _normalizar_nome(_campo(r, "SEMANAS", "SEMANA")) == "SEMANA1"
    ]
    xlsm_contagem: dict[str, int] = {}
    xlsm_valores: dict[str, int] = {}
    for row in filtrados_xlsm:
        doc = _texto(_campo(row, "Nº DOCUMENTO", "NUMERO DOCUMENTO", "DOCUMENTO"))
        if not doc:
            continue
        xlsm_contagem[doc] = xlsm_contagem.get(doc, 0) + 1
        xlsm_valores[doc] = xlsm_valores.get(doc, 0) + _centavos_seguro(_campo(row, "VALOR"))

    docs_sap = set(doc_contagem)
    docs_xlsm = set(xlsm_contagem)
    docs_sem_xlsm = sorted(docs_sap - docs_xlsm)
    docs_sem_sap = sorted(docs_xlsm - docs_sap)
    total_sap = sum(_centavos_seguro(_campo(r, "Montante em moeda interna", "Montante", "Valor")) for r in validos)
    total_xlsm = sum(xlsm_valores.values())
    linhas_extras = sum(doc_contagem.get(d, 0) for d in docs_sem_xlsm)
    linhas_faltantes = sum(xlsm_contagem.get(d, 0) for d in docs_sem_sap)
    return {
        "tipo": tipo,
        "arquivo_original": arquivo["nome"],
        "linhas_validas_periodo": len(validos),
        "documentos_unicos": len(docs_sap),
        "valor_relatorio_centavos": total_sap,
        "valor_relatorio": total_sap / 100,
        "linhas_xlsm": len(filtrados_xlsm),
        "documentos_xlsm": len(docs_xlsm),
        "valor_xlsm_centavos": total_xlsm,
        "valor_xlsm": total_xlsm / 100,
        "diferenca_centavos": total_sap - total_xlsm,
        "diferenca": (total_sap - total_xlsm) / 100,
        "documentos_adicionais_no_relatorio": docs_sem_xlsm,
        "documentos_ausentes_no_relatorio": docs_sem_sap,
        "linhas_adicionais_no_relatorio": linhas_extras,
        "linhas_ausentes_no_relatorio": linhas_faltantes,
        "correspondencia_exata_documento_valor": (
            docs_sap == docs_xlsm
            and doc_contagem == xlsm_contagem
            and doc_valores == xlsm_valores
        ),
    }


def _auditar_equals(arquivos: list[dict[str, Any]]) -> dict[str, Any]:
    if not arquivos:
        return {"arquivo": None, "linhas": 0, "status": {}, "observacao": "Nenhum CSV Equals foi incluído."}
    resultados = []
    for arq in arquivos:
        tentativas = []
        for enc in ("utf-8-sig", "cp1252", "latin-1"):
            try:
                texto = arq["conteudo"].decode(enc)
                reader = csv.DictReader(io.StringIO(texto), delimiter=";")
                linhas = list(reader)
                if linhas:
                    tentativas = linhas
                    break
            except Exception:
                continue
        if not tentativas:
            resultados.append({"arquivo": arq["nome"], "linhas": 0, "status": {}, "erro": "Não foi possível interpretar o CSV."})
            continue
        status: dict[str, int] = {}
        for row in tentativas:
            val = next((v for k, v in row.items() if _normalizar_nome(k) == "STATUS"), "Não informado")
            val = _texto(val) or "Não informado"
            status[val] = status.get(val, 0) + 1
        resultados.append({"arquivo": arq["nome"], "linhas": len(tentativas), "status": status})
    return {"arquivos": resultados, "linhas": sum(x.get("linhas", 0) for x in resultados), "status": {k: sum(x.get("status", {}).get(k, 0) for x in resultados) for k in {s for x in resultados for s in x.get("status", {})}}}


def _auditar_pacote() -> tuple[dict[str, Any], bytes]:
    if not ARQUIVO_PACOTE.is_file():
        raise FileNotFoundError("O pacote interno de importação da Semana 1 não foi encontrado no projeto publicado.")
    conteudo_zip = ARQUIVO_PACOTE.read_bytes()
    pacote = _extrair_pacote_semana1(conteudo_zip)
    transacoes, resumo_xlsm = _resumir_xlsm_semana(pacote["xlsm"]["conteudo"])
    dados_sap_xlsm = _ler_xml_planilha(pacote["xlsm"]["conteudo"], "Dados_SAP")
    sap = {
        "FBL5N": _auditar_relatorio_sap(pacote["fbl5n"], "FBL5N", dados_sap_xlsm),
        "FBL3N": _auditar_relatorio_sap(pacote["fbl3n"], "FBL3N", dados_sap_xlsm),
    }
    equals = _auditar_equals(pacote["equals"])
    alertas = []
    if resumo_xlsm.get("dias_sem_registro"):
        alertas.append({"codigo": "DIAS_SEM_LINHAS_XLSM", "dias": resumo_xlsm["dias_sem_registro"], "mensagem": "O XLSM não possui vendas nessas datas; isso não comprova ausência de vendas."})
    if sap["FBL3N"]["diferenca_centavos"] != 0 or not sap["FBL3N"]["correspondencia_exata_documento_valor"]:
        d_fbl3n = sap["FBL3N"]
        alertas.append({
            "codigo": "FBL3N_DIVERGENCIA_DOCUMENTAL",
            "linhas_adicionais": d_fbl3n["linhas_adicionais_no_relatorio"],
            "documentos_adicionais": len(d_fbl3n["documentos_adicionais_no_relatorio"]),
            "diferenca_centavos": d_fbl3n["diferenca_centavos"],
            "mensagem": (
                f"FBL3N original: {d_fbl3n['linhas_validas_periodo']} linhas / R$ {d_fbl3n['valor_relatorio']:,.2f}; "
                f"Dados_SAP do XLSM: {d_fbl3n['linhas_xlsm']} linhas / R$ {d_fbl3n['valor_xlsm']:,.2f}. "
                f"Diferença: {d_fbl3n['linhas_adicionais_no_relatorio']} linhas em "
                f"{len(d_fbl3n['documentos_adicionais_no_relatorio'])} documentos, "
                f"R$ {d_fbl3n['diferenca']:,.2f}. Requer conferência; não foi ocultada nem ajustada automaticamente."
            ),
        })
    categorias_presentes = {str(item.get("categoria") or "") for item in pacote.get("todos", [])}
    evidencias_nao_encontradas = []
    for categoria, nome_etapa in (
        ("Evidencias_FB75", "Lançamento SAP FB75"),
        ("Evidencias_Recalendarizacao", "Recalendarização"),
        ("Evidencias_SAP_ADQ", "Validação SAP x ADQ"),
    ):
        if categoria not in categorias_presentes:
            evidencias_nao_encontradas.append(nome_etapa)
    if evidencias_nao_encontradas:
        alertas.append({
            "codigo": "ETAPAS_SEM_EVIDENCIA_INDIVIDUAL_NO_PACOTE",
            "etapas": evidencias_nao_encontradas,
            "mensagem": (
                "O pacote não contém evidência individual anexada para: "
                + ", ".join(evidencias_nao_encontradas)
                + ". Essas etapas serão registradas somente pela declaração do responsável autenticado; "
                  "não serão apresentados prints ou logs inexistentes como se tivessem sido recebidos."
            ),
        })
    status_equals = {_normalizar_nome(k): v for k, v in equals.get("status", {}).items()}
    abertos = sum(v for k, v in status_equals.items() if "ABERTO" in k or "PENDENTE" in k)
    if abertos:
        conciliados = sum(v for k, v in status_equals.items() if "CONCILIADO" in k)
        alertas.append({
            "codigo": "EQUALS_COM_LINHAS_ABERTAS", "quantidade": abertos,
            "conciliados": conciliados, "total": int(equals.get("linhas") or 0),
            "mensagem": f"Equals recebido: {conciliados} conciliados e {abertos} em aberto, de {int(equals.get('linhas') or 0)} registros. A exceção preserva os itens em aberto; não os converte em conciliados.",
        })
    pacote["resumo_xlsm"] = resumo_xlsm
    pacote["transacoes"] = transacoes
    pacote["sap"] = sap
    pacote["equals_auditoria"] = equals
    pacote["alertas"] = alertas
    return pacote, conteudo_zip


def _natural_identity(row: dict[str, Any]) -> str:
    """Assinatura conservadora para detectar duplicatas com chave composta divergente."""
    data = _date_iso(_campo(row, "TRANSACAO", "DATA VENDA", "DATA DA VENDA", "data_venda")) or ""
    campos = [
        _normalizar_nome(_campo(row, "ADQUIRENTE", "adquirente")), data,
        _normalizar_nome(_campo(row, "PEDIDOS", "PEDIDO", "pedido")),
        _normalizar_nome(_campo(row, "REF. HOST", "ref_host")),
        _normalizar_nome(_campo(row, "REF. HOST2", "ref_host2")),
        _normalizar_nome(_campo(row, "AUTORIZACAO", "COD AUTORIZACAO", "autorizacao")),
        _normalizar_nome(_campo(row, "NSU", "nsu")),
        _normalizar_nome(_campo(row, "PARCELAS", "parcelas")),
        _normalizar_nome(_campo(row, "BANDEIRA", "bandeira")),
    ]
    sinais_fortes = sum(bool(x) for x in campos[2:7])
    if not campos[0] or not data or sinais_fortes < 2:
        return ""
    return hashlib.sha256("|".join(campos).encode("utf-8")).hexdigest()


def _consultar_transacoes_semana() -> list[dict[str, Any]]:
    """Busca registros associados à Semana 1 pelo período gravado ou pela data da venda.

    A segunda busca detecta registros antigos cuja data de venda é da Semana 1,
    mas que foram associados incorretamente a outra semana. A função apenas lê.
    """
    base_url, key = _supabase_config_local()
    headers = _headers_json_local(key)
    consultas = [
        {
            "select": "*",
            "periodo_inicio": f"eq.{SEMANA1_INICIO.isoformat()}",
            "periodo_fim": f"eq.{SEMANA1_FIM.isoformat()}",
            "limit": "50000",
        },
        {
            "select": "*",
            "data_venda": f"gte.{SEMANA1_INICIO.isoformat()}",
            "and": f"(data_venda.lte.{SEMANA1_FIM.isoformat()})",
            "limit": "50000",
        },
    ]
    por_chave: dict[str, dict[str, Any]] = {}
    sem_chave: list[dict[str, Any]] = []
    for params in consultas:
        response = requests.get(
            f"{base_url}/rest/v1/{TABELA_TRANSACOES}",
            headers=headers, params=params, timeout=45,
        )
        if not response.ok:
            raise RuntimeError(
                f"Não foi possível consultar os registros existentes da Semana 1 (HTTP {response.status_code}). "
                "Nenhuma transação foi gravada."
            )
        rows = response.json()
        if not isinstance(rows, list):
            raise RuntimeError("O Supabase retornou formato inesperado ao consultar a Semana 1.")
        for row in rows:
            chave = str(row.get("transacao_key") or "")
            if chave:
                por_chave[chave] = row
            else:
                sem_chave.append(row)
    if sem_chave:
        raise RuntimeError(
            f"Foram encontrados {len(sem_chave)} registros da Semana 1 sem transacao_key. "
            "A importação foi interrompida para não duplicar dados sem identidade confiável."
        )
    return list(por_chave.values())


def _consultar_transacoes_por_chaves(chaves: list[str]) -> dict[str, dict[str, Any]]:
    """Procura as chaves do lote em toda a tabela, não apenas na semana filtrada."""
    if not chaves:
        return {}
    base_url, key = _supabase_config_local()
    headers = _headers_json_local(key)
    encontrados: dict[str, dict[str, Any]] = {}
    for pos in range(0, len(chaves), 70):
        lote = chaves[pos:pos + 70]
        response = requests.get(
            f"{base_url}/rest/v1/{TABELA_TRANSACOES}",
            headers=headers,
            params={
                "select": "transacao_key,periodo_inicio,periodo_fim,data_venda,valor_centavos,status_atual,payload",
                "transacao_key": "in.(" + ",".join(lote) + ")",
                "limit": str(len(lote)),
            },
            timeout=45,
        )
        if not response.ok:
            raise RuntimeError(
                f"Não foi possível verificar se existem chaves do pacote em outros períodos (HTTP {response.status_code}). "
                "Nenhuma transação foi gravada."
            )
        retorno = response.json()
        if not isinstance(retorno, list):
            raise RuntimeError("O Supabase retornou formato inesperado ao verificar chaves globais.")
        for row in retorno:
            if row.get("transacao_key"):
                encontrados[str(row["transacao_key"])] = row
    return encontrados


def _gravar_transacoes_insert_only(
    *, linhas_xlsm: list[dict[str, Any]], resumo_xlsm: dict[str, Any],
    usuario: str, run_token: str, nome_arquivo: str, hash_arquivo: str,
) -> dict[str, Any]:
    """Insere chaves ausentes; jamais move, atualiza ou sobrescreve transações existentes."""
    rows = [
        _registro_transacao(
            item, data_inicio=SEMANA1_INICIO, data_fim=SEMANA1_FIM,
            run_token=run_token, nome_arquivo=nome_arquivo,
            hash_arquivo=hash_arquivo, usuario=usuario, etapa="importacao_excecao_historica",
        )
        for item in linhas_xlsm
    ]
    chaves = [str(r.get("transacao_key") or "") for r in rows]
    if not all(chaves) or len(chaves) != len(set(chaves)):
        raise RuntimeError("O XLSM contém chaves transacionais vazias ou duplicadas; nenhum registro financeiro foi alterado.")

    # O mesmo conteúdo financeiro não pode aparecer com duas chaves diferentes.
    identidades = [_natural_identity(r.get("payload") or {}) for r in rows]
    identidades_validas = [x for x in identidades if x]
    if len(identidades_validas) != len(set(identidades_validas)):
        raise RuntimeError("O XLSM contém transações com identidade natural repetida. A carga foi interrompida para revisão, sem escrita.")

    # Detecta previamente qualquer chave já utilizada por outro período.
    existentes_globais = _consultar_transacoes_por_chaves(chaves)
    fora_do_periodo = [
        row for row in existentes_globais.values()
        if str(row.get("periodo_inicio") or "")[:10] != SEMANA1_INICIO.isoformat()
        or str(row.get("periodo_fim") or "")[:10] != SEMANA1_FIM.isoformat()
    ]
    if fora_do_periodo:
        amostra = [str(x.get("transacao_key", ""))[:12] for x in fora_do_periodo[:5]]
        raise RuntimeError(
            f"Proteção entre semanas acionada: {len(fora_do_periodo)} chave(s) do XLSM já pertencem a outro período. "
            f"Nenhum dado foi movido ou atualizado. Chaves: {', '.join(amostra)}."
        )

    existentes_semana = _consultar_transacoes_semana()
    esperadas = set(chaves)
    existentes_por_chave = {str(r.get("transacao_key")): r for r in existentes_semana if r.get("transacao_key")}
    extras = [r for r in existentes_semana if str(r.get("transacao_key") or "") not in esperadas]
    if extras:
        # Não apagar nem substituir extras: abortar para que o operador veja o conflito.
        amostra = [str(r.get("transacao_key") or "")[:12] for r in extras[:5]]
        raise RuntimeError(
            f"A Semana 1 já possui {len(extras)} transação(ões) que não constam no XLSM fornecido. "
            "Para não alterar nem somar registros possivelmente distintos, a importação foi interrompida antes de qualquer escrita. "
            f"Amostra das chaves existentes: {', '.join(amostra)}."
        )

    # Revalida campos críticos de toda chave que já exista no próprio período.
    for row in rows:
        anterior = existentes_por_chave.get(row["transacao_key"])
        if not anterior:
            continue
        if int(anterior.get("valor_centavos") or 0) != int(row.get("valor_centavos") or 0):
            raise RuntimeError("Uma transação da Semana 1 já existe com valor diferente do XLSM. Nenhum registro foi sobrescrito.")
        if str(anterior.get("status_atual") or "").strip() != str(row.get("status_atual") or "").strip():
            raise RuntimeError("Uma transação da Semana 1 já existe com STATUS diferente do XLSM. Nenhum registro foi sobrescrito.")
        if str(anterior.get("data_venda") or "")[:10] != str(row.get("data_venda") or "")[:10]:
            raise RuntimeError("Uma transação da Semana 1 já existe com data de venda diferente do XLSM. Nenhum registro foi sobrescrito.")

    faltantes = [r for r in rows if r["transacao_key"] not in existentes_por_chave]
    inseridas = 0
    if faltantes:
        base_url, key = _supabase_config_local()
        headers = _headers_json_local(key)
        headers["Prefer"] = "resolution=ignore-duplicates,return=representation"
        response = requests.post(
            f"{base_url}/rest/v1/{TABELA_TRANSACOES}",
            headers=headers,
            params={"on_conflict": "transacao_key"},
            json=faltantes,
            timeout=90,
        )
        if not response.ok:
            raise RuntimeError(
                f"Supabase recusou a inserção segura da Semana 1 (HTTP {response.status_code}). "
                "Nenhum registro existente foi sobrescrito."
            )
        try:
            retorno = response.json()
            inseridas = len(retorno) if isinstance(retorno, list) else 0
        except Exception:
            inseridas = 0

    # Lê novamente todas as chaves e confirma também a vinculação ao período.
    lidos: dict[str, dict[str, Any]] = {}
    base_url, key = _supabase_config_local()
    headers = _headers_json_local(key)
    for pos in range(0, len(chaves), 70):
        lote = chaves[pos:pos + 70]
        response = requests.get(
            f"{base_url}/rest/v1/{TABELA_TRANSACOES}",
            headers=headers,
            params={
                "select": "transacao_key,periodo_inicio,periodo_fim,valor_centavos,status_atual,data_venda",
                "transacao_key": "in.(" + ",".join(lote) + ")",
                "limit": str(len(lote)),
            },
            timeout=45,
        )
        if not response.ok:
            raise RuntimeError(f"A inserção foi enviada, mas a confirmação de leitura do Supabase falhou (HTTP {response.status_code}). Reexecute a conferência; a rotina é idempotente.")
        try:
            retorno_leitura = response.json()
        except Exception as exc:
            raise RuntimeError("O Supabase retornou JSON inválido ao confirmar as transações da Semana 1.") from exc
        if not isinstance(retorno_leitura, list):
            raise RuntimeError("O Supabase retornou formato inesperado ao confirmar as transações da Semana 1.")
        for item in retorno_leitura:
            if item.get("transacao_key"):
                lidos[str(item["transacao_key"])] = item

    ausentes = esperadas - set(lidos)
    if ausentes:
        raise RuntimeError(f"Supabase ainda não confirmou {len(ausentes)} transação(ões) da Semana 1. Não registrei o fechamento excepcional.")

    esperado_por_key = {r["transacao_key"]: r for r in rows}
    for chave, gravado in lidos.items():
        esperado = esperado_por_key[chave]
        if str(gravado.get("periodo_inicio") or "")[:10] != SEMANA1_INICIO.isoformat() or str(gravado.get("periodo_fim") or "")[:10] != SEMANA1_FIM.isoformat():
            raise RuntimeError("A leitura de retorno encontrou uma transação vinculada a outra semana. O fechamento excepcional não foi registrado.")
        if int(gravado.get("valor_centavos") or 0) != int(esperado.get("valor_centavos") or 0):
            raise RuntimeError("A leitura de retorno encontrou diferença de valor em uma transação; fechamento excepcional não registrado.")
        if str(gravado.get("status_atual") or "").strip() != str(esperado.get("status_atual") or "").strip():
            raise RuntimeError("A leitura de retorno encontrou diferença de STATUS em uma transação; fechamento excepcional não registrado.")
        if str(gravado.get("data_venda") or "")[:10] != str(esperado.get("data_venda") or "")[:10]:
            raise RuntimeError("A leitura de retorno encontrou diferença de data em uma transação; fechamento excepcional não registrado.")

    total_banco = sum(int(x.get("valor_centavos") or 0) for x in lidos.values())
    total_esperado = int(resumo_xlsm.get("valor_total_centavos") or 0)
    if total_banco != total_esperado or len(lidos) != len(rows):
        raise RuntimeError("A quantidade ou o valor lido de volta do Supabase não coincide com o XLSM. O fechamento excepcional não foi registrado.")
    return {
        "quantidade_esperada": len(rows),
        "quantidade_inserida_nesta_execucao": inseridas,
        "quantidade_ja_existente_igual": len(existentes_por_chave),
        "quantidade_confirmada_leitura": len(lidos),
        "valor_total_centavos_confirmado": total_banco,
        "valor_total_confirmado": total_banco / 100,
        "periodo_confirmado": {"inicio": SEMANA1_INICIO.isoformat(), "fim": SEMANA1_FIM.isoformat()},
    }


def _upload_manifest_storage(arquivos: list[dict[str, Any]], zip_bytes: bytes, run_token: str) -> list[dict[str, Any]]:
    from recuperacao_execucao import _upload_storage, _download_storage

    todos = list(arquivos)
    todos.append(_arquivo_memoria(
        "IMPORTACAO_SEMANA_1.zip", zip_bytes, "Pacote_Original",
        "Cópia byte a byte do ZIP recebido do usuário e incorporado ao projeto.",
    ))
    manifest = []
    for item in todos:
        categoria = re.sub(r"[^A-Za-z0-9_-]+", "_", item["categoria"])
        nome = re.sub(r"[^A-Za-z0-9._-]+", "_", item["nome"]).strip("._")[:120] or "arquivo.bin"
        storage_path = (
            f"excecoes_historicas/2026/12/semana-01/{run_token}/"
            f"{categoria}/{item['sha256']}_{nome}"
        )
        _upload_storage(storage_path, item["conteudo"], item["mime"])
        bytes_confirmados = _download_storage(storage_path)
        if hashlib.sha256(bytes_confirmados).hexdigest() != item["sha256"]:
            raise RuntimeError(f"A leitura de retorno do Storage divergiu para {item['nome']}. A importação foi interrompida antes de registrar a exceção.")
        manifest.append({
            "categoria": item["categoria"], "nome": item["nome"],
            "mime": item["mime"], "size": item["size"],
            "sha256": item["sha256"], "storage_path": storage_path,
            "proveniencia": item.get("proveniencia", ""),
        })
    return manifest


def _registrar_eventos_excecao(
    *, usuario: str, run_token: str, importado_em: str,
    manifest: list[dict[str, Any]], pacote: dict[str, Any],
    resumo_db: dict[str, Any],
) -> None:
    resumo = pacote["resumo_xlsm"]
    audit = pacote["sap"]
    equals = pacote["equals_auditoria"]
    common = {
        "origem": "excecao_historica_reconhecida",
        "excecao_historica": True,
        "importado_por": usuario,
        "importado_em": importado_em,
        "declaracao_responsavel": (
            "O responsável autenticado declara que as etapas operacionais da Semana 1 foram executadas na época. "
            "Este registro recupera o estado histórico; não reexecuta os motores e não recria datas/horários originais."
        ),
        "arquivos_importados": manifest,
        "resumo_xlsm": resumo,
        "auditoria_sap": audit,
        "auditoria_equals": equals,
        "transacoes_confirmadas_supabase": resumo_db,
        "alertas_auditoria": pacote["alertas"],
        "periodo_original": {"inicio": SEMANA1_INICIO.isoformat(), "fim": SEMANA1_FIM.isoformat()},
    }

    # Eventos operacionais de origem excepcional. Cada um mantém uma marca explícita
    # de proveniência, sem declarar que o motor foi reexecutado nesta recuperação.
    etapas = [
        ("montar_dados", "montagem_concluida_snapshot", "snapshot_registrado", "XLSM histórico recuperado e transações confirmadas por leitura no Supabase."),
        ("validacao_equals", "resultado_validacao_equals", "liberado_com_ressalvas", "Etapa reconhecida por exceção histórica; o CSV Equals anexado contém registros em aberto, conforme ressalva do dossiê."),
        ("validacao_baixa_automatica", "resultado_validacao_fbl5n", "excecao_historica_reconhecida", "Etapa reconhecida por declaração do responsável; relatório FBL5N original arquivado e auditado."),
        ("fb75", "validacao_pre_lancamento_fb75", "excecao_historica_reconhecida", "Lançamento FB75 reconhecido por exceção histórica; a importação não executa SAP."),
        ("validacao_sap", "check_baixas_sap_concluido", "excecao_historica_reconhecida", "Check SAP reconhecido por exceção histórica; diferenças documentais constam no dossiê."),
        ("validacao_sap", "fechamento_semanal_check", "fechamento_concluido", "Fechamento semanal recuperado como exceção histórica, declarado pelo responsável."),
        ("recalendarizacao", "recalendarizacao_confirmada", "confirmada_pelo_operador", "Recalendarização reconhecida por declaração do responsável na recuperação histórica."),
        ("validacao_sap_adq", "resultado_validacao_sap_adq", "excecao_historica_reconhecida", "Validação SAP x ADQ reconhecida por exceção histórica; não reexecutada nesta recuperação."),
    ]
    for etapa, evento, status, detalhe in etapas:
        registrar_evento_etapa(
            etapa=etapa, evento=evento, status=status,
            data_inicio=SEMANA1_INICIO, data_fim=SEMANA1_FIM,
            run_token=run_token, usuario=usuario,
            detalhe=detalhe,
            arquivo_nome="Relatorio_Semanal_Consolidado_20261201-20261206.xlsm",
            arquivo_hash=next((x["sha256"] for x in manifest if x["categoria"] == "Relatorio_Semanal_XLSM"), ""),
            dados={**common, "etapa_reconhecida_por_excecao": True, "etapa": etapa, "status_operacional": status},
        )

    registrar_evento_etapa(
        etapa="importacao_historica", evento=EVENTO_EXCECAO_SEMANA1,
        status="reconhecida", data_inicio=SEMANA1_INICIO, data_fim=SEMANA1_FIM,
        run_token=run_token, usuario=usuario,
        detalhe=(
            "Semana 1 reconhecida como exceção histórica por declaração do responsável autenticado. "
            "Arquivos originais arquivados em Storage privado e transações confirmadas por leitura no Supabase."
        ),
        arquivo_nome="IMPORTACAO_SEMANA_1.zip",
        arquivo_hash=pacote["pacote_sha256"],
        dados={**common, "status_etapas": {x[0]: "concluida_por_excecao_historica" for x in etapas}},
    )


def _evento_excecao_completo(eventos: list[dict[str, Any]], pacote: dict[str, Any]) -> dict[str, Any] | None:
    """Só considera a exceção concluída após leitura de evento, 8 etapas e manifesto íntegro."""
    evento = next((
        e for e in reversed(eventos or [])
        if e.get("evento") == EVENTO_EXCECAO_SEMANA1
        and e.get("status") == "reconhecida"
        and str(e.get("arquivo_hash") or "") == str(pacote.get("pacote_sha256") or "")
    ), None)
    if not evento:
        return None
    dados = evento.get("dados") if isinstance(evento.get("dados"), dict) else {}
    tx = dados.get("transacoes_confirmadas_supabase") if isinstance(dados.get("transacoes_confirmadas_supabase"), dict) else {}
    manifest = dados.get("arquivos_importados") if isinstance(dados.get("arquivos_importados"), list) else []
    try:
        confirmado = int(tx.get("quantidade_confirmada_leitura", 0)) == int(pacote["resumo_xlsm"]["quantidade_registros"])
        esperado = int(tx.get("quantidade_esperada", 0)) == int(pacote["resumo_xlsm"]["quantidade_registros"])
    except Exception:
        confirmado = esperado = False
    pacote_original = next((x for x in manifest if isinstance(x, dict) and x.get("categoria") == "Pacote_Original"), None)
    if not (confirmado and esperado and pacote_original and pacote_original.get("sha256") == pacote.get("pacote_sha256")):
        return None
    run_token = str(evento.get("run_token") or "")
    etapas = []
    for item in eventos or []:
        dados_item = item.get("dados") if isinstance(item.get("dados"), dict) else {}
        if run_token and item.get("run_token") == run_token and dados_item.get("etapa_reconhecida_por_excecao") is True:
            etapas.append(item)
    return evento if len(etapas) >= 8 else None


def importar_excecao_historica_semana1(usuario: str) -> dict[str, Any]:
    usuario = str(usuario or "").strip().lower()
    if usuario not in USUARIOS_AUTORIZADOS_EXCECAO:
        raise PermissionError("Somente o usuário responsável autorizado pode registrar a exceção histórica da Semana 1.")
    pacote, zip_bytes = _auditar_pacote()
    run_token = hashlib.sha256(
        f"EXCECAO_SEMANA1|{SEMANA1_INICIO}|{SEMANA1_FIM}|{pacote['pacote_sha256']}".encode("utf-8")
    ).hexdigest()

    eventos = consultar_eventos_periodo(SEMANA1_INICIO, SEMANA1_FIM, limite=5000)
    ja_importado = next((e for e in eventos if e.get("evento") == EVENTO_EXCECAO_SEMANA1 and e.get("status") == "reconhecida"), None)
    if ja_importado:
        dados_existentes = ja_importado.get("dados") if isinstance(ja_importado.get("dados"), dict) else {}
        sha_existente = str(ja_importado.get("arquivo_hash") or "")
        if sha_existente and sha_existente != pacote["pacote_sha256"]:
            raise RuntimeError("Já existe uma exceção histórica da Semana 1 com outro pacote. Nenhum dado foi alterado; a substituição exige revisão controlada.")
        importado_em = str(dados_existentes.get("importado_em") or ja_importado.get("criado_em") or agora_sao_paulo())
    else:
        dados_existentes = {}
        importado_em = agora_sao_paulo()
        registrar_evento_etapa(
            etapa="importacao_historica", evento="excecao_historica_semana1_em_andamento",
            status="em_andamento", data_inicio=SEMANA1_INICIO, data_fim=SEMANA1_FIM,
            run_token=run_token, usuario=usuario,
            detalhe="Importação da exceção histórica da Semana 1 iniciada; arquivos serão arquivados e a carga será insert-only.",
            arquivo_nome=ARQUIVO_PACOTE.name, arquivo_hash=pacote["pacote_sha256"],
            dados={"origem": "excecao_historica_reconhecida", "importado_por": usuario, "importado_em": importado_em},
        )

    try:
        # O caminho é determinístico por hash. Em reexecuções, o mesmo arquivo
        # substitui apenas a própria cópia idêntica, nunca outro período.
        manifest = _upload_manifest_storage(pacote["todos"], zip_bytes, run_token)
        resumo_db = _gravar_transacoes_insert_only(
            linhas_xlsm=pacote["transacoes"], resumo_xlsm=pacote["resumo_xlsm"],
            usuario=usuario, run_token=run_token,
            nome_arquivo=pacote["xlsm"]["nome"], hash_arquivo=pacote["xlsm"]["sha256"],
        )
        eventos_antes_reparo = consultar_eventos_periodo(SEMANA1_INICIO, SEMANA1_FIM, limite=5000)
        evento_previo_completo = _evento_excecao_completo(eventos_antes_reparo, pacote)
        if not evento_previo_completo:
            # Repara somente eventos desta mesma semana e deste mesmo pacote/hash.
            # Os event_keys são determinísticos; nenhum outro período é tocado.
            _registrar_eventos_excecao(
                usuario=usuario, run_token=run_token, importado_em=importado_em,
                manifest=manifest, pacote=pacote, resumo_db=resumo_db,
            )
        eventos_confirmacao = consultar_eventos_periodo(SEMANA1_INICIO, SEMANA1_FIM, limite=5000)
        evento_principal = next((
            e for e in eventos_confirmacao
            if e.get("evento") == EVENTO_EXCECAO_SEMANA1
            and e.get("status") == "reconhecida"
            and str(e.get("arquivo_hash") or "") == pacote["pacote_sha256"]
        ), None)
        if not evento_principal:
            raise RuntimeError("Os dados foram enviados, mas a leitura de retorno do evento de exceção não foi confirmada no histórico central.")
        eventos_etapas_confirmados = []
        for e in eventos_confirmacao:
            dados_evento = e.get("dados") if isinstance(e.get("dados"), dict) else {}
            if e.get("run_token") == run_token and dados_evento.get("etapa_reconhecida_por_excecao") is True:
                eventos_etapas_confirmados.append(e)
        if len(eventos_etapas_confirmados) < 8:
            raise RuntimeError(f"O evento principal existe, mas apenas {len(eventos_etapas_confirmados)}/8 eventos de etapa foram confirmados na leitura do histórico.")
    except Exception as exc:
        try:
            registrar_evento_etapa(
                etapa="importacao_historica", evento="excecao_historica_semana1_falhou",
                status="falhou", data_inicio=SEMANA1_INICIO, data_fim=SEMANA1_FIM,
                run_token=run_token, usuario=usuario,
                detalhe=f"A importação excepcional não foi concluída: {exc}",
                arquivo_nome=ARQUIVO_PACOTE.name, arquivo_hash=pacote["pacote_sha256"],
                dados={"origem": "excecao_historica_reconhecida", "falha": str(exc), "importado_em": importado_em},
            )
        except Exception:
            pass
        raise

    return {
        "ja_existia": bool(ja_importado),
        "importado_em": importado_em,
        "pacote_sha256": pacote["pacote_sha256"],
        "arquivos_arquivados": len(manifest),
        "manifest": manifest,
        "resumo_xlsm": pacote["resumo_xlsm"],
        "auditoria_sap": pacote["sap"],
        "auditoria_equals": pacote["equals_auditoria"],
        "alertas": pacote["alertas"],
        "transacoes": resumo_db,
    }


def _renderizar_auditoria_previa(pacote: dict[str, Any]) -> None:
    resumo = pacote["resumo_xlsm"]
    st.markdown("#### Conteúdo verificado do pacote incorporado")
    c1, c2, c3 = st.columns(3)
    c1.metric("Vendas no XLSM", f"{resumo['quantidade_registros']:,}".replace(",", "."))
    c2.metric("Valor da Semana 1", f"R$ {resumo['valor_total']:,.2f}".replace(",", "X").replace(".", ",").replace("X", "."))
    c3.metric("Arquivos de origem", str(len(pacote["todos"]) + 1))
    st.dataframe(
        __import__("pandas").DataFrame([
            {"Adquirente": nome, "Vendas": dados["quantidade"], "Valor": f"R$ {dados['valor_centavos']/100:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")}
            for nome, dados in sorted(resumo["por_adquirente"].items())
        ]), use_container_width=True, hide_index=True,
    )
    sap = pacote["sap"]
    equals = pacote.get("equals_auditoria") or {}
    status_equals = {_normalizar_nome(k): int(v or 0) for k, v in (equals.get("status") or {}).items()}
    eq_abertos = sum(v for k, v in status_equals.items() if "ABERTO" in k or "PENDENTE" in k)
    c_eq1, c_eq2, c_eq3 = st.columns(3)
    c_eq1.metric("Equals — registros", int(equals.get("linhas") or 0))
    c_eq2.metric("Equals — conciliados", sum(v for k, v in status_equals.items() if "CONCILIADO" in k))
    c_eq3.metric("Equals — em aberto", eq_abertos)
    st.markdown("#### Conferência dos relatórios SAP originais")
    st.dataframe(__import__("pandas").DataFrame([
        {"Relatório": t, "Linhas SAP": d["linhas_validas_periodo"], "Linhas XLSM": d["linhas_xlsm"],
         "Valor SAP": f"R$ {d['valor_relatorio']:,.2f}", "Valor XLSM": f"R$ {d['valor_xlsm']:,.2f}",
         "Diferença": f"R$ {d['diferenca']:,.2f}"}
        for t, d in sap.items()
    ]), use_container_width=True, hide_index=True)
    if pacote["alertas"]:
        for alerta in pacote["alertas"]:
            st.warning(alerta["mensagem"])
    st.caption(
        "O pacote é arquivado integralmente em Storage privado do portal. O arquivo Cielo de 07/12 permanece "
        "como material fora do período e não entra nos valores da Semana 1. Nenhum arquivo é enviado ao SharePoint."
    )


def renderizar_importacao_historica_semana(
    inicio: dt.date, fim: dt.date, semana: int, usuario: str,
    eventos: list[dict[str, Any]] | None = None,
    registros: list[dict[str, Any]] | None = None,
) -> None:
    """Exibe comando único para importar a exceção histórica da Semana 1."""
    if semana != SEMANA1_NUMERO or inicio != SEMANA1_INICIO or fim != SEMANA1_FIM:
        return
    usuario = str(usuario or "").strip().lower()
    eventos = eventos or []
    try:
        pacote_preview, _ = _auditar_pacote()
    except Exception as exc:
        st.error(f"Não foi possível validar o pacote interno da Semana 1: {exc}")
        return

    excecao = _evento_excecao_completo(eventos, pacote_preview)
    if excecao:
        dados = excecao.get("dados") if isinstance(excecao.get("dados"), dict) else {}
        st.success("Semana 1 recuperada e reconfirmada no histórico central do Supabase.")
        st.caption(f"Registrada por {dados.get('importado_por') or excecao.get('usuario')} em {dados.get('importado_em') or excecao.get('criado_em')}.")
        st.info("O histórico é somente leitura. A proveniência excepcional e as ressalvas técnicas permanecem no dossiê de aprovação.")
        return
    evento_incompleto = next((e for e in reversed(eventos) if e.get("evento") == EVENTO_EXCECAO_SEMANA1 and e.get("status") == "reconhecida"), None)

    with st.expander("🗂️ Recuperar Semana 1 — comando de exceção histórica", expanded=True):
        if evento_incompleto:
            st.warning("Existe um registro anterior de tentativa/exceção, mas ele não passou na conferência de integridade de todas as 8 etapas, manifesto e 382 transações. O comando abaixo tentará reparar somente o pacote/hash correspondente, sem alterar outras semanas.")
        st.warning(
            "Esta ação não reexecuta as páginas nem seus motores. Ela importa as 382 transações do XLSM com inserção segura, "
            "arquiva o ZIP e todas as fontes no Storage privado do portal e registra as etapas como concluídas por exceção histórica."
        )
        _renderizar_auditoria_previa(pacote_preview)

        if usuario not in USUARIOS_AUTORIZADOS_EXCECAO:
            st.error("O comando de exceção está restrito ao usuário responsável Tiago Nieva.")
            return
        confirmar = st.checkbox(
            "Confirmo que as etapas da Semana 1 foram executadas na época e reconheço que as ressalvas documentais acima serão preservadas no histórico e no PDF de aprovação.",
            key="confirmar_excecao_historica_semana1",
        )
        executar = st.button(
            "Registrar Semana 1 como exceção histórica e importar arquivos",
            type="primary", use_container_width=True,
            disabled=not confirmar,
            key="executar_excecao_historica_semana1",
        )
        if executar:
            try:
                with st.spinner("Arquivando os documentos e gravando somente transações ausentes da Semana 1 no histórico central..."):
                    resultado = importar_excecao_historica_semana1(usuario)
                tx = resultado.get("transacoes") or {}
                if resultado.get("ja_existia") and int(tx.get("quantidade_inserida_nesta_execucao", 0) or 0) == 0:
                    st.success("A exceção histórica já estava registrada e foi reconferida por leitura no Supabase. Nenhuma transação foi duplicada ou sobrescrita.")
                else:
                    st.success(
                        f"Importação confirmada no Supabase: {tx.get('quantidade_confirmada_leitura', 0)} transações verificadas por leitura, "
                        f"{tx.get('quantidade_inserida_nesta_execucao', 0)} inseridas nesta execução e "
                        f"{tx.get('quantidade_ja_existente_igual', 0)} já existentes idênticas."
                    )
                st.caption(
                    f"Valor confirmado: R$ {tx.get('valor_total_confirmado', 0):,.2f} · "
                    f"Arquivos arquivados: {resultado.get('arquivos_arquivados', 0)} · "
                    f"Responsável: {usuario} · {resultado.get('importado_em')}"
                )
                for alerta in resultado.get("alertas") or []:
                    st.warning(alerta.get("mensagem", str(alerta)))
                st.rerun()
            except Exception as exc:
                st.error(f"A exceção histórica NÃO foi concluída: {exc}")
                st.caption("Os registros financeiros existentes não são atualizados. Corrija a causa apontada e execute novamente; a rotina ignora chaves já inseridas e verifica tudo por leitura.")
