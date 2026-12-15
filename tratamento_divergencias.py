"""Controles reutilizáveis de orientação e tratamento manual de divergências.

O módulo guarda decisões apenas na sessão corrente do Streamlit. Correções são
reaplicadas à leitura em memória dos mesmos arquivos quando a página solicita
reprocessamento; os arquivos originais do usuário não são modificados.
"""
from __future__ import annotations

import hashlib
import re
from typing import Callable, Iterable

import pandas as pd
import streamlit as st


def _persistir_decisoes_e_correcoes(chave_pagina: str) -> None:
    """Guarda escolhas confirmadas para recuperação após reinício do portal."""
    try:
        from recuperacao_execucao import salvar_estado_interativo
        salvar_estado_interativo([f"{chave_pagina}_decisoes", f"{chave_pagina}_overrides"])
    except Exception:
        # A indisponibilidade do backup não deve interromper o tratamento normal.
        pass


def _atualizar_selecao_lote(chave_checkbox: str, chave_multiselect: str, ids: list[str]) -> None:
    """Seleciona ou limpa todo o grupo quando o checkbox de lote é acionado."""
    st.session_state[chave_multiselect] = list(ids) if st.session_state.get(chave_checkbox) else []


def _normalizar_chave_motivo_lote(motivo: str) -> str:
    """Agrupa motivos iguais mesmo quando só os valores/datas do detalhe mudam."""
    texto = str(motivo or "").strip()
    # Remove apenas parênteses que carregam comparações/detalhes variáveis;
    # rótulos úteis como (GetNet), (FBL3N) e (VISA) permanecem.
    texto = re.sub(
        r"\((?=[^)]*(?:R\$|\d|\bvs\b|\s[xX]\s|=))[^)]*\)",
        " <detalhe> ", texto, flags=re.IGNORECASE,
    )
    texto = re.sub(r"R\$\s*[\d.,]+", "R$ <valor>", texto, flags=re.IGNORECASE)
    texto = re.sub(r"\b\d{1,2}/\d{1,2}/\d{2,4}\b", "<data>", texto)
    texto = re.sub(r"\s+", " ", texto).strip(" ;|-")
    return texto.casefold()


def renderizar_resumo_operacional(texto: str) -> None:
    """Exibe orientação breve e leiga sem alterar o cabeçalho/estrutura da página."""
    if texto:
        st.caption(f"**Como usar esta página:** {texto}")


def criar_id_divergencia(prefixo: str, *partes) -> str:
    """Cria um identificador determinístico para vincular a decisão à linha de origem."""
    valores = []
    for parte in partes:
        try:
            if pd.isna(parte):
                parte = ""
        except (TypeError, ValueError):
            pass
        valores.append(str(parte if parte is not None else "").strip())
    bruto = "|".join(valores)
    digest = hashlib.sha1(bruto.encode("utf-8", errors="replace")).hexdigest()[:12]
    return f"{prefixo}|{digest}"


def obter_correcoes(chave_pagina: str) -> dict:
    return st.session_state.setdefault(f"{chave_pagina}_overrides", {})


def obter_campos_correcao(chave_pagina: str, id_origem: str) -> dict[str, str]:
    """Retorna todas as alterações acumuladas para uma mesma linha/fonte."""
    item = obter_correcoes(chave_pagina).get(str(id_origem), {})
    campos = dict(item.get("alteracoes", {})) if isinstance(item, dict) else {}
    if isinstance(item, dict) and item.get("campo"):
        campos[item["campo"]] = item.get("valor", "")
    return campos


def consumir_reprocessamento(chave_pagina: str) -> bool:
    chave = f"{chave_pagina}_force_reprocess"
    solicitado = bool(st.session_state.get(chave, False))
    if solicitado:
        st.session_state[chave] = False
    return solicitado


def ids_justificados(chave_pagina: str) -> set[str]:
    decisoes = st.session_state.get(f"{chave_pagina}_decisoes", {})
    return {
        str(k) for k, v in decisoes.items()
        if isinstance(v, dict) and v.get("acao") == "justificar"
    }


def remover_justificadas(df: pd.DataFrame, chave_pagina: str, coluna_id: str = "__id") -> pd.DataFrame:
    """Retira da fila aberta as linhas justificadas, sem apagar o histórico da sessão."""
    if df is None or df.empty or coluna_id not in df.columns:
        return df
    ignorar = ids_justificados(chave_pagina)
    if not ignorar:
        return df
    return df[~df[coluna_id].astype(str).isin(ignorar)].copy()


