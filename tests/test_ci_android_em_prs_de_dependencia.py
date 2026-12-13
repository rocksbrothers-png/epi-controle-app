"""APK e integração Android rodam também nos PRs de dependência Flutter.

Uma atualização de pacote Flutter (Dependabot `dependabot/pub/*`) pode quebrar
o build Android ou o app no emulador sem tocar em nenhum arquivo Dart. Antes,
esses jobs só rodavam em `main` e `claude/**`, e o PR do Dependabot mostrava
`skipped`. O AAB de release continua restrito à `main`: ele exige os secrets
de assinatura, que um PR do Dependabot não recebe.

Lê o texto do workflow com a biblioteca padrão (sem PyYAML).
"""
from pathlib import Path

FLUTTER_YML = Path(__file__).resolve().parents[1] / '.github' / 'workflows' / 'flutter.yml'
CLAUSULA_DEPENDABOT = "(github.event_name == 'pull_request' && startsWith(github.head_ref, 'dependabot/pub/'))"


def _bloco_do_job(texto, job):
    inicio = texto.index(f'\n  {job}:\n')
    resto = texto[inicio + 1:]
    fim = next((i for i, linha in enumerate(resto.splitlines(keepends=True)[1:], 1)
                if linha.startswith('  ') and not linha.startswith('   ') and linha.rstrip().endswith(':')
                and not linha.lstrip().startswith('#')), None)
    linhas = resto.splitlines(keepends=True)
    return ''.join(linhas[:fim]) if fim else resto


def test_apk_e_integracao_rodam_em_prs_de_dependencia_flutter():
    texto = FLUTTER_YML.read_text(encoding='utf-8')
    for job in ('build-apk-debug', 'integration-android'):
        bloco = _bloco_do_job(texto, job)
        assert CLAUSULA_DEPENDABOT in bloco, f'{job} não roda em PRs dependabot/pub/'
        assert "github.ref == 'refs/heads/main'" in bloco, f'{job} deixou de rodar na main'


def test_aab_de_release_continua_so_na_main():
    bloco = _bloco_do_job(FLUTTER_YML.read_text(encoding='utf-8'), 'build-android')
    assert 'dependabot' not in bloco and 'pull_request' not in bloco
    assert "github.ref == 'refs/heads/main'" in bloco


def test_gatilho_de_pr_cobre_o_pubspec():
    texto = FLUTTER_YML.read_text(encoding='utf-8')
    pr = texto[texto.index('  pull_request:'):texto.index('  workflow_dispatch:')]
    assert "'flutter/**'" in pr, 'PR que só altera flutter/**/pubspec.yaml não dispararia o Flutter CI'
