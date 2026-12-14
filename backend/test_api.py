"""Tests API : les données synthétiques ne constituent pas des résultats du projet."""
import io
import time
import json
from pathlib import Path
import numpy as np
import pandas as pd
from fastapi.testclient import TestClient
from backend.main import app
from backend.columns import label

client = TestClient(app)


def dataset(n=24*6):
    time_index = pd.date_range('2024-01-01 01:00', periods=n, freq='h')
    sample = pd.DataFrame({'instant': time_index, 'energie': 80 + 10*np.sin(np.arange(n)/17) + np.arange(n)//24})
    return sample.to_csv(index=False).encode()


def wait(ident):
    for _ in range(900):
        data = client.get('/api/jobs/' + ident).json()
        if data['status'] in ('completed', 'failed'): return data
        time.sleep(.1)
    raise AssertionError('Analyse trop longue')


def test_import_and_full_analysis():
    raw = dataset()
    inspected = client.post('/api/inspect', files={'file': ('mesures.csv', raw, 'text/csv')})
    assert inspected.status_code == 200
    assert inspected.json()['rows'] == 144
    job = client.post('/api/jobs', files={'file': ('mesures.csv', raw, 'text/csv')},
                      data={'mapping': '{"date":"instant","Appliances":"energie"}'})
    assert job.status_code == 200
    data = wait(job.json()['id'])
    assert data['status'] == 'completed', data
    r = data['result']
    assert r['summary']['complete_days'] == 6
    assert r['forecast']['test_rows'] > 0
    assert len(r['hierarchy']['methods']) == 4
    assert sum(group['days'] for group in r['clustering']['groups']) == 6
    assert np.isclose(r['forecast']['predictions'][0]['actual'] - r['forecast']['predictions'][0]['predicted'],
                      r['forecast']['predictions'][0]['residual'])
    # Les coefficients affichés doivent reconstruire la prévision en unités d'origine.
    p = r['forecast']['predictions'][0]
    instant = pd.Timestamp(p['origin'])
    values = {'Appliances': p['persistence'], 'hour_sin': np.sin(2*np.pi*(instant.hour+instant.minute/60)/24),
              'hour_cos': np.cos(2*np.pi*(instant.hour+instant.minute/60)/24),
              'weekday_sin': np.sin(2*np.pi*instant.dayofweek/7),
              'weekday_cos': np.cos(2*np.pi*instant.dayofweek/7)}
    values = {label(k): v for k, v in values.items()}
    reconstructed = r['forecast']['intercept_wh'] + sum(c['coefficient'] * values[c['feature']]
                                                         for c in r['forecast']['coefficients'])
    assert np.isclose(reconstructed, p['predicted'])


def test_invalid_csv_and_missing_mapping():
    assert client.post('/api/inspect', files={'file': ('donnees.pdf', b'x', 'text/plain')}).status_code == 400
    job = client.post('/api/jobs', files={'file': ('x.csv', b'other,value\n1,2', 'text/csv')})
    data = wait(job.json()['id'])
    assert data['status'] == 'failed'
    assert 'colonnes' in data['error']


def test_gap_rejected():
    frame = pd.read_csv(io.BytesIO(dataset())).drop(index=5)
    job = client.post('/api/jobs', files={'file': ('x.csv', frame.to_csv(index=False).encode(), 'text/csv')},
                      data={'mapping': '{"date":"instant","Appliances":"energie"}'})
    data = wait(job.json()['id'])
    assert data['status'] == 'failed' and 'heure' in data['error']


def test_partial_day_is_included_in_consumption():
    raw = dataset(12)
    job = client.post('/api/jobs', files={'file': ('x.csv', raw, 'text/csv')},
                      data={'mapping': '{"date":"instant","Appliances":"energie"}'})
    data = wait(job.json()['id'])
    assert data['status'] == 'completed', data
    result = data['result']
    assert result['consumption'][0]['complete'] is False
    assert result['consumption'][0]['observations'] == 12
    assert np.isclose(result['consumption'][0]['energy_kwh'], result['summary']['total_kwh'])
    assert result['clustering'] is None


def test_uci_example_matches_reference():
    root = Path(__file__).resolve().parents[1]
    from backend.analysis import normalize
    from backend.regression import historical_regression
    from backend.clustering import run_clustering
    raw = (root / 'data/examples/horaires/reels/logement_uci_reel_horaire.csv').read_bytes()
    frame = normalize(raw, {})
    reference, _ = historical_regression(frame)
    clusters = run_clustering(frame)
    study = json.loads((root / 'outputs/horaire/resultats.json').read_text(encoding='utf-8'))
    response = client.post('/api/jobs/example')
    assert response.status_code == 200
    job = wait(response.json()['id'])
    assert job['status'] == 'completed', job
    result = job['result']
    assert np.isclose(result['forecast']['metrics']['rmse'], reference['metrics']['rmse'])
    assert result['forecast']['alert_metrics']['threshold_wh'] == reference['alert_metrics']['threshold_wh']
    assert result['summary']['rows'] == study['summary']['rows']
    for metric, value in study['regression']['metrics'].items():
        assert np.isclose(result['forecast']['metrics'][metric], value)
    assert result['clustering']['k'] == clusters['k']
    assert [g['days'] for g in result['clustering']['groups']] == [g['days'] for g in clusters['groups']]
