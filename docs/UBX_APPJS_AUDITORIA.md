# Auditoria estrutural do `static/app.js` — Refatoração UBX (Etapa A)

Data: 2026-10-22 · HEAD auditado: `main@306d72a6` (Corporate) / `main@bd8a60c6` (SaaS).
Complementa o índice operacional [`UBX_MIGRATION_PLAN.md`](UBX_MIGRATION_PLAN.md); não cria um plano paralelo.

Inventário reproduzível com:

```bash
npm ci   # acorn vem com o eslint
node scripts/audit_app_js.js static/app.js --json /tmp/app-js-audit.json
```

## 1. Fatos medidos

| Item | Valor |
|---|---|
| Linhas (antes desta fase) | **20.320** (não 30 mil). Arquivo **byte-idêntico** em Corporate e SaaS |
| Linhas (depois desta fase) | 20.193 |
| Estrutura | um único `if (!globalThis.__EPI_APP_RUNTIME_LOADED__) { … }` envolvendo tudo |
| Declarações de nível superior | 960 → 948 (655 → 643 `function`, 178 `async function`, 99 `const`, 26 `let`, 2 `var`) |
| Instruções de efeito no carregamento | 35 (registros em `globalThis`, IIFEs de módulo, limpezas de storage) |
| Funções com DOM | 425 · com HTTP (`api*`/`fetch`) 128 · lendo/escrevendo `state` 313 · com checagem RBAC 59 · com `try/catch` 183 |
| Endpoints `/api/...` distintos | 119 |
| Exportações explícitas para `globalThis` | 37 (além das implícitas — ver §2) |
| Ciclos de dependência (SCC) | 5 — o maior com 13 funções (bootstrap) |
| Funções puras (sem DOM/HTTP/estado/storage, só dependem de puras) | 155 → 144 |
| Scripts carregados pelo `index.html` | 48 locais + htmx (SRI), todos `defer`, em ordem fixa por `static/views/_scripts.html` |

### Pontos de maior acoplamento (fan-in)

`state` (312 referências de funções), `tr` (171), `refs` (144), `api` (118), `hasPermission` (58),
`reportNonCriticalError` (40), `loadBootstrap` (33), `actorQuery` (32), `esc` (29), `requirePermission` (25).

### Maiores funções (risco de regressão)

`init` 985 linhas / fan-out 227 · `refs` 336 · `openConferenciaModal` 324 · `startDeliveryQrCamera` 201 ·
`finalizeFichaPeriod` 197 · `saveSimpleForm` 167 · `loadBootstrap` 158 · `showView` 133 · `handleLogin` 116.

### Ciclos

1. **Bootstrap (13):** `loadBootstrap ↔ renderAll ↔ retryBootstrap ↔ scheduleBootstrapAutoRetry ↔ setBootstrapDegraded ↔ loadOptionalBootstrapSection ↔ … ↔ INTERACTIVE_TOOLS_MODULES`.
2. **Compras — workflow de PR (5):** `openPrDetail ↔ renderPrStatusActions ↔ updatePrStatus ↔ executePurchaseWorkflowAction ↔ executePrConferenciaAction`.
3. **Estoque — regularização pendente (4):** `loadPendingRegularization ↔ applyPendingRegularizationFilter ↔ updatePendingRegularizationSelection ↔ regularizeSelectedStockLot`.
4. **Compras — funções de compra (4):** `loadPurchaseFunctions ↔ renderPurchaseFunctionControls ↔ …`.
5. **Entregas (3):** `loadDeliveryUnitEpis ↔ refreshDeliveryContext ↔ syncDeliveryOptions`.

Ciclos são extraídos **inteiros** (nunca partidos entre arquivos) ou quebrados por callback/evento num PR próprio.

## 2. Regras de escopo que decidem o que pode sair do arquivo

Este é o achado que mais restringe a extração e precisa guiar todo PR seguinte:

- **`function` dentro do bloco `if` vira global** (Annex B do ECMAScript, modo sloppy). Por isso as
  views chamam `globalThis.<fn>()` e funcionam. Uma função extraída para um script carregado **antes**
  do `app.js` continua visível com o mesmo nome — o contrato não muda.
- **`const`/`let` dentro do bloco NÃO são globais.** `state`, `refs`, `ROLE_PERMISSIONS`, `VIEW_PERMISSIONS`
  etc. só existem dentro do `app.js`. Função que lê uma dessas constantes **não pode** ser movida
  sem antes expor a constante por um acessor (`__EPI_APP_STATE__` já faz isso para `state`).
  A auditoria marca isso como dependência; a lista de puras já desconta esses casos.
- `var tr` e `var STORAGE_KEYS` são globais (var no topo do script).
- Como o `app.js` carrega **depois** de `static/js/**`, uma função com o mesmo nome no `app.js`
  **sobrescreve** a do módulo. Logo, módulo com nome repetido não é "extração": é código morto
  ou divergente. Achados (§4).

## 3. Mapa de domínios (inferido por nome; detalhado no JSON da auditoria)

| Domínio | Declarações | Linhas | Com HTTP | Com DOM | Puras |
|---|---:|---:|---:|---:|---:|
| shared (utilitários, UI genérica) | 238 | 4.700 | 25 | 68 | 96 |
| estoque | 87 | 1.726 | 18 | 52 | 14 |
| navegação/views | 72 | 1.623 | 3 | 43 | 11 |
| empresas/unidades/CNPJ/comercial | 131 | 1.474 | 22 | 66 | 34 |
| entregas/QR/assinatura | 66 | 1.285 | 6 | 42 | 13 |
| configuração/flags/visibilidade | 59 | 1.047 | 3 | 25 | 15 |
| colaboradores/terceirizados | 62 | 935 | 11 | 32 | 13 |
| compras/fornecedores | 56 | 889 | 13 | 23 | 24 |
| auth/sessão/bootstrap | 48 | 873 | 5 | 15 | 14 |
| migração de dados | 26 | 569 | 6 | 14 | 3 |
| EPIs | 34 | 517 | 3 | 15 | 8 |
| fichas/comprovantes | 15 | 365 | 4 | 9 | 3 |
| relatórios/dashboard | 17 | 305 | 4 | 8 | 5 |
| permissões/RBAC (fallback visual) | 25 | 262 | 1 | 2 | 14 |
| usuários | 17 | 233 | 3 | 8 | 2 |
| feedback/avaliações, biblioteca, portal, i18n | 7 | 86 | 1 | 3 | 3 |

Funcionalidades reais não citadas no pedido original e presentes no arquivo: Comercial/licenciamento
de empresas, Joint Venture de unidades (`activeJoinventureToken`), arquivamento de entidades
(`ARCHIVAL_ENTITIES`), personalização de visibilidade de módulos por papel, preferências por
dispositivo, HUD de performance (`ux_perf_debug`, só master_admin), QR de entrega com câmera,
conferência de recebimento com captura de lote, avaliações/sugestões de EPI e EPI em teste (`ppe_test:*`).

**Segurança:** `ROLE_PERMISSIONS`/`VIEW_PERMISSIONS` no cliente são **fallback de bootstrap**
(comentado no próprio código como espelho de `core/permissions.py`). A autorização efetiva, o escopo
de tenant (`company_id` aparece 244 vezes; `actorQuery` 42) e a validação de token são do backend.
Nenhuma extração pode mover decisão de autorização para o cliente nem remover o envio do escopo.

## 4. Duplicações e código aparentemente morto

| Achado | Situação |
|---|---|
| `isDebugModeEnabled`, `debugLog`, `reportNonCriticalError`, `ensureModuleBound` idênticos em `utils/debug.js` e `app.js` | **Resolvido nesta fase** (cópias do `app.js` removidas; equivalência provada) |
| `safeStorageRead/Write/Remove`, `safeJsonParse` em `utils/storage.js` **divergem** do `app.js` (fallback `'null'` × `null`, escrita de `null`) | Mantido. O `app.js` vence em runtime; unificar muda comportamento — exige decisão |
| Helpers de perf (`markRender*`, `queueStorageWrite`, …) em `utils/perf.js` e `app.js` | Mantido; comparar corpo a corpo num PR próprio |
| `formatCnpj` (L3184) × `formatCNPJ` (L17624); `formatCurrency` × `fmtBrl` | Candidatos a unificação em `shared/` — conferir formato antes |
| Wrappers locais `api` em 6 views | Já registrado como gate P0 no plano UBX |
| 53 funções sem chamador interno nem export explícito: 35 usadas por outros scripts; **18 sem nenhuma referência estática** (`loadScript`, `canManageUsers`, `canManageEpi`, `canViewReports`, `accessibleViews`, `renderUsersSummary`, `companyUsageText`, `copyUserAccessMessage`, `setTemporaryPassword`, `generateAndCopyTemporaryPassword`, `buildDeliveryRow`, `deleteRegistryEntity` (era `async` de bloco, nunca global; removida na UBX-V5 Etapa 1, §13), `preencherCampoPorQr`, `_workflowReasonOptions`, `openEditSupplierModal`, `poStatusLabel`, `checkSupplierAuthorized`, `loadUnitLinks`) | **Não removidas.** São globais (Annex B) e podem ser chamadas por console, Flutter WebView ou nome dinâmico. Remover só com evidência de runtime |

## 5. Arquitetura UBX adotada (sobre o layout existente)

Não há `web/`: o SPA vive em `static/` e já tem `static/js/{core,utils,modules,views}`. A camada UBX é
encaixada **dentro** de `static/js/modules/<domínio>/`, sem criar pastas vazias:

```
static/js/modules/<domínio>/
  ui/            render, eventos, formulários           (≈ purchases.view/events do plano)
  business/      regras, transformações, orquestração   (≈ purchases.state/controller)
  integrations/  endpoints via api-client canônico      (≈ purchases.api)
```

Dependência permitida: `ui → business → integrations`. `business` sem DOM, HTTP, storage ou
`__EPI_APP_STATE__` (entrada por parâmetro); `integrations` sem DOM. Sem bundler, sem ES Modules:
os scripts continuam clássicos com `defer` (compatível com o CSP atual, o cache-buster por hash e
os testes estruturais), publicando o contrato legado em `globalThis` mais um namespace congelado.

## 6. Ordem de extração proposta

1. **Feito:** `modules/purchases/business/purchase-import-matching.js` (8 funções puras, sem
   chamadores internos, consumidas só por `views/purchases.js`) + deduplicação de `utils/debug.js`.
2. Gate HTTP do plano UBX: unificar os wrappers `api` locais das views no `api-client.js`.
3. Puras de formatação/rótulos que não leem `const` do bloco (`digitsOnly`, `formatCnpj`,
   `formatCurrency`, `parseCsvList`, `normalizeSearchText`, …) → `modules/shared/business` ou
   `utils/`, unificando duplicatas com prova de equivalência.
4. Compras restante (Fase 2 do plano), quebrando o ciclo de workflow de PR inteiro.
5. Entregas, Estoque, Relatórios, Colaboradores, Dashboard (ordem do plano), um por PR.
6. Por último: bootstrap/`init`/`refs` (ciclo de 13) e o fallback de RBAC.

Domínios em desenvolvimento paralelo devem ser reavaliados no início de cada PR
(`git log origin/main -- static/app.js` e PRs abertos). Em 2026-10-22 não havia PR aberto em nenhum
dos dois repositórios; as branches `codex/mig-data-fix-v1-*` e `codex/stock-*` já estão em `main`.
**Migração de Dados fica por último entre os domínios** (Fase 3 recém-integrada, ainda em homologação).

## 7. Guarda contra crescimento do monólito

`static/js/test/app-js-boundary.js` (roda no job *Frontend Tests* e em `tests/test_app_js_ubx_boundary.py`)
reprova: declaração de nível superior nova no `app.js`; endpoint `/api/` novo no `app.js`; função
extraída que volta ao `app.js`; módulo extraído não carregado antes do `app.js`; `business` usando
DOM/HTTP/storage/estado global; `integrations` usando DOM. O baseline
(`static/js/test/app-js-baseline.json`) é uma catraca: só diminui (`--update` remove, nunca adiciona).

## 8. Registro formal: defeitos preexistentes encontrados na validação (2026-10-22)

Teste funcional da importação de cotação (Compras → Requisição → importar arquivo) no Chromium,
com backend real e só os endpoints da requisição/cotação interceptados, **idêntico em `main` e na
UBX-V1** (5 cenários: fluxo real, parse HTTP 500, arquivo sem linhas, salvar HTTP 400, detalhe
exposto). A refatoração não altera o comportamento; o comportamento de `main` é que tem defeitos:

