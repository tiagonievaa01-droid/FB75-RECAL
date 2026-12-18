"""Importação retroativa e auditável de semanas sem histórico no S.I.N. Portal CAR.

A rotina não reexecuta conciliações, não altera o SAP e não modifica os motores.
Ela registra o XLSM tratado no histórico transacional e arquiva os documentos
originais em Storage privado, criando eventos de etapa com a data real da importação.
"""
from __future__ import annotations

import csv
import datetime as dt
import hashlib
import io
import mimetypes
import re
import unicodedata
import uuid
import zipfile
from pathlib import PurePosixPath
from typing import Any

from historico_central import (
    _campo,
    _centavos,
    _date_iso,
    _ler_xml_planilha,
    agora_sao_paulo,
    consultar_eventos_periodo,
    registrar_evento_etapa,
    sincronizar_snapshot_xlsm,
)



def _nome_exibicao_usuario(usuario: str) -> str:
    local = str(usuario or "").strip().split("@", 1)[0]
    partes = [p for p in re.split(r"[._-]+", local) if p]
    return " ".join(p[:1].upper() + p[1:].lower() for p in partes) or "Usuário autenticado"

EXTENSOES_ACEITAS = [
    "xlsx", "xlsm", "xls", "csv", "pdf", "png", "jpg", "jpeg",
    "txt", "zip", "json", "docx", "doc", "xml",
]


def _nome_seguro(nome: str) -> str:
    base = str(nome or "arquivo.bin").replace("\\", "/").split("/")[-1]
    base = re.sub(r"[^A-Za-z0-9._-]+", "_", base).strip("._")
    return (base or "arquivo.bin")[:140]


def _conteudo(arquivo: Any) -> bytes:
    if arquivo is None:
        return b""
    try:
        return arquivo.getvalue()
    except Exception:
        try:
            arquivo.seek(0)
        except Exception:
            pass
        return arquivo.read()


class _ArquivoEmMemoria:
    """Adapta bytes extraídos do ZIP ao formato esperado pelo Streamlit uploader."""
    def __init__(self, nome: str, conteudo: bytes, mime: str | None = None, proveniencia: str = ""):
        self.name = nome
        self.type = mime or mimetypes.guess_type(nome)[0] or "application/octet-stream"
        self._conteudo = bytes(conteudo)
        self.proveniencia = proveniencia
        self.categoria_importacao = ""

    def getvalue(self) -> bytes:
        return self._conteudo


def _normalizar_nome(valor: Any) -> str:
    bruto = unicodedata.normalize("NFKD", str(valor or ""))
    bruto = "".join(ch for ch in bruto if not unicodedata.combining(ch))
    return re.sub(r"[^A-Z0-9]+", " ", bruto.upper()).strip()


def _extrair_pacote_semana1(arquivo_zip: Any) -> dict[str, Any]:
    """Abre com segurança o ZIP da semana e classifica as fontes sem alterar os originais."""
    conteudo_zip = _conteudo(arquivo_zip)
    if not conteudo_zip:
        raise ValueError("Anexe o ZIP completo da Semana 1.")
    try:
        zf = zipfile.ZipFile(io.BytesIO(conteudo_zip), "r")
    except Exception as exc:
        raise ValueError(f"O arquivo anexado não é um ZIP válido: {exc}") from exc

    with zf:
        entradas = [info for info in zf.infolist() if not info.is_dir()]
        if not entradas:
            raise ValueError("O ZIP não contém arquivos para importar.")
        if len(entradas) > 100:
            raise ValueError("O ZIP contém mais de 100 arquivos; revise o pacote antes de importar.")
        total_descompactado = sum(int(info.file_size or 0) for info in entradas)
        if total_descompactado > 150 * 1024 * 1024:
            raise ValueError("O conteúdo descompactado ultrapassa 150 MB. Divida o pacote e tente novamente.")

        xlsm_encontrados = []
        fbl5n_encontrados = []
        fbl3n_encontrados = []
        adquirentes: list[Any] = []
        equals: list[Any] = []
        fb75: list[Any] = []
        recalendarizacao: list[Any] = []
        sap_adq: list[Any] = []
        complementares: list[Any] = []
        nomes_extraidos: list[str] = []

        for info in entradas:
            nome_original = str(info.filename or "").replace("\\", "/")
            caminho = PurePosixPath(nome_original)
            if caminho.is_absolute() or any(parte in {"..", "."} for parte in caminho.parts):
                raise ValueError("O ZIP contém um caminho interno inválido; nenhum arquivo foi importado.")
            nome = caminho.name
            if not nome or nome.startswith(".") or nome in {"Thumbs.db", "desktop.ini"}:
                continue
            if info.flag_bits & 0x1:
                raise ValueError(f"O arquivo {nome} está protegido por senha. Envie o ZIP sem criptografia.")
            if int(info.file_size or 0) > 75 * 1024 * 1024:
                raise ValueError(f"O arquivo {nome} ultrapassa 75 MB e não pode ser processado nesta importação.")
            dados = zf.read(info)
            if not dados:
                continue
            nomes_extraidos.append(nome)
            mime = mimetypes.guess_type(nome)[0] or "application/octet-stream"
            normal = _normalizar_nome(nome)
            item = _ArquivoEmMemoria(nome, dados, mime, f"Arquivo original extraído do pacote {getattr(arquivo_zip, 'name', 'ZIP da Semana 1')}.")
            if nome.lower().endswith(".xlsm"):
                xlsm_encontrados.append(item)
            elif "FBL5N" in normal:
                fbl5n_encontrados.append(item)
            elif "FBL3N" in normal:
                fbl3n_encontrados.append(item)
            elif "EQUALS" in normal:
                equals.append(item)
            elif "FB75" in normal:
                fb75.append(item)
            elif "RECALENDAR" in normal:
                recalendarizacao.append(item)
            elif "SAP ADQ" in normal or "SAPXADQ" in normal:
                sap_adq.append(item)
            elif nome.lower().endswith((".xlsx", ".xls", ".csv", ".pdf", ".png", ".jpg", ".jpeg", ".txt", ".doc", ".docx", ".xml", ".json")):
                adquirentes.append(item)
            else:
                complementares.append(item)

        if len(xlsm_encontrados) != 1:
            raise ValueError(
                f"O ZIP precisa conter exatamente um XLSM tratado; foram encontrados {len(xlsm_encontrados)}."
            )
        if len(fbl5n_encontrados) > 1 or len(fbl3n_encontrados) > 1:
            raise ValueError("O ZIP contém mais de um relatório SAP do mesmo tipo. Mantenha apenas uma versão de FBL5N e uma de FBL3N.")
        if not adquirentes:
            raise ValueError("Não foram localizados arquivos de adquirentes ou bases de apoio no ZIP.")
        return {
            "xlsm": xlsm_encontrados[0],
            "adquirentes": adquirentes,
            "fbl5n": fbl5n_encontrados[0] if len(fbl5n_encontrados) == 1 else None,
            "fbl3n": fbl3n_encontrados[0] if len(fbl3n_encontrados) == 1 else None,
            "equals": equals, "fb75": fb75, "recalendarizacao": recalendarizacao,
            "sap_adq": sap_adq, "complementares": complementares,
            "pacote_info": {
                "arquivo": _nome_seguro(getattr(arquivo_zip, "name", "IMPORTACAO_SEMANA_1.zip")),
                "sha256": hashlib.sha256(conteudo_zip).hexdigest(),
                "size": len(conteudo_zip),
                "quantidade_arquivos": len(nomes_extraidos),
                "arquivos": nomes_extraidos,
            },
        }


