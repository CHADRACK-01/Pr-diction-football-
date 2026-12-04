"""Backtest chronologique d'une stratégie de pari à mise fixe."""
import math
from collections.abc import Mapping, Sequence

ISSUES = ("H", "D", "A")


def _vecteur_valide(valeurs, *, probabilites=False):
    if not isinstance(valeurs, Sequence) or isinstance(valeurs, str | bytes) or len(valeurs) != 3:
        return False
    try:
        nombres = [float(valeur) for valeur in valeurs]
    except (TypeError, ValueError, OverflowError):
        return False
    if not all(math.isfinite(valeur) for valeur in nombres):
        return False
    if probabilites:
        return all(0.0 <= valeur <= 1.0 for valeur in nombres) and math.isclose(
            sum(nombres), 1.0, rel_tol=1e-6, abs_tol=1e-6
        )
    return all(valeur > 1.0 for valeur in nombres)


def _match_valide(match):
    if not isinstance(match, Mapping):
        return None
    probabilites = match.get("p")
    cotes = match.get("cotes")
    issue = match.get("issue")
    if issue not in ISSUES or not _vecteur_valide(probabilites, probabilites=True):
        return None
    if not _vecteur_valide(cotes):
        return None
    return [float(value) for value in probabilites], [float(value) for value in cotes], issue


def backtest(matchs, seuil_avantage=0.05):
    """Retourne les métriques du backtest en ignorant les lignes mal formées."""
    try:
        seuil_avantage = float(seuil_avantage)
    except (TypeError, ValueError, OverflowError):
        raise ValueError("seuil_avantage doit être un nombre fini positif") from None
    if not math.isfinite(seuil_avantage) or seuil_avantage < 0:
        raise ValueError("seuil_avantage doit être un nombre fini positif")

    paris = 0
    gagnants = 0
    mise_totale = 0.0
    gain_total = 0.0
    matchs_utiles = 0
    brier_modele = 0.0
    brier_marche = 0.0

    for match in matchs:
        valide = _match_valide(match)
        if valide is None:
            continue
        probabilites, cotes, issue = valide
        matchs_utiles += 1
        somme_inv = sum(1 / cote for cote in cotes)
        marche = [(1 / cote) / somme_inv for cote in cotes]
        onehot = [1.0 if resultat == issue else 0.0 for resultat in ISSUES]
        brier_modele += sum((probabilites[i] - onehot[i]) ** 2 for i in range(3))
        brier_marche += sum((marche[i] - onehot[i]) ** 2 for i in range(3))

        avantages = [probabilites[i] * cotes[i] - 1.0 for i in range(3)]
        meilleur = max(range(3), key=lambda i: avantages[i])
        if avantages[meilleur] <= seuil_avantage:
            continue
        paris += 1
        mise_totale += 1.0
        if ISSUES[meilleur] == issue:
            gagnants += 1
            gain_total += cotes[meilleur]

    roi = (gain_total - mise_totale) / mise_totale if mise_totale else None
    return {
        "matchs_utiles": matchs_utiles,
        "paris": paris,
        "gagnants": gagnants,
        "taux_reussite": gagnants / paris if paris else None,
        "roi": roi,
        "brier_modele": brier_modele / matchs_utiles if matchs_utiles else None,
        "brier_marche": brier_marche / matchs_utiles if matchs_utiles else None,
        "seuil": seuil_avantage,
        "fiable": paris >= 300,
    }


def lire(res):
    """Texte honnête à présenter : jamais un ROI sans son effectif."""
    if res["paris"] == 0:
        return "Aucun pari retenu par la règle : rien à conclure."
    lignes = [
        f"Paris : {res['paris']} sur {res['matchs_utiles']} matchs",
        f"Taux de réussite : {res['taux_reussite'] * 100:.1f} %",
        f"ROI : {res['roi'] * 100:+.1f} % (mise fixe)",
    ]
    if res["brier_modele"] is not None:
        lignes.append(
            f"Brier modèle {res['brier_modele']:.4f} · marché "
            f"{res['brier_marche']:.4f} (plus bas = mieux)"
        )
    if not res["fiable"]:
        lignes.append("⚠️ Moins de 300 paris : résultat trop incertain pour conclure.")
    return "\n".join(lignes)
