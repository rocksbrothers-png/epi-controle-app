"""UBX Fornecedores F1 — Chromium: SPA real + API sintética interceptada; nunca abre banco.

Equivalência, no navegador real e nos 5 idiomas, da importação de fornecedores
(importSuppliersCSV no app.js, com _parseSuppliersRows e _loadSheetJS extraídos para
modules/purchases/business/supplier-import-rules.js e
modules/purchases/integrations/supplier-import-loader.js) com o comportamento de ANTES
da F1.

O "antes" é uma referência gravada (static/js/test/fixtures/ubx-supplier-import-browser.json),
produzida rodando ESTE MESMO roteiro contra o static/ da main anterior à F1
(`--record --static <worktree da main>/static`). Para cada idioma, pelo campo de
arquivo real da aba Fornecedores (#compras-suppliers-csv) e com a API sintética:

1. CSV com ';', BOM, linhas vazias, aspas e cabeçalhos em português;
2. CSV com ',' e cabeçalhos em inglês, valores com espaços e numéricos;
3. CSV só com cabeçalho (arquivo vazio) e CSV sem coluna de nome (nenhuma linha válida);
4. XLS (BIFF8) e XLSX REAIS (scripts/browser/fixtures/supplier-import/), lidos pelo SheetJS
   0.20.3 oficial de verdade, com cabeçalhos alternativos, traduzidos, números, booleano,
   linhas vazias, marcação e uma segunda planilha que não é lida;
5. XLS com falha ao carregar o script (mensagem traduzida);
6. sem arquivo selecionado e erro do servidor no upload.

SEC-SHEETJS-1: nada de stub. Na branch, o arquivo é o de static/vendor/sheetjs/<versão>/,
servido pelo servidor estático e verificado pelo navegador pela SRI do carregador. Ao gravar a
referência contra a main anterior (que ainda pede o CDN sem versão), a URL do CDN recebe os
MESMOS bytes oficiais desse arquivo: a referência e a comparação leem as planilhas com a mesma
biblioteca, e a única diferença medida é a troca do carregador (origem + integridade).

Cenário `sri-negativo` (só na comparação): com 1 byte do arquivo adulterado, o navegador não
executa o script, a importação mostra a mensagem traduzida de falha de carga e nada é enviado;
o controle com o arquivo íntegro importa normalmente.

Registra o corpo enviado a POST /api/authorized-suppliers/upload, o feedback mostrado e
os scripts do SheetJS injetados, e compara com a referência. Exige nenhum erro de
página e nenhuma marcação executada.

python scripts/browser/ubx_supplier_import.py --output /tmp/ubx-supplier-import
python scripts/browser/ubx_supplier_import.py --record --static /caminho/da/main/static
CHROMIUM_EXECUTABLE=/usr/bin/chromium seleciona um navegador já instalado.
"""
import argparse
import json
import os
import sys
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fix_colab_terc as base
import i18n_commercial as commercial

ROOT = base.ROOT
LOCALES = base.LOCALES
GOLDEN = ROOT / 'static/js/test/fixtures/ubx-supplier-import-browser.json'
FIXED_NOW = '2026-11-23T12:00:00'
LEGACY_CDN = 'https://cdn.jsdelivr.net/npm/xlsx/dist/xlsx.full.min.js'
SHEETJS_DIRS = sorted(p for p in (ROOT / 'static/vendor/sheetjs').iterdir() if p.is_dir())
assert len(SHEETJS_DIRS) == 1, f'esperada uma única versão vendorizada do SheetJS: {SHEETJS_DIRS}'
SHEETJS_FILE = SHEETJS_DIRS[0] / 'xlsx.full.min.js'
SHEETJS_URL = '/' + SHEETJS_FILE.relative_to(ROOT / 'static').as_posix()
SHEETS = Path(__file__).resolve().parent / 'fixtures' / 'supplier-import'
XLS_MIME = 'application/vnd.ms-excel'
XLSX_MIME = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
LOAD_ERROR_KEY = 'ui.app.nao_foi_possivel_carregar_suporte_a_xls_verifique_sua_conexao_a34fe1'
LOAD_ERROR_DEFAULT = 'Não foi possível carregar suporte a XLS. Verifique sua conexão.'
XSS = '<img src=x onerror=window.__xss=(window.__xss||0)+1>'
CSV_PT = '﻿Nome;CNPJ;Contato\r\n"Fornecedor A";12.345.678/0001-90;a@x.test\r\n\r\n  Fornecedor B ; 98765432000110 ;  b@x.test \r\n;123;sem@nome\r\nSó nome\r\n' + XSS + ';1;x\r\n'
CSV_EN = 'name,cnpj,email\nSupplier One,1,one@x.test\n   \nSupplier Two,,\n0,0,0\n"Quoted, comma",2,q@x.test\n'
CSV_EMPTY = 'Nome;CNPJ;Contato\r\n\r\n   \r\n'
CSV_NO_NAME = 'empresa,documento\nAcme,1\nBeta,2\n'
SNAPSHOT = """() => ({
  feedback: document.getElementById('compras-suppliers-csv-feedback')?.textContent ?? null,
  scripts: [...document.querySelectorAll('script')].map((s) => s.src).filter((src) => src.includes('xlsx')).length,
  xlsxVersion: (window.XLSX && window.XLSX.version) || null,
  xss: window.__xss || 0
})"""