def _derivar_relatorio_sap_do_xlsm(xlsm_bytes: bytes, tipo: str, semana: int) -> tuple[Any, dict[str, Any]]:
    """Gera CSV identificado como derivado da aba Dados_SAP, nunca como export original SAP."""
    tipo = str(tipo or "").strip().upper()
    if tipo not in {"FBL5N", "FBL3N"}:
        raise ValueError("Tipo SAP inválido para extração do XLSM.")
    try:
        registros = _ler_xml_planilha(xlsm_bytes, "Dados_SAP")
    except Exception as exc:
        raise ValueError(
            f"O XLSM não contém uma aba Dados_SAP legível para extrair os dados {tipo}: {exc}"
        ) from exc
    filtrados = []
    for linha in registros:
        tipo_linha = str(_campo(linha, "TRANSAÇÃO SAP", "TRANSACAO SAP") or "").strip().upper()
        semana_linha = _normalizar_nome(_campo(linha, "SEMANAS", "SEMANA"))
        if tipo_linha != tipo:
            continue
        if semana_linha and semana_linha != _normalizar_nome(f"Semana {semana}"):
            continue
        filtrados.append(linha)
    if not filtrados:
        raise ValueError(
            f"Não existem linhas {tipo} da Semana {semana} na aba Dados_SAP do XLSM."
        )

    cabecalhos = [k for k in filtrados[0].keys() if not str(k).startswith("__")]
    saida = io.StringIO(newline="")
    escritor = csv.DictWriter(saida, fieldnames=cabecalhos, delimiter=";", lineterminator="\n", extrasaction="ignore")
    escritor.writeheader()
    for linha in filtrados:
        escritor.writerow({k: ("" if linha.get(k) is None else str(linha.get(k))) for k in cabecalhos})
    nome = f"{tipo}_DERIVADO_DA_ABA_DADOS_SAP_DO_XLSM.csv"
    nota = (
        f"Evidência derivada da aba Dados_SAP do XLSM tratado; filtro TRANSAÇÃO SAP={tipo} "
        f"e SEMANAS=Semana {semana}. Não é o arquivo original exportado diretamente do SAP."
    )
    arquivo = _ArquivoEmMemoria(nome, saida.getvalue().encode("utf-8-sig"), "text/csv", nota)
    arquivo.categoria_importacao = f"SAP_{tipo}_DERIVADO_XLSM"
    valor_centavos = sum(
        _centavos(_campo(linha, "VALOR")) for linha in filtrados
    )
    resumo = {
        "tipo": tipo,
        "linhas": len(filtrados),
        "valor_centavos": valor_centavos,
        "valor_total": valor_centavos / 100,
        "origem": "aba Dados_SAP do XLSM tratado",
        "arquivo_derivado": nome,
        "proveniencia": nota,
    }
    return arquivo, resumo


