# Smart Energy AI — étude horaire

Source : UCI Appliances Energy Prediction. Le CSV horaire est obtenu en sommant les six mesures de dix minutes de chaque heure complète. SHA-256 : `531ba8cb7a38a63559c479a19d31a74f0489e0a72902e6193f23e81516eb88d7`.

Le fichier contient 3289 mesures horaires, du 2016-01-11 18:00:00 au 2016-05-27 18:00:00. L'énergie est en Wh par heure ; la date marque la fin de l'intervalle.

Les données sont séparées dans l’ordre chronologique : apprentissage, calibration, puis test. Les transformations et le modèle du test sont ajustés sur l’apprentissage seul. Les estimations futures utilisent un modèle réajusté sur les données connues.

## Régression sur le test

La régression linéaire estime la consommation à partir des mesures antérieures et de variables calendaires. Elle ajuste ses coefficients en minimisant la somme des erreurs au carré sur la période d’apprentissage. La RMSE et la MAE mesurent les erreurs du test en Wh ; le R² compare les prédictions à une référence constante.

La régression linéaire a une RMSE de 341,99 Wh, une MAE de 196,68 Wh et un R² de 0,37. La persistance a une RMSE de 386,01 Wh.

La bande d’incertitude descriptive couvre 0,90 du segment de calibration et 0,91 du test. Elle est calculée à partir des résidus calibrés et ne garantit pas une couverture future.

La descente de gradient pédagogique ajuste progressivement les coefficients pour réduire le coût quadratique. Elle converge en 6244 itérations. L'écart maximal avec scikit-learn sur le test est de 0.00003376 Wh.

![Prédictions horaires sur le test](../outputs/horaire/figures/H01_test.png)

![Convergence du coût](../outputs/horaire/figures/H02_cout.png)

## Prévisions futures

RMSE historique : 3,98 kWh / 24 h pour la régression, 4,06 kWh / 24 h pour les valeurs de la semaine précédente. La régression est au moins aussi précise sur ces essais.

Les 7 estimations de 24 h commencent après 2016-05-27 18:00:00 et totalisent 98,59 kWh. Prévision évaluée sur des périodes historiques ; aucune mesure future réelle n'est utilisée.

## Regroupement des journées

K-means regroupe les journées proches en alternant l’affectation au centre le plus proche et le recalcul des centres. Il retient 2 groupes et une silhouette de 0,26. Les profils représentent 24 énergies horaires pour chaque journée complète. L’ACP permet de les visualiser en deux dimensions ; les croix indiquent les centres projetés.

La stabilité des partitions a été calculée avec plusieurs réinitialisations K-means; les détails ARI sont disponibles dans resultats.json.

![Groupes des journées](../outputs/horaire/figures/H03_groupes.png)

La classification ascendante hiérarchique fusionne progressivement les profils les plus proches. Le dendrogramme indique la hauteur de chaque fusion ; Ward choisit les fusions limitant l’augmentation de la dispersion. Ward a un CPCC de 0,50 et un ARI de 0,72 par rapport à K-means, pour le même nombre de groupes. Les quatre liaisons sont calculées sur les mêmes profils.

![Dendrogramme Ward](../outputs/horaire/figures/H04_cah.png)

## Limites

Ces résultats concernent un seul logement et la période disponible. Les valeurs futures et les changements d’usage restent incertains. Les groupes ne sont pas des catégories métier validées.

Source : Candanedo (2017), UCI Appliances Energy Prediction, DOI 10.24432/C5VC8G, CC BY 4.0.

Reproduction : `python backend/prepare_hourly_examples.py`, puis `python backend/run_hourly_study.py`.

## Utilisation de la plateforme

La page de prévision affiche les mesures du test, les estimations correspondantes et la suite prévue. La barre horizontale permet de parcourir les dates.

![Écran de prévision](../outputs/horaire/captures/previsions.png)

La page des journées présente les groupes calculés à partir des profils horaires.

![Écran des groupes](../outputs/horaire/captures/groupes.png)
