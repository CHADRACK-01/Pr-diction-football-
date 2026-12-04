# Lire les statistiques

La **précision** (accuracy) est la proportion de prédictions correctes sur un échantillon donné. Elle peut masquer un déséquilibre entre les catégories et ne mesure pas à elle seule la qualité d'une probabilité annoncée. La **précision positive** (precision) indique quelle part des cas prédits positifs était effectivement positive. Le **rappel** (recall) indique quelle part des cas positifs réels a été détectée.

La taille de l'échantillon compte : des taux calculés sur peu d'observations sont instables. Les mesures portent sur des observations passées et ne garantissent ni l'issue d'un match ni un gain futur. `core.education.editorial.expliquer_statistiques()` explique les clés `accuracy`, `precision`, `recall` et `echantillon`, sans interpréter de clés inconnues.

Hypothèse : les valeurs de taux sont acceptées en fraction de 0 à 1 ou en pourcentage de 0 à 100; le compte d'échantillon est un entier non négatif.
