"""Política de cache HTTP (core/http_cache) — Fase 1 + resíduo da Fase 3.

Garante que os assets versionados do Flutter Web (/app/...) sejam imutáveis,
enquanto shells de SPA, arquivos de versão e o legado permanecem no-store.
"""

from core.http_cache import IMMUTABLE, NO_STORE, is_no_store, resolve_cache_control


# ── no-store: APIs, health, shells, arquivos de versão, legado ────────────────

def test_api_is_no_store():
    assert resolve_cache_control('/api/bootstrap') == NO_STORE
    assert resolve_cache_control('/health') == NO_STORE
    assert resolve_cache_control('/ready') == NO_STORE


def test_legacy_shell_is_no_store():
    for p in ('/', '/index.html', '/app.js', '/styles.css'):
        assert resolve_cache_control(p) == NO_STORE, p


def test_flutter_shell_and_versioned_files_are_no_store():
    for p in ('/app', '/app/', '/app/index.html', '/app/flutter_service_worker.js',
              '/app/version.json', '/app/manifest.json', '/app/flutter_bootstrap.js'):
        assert resolve_cache_control(p) == NO_STORE, p


def test_legacy_js_css_is_no_store():
    assert resolve_cache_control('/i18n.js') == NO_STORE
    assert resolve_cache_control('/some/theme.css') == NO_STORE


# ── immutable: assets reais do Flutter sob /app/ ──────────────────────────────

def test_flutter_assets_are_immutable():
    for p in ('/app/main.dart.js', '/app/flutter.js', '/app/assets/fonts/MaterialIcons.otf',
              '/app/canvaskit/canvaskit.wasm', '/app/assets/AssetManifest.json'):
        assert resolve_cache_control(p) == IMMUTABLE, p


def test_flutter_asset_takes_precedence_over_js_suffix():
    # /app/main.dart.js termina em .js mas deve ser imutável (não no-store)
    assert resolve_cache_control('/app/main.dart.js') == IMMUTABLE


# ── sem header para caminhos não classificados (comportamento preservado) ─────

def test_unclassified_path_has_no_cache_header():
    assert resolve_cache_control('/images/logo.png') == ''
    assert resolve_cache_control('/favicon.ico') == ''
    assert resolve_cache_control('') == ''


# ── is_no_store helper ────────────────────────────────────────────────────────

def test_is_no_store_helper():
    assert is_no_store(NO_STORE) is True
    assert is_no_store(IMMUTABLE) is False
    assert is_no_store('') is False


# ── immutable: bibliotecas de terceiros com versão na URL (SEC-SHEETJS-1) ─────

def test_versioned_vendor_assets_are_immutable():
    for p in ('/vendor/sheetjs/0.20.3/xlsx.full.min.js', '/vendor/sheetjs/0.20.3/LICENSE',
              '/vendor/sheetjs/10.0.12/xlsx.full.min.js'):
        assert resolve_cache_control(p) == IMMUTABLE, p


def test_vendor_without_semver_or_with_traversal_is_not_immutable():
    # Sem versão X.Y.Z no caminho não há invalidação segura: continua a regra do legado.
    for p in ('/vendor/sheetjs/xlsx.full.min.js', '/vendor/sheetjs/latest/xlsx.full.min.js',
              '/vendor/sheetjs/0.20/xlsx.full.min.js', '/vendor/sheetjs/0.20.3/sub/xlsx.full.min.js',
              '/vendor/sheetjs/0.20.3/../../app.js', '/vendor/sheetjs/0.20.3/..', '/vendor/SheetJS/0.20.3/x.js',
              '/vendor/sheetjs/0.20.3/', '/js/vendor/sheetjs/0.20.3/xlsx.full.min.js'):
        assert resolve_cache_control(p) != IMMUTABLE, p
    assert resolve_cache_control('/vendor/sheetjs/latest/xlsx.full.min.js') == NO_STORE
    assert resolve_cache_control('/js/modules/purchases/integrations/supplier-import-loader.js') == NO_STORE


def test_versioned_vendor_error_is_never_immutable():
    # Um 404 (ex.: versão ainda não publicada) ou outro erro sob URL versionada não pode ficar
    # um ano em cache: seria servido no lugar do arquivo quando a versão fosse publicada.
    for status in (404, 403, 500, 301):
        assert resolve_cache_control('/vendor/sheetjs/9.9.9/xlsx.full.min.js', status) == NO_STORE, status
    assert resolve_cache_control('/vendor/sheetjs/0.20.3/xlsx.full.min.js', 200) == IMMUTABLE
    # O status não altera as demais regras (comportamento anterior preservado).
    assert resolve_cache_control('/app/main.dart.js', 404) == IMMUTABLE
    assert resolve_cache_control('/app.js', 200) == NO_STORE
    assert resolve_cache_control('/images/logo.png', 404) == ''