def _resolver_alvo_correcao(row: dict, row_id: str, campo: str) -> tuple[str, str]:
    """Resolve a fonte real e o nome do campo escolhido na interface.

    Em divergências cruzadas uma única linha visual pode representar duas ou
    três fontes. Prefixos como "XLSM ·" direcionam a correção para a linha de
    origem correspondente, sem misturar os dados das fontes.
    """
    texto = str(campo or "").strip()
    if " · " in texto:
        origem, campo_base = texto.split(" · ", 1)
        coluna_id = {
            "Equals": "__id_equals",
            "XLSM": "__id_xlsm",
            "Adquirente": "__id_adq",
        }.get(origem.strip())
        alvo = str(row.get(coluna_id) or row_id) if coluna_id else row_id
        return alvo, campo_base.strip()

    origem_sufixo = texto.lower()
    if origem_sufixo.endswith(" adquirente") and row.get("__id_adq"):
        return str(row["__id_adq"]), texto
    if origem_sufixo.endswith(" paygo") and row.get("__id_paygo"):
        return str(row["__id_paygo"]), texto
    if origem_sufixo.endswith(" pagar.me") and row.get("__id_pagarme"):
        return str(row["__id_pagarme"]), texto
    return row_id, texto


def renderizar_painel_tratamento(
    divergencias,
    chave_pagina: str,
    campos_corrigiveis: Iterable[str] | Callable[[dict], Iterable[str]] = (),
    colunas_resumo: Iterable[str] | None = None,
    coluna_id: str = "__id",
) -> pd.DataFrame:
    """Renderiza decisões por linha: corrigir/reprocessar ou justificar/ignorar.

    A função salva os valores na session_state. Ao escolher corrigir, o módulo
    solicitante deve aplicar obter_correcoes(chave_pagina) na leitura dos arquivos
    e chamar consumir_reprocessamento(chave_pagina) na condição de processamento.
    """
    if divergencias is None:
        return pd.DataFrame()
    df = divergencias.copy() if isinstance(divergencias, pd.DataFrame) else pd.DataFrame(divergencias)
    if df.empty:
        return df

    # Todas as linhas precisam ter um identificador estável para que a
    # justificativa em lote, o histórico e a fila individual apontem ao mesmo registro.
    if coluna_id not in df.columns:
        df[coluna_id] = [
            criar_id_divergencia(chave_pagina, idx, *[row.get(c, "") for c in (colunas_resumo or list(df.columns)[:4])])
            for idx, (_, row) in enumerate(df.iterrows())
        ]
    else:
        ids_normalizados = []
        for idx, (_, row) in enumerate(df.iterrows()):
            atual_id = str(row.get(coluna_id) or "").strip()
            if not atual_id or atual_id.lower() == "nan":
                atual_id = criar_id_divergencia(chave_pagina, idx, *[row.get(c, "") for c in (colunas_resumo or list(df.columns)[:4])])
            ids_normalizados.append(atual_id)
        df[coluna_id] = ids_normalizados

    decisoes = st.session_state.setdefault(f"{chave_pagina}_decisoes", {})
    correcoes = obter_correcoes(chave_pagina)
    pendentes = remover_justificadas(df, chave_pagina, coluna_id)
    qtd_justificadas = len(df) - len(pendentes)

    st.markdown("#### Tratamento das divergências")
    st.caption(
        "Em cada linha, escolha **Justificar e ignorar** para registrar o motivo, ou **Corrigir informação** "
        "para informar o dado correto e reprocessar a validação com os mesmos arquivos carregados."
    )
    st.caption(
        "Correções são aplicadas à leitura em memória. Justificativas retiram o item das pendências desta sessão, "
        "mas não alteram o arquivo original nem liberam automaticamente um lançamento no SAP."
    )
    if qtd_justificadas:
        st.success(f"{qtd_justificadas} divergência(s) já justificada(s) e retirada(s) da fila de pendências desta sessão.")
        df_justificadas = df[df[coluna_id].astype(str).isin(ids_justificados(chave_pagina))].copy()
        with st.expander("Consultar justificativas registradas nesta sessão", expanded=False):
            for _, serie_just in df_justificadas.iterrows():
                row_just = serie_just.to_dict()
                id_just = str(row_just.get(coluna_id, ""))
                motivo_just = decisoes.get(id_just, {}).get("justificativa", "")
                rotulo_just = " • ".join(
                    f"{col}: {str(row_just.get(col, '-'))[:90]}"
                    for col in (colunas_resumo or []) if col in row_just
                ) or id_just
                st.markdown(f"**{rotulo_just}**")
                st.caption(f"Justificativa: {motivo_just}")
                if st.button("Reabrir divergência", key=f"{chave_pagina}_{id_just}_reabrir"):
                    decisoes.pop(id_just, None)
                    _persistir_decisoes_e_correcoes(chave_pagina)
                    st.rerun()

    # Justificativa em lote: habilitada somente quando há mais de duas linhas
    # com o mesmo motivo literal. A seleção permite aplicar a mesma justificativa
    # a todas as linhas do motivo ou apenas a um subconjunto.
    coluna_motivo = next((
        c for c in ("Motivo", "Motivo_Divergencia", "Motivo da Divergência",
                    "Motivo da divergencia", "Divergencias", "Divergências",
                    "Divergência", "Divergencia")
        if c in pendentes.columns
    ), None)
    if coluna_motivo:
        grupos_motivo = {}
        for _, serie_grupo in pendentes.iterrows():
            valor_motivo = serie_grupo.get(coluna_motivo, "")
            try:
                motivo_grupo = "" if pd.isna(valor_motivo) else str(valor_motivo).strip()
            except (TypeError, ValueError):
                motivo_grupo = str(valor_motivo).strip()
            if not motivo_grupo:
                continue
            row_grupo = serie_grupo.to_dict()
            id_grupo = str(row_grupo.get(coluna_id) or criar_id_divergencia(
                chave_pagina, *[row_grupo.get(c, "") for c in (colunas_resumo or list(row_grupo)[:4])]
            ))
            chave_motivo = _normalizar_chave_motivo_lote(motivo_grupo)
            grupo = grupos_motivo.setdefault(chave_motivo, {"chave": chave_motivo, "motivo": motivo_grupo, "linhas": []})
            grupo["linhas"].append((id_grupo, row_grupo))

        grupos_repetidos = [grupo for grupo in grupos_motivo.values() if len(grupo["linhas"]) > 2]
        if grupos_repetidos:
            with st.expander(f"🧾 Justificativa em lote — {len(grupos_repetidos)} motivo(s) repetido(s)", expanded=False):
                st.caption("Selecione as linhas com a mesma natureza de divergência, escreva uma justificativa comum e salve. Diferenças apenas nos valores/datas apresentados nos detalhes não impedem o agrupamento.")
                for grupo in grupos_repetidos:
                    motivo = grupo["motivo"]
                    linhas = grupo["linhas"]
                    ids_grupo = [item[0] for item in linhas]
                    assinatura_grupo = grupo["chave"] + "|" + "|".join(sorted(ids_grupo))
                    numero_grupo = hashlib.sha1(assinatura_grupo.encode("utf-8", errors="replace")).hexdigest()[:10]
                    mapa_rotulos = {}
                    for id_linha, row_linha in linhas:
                        detalhe = " • ".join(
                            f"{col}: {str(row_linha.get(col, '-'))[:65]}"
                            for col in (colunas_resumo or []) if col in row_linha
                        ) or id_linha
                        mapa_rotulos[id_linha] = detalhe
                    with st.container(border=True):
                        st.markdown(f"**Motivo repetido ({len(linhas)} registros):** {motivo}")
                        chave_todos = f"{chave_pagina}_lote_{numero_grupo}_todos"
                        chave_selecao = f"{chave_pagina}_lote_{numero_grupo}_selecionados"
                        st.checkbox(
                            f"Selecionar todas as {len(linhas)} linhas deste motivo",
                            key=chave_todos,
                            on_change=_atualizar_selecao_lote,
                            args=(chave_todos, chave_selecao, ids_grupo),
                        )
                        selecionados = st.multiselect(
                            "Marque os registros que receberão a justificativa",
                            options=ids_grupo,
                            format_func=lambda valor, mapa=mapa_rotulos: mapa.get(valor, valor),
                            key=chave_selecao,
                        )
                        justificativa_lote = st.text_area(
                            "Justificativa comum para os registros selecionados",
                            key=f"{chave_pagina}_lote_{numero_grupo}_texto",
                            height=80,
                            placeholder="Escreva uma justificativa que se aplique a todos os registros selecionados.",
                        )
                        if st.button(
                            f"Salvar justificativa para {len(selecionados)} registro(s)",
                            key=f"{chave_pagina}_lote_{numero_grupo}_salvar",
                            disabled=not selecionados,
                        ):
                            if not justificativa_lote.strip():
                                st.error("Informe a justificativa comum antes de salvar.")
                            else:
                                for id_selecionado in selecionados:
                                    decisoes[id_selecionado] = {
                                        "acao": "justificar",
                                        "justificativa": justificativa_lote.strip(),
                                        "justificativa_em_lote": True,
                                        "motivo_origem": motivo,
                                    }
                                _persistir_decisoes_e_correcoes(chave_pagina)
                                st.success(f"Justificativa aplicada a {len(selecionados)} registro(s).")
                                st.rerun()

    for _, serie in pendentes.iterrows():
        row = serie.to_dict()
        row_id = str(row.get(coluna_id) or criar_id_divergencia(chave_pagina, *[row.get(c, "") for c in (colunas_resumo or list(row)[:4])]))
        prev = decisoes.get(row_id, {})
        # A última decisão mantém os dados preenchidos no formulário mesmo
        # quando a correção é direcionada a uma fonte pareada diferente.
        prev_corr = prev if prev.get("acao") == "corrigir" else correcoes.get(row_id, {})

        if colunas_resumo:
            resumo = " • ".join(
                f"{col}: {str(row.get(col, '-'))[:110]}"
                for col in colunas_resumo if col in row and str(row.get(col, "")).strip()
            )
        else:
            resumo = " • ".join(f"{k}: {str(v)[:75]}" for k, v in list(row.items()) if not k.startswith("__") and str(v).strip())[:280]
        titulo = f"⚠️ {resumo or 'Registro divergente'}"

        campos = list(campos_corrigiveis(row) if callable(campos_corrigiveis) else campos_corrigiveis)
        with st.expander(titulo, expanded=False):
            detalhes = {k: v for k, v in row.items() if not k.startswith("__")}
            if detalhes:
                st.dataframe(pd.DataFrame([detalhes]), use_container_width=True, hide_index=True)

            if prev.get("acao") == "corrigir":
                st.info(
                    f"Última correção enviada para reprocessamento: {prev.get('campo', '')} = {prev.get('valor', '')}. "
                    "A linha continuará nesta fila somente se a validação ainda apontar diferença."
                )

            opcoes = ["Selecione uma ação"]
            if campos:
                opcoes.append("Corrigir informação")
            opcoes.append("Justificar e ignorar")
            acao_inicial = "Corrigir informação" if prev.get("acao") == "corrigir" and campos else "Selecione uma ação"
            acao = st.selectbox(
                "O que deseja fazer?",
                opcoes,
                index=opcoes.index(acao_inicial),
                key=f"{chave_pagina}_{row_id}_acao",
            )

            if acao == "Justificar e ignorar":
                justificativa = st.text_area(
                    "Digite a justificativa",
                    value=prev.get("justificativa", ""),
                    key=f"{chave_pagina}_{row_id}_justificativa",
                    height=80,
                    placeholder="Explique por que esta divergência pode ser desconsiderada.",
                )
                if st.button("Salvar justificativa e ignorar", key=f"{chave_pagina}_{row_id}_salvar_just"):
                    if not justificativa.strip():
                        st.error("Informe uma justificativa antes de salvar.")
                    else:
                        decisoes[row_id] = {"acao": "justificar", "justificativa": justificativa.strip()}
                        _persistir_decisoes_e_correcoes(chave_pagina)
                        st.rerun()

            elif acao == "Corrigir informação":
                campo_inicial = prev_corr.get("campo") or (campos[0] if campos else "")
                if campos:
                    campo = st.selectbox(
                        "Qual informação está correta?",
                        campos,
                        index=campos.index(campo_inicial) if campo_inicial in campos else 0,
                        key=f"{chave_pagina}_{row_id}_campo",
                    )
                    id_alvo, campo_base = _resolver_alvo_correcao(row, row_id, campo)
                    ajuste_atual = correcoes.get(id_alvo, {})
                    alteracoes_atuais = ajuste_atual.get("alteracoes", {}) if isinstance(ajuste_atual, dict) else {}
                    valor_previo = alteracoes_atuais.get(campo_base, "")
                    if not valor_previo and isinstance(ajuste_atual, dict) and ajuste_atual.get("campo") == campo_base:
                        valor_previo = ajuste_atual.get("valor", "")
                    chave_valor = hashlib.sha1(str(campo).encode("utf-8")).hexdigest()[:8]
                    valor = st.text_input(
                        "Digite a informação correta",
                        value=str(valor_previo),
                        key=f"{chave_pagina}_{row_id}_valor_{chave_valor}",
                    )
                    if st.button("Corrigir e reprocessar", type="primary", key=f"{chave_pagina}_{row_id}_salvar_corr"):
                        if not str(valor).strip():
                            st.error("Digite o valor correto antes de reprocessar.")
                        else:
                            alteracoes = dict(alteracoes_atuais)
                            alteracoes[campo_base] = str(valor).strip()
                            correcoes[id_alvo] = {
                                "campo": campo_base, "valor": str(valor).strip(),
                                "alteracoes": alteracoes,
                            }
                            decisoes[row_id] = {
                                "acao": "corrigir", "campo": campo, "campo_base": campo_base,
                                "id_origem": id_alvo, "valor": str(valor).strip(),
                            }
                            st.session_state[f"{chave_pagina}_force_reprocess"] = True
                            _persistir_decisoes_e_correcoes(chave_pagina)
                            st.rerun()

    return pendentes