# O SheetJS real declara `var XLSX` no escopo global: a propriedade não é configurável e `delete`
# não a remove. "Descarregar" para forçar nova carga é atribuir undefined (o carregador só pula a
# carga quando window.XLSX é verdadeiro) — vale igual para a main e para a branch.
def run_import(f, uploads, name, content, mime):
    page = f.page
    uploads.clear()
    page.evaluate("() => { const fb = document.getElementById('compras-suppliers-csv-feedback'); if (fb) fb.textContent = ''; }")
    if name is None:
        page.set_input_files('#compras-suppliers-csv', [])
    else:
        data = content if isinstance(content, bytes) else content.encode('utf-8')
        page.set_input_files('#compras-suppliers-csv', files=[{'name': name, 'mimeType': mime, 'buffer': data}])
    page.evaluate('async () => { await globalThis.importSuppliersCSV(); }')
    page.wait_for_timeout(150)
    snap = page.evaluate(SNAPSHOT)
    snap['uploads'] = [json.loads(json.dumps(body)) for body in uploads]
    return snap


def actions(f):
    page = f.page
    uploads = []
    state = {'upload_status': 200, 'cdn': 'ok'}

    def upload(route):
        body = json.loads(route.request.post_data or '{}')
        body.pop('actor_user_id', None)
        uploads.append(body)
        if state['upload_status'] != 200:
            return route.fulfill(status=state['upload_status'], json={'error': 'Falha QA no upload.'})
        return route.fulfill(json={'inserted': len(body.get('rows') or []), 'updated': 1})

    def sheetjs(route):
        # Falha de rede simulada; senão o arquivo oficial: o servidor estático o entrega na URL
        # local, e a URL antiga do CDN (só pedida pela main, ao gravar) recebe os mesmos bytes.
        if state['cdn'] == 'fail':
            return route.abort()
        if route.request.url == LEGACY_CDN:
            return route.fulfill(status=200, content_type='application/javascript', body=SHEETJS_FILE.read_bytes())
        return route.continue_()

    page.route('**/api/authorized-suppliers/upload', upload)
    page.route('**/api/authorized-suppliers', lambda route: route.fulfill(json={'items': []}))
    page.route('**/xlsx.full.min.js', sheetjs)
    page.evaluate('async()=>{await loadBootstrap()}')
    steps = []
    steps.append({'label': 'sem arquivo', 'result': run_import(f, uploads, None, None, None)})
    steps.append({'label': 'csv pt ;', 'result': run_import(f, uploads, 'fornecedores.csv', CSV_PT, 'text/csv')})
    steps.append({'label': 'csv en ,', 'result': run_import(f, uploads, 'suppliers.CSV', CSV_EN, 'text/csv')})
    steps.append({'label': 'csv vazio', 'result': run_import(f, uploads, 'vazio.csv', CSV_EMPTY, 'text/csv')})
    steps.append({'label': 'csv sem nome', 'result': run_import(f, uploads, 'sem-nome.csv', CSV_NO_NAME, 'text/csv')})
    state['cdn'] = 'fail'
    page.evaluate('() => { window.XLSX = undefined; }')
    steps.append({'label': 'xls sem CDN', 'result': run_import(f, uploads, 'planilha.xls', (SHEETS / 'fornecedores.xls').read_bytes(), XLS_MIME)})
    state['cdn'] = 'ok'
    page.evaluate('() => { window.XLSX = undefined; }')
    steps.append({'label': 'xlsx', 'result': run_import(f, uploads, 'planilha.xlsx', (SHEETS / 'fornecedores.xlsx').read_bytes(), XLSX_MIME)})
    steps.append({'label': 'xls (SheetJS já carregado)', 'result': run_import(f, uploads, 'outra.xls', (SHEETS / 'fornecedores.xls').read_bytes(), XLS_MIME)})
    state['upload_status'] = 500
    steps.append({'label': 'upload com erro', 'result': run_import(f, uploads, 'erro.csv', CSV_EN, 'text/csv')})
    state['upload_status'] = 200
    other = 'fr-FR' if f.locale != 'fr-FR' else 'nb-NO'
    # Documento novo antes da falha de carga: no mesmo documento o Chromium reaproveita o script
    # já obtido para outro <script> com a mesma URL (sem ir à rede), então a falha simulada não
    # seria exercida. Na página real, depois que o SheetJS rodou, window.XLSX continua definido.
    f.open()
    page.evaluate('async()=>{await loadBootstrap()}')
    page.evaluate('(l)=>EpiI18n.setLang(l,{persist:false})', other)
    page.wait_for_function('(l)=>EpiI18n.lang===l', arg=other)
    state['cdn'] = 'fail'
    steps.append({'label': f'troca de idioma ({other}) xls sem CDN', 'result': run_import(f, uploads, 'p.xlsx', (SHEETS / 'fornecedores.xlsx').read_bytes(), 'application/octet-stream')})
    state['cdn'] = 'ok'
    steps.append({'label': f'troca de idioma ({other}) csv', 'result': run_import(f, uploads, 'f.csv', CSV_PT, 'text/csv')})
    return steps


