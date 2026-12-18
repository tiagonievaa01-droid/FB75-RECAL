"""Continuidade e recuperação persistente das execuções do S.I.N. Portal CAR.

Armazena arquivos enviados e checkpoints no Supabase Storage/PostgREST.
O processamento Python não é executado em background: após uma interrupção,
o usuário retoma a etapa atual com os mesmos arquivos recuperados.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import io
import mimetypes
import os
import re
import uuid
from typing import Any
from urllib.parse import quote

import requests
import streamlit as st

from historico_relatorio_semanal import _config_supabase
from auth_supabase import _supabase_headers

BUCKET_RECUPERACAO = "portal-car-recuperacao"
TABELA_EXECUCOES = "portal_car_execucoes"
CHAVE_EXECUCAO = "sin_recuperacao_execucao_id"
CHAVE_META = "sin_recuperacao_execucao_meta"
CHAVE_CACHE = "sin_recuperacao_cache_bytes"
CHAVE_ESTADO_INTERATIVO = "estado_interativo"
CHAVES_ESTADO_INTERATIVO = (
    "montar_dados_overrides", "montar_dados_decisoes",
    "validacao_equals_overrides", "validacao_equals_decisoes",
    "validacao_baixa_automatica_overrides", "validacao_baixa_automatica_decisoes",
    "validacao_baixa_auto_upload_signature",
    "fb75_overrides", "fb75_decisoes",
    "validacao_sap_overrides", "validacao_sap_decisoes",
    "validacao_sap_adq_overrides", "validacao_sap_adq_decisoes",
    "montagem_dados_correcoes_ids",
)
TIMEOUT_UPLOAD = (20, 240)


class ArquivoRecuperado(io.BytesIO):
    """Objeto compatível com o uso comum de UploadedFile pelo portal."""
    def __init__(self, nome: str, conteudo: bytes, mime: str = ""):
        super().__init__(conteudo)
        self.name = nome
        self.type = mime or mimetypes.guess_type(nome)[0] or "application/octet-stream"
        self.size = len(conteudo)

    def getvalue(self) -> bytes:
        return super().getvalue()


def _usuario_atual() -> str:
    return str(st.session_state.get("usuario_logado", "")).strip().lower()


def _url_storage(base_url: str, storage_path: str) -> str:
    return f"{base_url}/storage/v1/object/{BUCKET_RECUPERACAO}/{quote(storage_path, safe='/')}"


def _url_rest(base_url: str) -> str:
    return f"{base_url}/rest/v1/{TABELA_EXECUCOES}"


def _headers_json(key: str) -> dict[str, str]:
    headers = _supabase_headers(key)
    headers["Content-Type"] = "application/json"
    headers["Prefer"] = "return=representation"
    return headers


def _get_execucao(execucao_id: str) -> dict[str, Any] | None:
    base_url, key = _config_supabase()
    response = requests.get(
        _url_rest(base_url),
        headers=_headers_json(key),
        params={"select": "*", "execucao_id": f"eq.{execucao_id}", "limit": "1"},
        timeout=25,
    )
    if not response.ok:
        raise RuntimeError(f"Não foi possível consultar a execução (HTTP {response.status_code}).")
    rows = response.json()
    return rows[0] if isinstance(rows, list) and rows else None


def _patch_execucao(**campos: Any) -> None:
    execucao_id = str(st.session_state.get(CHAVE_EXECUCAO, ""))
    usuario = _usuario_atual()
    if not execucao_id or not usuario:
        return
    base_url, key = _config_supabase()
    payload = dict(campos)
    payload["atualizado_em"] = dt.datetime.now(dt.timezone.utc).isoformat()
    response = requests.patch(
        _url_rest(base_url),
        headers=_headers_json(key),
        params={"execucao_id": f"eq.{execucao_id}", "usuario": f"eq.{usuario}"},
        json=payload,
        timeout=35,
    )
    if not response.ok:
        raise RuntimeError(f"Não foi possível salvar o ponto de recuperação (HTTP {response.status_code}).")
    meta = st.session_state.get(CHAVE_META, {})
    if isinstance(meta, dict):
        meta.update(payload)
        st.session_state[CHAVE_META] = meta


def _criar_execucao(usuario: str) -> dict[str, Any]:
    base_url, key = _config_supabase()
    agora = dt.datetime.now(dt.timezone.utc).isoformat()
    payload = {
        "execucao_id": str(uuid.uuid4()),
        "usuario": usuario,
        "status": "em_andamento",
        "etapa_atual": "montar_dados",
        "estado": {"fluxo_sequencial": {}, "etapas": {}},
        "arquivos": {},
        "artefatos": {},
        "criado_em": agora,
        "atualizado_em": agora,
    }
    response = requests.post(
        _url_rest(base_url), headers=_headers_json(key), json=payload, timeout=30
    )
    if not response.ok:
        raise RuntimeError(f"Não foi possível iniciar uma execução recuperável (HTTP {response.status_code}).")
    rows = response.json()
    return rows[0] if isinstance(rows, list) and rows else payload


def inicializar_recuperacao() -> bool:
    """Carrega a última execução incompleta do usuário ou cria uma nova.

    Se o Supabase ainda não estiver preparado, o portal continua operando
    normalmente, mas sem recuperação entre sessões.
    """
    usuario = _usuario_atual()
    if not usuario:
        return False
    if st.session_state.get("sin_recuperacao_usuario") == usuario and st.session_state.get(CHAVE_EXECUCAO):
        return bool(st.session_state.get("sin_recuperacao_disponivel", False))

    st.session_state["sin_recuperacao_usuario"] = usuario
    st.session_state["sin_recuperacao_disponivel"] = False
    try:
        base_url, key = _config_supabase()
        response = requests.get(
            _url_rest(base_url),
            headers=_headers_json(key),
            params={
                "select": "*",
                "usuario": f"eq.{usuario}",
                "status": "eq.em_andamento",
                "order": "atualizado_em.desc",
                "limit": "1",
            },
            timeout=25,
        )
        if not response.ok:
            raise RuntimeError(f"Não foi possível localizar uma execução anterior (HTTP {response.status_code}).")
        rows = response.json()
        retomada = bool(rows)
        meta = rows[0] if rows else _criar_execucao(usuario)
        st.session_state[CHAVE_EXECUCAO] = str(meta.get("execucao_id", ""))
        st.session_state[CHAVE_META] = meta
        st.session_state[CHAVE_CACHE] = {}
        st.session_state["sin_recuperacao_foi_retomada"] = retomada
        estado = meta.get("estado") if isinstance(meta.get("estado"), dict) else {}
        fluxo = estado.get("fluxo_sequencial") if isinstance(estado.get("fluxo_sequencial"), dict) else {}
        if fluxo:
            st.session_state["sin_portal_car_fluxo_sequencial"] = fluxo
        _restaurar_estado_interativo(estado)
        st.session_state["sin_recuperacao_disponivel"] = True
        return True
    except Exception as exc:
        st.session_state["sin_recuperacao_erro"] = str(exc)
        st.session_state["sin_recuperacao_aviso_exibido"] = False
        st.session_state["sin_recuperacao_foi_retomada"] = False
        return False


def _nome_seguro(valor: str) -> str:
    nome = os.path.basename(str(valor or "arquivo.bin"))
    nome = re.sub(r"[^A-Za-z0-9._-]+", "_", nome).strip("._")
    return nome[:120] or "arquivo.bin"


def _upload_storage(storage_path: str, conteudo: bytes, mime: str) -> None:
    base_url, key = _config_supabase()
    headers = _supabase_headers(key)
    headers["Content-Type"] = mime or "application/octet-stream"
    headers["x-upsert"] = "true"
    headers.pop("Prefer", None)
    response = requests.post(
        _url_storage(base_url, storage_path),
        headers=headers,
        data=conteudo,
        timeout=TIMEOUT_UPLOAD,
    )
    if not response.ok:
        raise RuntimeError(
            f"Não foi possível guardar um arquivo de recuperação no Supabase Storage (HTTP {response.status_code})."
        )


def _download_storage(storage_path: str) -> bytes:
    base_url, key = _config_supabase()
    response = requests.get(
        _url_storage(base_url, storage_path),
        headers=_supabase_headers(key),
        timeout=TIMEOUT_UPLOAD,
    )
    if not response.ok:
        raise RuntimeError(f"Não foi possível recuperar um arquivo salvo (HTTP {response.status_code}).")
    return response.content


def _salvar_metadados_arquivo(grupo: str, chave: str, registros: list[dict[str, Any]]) -> None:
    meta = st.session_state.get(CHAVE_META, {})
    dados = meta.get(grupo, {}) if isinstance(meta, dict) else {}
    dados = dict(dados) if isinstance(dados, dict) else {}
    dados[chave] = registros
    _patch_execucao(**{grupo: dados, "status": "em_andamento"})


def _registrar_upload_impl(etapa: str, chave: str, arquivo: Any, aceitar_multiplos: bool = False):
    """Persiste um upload novo; se vazio, devolve a cópia recuperada do Storage."""
    if not st.session_state.get("sin_recuperacao_disponivel"):
        return arquivo

    lista = list(arquivo or []) if aceitar_multiplos else ([arquivo] if arquivo is not None else [])
    if lista:
        registros: list[dict[str, Any]] = []
        cache = st.session_state.get(CHAVE_CACHE, {})
        existentes = (st.session_state.get(CHAVE_META, {}).get("arquivos", {}) or {}).get(chave, [])
        if not isinstance(existentes, list):
            existentes = [existentes] if existentes else []
        for item in lista:
            nome = _nome_seguro(getattr(item, "name", "arquivo.bin"))
            mime = getattr(item, "type", "") or mimetypes.guess_type(nome)[0] or "application/octet-stream"
            tamanho = int(getattr(item, "size", 0) or 0)
            file_id = str(getattr(item, "file_id", "") or "")
            igual_id = next((
                r for r in existentes
                if file_id and r.get("file_id") == file_id
                and r.get("nome") == nome and int(r.get("size", -1)) == tamanho
            ), None)
            if igual_id:
                registro = igual_id
                conteudo = item.getvalue() if hasattr(item, "getvalue") else bytes(item)
                cache[registro["storage_path"]] = conteudo
            else:
                conteudo = item.getvalue() if hasattr(item, "getvalue") else bytes(item)
                digest = hashlib.sha256(conteudo).hexdigest()
                igual = next((r for r in existentes if r.get("sha256") == digest), None)
                if igual:
                    registro = dict(igual)
                    registro["file_id"] = file_id
                else:
                    exec_id = st.session_state[CHAVE_EXECUCAO]
                    path = f"{exec_id}/{etapa}/{_nome_seguro(chave)}/{digest}_{nome}"
                    _upload_storage(path, conteudo, mime)
                    registro = {
                        "nome": nome, "mime": mime, "size": len(conteudo),
                        "sha256": digest, "storage_path": path, "file_id": file_id,
                    }
                cache[registro["storage_path"]] = conteudo
            registros.append(registro)
        st.session_state[CHAVE_CACHE] = cache
        # Só escreve no banco quando a lista efetivamente mudou; assim, reruns
        # comuns do Streamlit não geram tráfego repetitivo ao Supabase.
        mudou = [
            (r.get("sha256"), r.get("nome"), r.get("storage_path")) for r in registros
        ] != [
            (r.get("sha256"), r.get("nome"), r.get("storage_path")) for r in existentes
        ]
        if mudou:
            _salvar_metadados_arquivo("arquivos", chave, registros)
            _patch_execucao(etapa_atual=etapa, status="em_andamento")
            confirmados = st.session_state.setdefault("sin_recuperacao_uploads_confirmados", set())
            resumo_confirmacao = tuple((r.get("sha256"), r.get("nome")) for r in registros)
            marcador = (chave, resumo_confirmacao)
            if marcador not in confirmados:
                nomes = ", ".join(r.get("nome", "arquivo") for r in registros)
                st.caption(f"☁️ Backup confirmado no Supabase: {nomes}")
                confirmados.add(marcador)
        return arquivo

    metadados = st.session_state.get(CHAVE_META, {}).get("arquivos", {}) or {}
    registros = metadados.get(chave, []) if isinstance(metadados, dict) else []
    if not isinstance(registros, list):
        registros = [registros] if registros else []
    if not registros:
        return [] if aceitar_multiplos else None

    cache = st.session_state.get(CHAVE_CACHE, {})
    saida = []
    for registro in registros:
        path = registro.get("storage_path", "")
        if not path:
            continue
        conteudo = cache.get(path)
        if conteudo is None:
            conteudo = _download_storage(path)
            cache[path] = conteudo
        saida.append(ArquivoRecuperado(registro.get("nome", "arquivo.bin"), conteudo, registro.get("mime", "")))
    st.session_state[CHAVE_CACHE] = cache
    if saida:
        st.session_state.setdefault("sin_recuperacao_arquivos_restaurados", set()).add(chave)
    return saida if aceitar_multiplos else (saida[0] if saida else None)


def registrar_upload(etapa: str, chave: str, arquivo: Any, aceitar_multiplos: bool = False):
    """Wrapper resiliente: falha no backup nunca interrompe o upload/processamento normal."""
    try:
        resultado = _registrar_upload_impl(etapa, chave, arquivo, aceitar_multiplos)
        vazio_no_widget = arquivo is None or (isinstance(arquivo, list) and len(arquivo) == 0)
        if vazio_no_widget and resultado:
            exibidos = st.session_state.setdefault("sin_recuperacao_legendas_exibidas", set())
            if chave not in exibidos:
                itens = resultado if isinstance(resultado, list) else [resultado]
                nomes = ", ".join(getattr(item, "name", "arquivo recuperado") for item in itens)
                total_mb = sum(getattr(item, "size", 0) for item in itens) / (1024 * 1024)
                st.caption(f"↩️ Recuperado do backup: {nomes} ({total_mb:.1f} MB)")
                exibidos.add(chave)
        return resultado
    except Exception as exc:
        st.session_state["sin_recuperacao_erro"] = str(exc)
        st.session_state["sin_recuperacao_aviso_exibido"] = False
        if arquivo is not None and (not isinstance(arquivo, list) or arquivo):
            st.warning(
                "O arquivo foi recebido nesta sessão, mas o backup permanente não foi confirmado. "
                "Para mantê-lo após sair do portal, execute `supabase/recuperacao_execucoes.sql` no Supabase "
                "e confira a chave privada nos Secrets."
            )
            return arquivo
        return [] if aceitar_multiplos else None


def iniciar_etapa(etapa: str, detalhe: str = "") -> None:
    """Marca etapa atual antes do processamento; permanece aberta se houver queda."""
    if not st.session_state.get("sin_recuperacao_disponivel"):
        return
    try:
        estado = st.session_state.get(CHAVE_META, {}).get("estado", {}) or {}
        etapas = estado.get("etapas", {}) if isinstance(estado, dict) else {}
        etapas = dict(etapas) if isinstance(etapas, dict) else {}
        etapas[etapa] = {
            "status": "em_andamento",
            "detalhe": str(detalhe or "Processamento iniciado."),
            "iniciado_em": dt.datetime.now(dt.timezone.utc).isoformat(),
        }
        estado = dict(estado) if isinstance(estado, dict) else {}
        estado["etapas"] = etapas
        _patch_execucao(estado=estado, etapa_atual=etapa, status="em_andamento")
        # Também faz checkpoint das correções/justificativas já confirmadas
        # antes de entrar no processamento da etapa.
        salvar_estado_interativo()
    except Exception as exc:
        st.session_state["sin_recuperacao_erro"] = str(exc)
        st.session_state["sin_recuperacao_aviso_exibido"] = False


def contexto_execucao() -> dict[str, Any]:
    estado = estado_recuperacao().get("estado", {})
    return estado.get("contexto", {}) if isinstance(estado, dict) and isinstance(estado.get("contexto"), dict) else {}


def salvar_contexto_execucao(contexto: dict[str, Any]) -> None:
    """Mescla preferências/contextos da execução sem apagar valores anteriores."""
    if not st.session_state.get("sin_recuperacao_disponivel"):
        return
    try:
        meta = st.session_state.get(CHAVE_META, {})
        estado = meta.get("estado", {}) if isinstance(meta, dict) else {}
        estado = dict(estado) if isinstance(estado, dict) else {}
        contexto_atual = estado.get("contexto", {})
        contexto_atual = dict(contexto_atual) if isinstance(contexto_atual, dict) else {}
        contexto_atual.update(dict(contexto or {}))
        estado["contexto"] = contexto_atual
        _patch_execucao(estado=estado, status="em_andamento")
    except Exception as exc:
        st.session_state["sin_recuperacao_erro"] = str(exc)


def _json_seguro(valor: Any) -> Any:
    """Normaliza somente estruturas simples; nunca serializa objetos/arq. arbitrários."""
    if valor is None or isinstance(valor, (str, int, float, bool)):
        return valor
    if isinstance(valor, dict):
        return {str(k): _json_seguro(v) for k, v in valor.items() if isinstance(k, (str, int, float))}
    if isinstance(valor, (list, tuple, set)):
        return [_json_seguro(v) for v in valor]
    raise TypeError(f"Tipo não persistível: {type(valor).__name__}")


def salvar_estado_interativo(chaves: list[str] | tuple[str, ...] | None = None) -> None:
    """Persiste justificativas/correções simples após cada confirmação do operador."""
    if not st.session_state.get("sin_recuperacao_disponivel"):
        return
    try:
        meta = st.session_state.get(CHAVE_META, {})
        estado = meta.get("estado", {}) if isinstance(meta, dict) else {}
        estado = dict(estado) if isinstance(estado, dict) else {}
        salvo = estado.get(CHAVE_ESTADO_INTERATIVO, {})
        salvo = dict(salvo) if isinstance(salvo, dict) else {}
        nomes = tuple(chaves or CHAVES_ESTADO_INTERATIVO)
        for nome in nomes:
            if nome not in st.session_state:
                salvo.pop(nome, None)
                continue
            try:
                valor = _json_seguro(st.session_state[nome])
                # Evita enviar um payload exagerado para o JSONB do Supabase.
                import json
                if len(json.dumps(valor, ensure_ascii=False)) <= 500_000:
                    salvo[nome] = valor
            except (TypeError, ValueError):
                continue
        estado[CHAVE_ESTADO_INTERATIVO] = salvo
        _patch_execucao(estado=estado, status="em_andamento")
    except Exception as exc:
        st.session_state["sin_recuperacao_erro"] = str(exc)
        st.session_state["sin_recuperacao_aviso_exibido"] = False


def _restaurar_estado_interativo(estado: dict[str, Any]) -> None:
    salvo = estado.get(CHAVE_ESTADO_INTERATIVO, {}) if isinstance(estado, dict) else {}
    if not isinstance(salvo, dict):
        return
    for nome in CHAVES_ESTADO_INTERATIVO:
        valor = salvo.get(nome)
        if nome not in st.session_state and isinstance(valor, (dict, list, str, int, float, bool)):
            st.session_state[nome] = valor


def iniciar_nova_execucao() -> bool:
    """Abandona a execução ativa (sem apagar seus arquivos) e cria outra."""
    usuario = _usuario_atual()
    if not usuario:
        return False
    try:
        meta_atual = st.session_state.get(CHAVE_META, {})
        if st.session_state.get(CHAVE_EXECUCAO) and meta_atual.get("status") != "concluida":
            _patch_execucao(status="abandonada")
        nova = _criar_execucao(usuario)
        st.session_state[CHAVE_EXECUCAO] = str(nova.get("execucao_id", ""))
        st.session_state[CHAVE_META] = nova
        st.session_state[CHAVE_CACHE] = {}
        st.session_state["sin_recuperacao_foi_retomada"] = False
        st.session_state["sin_recuperacao_disponivel"] = True
        st.session_state.pop("sin_portal_car_fluxo_sequencial", None)
        return True
    except Exception as exc:
        st.session_state["sin_recuperacao_erro"] = str(exc)
        st.session_state["sin_recuperacao_aviso_exibido"] = False
        return False


def salvar_fluxo_persistente(fluxo: dict[str, Any], etapa_atual: str = "") -> None:
    if not st.session_state.get("sin_recuperacao_disponivel"):
        return
    meta = st.session_state.get(CHAVE_META, {})
    estado = meta.get("estado", {}) if isinstance(meta, dict) else {}
    estado = dict(estado) if isinstance(estado, dict) else {}
    estado["fluxo_sequencial"] = fluxo
    etapas = estado.get("etapas", {})
    etapas = dict(etapas) if isinstance(etapas, dict) else {}
    nomes_etapas = (
        "montar_dados", "validacao_equals", "validacao_baixa_automatica",
        "fb75", "validacao_sap", "recalendarizacao", "validacao_sap_adq"
    )
    for nome in nomes_etapas:
        registro = fluxo.get(nome)
        if isinstance(registro, dict):
            etapas[nome] = {
                **etapas.get(nome, {}),
                "status": "concluida" if registro.get("concluida") else "pendente",
                "detalhe": str(registro.get("detalhe", "")),
                "token": str(registro.get("token", "")),
                "atualizado_em": dt.datetime.now(dt.timezone.utc).isoformat(),
            }
        elif nome in etapas:
            etapas[nome] = {
                **etapas.get(nome, {}),
                "status": "pendente",
                "detalhe": "Etapa reiniciada porque uma etapa anterior foi refeita.",
                "atualizado_em": dt.datetime.now(dt.timezone.utc).isoformat(),
            }
    concluido = all(bool(fluxo.get(nome, {}).get("concluida")) for nome in nomes_etapas)
    _patch_execucao(
        estado=estado,
        etapa_atual=etapa_atual or next((n for n, r in fluxo.items() if not r.get("concluida")), "concluida"),
        status="concluida" if concluido else "em_andamento",
    )


def _salvar_artefato_impl(etapa: str, chave: str, nome: str, conteudo: bytes, mime: str = "application/octet-stream") -> None:
    if not conteudo or not st.session_state.get("sin_recuperacao_disponivel"):
        return
    digest = hashlib.sha256(conteudo).hexdigest()
    exec_id = st.session_state[CHAVE_EXECUCAO]
    nome_seguro = _nome_seguro(nome)
    path = f"{exec_id}/artefatos/{etapa}/{chave}/{digest}_{nome_seguro}"
    atual = (st.session_state.get(CHAVE_META, {}).get("artefatos", {}) or {}).get(chave)
    if not (isinstance(atual, dict) and atual.get("sha256") == digest):
        _upload_storage(path, conteudo, mime)
    registros = dict(st.session_state.get(CHAVE_META, {}).get("artefatos", {}) or {})
    registros[chave] = {
        "etapa": etapa, "nome": nome_seguro, "mime": mime, "size": len(conteudo),
        "sha256": digest, "storage_path": path,
    }
    _patch_execucao(artefatos=registros)


def salvar_artefato(etapa: str, chave: str, nome: str, conteudo: bytes, mime: str = "application/octet-stream") -> None:
    """Salva artefato sem tornar o backup uma dependência do processamento."""
    try:
        _salvar_artefato_impl(etapa, chave, nome, conteudo, mime)
    except Exception as exc:
        st.session_state["sin_recuperacao_erro"] = str(exc)
        st.session_state["sin_recuperacao_aviso_exibido"] = False


def recuperar_artefato(chave: str) -> tuple[str, bytes] | None:
    if not st.session_state.get("sin_recuperacao_disponivel"):
        return None
    registro = (st.session_state.get(CHAVE_META, {}).get("artefatos", {}) or {}).get(chave)
    if not isinstance(registro, dict) or not registro.get("storage_path"):
        return None
    cache = st.session_state.get(CHAVE_CACHE, {})
    path = registro["storage_path"]
    conteudo = cache.get(path)
    if conteudo is None:
        conteudo = _download_storage(path)
        cache[path] = conteudo
        st.session_state[CHAVE_CACHE] = cache
    return registro.get("nome", "arquivo.bin"), conteudo


def recuperar_upload_artefato(chave: str):
    """Converte um artefato persistido em objeto semelhante a UploadedFile."""
    item = recuperar_artefato(chave)
    if not item:
        return None
    nome, conteudo = item
    return ArquivoRecuperado(nome, conteudo, mimetypes.guess_type(nome)[0] or "application/octet-stream")


def recuperar_pacote_check_baixas_periodo(periodo_inicio: str, periodo_fim: str) -> dict[str, Any]:
    """Recupera, de uma única execução histórica do usuário, os arquivos do Check das Baixas SAP.

    A busca usa os períodos gravados na Montagem Relatório Semanal e também o período
    salvo manualmente nesta página. Nunca combina arquivos de execuções distintas.
    """
    usuario = _usuario_atual()
    vazio = {
        "arquivos": {"FBL3N": [], "FBL5N": [], "GetNet": [], "Stone": [], "Pagar.me": []},
        "execucao_id": "", "status_execucao": "", "validacao_concluida": False,
        "validacao_token": "", "resultado_historico": None,
        "arquivos_periodo_confirmado": False, "erro": "",
    }
    if not usuario:
        vazio["erro"] = "Usuário autenticado não identificado."
        return vazio

    def _normalizar_lista(valor):
        if isinstance(valor, list):
            return valor
        return [valor] if valor else []

    def _arquivos_desta_origem_sao_do_periodo(contexto: dict) -> bool:
        """Confirma que os uploads correntes desta execução pertencem ao período escolhido.

        O índice check_baixas_periodos pode conter várias semanas, mas os uploads
        correntes podem ter sido substituídos. Para reprocessar sem snapshot, só
        confiamos no período de origem da Montagem/execução atual.
        """
        pares_origem = ((contexto.get("periodo_inicio"), contexto.get("periodo_fim")),)
        if any(str(a or "") == periodo_inicio and str(b or "") == periodo_fim for a, b in pares_origem):
            return True
        data_ref_origem = contexto.get("data_ref")
        if data_ref_origem:
            try:
                import datetime as _dt
                from historico_relatorio_semanal import periodo_semanal_mes
                inicio, fim, _ = periodo_semanal_mes(_dt.date.fromisoformat(str(data_ref_origem)[:10]))
                return inicio.isoformat() == periodo_inicio and fim.isoformat() == periodo_fim
            except Exception:
                return False
        return False

    def _periodo_confere(contexto: dict) -> bool:
        pares = (
            (contexto.get("periodo_inicio"), contexto.get("periodo_fim")),
            (contexto.get("check_baixas_periodo_inicio"), contexto.get("check_baixas_periodo_fim")),
        )
        contexto_periodo_exato = any(str(a or "") == periodo_inicio and str(b or "") == periodo_fim for a, b in pares)
        periodos_salvos = contexto.get("check_baixas_periodos")
        registro_periodo_exato = None
        if isinstance(periodos_salvos, dict):
            for registro_periodo in periodos_salvos.values():
                if not isinstance(registro_periodo, dict):
                    continue
                if (
                    str(registro_periodo.get("periodo_inicio", "")) == periodo_inicio
                    and str(registro_periodo.get("periodo_fim", "")) == periodo_fim
                ):
                    registro_periodo_exato = registro_periodo
                    break
        if contexto_periodo_exato or registro_periodo_exato:
            return True
        data_ref = contexto.get("data_ref")
        if data_ref:
            try:
                import datetime as _dt
                from historico_relatorio_semanal import periodo_semanal_mes
                inicio, fim, _ = periodo_semanal_mes(_dt.date.fromisoformat(str(data_ref)[:10]))
                return inicio.isoformat() == periodo_inicio and fim.isoformat() == periodo_fim
            except Exception:
                return False
        return False

    try:
        base_url, key = _config_supabase()
        response = requests.get(
            _url_rest(base_url),
            headers=_headers_json(key),
            params={
                "select": "execucao_id,usuario,status,estado,arquivos,artefatos,atualizado_em,criado_em",
                "usuario": f"eq.{usuario}",
                "order": "atualizado_em.desc",
                "limit": "500",
            },
            timeout=35,
        )
        if not response.ok:
            raise RuntimeError(f"Consulta ao histórico das execuções falhou (HTTP {response.status_code}).")
        payload = response.json()
        registros = payload if isinstance(payload, list) else []
    except Exception as exc:
        vazio["erro"] = str(exc)
        # Ainda tenta a execução atual em memória, sem inventar uma busca histórica.
        meta_atual = estado_recuperacao()
        registros = [meta_atual] if meta_atual else []

    specs = {
        "FBL3N": {
            "exact": ["fb75_fbl3n_export_upload", "vb_fbl3n_file", "vsxadq_fbl3n_file"],
            "prefix": ["check_baixas_manual_fbl3n_"],
        },
        "FBL5N": {
            "exact": ["vb_fbl5n_file", "vsxadq_fbl5n_file"],
            "prefix": ["baixa_auto_fbl5n_", "check_baixas_manual_fbl5n_"],
            "prefix_first": True,
        },
        "GetNet": {
            "exact": ["montagem_upload_getnet", "vb_getnet_file", "vsxadq_getnet_file"],
            "prefix": ["check_baixas_manual_getnet_"],
        },
        "Stone": {
            "exact": ["montagem_upload_stone", "vb_stone_file", "vsxadq_stone_file"],
            "prefix": ["check_baixas_manual_stone_"],
        },
        "Pagar.me": {
            "exact": ["montagem_upload_pagarme_filiais", "vb_pagarme_files", "vsxadq_pagarme_files"],
            "prefix": ["check_baixas_manual_pagarme_"],
        },
    }

    candidatos = []
    for registro in registros:
        if not isinstance(registro, dict) or str(registro.get("usuario", "")).strip().lower() not in ("", usuario):
            continue
        estado = registro.get("estado") if isinstance(registro.get("estado"), dict) else {}
        contexto = estado.get("contexto") if isinstance(estado.get("contexto"), dict) else {}
        if not _periodo_confere(contexto):
            continue
        arquivos_meta = registro.get("arquivos") if isinstance(registro.get("arquivos"), dict) else {}
        grupos_meta = {}
        score = 0
        for grupo, spec in specs.items():
            chave_escolhida = ""
            def _chave_por_prefixo():
                for prefixo in spec["prefix"]:
                    chaves = [k for k in arquivos_meta if str(k).startswith(prefixo) and arquivos_meta.get(k)]
                    if chaves:
                        def _ordem_chave(k):
                            m = re.search(r"_(\d+)$", str(k))
                            return (int(m.group(1)) if m else -1, str(k))
                        return sorted(chaves, key=_ordem_chave)[-1]
                return ""
            if spec.get("prefix_first"):
                chave_escolhida = _chave_por_prefixo()
            if not chave_escolhida:
                chave_escolhida = next((k for k in spec["exact"] if arquivos_meta.get(k)), "")
            if not chave_escolhida:
                chave_escolhida = _chave_por_prefixo()
            if chave_escolhida:
                itens = _normalizar_lista(arquivos_meta.get(chave_escolhida))
                itens = [r for r in itens if isinstance(r, dict) and r.get("storage_path")]
                if itens:
                    grupos_meta[grupo] = itens
                    score += 2 if grupo in ("FBL3N", "FBL5N") else 1

        fluxo = estado.get("fluxo_sequencial") if isinstance(estado.get("fluxo_sequencial"), dict) else {}
        etapa = fluxo.get("validacao_sap") if isinstance(fluxo.get("validacao_sap"), dict) else {}
        etapas = estado.get("etapas") if isinstance(estado.get("etapas"), dict) else {}
        etapa_alt = etapas.get("validacao_sap") if isinstance(etapas.get("validacao_sap"), dict) else {}
        token_etapa = str(etapa.get("token") or etapa_alt.get("token") or "")
        periodos_salvos = contexto.get("check_baixas_periodos", {})
        registro_periodo_exato = None
        if isinstance(periodos_salvos, dict):
            registro_periodo_exato = next((
                item for item in periodos_salvos.values()
                if isinstance(item, dict)
                and str(item.get("periodo_inicio", "")) == periodo_inicio
                and str(item.get("periodo_fim", "")) == periodo_fim
            ), None)
        token_periodo = str((registro_periodo_exato or {}).get("workflow_token", ""))
        pares_contexto = (
            (contexto.get("periodo_inicio"), contexto.get("periodo_fim")),
            (contexto.get("check_baixas_periodo_inicio"), contexto.get("check_baixas_periodo_fim")),
        )
        contexto_periodo_exato = any(str(a or "") == periodo_inicio and str(b or "") == periodo_fim for a, b in pares_contexto)
        etapa_concluida = bool(etapa.get("concluida")) or str(etapa_alt.get("status", "")) == "concluida"
        etapa_corresponde_periodo = contexto_periodo_exato or bool(token_periodo and token_periodo == token_etapa)
        artefatos = registro.get("artefatos") if isinstance(registro.get("artefatos"), dict) else {}
        chave_resultado = f"check_baixas_sap_resultado_{periodo_inicio}_{periodo_fim}"
        artefato_resultado = artefatos.get(chave_resultado)
        chave_resultado_adq = f"resultado_validacao_sap_adq_{periodo_inicio}_{periodo_fim}"
        artefato_resultado_adq = artefatos.get(chave_resultado_adq)
        tem_snapshot_periodo = bool(
            isinstance(artefato_resultado, dict) and artefato_resultado.get("storage_path")
        )
        concluida = (etapa_concluida and etapa_corresponde_periodo) or tem_snapshot_periodo
        token = token_periodo or (token_etapa if etapa_corresponde_periodo else "")
        if tem_snapshot_periodo:
            score += 4
        if concluida:
            score += 3
        score += len(grupos_meta)
        candidatos.append({
            "registro": registro, "grupos_meta": grupos_meta, "score": score,
            "concluida": concluida, "token": token,
            "arquivos_periodo_confirmado": _arquivos_desta_origem_sao_do_periodo(contexto),
            "artefato_resultado": artefato_resultado if isinstance(artefato_resultado, dict) else None,
            "artefato_resultado_adq": artefato_resultado_adq if isinstance(artefato_resultado_adq, dict) else None,
        })

    # A execução mais completa e mais recentemente atualizada vence; não mistura semanas/execuções.
    candidatos.sort(
        key=lambda c: (
            int(c.get("score", 0)),
            str(c["registro"].get("atualizado_em", "")),
        ),
        reverse=True,
    )
    if not candidatos:
        vazio["erro"] = vazio.get("erro") or "Não há arquivos salvos para o período selecionado."
        return vazio

    escolhido = candidatos[0]
    registro = escolhido["registro"]
    saida = dict(vazio)
    saida.update({
        "execucao_id": str(registro.get("execucao_id", "")),
        "status_execucao": str(registro.get("status", "")),
        "validacao_concluida": bool(escolhido["concluida"]),
        "validacao_token": escolhido["token"],
        "arquivos_periodo_confirmado": bool(escolhido.get("arquivos_periodo_confirmado")),
    })

    cache = st.session_state.get(CHAVE_CACHE, {})
    for grupo, itens in escolhido["grupos_meta"].items():
        for item in itens:
            path = str(item.get("storage_path", ""))
            try:
                conteudo = cache.get(path)
                if conteudo is None:
                    conteudo = _download_storage(path)
                    cache[path] = conteudo
                saida["arquivos"][grupo].append(
                    ArquivoRecuperado(
                        item.get("nome", f"{grupo}.bin"),
                        conteudo,
                        item.get("mime", ""),
                    )
                )
            except Exception as exc:
                saida["erro"] = f"Falha ao recuperar {grupo}: {exc}"
    st.session_state[CHAVE_CACHE] = cache

    artefato = escolhido.get("artefato_resultado")
    if artefato and artefato.get("storage_path"):
        try:
            path = artefato["storage_path"]
            conteudo = cache.get(path)
            if conteudo is None:
                conteudo = _download_storage(path)
                cache[path] = conteudo
                st.session_state[CHAVE_CACHE] = cache
            saida["resultado_historico"] = (artefato.get("nome", "resultado.json"), conteudo)
        except Exception as exc:
            saida["erro"] = f"Falha ao recuperar resultado histórico: {exc}"

    artefato_adq = escolhido.get("artefato_resultado_adq")
    if artefato_adq and artefato_adq.get("storage_path"):
        try:
            path = artefato_adq["storage_path"]
            conteudo = cache.get(path)
            if conteudo is None:
                conteudo = _download_storage(path)
                cache[path] = conteudo
                st.session_state[CHAVE_CACHE] = cache
            saida["resultado_sap_adq_historico"] = (artefato_adq.get("nome", "resultado_sap_adq.json"), conteudo)
        except Exception as exc:
            saida["erro"] = f"Falha ao recuperar resultado SAP x ADQ histórico: {exc}"

    return saida


def recuperar_artefatos_historicos_periodo_global(periodo_inicio: str, periodo_fim: str) -> dict[str, Any]:
    """Recupera uploads e snapshots do período em execuções de todos os operadores.

    Os arquivos são preservados com usuário, execução, etapa e chave de origem; não
    são combinados para recalcular conciliações. A função monta somente o dossiê
    histórico, mantendo rastreabilidade entre versões e responsáveis.
    """
    saida: dict[str, Any] = {"arquivos": [], "execucoes": [], "avisos": []}
    try:
        import datetime as _dt
        from historico_relatorio_semanal import periodo_semanal_mes
        inicio = _dt.date.fromisoformat(str(periodo_inicio)[:10])
        fim = _dt.date.fromisoformat(str(periodo_fim)[:10])
        base_url, key = _config_supabase()
        response = requests.get(
            _url_rest(base_url), headers=_headers_json(key),
            params={
                "select": "execucao_id,usuario,status,estado,arquivos,artefatos,atualizado_em,criado_em",
                "order": "atualizado_em.desc", "limit": "3000",
            }, timeout=45,
        )
        if not response.ok:
            raise RuntimeError(f"Consulta global de execuções falhou (HTTP {response.status_code}).")
        registros = response.json() if response.content else []
    except Exception as exc:
        saida["avisos"].append(str(exc))
        return saida

    cache_local: dict[str, bytes] = {}
    vistos: set[str] = set()
    total_bytes = 0
    limite_bytes = 350 * 1024 * 1024
    for registro in registros if isinstance(registros, list) else []:
        if not isinstance(registro, dict):
            continue
        estado = registro.get("estado") if isinstance(registro.get("estado"), dict) else {}
        contexto = estado.get("contexto") if isinstance(estado.get("contexto"), dict) else {}
        periodos_salvos = contexto.get("check_baixas_periodos") if isinstance(contexto.get("check_baixas_periodos"), dict) else {}
        periodo_contexto_exato = (
            str(contexto.get("periodo_inicio") or "")[:10] == periodo_inicio
            and str(contexto.get("periodo_fim") or "")[:10] == periodo_fim
        ) or (
            str(contexto.get("check_baixas_periodo_inicio") or "")[:10] == periodo_inicio
            and str(contexto.get("check_baixas_periodo_fim") or "")[:10] == periodo_fim
        )
        registro_semana = next((
            item for item in periodos_salvos.values()
            if isinstance(item, dict)
            and str(item.get("periodo_inicio") or "")[:10] == periodo_inicio
            and str(item.get("periodo_fim") or "")[:10] == periodo_fim
        ), None)
        data_ref_confere = False
        if not periodo_contexto_exato:
            for chave_data in ("data_ref", "montagem_data_ref", "vsxadq_data_ref"):
                valor = contexto.get(chave_data)
                if valor:
                    try:
                        ini, fi, _ = periodo_semanal_mes(_dt.date.fromisoformat(str(valor)[:10]))
                        if ini.isoformat() == periodo_inicio and fi.isoformat() == periodo_fim:
                            data_ref_confere = True
                            break
                    except Exception:
                        pass
        exato = periodo_contexto_exato or bool(registro_semana) or data_ref_confere
        if not exato:
            continue
        chaves_upload_semana = set((registro_semana or {}).get("upload_keys") or [])
        pode_incluir_uploads_genericos = periodo_contexto_exato or data_ref_confere

        execucao_id = str(registro.get("execucao_id") or "sem-id")
        usuario = str(registro.get("usuario") or "usuario-nao-identificado")
        saida["execucoes"].append({
            "execucao_id": execucao_id, "usuario": usuario,
            "criado_em": registro.get("criado_em"),
            "atualizado_em": registro.get("atualizado_em"),
            "status": registro.get("status"),
        })
        arquivos_meta = registro.get("arquivos") if isinstance(registro.get("arquivos"), dict) else {}
        artefatos_meta = registro.get("artefatos") if isinstance(registro.get("artefatos"), dict) else {}

        def _etapa_chave(chave: str) -> str:
            k = chave.lower()
            if k.startswith("montagem_"):
                return "Montagem_Dados_Adquirentes"
            if k.startswith("check_baixas_") or k.startswith("vb_"):
                return "Check_Baixas_SAP"
            if k.startswith("vsxadq_"):
                return "Validacao_SAP_ADQ"
            if k.startswith("fb75_") or k.startswith("uploader_logs_fb75"):
                return "Lancamento_FB75"
            if "equals" in k or "multi_base" in k:
                return "Validacao_Equals"
            return "Outros"

        for chave_arquivo, itens in arquivos_meta.items():
            chave_arquivo_txt = str(chave_arquivo)
            chave_e_montagem = chave_arquivo_txt.startswith("montagem_")
            chave_check_manual_confirmada = chave_arquivo_txt in chaves_upload_semana
            if not (pode_incluir_uploads_genericos and (len(periodos_salvos) <= 1 or chave_e_montagem)) and not chave_check_manual_confirmada:
                continue
            lista_itens = itens if isinstance(itens, list) else ([itens] if itens else [])
            for idx, item in enumerate(lista_itens, start=1):
                if not isinstance(item, dict) or not item.get("storage_path"):
                    continue
                path = str(item.get("storage_path"))
                identidade = f"{execucao_id}|{chave_arquivo}|{path}"
                if identidade in vistos:
                    continue
                vistos.add(identidade)
                try:
                    conteudo = cache_local.get(path)
                    if conteudo is None:
                        conteudo = _download_storage(path)
                        cache_local[path] = conteudo
                    if total_bytes + len(conteudo) > limite_bytes:
                        saida["avisos"].append("O dossiê atingiu o limite de 350 MB; alguns arquivos adicionais foram omitidos.")
                        continue
                    total_bytes += len(conteudo)
                    saida["arquivos"].append({
                        "tipo": "upload", "etapa": _etapa_chave(str(chave_arquivo)),
                        "chave": str(chave_arquivo), "nome": str(item.get("nome") or f"arquivo_{idx}.bin"),
                        "mime": item.get("mime") or "application/octet-stream",
                        "usuario": usuario, "execucao_id": execucao_id,
                        "criado_em": registro.get("criado_em"), "conteudo": conteudo,
                    })
                except Exception as exc:
                    saida["avisos"].append(f"{chave_arquivo}/{item.get('nome')}: {exc}")

        # Snapshots com chave explícita de semana são sempre seguros. Relatórios
        # sem chave de período só entram quando a execução está vinculada a uma
        # única semana, evitando carregar por engano um PDF de outra semana.
        chaves_periodo = {
            f"check_baixas_sap_resultado_{periodo_inicio}_{periodo_fim}",
            f"resultado_validacao_sap_adq_{periodo_inicio}_{periodo_fim}",
            f"check_baixas_sap_pdf_{periodo_inicio}_{periodo_fim}",
            f"check_baixas_sap_xlsx_{periodo_inicio}_{periodo_fim}",
            f"validacao_sap_adq_pdf_{periodo_inicio}_{periodo_fim}",
            f"validacao_sap_adq_docx_{periodo_inicio}_{periodo_fim}",
        }
        if periodo_contexto_exato and len(periodos_salvos) <= 1:
            chaves_periodo.update(artefatos_meta.keys())
        for chave_artifact in sorted(chaves_periodo):
            item = artefatos_meta.get(chave_artifact)
            if not isinstance(item, dict) or not item.get("storage_path"):
                continue
            path = str(item.get("storage_path"))
            identidade = f"{execucao_id}|artefato|{path}"
            if identidade in vistos:
                continue
            vistos.add(identidade)
            try:
                conteudo = cache_local.get(path)
                if conteudo is None:
                    conteudo = _download_storage(path)
                    cache_local[path] = conteudo
                if total_bytes + len(conteudo) > limite_bytes:
                    saida["avisos"].append("O dossiê atingiu o limite de 350 MB; alguns artefatos foram omitidos.")
                    continue
                total_bytes += len(conteudo)
                saida["arquivos"].append({
                    "tipo": "artefato", "etapa": "Relatorios_e_Resultados",
                    "chave": chave_artifact, "nome": str(item.get("nome") or f"{chave_artifact}.bin"),
                    "mime": item.get("mime") or "application/octet-stream",
                    "usuario": usuario, "execucao_id": execucao_id,
                    "criado_em": registro.get("atualizado_em"), "conteudo": conteudo,
                })
            except Exception as exc:
                saida["avisos"].append(f"{chave_artifact}: {exc}")

    return saida


def limpar_upload_persistido(chave: str) -> None:
    """Remove a referência do upload da execução atual (os objetos antigos não são apagados automaticamente)."""
    if not st.session_state.get("sin_recuperacao_disponivel"):
        return
    try:
        meta = st.session_state.get(CHAVE_META, {})
        arquivos = dict(meta.get("arquivos", {}) or {})
        arquivos.pop(chave, None)
        _patch_execucao(arquivos=arquivos)
        st.session_state.setdefault("sin_recuperacao_legendas_exibidas", set()).discard(chave)
    except Exception as exc:
        st.session_state["sin_recuperacao_erro"] = str(exc)
        st.session_state["sin_recuperacao_aviso_exibido"] = False


def limpar_artefato_persistido(chave: str) -> None:
    """Remove a referência de um artefato da execução atual."""
    if not st.session_state.get("sin_recuperacao_disponivel"):
        return
    try:
        meta = st.session_state.get(CHAVE_META, {})
        artefatos = dict(meta.get("artefatos", {}) or {})
        artefatos.pop(chave, None)
        _patch_execucao(artefatos=artefatos)
    except Exception as exc:
        st.session_state["sin_recuperacao_erro"] = str(exc)
        st.session_state["sin_recuperacao_aviso_exibido"] = False


def etapa_esta_em_andamento(etapa: str) -> bool:
    meta = st.session_state.get(CHAVE_META, {})
    estado = meta.get("estado", {}) if isinstance(meta, dict) else {}
    etapas = estado.get("etapas", {}) if isinstance(estado, dict) else {}
    registro = etapas.get(etapa, {}) if isinstance(etapas, dict) else {}
    return str(registro.get("status", "")) == "em_andamento"


def botao_retomar_etapa(etapa: str, rotulo: str = "Retomar processamento") -> bool:
    """Mostra um botão explícito somente se a etapa ficou aberta por interrupção."""
    if not etapa_esta_em_andamento(etapa):
        return False
    st.info("Esta etapa estava em andamento quando a execução foi interrompida. Os arquivos salvos foram recuperados; você pode continuar por aqui.")
    return bool(st.button(rotulo, key=f"recuperacao_retomar_{etapa}", type="primary"))


def estado_recuperacao() -> dict[str, Any]:
    return st.session_state.get(CHAVE_META, {}) if isinstance(st.session_state.get(CHAVE_META), dict) else {}


def renderizar_controle_nova_execucao(widget_keys: tuple[str, ...] = ()) -> None:
    """Permite iniciar outro relatório sem apagar o histórico da execução anterior."""
    with st.expander("Iniciar uma nova execução / novo Relatório Semanal", expanded=False):
        st.caption("Use esta opção quando for começar outro período. A execução atual será preservada no histórico como concluída ou abandonada, e os novos uploads ficarão separados.")
        if st.button("Iniciar nova execução", key="recuperacao_nova_execucao", type="secondary"):
            ok = iniciar_nova_execucao()
            for chave in widget_keys:
                st.session_state.pop(chave, None)
            for chave in (
                "montagem_dados_ultimo_resultado", "validacao_baixa_auto_ultimo_resultado",
                "mb_ultimo_resultado", "fb75_ultimo_resultado", "vb_ultimo_resultado",
                "vsxadq_ultimo_resultado", "vb_stats_status", "vsxadq_stats_status",
                "vb_arquivos_info", "vsxadq_arquivos_info",
                "montagem_base_xlsm_bytes", "montagem_base_xlsm_nome",
                "montagem_base_sap_bytes", "montagem_base_sap_nome",
                "validacao_baixa_automatica_overrides", "validacao_baixa_automatica_decisoes",
                "validacao_baixa_auto_upload_signature", "montagem_dados_correcoes_ids",
                "sin_recuperacao_legendas_exibidas", "sin_recuperacao_arquivos_restaurados",
            ):
                st.session_state.pop(chave, None)
            if ok:
                st.success("Nova execução iniciada. Os arquivos da execução anterior foram preservados e não serão misturados com os novos.")
                st.rerun()
            else:
                st.error("Não foi possível iniciar a nova execução. Verifique a configuração do Supabase.")


def renderizar_aviso_recuperacao() -> None:
    """Exibe o ponto de retomada e deixa explícito quando o backup não está habilitado."""
    if st.session_state.get("sin_recuperacao_foi_retomada"):
        meta = estado_recuperacao()
        etapa = meta.get("etapa_atual", "")
        arquivos = meta.get("arquivos", {}) if isinstance(meta.get("arquivos"), dict) else {}
        qtd_arquivos = sum(
            len(v) if isinstance(v, list) else (1 if v else 0)
            for v in arquivos.values()
        )
        st.success(
            f"Execução anterior recuperada. Última etapa registrada: **{etapa or 'não identificada'}**. "
            f"{qtd_arquivos} arquivo(s) estão protegidos no backup e serão disponibilizados automaticamente nas páginas correspondentes."
        )
        st.caption("Os arquivos recuperados são entregues ao processamento mesmo que o seletor de upload apareça visualmente vazio — limitação do componente file_uploader do Streamlit.")
        st.session_state["sin_recuperacao_foi_retomada"] = False
    elif st.session_state.get("sin_recuperacao_disponivel"):
        meta = estado_recuperacao()
        etapa = meta.get("etapa_atual", "montar_dados")
        arquivos = meta.get("arquivos", {}) if isinstance(meta.get("arquivos"), dict) else {}
        qtd_arquivos = sum(
            len(v) if isinstance(v, list) else (1 if v else 0)
            for v in arquivos.values()
        )
        st.caption(
            f"☁️ Recuperação automática ativa • Etapa registrada: {etapa} • "
            f"{qtd_arquivos} arquivo(s) salvos. Os uploads confirmados permanecem disponíveis ao retornar ao portal."
        )

    erro = st.session_state.get("sin_recuperacao_erro")
    if erro and not st.session_state.get("sin_recuperacao_aviso_exibido"):
        st.warning(
            "⚠️ O backup de continuidade ainda não foi confirmado. Enquanto isso não for corrigido, "
            "os arquivos podem desaparecer ao sair do portal. Execute uma única vez o arquivo "
            "**supabase/recuperacao_execucoes.sql** no SQL Editor do Supabase e confirme a chave privada "
            "`[supabase].service_role_key` nos Secrets do Streamlit. "
            f"Detalhe técnico: {erro}"
        )
        st.session_state["sin_recuperacao_aviso_exibido"] = True


def concluir_execucao() -> None:
    if st.session_state.get("sin_recuperacao_disponivel"):
        _patch_execucao(status="concluida", etapa_atual="concluida")
