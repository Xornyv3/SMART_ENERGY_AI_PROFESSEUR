"""Analyse isolée par jeu de données, utilisant les algorithmes du projet."""
import io
import hashlib
import numpy as np
import pandas as pd
from scipy.cluster.hierarchy import linkage, cophenet, cut_tree
from scipy.spatial.distance import pdist, squareform
from sklearn.metrics import silhouette_score, adjusted_rand_score
from sklearn.preprocessing import StandardScaler
from src.algorithms import kmeans
from src.data import LOCAL
from backend.hourly_profiles import daily_profiles
from backend.regression import historical_regression
from backend.columns import automatic_mapping, rename_sensors, column_labels
from backend.examples import identify

MAX_BYTES = 20 * 1024 * 1024
MAX_ROWS = 1_000_000


def parse(raw):
    if not raw or len(raw) > MAX_BYTES:
        raise ValueError('Fichier vide ou trop volumineux (20 Mo maximum).')
    if b'\x00' in raw:
        raise ValueError('Le fichier doit être un CSV texte UTF-8.')
    try:
        text = raw.decode('utf-8-sig')
        df = pd.read_csv(io.StringIO(text), sep=None, engine='python', nrows=MAX_ROWS + 1)
    except Exception as exc:
        raise ValueError('CSV illisible : utilisez UTF-8 et une première ligne de noms de colonnes.') from exc
    if df.empty or len(df) > MAX_ROWS:
        raise ValueError('Le fichier doit contenir entre 1 et 1 000 000 lignes.')
    if len(df.columns) > 100:
        raise ValueError('Le CSV dépasse 100 colonnes.')
    return df


def inspect(raw):
    df = parse(raw)
    known = identify(raw)
    suggestions = {}
    suggestions = {k: v for k, v in automatic_mapping(df.columns).items() if v}
    preview = df.head(5).where(pd.notna(df.head(5)), None).astype(object).where(pd.notna(df.head(5)), None)
    return {'columns': list(df.columns), 'preview': preview.to_dict(orient='records'), 'rows': len(df),
            'column_labels': column_labels(df.columns),
            'building': known['building'] if known else str(df.batiment.iloc[0]) if 'batiment' in df and df.batiment.nunique() == 1 else '',
            'source': known['source'] if known else 'simulation' if 'origine_donnees' in df and df.origine_donnees.eq('simulation').all() else 'import',
            'provenance': known if known and known['source'] == 'real' else None,
            'suggested_mapping': suggestions, 'missing_by_column': {str(k): int(v) for k, v in df.isna().sum().items()},
            'issues': [f'Associez une colonne à {x}.' for x in ('date', 'Appliances') if x not in suggestions],
            'requirements': 'Deux colonnes : date de fin et énergie consommée en Wh par heure. Les colonnes UCI locales sont facultatives.'}


def normalize(raw, mapping):
    df = parse(raw)
    chosen = mapping or inspect(raw)['suggested_mapping']
    if not all(chosen.get(key) in df.columns for key in ['date', 'Appliances']):
        raise ValueError('Associez les colonnes date et énergie en Wh avant de lancer l’analyse.')
    if chosen['date'] == chosen['Appliances']:
        raise ValueError('La date et l’énergie doivent être deux colonnes distinctes.')
    # Les autres capteurs ne sont utilisés que si leur schéma UCI complet est présent.
    out = df.rename(columns={**rename_sensors(df.columns), chosen['date']: 'date', chosen['Appliances']: 'Appliances'}).copy()
    if out.columns.duplicated().any():
        raise ValueError('Le mapping crée des noms de colonnes en double.')
    out['date'] = pd.to_datetime(out.date, errors='coerce', format='mixed')
    out['Appliances'] = pd.to_numeric(out.Appliances, errors='coerce')
    if out.date.isna().any() or out.Appliances.isna().any() or not np.isfinite(out.Appliances).all():
        raise ValueError('Dates ou énergies manquantes/non valides : corrigez-les avant l’analyse.')
    if getattr(out.date.dt, 'tz', None) is not None:
        raise ValueError('Utilisez des dates sans fuseau horaire, dans la même convention que le dataset UCI.')
    out = out.sort_values('date').reset_index(drop=True)
    if out.date.duplicated().any(): raise ValueError('Des dates sont dupliquées : une seule mesure par intervalle est nécessaire.')
    if (out.Appliances < 0).any(): raise ValueError('L’énergie ne peut pas être négative.')
    if not out.date.diff().iloc[1:].eq(pd.Timedelta(hours=1)).all():
        raise ValueError('Le pas doit être régulier, exactement une heure, sans intervalle manquant.')
    if (out.date.dt.minute != 0).any() or (out.date.dt.second != 0).any() or (out.date.dt.microsecond != 0).any() or (out.date.dt.nanosecond != 0).any():
        raise ValueError('Les horodatages doivent tomber sur une heure entière (par exemple 08:00).')
    return out


