'use strict';
// UBX Fornecedores F1 — caracterização da importação de fornecedores.
//
// _parseSuppliersRows (modules/purchases/business/supplier-import-rules.js) e _loadSheetJS
// (modules/purchases/integrations/supplier-import-loader.js) rodam num contexto isolado com
// o motor de tradução REAL de static/i18n.js e os cinco catálogos (pt-BR de fallback). Só o
// que é do navegador é simulado: window/document (createElement, head.appendChild) e a
// chegada do script do SheetJS (onload/onerror disparados pelo teste).
//
// A referência "antes" é a cópia literal do app.js (fixtures/app-before-ubx-suppliers-f1.js.txt);
// a "atual" é o que a página carrega hoje (os módulos, ou o próprio app.js enquanto a
// extração não existe). Cada entrada roda nas duas e o resultado (valor, exceção, scripts
// injetados, mensagens) tem de ser idêntico nos cinco idiomas, com catálogos vazios, idioma
// não suportado e sem o motor de idioma.
//
// SEC-SHEETJS-1: a única diferença DECLARADA entre a cópia literal e o carregador atual é a
// origem do script: a URL do CDN sem versão vira a URL local versionada e o <script> passa a
// levar a integridade SHA-384 do arquivo. Ambas são derivadas aqui do próprio arquivo em
// static/vendor/sheetjs/<versão>/ (não do carregador), então trocar URL, versão ou hash no
// carregador sem o arquivo acompanhar é divergência.
const crypto = require('crypto');
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const STATIC = path.resolve(__dirname, '..', '..');
const LOCALES = ['pt-BR', 'en-GB', 'es-ES', 'fr-FR', 'nb-NO'];
const read = (rel) => fs.readFileSync(path.join(STATIC, rel), 'utf8');
const exists = (rel) => fs.existsSync(path.join(STATIC, rel));
const CATALOGS = Object.fromEntries(LOCALES.map((l) => [l, JSON.parse(read(`i18n/${l}.json`))]));
const FIXTURE = 'js/test/fixtures/app-before-ubx-suppliers-f1.js.txt';
const RULES = 'js/modules/purchases/business/supplier-import-rules.js';
const LOADER = 'js/modules/purchases/integrations/supplier-import-loader.js';
const VARIANTS = [...LOCALES, 'xx-XX', 'vazio', null];
const LEGACY_SHEETJS_URL = 'https://cdn.jsdelivr.net/npm/xlsx/dist/xlsx.full.min.js';

// URL e SRI esperadas, a partir do arquivo de terceiros versionado (uma única versão).
function vendoredSheetJS() {
  const dir = path.join(STATIC, 'vendor', 'sheetjs');
  const versions = fs.readdirSync(dir, { withFileTypes: true }).filter((e) => e.isDirectory()).map((e) => e.name);
  if (versions.length !== 1) { throw new Error('esperada uma única versão vendorizada do SheetJS: ' + versions.join(', ')); }
  const rel = `vendor/sheetjs/${versions[0]}/xlsx.full.min.js`;
  const sri = 'sha384-' + crypto.createHash('sha384').update(fs.readFileSync(path.join(STATIC, rel))).digest('base64');
  return { url: '/' + rel, sri };
}

// Aplica à observação "antes" só a troca declarada: URL do CDN -> URL local e, no <script> criado
// com essa URL, integridade '' (padrão do elemento) -> SRI do arquivo. Conta quantas trocou.
function declared(value, expected, counter) {
  if (value === LEGACY_SHEETJS_URL) { counter.url += 1; return expected.url; }
  if (!Array.isArray(value)) { return value; }
  const out = value.map((v) => declared(v, expected, counter));
  if (out[0] === 'script' && out[1] === expected.url && out[2] === '') { counter.sri += 1; out[2] = expected.sri; }
  return out;
}

function balanced(source, start) {
  let depth = 0;
  for (let i = source.indexOf('{', start); i < source.length; i += 1) {
    if (source[i] === '{') { depth += 1; }
    if (source[i] === '}') { depth -= 1; if (depth === 0) { return i + 1; } }
  }
  throw new Error('bloco sem fim');
}

