"""Contrôles des conversions horaires sur exemples synthétiques et sources réelles."""
import hashlib
import json

import numpy as np
import pandas as pd
import pytest

from backend.prepare_hourly_examples import ROOT, hourly


def sample():
    dates = pd.date_range('2024-01-01 00:00', periods=14, freq='10min')
    return pd.DataFrame({'date_heure': dates, 'energie_consommee_wh': np.arange(14, dtype=float),
                         'eclairage_wh': np.ones(14), 'temperature_cuisine_c': np.arange(14) + 10.0})


def test_six_consecutive_energies_use_end_of_interval_and_sensor_at_end():
    result = hourly(sample())
    assert result.date_heure.tolist() == list(pd.to_datetime(['2024-01-01 01:00', '2024-01-01 02:00']))
    assert result.energie_consommee_wh.tolist() == [sum(range(1, 7)), sum(range(7, 13))]
    assert result.eclairage_wh.tolist() == [6, 6]
    assert result.temperature_cuisine_c.tolist() == [16, 22]
    changed = sample()
    changed.loc[7:, 'temperature_cuisine_c'] = 9999
    assert hourly(changed).temperature_cuisine_c.iloc[0] == result.temperature_cuisine_c.iloc[0]


def test_missing_end_sensor_is_not_replaced_by_earlier_value():
    source = sample()
    source.loc[6, 'temperature_cuisine_c'] = np.nan
    assert pd.isna(hourly(source).temperature_cuisine_c.iloc[0])


@pytest.mark.parametrize('condition', ['gap', 'duplicate', 'negative', 'missing'])
def test_invalid_source_cannot_be_silently_aggregated(condition):
    source = sample()
    if condition == 'gap':
        source = source.drop(index=5)
    elif condition == 'duplicate':
        source.loc[5, 'date_heure'] = source.loc[4, 'date_heure']
    elif condition == 'negative':
        source.loc[5, 'energie_consommee_wh'] = -1
    else:
        source.loc[5, 'energie_consommee_wh'] = np.nan
    with pytest.raises(ValueError):
        hourly(source)


@pytest.mark.parametrize('category,expected', [('reels', 6), ('simulations', 5)])
def test_hourly_files_reconcile_with_source_and_provenance(category, expected):
    folder = ROOT / 'data/examples/horaires' / category
    manifest = json.loads((folder / 'manifest.json').read_text(encoding='utf-8'))
    assert manifest['frequency_minutes'] == 60
    assert len(manifest['files']) == expected
    for item in manifest['files']:
        path = folder / item['filename']
        raw = path.read_bytes()
        source_path = ROOT / item['source_csv']
        assert hashlib.sha256(raw).hexdigest() == item['sha256']
        assert hashlib.sha256(source_path.read_bytes()).hexdigest() == item['source_csv_sha256']
        result = pd.read_csv(path, parse_dates=['date_heure'])
        source = pd.read_csv(source_path, parse_dates=['date_heure'])
        expected_result = hourly(source)
        pd.testing.assert_frame_equal(result, expected_result, check_exact=False, rtol=1e-12, atol=1e-8)
        assert result.date_heure.diff().iloc[1:].eq(pd.Timedelta(hours=1)).all()
        assert result.date_heure.dt.minute.eq(0).all()
        assert len(result) == item['rows']
        assert item['unit'] == 'Wh / heure'
        assert item['quality']['source_rows_retained'] == 6 * len(result)
        assert item['quality']['source_rows_discarded'] == len(source) - 6 * len(result)
        assert item['quality']['conservation_error_wh'] < 1e-5

