"""Profils journaliers à partir d'énergies horaires horodatées en fin d'intervalle."""
import pandas as pd


def daily_profiles(df):
    # Une mesure à 01:00 décrit l'intervalle 00:00–01:00 du même jour.
    indexed = df.set_index(df.date - pd.Timedelta(hours=1))['Appliances']
    counts = indexed.resample('D').count()
    complete = counts[counts == 24].index
    rows = [indexed.loc[day:day + pd.Timedelta(hours=23)].to_numpy() for day in complete]
    profiles = pd.DataFrame(rows, index=complete, columns=[f'h{hour:02d}' for hour in range(24)])
    profiles.index.name = 'date'
    return profiles, counts[counts != 24].rename('observations')
