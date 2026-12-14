"""Prévisions directes et évaluation à origines successives, sans données futures."""
import json
import numpy as np
import pandas as pd
from src.data import ROOT
from backend.regression import fit_regression, predict_regression, observed_features, has_local_sensors, scores


def policies():
    return json.loads((ROOT / 'forecast_policy.json').read_text(encoding='utf-8'))


def daily_blocks(df):
    # Blocs de 24 h terminant à la dernière mesure : aucune journée partielle inventée.
    offset = len(df) % 24
    kept = df.iloc[offset:]
    if kept.empty:
        return pd.DataFrame(columns=['date', 'Appliances'])
    return pd.DataFrame({'date': kept.date.iloc[23::24].to_numpy(),
                         'Appliances': kept.Appliances.to_numpy().reshape(-1, 24).sum(axis=1) / 1000})


def calendar_features(dates, method):
    dates = pd.DatetimeIndex(dates)
    weekday = dates.dayofweek.to_numpy()
    values = {'weekday_sin': np.sin(2*np.pi*weekday/7), 'weekday_cos': np.cos(2*np.pi*weekday/7)}
    if method == 'calendar':
        hour = (dates.hour + dates.minute/60).to_numpy()
        for harmonic in (1, 2):
            values[f'hour_sin_{harmonic}'] = np.sin(2*np.pi*harmonic*hour/24)
            values[f'hour_cos_{harmonic}'] = np.cos(2*np.pi*harmonic*hour/24)
    if method == 'annual_calendar':
        day = dates.dayofyear.to_numpy()
        values['year_sin'] = np.sin(2*np.pi*day/365.2425)
        values['year_cos'] = np.cos(2*np.pi*day/365.2425)
    return pd.DataFrame(values)


def lag_features(frame):
    energy = frame.Appliances
    x = calendar_features(frame.date, 'calendar')
    x['derniere_consommation_wh'] = energy.to_numpy()
    for lag in (1, 2, 6, 24, 168):
        x[f'consommation_retard_{lag}_h'] = energy.shift(lag).to_numpy()
    x['moyenne_6_dernieres_heures_wh'] = energy.rolling(6).mean().to_numpy()
    x['moyenne_dernieres_24h_wh'] = energy.rolling(24).mean().to_numpy()
    return x


def train_direct(frame, policy, full=False):
    frame = frame.tail(policy.get('max_history', len(frame))).reset_index(drop=True)
    if policy['method'] == 'observed':
        x = observed_features(frame, full).iloc[:-1]
        y = frame.Appliances.iloc[1:].to_numpy()
    elif policy['method'] == 'direct_lags':
        steps = policy['steps']
        # Une colonne cible par délai. Tous les retards s'arrêtent à l'origine.
        x = lag_features(frame).iloc[168:len(frame)-steps]
        values = frame.Appliances.to_numpy()
        y = np.column_stack([values[168+lead:len(frame)-steps+lead] for lead in range(1, steps+1)])
    else:
        x = calendar_features(frame.date, policy['method'])
        y = frame.Appliances.to_numpy()
    bundle = fit_regression(x, y)
    bundle.update(train_start=str(frame.date.iloc[0]), train_end=str(frame.date.iloc[-1]),
                  train_rows=len(y), full_sensors=bool(full), method=policy['method'])
    return bundle


def direct_prediction(bundle, history, dates, policy):
    if policy['method'] == 'observed':
        x = observed_features(history.iloc[-1:].reset_index(drop=True), bundle['full_sensors'])
    elif policy['method'] == 'direct_lags':
        x = lag_features(history.tail(170).reset_index(drop=True)).iloc[-1:]
    else:
        x = calendar_features(dates, policy['method'])
    prediction = predict_regression(bundle, x)
    return prediction[0] if bundle['multioutput'] else prediction


def baseline_values(history, policy):
    values = history.Appliances.to_numpy()
    if policy['baseline'] == 'persistence':
        return np.repeat(values[-1], policy['steps'])
    week = 7 if policy['resolution'] == 'day' else 168
    return np.resize(values[-week:], policy['steps'])


def comparison_baselines(history, policy):
    values = history.Appliances.to_numpy()
    steps = policy['steps']
    comparisons = {}
    comparisons['persistance'] = np.repeat(values[-1], steps)
    period = 7 if policy['resolution'] == 'day' else 168
    if len(values) >= period:
        comparisons['semaine_precedente'] = np.resize(values[-period:], steps)
    if len(values) >= 24:
        comparisons['moyenne_24_derniere_mesures'] = np.repeat(values[-24:].mean(), steps)
    if policy['resolution'] == 'hour' and len(values) >= 168:
        comparisons['meme_heure_semaine_precedente'] = np.resize(values[-168:-168+steps], steps)
    return comparisons