def analyze(raw, mapping=None, progress=lambda *_: None, example=False, artifacts=None):
    progress(10, 'Vérification des dates et des mesures')
    df = normalize(raw, mapping)
    profiles, incomplete = daily_profiles(df)
    # Une mesure horodatée à minuit appartient à la journée qui vient de finir.
    daily_energy = df.assign(date=df.date-pd.Timedelta(hours=1)).set_index('date').Appliances.resample('D').agg(['sum', 'count'])
    consumption = [{'date': str(day.date()), 'energy_kwh': float(row['sum']) / 1000,
                    'complete': bool(row['count'] == 24), 'observations': int(row['count'])}
                   for day, row in daily_energy.iterrows() if row['count']]
    simulated = 'origine_donnees' in df and df.origine_donnees.eq('simulation').all()
    known = identify(raw)
    result = {'source': 'simulation' if simulated else 'UCI' if example else 'real' if known and known['source'] == 'real' else 'import',
              'provenance': known if known and known['source'] == 'real' else None, 'sha256': hashlib.sha256(raw).hexdigest(),
              'summary': {'start': str(df.date.iloc[0]), 'end': str(df.date.iloc[-1]), 'rows': len(df),
                          'total_kwh': float(df.Appliances.sum()/1000), 'mean_wh': float(df.Appliances.mean()),
                          'complete_days': len(profiles), 'excluded_days': len(incomplete), 'profiles': None, 'unusual': None},
              'consumption': consumption, 'forecast': None, 'clustering': None, 'hierarchy': None, 'alerts': [], 'warnings': []}
    for name in LOCAL:
        if name in df:
            df[name] = pd.to_numeric(df[name], errors='coerce')
    if artifacts is not None:
        artifacts['data'] = df
    if len(df) >= 50:
        forecast, bundle = historical_regression(df)
        if not forecast['full_sensors']:
            result['warnings'].append('Les capteurs locaux UCI ne sont pas tous disponibles : modèle simplifié énergie et calendrier, entraîné sur votre fichier.')
        alerts = [dict(p, reason='Erreur absolue supérieure au seuil de calibration')
                  for p in forecast['predictions'] if abs(p['residual']) > forecast['threshold_wh']]
        result['alerts'] = alerts
        result['summary']['unusual'] = len(alerts)
        result['forecast'] = forecast
        if artifacts is not None:
            artifacts['historical_model'] = bundle
    else:
        result['warnings'].append('Prévision indisponible : au moins 50 mesures sont nécessaires.')
    progress(45, 'Construction des profils journaliers')
    if len(profiles) >= 4 and len(profiles) <= 365:
        scaler = StandardScaler(); z = scaler.fit_transform(profiles)
        candidates = []
        for k in range(2, min(8, len(profiles)-1)+1):
            try:
                fitted = kmeans(z, k, n_init=20, seed=42)
                candidates.append((k, fitted, float(silhouette_score(z, fitted['labels']))))
            except ValueError:
                continue
        if candidates:
            best_k, fitted, sil = max(candidates, key=lambda a: (a[2], -a[0]))
            order = np.argsort(scaler.inverse_transform(fitted['centers']).sum(axis=1))
            remap = np.empty(best_k, dtype=int); remap[order] = np.arange(best_k)
            labels = remap[fitted['labels']]; centers = scaler.inverse_transform(fitted['centers'][order])
            groups = [{'cluster': j, 'days': int((labels==j).sum()), 'mean_kwh_day': float(centers[j].sum()/1000),
                       'hourly_wh': centers[j].tolist()} for j in range(best_k)]
            result['summary']['profiles'] = best_k
            result['clustering'] = {'k': best_k, 'silhouette': sil, 'groups': groups,
                                    'selection': [{'k': k, 'inertia': f['inertia'], 'silhouette': s} for k, f, s in candidates],
                                    'assignments': [{'date': str(d.date()), 'cluster': int(c)} for d,c in zip(profiles.index,labels)]}
            progress(70, 'Comparaison des méthodes hiérarchiques')
            distances = pdist(z); methods = []
            for method in ['single','complete','average','ward']:
                tree = linkage(z, method=method, metric='euclidean', optimal_ordering=True)
                partition = cut_tree(tree, n_clusters=best_k).ravel()
                methods.append({'method': method, 'cpcc': float(cophenet(tree,distances)[0]) if np.std(distances) else None,
                                'silhouette': float(silhouette_score(z,partition)), 'ari': float(adjusted_rand_score(labels,partition)),
                                'sizes': np.bincount(partition).tolist(), 'tree': tree.tolist()})
            result['hierarchy'] = {'methods': methods, 'distances': squareform(distances).tolist(),
                                   'dates': [str(d.date()) for d in profiles.index], 'common_k': best_k}
        else: result['warnings'].append('Regroupement indisponible : pas assez de profils distincts.')
    elif len(profiles) > 365:
        result['warnings'].append('Clustering désactivé au-delà de 365 jours pour limiter le coût mémoire de la CAH ; les autres résultats restent disponibles.')
    else: result['warnings'].append('Clustering indisponible : au moins 4 journées complètes sont nécessaires.')
    progress(100, 'Analyse terminée')
    return result
