# Exemples horaires simulés

Chaque ligne décrit l'énergie consommée en Wh pendant une heure. La date H indique la fin de l'heure, avec l'hypothèse que les dates à dix minutes indiquent elles-mêmes des fins d'intervalle.

La consommation et l'éclairage sont les sommes des six intervalles se terminant de H−50 minutes à H. Les températures et humidités, si présentes, sont celles disponibles à H. Les heures incomplètes au début et à la fin du fichier ne sont pas conservées : leur nombre et leur énergie sont indiqués dans le manifeste.

Les fichiers d'origine et leurs empreintes SHA-256 sont indiqués pour chaque exemple dans manifest.json. Aucune valeur n'est interpolée. Les relevés UCI et OPSD sont historiques ; les estimations commencent après la dernière date fournie. Les simulations restent identifiées et ne sont pas des observations réelles.

Reproduction depuis la racine : `.venv\Scripts\python.exe backend/prepare_hourly_examples.py`.
