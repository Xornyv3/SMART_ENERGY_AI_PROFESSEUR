# Exemples issus de mesures réelles

Aucune série simulée n’est incluse. Tous les CSV sont au pas de dix minutes, en Wh par intervalle.

UCI mesure les appareils d’un logement. Les autres compteurs mesurent l’import du réseau de bâtiments distincts : ils ne sont pas équivalents à la consommation totale avec du solaire ou des batteries.

Les valeurs manquantes, interpolations déclarées et reculs de compteur OPSD sont exclus avant de sélectionner une seule séquence continue. Les périodes séparées ne sont jamais recollées. Les pics mesurés ne sont pas supprimés pour embellir une courbe.

Les dates OPSD sont en UTC, sans conversion en heure locale ; le calendrier du modèle suit cette convention. Les dates UCI ont un fuseau non documenté. Les fichiers historiques prévoient après leur dernière date, pas après la date actuelle.

| Fichier | Bâtiment | Période | Lignes | Source |
| --- | --- | --- | ---: | --- |
| logement_uci_reel.csv | Logement — appareils (UCI) | 2016-01-11 17:00:00 → 2016-05-27 18:00:00 | 19735 | [UCI Appliances](https://archive.ics.uci.edu/dataset/374/appliances-energy-prediction) |
| entrepot_opsd_reel.csv | Entrepôt — import réseau | 2016-07-13 09:10:00 → 2016-07-27 09:00:00 | 2016 | [OPSD / CoSSMic](https://data.open-power-system-data.org/household_data/2020-04-15/) |
| atelier_opsd_reel.csv | Atelier — import réseau | 2016-02-22 02:20:00 → 2016-04-18 02:10:00 | 8064 | [OPSD / CoSSMic](https://data.open-power-system-data.org/household_data/2020-04-15/) |
| institut_opsd_reel.csv | Institut de recherche — import réseau | 2016-02-11 09:40:00 → 2016-06-10 09:30:00 | 17280 | [OPSD / CoSSMic](https://data.open-power-system-data.org/household_data/2020-04-15/) |
| ecole_opsd_reelle.csv | École — import réseau | 2016-09-17 13:00:00 → 2016-10-05 07:50:00 | 2562 | [OPSD / CoSSMic](https://data.open-power-system-data.org/household_data/2020-04-15/) |
| logement_opsd_reel.csv | Logement — import réseau | 2016-06-03 11:40:00 → 2017-06-03 11:30:00 | 52560 | [OPSD / CoSSMic](https://data.open-power-system-data.org/household_data/2020-04-15/) |

Licence : CC BY 4.0. Attribution UCI : Candanedo, L. (2017), Appliances Energy Prediction, DOI 10.24432/C5VC8G.
Attribution OPSD : Open Power System Data (2020), Data Package Household Data, version 2020-04-15 ; données primaires CoSSMic.

Provenance, méthodes, compteurs, unités, empreintes et plages mesurées : manifest.json. Sources OPSD conservées dans data/raw/opsd/.
Reproduction depuis la racine : `.venv\Scripts\python.exe scripts/prepare_real_csvs.py`. Première acquisition OPSD : environ 150 Mo ; le script réutilise ensuite les sources vérifiées.
