"""Sessions, prévisions et visualisations ; simulations réservées aux tests."""
from unittest.mock import patch
import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient
from scipy.cluster.hierarchy import cut_tree
from backend.main import app, jobs, analyses
from backend.analysis import normalize, inspect
from backend.regression import historical_regression, observed_features
from backend.forecasting import daily_blocks, evaluate_horizons, forecast_session, policies, lag_features, train_direct, direct_prediction
from backend.clustering import run_clustering
from backend.test_api import wait
from src.data import chronological_split

client = TestClient(app)


def sample(days=80):
    dates = pd.date_range('2023-01-01 01:00', periods=24*days, freq='h')
    hour = dates.hour+dates.minute/60
    return pd.DataFrame({'date': dates, 'Appliances': 90+15*np.sin(2*np.pi*hour/24)+10*np.sin(2*np.pi*dates.dayofweek/7)})


def train(raw, building='Bâtiment test'):
    response = client.post('/api/jobs', files={'file': ('test.csv', raw, 'text/csv')}, data={'building': building})
    assert response.status_code == 200
    outcome = wait(response.json()['id'])
    assert outcome['status'] == 'completed', outcome
    return outcome['result']


def test_one_regression_without_gradient_or_target_leak():
    frame = sample(10)
    with patch('src.algorithms.gradient_descent', side_effect=AssertionError('Pas de descente de gradient dans la plateforme')):
        result, bundle = historical_regression(frame)
    assert 'gradient' not in result and 'theta' not in bundle
    split = chronological_split(len(frame)-1)
    assert np.allclose(bundle['x_scaler'].mean_, observed_features(frame, False).iloc[split['train']].mean())
    assert result['periods']['train']['target_end'] < result['periods']['calibration']['origin_start']
    assert result['periods']['calibration']['target_end'] < result['periods']['test']['origin_start']
    first = int(split['test'][0])
    changed = frame.copy()
    changed.loc[first+1:, 'Appliances'] += 5000
    altered, altered_bundle = historical_regression(changed)
    assert np.allclose(bundle['linear'].coef_, altered_bundle['linear'].coef_)
    assert np.isclose(result['predictions'][0]['predicted'], altered['predictions'][0]['predicted'])
    assert not np.isclose(result['predictions'][0]['actual'], altered['predictions'][0]['actual'])


def test_imports_do_not_save_or_reuse_models_and_sessions_expire():
    raw = sample(40).to_csv(index=False).encode()
    with patch('joblib.dump', side_effect=AssertionError('Aucun modèle ne doit être enregistré')):
        result = train(raw)
        other = train(raw)
    assert result['analysis_id'] != other['analysis_id']
    assert result['session_only'] and 'model' not in result
    assert client.get('/api/models').status_code == 404
    ident = result['analysis_id']
    with patch('backend.forecasting.fit_regression', side_effect=AssertionError('Un forecast réutilise la session')):
        for cap in result['capabilities']:
            response = client.post(f'/api/analyses/{ident}/forecast', json={'horizon': cap['id']})
            assert response.status_code == (200 if cap['enabled'] else 409)
            if cap['enabled']:
                future = response.json()
                assert all(p['target'] > future['origin'] and 'actual' not in p for p in future['predictions'])
                assert len(future['predictions']) == cap['steps']
                factor = 1000 if cap['resolution'] == 'hour' else 1
                assert np.isclose(future['total_kwh'], sum(p['predicted'] for p in future['predictions'])/factor)
    assert client.get(f'/api/analyses/{ident}/export?kind=historical').status_code == 200
    jobs.clear(); analyses.clear()
    assert client.post(f'/api/analyses/{ident}/forecast', json={'horizon': '1h'}).status_code == 404


def test_insufficient_history_is_explicit():
    result = train(sample(2).to_csv(index=False).encode())
    assert all(not c['enabled'] for c in result['capabilities'])
    assert all(c['reason_code'] == 'insufficient_history' for c in result['capabilities'])
    assert all(not c['preview_available'] for c in result['capabilities'])
    assert client.post(f"/api/analyses/{result['analysis_id']}/forecast", json={'horizon': '1h', 'exploratory': True}).status_code == 409


def test_house_csv_can_show_an_explicit_exploratory_future():
    from pathlib import Path
    raw = (Path(__file__).resolve().parents[1] / 'data/examples/horaires/simulations/maison_simulee_10_jours_horaire.csv').read_bytes()
    result = train(raw)
    capability = next(c for c in result['capabilities'] if c['id'] == '1h')
    endpoint = f"/api/analyses/{result['analysis_id']}/forecast"
    assert capability['enabled'] or capability['preview_available']
    future = client.post(endpoint, json={'horizon': '1h', 'exploratory': not capability['enabled']})
    assert future.status_code == 200
    value = future.json()
    assert value['quality'] == ('evaluated' if capability['enabled'] else 'exploratory')
    assert len(value['predictions']) == 1 and len(value['history']) == 24
    assert value['predictions'][0]['target'] > result['summary']['end']
    assert 'actual' not in value['predictions'][0]
    assert client.post(endpoint, json={'horizon': '1y', 'exploratory': True}).status_code == 409


