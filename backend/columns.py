"""Noms français des fichiers importés et libellés affichés."""
import re
import unicodedata

FRENCH = {'date': 'date_heure', 'Appliances': 'consommation_appareils_wh', 'lights': 'eclairage_wh'}
ROOMS = ['cuisine', 'sejour', 'buanderie', 'bureau', 'salle_de_bains', 'exterieur',
         'piece_de_repassage', 'chambre_1', 'chambre_2']
for i, room in enumerate(ROOMS, 1):
    FRENCH[f'T{i}'] = f'temperature_{room}_c'
    FRENCH[f'RH_{i}'] = f'humidite_{room}_pct'
FRENCH.update({'T_out': 'temperature_meteo_c', 'Press_mm_hg': 'pression_mm_hg',
               'RH_out': 'humidite_meteo_pct', 'Windspeed': 'vitesse_vent_ms',
               'Visibility': 'visibilite_km', 'Tdewpoint': 'point_de_rosee_c'})
DISPLAY = {'date': 'Date et heure', 'Appliances': 'Consommation des appareils (Wh)', 'lights': 'Éclairage (Wh)',
           'energie_consommee_wh': 'Énergie consommée (Wh / heure)',
           'batiment': 'Bâtiment', 'origine_donnees': 'Origine des données',
           'rv1': 'Variable aléatoire 1', 'rv2': 'Variable aléatoire 2',
           'hour_sin': 'Heure (sinus)', 'hour_cos': 'Heure (cosinus)',
           'weekday_sin': 'Jour de semaine (sinus)', 'weekday_cos': 'Jour de semaine (cosinus)'}
for i, room in enumerate(ROOMS, 1):
    DISPLAY[f'T{i}'] = 'Température '+room.replace('_', ' ')+' (°C)'
    DISPLAY[f'RH_{i}'] = 'Humidité '+room.replace('_', ' ')+' (%)'
DISPLAY.update({'T_out': 'Température météo (°C)', 'RH_out': 'Humidité météo (%)',
                'Press_mm_hg': 'Pression (mm Hg)', 'Windspeed': 'Vitesse du vent (m/s)',
                'Visibility': 'Visibilité (km)', 'Tdewpoint': 'Point de rosée (°C)'})


def key(value):
    value = unicodedata.normalize('NFKD', str(value)).encode('ascii', 'ignore').decode().lower()
    return re.sub(r'[^a-z0-9]+', '_', value).strip('_')


def automatic_mapping(columns):
    aliases = {'date': ['date', 'datetime', 'timestamp', 'horodatage', 'date_heure'],
               'Appliances': ['appliances', 'energy', 'energy_wh', 'consommation', 'consommation_wh',
                              'consommation_appareils_wh', 'consommation_des_appareils_wh', 'energie_wh', 'energie_consommee_wh']}
    return {target: next((c for c in columns if key(c) in names), '') for target, names in aliases.items()}


def rename_sensors(columns):
    aliases = {key(french): canonical for canonical, french in FRENCH.items() if canonical not in ('date', 'Appliances')}
    return {c: aliases[key(c)] for c in columns if key(c) in aliases}


def label(name):
    return DISPLAY.get(name, str(name).replace('_', ' '))


def column_labels(columns):
    aliases = {key(v): k for k, v in FRENCH.items()}
    return {name: label(aliases.get(key(name), name)) for name in columns}
