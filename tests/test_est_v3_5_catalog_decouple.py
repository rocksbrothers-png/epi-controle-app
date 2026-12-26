"""EST-V3.5 (G02) — conformidade/validade por LOTE físico, não por catálogo.

O recebimento deixa de escrever a validade no catálogo (``epis.epi_validity_date``
vira só default de cadastro). Alertas, painel e relatórios passam a usar a
validade FÍSICA da peça (``epi_stock_items.physical_expiry_date``), com o
catálogo apenas como fallback para peças sem validade própria. Aqui provamos a
fonte por lote nas funções de relatório/painel e no mapa agregado por EPI.
"""

import sqlite3
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest

from core.schema import ensure_stock_lifecycle_model
from modules.stock.service import (
    compute_stock_compliance,
    epi_ids_with_manufacturer_validity,
    epi_physical_validity_map,
    fetch_validity_overview,
)

TODAY = date(2026, 7, 18)
PAST = '2026-01-01'    # vencido relativo a TODAY
FUTURE = '2027-01-01'  # válido
COMPANY_TZ = ZoneInfo('America/Sao_Paulo')  # fuso padrão de validity_policy (empresa sem `timezone`)


def _conn():
    conn = sqlite3.connect(':memory:')
    conn.row_factory = sqlite3.Row
    conn.executescript(
        """
        CREATE TABLE companies (id INTEGER PRIMARY KEY, name TEXT);
        CREATE TABLE epis (id INTEGER PRIMARY KEY, company_id INTEGER DEFAULT 1, unit_id INTEGER,
            name TEXT, ca TEXT DEFAULT '', manufacturer TEXT DEFAULT '', ca_expiry TEXT DEFAULT '',
            epi_validity_date TEXT DEFAULT '', unit_measure TEXT DEFAULT 'un');
        CREATE TABLE units (id INTEGER PRIMARY KEY, name TEXT);
        CREATE TABLE epi_stock_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT, company_id INTEGER, unit_id INTEGER, epi_id INTEGER,
            lot_code TEXT DEFAULT '', manufacture_date TEXT DEFAULT '', status TEXT DEFAULT 'in_stock',
            qr_code_value TEXT DEFAULT ''
        );
        INSERT INTO companies (id, name) VALUES (1, 'Acme');
        INSERT INTO units (id, name) VALUES (2, 'Base');
        -- EPI 7: catálogo EM DIA (FUTURE)
        INSERT INTO epis (id, name, ca_expiry, epi_validity_date) VALUES (7, 'Capacete', '2027-01-01', '2027-01-01');
        -- EPI 8: catálogo VENCIDO (PAST)
        INSERT INTO epis (id, name, ca_expiry, epi_validity_date) VALUES (8, 'Luva', '2027-01-01', '2026-01-01');
        """
    )
    ensure_stock_lifecycle_model(conn)  # adiciona physical_expiry_date etc. (EST-V2)
    conn.commit()
    return conn


def _add(conn, epi_id, physical, status='in_stock', qr=None):
    iid = conn.execute(
        'INSERT INTO epi_stock_items (company_id, unit_id, epi_id, status, qr_code_value, physical_expiry_date) '
        'VALUES (1,2,?,?,?,?)',
        (epi_id, status, qr or f'Q{epi_id}-{physical or "none"}-{status}', physical),
    ).lastrowid
    conn.commit()
    return iid


# ── mapa agregado por EPI (para alertas/dashboard por EPI) ────────────────────

def test_map_returns_min_in_stock_physical_excluding_blocked_and_unknown():
    conn = _conn()
    _add(conn, 7, FUTURE)                               # válido
    _add(conn, 7, PAST)                                 # vencido in_stock → é o MENOR
    _add(conn, 7, '2025-01-01', status='blocked_expired')  # bloqueado → ignorado (mais antigo)
    _add(conn, 7, '')                                   # sem validade física → ignorado
    m = epi_physical_validity_map(conn, 1, 2)
    assert m.get(7) == PAST  # menor entre as peças in_stock COM validade física


def test_map_empty_without_physical_column():
    conn = sqlite3.connect(':memory:')
    conn.row_factory = sqlite3.Row
    conn.execute("CREATE TABLE epi_stock_items (id INTEGER PRIMARY KEY, company_id INTEGER, epi_id INTEGER, status TEXT DEFAULT 'in_stock')")
    conn.execute("INSERT INTO epi_stock_items (id, company_id, epi_id) VALUES (1, 1, 7)")
    conn.commit()
    assert epi_physical_validity_map(conn, 1) == {}


