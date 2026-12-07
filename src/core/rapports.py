"""Génération de rapports personnels à partir de métriques déjà filtrées."""

from __future__ import annotations

import base64
import io
import math
import re
from collections.abc import Mapping
from typing import Any

from core.utils.logs import log_error

_MOIS_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")


def generer_rapport_mensuel_pdf(mois: str, statistiques: Mapping[str, Any]) -> dict[str, Any]:
    """Produit un PDF d'une page à partir d'agrégats déjà isolés par utilisateur.

    L'appelant doit filtrer les données sur le mois et l'utilisateur autorisés.
    Les mises/retours doivent concerner uniquement les paris résolus.
    """
    try:
        if not isinstance(mois, str) or not _MOIS_RE.fullmatch(mois):
            raise ValueError("Le mois doit respecter le format AAAA-MM.")
        if not isinstance(statistiques, Mapping):
            raise ValueError("Les statistiques doivent être un objet.")

        paris_resolus = statistiques.get("paris_resolus")
        paris_gagnes = statistiques.get("paris_gagnes")
        if (
            isinstance(paris_resolus, bool)
            or not isinstance(paris_resolus, int)
            or paris_resolus < 0
            or isinstance(paris_gagnes, bool)
            or not isinstance(paris_gagnes, int)
            or paris_gagnes < 0
            or paris_gagnes > paris_resolus
        ):
            raise ValueError("Le nombre de paris résolus ou gagnés est invalide.")

        mise_totale = statistiques.get("mise_totale")
        retour_total = statistiques.get("retour_total")
        valeurs = (mise_totale, retour_total)
        if any(isinstance(x, bool) or not isinstance(x, int | float) for x in valeurs):
            raise ValueError("Les mises et retours doivent être numériques.")
        mise_totale = float(mise_totale)
        retour_total = float(retour_total)
        if any(not math.isfinite(x) or x < 0 for x in (mise_totale, retour_total)):
            raise ValueError("Les montants doivent être finis et positifs ou nuls.")
        if paris_resolus == 0 and (mise_totale != 0 or retour_total != 0):
            raise ValueError("Aucun montant ne peut être associé à zéro pari résolu.")

        benefice_net = retour_total - mise_totale
        taux_reussite = (paris_gagnes / paris_resolus * 100) if paris_resolus else 0.0
        roi = (benefice_net / mise_totale * 100) if mise_totale else None
        resume = {
            "mois": mois,
            "paris_resolus": paris_resolus,
            "paris_gagnes": paris_gagnes,
            "taux_reussite_pourcent": round(taux_reussite, 2),
            "mise_totale": round(mise_totale, 2),
            "retour_total": round(retour_total, 2),
            "benefice_net": round(benefice_net, 2),
            "roi_pourcent": round(roi, 2) if roi is not None else None,
        }

        from reportlab.lib.pagesizes import A4
        from reportlab.pdfgen import canvas

        sortie = io.BytesIO()
        page = canvas.Canvas(sortie, pagesize=A4, invariant=1)
        largeur, hauteur = A4
        page.setTitle(f"Rapport mensuel {mois}")
        page.setFont("Helvetica-Bold", 18)
        page.drawString(48, hauteur - 60, "Rapport mensuel de paris")
        page.setFont("Helvetica", 12)
        page.drawString(48, hauteur - 88, f"Période : {mois}")
        page.drawString(48, hauteur - 126, f"Paris résolus : {paris_resolus}")
        page.drawString(48, hauteur - 150, f"Paris gagnés : {paris_gagnes}")
        page.drawString(48, hauteur - 174, f"Taux de réussite : {taux_reussite:.2f} %")
        page.drawString(48, hauteur - 198, f"Mises totales : {mise_totale:.2f} FC")
        page.drawString(48, hauteur - 222, f"Retours totaux : {retour_total:.2f} FC")
        page.drawString(48, hauteur - 246, f"Bénéfice net : {benefice_net:.2f} FC")
        roi_texte = f"{roi:.2f} %" if roi is not None else "non calculable (aucune mise)"
        page.drawString(48, hauteur - 270, f"ROI : {roi_texte}")
        page.setFont("Helvetica-Oblique", 9)
        page.drawString(48, 44, "Synthèse historique, non prédictive. Les paris comportent un risque.")
        page.showPage()
        page.save()

        return {
            "succes": True,
            "statut": "pdf_genere",
            "mime_type": "application/pdf",
            "nom_fichier": f"rapport_{mois}.pdf",
            "statistiques": resume,
            "pdf_base64": base64.b64encode(sortie.getvalue()).decode("ascii"),
            "message_retour": "Rapport généré à partir des statistiques fournies.",
        }
    except (ImportError, OSError, TypeError, ValueError) as exc:
        log_error("Génération du rapport mensuel PDF impossible", "RAPPORTS", exception=exc)
        return {
            "succes": False,
            "statut": "generation_impossible",
            "message_retour": "Le rapport mensuel n'a pas pu être généré; l’administration a été alertée.",
        }
    except Exception as exc:
        log_error("Erreur inattendue de génération du rapport mensuel", "RAPPORTS", exception=exc)
        return {
            "succes": False,
            "statut": "erreur",
            "message_retour": "Le rapport mensuel n'a pas pu être généré; l’administration a été alertée.",
        }
