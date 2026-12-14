"""Calcule les résultats horaires UCI et génère les figures associées."""
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault('MPLCONFIGDIR', str(ROOT / 'outputs/.matplotlib'))
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import dates as mdates
import numpy as np
import pandas as pd
from scipy.cluster.hierarchy import dendrogram
from threadpoolctl import threadpool_limits

from backend.analysis import normalize, analyze
from backend.clustering import run_clustering
from backend.forecasting import evaluate_horizons, forecast_session
from backend.regression import observed_features, has_local_sensors, predict_regression
from backend.serialization import write_result
from src.algorithms import gradient_descent
from src.data import chronological_split, sha256

DATA = ROOT / 'data/examples/horaires/reels/logement_uci_reel_horaire.csv'
OUT = ROOT / 'outputs/horaire'


def main():
    if not DATA.exists():
        raise FileNotFoundError('Exécuter d’abord python backend/prepare_hourly_examples.py.')
    raw = DATA.read_bytes()
    frame = normalize(raw, {})
    artifacts = {}
    with threadpool_limits(limits=1):
        result = analyze(raw, {}, artifacts=artifacts)
        capabilities, models = evaluate_horizons(frame)
        artifacts.update(data=frame, capabilities=capabilities, future_models=models)
        km = run_clustering(frame, algorithm='kmeans', k='auto')
        ward = run_clustering(frame, algorithm='hierarchy', k=km['k'], method='ward')

        x = observed_features(frame, has_local_sensors(frame)).iloc[:-1].reset_index(drop=True)
        y = frame.Appliances.iloc[1:].to_numpy()
        config = json.loads((ROOT / 'config.json').read_text(encoding='utf-8'))
        split = chronological_split(len(y), config['train_fraction'], config['calibration_fraction'])
        bundle = artifacts['historical_model']
        tr, te = split['train'], split['test']
        x_train = bundle['x_scaler'].transform(x.iloc[tr])
        y_train = bundle['y_scaler'].transform(y[tr, None]).ravel()
        theta, history, info = gradient_descent(x_train, y_train, config['gd_max_iter'], config['gd_tolerance'])
        x_test = bundle['x_scaler'].transform(x.iloc[te])
        gd = bundle['y_scaler'].inverse_transform((theta[0] + x_test @ theta[1:])[:, None]).ravel()
        sklearn_pred = predict_regression(bundle, x.iloc[te])
        if not info['converged']:
            raise RuntimeError('La descente de gradient n’a pas convergé ; aucun résultat publié.')
        max_diff = float(np.max(np.abs(gd - sklearn_pred)))

    OUT.mkdir(parents=True, exist_ok=True)
    figures = OUT / 'figures'
    figures.mkdir(exist_ok=True)
    predictions = pd.DataFrame(result['forecast']['predictions'])
    predictions.to_csv(OUT / 'predictions_test.csv', index=False)
    cap = next(item for item in capabilities if item['id'] == '7d')
    future = None
    if cap['enabled'] or cap.get('preview_available'):
        future = forecast_session(artifacts, '7d', exploratory=bool(cap.get('preview_available')))
        write_result(OUT / 'prevision_7_jours.json', future)

    payload = {'source': 'UCI Appliances Energy Prediction', 'csv': str(DATA.relative_to(ROOT)).replace('\\', '/'),
               'csv_sha256': sha256(DATA), 'interval': '1 heure', 'unit': 'Wh / heure',
               'summary': result['summary'], 'regression': result['forecast'],
               'gradient': dict(info, max_prediction_difference_wh=max_diff),
               'horizons': capabilities, 'kmeans': km, 'cah_ward': ward}
    write_result(OUT / 'resultats.json', payload)

    plt.rcParams.update({'font.family': 'DejaVu Sans', 'font.size': 10, 'axes.spines.top': False,
                         'axes.spines.right': False, 'axes.grid': True, 'grid.alpha': .2})
    shown = predictions.tail(min(168, len(predictions)))
    fig, ax = plt.subplots(figsize=(11, 4.8))
    ax.plot(pd.to_datetime(shown.target), shown.actual, label='Mesures du test', color='#514a58', lw=1.3)
    ax.plot(pd.to_datetime(shown.target), shown.predicted, label='Régression', color='#885ca7', lw=1.3)
    ax.set(title='H01 — Mesures et prévisions sur le test horaire', xlabel='Fin de l’heure', ylabel='Énergie (Wh / heure)')
    ax.xaxis.set_major_formatter(mdates.DateFormatter('%d/%m %H h'))
    ax.legend(frameon=False); fig.autofmt_xdate(); fig.tight_layout()
    fig.savefig(figures / 'H01_test.png', dpi=200); plt.close(fig)

    fig, ax = plt.subplots(figsize=(9, 4.5))
    ax.plot(history[:, 0], history[:, 1], color='#885ca7')
    ax.set(title='H02 — Coût de la descente de gradient', xlabel='Itération', ylabel='Coût en espace standardisé')
    fig.tight_layout(); fig.savefig(figures / 'H02_cout.png', dpi=200); plt.close(fig)

    fig, ax = plt.subplots(figsize=(8, 5))
    colors = ['#98694a', '#b69732', '#559395', '#966bb5', '#c77d85', '#6683b1', '#70945b', '#ae7d9b']
    for group in km['groups']:
        points = [p for p in km['projection']['points'] if p['cluster'] == group['cluster']]
        center = km['projection']['centers'][group['cluster']]
        ax.scatter([p['x'] for p in points], [p['y'] for p in points], s=24, alpha=.7,
                   color=colors[group['cluster'] % len(colors)], label=f"Groupe {group['cluster'] + 1} ({group['days']} j)")
        ax.scatter(center['x'], center['y'], marker='+', s=200, lw=2.5, color=colors[group['cluster'] % len(colors)])
    ax.set(title='H03 — Journées horaires projetées par ACP', xlabel='Axe principal 1', ylabel='Axe principal 2')
    ax.legend(frameon=False); fig.tight_layout(); fig.savefig(figures / 'H03_groupes.png', dpi=200); plt.close(fig)

    fig, ax = plt.subplots(figsize=(11, 4.5))
    dendrogram(np.asarray(ward['tree']), ax=ax, truncate_mode='lastp', p=30, show_leaf_counts=True,
               color_threshold=ward['dendrogram']['cut_height'])
    ax.set(title='H04 — CAH Ward des profils journaliers', xlabel='Journées ou sous-groupes', ylabel='Distance de fusion')
    fig.tight_layout(); fig.savefig(figures / 'H04_cah.png', dpi=200); plt.close(fig)

    scores = result['forecast']['metrics']
    uncertainty = result['forecast'].get('uncertainty', {})
    def val(x): return f'{x:.2f}'.replace('.', ',') if x is not None else 'non défini'
    lines = ['# Smart Energy AI — étude horaire', '',
             f"Source : UCI Appliances Energy Prediction. Le CSV horaire est obtenu en sommant les six mesures de dix minutes de chaque heure complète. SHA-256 : `{payload['csv_sha256']}`.", '',
             f"Le fichier contient {len(frame)} mesures horaires, du {frame.date.iloc[0]} au {frame.date.iloc[-1]}. L'énergie est en Wh par heure ; la date marque la fin de l'intervalle.", '',
             'Les données sont séparées dans l’ordre chronologique : apprentissage, calibration, puis test. Les transformations et le modèle du test sont ajustés sur l’apprentissage seul. Les estimations futures utilisent un modèle réajusté sur les données connues.', '',
             '## Régression sur le test', '',
             'La régression linéaire estime la consommation à partir des mesures antérieures et de variables calendaires. Elle ajuste ses coefficients en minimisant la somme des erreurs au carré sur la période d’apprentissage. La RMSE et la MAE mesurent les erreurs du test en Wh ; le R² compare les prédictions à une référence constante.', '',
             f"La régression linéaire a une RMSE de {val(scores['rmse'])} Wh, une MAE de {val(scores['mae'])} Wh et un R² de {val(scores['r2'])}. La persistance a une RMSE de {val(scores['baseline_rmse'])} Wh.", '',
             f"La bande d’incertitude descriptive couvre {val(uncertainty.get('calibration_coverage'))} du segment de calibration et {val(uncertainty.get('test_interval_coverage'))} du test. Elle est calculée à partir des résidus calibrés et ne garantit pas une couverture future.", '',
             f"La descente de gradient pédagogique ajuste progressivement les coefficients pour réduire le coût quadratique. Elle converge en {info['iterations']} itérations. L'écart maximal avec scikit-learn sur le test est de {max_diff:.8f} Wh.", '',
             '![Prédictions horaires sur le test](../outputs/horaire/figures/H01_test.png)', '',
             '![Convergence du coût](../outputs/horaire/figures/H02_cout.png)', '',
             '## Prévisions futures', '', cap['reason'], '']
    if future:
        status = 'évaluée sur des périodes historiques' if future['quality'] == 'evaluated' else 'exploratoire'
        lines += [f"Les {len(future['predictions'])} estimations de 24 h commencent après {future['origin']} et totalisent {val(future['total_kwh'])} kWh. Prévision {status} ; aucune mesure future réelle n'est utilisée.", '']
    lines += ['## Regroupement des journées', '',
              f"K-means regroupe les journées proches en alternant l’affectation au centre le plus proche et le recalcul des centres. Il retient {km['k']} groupes et une silhouette de {val(km['silhouette'])}. Les profils représentent 24 énergies horaires pour chaque journée complète. L’ACP permet de les visualiser en deux dimensions ; les croix indiquent les centres projetés.", '',
              f"La stabilité des partitions a été calculée avec plusieurs réinitialisations K-means; les détails ARI sont disponibles dans resultats.json.", '',
              '![Groupes des journées](../outputs/horaire/figures/H03_groupes.png)', '',
              f"La classification ascendante hiérarchique fusionne progressivement les profils les plus proches. Le dendrogramme indique la hauteur de chaque fusion ; Ward choisit les fusions limitant l’augmentation de la dispersion. Ward a un CPCC de {val(ward['cpcc'])} et un ARI de {val(ward['ari_vs_kmeans'])} par rapport à K-means, pour le même nombre de groupes. Les quatre liaisons sont calculées sur les mêmes profils.", '',
              '![Dendrogramme Ward](../outputs/horaire/figures/H04_cah.png)', '',
              '## Limites', '',
              'Ces résultats concernent un seul logement et la période disponible. Les valeurs futures et les changements d’usage restent incertains. Les groupes ne sont pas des catégories métier validées.', '',
              'Source : Candanedo (2017), UCI Appliances Energy Prediction, DOI 10.24432/C5VC8G, CC BY 4.0.', '',
              'Reproduction : `python backend/prepare_hourly_examples.py`, puis `python backend/run_hourly_study.py`.', '']
    captures = ROOT / 'outputs/horaire/captures'
    if (captures / 'previsions.png').exists() and (captures / 'groupes.png').exists():
        lines += ['## Utilisation de la plateforme', '',
                  'La page de prévision affiche les mesures du test, les estimations correspondantes et la suite prévue. La barre horizontale permet de parcourir les dates.', '',
                  '![Écran de prévision](../outputs/horaire/captures/previsions.png)', '',
                  'La page des journées présente les groupes calculés à partir des profils horaires.', '',
                  '![Écran des groupes](../outputs/horaire/captures/groupes.png)', '']
    (ROOT / 'reports/rapport_horaire.md').write_text('\n'.join(lines), encoding='utf-8')
    print(f"{len(frame)} heures ; RMSE test {scores['rmse']:.3f} Wh ; K={km['k']} ; écart gradient {max_diff:.8f} Wh.")


if __name__ == '__main__':
    main()