def _validar_xlsm_semana(conteudo: bytes, inicio: dt.date, fim: dt.date) -> dict[str, Any]:
    if not conteudo:
        raise ValueError("Anexe o XLSM tratado da semana.")
    try:
        registros = _ler_xml_planilha(conteudo, "Dados_Adquirentes")
    except Exception as exc:
        raise ValueError(f"Não foi possível ler a aba Dados_Adquirentes do XLSM: {exc}") from exc

    dentro = []
    fora = 0
    sem_data = 0
    adquirentes = set()
    status: dict[str, int] = {}
    datas_com_registro: dict[str, int] = {}
    for linha in registros:
        data_txt = _date_iso(_campo(linha, "TRANSACAO", "DATA VENDA", "DATA DA VENDA"))
        if not data_txt:
            sem_data += 1
            continue
        data = dt.date.fromisoformat(data_txt)
        if not (inicio <= data <= fim):
            fora += 1
            continue
        dentro.append(linha)
        datas_com_registro[data.isoformat()] = datas_com_registro.get(data.isoformat(), 0) + 1
        adquirente = str(_campo(linha, "ADQUIRENTE") or "").strip()
        if adquirente:
            adquirentes.add(adquirente)
        st_linha = str(_campo(linha, "STATUS") or "Não informado").strip()
        status[st_linha] = status.get(st_linha, 0) + 1

    if not dentro:
        raise ValueError(
            f"O XLSM foi lido, mas não contém vendas com data entre {inicio:%d/%m/%Y} e {fim:%d/%m/%Y}."
        )
    if not adquirentes:
        raise ValueError("Não foi localizada a coluna ADQUIRENTE preenchida nas vendas da semana.")
    return {
        "quantidade_registros": len(dentro),
        "linhas_fora_do_periodo": fora,
        "linhas_sem_data": sem_data,
        "adquirentes": sorted(adquirentes),
        "status": status,
        "datas_com_registro": dict(sorted(datas_com_registro.items())),
        "dias_sem_registro": [
            (inicio + dt.timedelta(days=i)).isoformat()
            for i in range((fim - inicio).days + 1)
            if (inicio + dt.timedelta(days=i)).isoformat() not in datas_com_registro
        ],
    }


def _normalizar_uploads(
    *, xlsm: Any, adquirentes: list[Any], fbl5n: Any, fbl3n: Any,
    equals: list[Any], fb75: list[Any], recalendarizacao: list[Any],
    sap_adq: list[Any], complementares: list[Any],
) -> list[dict[str, Any]]:
    itens: list[tuple[str, Any]] = []
    if xlsm is not None:
        itens.append(("Relatorio_Semanal_XLSM", xlsm))
    itens.extend(("Adquirentes", f) for f in (adquirentes or []))
    if fbl5n is not None:
        itens.append((getattr(fbl5n, "categoria_importacao", "") or "SAP_FBL5N", fbl5n))
    if fbl3n is not None:
        itens.append((getattr(fbl3n, "categoria_importacao", "") or "SAP_FBL3N", fbl3n))
    itens.extend(("Evidencias_Equals", f) for f in (equals or []))
    itens.extend(("Evidencias_FB75", f) for f in (fb75 or []))
    itens.extend(("Evidencias_Recalendarizacao", f) for f in (recalendarizacao or []))
    itens.extend(("Evidencias_SAP_ADQ", f) for f in (sap_adq or []))
    itens.extend(("Outras_Evidencias", f) for f in (complementares or []))

    resultado = []
    for categoria, arquivo in itens:
        dados = _conteudo(arquivo)
        if not dados:
            continue
        nome = _nome_seguro(getattr(arquivo, "name", "arquivo.bin"))
        mime = (
            getattr(arquivo, "type", "")
            or mimetypes.guess_type(nome)[0]
            or "application/octet-stream"
        )
        resultado.append({
            "categoria": categoria,
            "nome": nome,
            "mime": mime,
            "size": len(dados),
            "sha256": hashlib.sha256(dados).hexdigest(),
            "proveniencia": str(getattr(arquivo, "proveniencia", "") or "Arquivo original anexado pelo operador."),
            "conteudo": dados,
        })
    return resultado


def _carregar_arquivos_storage(
    arquivos: list[dict[str, Any]], inicio: dt.date, semana: int, run_token: str,
) -> list[dict[str, Any]]:
    from recuperacao_execucao import _upload_storage

    manifest = []
    for item in arquivos:
        categoria = re.sub(r"[^A-Za-z0-9_-]+", "_", item["categoria"])
        nome = item["nome"]
        path = (
            f"importacoes_retroativas/{inicio.year}/{inicio.month:02d}/"
            f"semana-{semana:02d}/{run_token}/{categoria}/"
            f"{item['sha256']}_{nome}"
        )
        _upload_storage(path, item["conteudo"], item["mime"])
        manifest.append({
            "categoria": item["categoria"],
            "nome": nome,
            "mime": item["mime"],
            "size": item["size"],
            "sha256": item["sha256"],
            "proveniencia": item.get("proveniencia", ""),
            "storage_path": path,
        })
    return manifest