def run_locale(origin, browser, locale):
    context = browser.new_context(viewport={'width': 1440, 'height': 1000}, service_workers='block', locale=locale)
    page = context.new_page()
    # Sem cache HTTP do navegador (como o "Disable cache" do DevTools): a URL local do SheetJS é
    # cacheável (immutable em produção), e a falha de rede simulada depois de uma carga
    # bem-sucedida precisa que o pedido chegue à rota. Vale igual na gravação e na comparação.
    context.new_cdp_session(page).send('Network.setCacheDisabled', {'cacheDisabled': True})
    page.clock.set_fixed_time(FIXED_NOW)
    page.set_default_timeout(8000)
    f = commercial.Fixture(page, origin, locale)
    try:
        f.open()
        steps = actions(f)
        assert not f.errors, f'page errors: {f.errors}'
        xss = page.evaluate('window.__xss || 0')
        assert xss == 0, f'marcação executada {xss} vez(es)'
        return {'steps': steps}
    finally:
        context.close()


def run_sri_negative(origin, browser, locale):
    """Arquivo adulterado (1 byte) é recusado pela SRI; o íntegro importa (controle)."""
    original = SHEETJS_FILE.read_bytes()
    tampered = bytearray(original)
    tampered[len(tampered) // 2] ^= 0x01
    outcome = {}
    for label, body in (('adulterado', bytes(tampered)), ('integro', original)):
        context = browser.new_context(viewport={'width': 1440, 'height': 1000}, service_workers='block', locale=locale)
        page = context.new_page()
        page.clock.set_fixed_time(FIXED_NOW)
        page.set_default_timeout(8000)
        console = []
        page.on('console', lambda msg: console.append(msg.text))
        f = commercial.Fixture(page, origin, locale)
        try:
            f.open()
            uploads = []
            served = []
            page.route('**/api/authorized-suppliers/upload', lambda route: (uploads.append(json.loads(route.request.post_data or '{}')),
                                                                           route.fulfill(json={'inserted': 1, 'updated': 0}))[1])
            page.route('**/api/authorized-suppliers', lambda route: route.fulfill(json={'items': []}))

            def serving(payload):
                def serve(route):
                    served.append(route.request.url)
                    return route.fulfill(status=200, content_type='application/javascript', body=payload)
                return serve

            page.route('**' + SHEETJS_URL, serving(body))
            page.evaluate('async()=>{await loadBootstrap()}')
            # A mensagem esperada é a que o próprio app produz no idioma ativo (mesma chave e texto padrão).
            expected = page.evaluate('(k) => tr(k, LOAD_ERROR_DEFAULT, {})'.replace('LOAD_ERROR_DEFAULT', json.dumps(LOAD_ERROR_DEFAULT)), LOAD_ERROR_KEY)
            snap = run_import(f, [], 'fornecedores.xlsx', (SHEETS / 'fornecedores.xlsx').read_bytes(), XLSX_MIME)
            integrity = page.evaluate(f"() => [...document.querySelectorAll('script')].filter(s => s.src.endsWith({json.dumps(SHEETJS_URL)})).map(s => s.integrity)")
            outcome[label] = {'expected': expected, 'feedback': snap['feedback'], 'xlsxVersion': snap['xlsxVersion'], 'uploads': len(uploads),
                              'served': len(served), 'integrity': integrity,
                              'sri_console': any('integrity' in line.lower() for line in console)}
            assert not f.errors, f'page errors: {f.errors}'
        finally:
            context.close()
    bad, good = outcome['adulterado'], outcome['integro']
    assert bad['served'] == 1 and good['served'] == 1, outcome
    assert bad['integrity'] and bad['integrity'] == good['integrity'] and bad['integrity'][0].startswith('sha384-'), outcome
    assert bad['xlsxVersion'] is None and bad['uploads'] == 0 and bad['feedback'] == bad['expected'] and bad['sri_console'], outcome
    assert good['xlsxVersion'] and good['uploads'] == 1 and good['feedback'] != good['expected'], outcome
    return outcome


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=Path('/tmp/ubx-supplier-import'))
    parser.add_argument('--locales', nargs='+', default=LOCALES)
    parser.add_argument('--static', type=Path, default=ROOT / 'static', help='pasta static/ servida (padrão: a desta branch)')
    parser.add_argument('--record', action='store_true', help='grava a referência a partir de --static em vez de comparar')
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    server = ThreadingHTTPServer(('127.0.0.1', 0), partial(base.QuietHandler, directory=str(args.static)))
    Thread(target=server.serve_forever, daemon=True).start()
    origin = f'http://127.0.0.1:{server.server_port}'
    golden = {} if args.record else json.loads(GOLDEN.read_text(encoding='utf-8'))
    results = []
    with sync_playwright() as playwright:
        options = {'headless': True, 'args': ['--no-sandbox']}
        if os.environ.get('CHROMIUM_EXECUTABLE'):
            options['executable_path'] = os.environ['CHROMIUM_EXECUTABLE']
        browser = playwright.chromium.launch(**options)
        for locale in args.locales:
            result = {'locale': locale, 'scenario': 'equivalence', 'status': 'passed'}
            try:
                observed = run_locale(origin, browser, locale)
                (args.output / f'{locale}-observed.json').write_text(json.dumps(observed, indent=1, ensure_ascii=False) + '\n')
                if args.record:
                    golden[locale] = observed
                else:
                    for i, (now, before) in enumerate(zip(observed['steps'], golden[locale]['steps'], strict=True)):
                        if now != before:
                            raise AssertionError(f'passo {i} ({now["label"]}) difere da referência: '
                                                 f'atual {json.dumps(now, ensure_ascii=False)[:700]} '
                                                 f'antes {json.dumps(before, ensure_ascii=False)[:700]}')
                result.update(steps=len(observed['steps']))
                if not args.record:
                    result['sri_negative'] = run_sri_negative(origin, browser, locale)
            except Exception as error:  # noqa: BLE001 — registra a falha do cenário e segue
                result.update(status='failed', error=str(error))
            results.append(result)
            print(f"{locale} equivalence: {result['status']} {result.get('error', '')[:900]}", flush=True)
            if 'sri_negative' in result:
                print(f"{locale} sri-negativo: passed {json.dumps(result['sri_negative'], ensure_ascii=False)[:400]}", flush=True)
        browser.close()
    server.shutdown()
    if args.record and all(r['status'] == 'passed' for r in results):
        GOLDEN.write_text(json.dumps(golden, indent=1, ensure_ascii=False) + '\n', encoding='utf-8')
    (args.output / 'results.json').write_text(json.dumps(results, indent=2, ensure_ascii=False) + '\n')
    return int(any(result['status'] != 'passed' for result in results))


if __name__ == '__main__':
    raise SystemExit(main())