function extractFunction(source, name) {
  const match = new RegExp(`^[ \\t]*(?:async\\s+)?function ${name}\\(`, 'm').exec(source);
  if (!match) { throw new Error(`função ${name} não encontrada`); }
  return source.slice(match.index, balanced(source, source.indexOf(') {', match.index) + 2));
}

// Valores de outro contexto vm têm outros protótipos: normaliza para o realm do Node.
function norm(value) {
  if (Array.isArray(value)) { return Array.from(value, norm); }
  if (value === undefined) { return ['undefined']; }
  if (typeof value === 'function') { return ['function', value.name]; }
  if (typeof value === 'number' && Number.isNaN(value)) { return ['NaN']; }
  if (value && typeof value === 'object') { return ['object', Object.keys(value).map((k) => [k, norm(value[k])])]; }
  return value;
}

function buildContext(lang, impl, mutation) {
  const env = { appended: [], created: 0 };
  const ctx = { JSON, Number, String, Object, Array, Promise, Symbol, Error, TypeError, Math, isNaN };
  ctx.globalThis = ctx;
  ctx.window = ctx;
  ctx.document = {
    head: { appendChild(node) { env.appended.push(node); return node; } },
    createElement(tag) { env.created += 1; return { tag, src: '', integrity: '', onload: null, onerror: null }; }
  };
  vm.createContext(ctx);
  if (lang !== null) {
    ctx.__CATALOGS__ = lang === 'vazio' ? Object.fromEntries(LOCALES.map((l) => [l, {}])) : CATALOGS;
    const i18n = read('i18n.js');
    vm.runInContext([
      "const FALLBACK = 'pt-BR'; const _pluralCount = Symbol('numeric plural count');",
      `let _lang = ${JSON.stringify(LOCALES.includes(lang) ? lang : 'pt-BR')};`,
      "let _active = __CATALOGS__[_lang]; let _fallback = __CATALOGS__['pt-BR'];",
      ...['_resolve', '_interpolate', '_message', 't', 'trEpi'].map((n) => extractFunction(i18n, n)),
      'var tr = trEpi;'
    ].join('\n'), ctx);
  }
  let api;
  const wrap = (src) => {
    vm.runInContext(`globalThis.__API__ = (function () {\n${src}\nreturn { _loadSheetJS, _parseSuppliersRows };\n})();`, ctx);
    return ctx.__API__;
  };
  if (impl === 'before') {
    api = wrap(read(FIXTURE));
  } else if (!(exists(RULES) && exists(LOADER))) {
    const app = read('app.js');
    api = wrap(['_loadSheetJS', '_parseSuppliersRows'].map((n) => extractFunction(app, n)).join('\n'));
  } else {
    let rules = read(RULES); let loader = read(LOADER);
    if (mutation) {
      const [file, from, to] = mutation;
      const target = file === 'rules' ? rules : loader;
      if (!target.includes(from)) { throw new Error('mutação sem alvo: ' + from); }
      if (file === 'rules') { rules = rules.replace(from, to); } else { loader = loader.replace(from, to); }
    }
    vm.runInContext(rules, ctx);
    vm.runInContext(loader, ctx);
    // Mesmas dependências que importSuppliersCSV (app.js) injeta, avaliadas no mesmo contexto:
    // o tradutor só é consultado onde o original o chamava (rótulo "Nome" por linha, mensagem
    // de erro só no onerror), então inclusive a ausência do motor de idioma se comporta igual.
    vm.runInContext([
      'globalThis.__API__ = {',
      "  _parseSuppliersRows: (rows) => globalThis.__EPI_SUPPLIER_IMPORT_RULES__._parseSuppliersRows(rows, () => tr('signature.name', 'Nome', {})),",
      '  _loadSheetJS: () => globalThis.__EPI_SUPPLIER_IMPORT_LOADER__._loadSheetJS({',
      '    win: window,',
      '    doc: document,',
      "    errorMessage: () => tr('ui.app.nao_foi_possivel_carregar_suporte_a_xls_verifique_sua_conexao_a34fe1', 'Não foi possível carregar suporte a XLS. Verifique sua conexão.', {}),",
      '  })',
      '};'
    ].join('\n'), ctx);
    api = ctx.__API__;
  }
  return { ctx, env, api };
}