def _registrar_etapas_importadas(
    *, inicio: dt.date, fim: dt.date, run_token: str, usuario: str,
    importado_em: str, manifest: list[dict[str, Any]],
    equals_ok: bool, baixa_ok: bool, fb75_ok: bool, check_ok: bool,
    fechamento_ok: bool, recalendarizacao_ok: bool, adq_ok: bool,
    resumo_xlsm: dict[str, Any],
) -> None:
    base_dados = {
        "origem": "importacao_retroativa",
        "importacao_retroativa": True,
        "importado_por": usuario,
        "importado_em": importado_em,
        "periodo_original": {"inicio": inicio.isoformat(), "fim": fim.isoformat()},
        "observacao_auditoria": (
            "Registro retroativo efetuado no portal na data informada. "
            "Os horários originais de execução não foram presumidos nem recriados."
        ),
        "arquivos_importados": manifest,
    }

    # A montagem é considerada recuperada porque o XLSM foi efetivamente lido,
    # filtrado pelo período e sincronizado no histórico transacional.
    registrar_evento_etapa(
        etapa="montar_dados", evento="montagem_concluida_snapshot",
        status="snapshot_registrado", data_inicio=inicio, data_fim=fim,
        run_token=run_token, usuario=usuario,
        detalhe="XLSM tratado importado retroativamente; transações do período registradas no histórico central.",
        arquivo_nome=next((x["nome"] for x in manifest if x["categoria"] == "Relatorio_Semanal_XLSM"), ""),
        arquivo_hash=next((x["sha256"] for x in manifest if x["categoria"] == "Relatorio_Semanal_XLSM"), ""),
        dados={**base_dados, "resumo_xlsm": resumo_xlsm},
    )

    etapas = [
        {
            "etapa": "validacao_equals", "evento": "resultado_validacao_equals",
            "status": "conciliado_100" if equals_ok else "pendente_importacao_retroativa",
            "ok": equals_ok, "detalhe": "Validação Equals confirmada como concluída na execução original." if equals_ok else "Validação Equals ainda não confirmada na importação retroativa.",
            "categorias": ["Evidencias_Equals", "Adquirentes", "Relatorio_Semanal_XLSM"],
        },
        {
            "etapa": "validacao_baixa_automatica", "evento": "resultado_validacao_fbl5n",
            "status": "baixa_automatica_confirmada" if baixa_ok else "pendente_importacao_retroativa",
            "ok": baixa_ok, "detalhe": "Baixa automática confirmada como concluída na execução original." if baixa_ok else "Validação de Baixa Automática ainda não confirmada na importação retroativa.",
            "categorias": ["SAP_FBL5N", "SAP_FBL5N_DERIVADO_XLSM", "Relatorio_Semanal_XLSM"],
        },
        {
            "etapa": "fb75", "evento": "validacao_pre_lancamento_fb75",
            "status": "validado_para_execucao" if fb75_ok else "pendente_importacao_retroativa",
            "ok": fb75_ok, "detalhe": "Execução FB75 confirmada como concluída na execução original." if fb75_ok else "Execução FB75 ainda não confirmada na importação retroativa.",
            "categorias": ["Evidencias_FB75", "SAP_FBL3N", "SAP_FBL5N", "SAP_FBL3N_DERIVADO_XLSM", "SAP_FBL5N_DERIVADO_XLSM"],
        },
        {
            "etapa": "validacao_sap", "evento": "check_baixas_sap_concluido",
            "status": "conciliado_100" if check_ok else "pendente_importacao_retroativa",
            "ok": check_ok, "detalhe": "Check das Baixas SAP (FBL3N + FBL5N) confirmado como 100% na execução original." if check_ok else "Check das Baixas SAP ainda não confirmado como 100% na importação retroativa.",
            "categorias": ["SAP_FBL5N", "SAP_FBL3N", "SAP_FBL5N_DERIVADO_XLSM", "SAP_FBL3N_DERIVADO_XLSM"],
        },
        {
            "etapa": "validacao_sap", "evento": "fechamento_semanal_check",
            "status": "fechamento_concluido" if fechamento_ok else "fechamento_pendente",
            "ok": fechamento_ok, "detalhe": "Fechamento semanal da execução original recuperado por importação retroativa." if fechamento_ok else "Fechamento semanal não foi confirmado como encerrado.",
            "categorias": ["SAP_FBL5N", "SAP_FBL3N", "SAP_FBL5N_DERIVADO_XLSM", "SAP_FBL3N_DERIVADO_XLSM"],
        },
        {
            "etapa": "recalendarizacao", "evento": "recalendarizacao_confirmada",
            "status": "confirmada_pelo_operador" if recalendarizacao_ok else "pendente_importacao_retroativa",
            "ok": recalendarizacao_ok, "detalhe": "Recalendarização confirmada como concluída na execução original." if recalendarizacao_ok else "Recalendarização ainda não confirmada na importação retroativa.",
            "categorias": ["Evidencias_Recalendarizacao"],
        },
        {
            "etapa": "validacao_sap_adq", "evento": "resultado_validacao_sap_adq",
            "status": "conciliado_100" if adq_ok else "pendente_importacao_retroativa",
            "ok": adq_ok, "detalhe": "Validação SAP x ADQ confirmada como 100% na execução original." if adq_ok else "Validação SAP x ADQ ainda não confirmada na importação retroativa.",
            "categorias": ["Evidencias_SAP_ADQ", "SAP_FBL3N", "SAP_FBL5N", "SAP_FBL3N_DERIVADO_XLSM", "SAP_FBL5N_DERIVADO_XLSM"],
        },
    ]

    for item in etapas:
        evidencias = [x for x in manifest if x["categoria"] in item["categorias"]]
        registrar_evento_etapa(
            etapa=item["etapa"], evento=item["evento"], status=item["status"],
            data_inicio=inicio, data_fim=fim, run_token=run_token,
            usuario=usuario, detalhe=item["detalhe"],
            arquivo_nome=(evidencias[0]["nome"] if evidencias else ""),
            arquivo_hash=(evidencias[0]["sha256"] if evidencias else ""),
            dados={**base_dados, "etapa_confirmada_pelo_operador": bool(item["ok"]), "evidencias": evidencias,
                   "baixa_100": bool(baixa_ok) if item["etapa"] == "validacao_baixa_automatica" else None,
                   "check_100": bool(check_ok) if item["evento"] == "check_baixas_sap_concluido" else None},
        )


