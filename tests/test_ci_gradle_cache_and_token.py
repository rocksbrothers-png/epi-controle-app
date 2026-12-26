"""Regras de CI que evitam a regressão das falhas Android de 19/11 e 23/11/2026.

1. Só a `main` grava o cache do Gradle. Quando branches também gravavam, a cota
   de cache do repositório era consumida por elas, a `main` perdia o próprio
   cache ("Gradle User Home cache not found") e passava a baixar todas as
   dependências do Maven Central a cada execução, que respondeu HTTP 429
   (Too Many Requests) e reprovou APK e integração Android.
2. Os workflows de build do app usam o GITHUB_TOKEN só para leitura.

Lê o texto dos workflows com a biblioteca padrão: este arquivo é coletado por
jobs (ex.: API Contract) que não instalam PyYAML.
"""
import re
from pathlib import Path

WORKFLOWS = Path(__file__).resolve().parents[1] / '.github' / 'workflows'
MAIN_ONLY = "${{ github.ref != 'refs/heads/main' }}"
_SETUP_GRADLE = re.compile(r'^\s*-?\s*uses:\s*gradle/actions/setup-gradle@', re.M)
_CACHE_RO = re.compile(r'^\s*cache-read-only:\s*(.+?)\s*$', re.M)
_PERMS_READ = re.compile(r'^permissions:\n  contents: read\n(?!  )', re.M)


def _texto(name):
    return (WORKFLOWS / name).read_text(encoding='utf-8')


def _valores_cache_read_only(texto):
    return [m.group(1) for m in _CACHE_RO.finditer(texto)]


def test_somente_a_main_grava_o_cache_do_gradle():
    texto = _texto('flutter.yml')
    passos = len(_SETUP_GRADLE.findall(texto))
    valores = _valores_cache_read_only(texto)
    assert passos >= 3, 'os jobs Android do flutter.yml deixaram de usar setup-gradle'
    assert len(valores) == passos, f'{passos} setup-gradle, {len(valores)} cache-read-only'
    assert all(v == MAIN_ONLY for v in valores), (
        f'cache-read-only={valores}; branches não podem gravar o cache do Gradle '
        '(ver docstring deste teste)')


def test_token_somente_leitura_nos_workflows_de_build_do_app():
    for name in ('flutter.yml', 'ios_ci.yml'):
        assert _PERMS_READ.search(_texto(name)), f'{name}: falta "permissions: contents: read"'


def test_detector_nao_e_vacuo():
    falso = ('    steps:\n      - uses: gradle/actions/setup-gradle@v6\n'
             '        with:\n          cache-read-only: false\n')
    assert len(_SETUP_GRADLE.findall(falso)) == 1
    assert _valores_cache_read_only(falso) == ['false']
    assert not _PERMS_READ.search('permissions:\n  contents: write\n')
    assert not _PERMS_READ.search('permissions:\n  contents: read\n  actions: write\n')
