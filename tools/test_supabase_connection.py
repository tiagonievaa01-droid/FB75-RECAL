"""Teste seguro da conexão REST com a tabela usuarios_fb75.

Não imprime URL completa, chave, e-mails nem conteúdo da tabela.
Execute no Codespaces após reiniciar o ambiente:
    python test_supabase_connection.py
"""
import os
import sys
from urllib.parse import urlparse

import requests

url = os.getenv("SUPABASE_URL", "").strip().rstrip("/")
key = os.getenv("SUPABASE_KEY", "").strip()

if not url or not key:
    print("AUSENTE: SUPABASE_URL ou SUPABASE_KEY não está definido.")
    sys.exit(2)

parsed = urlparse(url)
if parsed.scheme != "https" or not parsed.netloc:
    print("ERRO: SUPABASE_URL não parece ser uma URL HTTPS válida.")
    sys.exit(2)

headers = {
    "apikey": key,
    "Accept": "application/json",
}
# A chave antiga service_role é JWT; as novas sb_secret_ não são JWT.
if not key.startswith("sb_secret_"):
    headers["Authorization"] = f"Bearer {key}"

try:
    response = requests.get(
        f"{url}/rest/v1/usuarios_fb75",
        headers=headers,
        params={"select": "usuario", "limit": "1"},
        timeout=15,
    )
except requests.RequestException as exc:
    print(f"FALHA DE REDE: {type(exc).__name__}. Verifique URL e conectividade.")
    sys.exit(1)

if response.status_code == 200:
    print("OK: Supabase respondeu e a tabela usuarios_fb75 está acessível.")
elif response.status_code in (401, 403):
    print(f"ACESSO NEGADO (HTTP {response.status_code}): confira se SUPABASE_KEY é a chave correta e tem acesso ao Data API.")
elif response.status_code == 404:
    print("NÃO ENCONTRADO (HTTP 404): confira o nome/exposição da tabela usuarios_fb75 no Supabase Data API.")
else:
    print(f"RESPOSTA INESPERADA (HTTP {response.status_code}). Consulte os logs do Supabase; nenhum segredo foi exibido.")
    sys.exit(1)