const settle = (fn) => { try { return ['ok', norm(fn())]; } catch (error) { return ['threw', error.name, error.message]; } };

// Linhas como o app.js as entrega: CSV (cabeçalhos minúsculos, valores string) e XLS
// (sheet_to_json com defval '', cabeçalhos como vieram, valores numéricos/booleanos).
function rowSets() {
  const translated = ['Nome', 'Name', 'Nombre', 'Nom', 'Navn', 'NAVN', 'nombre'];
  const sets = [
    [],
    [{ nome: 'Fornecedor A', cnpj: '12.345.678/0001-90', contato: 'a@x.test' }],
    [{ name: 'Supplier B', CNPJ: '98765432000110', email: 'b@x.test' }],
    [{ Name: '  Espaços  ', Email: '  e@x.test ', cnpj: '  1  ' }],
    [{ NOME: 'Maiúsculo', CNPJ: '' }, { Nome: 'Capitalizado' }],
    [{ nome: '' }, { nome: '   ' }, {}, { cnpj: '1', email: 'x' }],
    [{ nome: 0 }, { nome: 123 }, { nome: 12345678000199, cnpj: 12345678000199 }, { nome: true }, { nome: false }],
    [{ nome: null }, { nome: undefined, name: 'Fallback' }, { nome: 'Obj', cnpj: { a: 1 } }, { nome: ['x', 'y'] }],
    [{ contact_name: 'Contato', nome: 'C' }, { contact_email: 'ce@x.test', nome: 'D' }, { Email: 'E@x', nome: 'E' }],
    [{ 'nome ': 'chave com espaço' }, { NoMe: 'misto' }, { Cnpj: '2', nome: 'F' }, { CONTATO: 'up', nome: 'G' }],
    [{ nome: 'Ordem', name: 'segundo', Name: 'terceiro', cnpj: 'c1', CNPJ: 'c2', contato: 'p1', email: 'p2' }],
    [{ nome: '<b>x</b>', cnpj: '"aspas"', email: "o'neil@x" }, { nome: 'Olá ção' }],
    [{ toString: 'x', nome: 'proto' }, { constructor: 'y', name: 'proto2' }],
    translated.map((h, i) => ({ [h]: `Traduzido ${i}` })),
    // Linhas como o caminho CSV monta (cabeçalhos já em minúsculas, colunas faltando viram '').
    [{ nome: 'CSV 1', cnpj: '', contato: '' }, { nome: '', cnpj: '3', contato: 'z' }],
    // sheet_to_json com defval: '' e números.
    [{ Nome: 'XLS', CNPJ: 11222333000181, Email: '' }, { Nome: '', CNPJ: '', Email: '' }]
  ];
  return sets;
}
const BAD_INPUTS = [null, undefined, 'texto', 42, {}, [null], [undefined], [1, 'a']];

function observeParse(api) {
  const out = rowSets().map((rows) => settle(() => api._parseSuppliersRows(rows)));
  out.push(...BAD_INPUTS.map((input) => settle(() => api._parseSuppliersRows(input))));
  out.push(settle(() => api._parseSuppliersRows()));
  return out;
}

// Resultado de uma Promise; 'pending' quando nada a resolve (p. ex. onerror que lança antes de rejeitar).
async function settleAsync(promise) {
  const PENDING = Symbol('pending');
  try {
    const value = await Promise.race([promise, new Promise((r) => setTimeout(() => r(PENDING), 5))]);
    return value === PENDING ? ['pending'] : ['resolved', norm(value)];
  } catch (error) { return ['rejected', error?.name, error?.message]; }
}

// Dispara onload/onerror como o navegador faria; registra se o handler lançou.
function fire(node, event, arg) {
  try { node[event](arg); return ['ok']; } catch (error) { return ['threw', error.name, error.message]; }
}

const MARK = { id: 'XLSX-STUB', utils: {} };

