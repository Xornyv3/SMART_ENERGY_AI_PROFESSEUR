"""Régression linéaire de la plateforme, ajustée automatiquement au CSV actif."""
import json
import numpy as np
import pandas as pd
from sklearn.linear_model import LinearRegression
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.preprocessing import StandardScaler
from threadpoolctl import threadpool_limits
from src.data import LOCAL, ROOT, chronological_split, features
from backend.columns import label


def observed_features(df, full):
    if full:
        return features(df)
    hour = df.date.dt.hour + df.date.dt.minute / 60
    weekday = df.date.dt.dayofweek
    return pd.DataFrame({'Appliances': df.Appliances, 'hour_sin': np.sin(2*np.pi*hour/24),
                         'hour_cos': np.cos(2*np.pi*hour/24), 'weekday_sin': np.sin(2*np.pi*weekday/7),
                         'weekday_cos': np.cos(2*np.pi*weekday/7)})


def has_local_sensors(df):
    return all(c in df for c in LOCAL) and np.isfinite(df[LOCAL].to_numpy(float)).all()


def fit_regression(x, y):
    sx, sy = StandardScaler(), StandardScaler()
    values = np.asarray(y)
    xx = sx.fit_transform(x)
    yy = sy.fit_transform(values[:, None] if values.ndim == 1 else values)
    with threadpool_limits(limits=1):
        model = LinearRegression().fit(xx, yy.ravel() if values.ndim == 1 else yy)
    return {'x_scaler': sx, 'y_scaler': sy, 'linear': model, 'features': list(x.columns),
            'multioutput': values.ndim == 2}


def predict_regression(bundle, x):
    if list(x.columns) != bundle['features']:
        raise ValueError('Les colonnes de prévision diffèrent de celles de l’analyse.')
    values = bundle['linear'].predict(bundle['x_scaler'].transform(x))
    result = bundle['y_scaler'].inverse_transform(values[:, None] if values.ndim == 1 else values)
    return result if bundle['multioutput'] else result.ravel()


def scores(y, prediction):
    return {'rmse': float(np.sqrt(mean_squared_error(y, prediction))),
            'mae': float(mean_absolute_error(y, prediction)),
            'r2': float(r2_score(y, prediction)) if len(y) > 1 and np.var(y) > 0 else None}


def historical_regression(df):
    full = has_local_sensors(df)
    x = observed_features(df, full).iloc[:-1].reset_index(drop=True)
    y = df.Appliances.iloc[1:].to_numpy()
    cfg = json.loads((ROOT / 'config.json').read_text(encoding='utf-8'))
    split = chronological_split(len(y), cfg['train_fraction'], cfg['calibration_fraction'])
    tr, cal, test = (split[k] for k in ('train', 'calibration', 'test'))
    bundle = fit_regression(x.iloc[tr], y[tr])
    calibration_prediction = predict_regression(bundle, x.iloc[cal])
    test_prediction = predict_regression(bundle, x.iloc[test])
    baseline = x.Appliances.to_numpy()
    calibration_residuals = y[cal] - calibration_prediction
    lower_residual = float(np.quantile(calibration_residuals, 0.05))
    upper_residual = float(np.quantile(calibration_residuals, 0.95))
    threshold = float(np.quantile(np.abs(calibration_residuals), cfg['alert_quantile']))
    interval_low = calibration_prediction + lower_residual
    interval_high = calibration_prediction + upper_residual
    calibration_coverage = float(np.mean((y[cal] >= interval_low) & (y[cal] <= interval_high)))
    test_lower = test_prediction + lower_residual
    test_upper = test_prediction + upper_residual
    test_interval_coverage = float(np.mean((y[test] >= test_lower) & (y[test] <= test_upper)))
    points = [{'origin': str(df.date.iloc[i]), 'target': str(df.date.iloc[i+1]), 'actual': float(y[i]),
               'predicted': float(test_prediction[j]), 'persistence': float(baseline[i]),
               'residual': float(y[i]-test_prediction[j]),
               'interval_low': float(test_prediction[j] + lower_residual),
               'interval_high': float(test_prediction[j] + upper_residual)} for j, i in enumerate(test)]
    coefficients = bundle['linear'].coef_ * bundle['y_scaler'].scale_[0] / bundle['x_scaler'].scale_
    intercept = float(bundle['y_scaler'].mean_[0] + bundle['y_scaler'].scale_[0] *
                      bundle['linear'].intercept_ - coefficients @ bundle['x_scaler'].mean_)
    test_residual_abs = np.abs(y[test] - test_prediction)
    test_alert = test_residual_abs > threshold
    alert_metrics = {
        'protocol': 'résidu absolu du test supérieur au quantile 99 % des résidus de calibration',
        'threshold_wh': threshold,
        'flagged_test_rows': int(test_alert.sum()),
        'alert_rate': float(test_alert.mean()),
        'precision': None,
        'recall': None,
        'specificity': None,
        'note': 'Métriques descriptives seulement : aucune étiquette externe d’anomalie réelle n’est disponible.'
    }
    periods = {name: {'rows': len(ids), 'origin_start': str(df.date.iloc[ids[0]]),
                      'origin_end': str(df.date.iloc[ids[-1]]), 'target_start': str(df.date.iloc[ids[0]+1]),
                      'target_end': str(df.date.iloc[ids[-1]+1])}
               for name, ids in split.items()}
    output = {'model': 'LinearRegression', 'training_method': 'ordinary_least_squares', 'evaluation_subset': 'test',
              'metrics': dict(scores(y[test], test_prediction), baseline_rmse=scores(y[test], baseline[test])['rmse']),
              'predictions': points, 'threshold_wh': threshold, 'features': [label(c) for c in x.columns],
              'intercept_wh': intercept,
              'uncertainty': {'method': 'quantiles_residuels_calibration', 'level': 0.90,
                              'lower_residual_wh': lower_residual, 'upper_residual_wh': upper_residual,
                              'calibration_coverage': calibration_coverage,
                              'test_interval_coverage': test_interval_coverage,
                              'note': 'Intervalle descriptif calibré sur les résidus du segment de calibration ; pas un intervalle de couverture futur garanti.'},
              'alert_metrics': alert_metrics,
              'coefficients': [{'feature': label(name), 'coefficient': float(value)} for name, value in zip(x.columns, coefficients)],
              'train_rows': len(tr), 'calibration_rows': len(cal), 'test_rows': len(test), 'periods': periods,
              'unit': 'Wh', 'mode': 'historical', 'full_sensors': bool(full)}
    return output, bundle