def baseline_label(policy):
    if policy['baseline'] == 'persistence':
        return 'la dernière mesure connue'
    return 'les valeurs de la semaine précédente'


def formatted(value):
    return f'{value:.2f}'.replace('.', ',')


def evaluate_horizons(df, progress=lambda *_: None):
    daily = daily_blocks(df)
    full = has_local_sensors(df)
    capabilities, bundles = [], {}
    for key, policy in policies().items():
        frame = daily if policy['resolution'] == 'day' else df
        required = policy['min_train'] + policy['folds'] * policy['steps']
        unit = 'kWh / 24 h' if policy['resolution'] == 'day' else 'Wh / h'
        item = dict(policy, id=key, unit=unit, enabled=False, preview_available=False, available_rows=len(frame),
                    required_rows=required, evaluation=None)
        if len(frame) < required:
            scale = 'blocs complets de 24 h' if policy['resolution'] == 'day' else 'mesures horaires'
            item['reason'] = f'Il faut {required} {scale} pour entraîner et vérifier cette durée ; le fichier en contient {len(frame)}.'
            item['reason_code'] = 'insufficient_history'
            capabilities.append(item)
            continue
        progress(55, f'Évaluation de l’horizon {policy["label"]}')
        # Fenêtres disjointes réparties dans le passé ; chaque fit ne voit que son préfixe.
        origins = np.linspace(policy['min_train'], len(frame)-policy['steps'], policy['folds'], dtype=int)
        folds, rows = [], []
        invalid_fold = None
        for cut in origins:
            train = frame.iloc[:cut]
            target = frame.iloc[cut:cut+policy['steps']]
            model = train_direct(train, policy, full)
            prediction = direct_prediction(model, train, target.date, policy)
            baseline = baseline_values(train, policy)
            comparisons = comparison_baselines(train, policy)
            if not np.isfinite(prediction).all():
                invalid_fold = str(target.date.iloc[0])
                break
            folds.append({'origin': str(train.date.iloc[-1]), 'train_start': str(train.date.iloc[0]),
                          'train_end': str(train.date.iloc[-1]), 'test_start': str(target.date.iloc[0]),
                          'test_end': str(target.date.iloc[-1]), 'train_rows': len(train),
                          'regression': scores(target.Appliances, prediction),
                          'baseline': scores(target.Appliances, baseline),
                          'comparison_baselines': {name: scores(target.Appliances, values)
                                                  for name, values in comparisons.items()}})
            for i, (_, row) in enumerate(target.iterrows()):
                rows.append({'origin': str(train.date.iloc[-1]), 'target': str(row.date), 'actual': float(row.Appliances),
                             'predicted': float(prediction[i]), 'baseline': float(baseline[i]),
                             'predicted_baselines': {name: float(values[i]) for name, values in comparisons.items()}})
        if invalid_fold is not None:
            item['reason'] = f'Le modèle produit une valeur non finie lors de l’essai du {invalid_fold}. Cette durée ne peut pas être affichée.'
            item['reason_code'] = 'nonfinite_historical_prediction'
            capabilities.append(item)
            continue
        actual = [r['actual'] for r in rows]
        metrics = {'regression': scores(actual, [r['predicted'] for r in rows]),
                   'baseline': scores(actual, [r['baseline'] for r in rows])}
        names = {name for fold in folds for name in fold['comparison_baselines']}
        for name in names:
            paired = [(r['actual'], r['predicted_baselines'][name]) for r in rows
                      if name in r.get('predicted_baselines', {})]
            if paired:
                metrics[name] = scores([actual_value for actual_value, _ in paired],
                                       [predicted_value for _, predicted_value in paired])
        for name in ('regression', 'baseline'):
            rmse_values = [fold[name]['rmse'] for fold in folds]
            mae_values = [fold[name]['mae'] for fold in folds]
            metrics[f'{name}_fold_rmse_mean'] = float(np.mean(rmse_values))
            metrics[f'{name}_fold_rmse_std'] = float(np.std(rmse_values, ddof=1)) if len(rmse_values) > 1 else 0.0
            metrics[f'{name}_fold_mae_mean'] = float(np.mean(mae_values))
            metrics[f'{name}_fold_mae_std'] = float(np.std(mae_values, ddof=1)) if len(mae_values) > 1 else 0.0
        invalid = [r for r in rows if r['predicted'] < 0]
        item['evaluation'] = {'folds': folds, 'metrics': metrics, 'predictions': rows,
                              'unit': unit, 'evaluated_points': len(rows),
                              'protocol': 'Origines successives ; fenêtres de test disjointes ; entraînement croissant.'}
        if invalid:
            item['reason'] = (f"Sur {len(rows)} estimations historiques, {len(invalid)} sont négatives "
                              f"(minimum {formatted(min(r['predicted'] for r in invalid))} {unit}). Cette durée est indisponible.")
            item['reason_code'] = 'negative_historical_prediction'
        else:
            worse = metrics['regression']['rmse'] > metrics['baseline']['rmse'] + 1e-6
            deployed = train_direct(frame, policy, full)
            dates = pd.date_range(frame.date.iloc[-1], periods=policy['steps']+1,
                                  freq='D' if policy['resolution'] == 'day' else 'h')[1:]
            future = direct_prediction(deployed, frame, dates, policy)
            if not np.isfinite(future).all():
                item['reason'] = 'Le modèle produit une valeur future non finie. Cette durée est indisponible.'
                item['reason_code'] = 'nonfinite_future_prediction'
            elif (future < 0).any():
                item['reason'] = (f"Le modèle prévoit {int((future < 0).sum())} énergie(s) négative(s) "
                                  f"(minimum {formatted(float(future.min()))} {unit}). Cette durée est indisponible.")
                item['reason_code'] = 'negative_future_prediction'
            else:
                comparison = (f"RMSE historique : {formatted(metrics['regression']['rmse'])} {unit} pour la régression, "
                              f"{formatted(metrics['baseline']['rmse'])} {unit} pour {baseline_label(policy)}.")
                item.update(enabled=not worse, preview_available=bool(worse),
                            reason=(comparison + (' La régression est moins précise sur ces essais ; estimation exploratoire.'
                                                  if worse else ' La régression est au moins aussi précise sur ces essais.')),
                            reason_code='baseline_better' if worse else 'evaluated',
                            deployment={'train_start': deployed['train_start'], 'train_end': deployed['train_end'],
                                        'train_rows': deployed['train_rows'], 'features': deployed['features']})
                bundles[key] = deployed
        capabilities.append(item)
    return capabilities, bundles


