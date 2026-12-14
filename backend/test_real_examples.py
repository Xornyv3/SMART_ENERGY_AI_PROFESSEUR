"""Conversions physiques, provenance et séparation des périodes affichées."""
import json
from unittest.mock import patch

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient
from sklearn.linear_model import LinearRegression

from backend.analysis import inspect, normalize
from backend.examples import identify
from backend.main import app
from backend.regression import historical_regression, predict_regression
from backend.test_forecasting import sample
from backend.prepare_hourly_examples import hourly
from src.data import ROOT, chronological_split, sha256


def test_hourly_energy_conserves_six_source_intervals():
    frame = pd.DataFrame({'date_heure': pd.date_range('2020-01-01 00:10', periods=12, freq='10min'),
                          'energie_consommee_wh': np.arange(1., 13.)})
    result = hourly(frame)
    np.testing.assert_allclose(result.energie_consommee_wh, [21, 57])
    assert result.energie_consommee_wh.sum() == frame.energie_consommee_wh.sum()
    assert result.date_heure.tolist() == list(pd.to_datetime(['2020-01-01 01:00', '2020-01-01 02:00']))


def test_hourly_conversion_refuses_disjoint_source():
    frame = pd.DataFrame({'date_heure': pd.date_range('2020-01-01 00:10', periods=12, freq='10min'),
                          'energie_consommee_wh': 10.})
    with pytest.raises(ValueError, match='régulière'):
        hourly(frame.drop(index=4))


def test_no_prediction_is_computed_on_train_and_only_test_is_exported():
    frame = sample(10)
    split = chronological_split(len(frame) - 1)
    with patch('backend.regression.predict_regression', wraps=predict_regression) as predict, \
         patch('src.algorithms.gradient_descent', side_effect=AssertionError('Descente de gradient interdite dans la plateforme')):
        result, model = historical_regression(frame)
    assert isinstance(model['linear'], LinearRegression)
    assert [list(call.args[1].index) for call in predict.call_args_list] == [list(split['calibration']), list(split['test'])]
    assert result['model'] == 'LinearRegression' and result['evaluation_subset'] == 'test'
    expected = frame.date.iloc[split['test'] + 1].astype(str).tolist()
    assert [point['target'] for point in result['predictions']] == expected
    assert result['periods']['train']['target_end'] < result['periods']['test']['origin_start']


def test_real_examples_have_source_hash_units_and_reconciled_totals():
    folder = ROOT / 'data/examples/horaires/reels'
    manifest = json.loads((folder / 'manifest.json').read_text(encoding='utf-8'))
    assert len(manifest['files']) >= 5
    for item in manifest['files']:
        path = folder / item['filename']
        assert sha256(path) == item['sha256']
        raw = path.read_bytes()
        frame = normalize(raw, {})
        assert len(frame) == item['rows']
        assert str(frame.date.iloc[0]) == item['start'] and str(frame.date.iloc[-1]) == item['end']
        assert frame.Appliances.sum() / 1000 == pytest.approx(item['quality']['total_kwh'])
        assert item['quality']['regular_hourly']
        assert item['quality']['conservation_error_wh'] < 1e-6
        assert item['quality']['negative_energy'] == item['quality']['missing_energy'] == 0
        assert identify(raw)['source'] == inspect(raw)['source'] == 'real'
    original = (folder / manifest['files'][0]['filename']).read_bytes()
    assert identify(original + b'\n') is None
    assert inspect(original + b'\n')['source'] == 'import'
    client = TestClient(app)
    examples = client.get('/api/examples').json()
    assert examples[0]['source'] == 'real' and any(e['source'] == 'simulation' for e in examples)
    assert client.get('/api/examples/batiments_reels_horaires.zip').status_code == 200
    assert client.get('/api/examples/manifest.json').status_code == 404
