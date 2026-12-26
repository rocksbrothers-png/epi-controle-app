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

1. **Acesso de rede temporário.** Os hosts `cdn.sheetjs.com` e `git.sheetjs.com` não ficam liberados no ambiente de
   desenvolvimento nem são usados pelo build, pelos testes ou pelo app. Libere-os só durante a conferência e
   remova-os ao terminar (feito em 2026-12-26 após a conferência da 0.20.3).
2. Baixar a nova versão das três fontes oficiais acima e confirmar que são idênticas byte a byte. Conferir também a
   licença (continua Apache-2.0?) e registrar tag, commit e data.
3. Criar `static/vendor/sheetjs/<nova versão>/` com `xlsx.full.min.js`, `LICENSE` e este `PROVENANCE.md` atualizado
   (tamanho, SHA-256, SHA-384/SRI, licença, fontes e data da conferência).
4. Atualizar `SHEETJS_URL` e `SHEETJS_INTEGRITY` no carregador e as constantes de `tests/test_sheetjs_vendor.py`.
5. Remover a pasta da versão anterior no mesmo PR. O teste exige uma única versão.
6. Atualizar o delta declarado de URL/SRI na caracterização (`supplier-import-runtime.js`) e conferir que as
   mutações continuam todas detectadas.
7. Rodar a suíte completa, a caracterização, as mutações e o Chromium nos cinco idiomas (CSV/XLS/XLSX, SRI negativo,
   CSP sem violações), nos dois produtos. O diff deve ser idêntico entre Corporate e SaaS.

## Manutenção periódica (manual, sem automação nova)

A cada trimestre, ou sempre que surgir aviso de segurança sobre o SheetJS:

1. **Avisos e CVEs.** Consultar os avisos do SheetJS (`git.sheetjs.com/sheetjs/sheetjs` e `docs.sheetjs.com`), o
   GitHub Advisory Database, o OSV e o NVD para a versão fixada. A ausência de avisos conhecidos não prova ausência de
   vulnerabilidades.
2. **Novas versões.** Verificar se há versão nova na CDN oficial e ler as notas de versão. Atualizar quando houver
   correção de segurança. Para mudanças só funcionais, avaliar o custo do ciclo completo de validação.
3. **Integridade do que está no repositório.** `tests/test_sheetjs_vendor.py` recalcula os hashes a cada CI. Em
   caso de falha, nunca ajustar a tabela para bater com o arquivo. Investigar a alteração.
4. **Procedência e licença.** Reconferir as três fontes se a CDN ou o repositório oficial mudarem de endereço ou de
   licença.
5. **Regressão e paridade.** Os testes de cache, CSP, i18n e a caracterização rodam em todo PR. Qualquer atualização
   segue o procedimento acima, em PRs separados e com o diff idêntico nos dois produtos.

Como a URL é versionada, o cache `immutable` nunca serve conteúdo antigo para a URL nova.
