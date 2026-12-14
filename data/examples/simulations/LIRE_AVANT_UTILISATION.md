# Fichiers de test simulés

Ces CSV ne proviennent pas de compteurs réels. Ils servent à tester l’application sur des bâtiments fictifs et des périodes différentes. Les résultats obtenus sur ces fichiers ne mesurent pas la qualité du système sur des bâtiments réels.

Les dates sont des fins d’intervalles de dix minutes. consommation_appareils_wh est l’énergie des appareils de cet intervalle, en Wh. eclairage_wh est une mesure distincte d’éclairage ; les autres colonnes décrivent des températures en °C et des humidités en %. Les noms de pièces sont des capteurs fictifs correspondant au schéma de test de la plateforme. Le fichier Clinique contient uniquement l’énergie et les informations de provenance pour rester sous 20 Mo.

Chaque fichier porte une colonne origine_donnees=simulation et un nom contenant simule. Les paramètres et les graines sont dans manifest.json. Le générateur utilise des horaires d’activité, des cycles journaliers/annuels, un bruit autocorrélé et de rares événements simulés. Les niveaux et rythmes sont des hypothèses de test, pas des statistiques de bâtiments existants. Le script scripts/generate_building_csvs.py permet de reproduire exactement les fichiers.

Importer un fichier dans la plateforme, puis cliquer sur Analyser le fichier. Les durées futures restent soumises à la vérification chronologique du fichier : un historique long n’assure pas à lui seul une bonne prévision.
