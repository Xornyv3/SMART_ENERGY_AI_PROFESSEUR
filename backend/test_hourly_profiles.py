"""Vérifie le découpage des journées horaires en fin d'intervalle."""
import numpy as np
import pandas as pd
from backend.hourly_profiles import daily_profiles


def test_daily_profiles_use_24_complete_hourly_intervals():
    dates = pd.date_range('2024-01-01 01:00', periods=48, freq='h')
    frame = pd.DataFrame({'date': dates, 'Appliances': np.arange(1., 49.)})
    profiles, incomplete = daily_profiles(frame)
    assert list(profiles.index) == [pd.Timestamp('2024-01-01'), pd.Timestamp('2024-01-02')]
    np.testing.assert_array_equal(profiles.iloc[0], np.arange(1., 25.))
    np.testing.assert_array_equal(profiles.iloc[1], np.arange(25., 49.))
    assert incomplete.empty


def test_incomplete_boundary_day_is_excluded():
    dates = pd.date_range('2024-01-01 13:00', periods=36, freq='h')
    frame = pd.DataFrame({'date': dates, 'Appliances': np.ones(36)})
    profiles, incomplete = daily_profiles(frame)
    assert len(profiles) == 1
    assert profiles.index[0] == pd.Timestamp('2024-01-02')
    assert profiles.iloc[0].sum() == 24
    assert list(incomplete) == [12]
