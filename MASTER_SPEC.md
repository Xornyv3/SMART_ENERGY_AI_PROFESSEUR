# Smart Energy AI — spécification horaire

## Problème

À partir de mesures électriques et de capteurs disponibles à la fin de l'heure H, estimer l'énergie consommée pendant l'heure suivante et regrouper les journées dont les profils de 24 heures se ressemblent. La plateforme ajuste ses modèles pour chaque CSV importé et ne sauvegarde pas de modèle entre les sessions.

## Données et unités

La source de référence est UCI Appliances Energy Prediction, Candanedo (2017), DOI 10.24432/C5VC8G, CC BY 4.0. Le fichier original fournit des mesures toutes les dix minutes. Nous supposons que ses dates représentent la fin des intervalles : l'énergie de l'heure terminée en H est la somme des valeurs datées de H−50 min à H. Cette convention doit être confirmée avant un usage opérationnel. Les heures incomplètes aux bornes sont exclues et documentées, sans interpolation. L'éclairage est aussi sommé ; températures et humidités sont relevées à H. L'énergie est en Wh par heure, pas en W.

Les exemples réels OPSD et les simulations de test sont convertis de la même manière. Un compteur d'import du réseau ne mesure pas forcément toute la consommation d'un bâtiment muni d'une production solaire ou d'un stockage. Les fichiers sources, leurs empreintes et les conversions sont documentés dans les manifestes. Les simulations sont explicitement identifiées et ne constituent pas des résultats réels.

## Prévision sans fuite

Le CSV importé doit fournir une date sur une heure entière et une énergie non négative, à pas horaire régulier sans trous ni doublons. La cible d'une ligne est l'énergie à H+1 h ; les entrées utilisent uniquement l'information disponible à H. Avec les capteurs locaux UCI complets, la régression les utilise ; sinon elle utilise l'énergie précédente et le calendrier de H. La météo interpolée et les variables aléatoires ne sont pas utilisées.

Les paires sont séparées chronologiquement en 60 % d'entraînement, 20 % de calibration des alertes et 20 % de test. Une paire est purgée à chaque frontière. Les transformations et la régression d'évaluation sont ajustées uniquement sur le train. Les courbes du test ne contiennent aucune prédiction du train. Pour prévoir après le fichier, un modèle distinct est réajusté sur les observations connues.

La plateforme utilise `LinearRegression` de scikit-learn. L'étude horaire compare ses prédictions à une descente de gradient pédagogique sur les mêmes entrées standardisées. La fonction coût est J = somme((prédiction − cible)²)/(2n). La référence à une heure est la persistance de la dernière mesure. RMSE et MAE sont en Wh/h ; R² = 1 − somme des erreurs au carré / somme des écarts à la moyenne au carré.

Pour 24 heures, une régression directe multi-sortie utilise les retards et moyennes observés jusqu'à l'origine. Pour 7 et 30 jours, chaque point représente une énergie en kWh d'un bloc de 24 mesures horaires, ancré à la fin du CSV ; le modèle utilise le jour de la semaine. La courbe ne représente pas les pics de chaque heure.

 Les horizons sont évalués sur des fenêtres historiques successives sans chevauchement et comparés à la persistance ou à la répétition de la semaine précédente. Une estimation calculable mais moins précise que sa référence est signalée comme exploratoire. L'historique insuffisant et les énergies négatives ou non finies sont bloquants. Les fenêtres d'évaluation ne constituent pas un nouveau test final indépendant.

## Regroupement

Une journée calendaire complète contient 24 mesures, de 01:00 à 00:00 le lendemain, la date désignant la fin d'heure. Les 24 énergies horaires forment un profil, standardisé avant K-means et la CAH. Le module est descriptif et séparé de la régression. K-means utilise une graine fixée et plusieurs initialisations ; le choix automatique de K maximise la silhouette sur la grille. Les centroïdes, distances et groupes sont calculés sur les profils. L'ACP est une projection de visualisation, pas une nouvelle partition.

Les liaisons CAH Single, Complete, Average et Ward utilisent les mêmes profils. Le CPCC mesure la fidélité des distances de l'arbre ; l'ARI compare les partitions. Les couleurs et numéros ne constituent pas des catégories métier validées.

## Reproductibilité

`backend/prepare_hourly_examples.py` construit les CSV horaires depuis les fichiers source vérifiés. `backend/run_hourly_study.py` génère `outputs/horaire/resultats.json`, les prédictions du test, les prévisions disponibles, les figures H01–H04 et `reports/rapport_horaire.md`. Les calculs du rapport et de la plateforme utilisent les mêmes fonctions. Les données synthétiques sont réservées aux tests et identifiées comme telles. Les résultats historiques de l'ancienne étude à dix minutes restent dans le dossier de travail, hors de la remise horaire ; ils ne sont pas les résultats de la version courante.