@pytest.mark.parametrize('horizon,days', [('1h', 20), ('24h', 40), ('7d', 80), ('30d', 275), ('1y', 2195)])
def test_horizons_on_isolated_synthetic_history(horizon, days, monkeypatch):
    selected = policies()[horizon]
    monkeypatch.setattr('backend.forecasting.policies', lambda: {horizon: selected})
    frame = sample(days)
    caps, bundles = evaluate_horizons(frame)
    cap = caps[0]
    assert len(cap['evaluation']['folds']) == selected['folds']
    for fold in cap['evaluation']['folds']:
        assert fold['train_end'] < fold['test_start']
    for a, b in zip(cap['evaluation']['folds'], cap['evaluation']['folds'][1:]):
        assert a['test_end'] < b['test_start']
    if not cap['enabled']:
        assert cap['evaluation']['metrics']['regression']['rmse'] > cap['evaluation']['metrics']['baseline']['rmse']
        with pytest.raises(ValueError):
            forecast_session({'data': frame, 'future_models': bundles, 'capabilities': caps}, horizon)
        return
    future = forecast_session({'data': frame, 'future_models': bundles, 'capabilities': caps}, horizon)
    assert len(future['predictions']) == selected['steps']
    duration = pd.Timedelta(days=selected['steps']) if selected['resolution'] == 'day' else pd.Timedelta(hours=selected['steps'])
    assert pd.Timestamp(future['predictions'][-1]['target']) == frame.date.iloc[-1]+duration


def test_direct_forecast_uses_recent_values_without_artificial_join():
    frame = sample(40)
    policy = policies()['24h']
    bundle = train_direct(frame, policy)
    dates = pd.date_range(frame.date.iloc[-1], periods=25, freq='h')[1:]
    original = direct_prediction(bundle, frame, dates, policy)
    shock = frame.copy()
    shock.loc[shock.index[-1], 'Appliances'] += 300
    changed = direct_prediction(bundle, shock, dates, policy)
    assert not np.isclose(original[0], changed[0])
    assert not np.isclose(changed[0], shock.Appliances.iloc[-1])
    altered = frame.copy(); altered.loc[501:, 'Appliances'] += 5000
    pd.testing.assert_frame_equal(lag_features(frame).iloc[:501], lag_features(altered).iloc[:501])


def test_daily_blocks_and_french_columns():
    frame = sample(10).iloc[38:]
    blocks = daily_blocks(frame)
    assert blocks.date.iloc[-1] == frame.date.iloc[-1]
    assert np.isclose(blocks.Appliances.sum(), frame.Appliances.iloc[len(frame)%24:].sum()/1000)
    french = frame.rename(columns={'date': 'date_heure', 'Appliances': 'consommation_appareils_wh'}).copy()
    french['eclairage_wh'] = 5
    french['temperature_cuisine_c'] = 20
    french['humidite_cuisine_pct'] = 50
    french['origine_donnees'] = 'simulation'
    normalized = normalize(french.to_csv(index=False).encode(), {})
    assert {'date', 'Appliances', 'lights', 'T1', 'RH_1'} <= set(normalized.columns)
    assert inspect(french.to_csv(index=False).encode())['source'] == 'simulation'


@pytest.mark.parametrize('method', ['single', 'complete', 'average', 'ward'])
def test_pca_centers_hierarchy_cut_and_correlation(method):
    frame = sample(12)
    value = run_clustering(frame, algorithm='hierarchy', k=3, method=method)
    assert len(value['groups']) == 3 and len(value['comparisons']) == 4
    labels = np.array([a['cluster'] for a in value['assignments']])
    points = np.array([[p['x'], p['y']] for p in value['projection']['points']])
    for center in value['projection']['centers']:
        assert np.allclose([center['x'], center['y']], points[labels == center['cluster']].mean(axis=0))
    for candidate in value['comparisons']:
        layout = candidate['dendrogram']
        assert 0 <= layout['cut_height'] <= layout['max_height']
    if value['dendrogram']['cut_exact']:
        assert len(np.unique(cut_tree(np.array(value['tree']), height=value['dendrogram']['cut_height']))) == 3
    correlation = value['correlation']['matrix']
    assert len(correlation) == 4 and np.allclose(correlation, np.array(correlation).T)


def test_interactive_clustering_does_not_refit_the_regression():
    result = train(sample(10).to_csv(index=False).encode())
    ident = result['analysis_id']
    before = analyses[ident]['historical_model']['linear'].coef_.copy()
    with patch('backend.regression.fit_regression', side_effect=AssertionError('Clustering indépendant')):
        for init in ('random', 'k-means++'):
            response = client.post(f'/api/analyses/{ident}/clustering', json={'k': 3, 'init': init, 'n_init': 3})
            assert response.status_code == 200
    assert np.allclose(before, analyses[ident]['historical_model']['linear'].coef_)
    assert client.get(f'/api/analyses/{ident}/export?kind=clustering').status_code == 200
    assert client.get(f'/api/analyses/{ident}/export?kind=distances').status_code == 200


def test_generated_csvs_have_provenance_dates_and_compatible_schema():
    import json
    from pathlib import Path
    folder = Path(__file__).resolve().parents[1] / 'data/examples/horaires/simulations'
    manifest = json.loads((folder / 'manifest.json').read_text(encoding='utf-8'))
    assert len(manifest['files']) == 5 and manifest['scientific_results'] is False
    for item in manifest['files']:
        raw = (folder / item['filename']).read_bytes()
        normalized = normalize(raw, {})
        assert len(normalized) == item['rows']
        assert item['bytes'] <= 20*1024*1024
        assert normalized.origine_donnees.eq('simulation').all()
        assert str(normalized.date.iloc[0]) == item['start'] and str(normalized.date.iloc[-1]) == item['end']
    assert client.get('/api/examples').status_code == 200
    assert client.get('/api/examples/maison_simulee_10_jours_horaire.csv').status_code == 200
    assert client.get('/api/examples/../../config.json').status_code == 404
