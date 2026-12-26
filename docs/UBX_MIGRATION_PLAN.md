# Plano de Migração UBX — Fatoração de `app.js` e `index.html`

Status: **plano aprovado para execução incremental**. Atualizado em 2026-06-19.

## Por que (motivação)

- `static/app.js` é um monólito de **~12.369 linhas** com **556 funções** (111 `async` + 445 `sync`)
  dentro de **um único closure** (`if (!globalThis.__EPI_APP_RUNTIME_LOADED__) { ... }`).
- Um único defeito nesse arquivo degrada o sistema inteiro. Exemplos reais já corrigidos:
  - guard tornou `async function` block-scoped → loaders de Compras viraram no-op (#620);
  - cache-buster manual dessincronizado → JS obsoleto em produção (#619).
- Os módulos de view (`static/js/views/*.js`) hoje são **cascas finas** que delegam ao `app.js`
  via `globalThis.<fn>()` — acoplamento implícito e frágil.

## Estado atual (o que já existe)

`index.html` **já é modular** via `scripts/build_index.py` (montado de `static/views/_layout.html`
+ fragmentos `_head/_login/_sidebar/_topbar/_modals/_scripts` + views). O CI valida com
`tests/test_index_html_build.py`.

Estrutura JS parcial já presente:

```
static/js/
  core/      config.js  constants.js  feature-flags.js  permissions.js
  modules/   api-client.js  auth.js  router.js  feature-flags-rt.js  permissions-rt.js
  utils/     dom.js  storage.js  debug.js  perf.js
  views/     dashboard.js  epis.js  estoque.js  fichas.js  purchases.js  devolution.js
             employee-portal.js  feedback.js  feedback-detail.js  profile.js
             ui-helpers.js  view-helpers.js
  test/      run-tests.js   (harness Node em sandbox vm — permite testar módulos extraídos)
```

**Conclusão:** a arquitetura-alvo já existe. A migração = **mover a lógica do `app.js` para os
módulos** e **inverter a dependência** (módulos passam a ser donos da lógica; `app.js` vira um
bootstrap fino). Não é reescrever do zero.

## Princípios (inegociáveis)

1. **Aditivo e reversível.** Cada fase mantém a API pública (`globalThis.<fn>`) compatível via
   *shim* temporário, então nada quebra durante a transição.
2. **Uma fase = um PR pequeno e revisável**, validado em navegador antes do merge.
3. **Sem big-bang.** Nunca mover milhares de linhas de uma vez.
4. **Testável.** Toda lógica extraída ganha teste no harness `static/js/test/run-tests.js`.
5. **Versão no build.** Trocar o cache-buster manual por versão derivada no `build_index.py`
   (hash/commit) — elimina a causa-raiz do desync de cache (Fase 0).

## Validação por fase (obrigatória)

- `pytest` (inclui `test_js_unit.py`, `test_index_html_build.py`, `test_static_assets.py`).
- `node --check` em cada arquivo novo/alterado.
- **Smoke em navegador** (responsabilidade conjunta, pois o SPA não roda em CI): Login →
  Bootstrap → a área migrada (ex.: cada sub-aba de Compras) → DevTools sem erros.

## Fases

### Fase 0 — De-risk (fundação) — *menor risco, faça primeiro*
- `build_index.py`: injetar `ASSET_VERSION` (git short SHA ou hash do conteúdo) nos `?v=` ao montar
  o `index.html`; trocar os `?v=` hardcoded dos fragmentos por `?v=__ASSET_VERSION__`.
- Ajustar `test_index_html_build.py`/`test_static_assets.py` ao novo contrato.
- Remover arquivos mortos (ex.: `static/app.v20260326.js` — **já removido**).
- **Resultado:** nunca mais JS obsoleto por `?v=` esquecido.

### Fase 1 — Núcleo HTTP/estado (consolidação)
- `app.js` possui cópias de `api`/`apiOptional`/`apiWithBootstrapRetry` que **já usam** os helpers
  globais de `modules/api-client.js`. Fazer `app.js` **delegar** ao canônico
  (`apiFetch`/`apiFetchOptional`/`apiFetchWithRetry`), removendo a duplicação.
- Expor `state`/`refs` por um acessor estável (`__EPI_APP_STATE__` já existe) e parar de depender de
  closure para o que os módulos precisam.
- Testes no harness para a camada de API.

### Fase 2 — Módulo Compras (alto valor)
Extrair de `app.js` para `static/js/modules/purchases/`:
- `purchases.api.js` — endpoints: requisições, fornecedores autorizados, aprovações, POs, demandas,
  criar requisição, atualizar status, aprovar, gerar PO.
- `purchases.state.js` — `_authorizedSuppliers`, listas, aba ativa, filtros.
- `purchases.view.js` — render de tabelas/dropdowns/estados (vazio/erro/loading).
- `purchases.events.js` — binds (parte já em `views/purchases.js`).
- `purchases.controller.js` — orquestra api→state→view + permissões; expõe `initPurchaseModule()`.
- Durante a transição, `globalThis.loadAuthorizedSuppliers` etc. apontam para o controller (shim),
  até remover as versões do `app.js`.

### Fase 3..N — Demais módulos (um por PR)
Ordem sugerida por isolamento/risco: `delivery` → `stock` → `reports` → `employees` → `dashboard`.
Cada um no mesmo padrão (api/state/view/events/controller).

### Fase final — Limpeza
- Remover funções migradas do `app.js` e os shims.
- `app.js` reduzido a bootstrap: carregar config, montar estado, registrar módulos, iniciar router.
- Atualizar `index.html`/`_scripts.html` (via build) para a lista final de módulos.

## Riscos e mitigação
- **Acoplamento por closure** (causa dos bugs recentes): mitigado pelo contrato explícito
  `globalThis`/`__EPI_APP_STATE__` e shims durante a transição.
- **Sem execução de browser no CI:** mitigado por smoke manual por fase + testes de harness.
- **Ordem de carga dos `<script>`:** manter `core` → `modules` → `views` → `app.js` (bootstrap)
  no `_scripts.html`; `app.js` por último.

## Etapa A/B UBX (2026-10-22) — auditoria, guarda e primeira extração Business

Detalhes, números e ordem de extração em [`UBX_APPJS_AUDITORIA.md`](UBX_APPJS_AUDITORIA.md).

- Camadas UBX dentro do layout existente: `static/js/modules/<domínio>/{ui,business,integrations}/`
  (mapeiam `view/events`, `state/controller` e `api` da Fase 2 acima).
- Extraído: `modules/purchases/business/purchase-import-matching.js` (conciliação da importação de
  cotação). Removidas do `app.js` as cópias idênticas de `utils/debug.js`.
- Guarda `static/js/test/app-js-boundary.js`: o `app.js` não ganha declarações nem endpoints; o
  baseline é catraca. Funcionalidade nova vai para o módulo do domínio.
- Não cria cliente HTTP novo — o gate de unificação dos adaptadores HTTP continua valendo antes de
  extrair `integrations/`.

## UBX-V2 (2026-10-25) — auditoria de integração, guarda ampliada e formatação compartilhada

Detalhes em [`UBX_APPJS_AUDITORIA.md` §10](UBX_APPJS_AUDITORIA.md#10-ubx-v2-2026-10-25--auditoria-de-integração-e-primeira-extração).

- Extraído: `modules/shared/business/value-format.js` (14 funções puras de formatação/leitura de
  valores). `app.js` 20.281 → 20.200 linhas; 950 → 936 declarações.
- Guarda: catraca de endpoints na camada UI, ciclos entre scripts, `business` sem dependência da UI
  nem leitura de globais, limite de 500 linhas por módulo.

## UBX-V3 (2026-10-26) — seis extrações incrementais

Detalhes em [`UBX_APPJS_AUDITORIA.md` §11](UBX_APPJS_AUDITORIA.md#11-ubx-v3-2026-10-26--seis-extrações-incrementais).

- Etapas: helpers de DOM, rótulos com `tr`, HTTP das views pelo cliente único, Relatórios, EPIs e
  Usuários — cada uma com caracterização gerada das funções originais e comparação no navegador.
- `app.js` 20.205 → 19.227 linhas (base Corporate `3e6fe8c5`; o `app.js` do SaaS em `b25147b3` é byte-idêntico); 936 → 878 declarações; 121 → 117 endpoints; `fetch` cru na UI 9 → 4.
- O gate de unificação HTTP foi cumprido para as 5 views com `api` local; `procurement.js` fica
  para decisão separada (não desembrulha `{ ok, data }`).

## UBX-V4 (2026-10-26) — diálogos, Colaboradores/Terceirizados e regras `can*`

Detalhes em [`UBX_APPJS_AUDITORIA.md` §12](UBX_APPJS_AUDITORIA.md#12-ubx-v4-2026-10-26--diálogos-colaboradoresterceirizados-e-regras-can).

- `app.js` 19.227 → 18.106 linhas; 878 → 798 declarações; 117 → 112 endpoints.
- Regras de acesso da interface como negócio puro (`modules/auth/business/access-rules.js`), com
  23.320 decisões comparadas antes × depois (0 divergências). O backend continua sendo quem autoriza.

## UBX-V5, Etapa 1 (2026-10-27) — arquivamento genérico

Mesmo commit do Corporate. Detalhes em [`UBX_APPJS_AUDITORIA.md` §13](UBX_APPJS_AUDITORIA.md#13-ubx-v5-etapa-1-2026-10-27--arquivamento-genérico).

- `app.js` 18.167 → 17.638 linhas; 798 → 778 declarações; 112 → 108 endpoints.
- `modules/archival/{business,integrations,ui}`: 214 cenários comparados com as funções originais
  (0 divergências) e 17 sabotagens detectadas; contrato HTTP de arquivamento agora verificado contra o router.

## UBX-V5, Etapa 2 — fatia 1 (2026-10-27): Unidades e CNPJ

Mesmo commit do Corporate. Detalhes em [`UBX_APPJS_AUDITORIA.md` §14](UBX_APPJS_AUDITORIA.md#14-ubx-v5-etapa-2--fatia-1-2026-10-27-unidades-e-cnpj).

- `app.js` 17.638 → 17.342 linhas; 778 → 757 declarações; 108 → 107 endpoints.
- `modules/legal-entities/{integrations,ui}` e `modules/units/{business,ui}`: 102 cenários comparados com as
  funções originais (0 divergências), 19 sabotagens detectadas e Chromium 15/15 nos 5 idiomas.

## UBX-V5, Etapa 2 — fatia 2 (2026-10-27): Empresas

Mesmo commit do Corporate. Detalhes em [`UBX_APPJS_AUDITORIA.md` §15](UBX_APPJS_AUDITORIA.md#15-ubx-v5-etapa-2--fatia-2-2026-10-27-empresas).

- `app.js` 17.342 → 17.120 linhas; 757 → 742 declarações; 107 → 106 endpoints.
- `modules/companies/{business,integrations,ui}`: 53 cenários comparados com as funções originais (0 divergências),
  23 sabotagens detectadas (+1 equivalente) e Chromium 20/20 nos 5 idiomas.
- Defeito preexistente registrado (§15.4): o status da Empresa saía vazio do formulário web — corrigido à parte
  (`data-i18n` nas opções, com teste de regressão).

## UBX-V5, Etapa 2 — fatia 3 (2026-10-27): Minha Empresa

Mesmo commit do Corporate. Detalhes em [`UBX_APPJS_AUDITORIA.md` §16](UBX_APPJS_AUDITORIA.md#16-ubx-v5-etapa-2--fatia-3-2026-10-27-minha-empresa).

- `app.js` 17.120 → 16.941 linhas; 742 → 727 declarações; 106 → 104 endpoints.
- `modules/my-company/{business,integrations,ui}`: 64 cenários comparados com as funções originais
  (0 divergências), 27 sabotagens detectadas e Chromium 10/10 nos 5 idiomas.
  Auditoria independente aprovada; risco de segurança preexistente (logotipo) documentado na §16.4.

## UBX-V5 — fatia do logotipo (2026-11-03)

Detalhes em [`UBX_APPJS_AUDITORIA.md` §17](UBX_APPJS_AUDITORIA.md#17-ubx-v5--fatia-do-logotipo-2026-11-03-companylogosrccompanylogomarkup--shared).

- `app.js` 16.979 → 16.965 linhas; 727 → 725 declarações; 104 endpoints (sem mudança).
- `modules/shared/ui/company-logo.js`: original × módulo em 1.000+ combinações (0 divergências), 10 sabotagens
  detectadas e Chromium 70/70 nos 5 idiomas (logotipo malicioso/legítimo, Empresas, Minha Empresa).
  Aplicada em paridade com o Corporate depois de conferir que os arquivos de código envolvidos são idênticos.

## UBX Comercial — fatia C1 (2026-11-05): apresentação comercial pura

Detalhes em [`UBX_APPJS_AUDITORIA.md` §18](UBX_APPJS_AUDITORIA.md#18-ubx-comercial--fatia-c1-2026-11-05-apresentação-comercial-pura).

- `app.js` 17.052 → 16.975 linhas; 725 → 712 declarações; 104 endpoints (sem mudança).
- `modules/commercial/business/commercial-rules.js` e `modules/commercial/ui/commercial-presentation.js`:
  33.000 casos comparados com a cópia literal do app.js nos cinco idiomas (0 divergências), 15 sabotagens
  detectadas e equivalência no Chromium nos cinco idiomas (`scripts/browser/ubx_commercial.py`).
  Aplicada em paridade com o Corporate depois de conferir que os arquivos de código envolvidos são idênticos;
  `index.html` e dígitos F4/F5B gerados neste repositório pelos mecanismos oficiais.
- Achado de segurança preexistente SEC-C1-1 (`planOptionMarkup`, P3) registrado na §18.5, para PR separado.

## UBX Comercial — fatia C2 (2026-11-05): integrações comerciais

Detalhes em [`UBX_APPJS_AUDITORIA.md` §19](UBX_APPJS_AUDITORIA.md#19-ubx-comercial--fatia-c2-2026-11-05-integrações-comerciais).

- `modules/commercial/integrations/commercial-api.js`: os nove endpoints de `modules/commercial`, com caminho e
  método literais; o PUT de empresas reaproveita `companies-api.js`.
- `app.js` 16.975 → 16.959 linhas; 712 declarações (sem mudança); 104 → 94 endpoints.
- 6.400 cenários × 5 idiomas e concorrência comparados com a cópia literal do app.js (0 divergências), 14
  sabotagens detectadas e Chromium nos cinco idiomas contra a referência gravada da `main` DESTE repositório.
- Aplicada em paridade com o Corporate depois de conferir que os arquivos envolvidos são idênticos. Diferença
  legítima registrada: `api-client.js` do SaaS difere só no comentário e no jitter do retry do bootstrap
  (`apiFetchWithRetry`); `api()`/`apiFetch`, usado pelas integrações comerciais, é idêntico nos dois.
  `index.html`, dígitos F4/F5B e a referência do Chromium foram gerados neste repositório.

## UBX Comercial — fatia C3 (2026-11-06): interface comercial

Detalhes em [`UBX_APPJS_AUDITORIA.md` §20](UBX_APPJS_AUDITORIA.md#20-ubx-comercial--fatia-c3-2026-11-06-interface-comercial).

- `modules/commercial/ui/commercial-view.js` (19 funções) e `commercial-contract-view.js` (14): formulários,
  prévia, painéis, filtros, exportação/impressão, contrato e ações; fachada `__EPI_COMMERCIAL_VIEW__`.
- `app.js` 16.959 → 16.441 linhas; 712 → 679 declarações; 94 endpoints (sem mudança).
- 2.715 cenários × 5 idiomas e concorrência comparados com a cópia literal do app.js (0 divergências), 28/29
  sabotagens detectadas (1 mutante equivalente) e Chromium passo a passo nos cinco idiomas contra a referência
  gravada da `main` DESTE repositório.
- Aplicada de forma independente a partir da `main` do SaaS; resultado byte a byte igual ao do Corporate nos arquivos
  pareados. `index.html`, baseline da guarda, dígitos F4/F5B e a referência do Chromium gerados neste repositório.

## UBX Comercial — fatia C4 (2026-11-06): funções compartilhadas

Detalhes em [`UBX_APPJS_AUDITORIA.md` §21](UBX_APPJS_AUDITORIA.md#21-ubx-comercial--fatia-c4-2026-11-06-funções-compartilhadas).

- `formatCompanyCurrency` → `modules/companies/ui/companies-view.js`; `renderMyCompanyDomains` →
  `modules/my-company/ui/my-company-view.js`; `fileToBase64` → `modules/shared/ui/file-data-url.js` (módulos já
  existentes, corpos idênticos, mesmos nomes globais).
- Ficam no `app.js`, com o motivo na §21.1–21.2: parâmetros comerciais da sessão, marca da plataforma,
  `openAndPrintPopup`, `updateTopbarCompanyBadge` e a orquestração (propostas separadas na §21.7).
- `app.js` 16.441 → 16.394 linhas; 679 → 676 declarações; 94 endpoints (sem mudança).
- 1.735 comparações × 5 idiomas com a cópia literal (0 divergências), 17/19 sabotagens detectadas (2 mutantes
  equivalentes) e Chromium nos cinco idiomas contra a referência gravada da `main` DESTE repositório.
- Aplicada de forma independente a partir da `main` do SaaS; resultado byte a byte igual ao do Corporate nos arquivos
  pareados. `index.html`, baseline da guarda, dígitos F4/F5B e a referência do Chromium gerados neste repositório.

## UBX Marca da plataforma (2026-11-06) — integrada, §21.7

Marca integrada em 2026-11-06: Corporate [#1088](https://github.com/rocksbrothers-png/epi-controle/pull/1088),
main `bc85dfe3feff061999bf2417ff394fdd852ea6e4`; SaaS [#462](https://github.com/rocksbrothers-png/epi-controle-app/pull/462),
main `3f9374bd2934feec57c7e8ba153f5afab0b65a85`. Conferência em 2026-11-07:
13 checks aprovados e 2 pulados por produto; CodeQL Python e JavaScript aprovado nas duas bases.
Os resultados pulados não contam como aprovação. Na publicação posterior de Marca, os workflows
dos dois PRs e CodeQL foram aprovados; o Chromium C3 passou no CI apesar da divergência local
registrada. O texto da implementação abaixo preserva o histórico local.

Detalhes em
[`UBX_APPJS_AUDITORIA.md` §22](UBX_APPJS_AUDITORIA.md#22-ubx-marca-da-plataforma-2026-11-06--proposta-da-217).

- Sete funções de Marca em `modules/platform-brand/ui/platform-brand-view.js`; HTTP canônico em
  `modules/platform-brand/integrations/platform-brand-api.js`. Quatro globais legadas e três async
  somente no namespace. Listeners preservados no `init`.
- `DEFAULT_PLATFORM_BRAND` tem uma definição, com alias por referência no app para bootstrap e mensagens.
- `app.js`: 16.394 → 16.292 linhas; 676 → 669 declarações; 94 → 93 entradas de endpoint; zero ciclos
  entre scripts. Cinco ciclos internos permanecem. Nenhuma mudança de backend, regras ou infraestrutura.
- 820 comparações nos cinco idiomas, 25/25 mutações detectadas, Chromium contra referência da própria
  base, guarda/build/F4/F5B e regressões aplicáveis. Sem percentual global: não existe denominador aprovado.

## UBX impressão compartilhada (2026-11-07) — integrada, §21.7

Detalhes em `UBX_APPJS_AUDITORIA.md` §23. Integrada em [#463](https://github.com/rocksbrothers-png/epi-controle-app/pull/463); base conferida em 2026-11-07: `211c0f56ab663543eccdee281259ac04f77ba9bc`.

- `openAndPrintPopup` → `modules/shared/ui/print-popup.js`, global legada preservada, fachada congelada.
  Consumidores confirmados: Comercial, Colaboradores e etiquetas de Estoque. Chamadores intactos.
- `app.js`: 16.292 → 16.269 linhas físicas; 669 → 668 declarações; 551 → 550 funções; 93 endpoints.
  Cinco ciclos internos permanecem; zero ciclos entre scripts segundo a guarda.
- 740 comparações por produto sem divergências; 22/22 mutações; 45 passos Chromium + 5 popups reais
  nos cinco idiomas por produto. Suíte JS 696; Python selecionado 342 Corporate / 293 SaaS.
- Inventário completo remanescente gerado pelo auditor AST e preservado no pacote local de revisão.
  Sem percentual global: não existe denominador aprovado.

## UBX Shell/Topbar (2026-11-07) — §21.7/§23.5, implementação e publicação em rascunho

Detalhes e riscos em `UBX_APPJS_AUDITORIA.md` §24; inventário em `UBX_SHELL_TOPBAR_INVENTARIO.csv`.

- 70 funções inventariadas, 14 extraídas em `modules/shell/ui/{shell-view,topbar-view,settings-drawer}.js`,
  56 mantidas com seus donos. Autorização, sessão, bootstrap, preferências e navegação global preservados.
- `app.js`: 16.269 → 16.126 linhas físicas; 668 → 654 declarações; 550 → 536 funções; 93 endpoints.
  AST remanescente idêntico, cinco SCC internos, zero ciclos entre scripts segundo a guarda.
- 725 comparações por produto; 29/29 mutações detectadas em ambos; JavaScript 699 por produto;
  Python ampliado 362 Corporate / 313 SaaS (20 F3 adicionais por produto). Guarda, F4/F5B, CSP, lint/build e I18N preservados.
- Chromium cobre cinco idiomas e duas ordens de tenant-init, desktop/mobile e contexto/principal atual: 260 passos funcionais
  equivalentes. PNG estrito 108/110; restrição visual reproduzida na base (§24.4). A variação de bindings de I18N foi reproduzida na main e documentada na §24.4; harness usa sinais
  reais, preserva as duas ordens e não adiciona sleeps. Resultados finais/CI/CodeQL no relatório e PR.
- Publicação limitada a dois PRs em rascunho. Nenhum merge, deploy ou próxima fatia autorizado.

## Próximo passo

Compras P1 (apresentação de status) integrada em 2026-11-17 (#1104/#478; seção abaixo). SEC-COMPRAS-1
(XSS armazenado no badge de status) integrada em 2026-11-18 (#1107/#481). Rótulos do modal do requisitante
integrados em 2026-11-23 (#1109/#483). Fornecedores F1 (importação de planilha) publicada em
rascunho em 2026-11-23 (seção abaixo). Próximas fatias de Compras,
cada uma com autorização própria: restante de Fornecedores, itens da PO, funções de compra e, por último, cargas e ações
(`UBX_APPJS_AUDITORIA.md` §25.7). HTTP, permissões e recebimento/estoque separados.
O plano completo mantém pendentes Entregas, Estoque e resíduos dos demais domínios;
Migração fica por último entre domínios. Navegação/bootstrap (Etapa 3) e limpeza dos shims
ficam no final, com auditoria de autorização e estado. Pagamentos ficam fora da UBX.
C1, SEC-C1-1, C2, C3, C4, Marca e Impressão integradas. Sem percentual global: não há denominador aprovado.

## Compras CO-1 (2026-11-09): alçada configurável e segregação de aprovação

Detalhes em [`COMPRAS_CO1_GOVERNANCA.md`](COMPRAS_CO1_GOVERNANCA.md). A interface nova nasce modular:
`static/js/modules/purchases/{business,integrations,ui}/purchase-limits-*` (cartão em Configuração). `app.js`: 0 linhas
alteradas. As telas legadas de aprovação de PO no `app.js` continuam como estão; as regras novas valem pelo backend.
## Ficha 360° — F0 (2026-11-09): fundação modular do domínio

Detalhes em [`FICHA_360_F0_CONTRATOS.md`](FICHA_360_F0_CONTRATOS.md). Funcionalidade nova nasce modularizada:

- `static/js/modules/employee-ppe-360/{business,ui}` (contrato de apresentação e ciclo de vida) e
  `modules/employee_ppe_360/contract.py` (autorização, escopo, paginação e envelope; somente leitura, sem rota).
- Guarda de domínio `static/js/test/employee-ppe-360-boundary.js`, com sabotagens em
  `tests/test_employee_ppe_360_boundary.py`. `app.js`: 0 linhas alteradas; 654 declarações e 93 endpoints (sem mudança, base pós-Shell/Topbar).

## Ficha 360° — F1 (2026-11-09): identificação e indicadores

Detalhes em [`FICHA_360_F1_IDENTIFICACAO.md`](FICHA_360_F1_IDENTIFICACAO.md). Primeira interface da Ficha, toda modular:
`static/js/modules/employee-ppe-360/{business,integrations,ui}` (regras, HTTP, painel) e o endpoint único
`GET /api/employees/{id}/ppe-360/summary`. A entrada é pedida ao módulo pela linha do colaborador
(`modules/employees/ui`). `app.js`: 0 linhas alteradas; 654 declarações e 93 endpoints (sem mudança).

## UBX Compras P1 (2026-11-17): apresentação de status — publicação em rascunho

Detalhes em [`UBX_APPJS_AUDITORIA.md` §25](UBX_APPJS_AUDITORIA.md#25-ubx-compras-p1-2026-11-17-apresentação-de-status-de-compras).

- `PURCHASE_STATUS_LABELS`, `ITEM_STATUS_LABELS`, `PO_STEPPER_STEPS`, `PO_STEP_INDEX`, `buildPoStepper` e
  `purchaseStatusBadge` → `modules/purchases/ui/purchase-status-view.js`; `PURCHASE_BUYER_QUOTE_STATUSES` e
  `isBuyerQuotationStatus` → `modules/purchases/business/purchase-status-rules.js`. Corpos idênticos, globais legadas
  preservadas, mapas só no namespace com alias no `app.js`.
- `app.js` 16.126 → 16.079 linhas; 654 → 648 declarações; 93 endpoints (sem mudança); zero ciclos entre scripts.
- 990 observações / 14.100 resultados × variantes de idioma sem divergências, 21/21 mutações detectadas e Chromium nos
  cinco idiomas contra a referência gravada da `main`. Dois achados preexistentes preservados com proposta separada
  (§25.6).
- Aplicada de forma independente a partir da `main` do SaaS; resultado byte a byte igual ao do Corporate nos arquivos
  pareados. `index.html`, baseline da guarda, dígitos F4/F5B e a referência do Chromium gerados neste repositório.

## SEC-COMPRAS-1 (2026-11-18): XSS armazenado no badge de status — publicação em rascunho

Detalhes em [`UBX_APPJS_AUDITORIA.md` §26](UBX_APPJS_AUDITORIA.md#26-sec-compras-1-2026-11-18-xss-armazenado-no-badge-de-status-de-compras).

- Causa: `postponed_until` livre no backend, `tr` sem escape e `purchaseStatusBadge` inserindo o rótulo sem escape.
- Correção: `escapeHtml(label)` (escape oficial de `views/view-helpers.js`) no conteúdo do badge. Sem mudança de
  endpoint, contrato, regra, permissão ou `app.js` (648 declarações, 93 endpoints, zero ciclos entre scripts).
- Teste de neutralização (410 verificações), equivalência da P1 com o modelo de escape (990 observações, 1.939 badges
  com marcação escapados, demais idênticos), 25/25 mutações e Chromium nos 5 idiomas com cenário de ponta a ponta;
  contraprova na `main` reprova com o elemento injetado.

## FIX — rótulos de status no modal do requisitante (2026-11-19) — publicação em rascunho

Detalhes em [`UBX_APPJS_AUDITORIA.md` §27](UBX_APPJS_AUDITORIA.md#27-fix--rótulos-de-status-no-modal-do-requisitante-2026-11-19).

- `views/purchases.js` passa a ler `ITEM_STATUS_LABELS` do namespace oficial `__EPI_PURCHASE_STATUS_UI__` (antes lia
  uma global inexistente e mostrava o código interno). Sem mapa ou global novos; `app.js` inalterado.
- Teste funcional do modal real (35 verificações nos 5 idiomas) e cenário Chromium; contraprova na `main` reprova.
- 7 traduções em inglês nos catálogos `es-ES`/`fr-FR`/`nb-NO` registradas para uma fatia de I18N (§27.4).

## UBX Fornecedores F1 (2026-11-23): importação de planilha — integrada em 2026-11-24

Detalhes em [`UBX_APPJS_AUDITORIA.md` §28](UBX_APPJS_AUDITORIA.md#28-ubx-fornecedores-f1-2026-11-23-importação-de-planilha-de-fornecedores).

- `_parseSuppliersRows` → `modules/purchases/business/supplier-import-rules.js` (pura; rótulo "Nome" traduzido por
  parâmetro) e `_loadSheetJS` → `modules/purchases/integrations/supplier-import-loader.js` (janela, documento e
  mensagem de erro por parâmetro). `importSuppliersCSV` fica no `app.js` e injeta as dependências. Guarda inalterada.
- `app.js` 16.079 → 16.057 linhas; 648 → 646 declarações; 93 endpoints; zero ciclos. Global implícita
  `_parseSuppliersRows` removida (sem chamadores); só namespaces congelados publicados.
- 288 observações / 360 resultados sem divergência contra a cópia literal, 32/32 mutações e Chromium nos 5 idiomas
  contra a referência da `main`. CDN/SRI, CSP, traduções e deploy registrados como pendências (§28.3).
- Integrada em 2026-11-24 (#1114/#489). A implementação concorrente #1115/#490 foi encerrada sem merge. Blindagem posterior,
  só de testes e guarda: registro `extracted` no baseline e isolamento dinâmico dos módulos (35/35 mutações).
  Detalhes em §28.5 da auditoria.

## SEC-SHEETJS-1: SheetJS oficial na própria origem, com SRI — publicação em rascunho

Detalhes em [`UBX_APPJS_AUDITORIA.md` §29](UBX_APPJS_AUDITORIA.md#29-sec-sheetjs-1-sheetjs-oficial-na-própria-origem-com-sri).

- SheetJS 0.20.3 oficial em `static/vendor/sheetjs/0.20.3/` (arquivo, `LICENSE` Apache-2.0 e `PROVENANCE.md`), conferido
  byte a byte em três fontes oficiais. Corrige CVE-2023-30533 e CVE-2024-22363 (a URL antiga servia a 0.18.5).
- Carregador da F1 com mudança mínima: URL local versionada + `integrity`; mesma assinatura e mesma injeção. A URL do
  jsDelivr saiu da CSP; `immutable` só para `/vendor/<lib>/<X.Y.Z>/`. `app.js`, guarda UBX e baseline inalterados.
