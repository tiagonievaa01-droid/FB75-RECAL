"""Identificação segura de diferença incremental do Relatório Semanal.

Este módulo não executa conciliação nem altera status existentes. Recebe o XLSM
atual e as linhas já reconciliadas pelos motores oficiais do app, identifica
transações que já estão presentes na semana e devolve somente linhas realmente
novas para anexação ao XLSM.
"""
from __future__ import annotations

import datetime as _dt
import re
import unicodedata
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any

import pandas as pd

STATUS_TRATADOS = {
    "BAIXA AUTOMATICA",
    "CREDITO MANUAL",
    "CREDITO INTERNACIONAL",
}
STATUS_PENDENTE = "CREDITAR"


def _txt(value: Any) -> str:
    if value is None:
        return ""
    try:
        if pd.isna(value):
            return ""
    except Exception:
        pass
    return str(value).strip()


def _norm(value: Any) -> str:
    raw = unicodedata.normalize("NFKD", _txt(value)).encode("ASCII", "ignore").decode("ASCII")
    return re.sub(r"\s+", " ", raw).strip().upper()


def _column_map(df: pd.DataFrame) -> dict[str, str]:
    return {_norm(col): col for col in df.columns}


def _get(row: Any, columns: dict[str, str], *names: str) -> Any:
    for name in names:
        col = columns.get(_norm(name))
        if col is not None:
            value = row.get(col, "")
            if _txt(value) != "":
                return value
    return ""


def _date_iso(value: Any) -> str:
    if isinstance(value, (_dt.datetime, _dt.date, pd.Timestamp)):
        return value.date().isoformat() if isinstance(value, _dt.datetime) or isinstance(value, pd.Timestamp) else value.isoformat()
    raw = _txt(value)
    if not raw:
        return ""
    if re.fullmatch(r"\d{5}(?:\.\d+)?", raw):
        try:
            serial = float(raw)
            if 30000 <= serial <= 80000:
                return (_dt.datetime(1899, 12, 30) + _dt.timedelta(days=serial)).date().isoformat()
        except Exception:
            pass
    for fmt in (
        "%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d",
        "%d/%m/%Y %H:%M:%S", "%d/%m/%Y %H:%M", "%d/%m/%Y",
        "%d-%m-%Y %H:%M:%S", "%d-%m-%Y %H:%M", "%d-%m-%Y",
    ):
        try:
            return _dt.datetime.strptime(raw[:19], fmt).date().isoformat()
        except Exception:
            continue
    # Último recurso: timestamp reconhecível, sem inferir formatos ambíguos.
    try:
        parsed = pd.to_datetime(raw, dayfirst=True, errors="coerce")
        if pd.notna(parsed):
            return parsed.date().isoformat()
    except Exception:
        pass
    return ""


