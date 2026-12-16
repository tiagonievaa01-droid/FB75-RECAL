"""Registro central dos componentes customizados do S.I.N. Portal CAR.

Os componentes V1 do Streamlit são registrados uma única vez durante a execução
principal do app.py. As páginas multipágina reutilizam as mesmas instâncias,
evita-se registrar componentes novamente durante a execução de cada página.
"""
from pathlib import Path
import streamlit.components.v1 as components

_BASE_DIR = Path(__file__).resolve().parent


def _declarar_componente(nome: str, diretorio: str):
    caminho = (_BASE_DIR / diretorio).resolve()
    index_html = caminho / "index.html"
    if not caminho.is_dir():
        raise FileNotFoundError(
            f"Diretório do componente '{nome}' não encontrado: {caminho}"
        )
    if not index_html.is_file():
        raise FileNotFoundError(
            f"Arquivo index.html do componente '{nome}' não encontrado: {index_html}"
        )
    return components.declare_component(nome, path=str(caminho))


# Componente de atualização compartilhada do menu (já utilizado pelo app.py).
PORTAL_SYNC_REFRESH = _declarar_componente(
    "sin_portal_global_refresh",
    "portal_sync_component",
)

# Componente da Recalendarização. Registrado no mesmo contexto principal do app.
RECALENDARIZACAO_COMPARTILHADA = _declarar_componente(
    "sin_recalendarizacao_compartilhada",
    "recalendarizacao_component",
)
