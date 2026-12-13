# SheetJS Community Edition 0.20.3: procedência

Biblioteca de leitura de planilhas carregada sob demanda pela importação de fornecedores
(`static/js/modules/purchases/integrations/supplier-import-loader.js`). Tarefa **SEC-SHEETJS-1**.

## Artefato

| Campo | Valor |
|---|---|
| Arquivo | `xlsx.full.min.js` (build autônomo para navegador) |
| Versão | 0.20.3 (`version="0.20.3"` embutido no arquivo; `package.json`: `xlsx` 0.20.3) |
| Tamanho | 951904 bytes |
| SHA-256 | `cc015130aa8521e7f088f88898eba949ccdcbfb38df0bd129b44b7273c3a6f41` |
| SHA-384 (SRI) | `sha384-EnyY0/GSHQGSxSgMwaIPzSESbqoOLSexfnSMN2AP+39Ckmn92stwABZynq1JyzdT` |
| Licença | Apache License 2.0 (`LICENSE`, 11355 bytes, SHA-256 `4d2a38ac35cda06a555c84074a819d413339cd3691b822cae50f8f322fe01f64`); o pacote não traz `NOTICE` |
| URL servida | `/vendor/sheetjs/0.20.3/xlsx.full.min.js` (mesma origem; `Cache-Control: public, max-age=31536000, immutable`) |

## Fontes oficiais conferidas (byte a byte idênticas)

1. CDN oficial: `https://cdn.sheetjs.com/xlsx-0.20.3/package/dist/xlsx.full.min.js`
2. Pacote do CDN oficial: `https://cdn.sheetjs.com/xlsx-0.20.3/xlsx-0.20.3.tgz` → `package/dist/xlsx.full.min.js`
3. Repositório oficial `git.sheetjs.com/sheetjs/sheetjs`, tag `v0.20.3`
   (objeto da tag `f30a4dfd4c994f2c1ce57f6cb0281917bca76e7f`, commit `8a7cfd47bde8258c0d91df6a737bf0136699cdf8`,
   2024-07-18), via `https://git.sheetjs.com/api/v1/repos/sheetjs/sheetjs/raw/dist/xlsx.full.min.js?ref=v0.20.3`

O `LICENSE` versionado é o do pacote oficial, idêntico ao da tag `v0.20.3`. Conferência feita em 2026-11-24,
repetida em 2026-11-29 e em 2026-12-13. Nenhum pacote do registro npm foi usado: o pacote `xlsx` do npm parou na
0.18.5.

## Motivo

- **CVE-2023-30533** (prototype pollution ao ler arquivo malicioso), corrigida a partir da 0.19.3.
- **CVE-2024-22363** (ReDoS), corrigida a partir da 0.20.2.

Antes, o app carregava `https://cdn.jsdelivr.net/npm/xlsx/dist/xlsx.full.min.js`, sem versão e sem SRI. Na prática
era a 0.18.5, vulnerável às duas CVEs.

## Garantias automatizadas

- `tests/test_sheetjs_vendor.py` recalcula o SHA-256 e o SHA-384 deste arquivo e confere que eles batem com esta
  tabela e com a SRI do carregador. Confere também a licença, a versão única na pasta e a coerência
  pasta/URL/carregador.
- O `.gitattributes` marca `static/vendor/**/*.js` e `LICENSE` como `-text`: o git não normaliza os bytes.
- O navegador recusa executar o arquivo se o conteúdo servido não bater com a SRI
  (`scripts/browser/ubx_supplier_import.py`, cenário `sri-negativo`).

## Como atualizar (nunca editar o arquivo no lugar)

1. Baixar a nova versão das três fontes oficiais acima e confirmar que são idênticas byte a byte.
2. Criar `static/vendor/sheetjs/<nova versão>/` com `xlsx.full.min.js`, `LICENSE` e este `PROVENANCE.md` atualizado.
3. Atualizar `SHEETJS_URL` e `SHEETJS_INTEGRITY` no carregador.
4. Remover a pasta da versão anterior no mesmo PR. O teste exige uma única versão.
5. Rodar a suíte, a caracterização e o Chromium nos cinco idiomas, nos dois produtos (Corporate e SaaS).

Como a URL é versionada, o cache `immutable` nunca serve conteúdo antigo para a URL nova.
