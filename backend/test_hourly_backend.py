"""Contrôles de l'import et des prévisions au pas d'une heure."""
import numpy as np
import pandas as pd
import pytest
import time
from fastapi.testclient import TestClient

from backend.analysis import normalize
from backend.forecasting import daily_blocks, evaluate_horizons, forecast_session, lag_features, policies
from backend.main import app
from backend.regression import historical_regression, observed_features
from src.data import chronological_split


def frame(days=10):
    dates = pd.date_range('2024-01-01 01:00', periods=24*days, freq='h')
    hours = dates.hour.to_numpy()
    energy = 500 + 80*np.sin(hours*2*np.pi/24) + 25*np.cos(dates.dayofweek.to_numpy()*2*np.pi/7)
    return pd.DataFrame({'date': dates, 'Appliances': energy})


def wait(client, ident):
    for _ in range(900):
        job = client.get('/api/jobs/' + ident).json()
        if job['status'] in ('completed', 'failed'):
            return job
        time.sleep(.1)
    raise AssertionError('Analyse trop longue')


def test_import_requires_regular_hourly_intervals():
    sample = frame()
    parsed = normalize(sample.to_csv(index=False).encode(), {})
    assert len(parsed) == 240
    assert parsed.date.diff().iloc[1:].eq(pd.Timedelta(hours=1)).all()
    with pytest.raises(ValueError, match='une heure'):
        normalize(sample.drop(index=3).to_csv(index=False).encode(), {})
    wrong = sample.copy()
    wrong['date'] = pd.date_range('2024-01-01', periods=len(wrong), freq='10min')
    with pytest.raises(ValueError, match='une heure'):
        normalize(wrong.to_csv(index=False).encode(), {})
    wrong['date'] = pd.date_range('2024-01-01 00:30', periods=len(wrong), freq='h')
    with pytest.raises(ValueError, match='heure entière'):
        normalize(wrong.to_csv(index=False).encode(), {})


def test_one_step_test_uses_hourly_origins_and_train_only_scaling():
    sample = frame()
    result, model = historical_regression(sample)
    assert result['uncertainty']['level'] == 0.90
    assert 0 <= result['uncertainty']['calibration_coverage'] <= 1
    assert 0 <= result['uncertainty']['test_interval_coverage'] <= 1
    assert result['alert_metrics']['precision'] is None
    assert result['alert_metrics']['recall'] is None
    assert 'étiquette externe' in result['alert_metrics']['note']
    ids = chronological_split(len(sample)-1)
    np.testing.assert_allclose(model['x_scaler'].mean_, observed_features(sample, False).iloc[ids['train']].mean())
    assert result['periods']['train']['target_end'] < result['periods']['test']['origin_start']
    assert len(result['predictions']) == len(ids['test'])
    for row in result['predictions']:
        assert pd.Timestamp(row['target']) - pd.Timestamp(row['origin']) == pd.Timedelta(hours=1)
    assert result['predictions'][0]['target'] == str(sample.date.iloc[ids['test'][0]+1])


def test_future_hour_and_daily_energy_use_only_known_intervals(monkeypatch):
    sample = frame(90)
    selected = {k: policies()[k] for k in ('1h', '24h', '7d')}
    monkeypatch.setattr('backend.forecasting.policies', lambda: selected)
    caps, bundles = evaluate_horizons(sample)
    for capability in caps:
        assert capability['enabled'] or capability['preview_available'], capability
        result = forecast_session({'data': sample, 'future_models': bundles, 'capabilities': caps},
                                  capability['id'], exploratory=True)
        assert len(result['predictions']) == capability['steps']
        first = pd.Timestamp(result['predictions'][0]['target'])
        increment = pd.Timedelta(days=1) if capability['resolution'] == 'day' else pd.Timedelta(hours=1)
        assert first == sample.date.iloc[-1] + increment
        assert all('actual' not in item for item in result['predictions'])
        divisor = 1000 if capability['resolution'] == 'hour' else 1
        assert result['total_kwh'] == pytest.approx(sum(item['predicted'] for item in result['predictions'])/divisor)
        for fold in capability['evaluation']['folds']:
            assert fold['train_end'] < fold['test_start']
    blocks = daily_blocks(sample.iloc[3:])
    retained = sample.iloc[3 + (len(sample)-3) % 24:]
    assert blocks.Appliances.sum() == pytest.approx(retained.Appliances.sum()/1000)
    changed = sample.copy()
    changed.loc[401:, 'Appliances'] += 5000
    pd.testing.assert_frame_equal(lag_features(sample).iloc[:401], lag_features(changed).iloc[:401])


def test_api_on_hourly_csv_and_forecast():
    raw = frame(10).to_csv(index=False).encode()
    with TestClient(app) as client:
        response = client.post('/api/jobs', files={'file': ('releves.csv', raw, 'text/csv')})
        assert response.status_code == 200
        result = wait(client, response.json()['id'])
        assert result['status'] == 'completed', result
        analysis = result['result']
        cap = next(c for c in analysis['capabilities'] if c['id'] == '1h')
        assert cap['enabled'] or cap['preview_available']
        forecast = client.post(f"/api/analyses/{analysis['analysis_id']}/forecast", json={'horizon': '1h', 'exploratory': True})
        assert forecast.status_code == 200
        assert pd.Timestamp(forecast.json()['predictions'][0]['target']) == pd.Timestamp(analysis['summary']['end']) + pd.Timedelta(hours=1)
        assert forecast.json()['unit'] == 'Wh / h'
        assert len(analysis['forecast']['predictions']) == analysis['forecast']['test_rows']
