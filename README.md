# Smart Energy AI — version horaire

Projet académique de prévision et d'analyse de la consommation électrique. Chaque mesure représente l'énergie consommée pendant une heure en Wh. Les dates indiquent la fin de cette heure.

Étudiants : Zakariae Belarbi, alalgui abdoullah et kabli souhail.

## Installer sous Windows

Installer Python 3.12 et Node.js 22.12 ou plus récent. Extraire le ZIP, ouvrir PowerShell dans le dossier extrait et installer les dépendances :

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-lock.txt -r backend/requirements.txt
cd frontend
npm.cmd ci
cd ..
```

## Démarrer la plateforme

Dans un premier terminal ouvert à la racine :

```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Dans un second terminal ouvert à la racine :

```powershell
cd frontend
npm.cmd run dev
```

Ouvrir l'adresse indiquée, généralement http://127.0.0.1:5173. Garder les deux terminaux ouverts. Dans **Importer**, cliquer sur **Utiliser UCI** ou choisir un des CSV horaires. Après analyse, **Prévisions** montre les mesures du test, les prédictions du test et les estimations futures. La barre horizontale sous le graphique permet de parcourir la période. **Journées** permet de comparer les groupes K-means et les dendrogrammes CAH.

Les prévisions de la prochaine heure et des prochaines 24 heures sont horaires. Pour les durées de 7 jours et plus, le modèle et le graphique utilisent des sommes par blocs de 24 heures : ils ne fournissent pas une estimation pour chaque heure de ces horizons.

## Format d'un CSV

Un fichier doit contenir une date sur une heure entière et une énergie en Wh pour l'heure achevée. Par exemple, `2024-01-01 01:00:00` représente l'intervalle 00:00–01:00. Une mesure est requise chaque heure, sans trou, doublon, énergie négative ni valeur manquante. Les colonnes françaises `date_heure` et `energie_consommee_wh` sont reconnues automatiquement. Les températures et humidités locales sont facultatives. Les fichiers à dix minutes doivent être convertis avant l'import ; ils ne sont pas interprétés comme des fichiers horaires.

## Reproduire l'étude

La source de référence est le jeu réel [UCI Appliances Energy Prediction](https://archive.ics.uci.edu/dataset/374/appliances-energy-prediction), licence CC BY 4.0. Les exemples horaires de `data/examples/horaires/` sont obtenus en sommant les six intervalles de dix minutes de chaque heure complète. Leurs manifestes conservent les empreintes, le détail de la conversion et les mesures écartées aux bornes. Les exemples simulés sont séparés et marqués comme tels.

```powershell
.\.venv\Scripts\python.exe backend/prepare_hourly_examples.py
.\.venv\Scripts\python.exe backend/run_hourly_study.py
```

Le rapport en texte éditable est [reports/rapport_horaire.md](reports/rapport_horaire.md). Les résultats, prédictions et figures calculés sont dans `outputs/horaire/`. Les données originales sont conservées pour vérifier la conversion. Le projet ne génère pas de PDF dans cette version.

## Tests

```powershell
.\.venv\Scripts\python.exe -m pytest backend -q
cd frontend
npm.cmd test
npm.cmd run build
```

Le test est chronologique ; les prévisions futures commencent après la dernière date du CSV, même si celle-ci est ancienne. Le modèle destiné à la plateforme est réajusté pour chaque import et reste uniquement en mémoire pendant la session. Pour les détails méthodologiques et les limites, lire [MASTER_SPEC.md](MASTER_SPEC.md).
