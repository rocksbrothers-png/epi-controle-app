'use strict';

// UBX Fornecedores F1 — integração: carga sob demanda do SheetJS (planilhas XLS/XLSX).
// Corpo idêntico ao do app.js; as dependências do navegador chegam por parâmetro:
//   win          — onde o SheetJS publica XLSX (a janela da página);
//   doc          — o documento onde a tag <script> é criada e anexada ao <head>;
//   errorMessage — função que devolve a mensagem traduzida; só é chamada se a carga falhar.
// Ordem dos passos e mensagens não mudam.
//
// SEC-SHEETJS-1: o SheetJS 0.20.3 oficial é servido pela própria origem, numa URL versionada,
// com Subresource Integrity. Se o arquivo servido não bater com o hash, o navegador não o
// executa e dispara onerror (mesma mensagem de falha de carga). Procedência, licença e hashes:
// static/vendor/sheetjs/0.20.3/PROVENANCE.md. `crossorigin` não se aplica: a requisição é da
// mesma origem. Trocar de versão = nova pasta + nova URL + nova SRI (ver PROVENANCE.md).
// Publica só o namespace congelado __EPI_SUPPLIER_IMPORT_LOADER__.
(function () {
  if (globalThis.__EPI_MODULE_SUPPLIER_IMPORT_LOADER_LOADED__) { return; }
  globalThis.__EPI_MODULE_SUPPLIER_IMPORT_LOADER_LOADED__ = true;

  const SHEETJS_URL = '/vendor/sheetjs/0.20.3/xlsx.full.min.js';
  const SHEETJS_INTEGRITY = 'sha384-EnyY0/GSHQGSxSgMwaIPzSESbqoOLSexfnSMN2AP+39Ckmn92stwABZynq1JyzdT';

  async function _loadSheetJS({ win, doc, errorMessage }) {
    if (win.XLSX) return win.XLSX;
    return new Promise((resolve, reject) => {
      const s = doc.createElement('script');
      s.src = SHEETJS_URL;
      s.integrity = SHEETJS_INTEGRITY;
      s.onload = () => resolve(win.XLSX);
      s.onerror = () => reject(new Error((errorMessage())));
      doc.head.appendChild(s);
    });
  }

  globalThis.__EPI_SUPPLIER_IMPORT_LOADER__ = Object.freeze({ _loadSheetJS });
})();