# ── compute_stock_compliance (dashboard + "Validade e Bloqueios") ─────────────

def test_compliance_flags_expired_lot_even_with_catalog_valid():
    """G02: catálogo em dia (EPI 7 = FUTURE), peça física vencida → product_expired."""
    conn = _conn()
    _add(conn, 7, PAST)
    r = compute_stock_compliance(conn, 1, today=TODAY)
    assert r['summary']['product_expired'] == 1
    rec = r['categories']['product_expired'][0]
    assert rec['product_validity'] == PAST       # efetiva (física) usada na classificação
    assert rec['epi_validity_date'] == FUTURE     # catálogo preservado como referência


def test_compliance_valid_lot_under_expired_catalog_not_flagged():
    """Reverso: catálogo vencido (EPI 8 = PAST), peça física válida → NÃO conta."""
    conn = _conn()
    _add(conn, 8, FUTURE)
    r = compute_stock_compliance(conn, 1, today=TODAY)
    assert r['summary']['product_expired'] == 0


def test_compliance_unknown_never_uses_catalog():
    """Peça sem validade física + catálogo vencido (EPI 8) → fallback → product_expired."""
    conn = _conn()
    _add(conn, 8, '')
    r = compute_stock_compliance(conn, 1, today=TODAY)
    assert r['summary']['product_expired'] == 0
    assert r['summary']['product_unknown'] == 1


def test_compliance_blocked_lot_excluded_from_validity():
    conn = _conn()
    _add(conn, 7, PAST, status='blocked_expired')
    r = compute_stock_compliance(conn, 1, today=TODAY)
    assert r['summary']['product_expired'] == 1
    assert r['summary']['admin_blocked'] == 1


# ── fetch_validity_overview (painel Gestão de Validade) ───────────────────────

def test_overview_counts_expired_lot_with_catalog_valid():
    conn = _conn()
    _add(conn, 7, PAST)     # catálogo FUTURE, lote vencido
    _add(conn, 7, FUTURE)   # lote válido
    ov = fetch_validity_overview(conn, 1, today=TODAY)
    assert ov['summary']['product_expired'] == 1   # só a peça física vencida


def test_overview_valid_lot_under_expired_catalog_not_at_risk():
    conn = _conn()
    _add(conn, 8, FUTURE)   # catálogo PAST, lote válido
    ov = fetch_validity_overview(conn, 1, today=TODAY)
    assert ov['summary']['product_expired'] == 0


# ── alertas (compute_alerts) por lote físico ──────────────────────────────────
#
# QA-DATE-DETERMINISM-1: compute_alerts não recebe "hoje"; ele vem de dois relógios reais —
# validity_policy (modules/stock/eligibility.py, `datetime.now(timezone.utc)` no fuso da empresa:
# rege a validade física do alerta de fabricante) e `date.today()` (modules/alerts/service.py: CA e
# fallback). Sem controlar os dois, PAST/FUTURE eram relativos ao dia em que a suíte roda, e o lote
# FUTURE (2027-01-01) entrou na janela de 30 dias em dezembro de 2026. O relógio controlado abaixo
# segue o padrão já usado em tests/test_portal_docs_postgres.py (troca o `datetime` do módulo via
# monkeypatch, restaurado ao fim de cada teste); nenhuma regra de negócio muda.

def _local_instant(day, hour=12, minute=0):
    """Instante do relógio de parede do fuso da empresa, como datetime com fuso."""
    return datetime(day.year, day.month, day.day, hour, minute, tzinfo=COMPANY_TZ)


@pytest.fixture
def frozen_clock(monkeypatch):
    """Congela os dois relógios lidos por compute_alerts num instante escolhido pelo teste."""
    from modules.alerts import service as alerts_service
    from modules.stock import eligibility

    def freeze(instant):
        assert instant.tzinfo is not None, 'instante precisa de fuso'
        utc = instant.astimezone(timezone.utc)

        class _Clock(datetime):
            @classmethod
            def now(cls, tz=None):
                return utc.astimezone(tz) if tz is not None else utc.replace(tzinfo=None)

        class _Today(date):
            @classmethod
            def today(cls):
                return instant.date()

        monkeypatch.setattr(eligibility, 'datetime', _Clock)
        monkeypatch.setattr(alerts_service, 'date', _Today)
        return instant

    return freeze