def importar_semana_retroativamente(
    *, inicio: dt.date, fim: dt.date, semana: int, usuario: str,
    xlsm: Any, adquirentes: list[Any], fbl5n: Any, fbl3n: Any,
    equals: list[Any], fb75: list[Any], recalendarizacao: list[Any],
    sap_adq: list[Any], complementares: list[Any],
    equals_ok: bool, baixa_ok: bool, fb75_ok: bool, check_ok: bool,
    fechamento_ok: bool, recalendarizacao_ok: bool, adq_ok: bool,
    pacote_zip: Any | None = None,
) -> dict[str, Any]:
    """Importa documentos e eventos históricos; não executa nenhum motor de conciliação."""
    usuario = str(usuario or "").strip().lower()
    if not usuario:
        raise PermissionError("Não foi possível identificar o usuário autenticado.")
    if fim < inicio:
        raise ValueError("O período selecionado é inválido.")

    pacote_info: dict[str, Any] = {}
    if pacote_zip is not None:
        uploads_manualmente = any([
            xlsm is not None, bool(adquirentes), fbl5n is not None, fbl3n is not None,
            bool(equals), bool(fb75), bool(recalendarizacao), bool(sap_adq), bool(complementares),
        ])
        if uploads_manualmente:
            raise ValueError("Use o ZIP completo ou os campos individuais, mas não misture os dois métodos na mesma importação.")
        pacote = _extrair_pacote_semana1(pacote_zip)
        xlsm = pacote["xlsm"]
        adquirentes = pacote["adquirentes"]
        fbl5n, fbl3n = pacote["fbl5n"], pacote["fbl3n"]
        equals, fb75 = pacote["equals"], pacote["fb75"]
        recalendarizacao, sap_adq = pacote["recalendarizacao"], pacote["sap_adq"]
        complementares = pacote["complementares"]
        pacote_info = pacote["pacote_info"]

    if xlsm is None:
        raise ValueError("Anexe o XLSM tratado da Semana 1 ou o ZIP completo da semana.")
    if not adquirentes:
        raise ValueError("Anexe os relatórios das adquirentes da semana para compor o dossiê histórico.")
    if fechamento_ok and not check_ok:
        raise ValueError("Para recuperar o Fechamento Semanal como concluído, confirme primeiro o Check SAP em 100%.")
    if check_ok and not fb75_ok:
        raise ValueError("O Check SAP não pode ser marcado como concluído sem confirmar a execução FB75 anterior.")
    if fb75_ok and not baixa_ok:
        raise ValueError("A execução FB75 não pode ser marcada como concluída sem confirmar a Baixa Automática anterior.")
    if baixa_ok and not equals_ok:
        raise ValueError("A Baixa Automática não pode ser marcada como concluída sem confirmar a Validação Equals anterior.")
    if recalendarizacao_ok and not fechamento_ok:
        raise ValueError("A Recalendarização não pode ser confirmada antes do fechamento semanal.")
    if adq_ok and not recalendarizacao_ok:
        raise ValueError("A Validação SAP x ADQ não pode ser confirmada antes da Recalendarização.")

    xlsm_bytes = _conteudo(xlsm)
    resumo_validacao = _validar_xlsm_semana(xlsm_bytes, inicio, fim)
    relatorios_sap_derivados: dict[str, Any] = {}
    if fbl5n is None:
        fbl5n, relatorios_sap_derivados["FBL5N"] = _derivar_relatorio_sap_do_xlsm(xlsm_bytes, "FBL5N", semana)
    if fbl3n is None:
        fbl3n, relatorios_sap_derivados["FBL3N"] = _derivar_relatorio_sap_do_xlsm(xlsm_bytes, "FBL3N", semana)
    resumo_validacao["pacote_origem"] = pacote_info
    resumo_validacao["relatorios_sap_derivados"] = relatorios_sap_derivados
    arquivos = _normalizar_uploads(
        xlsm=xlsm, adquirentes=adquirentes, fbl5n=fbl5n, fbl3n=fbl3n,
        equals=equals, fb75=fb75, recalendarizacao=recalendarizacao,
        sap_adq=sap_adq, complementares=complementares,
    )
    lista_hashes = sorted(f"{a['categoria']}|{a['sha256']}" for a in arquivos)
    # O token depende do período e dos documentos, não do login: se a primeira
    # tentativa cair, outro operador autorizado pode retomá-la com os mesmos arquivos.
    run_token = hashlib.sha256(
        (f"importacao-retroativa|{inicio.isoformat()}|{fim.isoformat()}|" + "|".join(lista_hashes)).encode("utf-8")
    ).hexdigest()

    eventos_anteriores = consultar_eventos_periodo(inicio, fim, limite=5000)
    if any(e.get("evento") == "importacao_retroativa_registrada" and e.get("status") == "importada" for e in eventos_anteriores):
        raise RuntimeError("Já existe uma importação retroativa concluída para esta semana. Para evitar duplicidade financeira, não é permitido importar novamente por esta tela.")
    tentativas_parciais = [
        e for e in eventos_anteriores
        if e.get("evento") == "importacao_retroativa_em_andamento"
        and e.get("status") == "em_andamento"
    ]
    tokens_parciais = {str(e.get("run_token") or "") for e in tentativas_parciais if e.get("run_token")}
    if tokens_parciais and run_token not in tokens_parciais:
        raise RuntimeError(
            "Foi encontrada uma tentativa parcial de importação. Para não misturar versões do XLSM e dos relatórios, "
            "reenvie exatamente os mesmos arquivos usados na tentativa anterior."
        )

    manifest = _carregar_arquivos_storage(arquivos, inicio, semana, run_token)
    importado_em = agora_sao_paulo()
    registrar_evento_etapa(
        etapa="importacao_historica", evento="importacao_retroativa_em_andamento",
        status="em_andamento", data_inicio=inicio, data_fim=fim,
        run_token=run_token, usuario=usuario,
        detalhe="Importação retroativa iniciada; documentos estão sendo registrados no histórico.",
        dados={
            "origem": "importacao_retroativa", "importacao_retroativa": True,
            "importado_por": usuario, "importado_em": importado_em,
            "arquivos_importados": manifest,
        },
    )

    # Snapshot transacional idempotente; somente linhas dentro do período entram no resumo.
    resumo_snapshot = sincronizar_snapshot_xlsm(
        xlsm_bytes=xlsm_bytes, data_inicio=inicio, data_fim=fim,
        run_token=run_token, usuario=usuario,
        nome_arquivo=_nome_seguro(getattr(xlsm, "name", "Relatorio_Semanal_Consolidado.xlsm")),
        etapa="montar_dados", evento="montagem_concluida_snapshot",
    )

    # Duplica o XLSM no histórico legado utilizado pela consulta de relatórios semanais.
    # Se a tabela/bucket legado não estiver disponível, o snapshot e os arquivos anexados
    # permanecem no histórico central e no dossiê; a falha é devolvida como aviso.
    aviso_historico_legado = ""
    try:
        from historico_relatorio_semanal import persistir_relatorio_semanal
        persistir_relatorio_semanal(
            xlsm_bytes=xlsm_bytes, run_token=run_token,
            data_inicio=inicio, data_fim=fim, semana_ref=semana,
            resumo={
                "quantidade_registros": resumo_snapshot.get("quantidade_registros", 0),
                "valor_total": int(resumo_snapshot.get("valor_total_centavos", 0) or 0) / 100,
                "status": resumo_snapshot.get("status", {}),
            },
            usuario=usuario,
        )
    except Exception as exc:
        aviso_historico_legado = str(exc)

    _registrar_etapas_importadas(
        inicio=inicio, fim=fim, run_token=run_token, usuario=usuario,
        importado_em=importado_em, manifest=manifest,
        equals_ok=equals_ok, baixa_ok=baixa_ok, fb75_ok=fb75_ok,
        check_ok=check_ok, fechamento_ok=fechamento_ok,
        recalendarizacao_ok=recalendarizacao_ok, adq_ok=adq_ok,
        resumo_xlsm={**resumo_validacao, **resumo_snapshot},
    )

    xlsm_manifest = next((x for x in manifest if x["categoria"] == "Relatorio_Semanal_XLSM"), {})
    registrar_evento_etapa(
        etapa="importacao_historica", evento="importacao_retroativa_registrada",
        status="importada", data_inicio=inicio, data_fim=fim,
        run_token=run_token, usuario=usuario,
        detalhe=(
            f"Semana {semana} importada retroativamente por {_nome_exibicao_usuario(usuario)} em {importado_em}. "
            "A data/hora deste evento é a data da importação no portal, não a data original de execução."
        ),
        arquivo_nome=xlsm_manifest.get("nome", ""),
        arquivo_hash=xlsm_manifest.get("sha256", ""),
        dados={
            "origem": "importacao_retroativa", "importacao_retroativa": True,
            "importado_por": usuario, "importado_em": importado_em,
            "periodo_original": {"inicio": inicio.isoformat(), "fim": fim.isoformat()},
            "arquivos_importados": manifest,
            "resumo_xlsm": {**resumo_validacao, **resumo_snapshot},
            "status_etapas": {
                "validacao_equals": "concluida" if equals_ok else "pendente",
                "validacao_baixa_automatica": "concluida" if baixa_ok else "pendente",
                "fb75": "concluida" if fb75_ok else "pendente",
                "check_baixas_sap": "concluida" if check_ok else "pendente",
                "fechamento_semanal": "concluido" if fechamento_ok else "pendente",
                "recalendarizacao": "concluida" if recalendarizacao_ok else "pendente",
                "validacao_sap_adq": "concluida" if adq_ok else "pendente",
            },
            "horarios_originais_preservados": False,
            "aviso_historico_legado": aviso_historico_legado,
        },
    )

    return {
        "run_token": run_token,
        "manifest": manifest,
        "resumo": {**resumo_validacao, **resumo_snapshot,
                    "relatorios_sap_derivados": relatorios_sap_derivados,
                    "pacote_origem": pacote_info},
        "importado_em": importado_em,
        "aviso_historico_legado": aviso_historico_legado,
    }


