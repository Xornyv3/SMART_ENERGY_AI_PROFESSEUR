"""Construit le ZIP de remise de la version horaire, sans PDF ni PowerPoint."""
from pathlib import Path
import os
import zipfile

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / 'SMART_ENERGY_AI_PROFESSEUR.zip'
FILES = ('README.md', 'MASTER_SPEC.md', 'config.json', 'forecast_policy.json', 'pytest.ini',
         'requirements.txt', 'requirements-lock.txt', 'src/__init__.py', 'src/data.py', 'src/algorithms.py',
         'frontend/package.json', 'frontend/package-lock.json', 'frontend/index.html',
         'frontend/tsconfig.json', 'frontend/vite.config.ts', 'frontend/vitest.config.ts',
         'data/raw/energydata_complete.csv', 'data/raw/provenance.json', 'reports/rapport_horaire.md')
DIRECTORIES = ('backend', 'frontend/src', 'frontend/public', 'data/examples/reels',
               'data/examples/simulations', 'data/examples/horaires', 'outputs/horaire')


def main():
    required = ('README.md', 'backend/main.py', 'backend/prepare_hourly_examples.py',
                'backend/run_hourly_study.py', 'data/examples/horaires/reels/manifest.json',
                'outputs/horaire/resultats.json', 'reports/rapport_horaire.md')
    for name in required:
        if not (ROOT / name).is_file():
            raise FileNotFoundError(f'Fichier requis absent : {name}')
    with zipfile.ZipFile(OUTPUT, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        for name in FILES:
            path = ROOT / name
            if path.is_file():
                archive.write(path, name)
        for directory in DIRECTORIES:
            folder = ROOT / directory
            if not folder.is_dir():
                continue
            for current, folders, files in os.walk(folder):
                folders[:] = [n for n in folders if n not in {'__pycache__', 'node_modules', 'dist', '.pytest_cache'}]
                for name in files:
                    path = Path(current) / name
                    relative = path.relative_to(ROOT).as_posix()
                    if name.endswith(('.pyc', '.log', '.part', '.pdf', '.ppt', '.pptx', '.tsbuildinfo')) or name.startswith('.env'):
                        continue
                    # Les archives dix minutes sont redondantes : les CSV sources sont inclus.
                    if directory in ('data/examples/reels', 'data/examples/simulations') and name.endswith('.zip'):
                        continue
                    archive.write(path, relative)
    with zipfile.ZipFile(OUTPUT) as archive:
        if archive.testzip():
            raise ValueError('Archive endommagée.')
        names = archive.namelist()
        if len(names) != len(set(names)) or any(n.lower().endswith(('.pdf', '.ppt', '.pptx')) for n in names):
            raise ValueError('Doublon, PDF ou PowerPoint dans l’archive.')
        for name in required:
            if name not in names:
                raise ValueError(f'Fichier manquant dans la remise : {name}')
    print(f'{OUTPUT.name} : {OUTPUT.stat().st_size / 1024**2:.1f} Mo, archive vérifiée, sans PDF.')


if __name__ == '__main__':
    main()