def _alerts(conn, epi_row):
    from modules.alerts.service import compute_alerts
    return compute_alerts(
        conn, {'role': 'general_admin', 'company_id': 1},
        fetch_low_stock_items=lambda c, a: [],
        actor_operational_unit_id=lambda c, a: None,
        fetch_epis=lambda c, a, u: [epi_row],
    )


def test_alert_manufacturer_fires_on_expired_lot_with_catalog_valid(frozen_clock):
    # PAST/FUTURE são relativos a TODAY, o "hoje" congelado do alerta (fuso da empresa).
    frozen_clock(_local_instant(TODAY))
    conn = _conn()
    _add(conn, 7, PAST)  # EPI 7: catálogo FUTURE, lote físico vencido
    manu = [a for a in _alerts(conn, {
        'id': 7, 'company_id': 1, 'unit_id': 2, 'active': 1, 'name': 'Capacete',
        'company_name': 'Acme', 'stock': 5, 'unit_measure': 'un',
        'ca_expiry': FUTURE, 'epi_validity_date': FUTURE,
    }) if a.get('category') == 'manufacturer']
    assert len(manu) == 1 and manu[0]['type'] == 'danger'
    assert PAST in manu[0]['description']  # mostra a validade do LOTE, não do catálogo


def test_alert_manufacturer_silent_for_valid_lot_under_expired_catalog(frozen_clock):
    frozen_clock(_local_instant(TODAY))
    conn = _conn()
    _add(conn, 8, FUTURE)  # EPI 8: catálogo PAST, lote físico válido
    manu = [a for a in _alerts(conn, {
        'id': 8, 'company_id': 1, 'unit_id': 2, 'active': 1, 'name': 'Luva',
        'company_name': 'Acme', 'stock': 5, 'unit_measure': 'un',
        'ca_expiry': FUTURE, 'epi_validity_date': PAST,
    }) if a.get('category') == 'manufacturer']
    assert manu == []  # lote físico válido → sem falso alerta de validade vencida


def test_frozen_clock_controls_both_clocks_read_by_alerts(frozen_clock):
    # Prova de que o teste não depende do dia real: o "hoje" da política de validade e o do
    # módulo de alertas são exatamente o instante congelado, no fuso da empresa.
    from modules.alerts import service as alerts_service
    from modules.stock.eligibility import validity_policy
    frozen_clock(_local_instant(TODAY, 23, 59))
    assert validity_policy(_conn(), 1)['as_of_date'] == TODAY.isoformat()
    assert alerts_service.date.today() == TODAY
    assert alerts_service.date.fromisoformat('2026-07-18') == TODAY  # o resto de `date` continua real


# Fronteiras da janela de validade do fabricante (30 dias, vencimento vale até o dia, fuso da
# empresa), verificadas pelo caminho real de compute_alerts. Cada caso: dia local "hoje", hora local,
# validade física do lote e o alerta esperado — None, ou (tipo, chave do título, dias).
EXPIRING = 'operationalAlerts.manufacturer.expiringTitle'
EXPIRED = 'operationalAlerts.manufacturer.expiredTitle'


