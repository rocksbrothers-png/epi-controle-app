"""SEC-SHEETJS-1 — SheetJS oficial hospedado localmente, com SRI.

O arquivo de terceiros em static/vendor/sheetjs/<versão>/ tem de ser exatamente o artefato oficial
registrado em PROVENANCE.md, e o carregador tem de pedir essa URL com essa integridade. Qualquer
troca de bytes, de versão ou de hash sem que os três acompanhem reprova aqui.
"""
import base64
import hashlib
import re
import subprocess
from pathlib import Path

from core import csp

ROOT = Path(__file__).resolve().parent.parent
VENDOR = ROOT / 'static' / 'vendor' / 'sheetjs'
LOADER = ROOT / 'static' / 'js' / 'modules' / 'purchases' / 'integrations' / 'supplier-import-loader.js'

# O artefato verificado (CDN oficial, pacote do CDN e tag v0.20.3 do git oficial, idênticos).
VERSION = '0.20.3'
SHA256 = 'cc015130aa8521e7f088f88898eba949ccdcbfb38df0bd129b44b7273c3a6f41'
SRI = 'sha384-EnyY0/GSHQGSxSgMwaIPzSESbqoOLSexfnSMN2AP+39Ckmn92stwABZynq1JyzdT'
SIZE = 951904
LICENSE_SHA256 = '4d2a38ac35cda06a555c84074a819d413339cd3691b822cae50f8f322fe01f64'


def _artifact():
    return (VENDOR / VERSION / 'xlsx.full.min.js').read_bytes()


def _sri(data):
    return 'sha384-' + base64.b64encode(hashlib.sha384(data).digest()).decode('ascii')


def _loader_constants():
    code = LOADER.read_text(encoding='utf-8')
    url = re.search(r"const SHEETJS_URL = '([^']+)';", code)
    sri = re.search(r"const SHEETJS_INTEGRITY = '([^']+)';", code)
    assert url and sri, 'carregador sem SHEETJS_URL/SHEETJS_INTEGRITY'
    return code, url.group(1), sri.group(1)


def test_pasta_vendor_so_tem_o_sheetjs_fixado():
    # Outros scanners (ex.: test_i18n_backend_errors_coverage) pulam static/vendor/ por ser código de
    # terceiros: a pasta não pode receber nada além do artefato verificado.
    files = sorted(p.relative_to(VENDOR.parent).as_posix() for p in VENDOR.parent.rglob('*') if p.is_file())
    assert files == [f'sheetjs/{VERSION}/LICENSE', f'sheetjs/{VERSION}/PROVENANCE.md', f'sheetjs/{VERSION}/xlsx.full.min.js'], files


def test_uma_unica_versao_vendorizada():
    versions = sorted(p.name for p in VENDOR.iterdir() if p.is_dir())
    assert versions == [VERSION], versions
    assert sorted(p.name for p in (VENDOR / VERSION).iterdir()) == ['LICENSE', 'PROVENANCE.md', 'xlsx.full.min.js']


def test_artefato_e_o_oficial_verificado():
    data = _artifact()
    assert len(data) == SIZE
    assert hashlib.sha256(data).hexdigest() == SHA256
    assert _sri(data) == SRI
    assert data.startswith(b'/*! xlsx.js (C) 2013-present SheetJS')
    assert f'version="{VERSION}"'.encode() in data


def test_licenca_oficial_apache_2():
    data = (VENDOR / VERSION / 'LICENSE').read_bytes()
    assert hashlib.sha256(data).hexdigest() == LICENSE_SHA256
    assert b'Apache License' in data and b'Version 2.0, January 2004' in data


def test_procedencia_registra_os_mesmos_hashes():
    text = (VENDOR / VERSION / 'PROVENANCE.md').read_text(encoding='utf-8')
    for value in (SHA256, SRI, LICENSE_SHA256, str(SIZE), f'https://cdn.sheetjs.com/xlsx-{VERSION}/package/dist/xlsx.full.min.js',
                  f'v{VERSION}', '8a7cfd47bde8258c0d91df6a737bf0136699cdf8', 'CVE-2023-30533', 'CVE-2024-22363'):
        assert value in text, value


def test_carregador_pede_a_url_local_versionada_com_a_sri_do_arquivo():
    code, url, sri = _loader_constants()
    assert url == f'/vendor/sheetjs/{VERSION}/xlsx.full.min.js'
    assert (ROOT / 'static' / url.lstrip('/')).is_file()
    assert sri == _sri(_artifact())
    assert 's.integrity = SHEETJS_INTEGRITY;' in code and 's.src = SHEETJS_URL;' in code
    # Nenhuma origem de terceiros sobra no carregador.
    assert 'https://' not in re.sub(r'^\s*//.*$', '', code, flags=re.M)


def test_csp_sem_origem_de_terceiros_para_o_sheetjs():
    joined = ' '.join(csp.SPA_EXTERNAL_SCRIPTS)
    assert 'xlsx' not in joined and 'sheetjs' not in joined.lower() and 'jsdelivr' not in joined
    for mode in (csp.ENFORCE, csp.REPORT_ONLY):
        _, value = csp.policy_for_path('/', mode=mode)
        script_src = next(d for d in value.split('; ') if d.startswith('script-src '))
        assert 'jsdelivr' not in script_src and 'xlsx' not in script_src, script_src
        assert "'self'" in script_src.split()


def test_git_nao_normaliza_os_bytes_do_arquivo_de_terceiros():
    out = subprocess.run(['git', 'check-attr', 'text', '--', f'static/vendor/sheetjs/{VERSION}/xlsx.full.min.js',
                          f'static/vendor/sheetjs/{VERSION}/LICENSE'],
                         cwd=ROOT, capture_output=True, text=True, check=True).stdout
    assert out.count('text: unset') == 2, out


def test_cabecalhos_http_reais_do_artefato_versionado():
    # Pelo servidor real (app.EpiHandler), não só pela função pura: o arquivo versionado sai com os
    # bytes verificados e cache imutável; erro sob URL versionada, caminho sem versão, travessia,
    # HTML, JS do legado e API continuam sem cache imutável.
    import http.client
    import threading
    from http.server import ThreadingHTTPServer

    import app
    from core.http_cache import IMMUTABLE, NO_STORE

    server = ThreadingHTTPServer(('127.0.0.1', 0), app.EpiHandler)
    threading.Thread(target=server.serve_forever, daemon=True).start()

    def get(path):
        conn = http.client.HTTPConnection('127.0.0.1', server.server_port, timeout=20)
        try:
            conn.request('GET', path)
            res = conn.getresponse()
            return res.status, res.getheader('Cache-Control'), res.read()
        finally:
            conn.close()

    try:
        status, cache, body = get(f'/vendor/sheetjs/{VERSION}/xlsx.full.min.js')
        assert (status, cache) == (200, IMMUTABLE)
        assert hashlib.sha256(body).hexdigest() == SHA256 and _sri(body) == SRI
        for path in ('/vendor/sheetjs/9.9.9/xlsx.full.min.js', '/vendor/sheetjs/latest/xlsx.full.min.js',
                     f'/vendor/sheetjs/{VERSION}/../../app.js'):
            status, cache, _ = get(path)
            assert status == 404 and cache == NO_STORE, (path, status, cache)
        for path in ('/index.html', '/app.js', '/js/modules/purchases/integrations/supplier-import-loader.js'):
            status, cache, _ = get(path)
            assert status == 200 and cache == NO_STORE, (path, status, cache)
        status, cache, _ = get('/api/authorized-suppliers')
        assert cache == NO_STORE, (status, cache)
    finally:
        server.shutdown()
        server.server_close()
