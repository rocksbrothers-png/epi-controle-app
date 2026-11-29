"""Regras de CI que evitam a regressão das falhas Android de 19/11 e 23/11/2026.

1. Só a `main` grava o cache do Gradle. Quando branches também gravavam, a cota
   de cache do repositório era consumida por elas, a `main` perdia o próprio
   cache ("Gradle User Home cache not found") e passava a baixar todas as
   dependências do Maven Central a cada execução, que respondeu HTTP 429
   (Too Many Requests) e reprovou APK e integração Android.
2. Os workflows de build do app usam o GITHUB_TOKEN só para leitura.
"""
from pathlib import Path

import yaml

WORKFLOWS = Path(__file__).resolve().parents[1] / '.github' / 'workflows'
MAIN_ONLY = "${{ github.ref != 'refs/heads/main' }}"


def _load(name):
    return yaml.safe_load((WORKFLOWS / name).read_text(encoding='utf-8'))


def _setup_gradle_steps(workflow):
    for job_name, job in workflow['jobs'].items():
        for step in job.get('steps', []):
            if str(step.get('uses', '')).startswith('gradle/actions/setup-gradle'):
                yield job_name, step


def test_somente_a_main_grava_o_cache_do_gradle():
    steps = list(_setup_gradle_steps(_load('flutter.yml')))
    assert len(steps) >= 3, 'os jobs Android do flutter.yml deixaram de usar setup-gradle'
    for job_name, step in steps:
        valor = str(step.get('with', {}).get('cache-read-only'))
        assert valor == MAIN_ONLY, (
            f'{job_name}: cache-read-only={valor!r}; branches não podem gravar o cache '
            'do Gradle (ver docstring deste teste)'
        )


def test_token_somente_leitura_nos_workflows_de_build_do_app():
    for name in ('flutter.yml', 'ios_ci.yml'):
        assert _load(name).get('permissions') == {'contents': 'read'}, name


def test_detector_nao_e_vacuo():
    falso = {'jobs': {'x': {'steps': [{'uses': 'gradle/actions/setup-gradle@v6',
                                       'with': {'cache-read-only': False}}]}}}
    (_, step), = _setup_gradle_steps(falso)
    assert str(step['with']['cache-read-only']) != MAIN_ONLY