def forecast_session(artifacts, horizon, exploratory=False):
    capability = next((c for c in artifacts['capabilities'] if c['id'] == horizon), None)
    if capability is None:
        raise ValueError('Horizon inconnu.')
    if not capability['enabled'] and not (exploratory and capability.get('preview_available', False)):
        raise ValueError(capability['reason'])
    policy = capability
    df = artifacts['data']
    frame = daily_blocks(df) if policy['resolution'] == 'day' else df
    dates = pd.date_range(frame.date.iloc[-1], periods=policy['steps']+1,
                         freq='D' if policy['resolution'] == 'day' else 'h')[1:]
    prediction = direct_prediction(artifacts['future_models'][horizon], frame, dates, policy)
    if not np.isfinite(prediction).all() or (prediction < 0).any():
        raise ValueError('Le modèle produit une énergie négative ou non finie pour cet horizon.')
    points = [{'target': str(t), 'predicted': float(prediction[i])} for i, t in enumerate(dates)]
    # Même résolution de part et d'autre de la frontière ; aucune valeur réelle dans le futur.
    tail = frame.tail(14 if policy['resolution'] == 'day' else 24 if horizon == '1h' else 48)
    return {'mode': 'future', 'horizon': horizon, 'origin': str(df.date.iloc[-1]),
            'model': 'LinearRegression',
            'deployment': capability['deployment'],
            'unit': capability['unit'], 'resolution': policy['resolution'], 'method': policy['method'],
            'predictions': points,
            'history': [{'target': str(r.date), 'actual': float(r.Appliances)} for _, r in tail.iterrows()],
            'total_kwh': float(prediction.sum() / (1000 if policy['resolution'] == 'hour' else 1)),
            'last_observed': float(df.Appliances.iloc[-1]),
            'evaluation': capability['evaluation'], 'actual_available': False,
            'quality': 'evaluated' if capability['enabled'] else 'exploratory',
            'quality_warning': capability['reason'] if not capability['enabled'] else None}