def renderizar_importacao_historica_semana(
    inicio: dt.date, fim: dt.date, semana: int, usuario: str,
    eventos: list[dict[str, Any]] | None = None,
    registros: list[dict[str, Any]] | None = None,
) -> None:
    """Exibe o botão de importação na semana 1 quando não existe histórico financeiro."""
    import streamlit as st
    # Esta recuperação específica é para a Semana 1 de dezembro/2026.
    if semana != 1 or inicio != dt.date(2026, 12, 1) or fim != dt.date(2026, 12, 6):
        return
    eventos = eventos or []
    registros = registros or []
    importacoes_ok = [e for e in eventos if e.get("evento") == "importacao_retroativa_registrada" and e.get("status") == "importada"]
    if importacoes_ok:
        ultimo = sorted(importacoes_ok, key=lambda e: str(e.get("criado_em") or ""))[-1]
        dados = ultimo.get("dados") if isinstance(ultimo.get("dados"), dict) else {}
        st.success("Histórico da Semana 1 já foi importado.")
        st.caption(
            f"Importado por {dados.get('importado_por') or ultimo.get('usuario') or 'usuário não identificado'} · "
            f"{dados.get('importado_em') or ultimo.get('criado_em') or 'data/hora não informada'}"
        )
        return
    tentativa_parcial = any(
        e.get("evento") == "importacao_retroativa_em_andamento"
        or (isinstance(e.get("dados"), dict) and e["dados"].get("importacao_retroativa"))
        for e in eventos
    )
    if (eventos or registros) and not tentativa_parcial:
        st.info("A Semana 1 já possui registros operacionais parciais. A importação completa fica oculta para evitar duplicidade financeira; confira o passo a passo antes de qualquer recuperação.")
        return
    if tentativa_parcial:
        st.warning("Foi localizada uma tentativa de importação retroativa não concluída. Para retomar sem misturar dados, reenvie exatamente os mesmos arquivos.")

    with st.expander("📥 Importar histórico retroativo da Semana 1 — 01/12/2026 a 06/12/2026", expanded=False):
        st.warning(
            "Use esta opção somente para recuperar uma semana já trabalhada, mas que não foi gravada no histórico. "
            "A importação não reexecuta Equals, FBL5N, FB75, Check SAP ou Recalendarização; apenas arquiva os documentos e registra as etapas que você confirmar."
        )
        st.caption(
            "O portal registra quem importou e a data/hora da recuperação. Como o histórico original não foi gravado, "
            "os horários exatos em que as etapas foram executadas na época não serão inventados."
        )
        with st.form("form_importacao_retroativa_semana1_202612", clear_on_submit=False):
            pacote_zip = st.file_uploader(
                "Pacote completo da Semana 1 (.zip) — opção recomendada",
                type=["zip"], key="import_semana1_pacote_zip",
                help="O portal extrai o XLSM e as bases das adquirentes. Se os relatórios SAP separados não estiverem no ZIP, serão geradas evidências derivadas da aba Dados_SAP do XLSM, identificadas como derivadas e não como exportações originais.",
            )
            st.caption("Ou, alternativamente, envie os documentos individualmente nos campos abaixo. Não utilize os dois métodos ao mesmo tempo.")
            xlsm = st.file_uploader(
                "1. Relatório Semanal Consolidado tratado (.xlsm) — obrigatório",
                type=["xlsm"], key="import_semana1_xlsm",
            )
            adquirentes = st.file_uploader(
                "2. Relatórios das adquirentes e bases de apoio — obrigatório",
                type=EXTENSOES_ACEITAS, accept_multiple_files=True,
                key="import_semana1_adquirentes",
                help="Selecione todos os arquivos utilizados na Semana 1: Stone, Pagar.me Filiais, GetNet, ControlPay, PayGo, Pagar.me Matriz, Base ID SAP e demais fontes aplicáveis.",
            )
            col1, col2 = st.columns(2)
            with col1:
                fbl5n = st.file_uploader(
                    "3. Relatório SAP FBL5N original (opcional; pode ser extraído do XLSM)",
                    type=EXTENSOES_ACEITAS, key="import_semana1_fbl5n",
                )
            with col2:
                fbl3n = st.file_uploader(
                    "4. Relatório SAP FBL3N original (opcional; pode ser extraído do XLSM)",
                    type=EXTENSOES_ACEITAS, key="import_semana1_fbl3n",
                )
            st.markdown("**Evidências complementares (opcional)**")
            equals = st.file_uploader("Validação Equals", type=EXTENSOES_ACEITAS, accept_multiple_files=True, key="import_semana1_equals")
            fb75 = st.file_uploader("Lançamento / auditoria FB75", type=EXTENSOES_ACEITAS, accept_multiple_files=True, key="import_semana1_fb75")
            recalendarizacao = st.file_uploader("Recalendarização", type=EXTENSOES_ACEITAS, accept_multiple_files=True, key="import_semana1_recal")
            sap_adq = st.file_uploader("Validação SAP x ADQ", type=EXTENSOES_ACEITAS, accept_multiple_files=True, key="import_semana1_sap_adq")
            complementares = st.file_uploader("Outras evidências / prints / comprovantes", type=EXTENSOES_ACEITAS, accept_multiple_files=True, key="import_semana1_complementares")

            st.markdown("##### Confirmação do passo a passo histórico")
            st.caption("Marque somente as etapas que foram efetivamente concluídas na Semana 1.")
            equals_ok = st.checkbox("Validação Equals concluída (100% ou liberada com ressalvas registradas)", key="import_semana1_equals_ok")
            baixa_ok = st.checkbox("Validação de Baixa Automática (FBL5N) concluída", key="import_semana1_baixa_ok")
            fb75_ok = st.checkbox("Lançamento SAP (FB75) executado e conferido", key="import_semana1_fb75_ok")
            check_ok = st.checkbox("Check das Baixas SAP (FBL3N + FBL5N) conciliado em 100%", key="import_semana1_check_ok")
            fechamento_ok = st.checkbox("Fechamento semanal foi encerrado no Check das Baixas", key="import_semana1_fechamento_ok")
            recalendarizacao_ok = st.checkbox("Recalendarização concluída e confirmada", key="import_semana1_recal_ok")
            adq_ok = st.checkbox("Validação SAP x ADQ concluída em 100%", key="import_semana1_adq_ok")
            confirmar = st.checkbox(
                "Confirmo que anexei todos os relatórios aplicáveis das adquirentes da Semana 1 (01/12 a 06/12/2026) e marquei apenas etapas realmente concluídas na época.",
                key="import_semana1_confirmar",
            )
            enviar = st.form_submit_button(
                "Importar Semana 1 para o histórico", type="primary", use_container_width=True,
            )

        if enviar:
            if not confirmar:
                st.error("Confirme a correspondência dos documentos com o período e a veracidade das etapas marcadas.")
                return
            try:
                resultado = importar_semana_retroativamente(
                    inicio=inicio, fim=fim, semana=semana, usuario=usuario,
                    xlsm=xlsm, adquirentes=list(adquirentes or []),
                    fbl5n=fbl5n, fbl3n=fbl3n,
                    equals=list(equals or []), fb75=list(fb75 or []),
                    recalendarizacao=list(recalendarizacao or []),
                    sap_adq=list(sap_adq or []), complementares=list(complementares or []),
                    equals_ok=equals_ok, baixa_ok=baixa_ok, fb75_ok=fb75_ok,
                    check_ok=check_ok, fechamento_ok=fechamento_ok,
                    recalendarizacao_ok=recalendarizacao_ok, adq_ok=adq_ok,
                    pacote_zip=pacote_zip,
                )
                st.success(
                    f"Semana {semana} importada. {resultado['resumo'].get('quantidade_registros', 0)} vendas foram registradas no histórico financeiro."
                )
                st.caption(
                    f"Importado por {usuario} em {resultado['importado_em']}. "
                    f"Adquirentes localizadas no XLSM: {', '.join(resultado['resumo'].get('adquirentes', []))}."
                )
                sap_derivados = resultado["resumo"].get("relatorios_sap_derivados") or {}
                for tipo, detalhe in sap_derivados.items():
                    st.info(
                        f"{tipo} extraído da aba Dados_SAP do XLSM: {detalhe.get('linhas', 0)} linhas · "
                        f"R$ {detalhe.get('valor_total', 0):,.2f}. Evidência identificada como derivada, não como export original do SAP."
                    )
                dias_sem_dado = resultado["resumo"].get("dias_sem_registro") or []
                if dias_sem_dado:
                    st.warning(
                        "O XLSM não contém vendas nestas datas: "
                        + ", ".join(dt.date.fromisoformat(d).strftime("%d/%m/%Y") for d in dias_sem_dado)
                        + ". Isso não comprova ausência de vendas; apenas ausência de linhas no arquivo importado."
                    )
                st.info(
                    "O histórico agora aparecerá no Indicador Semanal. As assinaturas só serão liberadas "
                    "se o fechamento, o Check SAP, a Recalendarização e o SAP x ADQ estiverem confirmados."
                )
                if resultado.get("aviso_historico_legado"):
                    st.warning(
                        "O snapshot central e os documentos foram importados, mas a cópia do XLSM no histórico legado não foi concluída: "
                        + resultado["aviso_historico_legado"]
                    )
                st.rerun()
            except Exception as exc:
                st.error(f"A importação não foi concluída: {exc}")
