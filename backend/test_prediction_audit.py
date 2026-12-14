"""Vérifications indépendantes des prévisions et de la régression sur UCI."""
import json
import numpy as np
import pandas as pd
import pytest
from sklearn.linear_model import LinearRegression
from sklearn.preprocessing import StandardScaler

from backend.forecasting import daily_blocks, evaluate_horizons, forecast_session, policies, direct_prediction
from backend.analysis import normalize
from backend.regression import observed_features
from src.data import ROOT, chronological_split
from src.algorithms import gradient_descent


def test_uci_seven_day_predictions_reconstructed_from_meter_and_sklearn(monkeypatch):
    frame = normalize((ROOT / 'data/examples/horaires/reels/logement_uci_reel_horaire.csv').read_bytes(), {})
    policy = policies()['7d']
    monkeypatch.setattr('backend.forecasting.policies', lambda: {'7d': policy})
    capabilities, bundles = evaluate_horizons(frame)
    cap = capabilities[0]
    assert cap['enabled']
    assert cap['evaluation']['metrics']['regression_fold_rmse_mean'] is not None
    assert cap['evaluation']['metrics']['regression_fold_rmse_std'] is not None

    # Reconstruction indépendante des sommes de 24 heures, ancrées à la fin du CSV.
    start = len(frame) % 24
    totals = frame.Appliances.iloc[start:].to_numpy().reshape(-1, 24).sum(axis=1) / 1000
    dates = pd.DatetimeIndex(frame.date.iloc[start+23::24])
    blocks = daily_blocks(frame)
    np.testing.assert_allclose(blocks.Appliances, totals, atol=1e-12)
    pd.testing.assert_index_equal(pd.DatetimeIndex(blocks.date), dates, check_names=False)

    def calendar(index):
        phase = 2 * np.pi * index.dayofweek.to_numpy() / 7
        return np.column_stack([np.sin(phase), np.cos(phase)])

    rows = cap['evaluation']['predictions']
    for i, fold in enumerate(cap['evaluation']['folds']):
        assert 'comparison_baselines' in fold
        assert 'persistance' in fold['comparison_baselines']
        assert 'moyenne_24_derniere_mesures' in fold['comparison_baselines']
        cut = int(dates.get_loc(pd.Timestamp(fold['test_start'])))
        x_train, y_train = calendar(dates[:cut]), totals[:cut]
        sx, sy = StandardScaler(), StandardScaler()
        scaled_x = sx.fit_transform(x_train)
        scaled_y = sy.fit_transform(y_train[:, None]).ravel()
        regression = LinearRegression().fit(scaled_x, scaled_y)
        expected = sy.inverse_transform(regression.predict(sx.transform(calendar(dates[cut:cut+7])))[:, None]).ravel()
        subset = rows[i*7:(i+1)*7]
        np.testing.assert_allclose([p['actual'] for p in subset], totals[cut:cut+7], rtol=0, atol=1e-10)
        np.testing.assert_allclose([p['predicted'] for p in subset], expected, rtol=1e-10, atol=1e-10)
        np.testing.assert_allclose([p['baseline'] for p in subset], totals[cut-7:cut], rtol=0, atol=1e-10)
        assert pd.Timestamp(fold['train_end']) < pd.Timestamp(fold['test_start'])
    errors = np.array([p['actual']-p['predicted'] for p in rows])
    assert np.isclose(np.sqrt(np.mean(errors**2)), cap['evaluation']['metrics']['regression']['rmse'])

    result = forecast_session({'data': frame, 'future_models': bundles, 'capabilities': capabilities}, '7d')
    dates_future = pd.date_range(frame.date.iloc[-1], periods=8, freq='D')[1:]
    sx, sy = StandardScaler(), StandardScaler()
    regression = LinearRegression().fit(sx.fit_transform(calendar(dates)), sy.fit_transform(totals[:, None]).ravel())
    expected = sy.inverse_transform(regression.predict(sx.transform(calendar(dates_future)))[:, None]).ravel()
    np.testing.assert_allclose([p['predicted'] for p in result['predictions']], expected, rtol=1e-10, atol=1e-10)
    assert all('actual' not in p and pd.Timestamp(p['target']) > frame.date.iloc[-1] for p in result['predictions'])
    assert np.isclose(result['total_kwh'], expected.sum())


