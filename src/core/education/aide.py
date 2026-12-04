"""Contenus d'aide déterministes, indépendants de toute source externe."""

from __future__ import annotations

from typing import Any

GLOSSAIRE: dict[str, str] = {
    "bankroll": "Capital total que l'utilisateur consacre aux paris; ce n'est pas une somme garantie.",
    "cote": "Coefficient décimal proposé pour une issue. Une cote n'est ni une probabilité certaine ni une promesse de gain.",
    "pronostic": "Estimation d'une issue à partir des données disponibles; elle peut être erronée.",
    "value bet": "Pari dont la valeur espérée estimée est positive selon les probabilités fournies. L'estimation reste incertaine.",
    "variance": "Variabilité des résultats à court terme, même lorsque la méthode d'estimation est raisonnable.",
}

EXEMPLES_COMMANDES: dict[str, str] = {
    "/start": "Ouvre le menu principal et les options disponibles.",
    "/aide": "Affiche les rubriques d'aide et les commandes utiles.",
    "/faq": "Affiche les questions fréquentes et leurs réponses.",
    "/glossaire": "Affiche les définitions des termes métier.",
    "/tutoriel": "Présente les étapes de prise en main.",
    "/exemples": "Montre des exemples d'utilisation des commandes.",
}

FAQ: tuple[tuple[str, str], ...] = (
    ("Les pronostics garantissent-ils un gain ?", "Non. Un pronostic est une estimation et ne garantit jamais un résultat ni un gain."),
    ("D'où viennent les informations ?", "Les fonctionnalités dépendant d'un fournisseur externe ne peuvent afficher des données que si ce fournisseur est configuré et répond. Une donnée indisponible ne doit pas être inventée."),
    ("Comment commencer ?", "Utilisez /start pour ouvrir le menu, puis consultez /tutoriel et /aide."),
    ("Comment gérer le risque ?", "Ne misez que des sommes que vous pouvez vous permettre de perdre et fixez des limites à l'avance."),
)

TUTORIEL: tuple[str, ...] = (
    "Ouvrez /start pour afficher le menu et choisir une fonctionnalité.",
    "Consultez /aide, /exemples ou /glossaire si un terme ou une commande n'est pas clair.",
    "Fournissez uniquement les informations demandées par le bot; vérifiez-les avant validation.",
    "Traitez les analyses comme des estimations incertaines. Aucun résultat sportif ni gain n'est garanti.",
    "Fixez une limite de dépense et ne pariez pas de l'argent nécessaire à vos besoins essentiels.",
)

AIDES_CONTEXTUELLES: dict[str, str] = {
    "start": "Choisissez une option du menu. Utilisez /aide pour la liste des rubriques.",
    "pronostic": "Sélectionnez les équipes demandées puis vérifiez les données avant de poursuivre. Une estimation n'est jamais une garantie.",
    "historique": "L'historique présente les éléments enregistrés pour votre compte; il ne prédit pas les résultats futurs.",
    "statistiques": "Les statistiques décrivent des données disponibles et ne garantissent pas une issue future.",
    "premium": "Cette rubrique décrit les options d'abonnement disponibles. Vérifiez les conditions et le prix affichés avant tout paiement.",
}


def lister_termes_metier(terme: str | None = None) -> dict[str, Any]:
    """Retourne le glossaire complet ou une définition exacte (insensible à la casse)."""
    if terme is not None:
        cle = terme.strip().casefold()
        definition = next((v for k, v in GLOSSAIRE.items() if k.casefold() == cle), None)
        return {"succes": definition is not None, "termes": {terme.strip(): definition} if definition else {}, "message": "Terme trouvé" if definition else "Terme inconnu"}
    return {"succes": True, "termes": dict(sorted(GLOSSAIRE.items(), key=lambda item: item[0].casefold())), "message": "Glossaire disponible"}


def documenter_exemples_commandes() -> dict[str, Any]:
    """Retourne les commandes réelles du bot, avec une explication brève."""
    return {"succes": True, "exemples": dict(EXEMPLES_COMMANDES), "message": "Exemples disponibles"}


def message_aide_contextuel(contexte: str) -> dict[str, Any]:
    """Recherche un contexte connu; refuse les valeurs vides et inconnues."""
    cle = contexte.strip().lstrip("/").casefold() if isinstance(contexte, str) else ""
    aide = AIDES_CONTEXTUELLES.get(cle)
    return {"succes": aide is not None, "contexte": cle, "message_aide": aide, "message": "Aide disponible" if aide else "Aucun conseil contextuel pour ce sujet"}


def rediger_tutoriel() -> dict[str, Any]:
    """Retourne le parcours de prise en main publié dans docs/tutoriel.md."""
    return {"succes": True, "etapes": list(TUTORIEL), "message": "Tutoriel disponible"}


def lister_faq() -> dict[str, Any]:
    """Retourne la FAQ éditoriale intégrée, sans accès réseau ni contenu généré."""
    return {"succes": True, "faq": [{"question": q, "reponse": r} for q, r in FAQ], "message": "FAQ disponible"}


def rediger_fiche_fonctionnalite(feature_id: int, nom: str, description: str = "") -> dict[str, Any]:
    """Construit une fiche claire à partir des métadonnées fournies par le catalogue."""
    if isinstance(feature_id, bool) or not isinstance(feature_id, int) or feature_id < 1:
        return {"succes": False, "message": "Identifiant de fonctionnalité invalide"}
    if not isinstance(nom, str) or not nom.strip() or len(nom) > 160:
        return {"succes": False, "message": "Nom de fonctionnalité invalide"}
    if not isinstance(description, str) or len(description) > 2000:
        return {"succes": False, "message": "Description invalide"}
    return {"succes": True, "fiche": {"id": feature_id, "nom": nom.strip(), "description": description.strip() or "Cette fonctionnalité est accessible depuis le menu si elle est activée et configurée.", "usage": "Ouvrez le menu, sélectionnez la fonctionnalité et suivez les consignes affichées.", "limites": "Les résultats sont informatifs et ne garantissent aucun résultat sportif ni gain."}}