async function observeLoader(lang, impl, mutation) {
  const out = [];
  // 1. SheetJS já carregado: devolve o mesmo objeto sem injetar script.
  {
    const { ctx, env, api } = buildContext(lang, impl, mutation);
    ctx.XLSX = MARK;
    const r = await settleAsync(api._loadSheetJS());
    out.push(['preloaded', r, env.created, env.appended.length]);
  }
  // 2. Valores "falsos" em window.XLSX não contam como carregado.
  for (const falsy of [0, '', null, false]) {
    const { ctx, env, api } = buildContext(lang, impl, mutation);
    ctx.XLSX = falsy;
    const p = api._loadSheetJS();
    const node = env.appended[0];
    ctx.XLSX = MARK; const fired = fire(node, 'onload');
    out.push(['falsy', String(falsy), fired, await settleAsync(p), env.appended.map((n) => [n.tag, n.src, n.integrity])]);
  }
  // 3. Carga com sucesso: script injetado com a URL, resolve com window.XLSX.
  {
    const { ctx, env, api } = buildContext(lang, impl, mutation);
    const p = api._loadSheetJS();
    const node = env.appended[0];
    out.push(['before-load', env.created, env.appended.map((n) => [n.tag, n.src, n.integrity, typeof n.onload, typeof n.onerror])]);
    ctx.XLSX = MARK; const fired = fire(node, 'onload');
    out.push(['loaded', fired, await settleAsync(p)]);
  }
  // 4. Script carregado mas sem window.XLSX: resolve undefined.
  {
    const { env, api } = buildContext(lang, impl, mutation);
    const p = api._loadSheetJS();
    const fired = fire(env.appended[0], 'onload');
    out.push(['loaded-empty', fired, await settleAsync(p)]);
  }
  // 5. Falha de rede: rejeita com a mensagem traduzida.
  {
    const { env, api } = buildContext(lang, impl, mutation);
    const p = api._loadSheetJS();
    const fired = fire(env.appended[0], 'onerror', new Error('rede'));
    out.push(['error', fired, await settleAsync(p)]);
  }
  // 6. Duas chamadas antes de carregar: dois scripts (sem deduplicação), ambas resolvem.
  {
    const { ctx, env, api } = buildContext(lang, impl, mutation);
    const p1 = api._loadSheetJS(); const p2 = api._loadSheetJS();
    ctx.XLSX = MARK; const fired = env.appended.map((n) => fire(n, 'onload'));
    out.push(['concurrent', env.appended.length, fired, await settleAsync(p1), await settleAsync(p2)]);
  }
  // 7. Sem document.head: a exceção acontece dentro da Promise (rejeita).
  {
    const { ctx, api } = buildContext(lang, impl, mutation);
    ctx.document.head = null;
    out.push(['no-head', await settleAsync(api._loadSheetJS())]);
  }
  return out;
}

async function observe(lang, impl, mutation) {
  const { api } = buildContext(lang, impl, mutation);
  return { parse: observeParse(api), loader: await observeLoader(lang, impl, mutation) };
}

// Compara "antes" × "atual" em todas as variantes; devolve [observações, resultados].
async function compareAll(mutation) {
  const assert = require('assert');
  let observations = 0; let results = 0;
  const expected = vendoredSheetJS();
  const counter = { url: 0, sri: 0 };
  const leaves = (v) => (Array.isArray(v) && ['ok', 'threw', 'resolved', 'rejected', 'pending'].includes(v[0]) ? 1 : Array.isArray(v) ? v.reduce((n, x) => n + leaves(x), 0) : 0);
  for (const lang of VARIANTS) {
    const literal = await observe(lang, 'before');
    const before = { parse: literal.parse, loader: declared(literal.loader, expected, counter) };
    const now = await observe(lang, 'current', mutation);
    for (const part of ['parse', 'loader']) {
      assert.strictEqual(now[part].length, before[part].length, `${lang}/${part}: quantidade`);
      for (let i = 0; i < before[part].length; i += 1) {
        assert.deepStrictEqual(now[part][i], before[part][i], `${lang}/${part}: observação ${i} difere`);
        observations += 1; results += leaves(norm(before[part][i]));
      }
    }
  }
  // A troca declarada não pode ser vazia: a cópia literal pede o CDN (5 scripts por variante).
  assert.strictEqual(counter.url, VARIANTS.length * 5, 'troca de URL declarada fora do esperado');
  assert.strictEqual(counter.sri, VARIANTS.length * 5, 'troca de integridade declarada fora do esperado');
  return [observations, results];
}