| Sev. | Defeito (preexistente em `main`) | Evidência | Tratamento |
|---|---|---|---|
| P1 | `views/purchases.js` lê `globalThis._currentPrDetail`, mas no `app.js` é `let` de bloco fora da ponte de acessores: a conciliação recebe lista vazia e "Salvar Preços"/"Criar PO a partir do arquivo" respondem sempre "Nenhum item do CSV foi associado" | navegador: nenhum payload enviado; com o detalhe exposto, 3 itens associados | PR separado `claude/compras-importacao-cotacao-falhas-silenciosas` (epi-controle#1045 / epi-controle-app#418) |
| P2 | Chamadas `globalThis._parsePurchase*?.(…) ?? 0` / `_matchPurchaseImportRows?.(…) \|\| []`: se o script das regras não carregar, a prévia mostra R$ 0,00 e quantidade 1 sem aviso | navegador com o módulo bloqueado | mesmo PR separado: erro explícito no painel, nada enviado |
| P3 | A prévia calcula a quantidade sem o fallback da quantidade requisitada (linha sem `qtd` mostra 1; o salvamento usa a requisitada) | navegador: prévia 1, payload 2 | apenas registrado — regra de exibição, decisão de produto |

Os PRs UBX-V1 não foram ampliados para corrigir esses itens.

## 9. Coordenação com os PRs de estoque (epi-controle#1043 / epi-controle-app#416)

Arquivos compartilhados: `static/app.js`, `static/index.html`, `static/views/_scripts.html`,
`static/js/test/run-tests.js` e os dígitos F4/F5b. Mesclagem simulada (worktree descartável, sem
tocar a branch de estoque): `app.js`, `_scripts.html` e `run-tests.js` mesclam sem conflito; os
conflitos são só em artefatos gerados (`index.html` → `build_index.py build`; dígitos → recálculo
pelo próprio teste). Com os dois integrados, 468 testes JS passam, mas **a guarda UBX reprova**
o que o PR de estoque adiciona ao monólito: `loadStockPhysicalRecords`, `openStockPhysicalDialog`,
`/api/stock/dispositions` e `/api/stock/incomplete-items`.

É exatamente o que a guarda existe para sinalizar; a decisão de ordem é humana:

- **Estoque primeiro:** a branch UBX incorpora `main` e regenera o baseline — as quatro entradas
  passam a fazer parte do estado inicial congelado (o baseline registra `main` no momento em que a
  guarda entra).
- **UBX primeiro:** o PR de estoque move as duas funções para `static/js/modules/stock/{ui,integrations}/`
  (ou um humano decide explicitamente aceitá-las no baseline daquele PR).

Nenhuma alteração foi feita nas branches de estoque.

**Decisão aplicada (2026-10-22):** o estoque entrou primeiro (epi-controle#1043 e
epi-controle-app#416 integrados em `main`). A branch UBX incorporou `main` por merge (sem rebase)
e o baseline da guarda passou a incluir as quatro entradas acima, que já estavam em `main` quando a
guarda foi introduzida. Daqui em diante a catraca vale para elas também: extraí-las para
`modules/stock/` é a próxima oportunidade natural; adicionar outras ao `app.js` reprova.

## 10. UBX-V2 (2026-10-25) — auditoria de integração e primeira extração

### 10.1 Base auditada

| Repositório | `main` auditada |
|---|---|
| Corporate (`rocksbrothers-png/epi-controle`) | `1bd22272d0ffae66e861a7a633dd334d46162453` |
| SaaS (`rocksbrothers-png/epi-controle-app`) | `d3e92dda185631b1c070b7ab0b7e70e8be8f2d8c` |

Integrados nas duas `main` (confirmado pelo histórico): estoque bloqueado/destinação (#1043/#416),
UBX-V1 (#1044/#417), associação de cotações (#1045/#418), integridade de PO (#1046/#419),
CI Flutter/Melos (#1047/#420), migração de seis categorias e rollback com estoque reconciliado
(#1048/#421, Fases 3–4 do Centro de Migração) e rastreabilidade de linhas assinadas (#1049/#422).
Nenhum PR aberto em nenhum dos dois repositórios no início da UBX-V2. `static/app.js` byte-idêntico
entre Corporate e SaaS.

### 10.2 O que as correções integradas fizeram com o `app.js`

| Verificação | Resultado |
|---|---|
| Linhas | 20.193 (fim da UBX-V1) → **20.281** (+88), só por mudanças dentro de funções existentes |
| Declarações de nível superior / endpoints | **950 / 121 — sem crescimento** (a guarda segurou) |
| Novas globais, listeners ou mudanças de inicialização | Nenhuma nova declaração; o listener de migração ganhou o caso `data-migracao-homologate` dentro de `bindDataMigrationEvents` (já existente) |
| HTTP fora da camada de integração | Melhorou: revert/homologação da migração passou a usar `modules/data-migration/integrations/job-decisions.js` (`__EPI_MIGRATION_DECISIONS__`) |
| Regra de negócio na UI | Migração: filtro de entidades excluídas (`empresas`, `usuarios`, `solicitacoes`) no `app.js` — espelho visual de regra que o backend já aplica (#1048). Compras: `esc()` na lista/detalhe de PO e `_parsePoImportFile(file, purchaseRequestId)` (#1045/#1049). Nada movido nesta fase: são fluxos críticos recém-alterados |
| Ciclos / ordem de carga | Mesmos 5 ciclos de funções da §1; módulos UBX carregam antes das views e do `app.js`. Scripts locais no `index.html`: 48 (§1) → 49 com o módulo da UBX-V2 |
| Duplicação nova | Nenhuma |

### 10.3 Matriz de extração (estado em `main` 1bd22272)

Risco: **B** baixo (puro, sem DOM/HTTP/estado), **M** médio (DOM ou `state`, sem ciclo), **A** alto
(ciclo, HTTP + DOM + RBAC, ou fluxo crítico recém-alterado).

| Ordem | Domínio / conjunto | No `app.js` hoje | Linhas | Dependências | Risco | Testes existentes | Testes necessários |
|---:|---|---|---:|---|:---:|---|---|
| **1 (feito)** | Formatação/leitura de valores (`shared/business/value-format.js`) | 14 funções puras | 81 | nenhuma (só entre si) | B | indiretos (stock-panels mocka `formatCurrency`) | caracterização + diferencial (feitos) |
| 2 | Helpers de id/atributo de DOM (`toSafeId`, `isValidDomId`, `getElementIdAttribute`, `describeFieldNode`, `resolveFormFieldAutocomplete`) | 5 | ≈60 | DOM por parâmetro | B | nenhum | caracterização com nós falsos |
| 3 | Rótulos puros de domínio que só usam `tr` (`employmentTypeLabel`, `allocationTypeLabel`, `contractStatusLabel`, `retentionStatusBadge`, `domainStatusLabel`, `pendingRegularizationGroupLabel`) | 6 | ≈45 | `tr` (global `var`, injetável) | B | parciais | tabela de rótulos por chave |
| 4 | Gate HTTP: wrappers `api` locais das 6 views → `api-client.js` | 6 views | — | `api-client`, `state` | M | `run-tests.js` (api-client) | contrato por view (URL, método, corpo) |
| 5 | Relatórios (`syncReportOptions`, `renderReports`, `loadPendingReportRequests`, …) | 16 | 300 | `state`, `refs`, `api`, RBAC | M | estruturais | runtime da view + RBAC |
| 6 | EPIs (formulário/validade/QR) | 34 | 517 | `state`, `refs`, `api` | M | estruturais | runtime + navegador |
| 7 | Usuários | 17 | 233 | RBAC, `api` | M | estruturais | runtime + RBAC |
| 8 | Colaboradores/terceirizados | 62 | 935 | RBAC, view helpers | M | parity tests | runtime + navegador |
| 9 | Empresas/unidades/CNPJ/comercial | 131 | 1.474 | RBAC, escopo de tenant | A | parciais | tenant + navegador |
| 10 | Entregas/QR | 66 | 1.285 | ciclo de 3, câmera | A | estruturais | navegador (QR) |
| 11 | Compras restante (ciclo de workflow de PR) | 49 | 791 | ciclo de 5, recém-alterado | A | runtime de cotação/lote | estabilizar antes |
| 12 | Estoque (regularização, lotes) | 89 | 1.793 | ciclo de 4, recém-alterado | A | 5 runtimes | estabilizar antes |
| 13 | Migração de dados | 26 | 583 | Fases 3–4 em homologação | A | runtime de decisões | estabilizar antes |
| 14 | Navegação/bootstrap/`init`/`refs`, fallback RBAC | 72 + 48 + 25 | ≈2.750 | ciclo de 13, fan-out 226 | A | bootstrap resilience | por último |

### 10.4 Mapa de dependências entre scripts (namespaces)

Dependências declaradas por namespace `__EPI_*__` (publicado com `globalThis.`/`window.`/`self.__EPI_X__ = …`,
em `static/js/**` e nos scripts de nível superior `static/*.js`): **14 arestas, nenhum ciclo** — por
exemplo `views/dashboard.js → views/dashboard-scope.js` e `views/dashboard.js → views/legal-entity-fields.js`.
Os demais acoplamentos passam por **funções globais** (Annex B), invisíveis a esta análise, e por três
registros compartilhados por desenho (`__EPI_FRONTEND_HELPERS__`, `__EPI_APP_STATE__`, `__EPI_REFS__`).
Consequência: a regra de ciclos da guarda cobre o contrato por namespace — por isso todo módulo UBX
publica um namespace congelado além dos nomes legados.

### 10.5 Primeira extração da UBX-V2

`static/js/modules/shared/business/value-format.js` — `formatCurrency`, `fmtBrl`, `digitsOnly`,
`formatCnpj`, `formatCNPJ`, `parseMonthsValue`, `parsePositiveInteger`, `parseCsvList`,
`parseCsvNumberList`, `parseOptionalJson`, `normalizeSearchText`, `normalizeHexColor`, `daysUntil`,
`addDaysFromBaseDate` + namespace `__EPI_SHARED_VALUE_FORMAT__`. Carregado antes das views e do
`app.js`. `app.js`: **20.281 → 20.200 linhas**, **950 → 936 declarações**.

Prova de equivalência:
- diferencial fora do repositório (originais fatiadas do `app.js` de `main` × módulo):
  350.000 comparações por fuso em 5 fusos (São Paulo, Noronha, UTC, Tóquio, Kiritimati), 0 divergências;
  a sabotagem de um caractere é detectada;
- caracterização no repositório (`static/js/test/shared-value-format-runtime.js`): tabelas geradas
  a partir das funções originais (com `undefined`, `0` e `false` preservados), relógio fixo para
  `daysUntil`, ordem de carga e ausência no `app.js`;
- navegador real (backend + PostgreSQL descartável, `main` × branch): valores das 14 funções no
  Chromium, 14 views do master admin, CNPJ de fornecedor, lista/detalhe de PO, detalhe de requisição
  e seletor de fornecedor **idênticos**, mesmos erros de console (400 de seções opcionais e htmx
  bloqueado pelo proxy do sandbox).

Peculiaridades preservadas (mudar qualquer uma é decisão de negócio):
- `formatCnpj` × `formatCNPJ` não são equivalentes: com 14 dígitos ambas formatam; sem isso ambas devolvem
  a entrada como veio (`'123'` → `'123'`), exceto entrada vazia/nula — `''` × `'—'`. `formatCurrency` e
  `fmtBrl` são equivalentes.
- `parseMonthsValue(6.9) === 69` (o ponto é descartado); `formatCurrency('abc') === 'R$ NaN'`.
- **Defeito preexistente:** `addDaysFromBaseDate` usa meia-noite local e `toISOString()` (UTC): em
  fusos a leste de UTC devolve o dia anterior (`'2026-10-22' + 1` → `'2026-10-22'` em Tóquio). Não
  afeta o Brasil. Com dias não numéricos lança `RangeError`. Registrado, não corrigido.

### 10.6 Guarda ampliada

Além das regras da §7:

- (6) catraca de endpoints na camada UI — `static/js/views/`, `modules/<domínio>/ui/` e os scripts de
  UI de nível superior `static/*.js`; template literals contam com a sub-rota (`${id}` → `{}`) e o
  prefixo solto `'/api'` usado para concatenar também é registrado (semente: 69 entradas em 14 arquivos);
- (7) nenhum ciclo novo entre scripts; `business/`/`integrations/` sem dependência de namespace da UI;
  `business/` não lê globais — nem por `globalThis`/`window`/`self` (`.`, `?.`, `[...]`) nem os globais
  do `app.js` usados soltos (`state.`, `refs.`, `tr(`, `hasPermission(`, …) — e não usa HTTP alternativo
  (`XMLHttpRequest`, `sendBeacon`, `EventSource`, `WebSocket`);
- (8) nenhum arquivo em `modules/` acima de 500 linhas (contra um novo monólito em `shared/`).

Cada regra tem teste de sabotagem em `tests/test_app_js_ubx_boundary.py`, inclusive os desvios
apontados pela auditoria independente. **Limite honesto:** a guarda é análise por padrões, não um
analisador de fluxo. Ela barra regressões descuidadas e os idiomas conhecidos; um endpoint montado
em várias variáveis sob um prefixo já registrado no mesmo arquivo, ou uma dependência por função
global (Annex B), ainda passam. A revisão humana continua necessária.

### 10.7 Pendente para a UBX-V3 (executada na §11)

Itens 2–4 da matriz (helpers de DOM, rótulos com `tr`, gate HTTP das views); depois Relatórios,
EPIs e Usuários. Compras, Estoque e Migração só depois de estabilizados; bootstrap por último.

## 11. UBX-V3 (2026-10-26) — seis extrações incrementais

### 11.1 Base e preparação

| Repositório | `main` de partida |
|---|---|
| Corporate (`rocksbrothers-png/epi-controle`) | `8c63ea005cbf732a7bf4fea42dafa389273c4c9f` → rebase sobre `3e6fe8c592c4c738c6bc1b55d8bba2969c52d4b8` |
| SaaS (`rocksbrothers-png/epi-controle-app`) | `102064e9e8b550c5187445a936da33ab2268529f` → rebase sobre `b25147b3a28bca41d6479daf95d7cfeed1b54664` |

Durante a UBX-V3 entraram nas duas `main` dois PRs do Codex: ícone da Biblioteca de Segurança
(epi-controle#1051 / epi-controle-app#424) e navegação do alerta de validade física para os lotes
pendentes (epi-controle#1052 / epi-controle-app#425, `modules/stock/ui/pending-validity-navigation.js`
e dois ajustes em `loadPendingRegularization`). Os commits da UBX-V3 foram rebaseados sobre elas sem
conflito de código — só `index.html` e os digestos F4/F5-B foram regerados pelas ferramentas do repo,
commit a commit —, e foi conferido que o diff da UBX-V3 e o diff do Codex ficaram idênticos (fora
deslocamento de linhas). Nenhuma função tocada pelo Codex saiu do `app.js`.

UBX-V1, associação de cotações e UBX-V2 (epi-controle#1050 / epi-controle-app#423) integrados nas
duas `main`. Nenhum PR aberto no início; nenhuma branch recente fora de `main` alterava o `app.js` (os dois PRs do Codex abaixo entraram depois e foram integrados por rebase).
`static/app.js` byte-idêntico entre os dois repositórios (20.200 linhas em 8c63ea00; 20.205 após os PRs do Codex). As correções recentes de
Estoque, Compras, Migração e Biblioteca de Segurança não foram tocadas (`views/procurement.js`,
`views/safety-library.js`, `views/stock-*.js` e os módulos de migração ficaram fora do diff).

### 11.2 Método (igual em todas as etapas)

1. Funções originais fatiadas por nome do `app.js` **congelado no commit da etapa anterior**;
2. o MESMO roteiro roda sobre as originais (gera as tabelas esperadas) e sobre os módulos, em `vm`
   com DOM falso e espiões — saída, DOM, chamadas (com argumentos e ordem), requisições e erros;
3. sabotagem conferida em cada etapa (uma mudança de ordem, chave, texto ou corpo faz o teste falhar);
4. navegador real: backend + PostgreSQL descartável, `main` × etapa, master admin e admin de empresa
   (pt-BR e en-GB real via `EpiI18n.setLang`) — ids/autocomplete de campos, textos das views,
   requisições (método, caminho, query, `Authorization`, `Content-Type`) e erros de console, mais
   um fluxo de interação por domínio. **0 diferenças em todas as etapas.**

### 11.3 Etapas

| Etapa | Módulos | Saiu do `app.js` | `app.js` (linhas) | Declarações / endpoints |
|---|---|---|---:|---:|
| início (`3e6fe8c5`) | — | — | 20.205 | 936 / 121 |
| 1 — helpers de DOM | `shared/ui/form-field-identity.js` | `isViewActive`, `resolveFormFieldAutocomplete`, `describeFieldNode`, `getElementIdAttribute`, `isValidDomId`, `toSafeId`, `setElementIdAttribute`, `normalizeInvalidDomIds`, `ensureFormFieldAttributes`, `auditFormFieldIssues`, `setupFormFieldHardening` | 19.929 | 925 / 121 |
| 2 — rótulos com `tr` | `shared/ui/domain-labels.js` | `unitTypeLabel`, `formatCompanyAvailabilityText`, `employmentTypeLabel`, `allocationTypeLabel`, `outsourcedEmployeeLinkLabel`, `epiProtectionLabel`, `epiMeasureLabel` | 19.876 | 918 / 121 |
| 3 — HTTP das views | `api`, `apiOptional`, `apiWithBootstrapRetry` → `modules/api-client.js`; `api` local de 5 views delega a `globalThis.api` | os 3 delegadores | 19.865 | 915 / 121 |
| 4 — Relatórios | `reports/{business/report-filters, integrations/reports-api, ui/reports-view}.js` | filtros, render, arquivo de fichas, exportação PDF | 19.675 | 908 / 118 |
| 5 — EPIs | `shared/ui/file-data-url.js`, `epis/{business/epi-form-values, ui/epi-registration}.js` | foto, escopo de unidades, JV, edição, preparo dos valores, reset, linha | 19.420 | 892 / 118 |
| 6 — Usuários | `users/{business/user-form, integrations/users-api, ui/users-view}.js` | filtros, resumo, feedback, acesso de empresa, botões por linha, edição, reset, mudança de acesso | **19.227** | **878 / 117** |

Total: **−978 linhas** (−4,8%), **−58 declarações**, **−4 endpoints** no `app.js`; 11 módulos novos
(1.477 linhas, maior com 332). Testes de caracterização: `shared-form-field-identity-runtime.js`,
`shared-domain-labels-runtime.js`, `api-client-legacy-runtime.js`, `reports-view-runtime.js`,
`epis-registration-runtime.js`, `users-view-runtime.js` (523 → 570 testes JS sobre a `main` atual).

Etapa 6, fronteiras: `saveUser` e `deleteUser` ficam no `app.js` como orquestradores finos — o
primeiro chama `__EPI_USERS_BUSINESS__.prepareUserFormValues` (mesmas validações, ordem e mensagens)
passando o `ROLE_LABELS` **do app.js**, e ambos enviam pela integração. As regras `can*` (fallback
visual de RBAC) continuam no `app.js` e decidem os botões como antes; a autorização efetiva segue no
backend, sem nenhuma mudança.

### 11.4 Acoplamento — caiu ou só mudou de lugar?

Medido no `app.js` (`3e6fe8c5` → branch; os PRs do Codex não alteram estas contagens):

| Medida | Antes | Depois |
|---|---:|---:|
| chamadas `api(`/`apiOptional(`/`apiWithBootstrapRetry(` | 171 | 163 |
| `state.` | 992 | 922 |
| `refs.` | 1.064 | 1.026 |
| `document.` | 1.251 | 1.214 |
| `innerHTML` | 244 | 226 |
| `tr(` | 640 | 569 |
| `fetch(` cru nas views/UI (guarda, regra 9) | 9 | 4 |

O que **realmente** desacoplou:
- HTTP de Relatórios e Usuários saiu da UI para `integrations/` (sem DOM, pela guarda); as 5 views
  deixaram de ter `fetch` próprio e passam pelo cliente único;
- regras de cliente (filtros de relatório, valores do EPI, validação do usuário, corpo do PUT de
  acesso) estão em `business/` puro — sem DOM, HTTP, storage nem leitura de globais (guarda);
- cada módulo publica namespace congelado; o grafo de namespaces segue **sem ciclo**.

O que **só mudou de lugar** (dito com honestidade): as UIs extraídas ainda leem `state`/`refs` do
`app.js` (os mesmos objetos, por `__EPI_APP_STATE__`/`__EPI_REFS__`) e chamam funções globais dele
— 11 em `reports-view.js`, 19 em `epi-registration.js`, 17 em `users-view.js` (declaradas no
cabeçalho `/* global */` de cada módulo), cerca de 47 chamadas. No sentido inverso, o `app.js` faz
cerca de 84 chamadas soltas aos nomes movidos. Ou seja: `app.js` ↔ `reports-view`/`epi-registration`/
`users-view` são **ciclos reais por função global** (Annex B), que o grafo de namespaces ("0 ciclos")
não enxerga. Efeito colateral: as chamadas internas do `app.js` a esses nomes (e às 163 de `api(`)
passaram de ligação de bloco para busca em `globalThis` na hora da chamada — um script que
reatribuísse um deles interceptaria o próprio `app.js`. Para fixar isso, o teste
`extracted-globals-ownership-runtime.js` falha se qualquer arquivo de `static/` fora do módulo dono
publicar um nome extraído (exceção registrada: os três de `utils/dom.js`, achado 1, com a ordem de
carga verificada). Reduzi-lo exige mover `confirmDestructive`, as regras `can*` e o
bootstrap/`renderTables` — itens de risco alto da matriz (§10.3).

### 11.5 Guarda

Regra 9 nova: catraca de `fetch` cru na camada UI (`uiRawFetch`, semente 9 → 4 após a Etapa 3).
`--update` só remove. Sabotagem em `tests/test_app_js_ubx_boundary.py`. Os limites da §10.6 continuam,
e a auditoria independente mostrou os desta regra: não conta `fetch?.(…)`, `globalThis['fetch'](…)`,
`fetch.call(…)`, `(0, fetch)(…)`, alias (`const f = fetch`), `XMLHttpRequest`/`sendBeacon` na UI,
um `fetch` na mesma linha depois de uma string com `//`, nem arquivos fora de `views/`,
`modules/*/ui` e `static/*.js`. Ela barra o idioma comum; a revisão humana segue necessária.

### 11.6 Achados registrados (nenhum corrigido — mudar é decisão de negócio)

1. `getElementIdAttribute` diverge entre `js/utils/dom.js` (lê `node.id`) e o `app.js` (lê o
   atributo). O módulo da Etapa 1 carrega **depois** de `utils/dom.js` e mantém a versão do `app.js`,
   que era a vigente em tempo de execução.
2. `user-email` recebe `autocomplete="username"` (regra preexistente de `resolveFormFieldAutocomplete`).
3. `api-client`: headers passados pelo chamador **substituem** os montados — quem passa `headers`
   perde `Authorization`/`Content-Type`. Hoje só o portal do colaborador passa `{ headers: {} }`.
   Fixado em teste; corrigir muda comportamento.
4. `views/procurement.js` tem `fetch` próprio e **não** desembrulha `{ ok, data }`: unificar mudaria o
   contrato da tela. Proposta para decisão separada. `views/safety-library.js` mantém um `fetch` de
   contingência (Biblioteca de Segurança, fora do escopo).
5. `ROLE_LABELS` do `app.js` ≠ o de `core/constants.js` (este tem `certification_readonly`). A
   validação "Perfil inválido." do salvar usa o do `app.js`; a UI usa o de `core` só para os 8 rótulos
   do filtro, iguais nos dois. Ambos fixados em teste.
6. `confirmDestructive` é `async function` de bloco (não global) — por isso `deleteUser` ficou no
   `app.js`. Movê-lo para `shared/ui` é o próximo passo natural.
7. Validação da Etapa 6 no navegador: o salvar de usuário mostra "Campo obrigatório: employee_id_code"
   para perfis que não exigem colaborador — comportamento idêntico em `main` (validação HTML/genérica
   preexistente), registrado para triagem.
8. Continuam valendo: `addDaysFromBaseDate` em fusos a leste de UTC (§10.5) e os limites da guarda.
9. Fallback removido das views (Etapa 3): em `main`, o `api` local de `fichas`/`profile`/`purchases`/
   `employee-portal` caía num `fetch` **sem JWT** se `globalThis.api` ainda não existisse; agora vai
   sempre ao cliente autenticado (carregado antes). Caso-limite: se `api-client.js` não carregar, essas
   quatro lançam `TypeError` síncrono em vez de devolver promessa rejeitada. No SaaS, o
   `views/feedback-detail.js` tinha o mesmo wrapper com fallback — removido na Etapa 3 do SaaS
   (passa a chamar `globalThis.apiFetch`, como no Corporate; `api` só delegava a `apiFetch`), e o
   arquivo ficou byte-idêntico ao do Corporate.
10. CodeQL no PR (código movido aparece como novo): **corrigido**, sem efeito em valor legítimo —
    `renderEpiPhotoPreview` passou a escapar a foto no atributo `src` (XSS armazenado se
    `epi_photo_data` tivesse aspas; data URL base64 sai idêntica, teste em
    `epis-registration-runtime.js`), e o par `nearestFormId`/`formId` sobrescrito de
    `describeFieldNode` foi removido (valia o segundo; mesma ordem de chaves e mesmo objeto).

### 11.8 Auditoria independente (adversarial)

Feita por um agente separado, só leitura, sobre a série completa. **Nenhum P0/P1.** Conferido: as
58 funções removidas casadas por AST com as versões dos módulos (53 idênticas; 5 mudadas de propósito
— `collectReportFilters`, `renderReports`, `loadArchiveReports`, `exportReportPdf`, `updateUserAccess`
— revisadas à mão: ordem e mensagens de validação, URLs, query, ordem das chaves do JSON, escopo do
`try` e caminhos de 403 iguais); o resto do `app.js` idêntico fora `saveUser`, `deleteUser` e a lista
do `Object.assign`; resolução de cada nome antes de bloco; nomes que viraram globais sem colisão;
tabelas de caracterização reproduzidas a partir das originais (0 divergências); literais e U+00AD;
baseline só encolheu; Estoque, Compras, Migração e Biblioteca intocados. Os P2/P3 apontados
(base defasada, digestos de paridade, limites da regra 9, ligação por `globalThis`, fallback das
views, ciclo por função global) foram tratados acima: rebase, mesmos commits no SaaS, registro dos
limites, teste de dono único e a correção da §11.4.

### 11.7 Próximos módulos recomendados

1. `confirmDestructive` + diálogos → `shared/ui` (destrava `deleteUser` e outras remoções);
2. Colaboradores/terceirizados (item 8 da §10.3), com a mesma caracterização;
3. regras `can*` → `modules/auth/business` (puras, por parâmetro), sem tocar o backend;
4. Empresas/Unidades/CNPJ (risco alto: escopo de tenant) só com teste de isolamento por empresa;
5. Compras, Estoque e Migração só depois de estabilizados; bootstrap/`init`/navegação por último.

## 12. UBX-V4 (2026-10-26) — diálogos, Colaboradores/Terceirizados e regras `can*`

### 12.1 Base e preparação

| Repositório | `main` de partida |
|---|---|
| Corporate (`rocksbrothers-png/epi-controle`) | `7694bef196aaf1c035d11a400c080286588a301e` |
| SaaS (`rocksbrothers-png/epi-controle-app`) | `053f0749a2aafe26315739ced56cf1f0d70433d3` |

UBX-V3 integrada nas duas `main` (epi-controle#1053 / epi-controle-app#426); `app.js` byte-idêntico
(19.227 linhas, 878 declarações, 117 endpoints). Depois dela só entraram atualizações de dependências
(dependabot). Internacionalização: 1.751 chaves alinhadas nos cinco idiomas (pt-BR, en-GB, es-ES,
fr-FR, nb-NO), idênticas entre Corporate e SaaS; as branches de tradução existentes são de junho a
agosto e estão paradas — nenhum trabalho de i18n paralelo a coordenar. Nenhuma branch do Codex tocada.

### 12.2 Etapas

| Etapa | Módulos | `app.js` (linhas) | Declarações / endpoints |
|---|---|---:|---:|
| início (`7694bef1`) | — | 19.227 | 878 / 117 |
| A — diálogos | `shared/ui/dialogs.js` (`confirmDestructive`, `getFocusableElements`, `openModal`, `closeModal`, `bindModalKeyboard` + WeakMaps privados); `deleteUser` → `users/ui/users-view.js` | 19.159 | 870 / 117 |
| B1 — Colaboradores | `employees/{business/employee-rules, integrations/employees-api, ui/employees-view}.js` | 18.928 | 850 / 117 |
| B2 — Terceirizados e Prestadores | `outsourced/{integrations/outsourced-api, ui/outsourced-companies-view, ui/outsourced-company-requests-view, ui/outsourced-employees-view}.js` | 18.185 | 814 / 112 |
| C — regras `can*` | `auth/{business/access-rules, ui/access-context}.js`; `canAccessView` vira adaptador | **18.106** | **798 / 112** |

Total: **−1.121 linhas** (−5,8%), **−80 declarações**, **−5 endpoints**; 10 módulos novos (1.669 linhas, maior
com 443). Ficaram no `app.js`, de propósito: `archiveOutsourcedEmployee` (depende de `archiveEntityRecord`,
`async` de bloco), `canAccessView` (adaptador: os mapas `VIEW_*` são usados também por `showView`/menus),
`canViewConfiguration` e `canManageStockConfig` (só delegam), `hasPermission` (central; não alterado).
`hasConfigurationAccess` virou adaptador da mesma regra pura usada por `canAccessView('configuracao')` —
fonte única (achado da auditoria; coberto pela matriz RBAC).

### 12.3 Validação

- Caracterização gerada das funções ORIGINAIS de cada etapa (fatiadas do `app.js` do commit anterior,
  dentro de um bloco com as constantes de bloco de que dependem): diálogos 21 cenários, Colaboradores 42,
  Terceirizados 87 (com e sem os módulos de regras puras reais). Sabotagem conferida em todas; cada
  sabotagem não detectada virou cenário (perfil Gestor de EPI no escopo por Unidade; valores de
  visibilidade "falsos" não booleanos; permissões que só vêm do backend, como `employees:transfer`).
- **RBAC antes × depois:** `static/js/test/access-rules-runtime.js` compara as decisões das regras
  originais (trechos congelados em `static/js/test/fixtures/app-before-ubx-v4-c.js.txt`) com as novas
  numa matriz de 11 atores (9 perfis, perfil desconhecido, sem usuário) × 5 conjuntos de permissões
  (perfil, vazia → fallback real de `ROLE_PERMISSIONS`, só leitura, arbitrária, todas) × 30 alvos ×
  todas as views × 7 estados de visibilidade de módulos: **23.320 decisões (4.488 concessões,
  18.832 negações), 0 divergências**. Nenhuma permissão ampliada; a matriz RBAC do backend não foi tocada.
- Navegador real (backend + PostgreSQL descartável, antes × depois de cada etapa): confirmação
  (Escape/Enter/cancelar/OK), modal real (foco, Tab, Escape), remoção de usuário, cadastro/edição/lote/CSV
  de Colaboradores, cadastro/edição/promoção de empresa terceirizada, colaborador terceirizado e headcount,
  menus por perfil e botões por linha — idênticos. A única variação dos smokes gerais é a corrida conhecida
  do pré-carregamento de `/api/i18n/en-GB`, que oscila também entre duas execuções do mesmo lado.
- i18n: nenhum texto novo — todos os literais dos módulos da V4 já existiam no `app.js` (verificado por
  tokenização); chaves e fallbacks inalterados; CA/CE/CPF intocados.

### 12.4 Acoplamento

| Medida no `app.js` | `7694bef1` | branch |
|---|---:|---:|
| chamadas `api(`/`apiOptional(`/`apiWithBootstrapRetry(` | 163 | 152 |
| `hasPermission(` | 101 | 76 |
| `state.` | 922 | 839 |
| `refs.` | 1.026 | 987 |
| `document.` | 1.214 | 1.183 |
| `innerHTML` | 226 | 213 |
| `tr(` | 569 | 524 |

Desacoplou de verdade: as regras de acesso da interface viraram negócio puro testável sem DOM nem estado
(contexto explícito `{ actor, permissions }`); o HTTP de Colaboradores e Terceirizados está em
`integrations/`; a seleção em lote tem um dono (o módulo) e o `app.js` a lê pelo namespace. Continua
acoplado (dito com honestidade): as UIs extraídas ainda chamam funções globais do `app.js`
(`hasPermission`, `requirePermission`, `showView`, `setFormSubmitLabel`, …) e o `app.js` chama as delas —
ciclo por função global, invisível ao grafo de namespaces (§11.4). O grafo de namespaces segue sem ciclos,
mas também há dependências mútuas por função global ENTRE módulos: a UI de empresas terceirizadas chama a
de colaboradores terceirizados (`syncOutsourcedEmployeeCompanySelect`, `renderOutsourcedEmployees`) e
vice-versa (`outsourcedCompaniesViewHelpers`), e a UI de Colaboradores chama `isContractedVinculoJs`.

### 12.5 Achados (registrados; nenhum corrigido — mudar é decisão de negócio)

1. **`toggleEmployeeUnitLink` chama `loadEmployees()`, que não existe** em lugar nenhum: depois do POST
   bem-sucedido o `catch` mostra "loadEmployees is not defined" e a lista não re-renderiza. Preservado
   e fixado em teste; correção sugerida: chamar `loadBootstrap()` (ou o loader real) — decisão separada.
2. `canManageUsers`, `canManageEpi` e `canViewReports` não têm chamador no frontend (código morto
   preservado como global).
3. `globalThis.hasPermission` é definido por `modules/permissions-rt.js` com outra assinatura
   (`(roleOrPermsList, permission)`) e sobrescrito pelo `hasPermission(permission)` do `app.js` no carregamento;
   o adaptador de acesso não depende de nenhum dos dois (usa a lista ativa direto).
4. Depois de cadastrar uma empresa terceirizada a lista não recarrega até reabrir a tela (comportamento
   igual em `main`, observado no smoke).
5. No smoke de Colaboradores, após "Editar" o snapshot do formulário veio sem os valores (igual em `main`);
   a triar — pode ser o reset de navegação de `showView` (F5-B) atuando depois da edição.
6. Continuam valendo os achados da §11.6.

### 12.6 Auditoria independente (adversarial)

Agente separado, só leitura, sobre `61593f2a`. **Nenhum P0/P1.** Conferido: o resto do `app.js` igual token a
token (834 × 834 instruções; só `canAccessView` e a linha de `employeesBulk` mudam); nenhum identificador
solto; nenhuma leitura de nome de bloco do `app.js` nos módulos; sem colisão de nomes; ordem de carga do lote;
RBAC equivalente — fixture fiel ao original e fuzz diferencial próprio de 680.000 chamadas (usuário nulo,
permissão como string com espaços, visibilidade não booleana, views `constructor`/`__proto__`/`''`), 0
diferenças; contratos HTTP idênticos (inclusive o que fica dentro/fora do `try`); diálogos equivalentes;
tabelas de caracterização regeneradas das originais com 0 diferenças; baseline da guarda só encolheu;
métricas da §12.4 reproduzidas. P2/P3 tratados: regra de configuração unificada (acima); dependências
mútuas entre módulos registradas (§12.4); contagem de módulos e comentário de `employees-view.js` corrigidos.
Registrados como risco residual:

- os módulos chamam `hasPermission` solto, que só é a versão do `app.js` porque ela sobrescreve (Annex B) o
  `globalThis.hasPermission(roleOrPermsList, permission)` de `modules/permissions-rt.js`; se a do `app.js`
  virar `const`/`async` ou carregar antes, os gates de Terceirizados passam a negar tudo (falha fechada,
  nunca amplia);
- `canAccessView`/`hasConfigurationAccess` dependem de `modules/auth/*` sem fallback: se um desses scripts não
  carregar, a navegação nega tudo (falha fechada);
- os digestos de paridade F4/F5-B foram re-baselinados: o SaaS recebeu exatamente os mesmos commits
  (epi-controle-app#433), com os mesmos digestos;
- os testes estruturais Python de Terceirizados leem `app.js` + módulos juntos; quem barra uma cópia voltando
  ao `app.js` são os testes JS e a guarda (`extracted`).

### 12.7 Próximos candidatos (UBX-V5, não iniciada — requer autorização)

1. Corrigir/decidir os achados 1, 4 e 5 acima (são comportamento, fora de refatoração pura);
2. `archiveEntityRecord`/arquivamento genérico (`ARCHIVAL_ENTITIES`) → módulo próprio (destrava
   `archiveOutsourcedEmployee`);
3. Empresas/Unidades/CNPJ (risco alto: escopo de tenant), com o mesmo teste de matriz por empresa;
4. mapas `VIEW_*` + `showView`/menus (navegação) — último bloco antes do bootstrap.

## 13. UBX-V5, Etapa 1 (2026-10-27) — arquivamento genérico

Base: Corporate `63da879f` / SaaS `0ea3cb08` (`main` com FIX-COLAB-TERC-V1 e FIX-NAV-REFRESH-V1 integradas;
`app.js` idêntico byte a byte nos dois). Refatoração pura: sem mudança de backend, rota, corpo HTTP, permissão,
regra de negócio, texto ou chave i18n.

### 13.1 O que saiu do `app.js`

| Destino | Conteúdo |
|---|---|
| `modules/archival/business/archival-rules.js` (233) | `ARCHIVAL_ENTITIES` (congelado, `path` → `resource`), `UNIT_PURGE_RECORD_LABELS`, filtro único das listas de arquivados (Unidades e genérico eram cópias), normalização dos filtros, quem vê cada botão (`canManageArchived`, `canPurgeArchived`, `canManageArchivedUnits`), retenção/bloqueio jurídico, linhas do resumo de exclusão e nome de confirmação. Puro. |
| `modules/archival/integrations/archival-api.js` (96) | As 25 chamadas (4 recursos × listar/arquivar/desarquivar/pedir, cancelar e confirmar exclusão + `archival-state` do EPI), com caminho e método literais: o contrato front↔back (`tests/test_frontend_api_contract.py`) agora confere todas — antes, `${cfg.path}/…` ficava fora dele. |
| `modules/archival/ui/archival-view.js` (257) | `_epiArchivalPreflight`, `archiveEntityRecord`, `loadArchivedRecords`, `formatArchivedRecordRow`, `renderArchivedRecords`, `syncArchivedRecordsFilters`, `restoreArchivedRecord`, `purgeArchivedRecord` e as células comuns da linha (retenção e selos). |
| `modules/archival/ui/unit-archival-view.js` (164) | `archiveUnit`, `loadArchivedUnits`, `formatArchivedUnitRow`, `renderArchivedUnits`, `syncArchivedUnitsFilters`, `restoreArchivedUnit`, `purgeArchivedUnit`. |
| `modules/outsourced/ui/outsourced-employees-view.js` | `archiveOutsourcedEmployee` (ficava no `app.js` só porque `archiveEntityRecord` era `async` de bloco). |
| removido | `deleteRegistryEntity` (código morto, sem chamadores — registrado na FIX-NAV-REFRESH-V1). |

As funções `async` eram de bloco e agora são globais publicadas pelos módulos (o `app.js` as chama por nome em
`showView`, `VIEW_FILTER_RESET`, `limparFiltrosArquivados` e nos listeners do `init`, sempre em tempo de
execução). As correções da FIX-COLAB-TERC-V1 (lista de Empresas recarregada, `preserveView`, nome de confirmação
das Empresas) e da FIX-NAV-REFRESH-V1 (`runExclusiveMutation`, `refreshAfterMutation`, `coalesceLoad`, gravação
em `try` próprio) estão preservadas e cobertas pelos mesmos testes.

### 13.2 Métricas

| Métrica | Antes | Depois |
|---|---|---|
| `app.js` (linhas, `wc -l`) | 18.167 | 17.638 (−529) |
| Declarações no `app.js` (guarda) | 798 | 778 (−20) |
| Endpoints literais no `app.js` | 112 | 108 (−4) |
| Módulos UBX criados | — | 4 (`archival/business`, `integrations`, 2 × `ui`) |
| Maior módulo novo | — | 257 linhas (limite 500) |
| Ciclos entre scripts | 0 | 0 |
| Testes JS | 644 | 646 (+2 do novo runtime; os de FIX-COLAB-TERC/FIX-NAV-REFRESH passam a carregar os módulos reais) |

Dependências eliminadas: o arquivamento não lê mais nada de bloco do `app.js` (estado e `refs` via
`__EPI_APP_STATE__`/`__EPI_REFS__`, helpers via globais publicados); `archiveOutsourcedEmployee` deixou de prender
o módulo de Terceirizados ao `app.js`; os filtros duplicados (Unidades × genérico) viraram uma regra só. Nenhuma
dependência nova do negócio/integração para a UI (guarda: camadas OK).

### 13.3 Equivalência

`static/js/test/archival-view-runtime.js` roda **214 cenários** contra os módulos e contra as funções originais
(`fixtures/app-before-ubx-v5-archival.js.txt`: cada declaração copiada literalmente de `63da879f`, sem os
comentários de seção e com `ARCHIVAL_ENTITIES` ao lado de `UNIT_PURGE_RECORD_LABELS`), no mesmo ambiente, e exige
resultado idêntico: chamadas HTTP (método, caminho, corpo), diálogos, prompts, alertas, toasts, recargas
(bootstrap com `preserveView`, Empresas, listas), estado final de listas e filtros e o HTML das tabelas.
Cobre 6 papéis × 5 filtros na renderização, tabela ausente e vazia, carga com/sem permissão, falha e o
comportamento herdado de `updatePermission.replace(':update', ':view')` (só a 1ª ocorrência), e arquivar,
desarquivar e excluir para os 4 tipos, um tipo desconhecido e Unidades — ok, cancelar, motivo vazio/nulo,
falha da gravação, falha da recarga, sem permissão, registro ausente, clique duplo, pré-voo do EPI (falha,
vínculos, sem saldo bloqueável, sem motivo, cancelado), nome fantasia na confirmação e sessão sem usuário no meio
da exclusão. Também registra as chaves de `runExclusiveMutation`/`coalesceLoad` e a ordem das chaves das
opções HTTP. A referência não pode
quebrar (nenhum cenário com exceção).

Sabotagem: 17 mutações nos módulos (papéis de exclusão e de gestão, filtro `outsourced_only`, `replaceAll` na
permissão de leitura, ordem do nome de confirmação, limite de retenção, recarga de Empresas na exclusão,
atualização do Estoque Bloqueado, guarda de registro ausente, `preserveView` das Unidades, papel das Unidades,
recarga fora de `refreshAfterMutation`, método HTTP, chave de `coalesceLoad`, chave de `runExclusiveMutation`,
id do ator lido fora do `try`) — **todas detectadas**. A do `replaceAll` e as três últimas só passaram a ser
detectadas depois dos cenários `soLeituraSimplificada` e `semUsuario` e do registro das chaves (achados P3 da
auditoria, §13.6).

Navegador (Chromium, 5 idiomas): `fix_colab_terc.py` 40/40 e `fix_nav_refresh.py` 35/35 contra o código
extraído. Os idiomas não mudam: nenhum texto ou chave foi alterado, só a origem das chamadas a `tr()`.

### 13.4 Mudança deliberada mínima

`archivalConfig(kind)` só aceita chaves próprias (`hasOwnProperty`): antes, `ARCHIVAL_ENTITIES['constructor']`
devolvia uma função do protótipo. Nenhum chamador passa esse valor (os `kind` vêm de `data-archived-*` que o
próprio front escreve); o efeito é recusar em vez de quebrar.

### 13.5 Riscos residuais

- As funções passaram de bloco para globais: um script que declare o mesmo nome depois dos módulos as
  sobrescreveria. A guarda (`extracted`) barra o nome voltando ao `app.js`;
  `extracted-globals-ownership-runtime.js` só pega `globalThis.nome =`/`globalThis['nome'] =`, não o laço
  `globalThis[name] = fn` dos módulos, então uma reexportação por outro módulo não seria apontada. Hoje nenhum
  outro script declara ou publica esses nomes (conferido pela auditoria). `_epiArchivalPreflight`,
  `formatArchivedRecordRow` e `formatArchivedUnitRow` constam de `extracted` mas não são mais globais (só nos
  namespaces); `applyArchivedUnitsFilters` e as duas `format*Row` eram globais (Annex B) e deixaram de ser —
  nenhuma referência fora de testes/docs, inclusive em `flutter/`.
- `loadArchivalPolicy` (configuração da política) ficou no `app.js`: é domínio de configuração, vai com a
  Etapa 2/3.
- O teste Python de paridade de permissões (web × Flutter) e os testes estruturais de arquivamento passaram a
  ler `archival-rules.js`/os módulos; quem barra uma cópia voltando ao `app.js` são o teste JS e a guarda.

### 13.6 Auditoria independente

Agente separado, só leitura, sobre `d182f659`/`9d04c618` (e o ajuste de CodeQL `fb07349d`/`28bf15a`). **Nenhum
P0/P1/P2.** Conferido de forma independente:

- equivalência linha a linha das 25 chamadas HTTP (método, caminho, query, ordem das chaves do corpo), diálogos,
  `alert` × `showToast`, fronteiras de `try`, recargas, papéis e HTML;
- cada declaração do fixture idêntica à de `63da879f`;
- resolução de nomes (bloco × Annex B, provado em `vm`), ordem de carga e ausência de colisão;
- regras de camada, contrato HTTP e `filterByUserCompany` em todas as listas;
- paridade SaaS byte a byte;
- 20 mutações próprias: 17 detectadas, 2 sobreviventes (renomear chaves) e 1 controle neutro.

Os 7 achados P3 foram tratados no PR:

- id do ator lido uma vez fora do `try` na exclusão: voltou a ser lido em cada chamada, como no original, com
  cenário `semUsuario`;
- delta de linhas corrigido;
- cobertura real do teste de propriedade dos globais;
- helpers que deixaram de ser globais;
- `deleteRegistryEntity` na §4;
- descrição do fixture;
- chaves de execução única e de leitura coalescida agora registradas pelo teste, de modo que as duas mutações
  sobreviventes passam a ser detectadas.

## 14. UBX-V5, Etapa 2 — fatia 1 (2026-10-27): Unidades e CNPJ

Base: Corporate `4aca4ada` / SaaS `58235935` (`main` com a Etapa 1 integrada; `app.js` idêntico nos dois).
Refatoração pura: sem mudança de backend, rota, corpo HTTP, permissão, regra de negócio, texto ou chave i18n.
Ordem autorizada da Etapa 2: Unidades e CNPJ → Empresas → Minha Empresa → Comercial (este após a I18N-FULL-V1).

### 14.1 O que saiu do `app.js`

| Destino | Conteúdo |
|---|---|
| `modules/legal-entities/integrations/legal-entities-api.js` (21) | Inativação de CNPJ (`DELETE /api/legal-entities/<id>?actor`), com caminho e método literais (agora conferida pelo contrato front↔back). Cadastro e edição seguem pelo `saveSimpleForm` do `app.js`. |
| `modules/legal-entities/ui/legal-entities-view.js` (284) | Seletores de vínculo jurídico (`legalEntityHelpers`, `legalEntitiesForCompany`, `unitLegalEntityLabel`, `legalEntityOptionsHtml`, `syncUnitLegalEntityOptions`, `syncReportLegalEntityOptions`) e a tela de CNPJs (`legalEntitiesViewHelpers`, `renderLegalEntities`, `formatLegalEntityRow`, `syncLegalEntitiesFilters`, `syncLegalEntityCompanyField`, `setLegalEntityFormMode`, `resetLegalEntityForm`, `startEditLegalEntity`, `deactivateLegalEntity`). |
| `modules/units/business/unit-rules.js` (29) | Filtro da lista de Unidades e Unidades por empresa. Puro. |
| `modules/units/ui/units-view.js` (89) | `unitsForSearchByCompany`, `syncUnitsSearchFilters`, `applyUnitsFilters`, `formatUnitTableRow`, `formatUnitOption`, `startEditUnit`. A tabela continua montada em `renderTables` (app.js). |

As regras puras já existentes (`js/views/legal-entity-fields.js`, `js/views/legal-entities-view.js`) não mudaram:
o I18N-FULL-V1 (Codex, ainda aberto) altera `js/views/legal-entities-view.js`, e mexer nele agora criaria
conflito. Nenhuma das 21 funções extraídas é alterada por aquele PR (conferido hunk a hunk sobre a base dele).
Todas eram globais do `app.js` (Annex B), exceto `deactivateLegalEntity` (`async` de bloco); continuam
publicadas com os mesmos nomes — `modules/employees`, `modules/reports` e o `app.js` as chamam.

### 14.2 Métricas

| Métrica | Antes | Depois |
|---|---|---|
| `app.js` (linhas, `wc -l`) | 17.638 | 17.342 (−296) |
| Declarações no `app.js` (guarda) | 778 | 757 (−21) |
| Endpoints literais no `app.js` | 108 | 107 (−1) |
| Módulos UBX criados | — | 4 (`legal-entities/integrations`, `legal-entities/ui`, `units/business`, `units/ui`) |
| Maior módulo novo | — | 284 linhas (limite 500) |
| Ciclos entre scripts | 0 | 0 |
| Testes JS | 646 | 648 (+2 do novo runtime) |

Dependências eliminadas: a tela de CNPJs e a edição de Unidade não leem mais nada de bloco do `app.js` (estado e
`refs` via `__EPI_APP_STATE__`/`__EPI_REFS__`); o filtro de Unidades virou regra pura com os filtros por
parâmetro. Nenhuma dependência nova de negócio/integração para a UI.

### 14.3 Equivalência

`static/js/test/units-legal-entities-runtime.js` roda **102 cenários** contra os módulos e contra as funções
originais (`fixtures/app-before-ubx-v5-units-legal-entities.js.txt`: cada declaração copiada literalmente de
`4aca4ada`), no mesmo ambiente, com e sem as regras puras carregadas (fallbacks). Compara chamadas (API,
`confirm`, `alert`, `loadBootstrap`, rótulo do botão, navegação, `populateSelect`, `renderTables`), campos e
formulários, HTML das tabelas e filtros. Cobre permissões de editar/inativar, CNPJ inativo e único ativo, filtros
da tela, campo de empresa (Master × demais × sem nome × sem elementos), modo de edição, reset, edição com e sem
campo de empresa/CNPJ, inativação (ok, cancelada, sem permissão, inexistente, falha da API e da recarga),
seletores de CNPJ de Unidade e Relatórios (empresa do campo × do usuário, seleção mantida × descartada) e
Unidades (busca por empresa, filtros, linha com/sem gestão, opção, edição). 0 divergências; a referência não
quebra em nenhum cenário.

Sabotagem: 19 mutações nos módulos (`activeOnly`, papel do Master, recarga com `preserveView`, situação na edição,
permissão de inativar, campo de empresa habilitado, confirmação ignorada, seleção anterior não validada, HTML sem
escape, método HTTP, caixa do tipo de Unidade, Unidades sem empresa no filtro, escopo `filterByUserCompany`, coluna de CNPJ,
sincronização do CNPJ na edição, filtros sem minúsculas, e as três que a auditoria achou sobreviventes: escape da
coluna de CNPJ das Unidades, ordem campo de empresa × valor na edição, id não limpo no "Novo CNPJ") — **todas
detectadas**. Cinco só passaram a ser detectadas depois de aproximar o ambiente falso do DOM: reescrever as opções
limpa o valor, trocar as opções seleciona a primeira, `form.reset()` não limpa o id oculto, o `company_id` do
formulário é o próprio `#legal-entity-company`, mais uma Unidade com tipo em maiúsculas e outra com HTML no rótulo
do CNPJ.

Navegador (Chromium, 5 idiomas): `scripts/browser/ubx_units_legal_entities.py` (novo, roda no workflow
*Colaboradores and outsourced browser regression*) — tela de CNPJs (lista só ativos, campo de empresa desabilitado
fora do Master, editar preenche o formulário
inclusive a situação, "Novo CNPJ" volta a cadastrar), inativação (confirmação + `DELETE` com o ator) e Unidades
(coluna de CNPJ, filtro por nome, edição com o CNPJ vinculado sem sair da tela): **15/15**, e 15/15 também contra a
`main` (mesmo comportamento antes e depois). `fix_colab_terc.py` 40/40 e `fix_nav_refresh.py` 35/35 continuam.

### 14.4 Observações e riscos residuais

- Comportamento herdado preservado, não corrigido: `syncUnitsSearchFilters` guarda o tipo em minúsculas e o filtro
  compara com o tipo do registro sem normalizar; uma Unidade com tipo em maiúsculas nunca casaria. Os tipos
  cadastrados hoje são minúsculos.
- O novo harness acusou um erro de página que já existe na `main` e nos harnesses da FIX: o fixture base responde
  `/api/reports` com um payload genérico e `renderReports` quebra ao montar o resumo. É do fixture, não do produto
  (o backend sempre manda `deliveries`); o harness novo responde no formato real e exige zero erros de página.
- `deactivateLegalEntity` continua recarregando com `loadBootstrap()` sem `preserveView` (grupo D da
  FIX-NAV-REFRESH-V1, fora do escopo desta refatoração).
- O I18N-FULL-V1 altera `UNIT_PURGE_RECORD_LABELS`, que a Etapa 1 moveu para `archival-rules.js`: o Codex terá
  conflito ao atualizar a branch dele (aviso registrado no relatório da etapa).

### 14.5 Auditoria independente

Agente separado, só leitura, sobre `131bca79`/`5000626`. **Nenhum P0/P1/P2.** Conferido de forma independente:

- equivalência linha a linha contra `4aca4ada` (escrita no DOM e sua ordem, permissões, chamada HTTP, `confirm`,
  `alert`, `loadBootstrap()` sem argumentos, escape, fallbacks sem as regras);
- fixture idêntico declaração a declaração (comparação por AST);
- só as 21 declarações saíram do `app.js` (AST antes × depois);
- resolução de nomes (inclusive `hasPermission` de um argumento, que o `app.js` sobrescreve pelo Annex B) e todos os
  chamadores; nenhum outro script publica esses nomes;
- isolamento por empresa e campo de empresa fora do Master;
- paridade SaaS byte a byte;
- conflitos com o I18N-FULL-V1 (`624d8915`): os mesmos 9 arquivos e hunks da Etapa 1, nenhum novo —
  `formatUnitOption`/`syncReportLegalEntityOptions` caem dentro de hunks que já existiam. Ao resolver, o Codex
  precisa descartar a cópia dessas duas do lado dele; a guarda e o teste "voltou ao app.js" acusam o engano.

Achados P3 e tratamento:

- 3 mutações (de 32 do auditor) passavam pelo teste de caracterização: escape da coluna de CNPJ, ordem na edição e
  id no reset. O ambiente falso foi aproximado do DOM (§14.3) e as três passaram a ser detectadas. A quarta
  sobrevivente é equivalente (`mode !== 'edit'` × `mode === 'create'` para os únicos valores usados).
- O harness Chromium não conferia o campo de empresa fora do Master: passou a conferir (desabilitado, empresa da
  conta).
- Registrado como risco residual, sem mudança: se `unit-rules.js` ou `legal-entities-api.js` não carregar,
  `applyUnitsFilters` lança (e `renderTables` aborta) e inativar mostra um `alert` com o `TypeError` — antes tudo
  estava num arquivo só. É o mesmo padrão aceito na Etapa 1; a ordem de carga é conferida pelo teste de contrato.
- Preexistente, preservado: `formatUnitTableRow`/`formatUnitOption` interpolam nome, empresa e cidade da Unidade
  sem escape (como no `app.js`). Correção de segurança, se desejada, vai num PR próprio.
- Os testes do harness ainda não cobrem os seletores de CNPJ de Colaboradores e Relatórios nem o listener de troca
  de empresa da Unidade (cobertos pelo teste de caracterização).

## 15. UBX-V5, Etapa 2 — fatia 2 (2026-10-27): Empresas

Base: Corporate `a2358206` / SaaS `c6f6d687` (`main` com Unidades e CNPJ integradas; `app.js` idêntico nos dois).
Refatoração pura: sem mudança de backend, rota, corpo HTTP, permissão, regra de negócio, texto ou chave i18n.

### 15.1 O que saiu do `app.js`

| Destino | Conteúdo |
|---|---|
| `modules/companies/business/company-rules.js` (93) | Contagens do resumo, tom do selo de licença, risco de uso (no limite × próxima do limite), corpos de gravação da empresa (cadastro/edição e ativar/inativar, mesmas chaves e padrões) e as regras do suporte auditado de logotipo (justificativa ≥ 10, tipos de imagem). Puro. |
| `modules/companies/integrations/companies-api.js` (29) | `POST /api/companies`, `PUT /api/companies/<id>`, `POST /api/companies/<id>/support-update`, com caminho e método literais (o `PUT`/`POST` condicional do `saveCompany` virou dois ramos literais, agora conferidos pelo contrato front↔back). |
| `modules/companies/ui/companies-view.js` (294) | `getCompanyFormField`, `setCompanyFieldValue`, `readCompanyFieldValue`, `renderCompaniesSummary`, `companyStatusBadges`, `companyUsageText`, `renderCompanyDetails`, `companyRowActions`, `formatCompanyRow`, `renderCompanies`, `resetCompanyForm`, `startEditCompany`, `openCompanyLogoEditor`, `saveCompany`, `toggleCompany`. |

Ficam no `app.js`: `companyLogoSrc`/`companyLogoMarkup` (compartilhados por topo, Comercial e Fichas — vão para
`shared/` numa fatia própria), `formatCompanyCurrency` e `updateTopbarCompanyBadge` (alterados pelo I18N-FULL-V1;
nenhuma das 15 funções extraídas é alterada por aquele PR, conferido hunk a hunk sobre a ponta `454bee68`) e os
filtros do Comercial. `companyUsageText` não tem chamador, mas era global (Annex B) e continua publicada.
`saveCompany` lê `state.user.id` antes do formulário, como o original (sem sessão, falha antes de ler os campos).

### 15.2 Métricas

| Métrica | Antes | Depois |
|---|---|---|
| `app.js` (linhas, `wc -l`) | 17.342 | 17.120 (−222) |
| Declarações no `app.js` (guarda) | 757 | 742 (−15) |
| Endpoints literais no `app.js` | 107 | 106 (−1) |
| Módulos UBX criados | — | 3 (`companies/business`, `integrations`, `ui`) |
| Maior módulo novo | — | 294 linhas (limite 500) |
| Ciclos entre scripts | 0 | 0 |
| Testes JS | 648 | 650 (+2 do novo runtime) |

### 15.3 Equivalência

`static/js/test/companies-view-runtime.js` roda **53 cenários** contra os módulos e contra as funções originais
(`fixtures/app-before-ubx-v5-companies.js.txt`, cada declaração copiada literalmente de `a2358206`): resumo, lista e
detalhes por permissão, área comercial, visibilidade e seleção; selos e ações de linha para cada estado de licença
e uso; campos do formulário presentes/ausentes (com o `console.error` do original); reset; edição; gravação (criar
com/sem Administrador Geral inicial, editar, empresa incompleta, campos ausentes, sem permissão, falha da API, sem
sessão); ativar/inativar; logotipo por suporte (ok, SVG, tipo inválido, sem arquivo, falha da API, justificativa
curta/vazia/cancelada/exatamente 10, vários arquivos, não-Master, empresa inexistente), mais sem sessão com campos
ausentes (fixa a ordem de leitura) e empresa inativa sem o campo de status. 0 divergências; a referência não quebra.

Sabotagem: 24 mutações — 23 detectadas; a restante é equivalente (forçar os campos do Administrador Geral também na
edição: chegam `undefined` e `JSON.stringify` os descarta, o corpo enviado é o mesmo). Quatro delas (ordem ator ×
formulário, `?? 1` × `|| 1`, justificativa vazia, primeiro arquivo) só passaram a ser detectadas com os cenários
acrescentados após a auditoria (§15.5).

Navegador (Chromium, 5 idiomas): `scripts/browser/ubx_companies.py` (novo, no workflow *Colaboradores and
outsourced browser regression*, cujo limite passou de 20 para 30 minutos com quatro harnesses) — lista/resumo/
detalhes, editar e gravar (`PUT` com os valores comerciais atuais e sem o Administrador Geral), cadastrar (`POST`
com o Administrador Geral) e inativar (`PUT` com `active: 0`, sem diálogos): **20/20**, e 20/20 também contra a `main`.
O fixture aceita `active: ''`; o harness fixava esse valor com o marcador `KNOWN-DEFECT` (§15.4), para que a correção
aparecesse como falha esperada, e não passasse em silêncio. Com a correção da §15.4 ele passou a exigir `active: '1'`
ao editar e `active: '0'` ao cadastrar escolhendo "Inativa".

### 15.4 Defeito preexistente encontrado (fora do escopo da refatoração; corrigido à parte)

Corrigido à parte: o `value` das opções no PR da §15.4, e o carregamento do estado (`?? 1` em Empresas e no
Comercial, que abriam empresa inativa como ativa) em FIX-EMPRESAS-ACTIVE-V1 — ver `docs/FIX_EMPRESAS_ACTIVE_V1.md`.
Texto original do achado:

O `<select name="active">` do formulário de Empresas (`static/views/empresas.html`) usa `data-i18n-value` nas
opções; o `i18n.js` troca o `value` delas pelo texto traduzido ("Ativa"/"Inativa"), o seletor perde `1`/`0` e o
formulário envia `active: ''`. O backend recusa (`require_fields` → "Campo obrigatório: active", antes de qualquer
autorização, em `POST` e `PUT`), então cadastrar e editar Empresa pelo web falha em todos os idiomas — reproduzido no
Chromium contra a `main`. Se o usuário escolher a opção à mão, vai o texto traduzido ("Inativa"/"Inactive") e o backend
falha no `int()` (`modules/companies/routes.py:155`, `service.py:423/456`). As opções também não têm `data-i18n`: o
texto visível fica em português em todos os idiomas. Ativar/inativar pela lista não é afetado (não lê o formulário).
Nenhum outro `data-i18n-value` em `<option>`/campo enviado existe em `static/views` ou `static/index.html`. Vem de #974; o
I18N-FULL-V1 mantém o atributo. Correção proposta à parte (remover `data-i18n-value` das duas opções, mantendo o
texto traduzido por `data-i18n`, com teste), por ser mudança de comportamento.

**Correção (PR à parte, sobre esta fatia).** As duas opções trocaram `data-i18n-value` por `data-i18n`: o `value`
fica `1`/`0` em todos os idiomas e o rótulo passa a ser traduzido. `static/index.html` regenerado
(`scripts/build_index.py build`; o `asset_version` não muda). Regressão em duas camadas:
`tests/test_i18n_value_em_campos_enviados.py` reprova qualquer `data-i18n-value` em `<option>`/`<input>`/`<select>`/
`<textarea>`/`<button>` de `static/views/*.html` e `static/index.html` (falha na versão anterior, nas 4 ocorrências);
`scripts/browser/ubx_companies.py` exige o seletor em `1` ao abrir a edição e o cadastro, `active: '1'` no `PUT` e
`active: '0'` no `POST` após escolher "Inativa" — 20/20 nos 5 idiomas com a correção, e falha sem ela.

### 15.5 Auditoria independente

Agente separado, só leitura, sobre `1e09e160`/`b743a9f`. **Nenhum P0/P1 na refatoração.** Conferido de forma
independente: equivalência função a função contra `a2358206` (escritas no DOM e ordem, ordem de avaliação do
`saveCompany`, corpos com as mesmas chaves e ordem, métodos/caminhos, permissões, checagem de Master, textos de
prompt/alert, `try/catch`); fixture idêntico e só as 15 declarações removidas (AST); resolução de todos os nomes
livres (inclusive `planLabel` — o de `pagamento.js` só carrega em `pagamento.html` — e `hasPermission` de um
argumento, que o `app.js` sobrescreve antes de qualquer chamada) e de todos os chamadores; camadas, contrato HTTP
(3 mutações de rota detectadas), isolamento por empresa; paridade SaaS byte a byte; métricas da §15.2; e o
I18N-FULL-V1 (ponta `0f83da08`): mesmos arquivos e hunks de conflito das fatias anteriores, nenhum novo.

Achados e tratamento:

- Defeito preexistente da §15.4 confirmado e detalhado (texto acima).
- P2 — o harness aceitava `active` qualquer: passou a fixar `active == ''` com o marcador `KNOWN-DEFECT` (hoje `'1'`, após
  FIX-EMPRESAS-ACTIVE-V1), a conferir
  `general_admin_name` no cadastro e a exigir nenhum diálogo ao inativar.
- P3 — 4 mutações do auditor (de 26) sobreviviam ao teste de caracterização; os 4 cenários acrescentados as detectam.
- P3, registrados sem mudança: `saveCompany`/`toggleCompany` passaram de `async` de bloco a globais (o backend autoriza
  cada chamada); os módulos dependem do `hasPermission` de um argumento do `app.js` (mesmo padrão das fatias
  anteriores); os módulos rodam em modo estrito (sem efeito observável).

## 16. UBX-V5, Etapa 2 — fatia 3 (2026-10-27): Minha Empresa

Base: Corporate `c1c9ac6f` / SaaS `b936120a` (`main` com Empresas integrada; `app.js` idêntico nos dois).
Refatoração pura: sem mudança de backend, rota, corpo HTTP, permissão, regra de negócio, texto ou chave i18n.

### 16.1 O que saiu do `app.js`

| Destino | Conteúdo |
|---|---|
| `modules/my-company/business/my-company-rules.js` (51) | Tipos de imagem por campo, cores padrão, modo de tema em `theme_json` e os rótulos de situação dos domínios. Puro. |
| `modules/my-company/integrations/my-company-api.js` (52) | `GET`/`PUT /api/my-company` e os domínios (`GET`/`POST /api/my-company/domains`, `POST .../verify`, `POST .../primary`, `DELETE` com corpo), com caminho e método literais. A empresa vem da sessão no backend. |
| `modules/my-company/ui/my-company-view.js` (228) | `myCompanyThemeMode`, `fillMyCompanyFields`, `renderMyCompanyImagePreview`, `collectMyCompanyFields`, `wireMyCompanyImageInputs`, `loadMyCompany`, `renderMyCompanyReadonly`, `loadMyCompanyCard`, `saveMyCompany`, `loadMyCompanyDomains`, `domainStatusLabel`, `addMyCompanyDomain`, `handleMyCompanyDomainAction`; e as constantes `MY_COMPANY_IMAGE_TYPES`/`MY_COMPANY_COLOR_DEFAULTS` (no negócio). |

Fica no `app.js` `renderMyCompanyDomains` (alterada pelo I18N-FULL-V1; nenhuma das 15 declarações extraídas é
alterada por aquele PR, conferido hunk a hunk sobre a ponta `5baea4bc`), chamada pelo módulo pelo nome global. As
ações de domínio tiveram de vir junto: eram `async` de bloco e `loadMyCompanyCard` as liga. O assistente de
implantação (`app.js`) continua chamando `loadMyCompany`, `fillMyCompanyFields`, `wireMyCompanyImageInputs` e
`collectMyCompanyFields`, agora globais publicadas pelo módulo.

### 16.2 Métricas

| Métrica | Antes | Depois |
|---|---|---|
| `app.js` (linhas, `wc -l`) | 17.120 | 16.941 (−179) |
| Declarações no `app.js` (guarda) | 742 | 727 (−15) |
| Endpoints literais no `app.js` | 106 | 104 (−2) |
| Módulos UBX criados | — | 3 (`my-company/business`, `integrations`, `ui`) |
| Maior módulo novo | — | 228 linhas (limite 500) |
| Ciclos entre scripts | 0 | 0 |
| Testes JS | 650 | 652 (+2 do novo runtime) |

### 16.3 Equivalência

`static/js/test/my-company-view-runtime.js` roda **64 cenários** contra os módulos e contra as funções originais
(`fixtures/app-before-ubx-v5-my-company.js.txt`, cada declaração copiada literalmente de `c1c9ac6f`): preencher e
coletar (tema válido/inválido/ausente, cores normalizadas, campos ausentes, espaços), prévia, contrato somente
leitura, rótulos; carga (cache, forçada, sem permissão, sem empresa, falha que propaga como no original); cartão
(primeira carga liga os listeners uma vez, segunda não, sem formulário, falha com `console.warn`); imagens (logo em
JPEG, favicon, tipo inválido, sem arquivo, campo desconhecido, falha de conversão, sem campo oculto, vários
arquivos, sem religar); gravação (ok, resposta sem empresa, falha com e sem retorno, sem permissão, sem
formulário, sem sessão); domínios (listar, resposta não-lista/nula, falha, sem tabela, sem permissão; registrar com
e sem tipo, vazio, falha, sem campos, sem sessão; verificar, principal, remover com e sem confirmação, nenhuma
ação, falhas, falha do `loadBootstrap` após gravar, recarga depois de falha). O registro inclui o nome do handler
ligado e o instante em que a função devolve. 0 divergências.

Sabotagem: 27 mutações (tipos de imagem, cores, tema padrão e gravado, rótulos, método e corpo HTTP, cache, estado
após a resposta, `trim`, religar imagens, limpar o arquivo recusado, JPEG do logo, religar o formulário, recarga dos
domínios, retorno sem feedback, confirmação de remoção, recarga após falha, permissão, domínio vazio, e — após a auditoria — handler errado no submit, no botão de
adicionar e nos dois trocados, `loadBootstrap` sem `await` e recarga sem `await` no erro de ação de domínio) —
**todas detectadas**.

Navegador (Chromium, 5 idiomas): `scripts/browser/ubx_my_company.py` (novo, no workflow) — aba Empresa das
Configurações (formulário preenchido com tema e cores, contrato somente leitura, `PUT` sem `company_id`) e domínios
(registrar, instruções de DNS, verificar, remover com confirmação): **10/10**, e 10/10 também contra a `main`.

### 16.4 Auditoria independente e riscos residuais

Auditoria somente leitura (Corporate `3327065d`, SaaS `9e561cd2`): **aprovada, sem bloqueios**. Confirmou, declaração
a declaração, equivalência de ramos, textos, ids, chaves e ordem dos corpos HTTP, momento da avaliação de
`state.user.id` e da ligação dos listeners; que todo chamador restante resolve na chamada; fixture literal de
`c1c9ac6f`; contrato HTTP (7 chamadas, método e caminho literais); paridade byte a byte com o SaaS; e os números da
§16.2. Achados tratados neste PR:

| Achado | Tratamento |
|---|---|
| Stub de `bindAppListener` não registrava qual função era ligada (3 trocas de handler passavam) | Log com `handler.name`; as 3 trocas agora divergem |
| `loadBootstrap` nunca falhava (remover o `await` passava) | Cenário `salvar:falhaBootstrap` |
| Ordem do `await` na recarga após falha de ação de domínio | Marca `resolved` no fim de cada cenário + `dominio:acao:falhaRecarrega` |
| Guarda "nada volta ao app.js" só via declarações na coluna 0 | Regex aceita indentação |
| Comentário dizia que a I18N-FULL-V1 já alterou `renderMyCompanyDomains` | Corrigido: PR pendente |

Riscos residuais (não tratados aqui):

- **Segurança — preexistente, alta (CodeQL "DOM text reinterpreted as HTML" na prévia de imagem).** A validação de
  logotipo (`validate_logo_payload`, `modules/commercial/service.py`) e `companyLogoSrc` só conferem o prefixo
  `data:image/`; um valor como `data:image/png" onerror="…"` é aceito, gravado e fecha o atributo `src` onde
  `companyLogoMarkup` renderiza (topbar, lista de Empresas do Administrador Master, prévias). Grava quem tem
  `company_settings:update` (Administrador Geral) ou o Master; afeta os usuários da empresa e o Master. O CSP do app é
  *Report-Only*. A linha só mudou de arquivo (na `main`: `static/app.js:11427`). Correção proposta em PR de segurança
  separado, aguardando autorização: regex estrita de data URL base64 (PNG/JPEG/SVG) no backend e escape do atributo no
  frontend.
- O assistente de implantação (`app.js`) chama `loadMyCompany`, `fillMyCompanyFields`, `wireMyCompanyImageInputs` e
  `collectMyCompanyFields` pelo nome global; a resolução foi conferida estaticamente, mas nenhum teste de navegador
  percorre o assistente.
- Seis funções antes `async` de bloco agora são globais (mesmo padrão da §15); nada as sonda e as guardas de
  permissão são as mesmas.
- O teste de navegador não clica em "Tornar principal" nem envia imagem (ambos cobertos pelo teste de runtime).

## 17. UBX-V5 — fatia do logotipo (2026-11-03): `companyLogoSrc`/`companyLogoMarkup` → `shared/`

Fatia prevista na §15.1 ("vão para `shared/` numa fatia própria"). Escolhida porque a próxima fatia do índice
(Comercial, com `formatCompanyCurrency`, `updateTopbarCompanyBadge` e `renderMyCompanyDomains`) continua bloqueada
pela I18N-FULL-V1: conferido hunk a hunk sobre a ponta `d6d79b3f` do `codex/i18n-full-v1`, o PR altera
`formatCompanyCurrency` (1 hunk), `updateTopbarCompanyBadge` (1), `renderMyCompanyDomains` (1) e o Comercial
(hunks nas linhas 4880, 5067, 5181 e 5258 da base: `formatCurrency(..., lang)` e `data-i18n` no filtro). As duas
funções do logotipo não têm nenhum hunk daquele PR, e o `_scripts.html` só é tocado lá em outras linhas (40 e 73).

### 17.1 O que saiu do `app.js`

| Destino | Conteúdo |
|---|---|
| `modules/shared/ui/company-logo.js` (48) | `companyLogoSrc` e `companyLogoMarkup`, corpos idênticos (inclusive a regra da SECURITY-LOGO-XSS-V1 e o escape do atributo). Publicadas em `globalThis` e em `__EPI_SHARED_COMPANY_LOGO__` (congelado); carga idempotente. |

`DEFAULT_COMPANY_LOGO` era a `const` de bloco do `app.js`; o módulo lê `globalThis.DEFAULT_COMPANY_LOGO`, publicado
por `js/core/constants.js` (carregado antes) com valor idêntico — o teste compara os dois valores. O `app.js`
continua com a sua `const` (usada por outras funções). Consumidores, todos pelo nome global e na hora da chamada:
`app.js` (marca da plataforma, prévias de logotipo, topo, cartões do Comercial), `companies-view.js`,
`my-company-view.js` e `js/views/fichas.js`. O módulo carrega depois de `constants.js` e antes de todos eles.

### 17.2 Métricas

| Métrica | Antes (`main` 5c6d13fd) | Depois |
|---|---|---|
| Linhas do `app.js` | 16.979 | 16.965 |
| Bytes do `app.js` | 891.481 | 890.573 |
| Declarações de nível superior | 727 | 725 |
| Endpoints no `app.js` | 104 | 104 |
| Ciclos entre scripts | 0 | 0 |
| Módulos UBX (`static/js/modules/**/*.js`) | 45 | 46 |

### 17.3 Equivalência

- Fixture literal: `static/js/test/fixtures/app-before-ubx-v5-company-logo.js.txt` (cópia do `app.js` da `main`
  5c6d13fd).
- `security-logo-xss-runtime.js` roda os testes da SECURITY-LOGO-XSS-V1 sobre as duas implementações e compara
  original × módulo em 1.000+ combinações (valores legítimos, maliciosos, tipos não-string, nomes com aspas e
  `&<>`, classes com aspas, argumentos omitidos): 0 divergências. Também fixa o contrato publicado, a carga
  idempotente, o valor de `DEFAULT_COMPANY_LOGO` e a ordem de carga.
- Sabotagens no módulo: 10/10 detectadas (regex, escape de `"`/`'`, padrão, rótulo, âncora `$`, publicação,
  classe padrão, congelamento).
- Chromium nos 5 idiomas: `security_logo_xss.py` 40/40, `ubx_companies.py` 20/20, `ubx_my_company.py` 10/10.
- Os dígitos de paridade da F4/F5B (`tests/test_343_f4_*`, `tests/test_343_f5b_*`) foram atualizados porque o
  `app.js` faz parte do contrato pareado; o mesmo commit existe no SaaS.

## 18. UBX Comercial — fatia C1 (2026-11-05): apresentação comercial pura

Primeira fatia do Comercial, depois da I18N-FULL-V1 (Corporate #1080 / SaaS #454), da segurança 503/500 e do
Lote 1-A do Mercado Pago. Base: Corporate `main` `b92f093c`, SaaS `main` `61fbdfa9`. Somente frontend: nenhum
arquivo de `modules/payments`, `pagamento.js`, checkout, webhook, backend, banco, autenticação ou autorização foi
tocado.

### 18.1 O que saiu do `app.js`

| Destino | Conteúdo |
|---|---|
| `modules/commercial/business/commercial-rules.js` (26) | `commercialAlertTone` — pura, só lê o item recebido. |
| `modules/commercial/ui/commercial-presentation.js` (128) | `planEntries`, `planLabel`, `planOptionMarkup`, `planHintText`, `commercialRiskMeta`, `commercialActions`, `renderCommercialSummaryCard`, `renderCommercialAlertCard`, `renderCommercialExpiringCard`, `formatCommercialAuditDetails`, `renderCommercialHistoryItem`, `formatCommercialDetails`. Só devolvem texto/markup: não escrevem no DOM, não fazem HTTP, não alteram estado. |

Corpos idênticos aos do `app.js` (o teste compara texto a texto com a fixture, descontada a indentação do IIFE),
inclusive chaves de tradução, fallbacks, escapes da SECURITY-OUTPUT-XSS-V1 e a checagem
`hasPermission('companies:update')`. As funções são publicadas em `globalThis` (antes eram globais por Annex B) e
nos namespaces congelados `__EPI_COMMERCIAL_RULES__` e `__EPI_COMMERCIAL_PRESENTATION__`; carga idempotente. Os
dois scripts carregam depois de `i18n.js`, `constants.js`, `value-format.js` e `company-logo.js` e antes do
`app.js`. Os chamadores continuam no `app.js` (`renderCommercialSummary`, `renderCommercialAlerts`,
`renderCommercialExpiring`, `renderCommercialHistory`, `fillCommercialForm`, `refreshCommercialPreview`,
`exportCommercialHistory`, `printCommercialHistory`) e em `companies-view.js` (`planLabel`), todos pelo nome global
na hora da chamada.

### 18.2 Métricas

| Métrica | Antes (`main`) | Depois |
|---|---|---|
| Linhas do `app.js` | 17.052 | 16.975 |
| Declarações de nível superior | 725 | 712 |
| Endpoints no `app.js` | 104 | 104 |
| Endpoints na camada UI | 69 | 69 |
| Ciclos entre scripts | 0 | 0 |
| Módulos UBX (`static/js/modules/**/*.js`) | 50 | 52 |

### 18.3 Equivalência

- Fixture literal: `static/js/test/fixtures/app-before-ubx-commercial-c1.js.txt`, criada e testada **antes** da
  extração (commit de caracterização separado, verde contra o `app.js` original).
- `commercial-presentation-runtime.js`: as funções rodam com as dependências reais da página — motor do `i18n.js`
  com os cinco catálogos, `escapeHtml`/`formatDate` de `view-helpers.js`, `formatCurrency` de `value-format.js`,
  `companyLogoMarkup` de `company-logo.js` — e a implementação extraída é comparada com a fixture em 33.000 casos
  nos cinco idiomas (permissão concedida/negada, quatro variantes de parâmetros comerciais, 300+ empresas com todas
  as combinações de status/limite, vencimentos de 0 a 30 dias, nomes e históricos com `<>"'&`, exceções): 0
  divergências. Também fixa valores de referência em pt-BR, o contrato publicado, a carga idempotente e a ordem de
  carga.
- Sabotagens nos módulos: 15/15 detectadas (tom do alerta, status, permissão, escape do nome, limiar de urgência,
  chave de tradução, `=== null`, fallback do rótulo, formato de data, detalhes, separador, idioma da moeda,
  publicação, congelamento, plano selecionado).
- Chromium (`scripts/browser/ubx_commercial.py`, novo, no workflow de navegador): nos cinco idiomas, KPIs, resumo,
  alertas, vencimentos, histórico, opções de plano e dica renderizados pelos módulos são idênticos aos renderizados
  pela cópia literal do app.js de antes, injetada na mesma página e chamada pelos mesmos chamadores; sem gravações,
  sem erros e sem marcação executada. Uma sabotagem no módulo faz o script reprovar.
- Os dígitos de paridade F4/F5B foram recalculados pela função oficial dos testes (o `app.js` e o `run-tests.js`
  são pareados). `DIGESTO_PARIDADE_MP_1A` não muda: nenhum arquivo de pagamento foi tocado.

### 18.4 Fora desta fatia

C2 (`integrations/commercial-api.js`), C3 (`ui/commercial-view.js`) e C4 (`formatCompanyCurrency`,
`updateTopbarCompanyBadge`, `renderMyCompanyDomains`) continuam no `app.js` e dependem de autorização própria.
Pagamentos (`modules/payments`, `pagamento.js`, checkout, webhook) estão fora da UBX.

### 18.5 Achado de segurança registrado (não corrigido nesta fatia)

**SEC-C1-1 — `planOptionMarkup` insere o rótulo e a chave do plano em `<select>.innerHTML` sem escape.**

- Fonte: `label` dos planos em `POST /api/commercial-settings`; o backend só aplica `strip()`. As chaves são fixas
  (`individual`, `start`, `business`, `corporate`, `enterprise`) — só o rótulo é texto livre.
- Quem grava: somente o Administrador Master (`require_master_actor` + conferência de papel e de ator).
- Onde executa: `fillCommercialForm` → `refs.commercialForm.elements.plan_name.innerHTML = planOptionMarkup()`, na
  área Comercial, que só o Administrador Master acessa (`canAccessCommercialArea`). Nos demais pontos o rótulo é
  escapado (`renderCommercialSummaryCard`, `companies-view.js`) ou vai para `textContent` (`planHintText`).
- Prova: no Chromium 141 (parser de `<select>` personalizável), `<img onerror>`, `<svg onload>` e
  `<details ontoggle>` dentro de `<option>` executam quando inseridos por `innerHTML`. A CSP do app ainda é
  *Report-Only*, então não mitiga.
- Severidade: **baixa (P3)**. É XSS armazenado, mas quem grava e quem é atingido têm o mesmo privilégio máximo
  (Master → Master): explorar exige já ser Master. O risco real é um Master comprometido atingir outro Master, ou
  um rótulo colado de fonte externa.
- Impacto na C1: nenhum. A extração preserva o comportamento exato e não cria consumidor novo nem amplia a
  superfície. **Não impede o merge nem o deploy** desta fatia.
- Correção proposta em PR separado (SECURITY-COMMERCIAL-PLAN-LABEL-V1): escapar chave e rótulo em
  `planOptionMarkup` com `escapeHtml` (saída idêntica para rótulos legítimos), teste de runtime com rótulo
  malicioso nos cinco idiomas, prova Chromium no formulário do contrato e, como defesa em profundidade a decidir
  pelo responsável, limite de tamanho/caracteres no backend.

### 18.6 SEC-C1-1 — correção (2026-11-05)

- `planOptionMarkup` passa a escapar, com o `escapeHtml` oficial (o mesmo das demais funções do módulo), a
  **chave** no atributo `value` e o **rótulo** no texto da `<option>`. Os valores continuam convertidos com
  `${...}` antes do escape, então para valores sem `&<>"'` a saída é byte a byte a mesma. A seleção compara a
  chave crua, como antes; o navegador devolve a chave exata em `select.value`, então o `PUT /api/companies/<id>`
  envia o mesmo `plan_name`.
- A chave é escapada por defesa em profundidade: o backend só emite as cinco chaves fixas, mas o frontend não
  depende disso. Nenhuma mudança de backend, contrato HTTP, persistência, permissão ou texto traduzido.
- Demais superfícies do rótulo conferidas e já seguras: `renderCommercialSummaryCard` e `companies-view.js`
  escapam; `planHintText` vai para `textContent`; o formulário de parâmetros usa `.value`; o PDF do contrato não é
  HTML.
- Testes (`commercial-presentation-runtime.js`): o comparativo da C1 continua 0-divergência para todas as funções;
  em `planOptionMarkup` a saída é igual ao original sempre que os parâmetros não têm `&<>"'` e, nos demais casos,
  igual à especificação escapada. Bateria SEC-C1-1 nos cinco idiomas: `<script>`, `<img onerror>`, `<svg onload>`,
  `<details ontoggle>`, fechamento de `</option></select>`, aspas simples e duplas, injeção de atributos
  (`autofocus onfocus`, `selected`), entidades já escritas, caracteres especiais e Unicode — cada `<option>` tem só
  `value`/`selected`, nenhuma tag extra, e `value`/texto voltam exatamente à chave/rótulo originais; planos
  legítimos (inclusive Unicode) geram o mesmo HTML de antes. Sabotagens: 5/5 detectadas (sem escape na chave, sem
  escape no rótulo, escape duplo, seleção pela chave escapada, troca do `undefined`).
- Chromium (`scripts/browser/security_commercial_plan_xss.py`, no workflow de navegador): nos cinco idiomas, com
  rótulos e uma chave maliciosos vindos do bootstrap, nenhum payload executa ao abrir o formulário, trocar o
  plano e salvar; o `<select>` só tem as opções esperadas, com valor e texto exatos; a dica mostra o rótulo como
  texto; salvar envia a chave crua no `PUT`. Contra a `main` sem a correção, a mesma prova reprova (8 execuções
  ao abrir o formulário).
- Dígitos de paridade: nenhum arquivo coberto por F4/F5B/MP_1A foi alterado; nenhum dígito recalculado.

## 19. UBX Comercial — fatia C2 (2026-11-05): integrações comerciais

Base: Corporate `main` `98e52a3e`, SaaS `main` `e07ed043` (C1 #1083/#457 e SEC-C1-1 #1084/#458 integrados, CI
pós-merge verde, nenhum PR aberto). Somente frontend: nenhum arquivo de `modules/payments`, `pagamento.js`, checkout,
webhook, backend, banco, autenticação, autorização ou assinatura eletrônica de EPI foi tocado.

### 19.1 Inventário dos endpoints (antes da extração)

Todos pelo cliente oficial `api` (mesma sessão, cabeçalhos e tratamento de erro), exceto as duas rotas abertas em
nova aba (`globalThis.open`). Os nove são exatamente as nove rotas de `modules/commercial/routes.py` (idênticas nos
dois produtos).

| # | Método e caminho | Chamador(es) no app.js | Corpo / query | Resposta usada | Erro |
|---|---|---|---|---|---|
| 1 | `GET /api/commercial-contract` | `loadCommercialContract` (via `fillCommercialForm`) | `?actor_user_id&company_id`, chamada de um argumento | `contract` → estado + painel | 403 → reseta o formulário; demais → `console.warn` |
| 2 | `GET /api/commercial-contract.pdf` | `downloadCommercialContractPdf`, `viewGeneratedCommercialContract`, botão "ver contrato" de Empresas | `actor_user_id`, `company_id` | nova aba | — |
| 3 | `GET /api/commercial-contract/file` | `downloadGeneratedCommercialContract` | `actor_user_id`, `company_id`, `kind=generated` | nova aba | — |
| 4 | `POST /api/commercial-contract/save` | `saveCommercialContractDraft` (chamado só por `saveCommercialContractManagement`, o botão de gestão do contrato) | `buildCommercialContractPayload()` | `contract` | propaga ao chamador, que mostra `alert` |
| 5 | `POST /api/commercial-contract/generate` | `generateCommercialContract` | `buildCommercialContractPayload()` | `contract` | `alert` |
| 6 | `POST /api/commercial-contract/sign` | `signCommercialContractAction` | ator, empresa (`Number`), nome e imagem da assinatura | `contract` | `alert` |
| 7 | `POST /api/commercial-contract/upload-signed` | `uploadSignedCommercialContract` | ator, empresa, nome/MIME/base64 do PDF | `contract` | `alert` |
| 8 | `POST /api/commercial-contract/send-email` | `sendCommercialContractByEmail` | ator, empresa, destinatário, assunto, corpo | `contract` | `alert` |
| 9 | `POST /api/commercial-settings` | `saveCommercialSettings` (só `master_admin`) | preço unitário e cinco planos | recarrega bootstrap e formulários | `alert` |
| — | `PUT /api/companies/<id>` | `toggleCommercialStatus`, `saveCommercial` | empresa inteira / valores do formulário | recarrega bootstrap e formulário | `alert` |

Nota: o PUT de empresas pertence ao domínio Empresas e já tinha integração oficial (`companies-api.js`).

Classificação financeira: nenhum desses endpoints toca pagamentos, assinaturas recorrentes, Mercado Pago, checkout ou
webhook; nada bloqueado por acoplamento financeiro. A "assinatura" do item 6 é a assinatura do CONTRATO COMERCIAL
(nome + imagem gravados pelo backend), não a assinatura eletrônica de EPI; o corpo é preservado byte a byte.

### 19.2 O que mudou

- `modules/commercial/integrations/commercial-api.js` (novo): `getContract`, `contractPdfUrl`, `contractFileUrl`,
  `saveContractDraft`, `generateContract`, `signContract`, `uploadSignedContract`, `sendContractEmail`,
  `saveCommercialSettings` — caminho e método literais, `globalThis.api` resolvido na chamada, `JSON.stringify` sobre
  o mesmo objeto. Publica só `__EPI_COMMERCIAL_API__` (congelado) e a flag de carga; sem DOM, sem estado, sem
  abertura de aba. Carregado depois de `api-client.js` e antes do `app.js`.
- `app.js`: só a linha de HTTP de cada chamador mudou (10 chamadores + o listener "ver contrato" de Empresas); as
  funções continuam no app.js (são da C3), com o mesmo `try/catch`, `alert`, recarga e renderização. O
  `PUT /api/companies/<id>` passou a usar o `updateCompany` oficial de `companies-api.js` (sem duplicar a chamada).
- Nenhuma declaração nova no app.js; nenhum novo global de função; nenhum cliente HTTP novo.

### 19.3 Métricas

| Métrica | Antes | Depois |
|---|---|---|
| Linhas do `app.js` | 16.975 | 16.959 |
| Declarações de nível superior | 712 | 712 |
| Endpoints no `app.js` | 104 | 94 |
| Ciclos entre scripts | 0 | 0 |
| Módulos UBX | 52 | 53 |

### 19.4 Equivalência

- Caracterização antes de mover (commit próprio, verde contra o app.js original): fixture literal das 12 funções e
  `commercial-integrations-runtime.js`, que registra cada efeito observável em ordem (chamada `api` com número de
  argumentos e opções serializadas, `open`, contrato no estado a cada renderização, recarga, formulários, alertas no
  idioma ativo, `console.warn`, exceções). 6.400 cenários × 5 idiomas: respostas válidas, vazias e nulas; 401, 403,
  404, 500, 502; rede; timeout; troca de usuário, perfil e empresa; sem permissão, sem empresa, sem arquivo; e
  concorrência com respostas fora de ordem e ações duplicadas — 0 divergências. Cada função do módulo é comparada
  com a chamada literal de antes; o módulo só publica o namespace; ordem de carga conferida; nenhum endpoint
  comercial resta no app.js.
- Sabotagens: 14/14 detectadas (método, caminho, corpo, querystring, opções extras, ordem de argumentos, `Number`,
  `await` removido, ordem da query).
- Chromium (`scripts/browser/ubx_commercial_integrations.py`, no workflow de navegador): as 10 ações comerciais pela
  interface real, com sucesso e com 403, nos cinco idiomas, reproduzem a referência gravada contra a `main` anterior
  (`static/js/test/fixtures/ubx-commercial-c2-browser.json`): requisições comerciais na mesma ordem (método, caminho,
  query, corpo), recargas em segundo plano como conjunto (mudam de ordem até na mesma versão — a `main` contra a
  própria referência só passa com essa regra), mesmas abas e mesmos diálogos. Uma sabotagem no módulo reprova.
- Ajustes de testes existentes pela mudança de arquivo (sem mudar a intenção): o PR3 A-6 passa a conferir o caminho do
  rascunho em `commercial-api.js`; o teste da C1 confere a carga única de cada script da C1. Dígitos F4/F5B
  recalculados pela função oficial (o app.js e o run-tests.js são pareados); MP_1A inalterado.

### 19.5 Segurança e isolamento

Autorização (`commercial:view`, `require_master_actor`, `ensure_company_access`) e isolamento por empresa/tenant
continuam inteiramente no backend, sem mudança; os testes de escopo comercial (`test_commercial_access_scope.py`,
`test_commercial_contract_management.py`) e o contrato front↔back (`test_frontend_api_contract.py`) passam. As guardas do
frontend (`canAccessCommercialArea`, `hasPermission('companies:update')`, `requirePermission('commercial:view')`,
`master_admin` nos parâmetros) ficaram nos mesmos lugares, antes das chamadas. Nenhum achado novo.

## 20. UBX Comercial — fatia C3 (2026-11-06): interface comercial

Base: Corporate `main` `e97387a2`, SaaS `main` `cb5bb35d` (C1 #1083/#457, SEC-C1-1 #1084/#458 e C2 #1085/#459
integrados; CI pós-merge verde; nenhum PR aberto; issues abertas do Comercial só de backend — #1008/#382 —, fora do
escopo). Somente frontend: nenhum arquivo de backend, banco, migrações, endpoints, contrato HTTP, `modules/payments`,
`pagamento.js`, checkout, webhook, autenticação, autorização, estoque, entregas ou assinatura eletrônica de EPI.

### 20.1 Inventário (antes da extração)

Funções do `app.js` relacionadas à interface Comercial. "Global" = declaração de função não assíncrona no bloco de
carga (Annex B: vira propriedade de `globalThis`); "bloco" = `async function` (não é global). Todas leem `state` e/ou
`refs` (constantes do bloco do app.js, publicadas como `__EPI_APP_STATE__`/`__EPI_REFS__`).

| Função | Responsabilidade | Parâmetros → retorno | Efeitos | Acionada por | Permissão | Destino |
|---|---|---|---|---|---|---|
| `filteredCommercialCompanies` | empresas visíveis filtradas pela situação | — → lista | — | resumo, alertas | escopo `filterByUserCompany` | `commercial-view.js` |
| `filteredCommercialLogs` | histórico filtrado (empresa, responsável, período) | — → lista | — | histórico, exportações, impressão | — | `commercial-view.js` |
| `fillCommercialSettingsForm` | preenche os parâmetros comerciais | — → — | campos | `renderAll`, salvar parâmetros | — | `commercial-view.js` |
| `refreshCommercialPreview` | valores atual/projetado e dica do plano | `company?` → — | campos, dica | plano/limite/aditivo, preencher | — | `commercial-view.js` |
| `fillCommercialForm` | carrega o editor (empresa + contrato) | `companyId?` → — | seletor, opções de plano, campos, reset e leitura do contrato | `renderAll`, seletor, cartões, Empresas, reset de navegação | `canAccessCommercialArea` | `commercial-view.js` |
| `contractStatusLabel` | rótulo traduzido da situação do contrato | `status` → texto | — | painel e reset | — | `commercial-contract-view.js` |
| `renderCommercialContractPanel` | preenche o painel do contrato | — → — | campos, status (binding vivo), eventos, `state.commercialClauseTemplate` | ações do contrato | — | `commercial-contract-view.js` |
| `resetCommercialContractForm` | limpa o painel do contrato | `{ preserveClauses }` → — | campos, `state.commercialContract = null` | preencher, 403 na leitura | — | `commercial-contract-view.js` |
| `loadCommercialContract` (bloco) | lê o contrato (C2) | `companyId` → Promise | estado + painel; 403 → reset; demais → `console.warn` | `fillCommercialForm` | `canAccessCommercialArea` | `commercial-contract-view.js` |
| `buildCommercialContractPayload` | corpo do contrato a partir do formulário | — → objeto | — | rascunho, gerar | — | `commercial-contract-view.js` |
| `toggleCommercialStatus` (bloco) | suspender/reativar (PUT de Empresas) | `companyId, mode` → Promise | recarga + editor; erro → `alert` | cartão do resumo | `companies:update` | `commercial-view.js` |
| `renderCommercialStats/Summary/Alerts/History/Expiring` | painéis | — → — | `innerHTML` | `renderAll`, filtros, troca de idioma | escopo da empresa | `commercial-view.js` |
| `populateCommercialActors` | lista de responsáveis e valores dos filtros | — → — | `<select>` e campos | `renderAll` | — | `commercial-view.js` |
| `exportCommercialExcel`, `exportCommercialHistory` | exportação XLS/CSV do histórico filtrado | — → — | Blob + link de download | botões | — | `commercial-view.js` |
| `formatCommercialFiltersLabel`, `printCommercialHistory` | impressão do histórico com o rótulo dos filtros | — → — / texto | popup (ou `alert` se bloqueado) | botão | — | `commercial-view.js` |
| `downloadCommercialContractPdf`, `viewGeneratedCommercialContract`, `downloadGeneratedCommercialContract` | abrir PDF / arquivo gerado | — → — | nova aba (URL da C2) | botões | — | `commercial-contract-view.js` |
| `saveCommercialContractDraft`, `generateCommercialContract`, `signCommercialContractAction`, `uploadSignedCommercialContract`, `sendCommercialContractByEmail`, `saveCommercialContractManagement` (bloco) | ações do contrato comercial (C2) | — → Promise | estado + painel + `alert` | botões | `commercial:view` (gestão) | `commercial-contract-view.js` |
| `syncCommercialFilter` | estado dos filtros + painéis | — → — | `state.commercialFilters`, painéis | filtros, reset de navegação | — | `commercial-view.js` |
| `saveCommercial`, `saveCommercialSettings` (bloco) | salvar empresa (PUT de Empresas) / parâmetros (C2) | `event` → Promise | recarga + formulários; erro → `alert` | submit | `commercial:view` / `master_admin` | `commercial-view.js` |

Permanecem no `app.js`, com o motivo:

| Item | Motivo |
|---|---|
| `cloneDefaultCommercialSettings`, `cloneCommercialSettings`, `getCommercialSettings` | estado da sessão (bootstrap) também lido pela C1; não é interface |
| `platformBrandDisplayName`, `savePlatformBrand` | domínio Marca da plataforma; `savePlatformBrand` faz HTTP direto (`/api/platform-brand`) e não pode ir para `ui/` |
| `openAndPrintPopup` | utilitário compartilhado (Colaboradores, relatórios) |
| `fileToBase64` | utilitário genérico de arquivo |
| ligação dos listeners (`bindAppListener` dos formulários, botões, filtros, cartões, Empresas → "ver contrato"/"Configurar licença") | inicialização do app; mover duplicaria ou perderia a ordem de ligação |
| `VIEW_FORM_RESET.comercial`, `VIEW_FILTER_RESET.comercial`, trecho do `renderAll` e da troca de idioma | navegação e orquestração globais |
| `formatCompanyCurrency` | Empresas (C4) |

### 20.2 O que mudou

- `modules/commercial/ui/commercial-view.js` (19 funções) e `modules/commercial/ui/commercial-contract-view.js` (14),
  divididos por responsabilidade (a guarda UBX limita cada módulo a 500 linhas). Corpos idênticos aos do app.js —
  mesmas chaves de tradução, fallbacks, escapes, ids, classes, ordem das operações e tratamento de erro; a única linha
  nova por função é `const state = globalThis.__EPI_APP_STATE__` / `const refs = globalThis.__EPI_REFS__` (os
  mesmos objetos; nenhum estado paralelo). `fillCommercialForm` chama `loadCommercialContract` por um repasse de uma
  linha para o namespace do contrato (mesmo argumento, sem esperar, como antes).
- Publicação: as 23 síncronas continuam globais com os mesmos nomes; as 10 assíncronas, que eram de bloco, ficam só
  em `__EPI_COMMERCIAL_CONTRACT_VIEW__`/`__EPI_COMMERCIAL_VIEW__` (fachada congelada com as 33, na ordem do app.js).
  O `app.js` liga os 7 listeners assíncronos e o clique delegado de suspender/reativar por
  `__EPI_COMMERCIAL_VIEW__.<fn>` (referência estável); os demais
  continuam pelo nome global. Nenhum listener foi movido ou duplicado.
- Camadas: apresentação pura na C1, HTTP na C2 e no `updateCompany` de Empresas; os módulos de interface não chamam
  `api`, `fetch` nem montam caminhos de API. Ordem de carga: C1 → C2 → contrato → tela → `app.js`.
- Testes de fonte ajustados pela mudança de arquivo, sem mudar a intenção: F5-B G-conv-5 (JS e Python) procura
  `fillCommercialForm` no módulo (fim de função indentada); PR3 A-6 procura o rascunho em `commercial-contract-view.js`
  e a ligação do botão no app.js; a caracterização da C2 extrai os 12 chamadores dos módulos.

### 20.3 Métricas

| Métrica | Antes | Depois |
|---|---|---|
| Linhas do `app.js` | 16.959 | 16.441 |
| Declarações de nível superior | 712 | 679 |
| Endpoints no `app.js` | 94 | 94 |
| Ciclos entre scripts | 0 | 0 |
| Módulos UBX | 53 | 55 |

### 20.4 Equivalência

- Caracterização antes de mover (commit próprio, verde contra o app.js original): fixture literal das 33 funções e
  `commercial-view-runtime.js`, com as dependências reais (motor de tradução e os cinco catálogos, view-helpers,
  value-format, C1, C2, companies-api) e o que é da sessão/navegador registrado (permissões, acesso, bootstrap
  assíncrono, popup, Blob/URL, link de download, alertas, `console.warn`, abas). Depois de cada passo, fotografia de
  todos os elementos (value, innerHTML, textContent, checked, files, binding vivo do `textFor`) e do estado comercial.
  Sequências: renderAll, troca de empresa, prévia, filtros (limites do período nas datas exatas), exportação e
  impressão, painel do contrato, ações do contrato, suspender/reativar/salvar, troca de usuário/tenant/perfil sem
  recarga, reset de navegação e troca de idioma; 10 variantes de sessão/DOM; todas as respostas HTTP; concorrência
  (troca rápida de empresa com leituras fora de ordem, ações duplicadas, suspender/reativar sobrepostos).
  2.715 cenários × 5 idiomas, 0 divergências. Nada é normalizado; o único recurso de desempenho é memorizar os
  formatadores `Intl` por (locale, opções), que são puros.
- Mutação: 28/29 sabotagens detectadas (HTML/classe, chave de tradução, escapes, filtros, limite do histórico,
  `active ?? 1`, prévia, CSV/XLS, popup bloqueado, permissão, `preventDefault`, `await` da recarga, parâmetros,
  renderização dos filtros, estado copiado, binding vivo, ordem estado/renderização, 403, cláusulas, corpo do
  contrato, MIME, e-mail padrão, resposta ignorada, publicação global). A não detectada (carregar o contrato antes de
  limpar o painel) é mutante equivalente: o reset é síncrono e a resposta chega depois, nos dois casos.
- Chromium (`scripts/browser/ubx_commercial_view.py`, no workflow de navegador): 32 passos pela UI real, com relógio
  fixo, reproduzem passo a passo a referência gravada da `main` anterior DESTE repositório
  (`static/js/test/fixtures/ubx-commercial-c3-browser.json`, gravada contra a `main` `cb5bb35d` do SaaS): hash de cada fotografia de `#comercial-view` (HTML e
  campos), requisições comerciais em ordem, recargas em segundo plano como conjunto, abas, conteúdo impresso,
  arquivos baixados e diálogos. A `main` contra a própria referência passa; sabotagens de HTML, estado do formulário e
  ordem estado/renderização reprovam. Um clique = uma requisição (sem listener duplicado).

### 20.5 Segurança e isolamento

Autorização e isolamento por empresa/tenant seguem no backend, sem mudança; os testes de escopo comercial e o contrato
front↔back passam. As guardas do frontend (`canAccessCommercialArea`, `hasPermission('companies:update')`,
`requirePermission('commercial:view')`, `master_admin` nos parâmetros) ficaram nos mesmos lugares. Escapes da
SECURITY-OUTPUT-XSS e a correção SEC-C1-1 continuam efetivos (bateria XSS do Comercial e de saída no Chromium).
Troca de usuário, empresa e tenant sem recarga reproduz o comportamento anterior. Nenhum achado novo.

### 20.6 Paridade com o Corporate

Aplicada de forma independente a partir da `main` do SaaS: a fixture literal foi gerada do `app.js` deste
repositório (corpo idêntico ao do Corporate) e os módulos foram gerados dos corpos daqui — o resultado é byte a byte
igual ao do Corporate (`app.js`, `commercial-view.js`, `commercial-contract-view.js`, `_scripts.html`). Os testes
ajustados só foram aplicados depois de conferir que a base de cada um era idêntica nos dois produtos. Gerados neste
repositório: `index.html` (`build_index.py`), baseline da guarda (`--update`), dígitos F4/F5B (função oficial; mesmos
valores do Corporate) e a referência do Chromium. Diferença legítima conhecida e sem efeito na C3: `api-client.js`
(comentário e jitter do retry do bootstrap); `api()`/`apiFetch` são idênticos.

## 21. UBX Comercial — fatia C4 (2026-11-06): funções compartilhadas

Base: Corporate `main` `fad33dd4`, SaaS `main` `46262e8b` (C1 #1083/#457, SEC-C1-1 #1084/#458, C2 #1085/#459 e C3
#1086/#460 integrados; CI pós-merge verde; revisão automática da C3 sem achados; nenhum PR aberto). Somente
JavaScript do frontend: nenhum arquivo de backend, banco, migrações, endpoints, contrato HTTP, `modules/payments`,
`pagamento.js`, checkout, webhook, autenticação, autorização ou assinatura eletrônica de EPI.

### 21.1 Inventário dos candidatos

| Função | Domínio | Chamadores | Dependências / efeitos | Destino | Extrair na C4? |
|---|---|---|---|---|---|
| `formatCompanyCurrency` | Empresas (apresentação) | só `companies-view.js` (resumo, detalhes, tabela) | `formatCurrency` (shared/value-format) e `EpiI18n.lang`; pura | `modules/companies/ui/companies-view.js` | **Sim** — reutiliza o formatador oficial; módulo dono já existe |
| `renderMyCompanyDomains` | Minha Empresa (UI) | só `loadMyCompanyDomains` (`my-company-view.js`) | `tr`, `escapeHtml`, `domainStatusLabel`; escreve a tabela e as instruções DNS | `modules/my-company/ui/my-company-view.js` | **Sim** — o próprio módulo registrava que ela só ficara para trás pelo I18N-FULL-V1 |
| `fileToBase64` | Utilitário de arquivo (UI) | só `uploadSignedCommercialContract` (C3) | `FileReader`, `tr` | `modules/shared/ui/file-data-url.js` | **Sim** — o módulo oficial dos leitores de arquivo já existe; não é transferido artificialmente para o Comercial |
| `getCommercialSettings`, `cloneCommercialSettings`, `cloneDefaultCommercialSettings` | Estado da sessão | C1, C3, inicialização do `state`, `loadBootstrap` | `state`, `DEFAULT_COMMERCIAL_SETTINGS`, `deepClone` | permanecem no `app.js` | **Não** — ver §21.2 |
| `platformBrandDisplayName`, `savePlatformBrand` | Marca da plataforma | exportações da C3 / formulário de marca | `state.platformBrand`; `savePlatformBrand` faz `POST /api/platform-brand` | permanecem | **Não** — outro domínio, com HTTP; pede integração própria (proposta separada) |
| `openAndPrintPopup` | Infraestrutura de UI | Comercial (C3), Colaboradores, relatórios do `app.js` | `globalThis.open`, `safeOn`, timers | permanece | **Não** — infraestrutura compartilhada; candidata a `shared/ui` em proposta separada |
| `updateTopbarCompanyBadge` | Shell / topbar | só o `app.js` (contexto do usuário) | DOM do topbar, `state.user` | permanece | **Não** — não há módulo dono; criaria um módulo novo fora do Comercial (proposta separada) |
| listeners, resets de navegação, `renderAll` | Orquestração | — | — | permanecem | **Não** — camada de inicialização e navegação |

### 21.2 Estado comercial e sessão

- Não há duplicação de lógica: `cloneDefaultCommercialSettings()` e `cloneCommercialSettings(settings = DEFAULT)` são
  o mesmo `deepClone` (uma com o padrão fixo, usada só no inicializador do `state`; a outra no `loadBootstrap`).
- Fonte de verdade única: `state.commercialSettings`, substituído por inteiro a cada `loadBootstrap`
  (`cloneCommercialSettings(payload.commercial_settings || DEFAULT_COMMERCIAL_SETTINGS)`); `getCommercialSettings()`
  só lê (com o padrão quando vazio). Nenhum cache paralelo, nenhuma cópia em `localStorage`/`sessionStorage`.
- Troca de empresa: não muda os parâmetros (são da plataforma, vindos do bootstrap). Troca de usuário ou tenant: o
  bootstrap seguinte substitui o objeto; o encerramento da sessão é `location.reload()` (`terminateSession`), que
  descarta a memória. Sem referências obsoletas: C1/C3 chamam `getCommercialSettings()` a cada uso.
- Mover essas funções separaria o padrão e o inicializador do `state` do ciclo do bootstrap sem ganho; ficam no
  `app.js`.

### 21.3 O que mudou

- As três funções foram movidas com corpo idêntico e continuam globais com o mesmo nome (eram globais pelo Annex B);
  também entram nos namespaces congelados dos módulos (`__EPI_COMPANIES_UI__`, `__EPI_MY_COMPANY_UI__`,
  `__EPI_SHARED_FILE_DATA_URL__`). Nenhum módulo novo; `_scripts.html` não mudou (os três módulos já carregavam antes
  do `app.js`, e `file-data-url.js` antes do contrato comercial).
- Testes existentes ajustados pela mudança de lugar, sem mudar a intenção: os harnesses de Empresas e Minha Empresa
  passam a usar a função real nos dois lados (a cópia literal no "antes"), em vez de um substituto; o contrato do
  módulo Minha Empresa confere que `renderMyCompanyDomains` saiu do `app.js`.

### 21.4 Métricas

| Métrica | Antes | Depois |
|---|---|---|
| Linhas do `app.js` | 16.441 | 16.394 |
| Declarações de nível superior | 679 | 676 |
| Endpoints no `app.js` | 94 | 94 |
| Ciclos entre scripts | 0 | 0 |
| Módulos UBX | 55 | 55 |

### 21.5 Equivalência

- Caracterização antes de mover (commit próprio, verde contra o `app.js` original): fixture literal das três funções
  e `commercial-shared-runtime.js`, com as dependências reais (motor de tradução e os cinco catálogos,
  `formatCurrency`, `escapeHtml`, `domainStatusLabel`) e `FileReader`/`document` simulados. 1.735 comparações:
  moeda com 42 valores (zero e `-0`, negativos, meio-centavo, grandes, `NaN`/`Infinity`, inválidos, `null`/`undefined`,
  strings com vírgula, objetos) em 7 variantes de idioma por locale (sem motor, vazio, inválido, não suportado);
  domínios com marcação, padrões de `replace` (`$&`, `$1`, `$$`), subdomínio pendente antes de domínio próprio, sem
  campos, `null` e sem elementos; leitura de arquivo com e sem prefixo, vazia, nula, falha e duas simultâneas.
  0 divergências.
- Mutação: 17/19 sabotagens detectadas. As duas restantes são mutantes equivalentes: `value ?? 0` em vez de
  `value || 0` (o `formatCurrency` oficial já faz `Number(value || 0)`) e `is_primary == 1` em vez de
  `Number(is_primary) === 1` (a comparação frouxa com número coage como `Number()`).
- Chromium (`scripts/browser/ubx_commercial_shared.py`, no workflow de navegador): com o ICU real do navegador e o
  relógio fixo, moeda nos valores de borda, tela de Empresas, domínios e `fileToBase64` com `File` reais (PDF, texto
  Unicode, vazio, binário), antes e depois de trocar o idioma, reproduzem a referência gravada da `main` DESTE repositório
  (`static/js/test/fixtures/ubx-commercial-c4-browser.json`, gravada contra a `main` `46262e8b` do SaaS) nos cinco idiomas. A `main` reproduz a própria
  referência; uma sabotagem no arredondamento reprova.

### 21.6 Segurança e isolamento

Autorização, escopo de empresa/unidade e isolamento por tenant seguem no backend, sem mudança. Os escapes de
`renderMyCompanyDomains` (host, tipo, status e valores DNS) e a ordem do `replace` com função (que impede a
interpretação de `$&` em valores vindos do servidor) estão cobertos por teste e por sabotagem. Nenhum listener foi
movido; nenhum armazenamento no navegador; nenhum achado novo.

### 21.7 Propostas separadas (fora da C4)

- Marca da plataforma: `modules/platform-brand/{integrations,ui}` com `savePlatformBrand` e `platformBrandDisplayName`.
- `openAndPrintPopup` para `modules/shared/ui/` (consumidores: Comercial, Colaboradores, relatórios).
- `updateTopbarCompanyBadge` num módulo de shell/topbar, junto com o restante do contexto do usuário.

### 21.8 Paridade com o Corporate

Aplicada de forma independente a partir da `main` do SaaS: a fixture literal foi gerada do `app.js` deste
repositório e os trechos movidos vieram dela. Os arquivos envolvidos eram idênticos aos do Corporate na `main`, e o
resultado é byte a byte igual. Gerados neste repositório: `index.html`, baseline da guarda, dígitos F4/F5B (mesmos
valores do Corporate) e a referência do Chromium. Diferença legítima conhecida e sem efeito na C4: `api-client.js`
(comentário e jitter do retry do bootstrap).

## 22. UBX Marca da plataforma (2026-11-06) — proposta da §21.7

Marca integrada em 2026-11-06: Corporate [#1088](https://github.com/rocksbrothers-png/epi-controle/pull/1088),
main `bc85dfe3feff061999bf2417ff394fdd852ea6e4`; SaaS [#462](https://github.com/rocksbrothers-png/epi-controle-app/pull/462),
main `3f9374bd2934feec57c7e8ba153f5afab0b65a85`. Conferência em 2026-11-07:
13 checks aprovados e 2 pulados por produto; CodeQL Python e JavaScript aprovado nas duas bases.
Os resultados pulados não contam como aprovação. Na publicação posterior de Marca, os workflows
dos dois PRs e CodeQL foram aprovados; o Chromium C3 passou no CI apesar da divergência local
registrada. O texto da implementação abaixo preserva o histórico local.

Registro original da implementação local; não é uma C5.
Bases: Corporate `68855d8f0aa6972a33022f761a3f6760ef2c9ea4` (C4 #1087) e SaaS
`8551768723859a781d1802f371601048129e2e67` (C4 #461). No início: nenhuma PR aberta,
13 checks pós-merge aprovados e 2 pulados em cada produto. Os pulados não são aprovações.

### 22.1 Inventário e fronteiras

| Função | Entrada → retorno | Chamadores | Dependências / efeitos | Destino |
|---|---|---|---|---|
| `renderPlatformLogoPreview` | `logoValue` → vazio | upload, render da marca, troca de idioma | `state`, `refs`, `tr`, `companyLogoMarkup`, escape; prévia HTML | UI |
| `renderPlatformLoginLogoPreview` | `logoValue` → vazio | upload, render da marca, troca de idioma | `refs`, `tr`, logotipo seguro, escape; prévia HTML | UI |
| `handlePlatformLogoUpload` | evento → Promise | listener `change` no `init` | MIME PNG/JPEG/SVG, `fileToJpegDataUrl`, formulário, prévia e alertas | UI, só namespace |
| `handlePlatformLoginLogoUpload` | evento → Promise | listener `change` no `init` | MIME PNG/SVG, `fileToDataUrl`, formulário, prévia e alertas | UI, só namespace |
| `renderPlatformBrand` | — → vazio | `renderAll`, salvar marca | estado, formulário, topo, bindings de tradução e precedência do tenant no login | UI |
| `platformBrandDisplayName` | — → valor | exportações da interface Comercial | nome atual ou fallback, sem cache | UI, global legado |
| `savePlatformBrand` | evento → Promise | listener `submit` no `init` | `preventDefault`, Master, FormData, ator, CNPJ, integração, estado, render e alerta | UI, só namespace |

`modules/platform-brand/integrations/platform-brand-api.js` contém `saveBrand(values)`: mesmo
`POST /api/platform-brand`, duas entradas na chamada do cliente canônico `globalThis.api`, mesmas
opções e `JSON.stringify(values)`. Sem DOM, estado, permissões novas ou cliente paralelo.
`modules/platform-brand/ui/platform-brand-view.js` contém as sete funções. Nenhuma camada business
artificial foi criada. Os dois arquivos têm menos de 500 linhas e carregam após os helpers compartilhados,
antes da interface Comercial e do `app.js`.

### 22.2 Estado, padrão único e publicação

- A definição literal de `DEFAULT_PLATFORM_BRAND` foi para a UI da Marca. O `app.js` mantém a declaração
  existente como alias de `__EPI_PLATFORM_BRAND_UI__.DEFAULT_PLATFORM_BRAND`: **o mesmo objeto**,
  não uma cópia. Inicializador do estado, bootstrap e mensagens de acesso continuam usando esse alias.
  O objeto conserva a mutabilidade anterior; a fachada do módulo é congelada.
- Cada função lê as pontes existentes de `state`/`refs` na chamada. Sem armazenamento ou cache novos.
- As quatro síncronas preservam as globais legadas. As três async, anteriormente de bloco, permanecem
  somente no namespace congelado. `init` só troca as três referências pelos membros desse namespace;
  nenhum listener é movido, reordenado ou duplicado.
- Preservados corpos/efeitos; as mudanças locais são pontes explícitas, delegação HTTP e chaves neutras
  em condicionais, exigidas pelo lint vigente. Não foram alteradas mensagens ou regras.

### 22.3 Métricas e escopo

| Métrica | Base C4 | Esta branch |
|---|---:|---:|
| Linhas físicas do `app.js` | 16.394 | 16.292 |
| Declarações de nível superior | 676 | 669 |
| Funções de nível superior | 558 | 551 |
| Entradas de endpoint segundo a guarda | 94 | 93 |
| Ciclos entre scripts segundo a guarda | 0 | 0 |
| Arquivos em `static/js/modules/` | 55 | 57 |

Comparação AST com cada base: sete funções removidas; entre as declarações remanescentes, só
`DEFAULT_PLATFORM_BRAND` e `init` mudam. Nas 667 demais, fonte idêntica. `init` difere somente
nas três referências de listener. As 36 instruções de efeito no nível de composição são equivalentes.
Os sete corpos, retirando pontes/delegação e normalizando chaves neutras, têm AST equivalente ao original.
Baseline UBX reduzido pelo `--update`; adicionados apenas os registros das sete extrações, sem ampliar
permissões de crescimento. Permanecem cinco ciclos internos do monólito; zero entre scripts não os elimina.

### 22.4 Caracterização e validação

- Fixture literal gerada separadamente de cada base: `fixtures/app-before-ubx-platform-brand.js.txt`.
  Antes de mover: 815 comparações verdes por produto; depois, cinco comparações suplementares de
  uploads paralelos elevam o total para **820**, sempre nos cinco idiomas, sem divergências.
- `platform-brand-runtime.js` usa traduções, formatação, logotipo seguro e leitores compartilhados reais;
  simula DOM, arquivo/imagem/canvas, API e diálogos. Compara retornos, exceções, payloads, campos,
  estado, HTML, bindings e ordem dos efeitos. Cobre Master/demais perfis/sem sessão, troca de principal,
  bootstrap, respostas vazias/nulas, 401/403/500/rede, uploads inválidos/erro/concorrência e tenant no login.
- `node static/js/test/platform-brand-mutations.js`: **25/25** detectadas, exclusivamente em memória:
  método/caminho/corpo/ator, permissão, CNPJ, await, ordem, estado copiado, tenant, bindings, HTML,
  MIME/conversão, mensagens, fallback e publicação.
- `scripts/browser/ubx_platform_brand.py`: **16 passos × 5 idiomas por produto**, comparados às
  referências gravadas contra o `static/` da própria base antes de extrair. UI real, uploads de File,
  submit único, falhas HTTP, sessão/tenant e idioma. API interceptada; não abre banco. Incluído no
  workflow de Chromium, sem retirar ou flexibilizar passos existentes.
- Suíte JS: **693** testes por produto. Python selecionado: **206 Corporate / 204 SaaS**, sem pulados,
  cobrindo guarda UBX, contrato frontend/backend, build/assets, F4/F5B, segurança de logotipos,
  escopo/gestão comercial e gate i18n. Lint e sintaxe dos arquivos novos, guarda e build também passam.
- Bateria Python suplementar de CSP/saída XSS: **136 Corporate / 89 SaaS**, todos passaram, sem pulados.
  A diferença inclui o teste de redação CSP existente somente no Corporate.
- Regressões de Chromium C1–C4, SEC-C1-1, logotipos, saída XSS/CSP e i18n são executadas localmente;
  resultados e eventuais limites ficam no relatório desta entrega. CI/CodeQL da mudança não são
  executados remotamente porque esta etapa não autoriza push ou PR.
- F4/F5B recalculados pelas funções oficiais `_digesto_dos_pareados()` de cada produto. Iguais entre
  os produtos e validados pelos testes; nenhum gate enfraquecido. `index.html` regenerado por produto.

### 22.5 Segurança, paridade e riscos residuais

Backend, autorização (`require_master_actor`), autenticação, escopo de tenant/empresa/unidade,
pagamentos, contratos comerciais, banco e infraestrutura não foram alterados. Permanecem escapes,
validadores de logotipo e a precedência do tenant no login. Os módulos, `app.js`, scripts de carga,
testes e digestos pareados coincidem; diferenças legítimas de cliente HTTP, Devoluções, pagamentos
e HTML gerado permanecem. Fixtures e referências foram obtidas a partir de cada produto.

Reexecuções de navegador: quatro cenários com `Page.goto` excedendo os 4 segundos originais
(um de logotipo Corporate, dois de logotipo SaaS e um de saída XSS V1 Corporate) passaram na
reexecução específica, sem mudar testes, limite ou referências. As falhas iniciais ficam nos logs.

**Ressalva de regressão:** o Chromium existente da C3 reprova fotografias em ambos os produtos.
O mesmo roteiro inalterado contra cada base original também reprova nos cinco idiomas. Há variação
do número do contrato (`CT-901`/vazio) após recargas; os controles também registram variação de ordem
de chamadas comerciais em alguns idiomas. O diferencial Node da C3 (2.715 cenários) passa.
Não foram alterados código, teste ou golden da C3 para obter verde. Exige diagnóstico separado.

Comportamentos preexistentes preservados, sem correção silenciosa:
- O alerta de MIME inválido do upload da marca permanece em português (o de login usa `tr`).
- Gravações concorrentes não têm cancelamento/controle de resposta obsoleta: a última resposta a
  chegar pode substituir a marca em memória, inclusive após troca de principal. O teste diferencial
  fixa o comportamento existente; uma mudança exige proposta de comportamento/segurança separada.
- Se o módulo obrigatório da Marca não carregar, o alias não pode ser resolvido. A ordem e a carga
  única são guardadas e exercitadas no navegador; não foi introduzido fallback com estado duplicado.

Rollback: descartar/reverter exclusivamente o diff desta fatia e regenerar os artefatos a partir da
base correspondente. Nenhuma alteração de dados ou infraestrutura a desfazer.

### 22.6 Continuidade do plano completo

Marca integrada pelos PRs #1088 (Corporate) e #462 (SaaS).
Impressão compartilhada implementada localmente na §23; shell/topbar é a próxima proposta separada.
Continuam pendentes fluxos de Compras, Entregas, Estoque, Migração e resíduos de outros domínios;
Migração por último entre os domínios. Navegação/bootstrap e limpeza dos shims permanecem no final,
com auditoria de autorização e estado. Não há percentual global documentado para reportar.

## 23. UBX impressão compartilhada (2026-11-07) — continuação da §21.7

**Impressão integrada em [#463](https://github.com/rocksbrothers-png/epi-controle-app/pull/463).** Marca integrada (§22). As métricas abaixo preservam a implementação validada antes da publicação.
Bases confirmadas por fetch: Corporate `bc85dfe3feff061999bf2417ff394fdd852ea6e4` e SaaS
`3f9374bd2934feec57c7e8ba153f5afab0b65a85`. As duas branches independentes partem das respectivas main.
Não se trata de uma nova etapa do Comercial: é infraestrutura de UI compartilhada do plano completo.

### 23.1 Inventário, dependências e fronteiras

`openAndPrintPopup(html, features = 'width=1100,height=800')` foi para
`static/js/modules/shared/ui/print-popup.js` (34 linhas), carregado uma vez, antes dos consumidores e do app.
Preservada a global legada, com fachada congelada `__EPI_SHARED_PRINT_POPUP__` e flag idempotente.
Não foi criada camada business/integrations sem responsabilidade correspondente.

| Consumidor real | Origem | Opções / efeito quando bloqueado |
|---|---|---|
| `printCommercialHistory` | `commercial/ui/commercial-view.js` | 1100×800; alerta comercial traduzido |
| `printEmployeeAccessQr` | `employees/ui/employees-view.js` | 520×700; alerta legado |
| `printEmployeePortalLink` | `employees/ui/employees-view.js` | 520×700; mesma integração do portal e alerta legado |
| `printStockLabels` | `app.js` | padrão; retorno sem alerta |

A busca atual corrige a descrição genérica de “relatórios” nas propostas históricas: estes são os
quatro chamadores efetivos. Os chamadores permanecem intactos. `safeOn` continua global no app e
é resolvido somente quando o helper é chamado, após o boot; sem chamada no carregamento do módulo.
Demais dependências: `globalThis.open`, documento da popup, `setTimeout` e `console.warn`.
Sem estado, refs, rede, storage, cache ou permissões dentro do helper.

### 23.2 Contrato preservado e segurança

- Mesmos argumentos de `open`, coerção `String(html || '').trim()`, retorno nulo quando bloqueado e
  retorno da própria popup para HTML vazio. Mesma ordem document.open → write → close.
- Foco antes da impressão; timer de 80 ms quando completo; caso contrário load com once e fallback
  de 500 ms. O comportamento legado permite duas impressões (load + fallback); não foi deduplicado.
- Falhas de focus/print continuam contidas com o mesmo aviso. Falhas anteriores, incluindo abertura,
  escrita e conversão, continuam propagadas. Nenhuma mensagem, regra ou idioma foi alterado.
- O helper continua recebendo HTML pronto: não é sanitizador. Os escapes e a construção das URLs
  permanecem nos chamadores. Não se deve passar texto externo diretamente como HTML confiável.
  Autorizações do portal e escopo de tenant/empresa/unidade continuam no backend, sem mudança.
  A prova de navegador cobre 403 sem popup, conteúdo especial/malicioso e chamadas dos consumidores;
  o smoke adicional usa Window/Document reais com focus/print interceptados para evitar diálogo do SO.

### 23.3 Métricas e prova do escopo

| Métrica | Main com Marca | Esta fatia local |
|---|---:|---:|
| Linhas físicas (`wc -l`) do app.js | 16.292 | 16.269 |
| Declarações superiores | 669 | 668 |
| Funções superiores | 551 | 550 |
| Entradas de endpoint no app (guarda) | 93 | 93 |
| Arquivos JS em modules | 57 | 58 |
| Ciclos entre scripts (namespaces) | 0 | 0 |
| Ciclos internos do app (AST) | 5 | 5 |

AST de todo o app remanescente idêntica à base, retirando somente openAndPrintPopup. Corpo extraído
equivalente, normalizando apenas duas chaves neutras de if exigidas pelo lint. Permanecem as 36
instruções de efeito na composição; init, listeners, bootstrap e os consumidores não foram modificados.
A guarda remove apenas essa declaração pelo --update e registra sua extração. Zero ciclos de namespaces
não significa ausência de dependências globais legadas (como safeOn).
index.html regenerado separadamente; F4/F5B atualizados pelas funções oficiais, sem flexibilizar gates.

### 23.4 Caracterização e validação

- Fixture literal obtida de cada base antes da extração: `fixtures/app-before-ubx-print-popup.js.txt`.
  `print-popup-runtime.js`: **740 comparações por produto**, antes e depois, sem divergências.
  Relógio determinístico; valores de HTML/opções, readyState, load antes/depois do fallback, once,
  ordem dos efeitos, identidade de retorno e falhas de cada operação, síncronas e assíncronas.
  Um oráculo independente fixa os principais resultados esperados.
- `print-popup-mutations.js`: **22/22 mutações detectadas**, somente em memória: opções/alvo/retorno,
  coerção/trim, escrita, ordem, foco, impressão, erros, readyState, evento e temporizadores.
- `scripts/browser/ubx_print_popup.py`: **45 passos de consumidores + 5 popups reais por produto**,
  cinco idiomas, equivalentes à referência gravada contra o static da própria base antes de extrair.
  Apenas a origem efêmera do servidor local é normalizada; HTML, paths, queries, eventos, alertas e
  payloads permanecem exatos. Observações brutas preservadas no pacote de evidências.
  Acrescentado ao workflow existente; nenhum teste, golden ou gate anterior foi removido ou relaxado.
- Suíte JS: **696 testes por produto**. Python selecionado: **342 Corporate / 293 SaaS**, sem pulados;
  guarda, contrato HTTP, build/assets, F4/F5B, escopo comercial, I18N, CSP e saída/logotipos XSS.
  ESLint, Ruff, sintaxe, guarda e build aprovados. Um aviso de depreciação do pytest em cada produto.
- Regressões adicionais de navegador e seus resultados: ver relatório local desta entrega.
  Registro histórico local. Impressão posteriormente integrada em #463; base conferida em 2026-11-07: `211c0f56ab663543eccdee281259ac04f77ba9bc`.

### 23.5 Plano completo e próxima fatia

Inventário reproduzível: `node scripts/audit_app_js.js --json /tmp/ubx-inventory.json --summary`.
Os 550 nomes, localização, domínio inferido, dependências e efeitos foram exportados por produto no
pacote local de revisão. A classificação por nome é heurística; não define por si só a fronteira de uma fatia.
Continuam cinco SCC internos (maior: 10 declarações) e forte acoplamento a state, refs, tr e permissões.

Próxima proposta formal da §21.7: **shell/topbar**, começando pela apresentação
`updateTopbarCompanyBadge` em `modules/shell/ui/`. Dependências: usuário atual, DOM do badge,
escapeHtml, tr e EpiI18n; chamador applyRoleVisibility. Preservar leitura do usuário a cada chamada,
fallback unit_name/current_unit_name, classes, HTML escapado e retorno sem badge.
Caracterizar usuário/empresa/unidade ausentes, acesso geral, mudança de usuário/tenant/idioma e nomes
maliciosos nos cinco idiomas. Não mover applyRoleVisibility nem suas decisões de autorização junto
com a apresentação. O inventário do restante do contexto do usuário precede qualquer ampliação da fatia.

Depois permanecem fluxos de Compras, Entregas, Estoque e resíduos dos demais domínios; Migração por
último entre os domínios. Navegação/bootstrap (Etapa 3) e limpeza dos shims ficam no final, com auditoria
de estado e autorização. Pagamentos fora desta UBX. Sem percentual global: não existe denominador aprovado.

Rollback local: descartar exclusivamente o diff da impressão e regenerar index/digestos com a base
correspondente. Nenhuma mudança de dados, segredos, configuração de produção ou infraestrutura.


## 24. UBX Shell/Topbar (2026-11-07) — continuidade da §21.7/§23.5

### 24.1 Fronteira e inventário antes da extração

Inventário detalhado: [UBX_SHELL_TOPBAR_INVENTARIO.csv](UBX_SHELL_TOPBAR_INVENTARIO.csv).
São 70 funções relacionadas por produto: 62 no app e oito com donos já existentes; 14 extraídas,
56 preservadas no respectivo dono. As linhas do CSV referem-se à base anterior à extração.
Inclui responsabilidade, chamadores, dependências, DOM/endpoints/efeitos, autorização, destino e risco.

| Módulo `modules/shell/ui/` | Funções extraídas |
|---|---|
| `shell-view.js` | closeMobileMenu, openMobileMenu, applyMobileUxVisibility, isSidebarCollapsedPref, applySidebarCollapsed, toggleSidebarCollapsed, applyMenuGroupVisibility |
| `topbar-view.js` | updateTopbarCompanyBadge, applyThemeToggleUI, setupThemeToggle |
| `settings-drawer.js` | applyTableDensityPref, _settingsDrawerBodyHtml, _settingsDrawerFooterHtml, openSettingsDrawer |

Módulos UI coesos; nenhuma camada business/integrations artificial. Globais legadas síncronas e
assinaturas preservadas, namespaces congelados e guardas de carga idempotente. `state` e `refs`
são lidos pela ponte dentro de cada chamada; não há cópia persistente de principal ou preferências.
Dependências globais legadas (tr, escapeHtml, safeOn, dono de preferências, drawer) permanecem explícitas.

Permanecem no app: applyRoleVisibility e sua projeção do usuário; dono canônico de preferências,
_applySettings/aplicarPreferenciasNaTela, autenticação/logout, bootstrap, init, registradores,
bindMobileUxBehavior (inclui permissão de Compras), bindMenuNavigation, histórico/breadcrumb/abas.
Marca e Perfil Master mantêm seus módulos donos. Não foi criado seletor global de contexto inexistente.
A chamada direta repetida de setupThemeToggle já criava closures distintas na base; essa semântica
foi preservada. O uso normal continua protegido pelos boot guards, testado com recarga dos scripts.

### 24.2 Segurança, paridade e prova de escopo

O AST inteiro do app remanescente é idêntico à base removendo somente as 14 declarações.
Corpos extraídos equivalentes após normalizar apenas aliases de state/refs e chaves neutras do lint.
Os 36 efeitos de composição, assinaturas, chamadores, ordem de eventos, autorização e persistência
permanecem. Nenhum endpoint, backend, dependência, CSS ou configuração de produção alterado.
Template literals preservam exatamente o whitespace original, verificados pelo teste diferencial.

Corporate e SaaS foram caracterizados separadamente contra as respectivas bases. Diferenças
legítimas entre produtos foram preservadas; não houve cópia de app.js entre produtos.
As novas funções/módulos e harness são equivalentes nos dois produtos, mas cada fixture original
foi extraída do seu próprio app. Dados do navegador são sintéticos; nenhuma sessão real ou segredo.
Nomes maliciosos de empresa/unidade mantêm escape e nenhum código injetado executa.

| Métrica | Main com Impressão | Shell/Topbar |
|---|---:|---:|
| Linhas físicas do app.js (`wc -l`) | 16.269 | 16.126 |
| Declarações superiores | 668 | 654 |
| Funções superiores | 550 | 536 |
| Endpoints no app (guarda) | 93 | 93 |
| Arquivos JS em modules | 58 | 61 |
| SCC internos do app | 5 | 5 |
| Ciclos entre scripts (namespaces) | 0 | 0 |

### 24.3 Caracterização, mutações e regressões

- Fixture literal de cada base: `static/js/test/fixtures/app-before-ubx-shell-topbar.js.txt`.
  `shell-topbar-runtime.js`: 725 comparações por produto nos cinco idiomas, sem divergências;
  DOM/eventos/storage/retornos/erros, dono real de preferências, troca de contexto e papéis.
- `shell-topbar-mutations.js`: 29/29 mutações detectadas em cada produto, exclusivamente em memória;
  abertura/fechamento, permissões de menu, contexto atual, escapes, tema/densidade, drawer,
  namespace e guarda de carga. SaaS pendente na interrupção foi concluído na retomada.
- Suíte JavaScript: 699 aprovados por produto. Testes antigos de drawer/sidebar leem também os
  módulos servidos; todas as assertivas originais preservadas. Suítes UBX anteriores intactas.
- Python selecionado ampliado: 362 Corporate / 313 SaaS, sem pulados; segurança, CSP, saída XSS,
  contrato HTTP, escopo comercial/multi-tenant, I18N, assets/build e F4/F5B. Um aviso pytest por produto.
  Inclui os 20 testes F3 por produto; a seleção inicial de 342/293 também passou. O CI completo
  revelou o gate da promessa de preferências restrito a app.js. Ele passou a ler app + módulo
  servido do drawer, preservando as três assertivas e verificando a presença do script. F3: 20/20
  em ambos. Gate oficial Ruff F401 de tests/scripts aprovado; demais funções do arquivo intactas.
- Regressões Chromium adicionais aprovadas nos dois produtos e nos cinco idiomas: Marca (80 passos),
  Impressão (45 passos + cinco popups reais), I18N geral, CSP com seis controles negativos,
  navegação (transferência, arquivamento, perda de acesso, clique duplo e recargas). C3 passou
  na branch e na main exata nos cinco idiomas; instabilidade histórica não reproduzida nesta execução.
- Guarda UBX, build, sintaxe, ESLint dos módulos/testes novos e Ruff do harness aprovados.
  F4/F5B recalculados pelas funções oficiais; nenhum gate flexibilizado.
- Chromium local: 10/10 casos funcionais e 260 passos por produto (cinco idiomas × duas ordens).
  Comparação visual estrita: 108/110 capturas idênticas; as demais falham somente em
  `13-topbar.png` (16–17 pixels), com as mesmas variantes encontradas nas capturas da própria main.
  Isso não equivale a uma aprovação visual. CI e classificação final no relatório e PR desta fatia.
  `scripts/browser/ubx_shell_topbar.py --output /tmp/shell --baseline-static /tmp/main/static`
  exercita cinco idiomas, desktop/mobile, login/logout reais, preferências por usuário/aba,
  contexto atual, navegação, scripts repetidos, drawer, erro 403 e bootstrap degradado/recuperação.

### 24.4 Diagnóstico de I18N na base

`EpiI18n.ready` é uma Promise já resolvida e não representa o término do tenant-init. A resposta de
`/api/tenant/resolve` pode chegar antes ou depois de app.js montar os rótulos mobile; o handler
`epi:langchange` usa debounce real de 60 ms. Main × main reproduziu diferenças de bindings/aria
no primeiro carregamento e título ainda pendente. Nenhuma função de produção de I18N foi alterada.

O harness espera o widget real criado após tenant-init e observa a fila de debounce preservando
atraso, argumentos, cancelamento e this. Controla separadamente as duas ordens reais de rede:
`tenant-before-shell` e `tenant-after-shell`, entregando as mesmas respostas, sem sleeps artificiais.
A referência deste teste novo foi registrada novamente apenas contra o static imutável da main,
para as duas ordens. A referência inicial e as reproduções main × main permanecem nas evidências.
Nenhum atributo DOM é descartado; HTML completo é comparado por hash, com observação bruta salva.
Só a origem efêmera local é normalizada. Nenhum golden de C1–C4/Marca/Impressão foi alterado.

Chromium por software e perfil sRGB idênticos na base/branch; a comparação PNG continua exata,
sem limiar ou tolerância. Mesmo assim, main × main reproduziu diferença de 17 pixels nos contornos
arredondados da captura mobile 13-topbar.png (geometria igual, DOM/estado/eventos iguais), também
em processos novos. O gate visual permanece estrito. Se falhar no CI, o PR fica BLOQUEADO para
integração até resolução ou decisão expressa; não contar essa execução como aprovação visual.
Capturas, geometria, reprodução e resultados por idioma ficam nas evidências de publicação.
Esse controle de teste não corrige a variação preexistente da inicialização de I18N em produção.
A regressão histórica de Chromium C3 permanece habilitada com sua referência original.
Nas capturas controladas de cada base foram encontradas, por SHA-256, ambas as variantes exatas
observadas em todas as diferenças da branch (pt-BR/en-GB/nb-NO Corporate; pt-BR/nb-NO SaaS).
A prova e os arquivos originais estão no pacote de revisão, sem reduzir o gate a uma tolerância.

### 24.5 Plano completo restante e próxima proposta

Inventário completo reproduzível: `node scripts/audit_app_js.js --json /tmp/app-inventory.json --summary`.
Permanecem 536 funções: 416 síncronas e 120 async; 654 declarações ao todo. O inventário AST por
produto e a prova de escopo ficam no pacote de revisão. Classificação de domínio por nome é heurística.
Ainda há cinco SCC (maior com dez declarações), state com fan-in 186, tr 161 e refs 79;
init tem 985 linhas, loadBootstrap 159 e showView 133. Zero ciclos entre scripts não elimina esse acoplamento.

C1, SEC-C1-1, C2, C3, C4, Marca e Impressão estão integradas; Shell/Topbar aguarda integração
expressamente autorizada. Próxima proposta do plano completo: Compras, começando por uma fatia
coesa de apresentação/seletores sem efeitos (candidatos isBuyerQuotationStatus e purchaseStatusBadge),
com inventário próprio, chamados/dependências, caracterização e revisão antes de ampliar escopo.
Os 48 itens/788 linhas classificados como Compras incluem dados e funções; não são 48 funções puras.
Não antecipar HTTP, permissões, confirmação/recebimento nem mutações de estoque junto da apresentação.

Depois: Entregas, Estoque e resíduos dos demais domínios; Migração por último entre domínios.
Navegação/bootstrap (Etapa 3) e limpeza dos shims permanecem no final, com auditoria de estado e
autorização. Pagamentos fora da UBX. Sem percentual global: inexiste denominador aprovado.
Rollback após integração: reverter exclusivamente o commit desta fatia e regenerar index/digestos
pelos mecanismos oficiais; nenhuma migração de dados. Publicação autorizada apenas em PR rascunho;
merge/deploy e qualquer implementação da próxima fatia exigem autorização expressa.

## 25. UBX Compras P1 (2026-11-17): apresentação de status de Compras

Base: Corporate `main` `aee4cac3`, SaaS `main` `bed9d31` (Shell/Topbar, Compras CO-1 e Ficha 360° F0/F1 já
integrados; `static/app.js` idêntico nos dois produtos). Primeira fatia da Fase 2 de Compras prevista no plano:
apresentação e seletores sem efeitos. Somente JavaScript do frontend: nenhum arquivo de backend, banco, migrações,
endpoints, contrato HTTP, permissões, `modules/payments`, `pagamento.js`, checkout, webhook ou assinatura de EPI.

### 25.1 Inventário e decisão

| Declaração | Natureza | Chamadores | Destino | Extrair na P1? |
|---|---|---|---|---|
| `PURCHASE_STATUS_LABELS`, `ITEM_STATUS_LABELS` | rótulos (getters com `tr`) | listas, detalhe, eventos e toasts do `app.js` | `modules/purchases/ui/purchase-status-view.js` (alias no `app.js`) | **Sim** |
| `PO_STEPPER_STEPS`, `PO_STEP_INDEX`, `buildPoStepper` | apresentação pura (usa `dsStepper`) | detalhe da PO | `purchase-status-view.js` | **Sim** |
| `purchaseStatusBadge` | apresentação pura | listas de requisições/POs e detalhe | `purchase-status-view.js` | **Sim** |
| `PURCHASE_BUYER_QUOTE_STATUSES`, `isBuyerQuotationStatus` | regra pura | importação de cotação (combinada com `hasPermission`) | `modules/purchases/business/purchase-status-rules.js` | **Sim** — a permissão continua no app e no backend |
| `PURCHASE_APPROVAL_REJECTION_REASONS` | lista de motivos | `views/purchases.js` (com fallback idêntico) | permanece | **Não** — sem ganho nesta fatia |
| `buildSupplierInclusionMailto`, `checkSupplierAuthorized`, `_parseSuppliersRows` | fornecedores (lê sessão/DOM/arquivo) | cadastro de fornecedores | permanecem | **Não** — fatia própria de Fornecedores |
| cargas, ações de fluxo, aprovação, recebimento, funções de compra | HTTP / permissões / estoque | — | permanecem | **Não** — fatias separadas |

### 25.2 O que mudou

- Corpos movidos sem alteração (só a indentação do IIFE). `buildPoStepper`, `purchaseStatusBadge` e
  `isBuyerQuotationStatus` continuam globais com o mesmo nome (eram globais pelo Annex B) e entram nos namespaces
  congelados `__EPI_PURCHASE_STATUS_UI__` e `__EPI_PURCHASE_STATUS_RULES__`.
- Os mapas eram `const` de bloco: ficam só no namespace, e o `app.js` mantém aliases por referência
  (`PURCHASE_STATUS_LABELS`, `ITEM_STATUS_LABELS`). `PO_STEPPER_STEPS`, `PO_STEP_INDEX` e
  `PURCHASE_BUYER_QUOTE_STATUSES` não têm outro uso e saíram do `app.js`.
- Os mapas **não** são publicados no `globalThis`: `views/purchases.js` lê `globalThis.ITEM_STATUS_LABELS` e hoje cai
  no fallback `{}`; publicá-los mudaria aquela tela (ver 25.6). O teste de contrato trava isso.
- `_scripts.html`: os dois módulos carregam depois de `ui-helpers.js` e antes de `views/purchases.js` e do `app.js`.
- Testes existentes ajustados pela mudança de lugar, sem mudar a intenção: dois testes de texto de
  `tests/test_static_assets.py` passam a ler a lista de status no módulo de regras; o uso de
  `isBuyerQuotationStatus(pr.status)` combinado com as permissões continua conferido no `app.js`.

### 25.3 Métricas

| Métrica | Antes | Depois |
|---|---|---|
| Linhas do `app.js` | 16.126 | 16.079 |
| Declarações de nível superior (guarda) | 654 | 648 |
| Endpoints no `app.js` | 93 | 93 |
| Ciclos entre scripts | 0 | 0 |

### 25.4 Equivalência

- Caracterização antes de mover (commit próprio, verde contra o `app.js` original): fixture literal
  `fixtures/app-before-ubx-purchases-p1.js.txt` e `purchase-status-runtime.js`, com o motor de tradução real e os
  cinco catálogos, `dsStepper` real, idioma não suportado, catálogos vazios (texto de fallback do código), sem motor
  de idioma e troca de idioma sem recriar os mapas. Todos os status conhecidos e bordas (`undefined`, `null`, `0`,
  `false`, `NaN`, maiúsculas, espaços, `__proto__`, `constructor`, `toString`, arrays, objeto com `toString`, marcação)
  × 10 extras do badge: 990 observações, 14.100 resultados, 0 divergências.
- Mutação (`purchase-status-mutations.js`): 21/21 sabotagens detectadas. Mutante equivalente conhecido e não listado:
  `String(status ?? '')` no lugar de `String(status || '')` só difere para `0`/`false`/`NaN`, que não são status de
  cotação.
- Chromium (`scripts/browser/ubx_purchase_status.py`, no workflow de navegador): as três globais com todos os status,
  extras e chamadas sem argumento, e a visibilidade no `globalThis`, antes e depois de trocar o idioma, reproduzem a
  referência gravada da `main` DESTE repositório (`static/js/test/fixtures/ubx-purchases-p1-browser.json`) nos cinco idiomas; uma
  sabotagem na cor do badge reprova.

### 25.5 Segurança e isolamento

Autorização, escopo de empresa/unidade e isolamento por tenant seguem no backend, sem mudança. `isBuyerQuotationStatus`
continua sendo só uma condição de exibição combinada com `hasPermission` no app; nenhuma decisão foi transferida.
Nenhum listener, HTTP ou armazenamento no navegador foi movido.

### 25.6 Achados preexistentes (preservados; propostas separadas)

- **SEC — badge sem escape:** `purchaseStatusBadge` interpola o rótulo (com fallback para o próprio `status`) e `extra`
  (que inclui `postponed_until` vindo do servidor) sem `escapeHtml`. Hoje os valores são enums e datas do backend, mas
  falta defesa em profundidade. Proposta: escapar `label` no módulo, com teste de marcação, numa fatia de segurança.
- **FIX — rótulos de item no modal do requisitante:** `views/purchases.js` (`openRequesterReviewModal`) lê
  `globalThis.ITEM_STATUS_LABELS`, que nunca existiu (o mapa era de bloco), e mostra o código cru do status. Proposta:
  ler `globalThis.__EPI_PURCHASE_STATUS_UI__.ITEM_STATUS_LABELS`, com teste e Chromium, numa correção própria.

### 25.7 Próximas fatias de Compras (cada uma com autorização própria)

1. Fornecedores: `buildSupplierInclusionMailto`, `_parseSuppliersRows`, `checkSupplierAuthorized` (ui/business).
2. Itens da PO: `buildPoItemRow`, `collectPoItems`, `updatePoTotal` e seletores (ui), sem HTTP.
3. Funções de compra: renderizações e filtros de `renderPurchaseFunction*` (ui), HTTP em `integrations`.
4. Cargas e ações (`load*`, `submitPo*`, `executePurchaseWorkflowAction`): por último, com auditoria de permissão.

### 25.8 Paridade com o Corporate

Aplicada de forma independente a partir da `main` do SaaS: a fixture literal foi gerada do `app.js` deste
repositório (idêntico ao do Corporate na base) e os módulos vieram dela; o resultado é byte a byte igual. Gerados neste
repositório: `index.html`, baseline da guarda, dígitos F4/F5B e a referência do Chromium.

## 26. SEC-COMPRAS-1 (2026-11-18): XSS armazenado no badge de status de Compras

Base: Corporate `main` `4a1b3ff7`, SaaS `main` `e168a0d` (Compras P1 integrada nos dois: #1104/#478; `app.js`
idêntico). Correção de saída somente no frontend; nenhum endpoint, contrato, regra de negócio, permissão, banco,
migração ou infraestrutura alterado.

### 26.1 Causa

1. O backend aceita `postponed_until` como texto livre: `modules/purchases/service.py` (aprovação da PO e
   mudança de status da requisição) só faz `strip` e exige valor não vazio.
2. A interpolação do `tr` não escapa valores (`static/i18n.js`, `_interpolate`).
3. `static/app.js` monta `tr('Até: {p0}', {p0: pr.postponed_until})` (lista de requisições) e
   `tr('Até {p0}', {p0: po.postponed_until})` (detalhe da PO) e passa o resultado como `extra` de
   `purchaseStatusBadge`.
4. `purchaseStatusBadge` (`static/js/modules/purchases/ui/purchase-status-view.js`) inseria
   `status + extra` no `<span>` sem escape, e o HTML vai para `innerHTML`.

Efeito: um usuário autenticado que pode prorrogar grava marcação que executa para os outros usuários autorizados do
mesmo tenant que abrem a lista de requisições ou o detalhe da PO. O status sem rótulo conhecido também caía cru no
badge. A CSP não substitui a correção de saída (o SPA segue Report-Only em produção salvo `CSP_MODE=enforce`).

### 26.2 Correção

- Uma linha: o conteúdo do `<span>` passa a ser `escapeHtml(label)`, o escape oficial de
  `static/js/views/view-helpers.js` (já carregado antes do módulo em `_scripts.html`). A marcação do `<span>`,
  as classes e o estilo continuam do componente. Sem dependência nova e sem escape duplo: os chamadores passam texto
  cru (saída do `tr`), e o escape acontece uma única vez, na montagem do HTML.
- Textos legítimos inalterados: as 195 traduções do componente (39 chaves × 5 idiomas: `pt-BR`, `en-GB`, `es-ES`,
  `fr-FR`, `nb-NO`) não têm `& < > " '`, então o escape é identidade para elas.

### 26.3 Testes

- `purchase-status-runtime.js`: a referência continua a cópia literal da `main` anterior à P1; a expectativa passa a
  ser essa saída com o conteúdo do `<span>` escapado (estrutura e estilo byte a byte iguais). 990 observações /
  14.100 resultados nos 5 idiomas, catálogos vazios, idioma inválido, sem motor e troca de idioma: zero divergências;
  1.939 badges com marcação ficam escapados, todos os demais idênticos.
- Teste novo de neutralização: 410 verificações com 10 cargas (marcação, `"><script>`, aspas simples, `</span>`,
  texto já escapado, datas legítimas) em `postponed_until` via `tr` real e como status forjado: estrutura e estilo
  preservados, nenhum `< > " '` vivo no rótulo, o conteúdo aparece como texto, `&amp;` vira `&amp;amp;` (sem escape
  duplo) e todos os rótulos legítimos saem iguais ao texto puro. Escrito antes da correção e reprovando na `main`.
- Mutação (`purchase-status-mutations.js`): 25/25. Novas: escape removido, escape só do status, escape duplo e escape
  incompleto (sem aspas) — todas reprovam.
- Chromium (`scripts/browser/ubx_purchase_status.py`): equivalência nos 5 idiomas contra a referência gravada da
  `main` DESTE repositório com o mesmo modelo de escape (referência não regravada; 14 badges por idioma diferem só pelo escape), e
  cenário de ponta a ponta que renderiza a lista real de requisições e o detalhe real da PO com a API simulada
  devolvendo `postponed_until` e status maliciosos: 0 elementos injetados, 0 execuções, 3 badges sem filhos com o
  conteúdo como texto. Contraprova: o mesmo roteiro contra o `static/` da `main` reprova com o `<img>` injetado.

### 26.4 Riscos residuais e fora do escopo

- O backend continua aceitando `postponed_until` como texto livre (validação ISO é mudança de contrato; decisão
  separada). O outro ponto que exibe `postponed_until` (solicitações de EPI, `app.js`) já é seguro:
  passa por `formatDate` (não-data vira `-`) dentro de `EpiI18n.bindText`, que escapa a saída.
- Pendências independentes mantidas: rótulos do modal do requisitante (§25.6), nove funções sem uso comprovado,
  fatia de Fornecedores.
- Rollback: reverter o commit da correção (os testes novos reprovam de propósito sem ela).

### 26.5 Paridade com o Corporate

Aplicada de forma independente a partir da `main` do SaaS (`e168a0d`); os testes foram escritos e vistos reprovando aqui antes da correção. Módulo, testes e roteiro do Chromium são byte a byte iguais aos do Corporate; `index.html` foi gerado neste repositório.

## 27. FIX — rótulos de status no modal do requisitante (2026-11-19)

Base: Corporate `main` `4555dd95`, SaaS `main` `fcdcf94` (SEC-COMPRAS-1 integrada: #1107/#481). Pendência registrada
na §25.6. Só frontend; nenhum endpoint, contrato, regra, permissão, banco ou infraestrutura alterado.

### 27.1 Causa

`openRequesterReviewModal` (`static/js/views/purchases.js`) lia `globalThis.ITEM_STATUS_LABELS`. Esse objeto nunca
existiu no `globalThis`: o mapa era `const` de bloco no `app.js` e, desde a UBX Compras P1 (§25), vive só no namespace
congelado `__EPI_PURCHASE_STATUS_UI__`. O fallback `{}` fazia os itens bloqueados (`approved`, `ordered`, `received`,
`closed`) aparecerem com o código interno. A saída já passava por `esc()`; não havia XSS.

### 27.2 Correção

- Uma linha: `globalThis.__EPI_PURCHASE_STATUS_UI__?.ITEM_STATUS_LABELS || {}`. Reutiliza o catálogo oficial (getters
  com `tr`, traduzidos no idioma ativo); nenhum mapa ou global novo. O módulo carrega antes de `views/purchases.js` em
  `_scripts.html`, e a leitura acontece na abertura do modal.
- Os códigos enviados à API não mudam (o modal só lê `item.status` para exibir); a separação editáveis/bloqueados,
  os eventos e o fechamento não mudam.
- `index.html` regenerado; dígitos F4/F5B recalculados com `_digesto_dos_pareados()` (o arquivo é pareado).

### 27.3 Testes

- `static/js/test/requester-modal-labels-runtime.js`: contexto isolado com o motor de tradução real e os 5 catálogos,
  `view-helpers`, o módulo de status e o próprio `views/purchases.js`, com DOM mínimo simulado. Abre o modal real e
  confere, nos 5 idiomas, o rótulo de cada status bloqueado contra a chave declarada no módulo e o JSON do catálogo
  (expectativa independente), a ausência do código interno, a separação dos itens, o escape do nome do EPI, que os
  itens não são alterados e o fechamento por "Cancelar" e por clique fora: 35 verificações. Reprova sem a correção
  (`pt-BR: rótulo de approved deveria ser "Aprovado"`).
- Chromium (`scripts/browser/ubx_purchase_status.py`): cenário novo abre o modal real na SPA nos 5 idiomas e confere
  os rótulos do catálogo, nenhuma execução de marcação, fechamento ao cancelar e códigos preservados. Contraprova: o
  mesmo roteiro contra o `static/` da `main` reprova com `(approved)`, `(ordered)`, `(received)`, `(closed)`.

### 27.4 Traduções a revisar (não alteradas nesta correção)

Todas as 16 chaves de `ITEM_STATUS_LABELS` existem nos 5 catálogos, mas 7 valores estão em inglês onde deveriam estar
traduzidos: `portal.statusApproved` ("Approved") em `es-ES`, `fr-FR` e `nb-NO`; `portal.statusInRequest`
("In requisition") em `es-ES`, `fr-FR` e `nb-NO`; `portal.statusReceived` ("Received") em `nb-NO`. Proposta: corrigir os
valores nos catálogos em uma fatia de I18N, com a verificação de completude existente.

### 27.5 Paridade com o Corporate

Aplicada de forma independente a partir da `main` do SaaS; `views/purchases.js`, o módulo, o teste e o roteiro do Chromium são byte a byte iguais aos do Corporate. `index.html` e dígitos F4/F5B gerados neste repositório.

## 28. UBX Fornecedores F1 (2026-11-23): importação de planilha de fornecedores

Base: SaaS `main` `a58bf49`, Corporate `main` `5ab5851f` (modal do requisitante integrado: #1109/#483). Só frontend;
nenhum endpoint, contrato, regra de negócio, permissão, banco, CSP, CDN ou tradução alterado.

### 28.1 Escopo e decisão arquitetural

| Declaração | Antes | Depois |
|---|---|---|
| `_parseSuppliersRows(rawRows)` | `function` no `app.js` (global implícita, Annex B) | `modules/purchases/business/supplier-import-rules.js`, `_parseSuppliersRows(rawRows, resolveNameLabel)` |
| `_loadSheetJS()` | `async function` de bloco no `app.js` | `modules/purchases/integrations/supplier-import-loader.js`, `_loadSheetJS({ win, doc, errorMessage })` |
| `importSuppliersCSV()` | `app.js` | permanece no `app.js`: injeta as dependências e coordena a importação |

- A cópia literal dos dois corpos violava a guarda (`business/` chamava `tr(`; `integrations/` usava `document.`). A
  guarda não foi alterada: as dependências passaram a chegar por parâmetro (injeção), por decisão do responsável.
- `resolveNameLabel` e `errorMessage` são **funções**, não valores: o original só chamava o tradutor quando
  `nome`/`name`/`Name` estavam vazios (por linha) e só montava a mensagem de erro no `onerror`. Passar valores
  anteciparia essas chamadas; as mutações "rótulo avaliado antecipadamente" e "mensagem antecipada" provam a diferença.
- Os corpos são idênticos ao original, exceto pelas trocas `tr('signature.name', …)` → `resolveNameLabel()`,
  `tr('ui.app.nao_foi_possivel_carregar_…')` → `errorMessage()`, `window` → `win` e `document` → `doc`. URL do SheetJS,
  ordem dos passos, mensagens e o comportamento de carga (atalho quando `XLSX` já existe; chamadas concorrentes antes
  da carga anexam um script cada, como antes) não mudam.
- Globais: cada módulo publica só a flag `__EPI_MODULE_SUPPLIER_IMPORT_{RULES,LOADER}_LOADED__` e o namespace congelado
  `__EPI_SUPPLIER_IMPORT_{RULES,LOADER}__`. A global implícita `_parseSuppliersRows` **deixa de existir**: não tinha
  chamador fora do `app.js` (busca em `static/`, `templates`, Python e HTML) e republicá-la com outra assinatura seria
  uma global nova com contrato diferente. `_loadSheetJS` já era de bloco.
- Sem ciclos: os dois módulos não se referenciam, não leem nada carregado depois deles e carregam em `_scripts.html`
  depois de `purchase-status-view.js` e antes de `views/purchases.js` e do `app.js`.
- `app.js` 16.079 → 16.057 linhas; 648 → 646 declarações (catraca `--update`); 93 endpoints; zero ciclos.

### 28.2 Testes

- Caracterização (`static/js/test/supplier-import-runtime.js`, commit próprio antes da extração): cópia literal
  (`fixtures/app-before-ubx-suppliers-f1.js.txt`) × implementação atual, no motor de tradução real com os 5 catálogos,
  idioma não suportado, catálogos vazios e sem motor. 16 conjuntos de linhas (CSV, XLS com números/booleanos,
  cabeçalhos alternativos e maiúsculos, linhas vazias, sem nome, BOM) + 8 entradas inválidas + 7 cenários de carga
  (pré-carregado, `XLSX` falsy, sucesso, sucesso sem `XLSX`, erro, concorrência, sem `<head>`): 288 observações,
  360 resultados, zero divergências antes **e** depois da extração. O adaptador do teste injeta as dependências com o
  mesmo texto do `app.js`, e os contratos conferem esse texto, os namespaces congelados, as globais publicadas, a
  ausência de leitura de tradutor/DOM/janela/estado/HTTP/storage nos módulos e a ordem de carga.
- Mutações (`supplier-import-mutations.js`, em memória): 32/32 detectadas — 15 no parser, 9 no carregador e 8 na
  injeção do `app.js`. Mutante equivalente conhecido (não listado): remover o `|| ''` final do nome.
- Chromium (`scripts/browser/ubx_supplier_import.py`, referência gravada da `main`): importação real pelo campo
  `#compras-suppliers-csv` nos 5 idiomas — sem arquivo, CSV `;` com BOM, CSV `,`, CSV vazio, sem coluna nome, XLS sem
  CDN, `.xlsx`, `.xls` com SheetJS já carregado, erro 500 no upload e troca de idioma; corpo do POST, mensagens,
  scripts injetados e chamadas ao SheetJS idênticos.
- Ajustes de teste necessários pela mudança de arquivo (sem afrouxar nada):
  `tests/test_security_csp_v1.py::test_spa_external_scripts_match_what_the_frontend_loads` passa a procurar scripts
  injetados em `app.js` **e** em `static/js/modules/**` (antes só `app.js`; a igualdade com `core/csp.py` continua
  exata); dígitos F4/F5B recalculados com `_digesto_dos_pareados()`.

### 28.3 Pendências registradas (fora desta fatia)

- **CDN/SRI do SheetJS:** resolvido na SEC-SHEETJS-1 (§29).
- **CSP:** `CSP_MODE` efetivo em produção não verificado nesta fatia.
- **Traduções:** a mensagem de sucesso `Importado: N novos, M atualizados.` é português fixo no `app.js`; os 7 valores
  em inglês da §27.4 seguem pendentes. Fatia de I18N.
- **Deploy:** nenhuma das fatias recentes foi verificada em produção nesta sessão; deploy só com autorização própria.

### 28.4 Paridade com o Corporate

Aplicada de forma independente a partir da `main` do SaaS. A cópia literal (`fixtures/app-before-ubx-suppliers-f1.js.txt`)
foi gerada do `app.js` deste repositório e a referência do Chromium gravada da `main` deste repositório; ambas saíram
byte a byte iguais às do Corporate. `app.js`, módulos, testes, guarda, baseline e roteiro do Chromium são idênticos aos
do Corporate; `index.html` (só `asset_version` difere) e dígitos F4/F5B foram gerados aqui.

### 28.5 Integração, reconciliação e blindagem (2026-11-29)

- Integrada em 2026-11-24: Corporate #1114 (`ac403d58`, merge `229608e4`) e SaaS #489 (`62052be`, merge `52f042b`). CI pós-merge
  verde nas duas `main`.
- Uma implementação concorrente da mesma fatia (Corporate #1115 / SaaS #490) foi encerrada sem merge: publicava a global nova
  `_loadSheetJS`, mudava a assinatura de `_parseSuppliersRows` e antecipava o `tr('signature.name')`. Passava, porém, na
  referência Chromium desta fatia nos 5 idiomas. Duas melhorias dela foram aproveitadas aqui, sem mudar código de produção:
  - **Registro `extracted`** em `app-js-baseline.json` para `_parseSuppliersRows` e `_loadSheetJS`. A guarda passa a barrar a
    redeclaração no `app.js`, a ausência da função no módulo e a carga do módulo depois do `/app.js`. Teste de sabotagem em
    `tests/test_app_js_ubx_boundary.py`, que reprova sem o registro.
  - **Isolamento dinâmico** (`supplier-import-runtime.js`): os dois módulos rodam num contexto em que 17 globais da página
    (`document`, `window`, `self`, `tr`, `trEpi`, `state`, `api`, `fetch`, `XLSX`, `EpiI18n`, storage, estado do app…) lançam
    erro ao serem lidas. Cobre a lacuna da guarda estática: `integrations/` não proíbe `window`, e no harness de caracterização
    `window` é o próprio contexto. Três mutações novas, que antes sobreviviam (atalho e `onload` lendo `window.XLSX`/`globalThis.XLSX`
    e rótulo lido do tradutor global), passam a ser detectadas: 35/35.
    A URL do script esperada no isolamento é lida do carregador em disco (literal em `s.src` ou a constante atribuída a ele),
    sem fixar a origem: a troca do CDN pela cópia vendorizada (SEC-SHEETJS-1) não reabre este teste.
    Com a SEC-SHEETJS-1 (§29) na `main`, o conjunto de mutações soma 41/41.
- Validação do PostgreSQL feita localmente para esta fatia, num cluster efêmero e isolado, com dados sintéticos e schema criado
  por `core.bootstrap.init_db`. `tests_postgres/` deu 703/703 nos dois repositórios. Os 803/807 testes de `tests/` que o CI pula
  por falta de banco foram executados: 759/763 aprovados mais 44/44 de portal docs (com `python-docx`/`xlwt` do CI). O ESLint
  deu 4/4. Os resultados são idênticos aos da `main` anterior, sem nenhuma falha exclusiva da F1.

## 29. SEC-SHEETJS-1: SheetJS oficial na própria origem, com SRI

### 29.1 O que muda

| Antes | Depois |
|---|---|
| `s.src = 'https://cdn.jsdelivr.net/npm/xlsx/dist/xlsx.full.min.js'` (sem versão, sem SRI; 0.18.5 na prática) | `s.src = '/vendor/sheetjs/0.20.3/xlsx.full.min.js'` + `s.integrity = 'sha384-EnyY0/GS…yzdT'` |
| `core/csp.py` libera a URL do jsDelivr em `script-src` | Removida (sem consumidores); o arquivo local é coberto por `'self'` |
| `.js` fora de `/app/` sempre `no-store` | `public, max-age=31536000, immutable` só para `/vendor/<lib>/<X.Y.Z>/<arquivo>` **com resposta 2xx**; erro (ex.: 404 de versão não publicada) sai `no-store` |

- Artefato: SHA-256 `cc015130aa8521e7f088f88898eba949ccdcbfb38df0bd129b44b7273c3a6f41`, SRI
  `sha384-EnyY0/GSHQGSxSgMwaIPzSESbqoOLSexfnSMN2AP+39Ckmn92stwABZynq1JyzdT`, 951.904 bytes — idêntico no CDN oficial, no
  pacote do CDN e na tag `v0.20.3` do git oficial. `.gitattributes`: `static/vendor/**/*.js` e `LICENSE` sem
  normalização de bytes.
- `crossorigin` não se aplica (mesma origem). A assinatura `_loadSheetJS({ win, doc, errorMessage })`, a injeção pelo
  `app.js` e o namespace congelado não mudam; `app.js` e `run-tests.js` não mudam (dígitos F4/F5B iguais).

### 29.2 Provas

- `tests/test_sheetjs_vendor.py`: hashes, tamanho, versão embutida, licença, `PROVENANCE.md`, versão única,
  conteúdo da pasta travado, URL/SRI do carregador = arquivo, CSP sem origem de terceiros para o SheetJS, atributos do git.
- `tests/test_http_cache_policy.py`: `immutable` para a URL versionada; sem versão X.Y.Z, subpasta ou `..` não casa; erro
  sob URL versionada nunca é imutável. `tests/test_sheetjs_vendor.py` confere os cabeçalhos pelo servidor real
  (`app.EpiHandler`): arquivo versionado 200 + `immutable` + bytes verificados; 404 versionado, caminho sem versão,
  travessia, HTML, JS do legado e API sem `immutable`.
- Caracterização (`supplier-import-runtime.js`): a única diferença aceita contra a cópia literal é a declarada
  (URL do CDN → URL local; `integrity` `''` → SRI), com URL e SRI derivadas do próprio arquivo vendorizado e contagem
  exata das trocas. Mutações: 38/38 (7 novas de URL/versão/integridade).
- Chromium (`ubx_supplier_import.py`): sem stub — o arquivo real servido e verificado pela SRI; XLS (BIFF8) e XLSX
  reais em `scripts/browser/fixtures/supplier-import/`. Referência regravada da `main` com os mesmos bytes oficiais na
  URL antiga: idêntica à referência anterior (stub) em todos os passos, exceto a contagem de `<script>` nos 2 passos
  após a recarga de página introduzida antes da falha de carga (ver 29.3). Cenário `sri-negativo`: 1 byte adulterado
  → script não executa, mensagem traduzida de falha, nenhum upload; controle íntegro importa. Contraprova: sem o
  atributo `integrity`, o cenário reprova (o arquivo adulterado executa e importa).
- `security_csp_v1.py`: SheetJS real da própria origem sob a CSP aplicada (versão, URL e `integrity` conferidos);
  bibliotecas externas sob demanda passam de 3 para 2.

### 29.3 Ajustes de harness (sem afrouxar asserções)

- O SheetJS real declara `var XLSX` (não configurável): "descarregar" passou de `delete window.XLSX` para
  `window.XLSX = undefined`.
- No mesmo documento o Chromium reaproveita o script já obtido para outro `<script>` com a mesma URL; o passo de falha
  de carga após troca de idioma agora começa num documento novo, e o cache HTTP do navegador do teste é desligado (CDP),
  igual na gravação e na comparação.
- `tests/test_i18n_backend_errors_coverage.py` (varredura de comparações com texto de erro do backend em
  `static/**/*.js`) pula **só** o artefato `static/vendor/sheetjs/<versão>/xlsx.full.min.js`: o SheetJS minificado
  compara as próprias mensagens internas (`'onstruct'`, `'SYLK bad record ID'`), não texto do backend. Qualquer outro
  `.js` — inclusive em `static/vendor/` — continua varrido, e `tests/test_sheetjs_vendor.py` exige que `static/vendor/`
  contenha só os 3 arquivos do artefato fixado por hash. Contraprova: um `.js` próprio com comparação textual posto em
  `static/vendor/outra-lib/` ou em `static/vendor/sheetjs/0.20.3/` reprova nos dois testes.
- `test_recovery_sem_enumeracao` (medição de tempo, instabilidade já conhecida e sem relação com esta fatia) pode
  oscilar sob `pytest -n 4`; passa isolado.