def test_gradient_matches_sklearn_on_uci_train_and_held_out_test():
    df = normalize((ROOT / 'data/examples/horaires/reels/logement_uci_reel_horaire.csv').read_bytes(), {})
    x = observed_features(df, True).iloc[:-1]
    y = df.Appliances.iloc[1:].to_numpy()
    config = json.loads((ROOT / 'config.json').read_text(encoding='utf-8'))
    split = chronological_split(len(y), config['train_fraction'], config['calibration_fraction'])
    sx, sy = StandardScaler(), StandardScaler()
    x_train = sx.fit_transform(x.iloc[split['train']])
    y_train = sy.fit_transform(y[split['train'], None]).ravel()
    theta, history, info = gradient_descent(x_train, y_train, config['gd_max_iter'], config['gd_tolerance'])
    model = LinearRegression().fit(x_train, y_train)
    x_test = sx.transform(x.iloc[split['test']])
    gradient_predictions = sy.inverse_transform((theta[0] + x_test @ theta[1:])[:, None]).ravel()
    sklearn_predictions = sy.inverse_transform(model.predict(x_test)[:, None]).ravel()
    assert info['converged']
    np.testing.assert_allclose(gradient_predictions, sklearn_predictions, rtol=0, atol=1e-4)
    assert np.all(np.diff(history[:, 1]) <= 1e-12)


def test_one_year_house_has_seven_and_thirty_day_exploratory_forecasts(monkeypatch):
    path = ROOT / 'data/examples/horaires/reels/logement_opsd_reel_horaire.csv'
    frame = normalize(path.read_bytes(), {})
    original = policies()
    monkeypatch.setattr('backend.forecasting.policies', lambda: {key: original[key] for key in ('7d', '30d', '1y')})
    capabilities, models = evaluate_horizons(frame)
    items = {item['id']: item for item in capabilities}
    for horizon, count in [('7d', 7), ('30d', 30)]:
        item = items[horizon]
        assert item['preview_available'] or item['enabled']
        if not item['enabled']:
            assert item['reason_code'] == 'baseline_better'
            assert item['evaluation']['metrics']['regression']['rmse'] > item['evaluation']['metrics']['baseline']['rmse']
        for fold in item['evaluation']['folds']:
            assert fold['train_end'] < fold['test_start']
        output = forecast_session({'data': frame, 'future_models': models, 'capabilities': capabilities}, horizon, exploratory=True)
        assert output['quality'] == ('evaluated' if item['enabled'] else 'exploratory') and len(output['predictions']) == count
        assert pd.Timestamp(output['predictions'][-1]['target']) == frame.date.iloc[-1] + pd.Timedelta(days=count)
        assert all(p['target'] > output['origin'] and 'actual' not in p and p['predicted'] >= 0 for p in output['predictions'])
        assert np.isclose(output['total_kwh'], sum(p['predicted'] for p in output['predictions']))
    annual = items['1y']
    assert not annual['enabled'] and not annual['preview_available']
    assert annual['reason_code'] == 'insufficient_history'
    assert '2190' in annual['reason'] and str(len(daily_blocks(frame))) in annual['reason']


@pytest.mark.parametrize('when,expected', [('historical', 'negative_historical_prediction'), ('future', 'negative_future_prediction')])
def test_negative_predictions_cannot_be_opened_as_exploratory(monkeypatch, when, expected):
    dates = pd.date_range('2024-01-01 01:00', periods=24*10, freq='h')
    frame = pd.DataFrame({'date': dates, 'Appliances': 70 + np.sin(np.arange(len(dates))/20)})
    policy = policies()['1h']
    monkeypatch.setattr('backend.forecasting.policies', lambda: {'1h': policy})
    def inject(bundle, history, target_dates, current_policy):
        predicted = direct_prediction(bundle, history, target_dates, current_policy)
        is_future = pd.Timestamp(target_dates.iloc[0] if hasattr(target_dates, 'iloc') else target_dates[0]) > frame.date.iloc[-1]
        if is_future == (when == 'future'):
            predicted[0] = -2.0
        return predicted
    monkeypatch.setattr('backend.forecasting.direct_prediction', inject)
    capabilities, models = evaluate_horizons(frame)
    item = capabilities[0]
    assert not item['enabled'] and not item['preview_available']
    assert item['reason_code'] == expected and '-2,00' in item['reason']
    with pytest.raises(ValueError):
        forecast_session({'data': frame, 'future_models': models, 'capabilities': capabilities}, '1h', exploratory=True)