// appMutation = [de, para]: aplica a troca só em memória no app.js (usado pelas mutações).
function contracts(appMutation) {
  const assert = require('assert');
  if (!exists(RULES)) { return; }
  let app = read('app.js');
  if (appMutation) {
    if (!app.includes(appMutation[0])) { throw new Error('mutação sem alvo: ' + appMutation[0]); }
    app = app.replace(appMutation[0], appMutation[1]);
  }
  for (const name of ['_loadSheetJS', '_parseSuppliersRows']) {
    assert(!new RegExp(`^(async )?function ${name}\\(`, 'm').test(app), `${name} ainda declarada no app.js`);
  }
  // importSuppliersCSV continua no app.js: injeta as dependências e coordena a importação.
  // O adaptador do teste (acima) tem de ser exatamente o que o app.js faz.
  const body = extractFunction(app, 'importSuppliersCSV');
  const flat = body.replace(/\s+/g, ' ');
  const ERR = "tr('ui.app.nao_foi_possivel_carregar_suporte_a_xls_verifique_sua_conexao_a34fe1', 'Não foi possível carregar suporte a XLS. Verifique sua conexão.', {})";
  assert(flat.includes(`await globalThis.__EPI_SUPPLIER_IMPORT_LOADER__._loadSheetJS({ win: window, doc: document, errorMessage: () => ${ERR}, })`),
    'importSuppliersCSV deveria injetar win/doc/errorMessage no carregador');
  for (const v of ['data', 'objRows']) {
    assert(body.includes(`rows = globalThis.__EPI_SUPPLIER_IMPORT_RULES__._parseSuppliersRows(${v}, () => tr('signature.name', 'Nome', {}));`),
      `importSuppliersCSV deveria injetar o rótulo "Nome" no parser (${v})`);
  }
  // (montado por partes para o varredor de contrato de API não tomar o teste por chamada real)
  assert(body.includes(['api(', "'/api/authorized-suppliers/upload', { method: 'POST'"].join('')), 'contrato HTTP do upload preservado');
  assert(body.includes('loadAuthorizedSuppliers();'), 'recarga da lista preservada');
  // Módulos puros: sem tradutor, DOM, janela ou estado; dependências só por parâmetro.
  for (const rel of [RULES, LOADER]) {
    const code = read(rel).replace(/^\s*\/\/.*$/gm, '');
    for (const [re, what] of [[/(?<![\w$.])tr\s*\(/, 'tradutor'], [/\bdocument\b/, 'document'], [/\bwindow\b/, 'window'],
      [/\bstate\b|__EPI_APP_STATE__/, 'estado do app'], [/\bfetch\b|\bapi\s*\(/, 'HTTP'], [/localStorage|sessionStorage/, 'storage']]) {
      assert(!re.test(code), `${rel}: acesso direto a ${what}`);
    }
    const reads = code.match(/globalThis\.(\w+)/g) || [];
    for (const r of reads) { assert(/^globalThis\.__EPI_(MODULE_SUPPLIER_IMPORT_(RULES|LOADER)_LOADED|SUPPLIER_IMPORT_(RULES|LOADER))__$/.test(r), `${rel}: global inesperada ${r}`); }
  }
  // Sem globais novas: cada módulo publica só a flag de carga e o namespace congelado.
  const fresh = { globalThis: null }; fresh.globalThis = fresh; vm.createContext(fresh);
  vm.runInContext('globalThis.Object = Object;', fresh);
  const base = new Set(Object.keys(fresh));
  vm.runInContext(read(RULES), fresh); vm.runInContext(read(LOADER), fresh);
  assert.deepStrictEqual(Object.keys(fresh).filter((k) => !base.has(k)).sort(), [
    '__EPI_MODULE_SUPPLIER_IMPORT_LOADER_LOADED__', '__EPI_MODULE_SUPPLIER_IMPORT_RULES_LOADED__',
    '__EPI_SUPPLIER_IMPORT_LOADER__', '__EPI_SUPPLIER_IMPORT_RULES__'
  ], 'globais publicadas pelos módulos');
  // Os módulos não dependem um do outro nem de nada carregado depois (sem ciclos).
  assert(!/__EPI_SUPPLIER_IMPORT_LOADER__/.test(read(RULES)) && !/__EPI_SUPPLIER_IMPORT_RULES__/.test(read(LOADER)), 'dependência cruzada entre os módulos');
  const { ctx } = buildContext('pt-BR', 'current');
  for (const ns of ['__EPI_SUPPLIER_IMPORT_RULES__', '__EPI_SUPPLIER_IMPORT_LOADER__']) { assert(Object.isFrozen(ctx[ns]), `${ns} congelado`); }
  assert.deepStrictEqual(Object.keys(ctx.__EPI_SUPPLIER_IMPORT_RULES__), ['_parseSuppliersRows']);
  assert.deepStrictEqual(Object.keys(ctx.__EPI_SUPPLIER_IMPORT_LOADER__), ['_loadSheetJS']);
  // A global implícita _parseSuppliersRows (Annex B, sem chamadores fora do app.js) não é
  // republicada com outra assinatura; _loadSheetJS já era de bloco.
  assert.strictEqual(ctx._parseSuppliersRows, undefined, '_parseSuppliersRows não pode ser global com a nova assinatura');
  assert.strictEqual(ctx._loadSheetJS, undefined, '_loadSheetJS era de bloco: não pode virar global');
  // Carga idempotente: rodar o módulo de novo não substitui o namespace.
  const first = ctx.__EPI_SUPPLIER_IMPORT_RULES__; vm.runInContext(read(RULES), ctx);
  assert.strictEqual(ctx.__EPI_SUPPLIER_IMPORT_RULES__, first, 'segunda carga não pode trocar o namespace');
  const scripts = read('views/_scripts.html');
  const pos = (s) => { const i = scripts.indexOf(s); assert(i >= 0, `${s} ausente em _scripts.html`); return i; };
  assert(pos('/js/modules/purchases/business/supplier-import-rules.js') < pos('/app.js?'));
  assert(pos('/js/modules/purchases/integrations/supplier-import-loader.js') < pos('/app.js?'));
}

// Isolamento dinâmico: cada módulo roda num contexto em que toda global da página lança
// erro ao ser lida. A guarda UBX é estática (regex) e a camada integrations só proíbe
// document.*/innerHTML; um carregador que lesse window.XLSX direto passaria pela guarda e,
// como no harness window === contexto, também pela comparação. Aqui não passa.
// mutation = [arquivo, de, para], aplicada só em memória (usado pelas mutações).
const PAGE_GLOBALS = ['document', 'window', 'self', 'tr', 'trEpi', 'state', 'refs', 'api', 'fetch', 'XLSX',
  'EpiI18n', 'escapeHtml', 'esc', 'showToast', 'localStorage', 'sessionStorage', '__EPI_APP_STATE__'];

function poisonedContext() {
  const reads = [];
  const ctx = { Object, String, Array, Promise, Error, TypeError, JSON, Number, Symbol };
  ctx.globalThis = ctx;
  vm.createContext(ctx);
  // Definidos depois do createContext para valer como globais do contexto (antes, a leitura vira
  // ReferenceError sem passar pelo getter e a origem do acesso se perde).
  for (const name of PAGE_GLOBALS) {
    vm.runInContext(`Object.defineProperty(globalThis, ${JSON.stringify(name)}, { configurable: true, get() { globalThis.__poisonedRead__(${JSON.stringify(name)}); } });`, ctx);
  }
  ctx.__poisonedRead__ = (name) => { reads.push(name); throw new Error(`acesso proibido a ${name}`); };
  return { ctx, reads };
}

async function isolation(mutation) {
  const assert = require('assert');
  let rules = read(RULES); let loader = read(LOADER);
  if (mutation) {
    const [file, from, to] = mutation;
    const target = file === 'rules' ? rules : loader;
    if (!target.includes(from)) { throw new Error('mutação sem alvo: ' + from); }
    if (file === 'rules') { rules = rules.replace(from, to); } else { loader = loader.replace(from, to); }
  }
  const { ctx, reads } = poisonedContext();
  try {
    await isolatedScenarios(ctx, rules, loader);
  } catch (error) {
    if (reads.length) { assert.fail(`módulos leram globais da página: ${reads.join(', ')} (${error.message})`); }
    throw error;
  }
  assert.deepStrictEqual(reads, [], `módulos leram globais da página: ${reads.join(', ')}`);
  return PAGE_GLOBALS.length;
}

async function isolatedScenarios(ctx, rules, loader) {
  const assert = require('assert');
  vm.runInContext(rules, ctx);
  vm.runInContext(loader, ctx);
  let labelCalls = 0;
  const parse = ctx.__EPI_SUPPLIER_IMPORT_RULES__._parseSuppliersRows;
  const parsed = parse([{ nome: 'A', cnpj: '1' }, { Nome: 'Rótulo' }, { nome: '' }, {}], () => { labelCalls += 1; return 'Nome'; });
  assert.deepStrictEqual(JSON.parse(JSON.stringify(parsed)), [{ name: 'A', cnpj: '1', email: '' }, { name: 'Rótulo', cnpj: '', email: '' }],
    'parser isolado deveria funcionar só com o rótulo injetado');
  assert.strictEqual(labelCalls, 3, 'rótulo injetado deveria ser consultado só nas linhas sem nome/name/Name');
  // Carregador: dependências da página só pelos parâmetros.
  const load = ctx.__EPI_SUPPLIER_IMPORT_LOADER__._loadSheetJS;
  const lib = { read() {} };
  assert.strictEqual(await load({ win: { XLSX: lib }, doc: null, errorMessage: () => 'x' }), lib, 'atalho com XLSX injetado');
  const appended = [];
  const win = {};
  const doc = { createElement: (tag) => ({ tag }), head: { appendChild: (n) => appended.push(n) } };
  const ok = load({ win, doc, errorMessage: () => 'falhou' });
  win.XLSX = lib; appended[0].onload();
  assert.strictEqual(await ok, lib, 'onload deveria resolver com o XLSX da janela injetada');
  const bad = load({ win: {}, doc, errorMessage: () => 'mensagem injetada' });
  appended[1].onerror();
  await assert.rejects(bad, { message: 'mensagem injetada' });
  const url = loaderScriptUrl();
  assert.deepStrictEqual(appended.map((n) => [n.tag, n.src]), [['script', url], ['script', url]]);
}

// URL do SheetJS como o carregador real (arquivo em disco, nunca a cópia mutada) a declara:
// literal em `s.src = '...'` ou constante `const X = '...'` atribuída a `s.src`. O isolamento
// confere só que a URL vem do módulo, sem fixar qual é (a origem é decisão da SEC-SHEETJS-1).
function loaderScriptUrl() {
  const source = read(LOADER);
  const assigned = source.match(/\bs\.src\s*=\s*([^;]+);/);
  if (!assigned) { throw new Error('carregador sem atribuição a s.src'); }
  const expr = assigned[1].trim();
  const literal = expr.match(/^(['"])([^'"]+)\1$/);
  if (literal) { return literal[2]; }
  if (!/^[A-Za-z_$][\w$]*$/.test(expr)) { throw new Error('s.src com expressão não suportada: ' + expr); }
  const declared = source.match(new RegExp('\\bconst\\s+' + expr + '\\s*=\\s*([\'"])([^\'"]+)\\1\\s*;'));
  if (!declared) { throw new Error('constante da URL não encontrada: ' + expr); }
  return declared[2];
}

module.exports = function register({ testAsync, test }) {
  testAsync('UBX Fornecedores F1: importação idêntica à cópia literal nos 5 idiomas', async () => {
    const [observations, results] = await compareAll();
    if (observations < 280 || results < 350) { throw new Error(`cobertura insuficiente: ${observations}/${results}`); }
    console.log(`    Fornecedores F1: ${observations} observações, ${results} resultados comparados, zero divergências`);
  });
  test('UBX Fornecedores F1: contratos dos módulos, globais e ordem de carga', () => contracts());
  testAsync('UBX Fornecedores F1: módulos funcionam isolados das globais da página', async () => {
    const poisoned = await isolation();
    console.log(`    Fornecedores F1: isolamento dinâmico com ${poisoned} globais da página envenenadas, zero leituras`);
  });
};
module.exports.compareAll = compareAll;
module.exports.contracts = contracts;
module.exports.isolation = isolation;
