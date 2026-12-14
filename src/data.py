"""Acquisition traçable et construction temporelle, sans résultat synthétique."""
from pathlib import Path
import hashlib
import io
import json
import urllib.request
import zipfile
from datetime import datetime, timezone
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
URL = 'https://archive.ics.uci.edu/static/public/374/appliances+energy+prediction.zip'
SOURCE = 'https://archive.ics.uci.edu/dataset/374/appliances-energy-prediction'
LOCAL = ['Appliances', 'lights'] + [v for i in range(1, 10) for v in (f'T{i}', f'RH_{i}')]
WEATHER = ['T_out', 'Press_mm_hg', 'RH_out', 'Windspeed', 'Visibility', 'Tdewpoint']


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def download():
    folder = ROOT / 'data/raw'
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / 'energydata_complete.csv'
    provenance = folder / 'provenance.json'
    if path.exists() and provenance.exists():
        if sha256(path) != json.loads(provenance.read_text())['csv_sha256']:
            raise ValueError('CSV modifié : empreinte différente de la provenance.')
        return path
    try:
        request = urllib.request.Request(URL, headers={'User-Agent': 'SMART-ENERGY-AI academic project'})
        with urllib.request.urlopen(request, timeout=120) as response:
            raw = response.read()
    except Exception as exc:
        raise RuntimeError(f'Téléchargement impossible ({exc}). Voir data/README.md. Aucun résultat créé.') from exc
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        name = next(n for n in archive.namelist() if n.endswith('energydata_complete.csv'))
        csv = archive.read(name)
    if path.exists() and path.read_bytes() != csv:
        raise ValueError('CSV local différent du téléchargement officiel ; ne pas écraser sans examiner.')
    path.write_bytes(csv)
    provenance.write_text(json.dumps({
        'source': SOURCE, 'download_url': URL, 'doi': '10.24432/C5VC8G',
        'citation': 'Candanedo, L. (2017). Appliances Energy Prediction. UCI Machine Learning Repository.',
        'license': 'CC BY 4.0', 'retrieved_utc': datetime.now(timezone.utc).isoformat(),
        'archive_sha256': hashlib.sha256(raw).hexdigest(), 'csv_sha256': sha256(path)
    }, indent=2), encoding='utf-8')
    return path


def load_data(path):
    df = pd.read_csv(path, parse_dates=['date']).sort_values('date').reset_index(drop=True)
    expected = set(['date'] + LOCAL + WEATHER + ['rv1', 'rv2'])
    if set(df.columns) != expected:
        raise ValueError('Schéma UCI inattendu.')
    if df.isna().any().any() or not np.isfinite(df.drop(columns='date').to_numpy()).all():
        raise ValueError('Valeurs manquantes/non finies : examiner avant entraînement.')
    if df.date.duplicated().any():
        raise ValueError('Dates dupliquées : résolution explicite nécessaire.')
    if not df.date.diff().iloc[1:].eq(pd.Timedelta(minutes=10)).all():
        raise ValueError('Pas temporel irrégulier : ne pas décaler la cible silencieusement.')
    if (df[['Appliances', 'lights']] < 0).any().any():
        raise ValueError('Énergie négative.')
    return df


def features(df):
    x = df[LOCAL].copy()
    hour = df.date.dt.hour + df.date.dt.minute / 60
    weekday = df.date.dt.dayofweek
    for name, value, period in [('hour', hour, 24), ('weekday', weekday, 7)]:
        x[name + '_sin'] = np.sin(2 * np.pi * value / period)
        x[name + '_cos'] = np.cos(2 * np.pi * value / period)
    return x


def supervised(df):
    # La dernière ligne n'a pas de cible future observable.
    x = features(df).iloc[:-1].reset_index(drop=True)
    y = df.Appliances.shift(-1).iloc[:-1].to_numpy(float)
    times = pd.DataFrame({'origin': df.date.iloc[:-1].to_numpy(),
                          'target': df.date.iloc[1:].to_numpy()})
    return x, y, times


def chronological_split(n, train_fraction=0.6, calibration_fraction=0.2):
    # Une paire à chaque frontière est exclue : cible passée < origine suivante.
    first = int(n * train_fraction)
    second = int(n * (train_fraction + calibration_fraction))
    return {'train': np.arange(first - 1), 'calibration': np.arange(first, second - 1),
            'test': np.arange(second, n)}


def daily_profiles(df):
    indexed = df.set_index('date')
    counts = indexed.Appliances.resample('D').count()
    complete = counts[counts == 144].index
    hourly = indexed.Appliances.resample('h').sum(min_count=6)
    rows = [hourly.loc[day:day + pd.Timedelta(hours=23)].to_numpy() for day in complete]
    profiles = pd.DataFrame(rows, index=complete, columns=[f'h{h:02d}' for h in range(24)])
    profiles.index.name = 'date'
    return profiles, counts[counts != 144].rename('observations')


def dictionary():
    rooms = ['cuisine', 'séjour', 'buanderie', 'bureau', 'salle de bains',
             'extérieur nord (capteur local)', 'pièce de repassage', 'chambre adolescent', 'chambre parents']
    rows = [('date', 'Horodatage sans fuseau documenté', 'date', 'calendrier'),
            ('Appliances', 'Énergie des appareils par intervalle de 10 minutes', 'Wh', 'entrée à t ; cible à t+10 min'),
            ('lights', 'Énergie des luminaires par intervalle de 10 minutes', 'Wh', 'entrée à t')]
    for i, room in enumerate(rooms, 1):
        rows.extend([(f'T{i}', 'Température : ' + room, '°C', 'entrée à t'),
                     (f'RH_{i}', 'Humidité relative : ' + room, '%', 'entrée à t')])
    for name, label, unit in zip(WEATHER, ['Température aéroport', 'Pression aéroport', 'Humidité aéroport',
                                        'Vent aéroport', 'Visibilité aéroport', 'Point de rosée aéroport'],
                                ['°C', 'mm Hg', '%', 'm/s', 'km', '°C']):
        rows.append((name, label, unit, 'exclue : interpolation météo'))
    rows.extend([(name, 'Variable aléatoire de contrôle', 'sans unité', 'exclue') for name in ['rv1', 'rv2']])
    rows.extend([(name, 'Encodage cyclique du calendrier à t', 'sans unité', 'entrée dérivée')
                 for name in ['hour_sin', 'hour_cos', 'weekday_sin', 'weekday_cos']])
    return pd.DataFrame(rows, columns=['variable', 'description', 'unite', 'usage'])