@pytest.mark.parametrize('today, hour, lot, expected', [
    # janela comum
    (date(2026, 7, 18), 12, date(2026, 8, 18), None),                       # 31 dias: fora da janela
    (date(2026, 7, 18), 12, date(2026, 8, 17), ('warning', EXPIRING, 30)),  # início da janela
    (date(2026, 7, 18), 12, date(2026, 7, 26), ('warning', EXPIRING, 8)),
    (date(2026, 7, 18), 12, date(2026, 7, 25), ('danger', EXPIRING, 7)),    # passa a crítico
    (date(2026, 7, 18), 12, date(2026, 7, 18), ('danger', EXPIRING, 0)),    # vence hoje: ainda não vencido
    (date(2026, 7, 18), 12, date(2026, 7, 17), ('danger', EXPIRED, -1)),    # vencido ontem
    # virada de mês (fevereiro não bissexto)
    (date(2026, 1, 31), 12, date(2026, 3, 2), ('warning', EXPIRING, 30)),
    (date(2026, 1, 31), 12, date(2026, 3, 3), None),
    # virada de ano
    (date(2026, 12, 31), 12, date(2027, 1, 30), ('warning', EXPIRING, 30)),
    (date(2026, 12, 31), 12, date(2027, 1, 31), None),
    (date(2027, 1, 1), 12, date(2026, 12, 31), ('danger', EXPIRED, -1)),
    # ano bissexto
    (date(2028, 2, 28), 12, date(2028, 2, 29), ('danger', EXPIRING, 1)),
    (date(2028, 2, 29), 12, date(2028, 3, 30), ('warning', EXPIRING, 30)),
    (date(2028, 2, 29), 12, date(2028, 3, 31), None),
    # fuso: 23h59 em São Paulo já é o dia seguinte em UTC — vale o dia da empresa
    (date(2026, 12, 31), 23, date(2026, 12, 31), ('danger', EXPIRING, 0)),
    (date(2026, 7, 17), 23, date(2026, 7, 17), ('danger', EXPIRING, 0)),
    # 00h01 local: o dia novo começou para a empresa
    (date(2027, 1, 1), 0, date(2026, 12, 31), ('danger', EXPIRED, -1)),
])
def test_alert_manufacturer_window_boundaries(frozen_clock, today, hour, lot, expected):
    instant = frozen_clock(_local_instant(today, hour, 59 if hour == 23 else 1 if hour == 0 else 0))
    if hour == 23:  # o caso só prova algo se o dia UTC já virou
        assert instant.astimezone(timezone.utc).date() == today + timedelta(days=1)
    conn = _conn()
    _add(conn, 7, lot.isoformat())
    manu = [a for a in _alerts(conn, {
        'id': 7, 'company_id': 1, 'unit_id': 2, 'active': 1, 'name': 'Capacete',
        'company_name': 'Acme', 'stock': 5, 'unit_measure': 'un',
        'ca_expiry': (today + timedelta(days=365)).isoformat(), 'epi_validity_date': '',
    }) if a.get('category') == 'manufacturer']
    if expected is None:
        assert manu == []
    else:
        kind, title_key, days = expected
        assert len(manu) == 1
        assert (manu[0]['type'], manu[0]['presentation']['title_key'], manu[0]['presentation']['params']['days']) == (kind, title_key, days)
        assert manu[0]['presentation']['params']['date'] == lot.isoformat()


# ── dashboard (_epis_a_vencer) por lote físico ────────────────────────────────

SOON = '2026-08-01'  # 14 dias após TODAY (2026-07-18), dentro da janela de atenção


def test_dashboard_expiring_uses_physical_lot():
    from modules.dashboard.service import _epis_a_vencer
    # EPI nível empresa (unit_id None) conta em qualquer recorte
    epi_ok = {'id': 7, 'unit_id': None, 'ca_expiry': FUTURE, 'epi_validity_date': FUTURE}
    assert _epis_a_vencer([epi_ok], None, TODAY) == 0               # catálogo em dia, sem mapa
    assert _epis_a_vencer([epi_ok], None, TODAY, {7: SOON}) == 1    # lote a vencer → conta
    # reverso: catálogo a vencer, lote físico em dia → não conta
    epi_cat = {'id': 8, 'unit_id': None, 'ca_expiry': FUTURE, 'epi_validity_date': SOON}
    assert _epis_a_vencer([epi_cat], None, TODAY) == 0             # sem mapa: catálogo a vencer
    assert _epis_a_vencer([epi_cat], None, TODAY, {8: FUTURE}) == 0  # lote em dia → não conta


# ── filtro do relatório de movimentações (epi_ids_with_manufacturer_validity) ──

def test_validity_filter_ids_prefer_physical_lot():
    conn = _conn()
    _add(conn, 7, PAST)    # EPI 7: catálogo FUTURE, lote físico vencido → entra em 'expired'
    _add(conn, 8, FUTURE)  # EPI 8: catálogo PAST, lote físico válido → NÃO entra
    expired = epi_ids_with_manufacturer_validity(conn, 'expired', company_id=1, today=TODAY)
    assert 7 in expired and 8 not in expired


def test_validity_filter_ids_exclude_unknown_catalog():
    conn = _conn()
    _add(conn, 8, '')  # EPI 8: catálogo PAST, sem validade física → fallback → 'expired'
    expired = epi_ids_with_manufacturer_validity(conn, 'expired', company_id=1, today=TODAY)
    assert 8 not in expired


def test_validity_filter_ids_empty_for_unknown_status():
    conn = _conn()
    _add(conn, 7, PAST)
    assert epi_ids_with_manufacturer_validity(conn, '', company_id=1, today=TODAY) == set()
