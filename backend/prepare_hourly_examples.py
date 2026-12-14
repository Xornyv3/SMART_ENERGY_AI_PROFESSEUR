"""Prépare les CSV horaires à partir des exemples tracés à dix minutes."""
import hashlib
import json
from pathlib import Path
import zipfile

import numpy as np
import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
ORIGINALS = ROOT / 'data/examples'
DESTINATION = ORIGINALS / 'horaires'
ENERGY_COLUMNS = ('energie_consommee_wh', 'consommation_appareils_wh', 'eclairage_wh')


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def hourly(frame):
    """Somme six mesures dont l'horodatage est la fin de l'intervalle.

    L'heure H contient les créneaux H−50 min, …, H. Les capteurs sont lus à H.
    Les heures incomplètes au début ou à la fin ne sont pas exportées.
    """
    frame = frame.copy()
    frame['date_heure'] = pd.to_datetime(frame['date_heure'], errors='coerce')
    if frame.empty or frame.date_heure.isna().any():
        raise ValueError('Dates absentes ou invalides dans le fichier source.')
    if frame.date_heure.duplicated().any() or not frame.date_heure.diff().iloc[1:].eq(pd.Timedelta(minutes=10)).all():
        raise ValueError('La source doit être ordonnée et régulière au pas de dix minutes.')
    if not frame.date_heure.dt.minute.mod(10).eq(0).all() or not frame.date_heure.dt.second.eq(0).all():
        raise ValueError('Les dates source doivent être alignées sur dix minutes.')
    energy_cols = [name for name in ENERGY_COLUMNS if name in frame]
    if not any(name in energy_cols for name in ENERGY_COLUMNS[:2]):
        raise ValueError('La consommation source est absente.')
    for name in energy_cols:
        frame[name] = pd.to_numeric(frame[name], errors='raise')
        if frame[name].isna().any() or not np.isfinite(frame[name]).all() or (frame[name] < 0).any():
            raise ValueError(f'Énergie invalide dans la colonne {name}.')
    source = frame.set_index('date_heure')
    grouped = source.resample('h', closed='right', label='right')
    complete = grouped[energy_cols[0]].count().eq(6)
    energies = grouped[energy_cols].sum(min_count=6).loc[complete]
    if energies.empty:
        raise ValueError('Aucune heure complète dans le fichier source.')
    # Ne pas laisser resample.last remplacer un capteur manquant par une valeur antérieure.
    other_columns = [name for name in source.columns if name not in energy_cols]
    observations = source.reindex(energies.index)[other_columns]
    result = pd.concat([energies, observations], axis=1)[frame.columns.drop('date_heure')]
    result = result.reset_index()
    if not result.date_heure.diff().iloc[1:].eq(pd.Timedelta(hours=1)).all():
        raise ValueError('La conversion laisserait des heures manquantes.')
    return result


def record(item, source_path, output_path, source, converted):
    energy_name = next(name for name in ENERGY_COLUMNS[:2] if name in converted)
    energy = converted[energy_name]
    hourly_dates = converted.date_heure
    included_start = hourly_dates.iloc[0] - pd.Timedelta(minutes=50)
    included_end = hourly_dates.iloc[-1]
    retained = source.loc[source.date_heure.between(included_start, included_end), energy_name]
    conservation_error = abs(float(retained.sum()) - float(energy.sum()))
    if conservation_error > max(1e-7, abs(float(retained.sum())) * 1e-12):
        raise ValueError(f'La somme horaire ne correspond pas à la source : {source_path.name}.')
    daily_dates = (hourly_dates - pd.Timedelta(microseconds=1)).dt.floor('D')
    complete_days = int(daily_dates.value_counts().eq(24).sum())
    provenance = {key: item[key] for key in ('source', 'building', 'provider', 'source_url', 'license',
                                              'measurement_scope', 'time_basis', 'source_meter', 'seed') if key in item}
    provenance.update({
        'filename': output_path.name,
        'duration': f'{len(converted) / 24:.1f} jours',
        'rows': len(converted), 'start': str(hourly_dates.iloc[0]), 'end': str(hourly_dates.iloc[-1]),
        'bytes': output_path.stat().st_size, 'sha256': digest(output_path), 'columns': list(converted.columns),
        'unit': 'Wh / heure', 'frequency_minutes': 60,
        'source_csv': source_path.relative_to(ROOT).as_posix(), 'source_csv_sha256': digest(source_path),
        'source_processing': item.get('processing', 'Simulation reproductible ; voir le manifeste source.'),
        'processing': ('Heure H = six énergies des intervalles se terminant de H−50 min à H. '
                       'Éclairage sommé ; températures et humidités relevées à H. '
                       'Les heures incomplètes aux bornes sont exclues, sans imputation.'),
        'quality': {
            'missing_energy': int(energy.isna().sum()), 'negative_energy': int(energy.lt(0).sum()),
            'duplicate_dates': int(hourly_dates.duplicated().sum()),
            'regular_hourly': bool(hourly_dates.diff().iloc[1:].eq(pd.Timedelta(hours=1)).all()),
            'min_wh': float(energy.min()), 'median_wh': float(energy.median()),
            'p99_wh': float(energy.quantile(.99)), 'max_wh': float(energy.max()),
            'max_average_kw': float(energy.max() / 1000), 'total_kwh': float(energy.sum() / 1000),
            'complete_days': complete_days, 'source_rows': len(source),
            'source_rows_retained': len(retained), 'source_rows_discarded': len(source) - len(retained),
            'discarded_source_energy_wh': float(source[energy_name].sum() - retained.sum()),
            'conservation_error_wh': conservation_error,
        },
    })
    return provenance


