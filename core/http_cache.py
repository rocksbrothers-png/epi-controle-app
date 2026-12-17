"""Política de cache HTTP (pura e testável).

Extraída de app.py (Fase 1 do plano de migração) e corrige o resíduo da Fase 3:
os assets do Flutter Web (sob /app/, com nome versionado pelo build) recebiam
`no-store` junto com todo .js/.css, o que forçava novo download a cada acesso.

Regras:
- APIs / health / ready: sempre `no-store` (resposta dinâmica).
- Shells de SPA (legado `/`, `/index.html`; Flutter `/app/`, `/app/index.html`)
  e arquivos do Flutter que referenciam assets versionados (service worker,
  version.json, manifest, bootstrap): `no-store` — precisam estar sempre frescos.
- Demais arquivos sob `/app/` (assets versionados do Flutter): cache longo e
  imutável.
- Bibliotecas de terceiros versionadas na URL (`/vendor/<lib>/<X.Y.Z>/<arquivo>`,
  SEC-SHEETJS-1): cache longo e imutável. A versão faz parte do caminho, então
  uma atualização é sempre uma URL nova (invalidação segura). Qualquer outro
  caminho sob /vendor/ (sem versão semântica, subpasta, `..`) não casa.
- `.js`/`.css` do legado (fora de `/app/`, com cache-bust via `?v=`): `no-store`.
- Qualquer outro caminho: sem header de Cache-Control (comportamento anterior).
"""

import re

NO_STORE = 'no-store, max-age=0, must-revalidate'
IMMUTABLE = 'public, max-age=31536000, immutable'

# /vendor/<lib>/<X.Y.Z>/<arquivo>: nome da lib e do arquivo sem barra nem `..`.
VERSIONED_VENDOR_PATH = re.compile(
    r'^/vendor/[a-z0-9][a-z0-9-]*/\d+\.\d+\.\d+/[A-Za-z0-9][A-Za-z0-9._-]*$'
)

# Caminhos exatos que nunca devem ser cacheados (shells + arquivos de versão).
NO_STORE_EXACT_PATHS = frozenset({
    '/', '/index.html', '/app.js', '/styles.css', '/error-monitor.js',
    '/app', '/app/', '/app/index.html',
    '/app/flutter_service_worker.js', '/app/version.json',
    '/app/manifest.json', '/app/flutter_bootstrap.js',
})


def resolve_cache_control(path, status=200):
    """Retorna o valor de Cache-Control para `path`, ou '' quando não se aplica.

    Recebe o caminho já normalizado (sem query string) e o status HTTP da resposta.
    Função pura. O status só pesa na regra de bibliotecas versionadas: um erro (ex.: 404
    de uma versão ainda não publicada) nunca é cacheado como imutável.
    """
    p = str(path or '')
    if p.startswith('/api/') or p.startswith('/health') or p.startswith('/ready'):
        return NO_STORE
    if p in NO_STORE_EXACT_PATHS:
        return NO_STORE
    # Assets do Flutter Web (sob /app/) são versionados pelo build → imutáveis.
    # Rotas de cliente do Flutter (ex.: /app/dashboard) são reescritas para
    # /app/index.html antes deste ponto, então só chegam aqui arquivos reais.
    if p.startswith('/app/'):
        return IMMUTABLE
    # Bibliotecas de terceiros com versão na URL (SEC-SHEETJS-1) → imutáveis, mas só a
    # resposta de sucesso: um 404 imutável prenderia a URL de uma versão futura por um ano.
    if VERSIONED_VENDOR_PATH.match(p) and '..' not in p:
        return IMMUTABLE if 200 <= int(status) < 300 else NO_STORE
    # JS/CSS do legado usam cache-bust por querystring → sempre revalidar.
    if p.endswith('.js') or p.endswith('.css'):
        return NO_STORE
    return ''


def is_no_store(cache_control_value):
    """Indica se o valor exige também os headers legados Pragma/Expires."""
    return str(cache_control_value or '').startswith('no-store')