def _cents(value: Any) -> int:
    raw = _txt(value).replace("R$", "").replace(" ", "")
    if not raw:
        return 0
    if isinstance(value, (int, float)):
        try:
            return int((Decimal(str(value)) * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
        except Exception:
            return 0
    if "," in raw and "." in raw:
        raw = raw.replace(".", "").replace(",", ".") if raw.rfind(",") > raw.rfind(".") else raw.replace(",", "")
    elif "," in raw:
        raw = raw.replace(",", ".")
    try:
        return int((Decimal(raw) * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    except (InvalidOperation, ValueError):
        return 0


def _digits(value: Any) -> str:
    raw = _txt(value)
    if raw.endswith(".0"):
        raw = raw[:-2]
    return re.sub(r"\D", "", raw)


def _auth(value: Any) -> str:
    raw = _txt(value)
    if raw.endswith(".0"):
        raw = raw[:-2]
    return re.sub(r"\s+", "", raw).upper()


def _nsu(value: Any) -> str:
    return _digits(value)[:10]


def _installments(value: Any) -> int:
    raw = _txt(value)
    if not raw:
        return 0
    norm = _norm(raw)
    match = re.search(r"\b(\d{1,2})\s*(?:/|DE)\s*(\d{1,2})\b", norm)
    if match:
        return int(match.group(2))
    match = re.search(r"\b(\d{1,2})\s*(?:X|PARCELAS?)\b", norm)
    if match:
        return int(match.group(1))
    digits = _digits(raw)
    try:
        return int(digits) if digits else 0
    except ValueError:
        return 0


def _acquirer(value: Any) -> str:
    norm = _norm(value)
    if "STONE" in norm:
        return "STONE"
    if "GET" in norm:
        return "GETNET"
    if "PAGAR" in norm:
        return "PAGARME"
    return norm


def _brand(value: Any) -> str:
    norm = _norm(value)
    if "AMEX" in norm or "AMERICAN" in norm:
        return "AMEX"
    if "MASTER" in norm:
        return "MASTER"
    if "VISA" in norm:
        return "VISA"
    if "ELO" in norm:
        return "ELO"
    return norm


def _card(value: Any) -> str:
    return _digits(value)


def _payment_method(value: Any) -> str:
    norm = _norm(value)
    if not norm:
        return ""
    if "DEBIT" in norm or "DEBITO" in norm:
        return "DEBITO"
    if "CREDIT" in norm or "CREDITO" in norm:
        return "CREDITO"
    # Valores abreviados/ambíguos não são usados como bloqueio de identidade.
    return ""


def _card_compatible(left: str, right: str) -> bool:
    if not left or not right:
        return True
    # Os arquivos de adquirente e o XLSM podem mascarar/normalizar o BIN de formas
    # diferentes. O sufixo de 4 dígitos é usado como validação de compatibilidade;
    # a identidade principal continua exigindo adquirente+data+centavos+parcelas+
    # bandeira e autorização ou NSU.
    return left[-4:] == right[-4:]


def _record(row: Any, cols: dict[str, str], *, base: bool) -> dict[str, Any]:
    status = _norm(_get(row, cols, "STATUS"))
    auth = _auth(_get(row, cols, "PEDIDOS", "AUTORIZAÇÃO", "COD AUTORIZACAO", "CÓDIGO DE AUTORIZAÇÃO"))
    refs = {
        _nsu(_get(row, cols, "REF. HOST", "REF HOST")),
        _nsu(_get(row, cols, "REF. HOST2", "REF HOST2")),
    }
    refs.discard("")
    return {
        "acquirer": _acquirer(_get(row, cols, "ADQUIRENTE")),
        "date": _date_iso(_get(row, cols, "TRANSACAO", "DATA VENDA", "DATA DA VENDA")),
        "cents": _cents(_get(row, cols, "VALOR", "VALOR BRUTO")),
        "installments": _installments(_get(row, cols, "PARCELAS", "N DE PARCELAS", "Nº DE PARCELAS")),
        "brand": _brand(_get(row, cols, "BANDEIRA")),
        "auth": auth,
        "refs": refs,
        "card": _card(_get(row, cols, "CARTAO", "CARTÃO", "N DO CARTAO", "NÚMERO DO CARTÃO")),
        "method": _payment_method(_get(row, cols, "METODO PGTO", "MÉTODO PGTO", "METODO PAGAMENTO", "TIPO DE PAGAMENTO")),
        "status": status,
        "base": base,
    }


def _same_transaction(candidate: dict[str, Any], existing: dict[str, Any]) -> bool:
    core_fields = ("acquirer", "date", "cents", "installments", "brand")
    if any(not candidate.get(k) or not existing.get(k) for k in core_fields):
        return False
    if any(candidate[k] != existing[k] for k in core_fields):
        return False
    if not _card_compatible(candidate.get("card", ""), existing.get("card", "")):
        return False
    if candidate.get("method") and existing.get("method") and candidate["method"] != existing["method"]:
        return False
    auth_match = bool(candidate.get("auth") and existing.get("auth") and candidate["auth"] == existing["auth"])
    nsu_match = bool(candidate.get("refs") & existing.get("refs", set()))
    # A autorização é a chave primária; NSU é fallback. Nunca combinar apenas por data/valor.
    return auth_match or nsu_match


def resumir_base_semana(
    df_base: pd.DataFrame,
    periodo_inicio: _dt.date,
    periodo_fim: _dt.date,
    semana_ref: int,
) -> dict[str, Any]:
    """Resumo da base já carregada, sem alterar o XLSM."""
    if df_base is None or df_base.empty:
        return {
            "qtd_periodo": 0, "qtd_tratadas": 0, "qtd_pendentes": 0,
            "qtd_outros_status": 0, "status": {}, "por_dia": [],
            "dias_com_venda": [], "dias_faltantes": [], "conflitos_semana": 0,
        }
    cols = _column_map(df_base)
    status_counts: dict[str, int] = {}
    days: dict[str, int] = {}
    qtd_periodo = qtd_tratadas = qtd_pendentes = qtd_outros = conflitos = 0
    label_semana = f"SEMANA {int(semana_ref)}"
    for _, row in df_base.iterrows():
        item = _record(row, cols, base=True)
        day = item["date"]
        if not day:
            continue
        try:
            day_date = _dt.date.fromisoformat(day)
        except ValueError:
            continue
        if not (periodo_inicio <= day_date <= periodo_fim):
            continue
        qtd_periodo += 1
        day_br = day_date.strftime("%d/%m/%Y")
        days[day_br] = days.get(day_br, 0) + 1
        status = item["status"]
        status_counts[status or "SEM STATUS"] = status_counts.get(status or "SEM STATUS", 0) + 1
        week_value = _norm(_get(row, cols, "SEMANAS", "SEMANA"))
        if week_value and week_value != label_semana:
            conflitos += 1
        if status in STATUS_TRATADOS:
            qtd_tratadas += 1
        elif status == STATUS_PENDENTE:
            qtd_pendentes += 1
        else:
            qtd_outros += 1
    days_expected = [
        (periodo_inicio + _dt.timedelta(days=i)).strftime("%d/%m/%Y")
        for i in range((periodo_fim - periodo_inicio).days + 1)
    ]
    return {
        "qtd_periodo": qtd_periodo,
        "qtd_tratadas": qtd_tratadas,
        "qtd_pendentes": qtd_pendentes,
        "qtd_outros_status": qtd_outros,
        "status": status_counts,
        "por_dia": [{"Data": d, "Registros na base": days.get(d, 0)} for d in days_expected if days.get(d, 0)],
        "dias_com_venda": [d for d in days_expected if days.get(d, 0)],
        "dias_faltantes": [d for d in days_expected if not days.get(d, 0)],
        "conflitos_semana": conflitos,
    }


def separar_diferenca_incremental(
    df_candidatas: pd.DataFrame,
    df_base: pd.DataFrame,
    periodo_inicio: _dt.date,
    periodo_fim: _dt.date,
    semana_ref: int,
) -> dict[str, Any]:
    """Devolve somente vendas que ainda não constam no XLSM do período.

    Linhas já baixadas/crédito manual/internacional são contadas como tratadas.
    Linhas já existentes em Creditar ou outros status também não são repetidas;
    são contabilizadas separadamente. Ambiguidades não são adicionadas.
    """
    if df_candidatas is None:
        df_candidatas = pd.DataFrame()
    if df_base is None:
        df_base = pd.DataFrame()

    cols_base = _column_map(df_base) if not df_base.empty else {}
    cols_cand = _column_map(df_candidatas) if not df_candidatas.empty else {}

    existing_records: list[tuple[int, dict[str, Any]]] = []
    if not df_base.empty:
        for idx, row in df_base.iterrows():
            item = _record(row, cols_base, base=True)
            if not item["date"]:
                continue
            try:
                day = _dt.date.fromisoformat(item["date"])
            except ValueError:
                continue
            if periodo_inicio <= day <= periodo_fim:
                existing_records.append((idx, item))

    delta_indices = []
    review_rows = []
    matched_treated = matched_pending = matched_other = ambiguous = sem_chave = 0
    internal_dups = 0
    matched_base_indices: set[int] = set()
    seen_candidate_keys: set[tuple] = set()

    if not df_candidatas.empty:
        for idx, row in df_candidatas.iterrows():
            candidate = _record(row, cols_cand, base=False)
            day = candidate["date"]
            if day:
                try:
                    day_obj = _dt.date.fromisoformat(day)
                except ValueError:
                    day_obj = None
                if day_obj and not (periodo_inicio <= day_obj <= periodo_fim):
                    continue
            # Sem data, adquirente, valor ou identidade transacional, não se adiciona às cegas.
            if not all((candidate["acquirer"], candidate["date"], candidate["cents"] > 0,
                        candidate["installments"] > 0, candidate["brand"],
                        candidate["auth"] or candidate["refs"])):
                sem_chave += 1
                review_rows.append({
                    "Linha candidata": int(idx) if str(idx).isdigit() else str(idx),
                    "Adquirente": candidate["acquirer"],
                    "Data": candidate["date"],
                    "Autorização": candidate["auth"],
                    "NSU": ", ".join(sorted(candidate["refs"])),
                    "Valor (centavos)": candidate["cents"],
                    "Motivo": "Campos insuficientes para deduplicação segura; não foi adicionada.",
                })
                continue

            candidate_key = (
                candidate["acquirer"], candidate["date"], candidate["cents"],
                candidate["installments"], candidate["brand"], candidate["auth"],
                tuple(sorted(candidate["refs"])), candidate["card"][-4:], candidate["method"],
            )
            if candidate_key in seen_candidate_keys:
                internal_dups += 1
                review_rows.append({
                    "Linha candidata": int(idx) if str(idx).isdigit() else str(idx),
                    "Adquirente": candidate["acquirer"],
                    "Data": candidate["date"],
                    "Autorização": candidate["auth"],
                    "NSU": ", ".join(sorted(candidate["refs"])),
                    "Valor (centavos)": candidate["cents"],
                    "Motivo": "Transação repetida entre as candidatas oficiais. A ocorrência adicional não foi anexada.",
                })
                continue
            seen_candidate_keys.add(candidate_key)

            matches = [(base_idx, base_item) for base_idx, base_item in existing_records
                       if _same_transaction(candidate, base_item)]
            if len(matches) == 1:
                base_idx, base_item = matches[0]
                if base_idx in matched_base_indices:
                    internal_dups += 1
                    review_rows.append({
                        "Linha candidata": int(idx) if str(idx).isdigit() else str(idx),
                        "Adquirente": candidate["acquirer"],
                        "Data": candidate["date"],
                        "Autorização": candidate["auth"],
                        "NSU": ", ".join(sorted(candidate["refs"])),
                        "Valor (centavos)": candidate["cents"],
                        "Motivo": "Mais de uma candidata apontou para a mesma linha existente. A ocorrência adicional não foi anexada.",
                    })
                    continue
                matched_base_indices.add(base_idx)
                if base_item["status"] in STATUS_TRATADOS:
                    matched_treated += 1
                elif base_item["status"] == STATUS_PENDENTE:
                    matched_pending += 1
                else:
                    matched_other += 1
                    review_rows.append({
                        "Linha candidata": int(idx) if str(idx).isdigit() else str(idx),
                        "Adquirente": candidate["acquirer"],
                        "Data": candidate["date"],
                        "Autorização": candidate["auth"],
                        "NSU": ", ".join(sorted(candidate["refs"])),
                        "Valor (centavos)": candidate["cents"],
                        "Motivo": f"Transação já existe na planilha, mas com STATUS='{base_item['status'] or 'vazio'}'. Preservada para revisão.",
                    })
            elif len(matches) > 1:
                ambiguous += 1
                review_rows.append({
                    "Linha candidata": int(idx) if str(idx).isdigit() else str(idx),
                    "Adquirente": candidate["acquirer"],
                    "Data": candidate["date"],
                    "Autorização": candidate["auth"],
                    "NSU": ", ".join(sorted(candidate["refs"])),
                    "Valor (centavos)": candidate["cents"],
                    "Motivo": f"Correspondência ambígua: {len(matches)} linhas existentes. Não foi adicionada.",
                })
            else:
                delta_indices.append(idx)

    df_delta = df_candidatas.loc[delta_indices].copy() if not df_candidatas.empty else pd.DataFrame()
    # Guardas finais contra duplicação interna das novas linhas: identidade forte completa.
    seen = set()
    unique_indices = []
    for idx, row in df_delta.iterrows():
        item = _record(row, cols_cand, base=False)
        key = (item["acquirer"], item["date"], item["cents"], item["installments"], item["brand"],
               item["auth"], tuple(sorted(item["refs"])), item["card"][-4:])
        if key in seen:
            internal_dups += 1
            continue
        seen.add(key)
        unique_indices.append(idx)
    df_delta = df_candidatas.loc[unique_indices].copy() if unique_indices else pd.DataFrame(columns=df_candidatas.columns)

    summary = {
        "qtd_candidatas": int(len(df_candidatas)),
        "qtd_ja_tratadas": int(matched_treated),
        "qtd_ja_pendentes": int(matched_pending),
        "qtd_ja_existentes_outros": int(matched_other),
        "qtd_novas": int(len(df_delta)),
        "qtd_ambiguas": int(ambiguous),
        "qtd_sem_chave": int(sem_chave),
        "qtd_duplicadas_entre_candidatas": int(internal_dups),
        "qtd_total_representado": int(matched_treated + matched_pending + matched_other + len(df_delta)),
        "qtd_linhas_base_periodo": int(len(existing_records)),
        "conflitos_status": int(matched_other),
        "requer_revisao": bool(ambiguous or sem_chave or matched_other or internal_dups),
        "dias_novas": [],
    }
    if not df_delta.empty:
        delta_cols = _column_map(df_delta)
        counts: dict[str, int] = {}
        for _, row in df_delta.iterrows():
            date_val = _date_iso(_get(row, delta_cols, "TRANSACAO", "DATA VENDA", "DATA DA VENDA"))
            if date_val:
                day_br = _dt.date.fromisoformat(date_val).strftime("%d/%m/%Y")
                counts[day_br] = counts.get(day_br, 0) + 1
        summary["dias_novas"] = [{"Data": d, "Novas vendas": n} for d, n in sorted(counts.items(), key=lambda x: _dt.datetime.strptime(x[0], "%d/%m/%Y"))]
    return {"df_delta": df_delta, "resumo": summary, "df_revisao": pd.DataFrame(review_rows)}