def make_category(category, archive_name):
    source_folder = ORIGINALS / category
    folder = DESTINATION / category
    folder.mkdir(parents=True, exist_ok=True)
    original = json.loads((source_folder / 'manifest.json').read_text(encoding='utf-8'))
    converted_items = []
    for item in original['files']:
        source_path = source_folder / item['filename']
        if digest(source_path) != item['sha256']:
            raise ValueError(f'Empreinte source incorrecte : {source_path}.')
        data = pd.read_csv(source_path, parse_dates=['date_heure'])
        converted = hourly(data)
        filename = source_path.stem + '_horaire.csv'
        target = folder / filename
        converted.to_csv(target, index=False, date_format='%Y-%m-%d %H:%M:%S', encoding='utf-8')
        info = record(item, source_path, target, data, converted)
        converted_items.append(info)
        print(f"{filename}: {len(converted)} heures, {info['quality']['source_rows_discarded']} mesures de 10 min aux bornes exclues", flush=True)
    manifest = {
        'source': original['source'], 'scientific_results': category != 'simulations',
        'frequency_minutes': 60, 'energy_unit': 'Wh par intervalle horaire',
        'timestamp_convention': "Fin de l'intervalle horaire ; sous l'hypothèse que les dates source indiquent la fin des intervalles de 10 minutes.",
        'files': converted_items,
    }
    (folder / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
    guide = f'''# Exemples horaires {'réels' if category == 'reels' else 'simulés'}

Chaque ligne décrit l'énergie consommée en Wh pendant une heure. La date H indique la fin de l'heure, avec l'hypothèse que les dates à dix minutes indiquent elles-mêmes des fins d'intervalle.

La consommation et l'éclairage sont les sommes des six intervalles se terminant de H−50 minutes à H. Les températures et humidités, si présentes, sont celles disponibles à H. Les heures incomplètes au début et à la fin du fichier ne sont pas conservées : leur nombre et leur énergie sont indiqués dans le manifeste.

Les fichiers d'origine et leurs empreintes SHA-256 sont indiqués pour chaque exemple dans manifest.json. Aucune valeur n'est interpolée. Les relevés UCI et OPSD sont historiques ; les estimations commencent après la dernière date fournie. Les simulations restent identifiées et ne sont pas des observations réelles.

Reproduction depuis la racine : `.venv\\Scripts\\python.exe backend/prepare_hourly_examples.py`.
'''
    (folder / 'LIRE_AVANT_UTILISATION.md').write_text(guide, encoding='utf-8')
    with zipfile.ZipFile(folder / archive_name, 'w', compression=zipfile.ZIP_DEFLATED) as zipped:
        for name in [entry['filename'] for entry in converted_items] + ['manifest.json', 'LIRE_AVANT_UTILISATION.md']:
            zipped.write(folder / name, arcname=name)
    return converted_items


def main():
    real = make_category('reels', 'batiments_reels_horaires.zip')
    simulated = make_category('simulations', 'batiments_simules_horaires.zip')
    print(f'{len(real)} fichiers réels et {len(simulated)} fichiers simulés préparés au pas horaire.')


if __name__ == '__main__':
    main()
