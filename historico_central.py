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
    base_url, key = _supabase_config_local()
    params = {
        "select": "*",
        "periodo_inicio": f"eq.{data_inicio.isoformat()}",
        "periodo_fim": f"eq.{data_fim.isoformat()}",
        "order": "data_venda.asc,adquirente.asc",
        "limit": str(max(1, min(int(limite), 50000))),
    }
    response = requests.get(f"{base_url}/rest/v1/{TABELA_TRANSACOES}", headers=_headers_json_local(key), params=params, timeout=40)
    if not response.ok:
        raise RuntimeError(f"Não foi possível consultar as transações históricas (HTTP {response.status_code}).")
    resultado = response.json()
    return resultado if isinstance(resultado, list) else []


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

