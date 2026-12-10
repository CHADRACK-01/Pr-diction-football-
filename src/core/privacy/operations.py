"""Opérations de confidentialité à périmètre explicite et échec fermé.

Les politiques de conservation sont fournies par l'appelant. Aucun délai légal
n'est supposé ici et aucune suppression de rétention n'est lancée par défaut.
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any

from core.acces_donnees import verifier_acces_donnees
from core.utils.anonymisation import masquer_texte
from users.database import get_connection

VERSION_CONSENTEMENT = "v1"

# Inventaire fondé sur les tables créées par le dépôt; les extensions optionnelles
# sont identifiées comme telles. Logs applicatifs et sauvegardes sont hors DB.
INVENTAIRE_DONNEES: tuple[dict[str, Any], ...] = (
    {"table": "utilisateurs", "champs": ["user_id", "username", "first_name", "status", "date_inscription", "date_expiration", "notifications_actives", "langue", "parrain_id", "methode_paiement"], "finalite": "compte, préférences, abonnement et parrainage", "source": "src/users/database/maintenance.py"},
    {"table": "consentements_utilisateur", "champs": ["user_id", "version", "accepte", "modifie_le"], "finalite": "preuve du choix de consentement courant", "source": "src/users/database/maintenance.py"},
    {"table": "compteurs_jour", "champs": ["user_id", "date", "compteur"], "finalite": "quotas journaliers", "source": "src/users/database/maintenance.py"},
    {"table": "sessions_pronostic", "champs": ["user_id", "competition", "etape", "equipes_dispo", "date_creation", "date_maj"], "finalite": "état temporaire de parcours", "source": "src/users/database/maintenance.py"},
    {"table": "bankroll", "champs": ["user_id", "montant_total", "strategie", "pourcentage_mise"], "finalite": "préférences de gestion de mises", "source": "src/users/database/maintenance.py"},
    {"table": "equipes_favorites", "champs": ["user_id", "equipe", "date_ajout"], "finalite": "préférences sportives", "source": "src/users/database/maintenance.py et src/core/engagement/equipes_favorites.py"},
    {"table": "paiements_attente", "champs": ["user_id", "abonnement", "montant", "preuve_photo_id", "statut", "dates", "admin_id"], "finalite": "suivi de demande de paiement", "source": "src/users/database/maintenance.py"},
    {"table": "credits_premium", "champs": ["reference", "user_id", "jours", "source", "date_creation", "statut"], "finalite": "traçabilité de crédits Premium", "source": "src/users/credits.py"},
    {"table": "engagement_utilisateurs", "champs": ["user_id", "xp", "derniere_connexion", "dernier_spin", "serie_connexion"], "finalite": "engagement et récompenses", "source": "src/core/engagement/engagement_local.py"},
    {"table": "alertes_live_envoyees", "champs": ["match_id", "but_no", "user_id"], "finalite": "déduplication des alertes", "source": "src/core/administration/alertes_live.py"},
    {"table": "tickets_support", "champs": ["user_id", "sujet", "statut", "assigne_a", "details", "cree_le"], "finalite": "support utilisateur", "source": "src/core/administration/support_extension.py; création à la demande"},
    {"table": "litiges_paiement", "champs": ["paiement_id", "user_id", "statut", "motif", "resolu_le"], "finalite": "traitement des litiges", "source": "src/core/administration/support_extension.py; création à la demande"},
    {"table": "blacklist_utilisateurs", "champs": ["user_id", "numero", "appareil", "motif"], "finalite": "prévention des abus et sécurité", "source": "src/core/administration/support_extension.py; création à la demande"},
    {"table": "avoirs_utilisateurs", "champs": ["user_id", "montant", "modifie_le"], "finalite": "suivi des avoirs", "source": "src/core/administration/support_extension.py; création à la demande"},
    {"table": "administrateurs", "champs": ["user_id", "nom", "ajoute_le"], "finalite": "gestion des accès administratifs", "source": "src/users/database/maintenance.py"},
    {"table": "bannis", "champs": ["user_id", "raison", "banni_le", "expire_le", "admin_id"], "finalite": "modération et protection du service", "source": "src/users/database/maintenance.py"},
    {"table": "logs_admin", "champs": ["admin_id", "action", "details", "date_action"], "finalite": "audit des opérations administratives", "source": "src/users/database/maintenance.py"},
    {"table": "historique_features", "champs": ["auteur_id", "feature_id", "actif", "date_bascule"], "finalite": "audit des changements de fonctionnalités", "source": "src/users/database/maintenance.py"},
    {"table": "codes_premium", "champs": ["code", "utilise_par", "date_creation", "date_utilisation"], "finalite": "gestion des codes et attribution Premium", "source": "src/users/database/maintenance.py"},
    {"table": "resultats_pronostics", "champs": ["user_id", "date_match", "pronostic_reco", "score_predit", "score_reel", "est_gagnant", "envoye_le"], "finalite": "suivi des pronostics envoyés et de leurs résultats", "source": "src/users/database/maintenance.py"},
    {"table": "activite_utilisateur", "champs": ["user_id", "derniere_activite"], "finalite": "comptage des utilisateurs actifs avec consentement sur une fenêtre courte", "source": "src/users/database/maintenance.py et src/core/administration/dashboard_admin.py"},
    {"table": "alertes_live_scores", "champs": ["match_id", "buts_total", "score_home", "score_away"], "finalite": "état de déduplication des alertes globales", "source": "src/core/administration/alertes_live.py"},
    {"table": "logs applicatifs et journaux admin", "champs": ["user_id", "admin_id", "username, messages et contexte éventuels"], "finalite": "diagnostic et sécurité", "source": "src/core/utils/logs.py et src/users/database/maintenance.py"},
)

# Durées configurables uniquement sur des tables éphémères dont la date est
# explicite; paiements, logs et supports ne sont jamais purgés par ce mécanisme.
TABLES_RETENTION = {
    "compteurs_jour": "date",
    "sessions_pronostic": "date_maj",
    "activite_utilisateur": "derniere_activite",
}

# Colonnes et tables fixes : aucun nom reçu de l'utilisateur n'est interpolé.
TABLES_UTILISATEUR = {
    "utilisateurs": "user_id",
    "consentements_utilisateur": "user_id",
    "compteurs_jour": "user_id",
    "sessions_pronostic": "user_id",
    "bankroll": "user_id",
    "equipes_favorites": "user_id",
    "paiements_attente": "user_id",
    "credits_premium": "user_id",
    "engagement_utilisateurs": "user_id",
    "alertes_live_envoyees": "user_id",
    "tickets_support": "user_id",
    "litiges_paiement": "user_id",
    "blacklist_utilisateurs": "user_id",
    "avoirs_utilisateurs": "user_id",
    "administrateurs": "user_id",
    "bannis": "user_id",
    "activite_utilisateur": "user_id",
    "resultats_pronostics": "user_id",
    "logs_admin": "admin_id",
}


def inventorier_donnees_personnelles() -> dict[str, Any]:
    """Renvoie l'inventaire documenté et ses limites de couverture."""
    return {
        "succes": True,
        "donnees": [dict(item) for item in INVENTAIRE_DONNEES],
        "limites": [
            "Inventaire du code source, pas une inspection d'une base distante en production.",
            "Les journaux, sauvegardes Telegram et fournisseurs de paiement ont des cycles distincts.",
            "Les tables d'extensions sont parfois créées à la demande et peuvent différer selon le déploiement.",
        ],
    }


def consentement_valide(user_id: int, version: str = VERSION_CONSENTEMENT) -> bool:
    """Vérifie l'accord explicite courant; en cas de panne, refuse le stockage."""
    if isinstance(user_id, bool) or not isinstance(user_id, int) or user_id <= 0:
        return False
    conn = None
    try:
        conn = get_connection()
        ligne = conn.execute(
            "SELECT accepte, version FROM consentements_utilisateur WHERE user_id = ?",
            (user_id,),
        ).fetchone()
        return bool(ligne and ligne[0] == 1 and ligne[1] == version)
    except Exception:
        return False
    finally:
        if conn is not None:
            conn.close()


def recueillir_consentement(
    user_id: int, accepte: bool, version: str = VERSION_CONSENTEMENT
) -> dict[str, Any]:
    """Enregistre le choix explicite et versionné d'un utilisateur."""
    if isinstance(user_id, bool) or not isinstance(user_id, int) or user_id <= 0:
        return {"succes": False, "message": "Identifiant utilisateur invalide"}
    if not isinstance(accepte, bool) or not isinstance(version, str) or not version.strip() or len(version) > 40:
        return {"succes": False, "message": "Choix ou version de consentement invalide"}
    conn = None
    try:
        conn = get_connection()
        conn.execute(
            """INSERT INTO consentements_utilisateur (user_id, version, accepte, modifie_le)
               VALUES (?, ?, ?, CURRENT_TIMESTAMP)
               ON CONFLICT(user_id) DO UPDATE SET version=excluded.version,
                 accepte=excluded.accepte, modifie_le=CURRENT_TIMESTAMP""",
            (user_id, version.strip(), int(accepte)),
        )
        conn.commit()
        return {"succes": True, "accepte": accepte, "version": version.strip(), "message": "Choix enregistré"}
    except Exception as exc:
        if conn is not None:
            try:
                conn.rollback()
            except Exception:
                pass
        return {"succes": False, "message": f"Impossible d'enregistrer le choix ({type(exc).__name__})"}
    finally:
        if conn is not None:
            conn.close()


def appliquer_duree_conservation(
    politiques: Mapping[str, int],
    executer: bool = False,
    reference_utc: datetime | str | None = None,
) -> dict[str, Any]:
    """Compte puis, seulement si ``executer=True``, purge des lignes anciennes.

    Chaque politique associe une table autorisée à un âge en jours. L'exécution
    effective est toujours opt-in et les transactions ou échecs SQL sont fermés.
    """
    if not isinstance(politiques, Mapping) or not isinstance(executer, bool):
        return {"succes": False, "message": "Paramètres de rétention invalides", "resultats": []}
    try:
        if reference_utc is None:
            reference = datetime.now(UTC)
        elif isinstance(reference_utc, datetime):
            reference = reference_utc
        elif isinstance(reference_utc, str):
            reference = datetime.fromisoformat(reference_utc.replace("Z", "+00:00"))
        else:
            raise ValueError("reference invalide")
        if reference.tzinfo is None or reference.utcoffset() is None:
            raise ValueError("reference sans fuseau")
        reference = reference.astimezone(UTC)
        reference_iso = reference.isoformat(timespec="seconds")
    except (TypeError, ValueError, OverflowError):
        return {"succes": False, "message": "Référence UTC invalide", "resultats": []}
    for table, jours in politiques.items():
        if table not in TABLES_RETENTION or isinstance(jours, bool) or not isinstance(jours, int) or not 1 <= jours <= 36500:
            return {"succes": False, "message": "Politique non autorisée ou durée invalide", "resultats": []}
    conn = None
    resultats = []
    try:
        conn = get_connection()
        if executer:
            conn.execute("BEGIN")
        existantes = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        for table, jours in politiques.items():
            if table not in existantes:
                resultats.append({"table": table, "lignes_concernees": 0, "purge": False, "absente": True})
                continue
            colonne = TABLES_RETENTION[table]
            param = (reference_iso, f"-{jours} days")
            invalides = conn.execute(
                f"SELECT COUNT(*) FROM {table} WHERE {colonne} IS NOT NULL "
                f"AND TRIM(CAST({colonne} AS TEXT)) != '' AND julianday({colonne}) IS NULL"
            ).fetchone()[0]
            nombre = conn.execute(
                f"SELECT COUNT(*) FROM {table} WHERE julianday({colonne}) < julianday(?, ?)", param
            ).fetchone()[0]
            supprimees = 0
            if executer and nombre:
                curseur = conn.execute(
                    f"DELETE FROM {table} WHERE julianday({colonne}) < julianday(?, ?)", param
                )
                supprimees = max(curseur.rowcount, 0)
            resultats.append({"table": table, "lignes_concernees": int(nombre), "lignes_supprimees": supprimees, "dates_invalides_ignorees": int(invalides), "purge": executer})
        if executer:
            conn.commit()
        return {"succes": True, "mode": "execution" if executer else "simulation", "reference_utc": reference_iso, "resultats": resultats}
    except Exception as exc:
        if conn is not None:
            try:
                conn.rollback()
            except Exception:
                pass
        return {"succes": False, "message": f"Purge interrompue ({type(exc).__name__})", "resultats": resultats}
    finally:
        if conn is not None:
            conn.close()


def effacer_donnees_utilisateur(user_id: int, confirmer: bool = False) -> dict[str, Any]:
    """Supprime les enregistrements DB connus, uniquement après confirmation explicite.

    Ne peut effacer des journaux de processus, copies chez les tiers ni sauvegardes.
    Les noms de tables sont allowlistés; les tables absentes sont ignorées.
    """
    if isinstance(user_id, bool) or not isinstance(user_id, int) or user_id <= 0:
        return {"succes": False, "message": "Identifiant utilisateur invalide", "supprimees": {}}
    if confirmer is not True:
        return {"succes": False, "confirmation_requise": True, "message": "Confirmez explicitement l'effacement", "supprimees": {}}
    conn = None
    supprimees: dict[str, int] = {}
    try:
        conn = get_connection()
        conn.execute("BEGIN")
        existantes = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        # Les références de parrainage/codes doivent être dissociées avant la suppression du compte.
        if "utilisateurs" in existantes and "parrain_id" in {r[1] for r in conn.execute("PRAGMA table_info(utilisateurs)").fetchall()}:
            conn.execute("UPDATE utilisateurs SET parrain_id=NULL WHERE parrain_id=?", (user_id,))
        if "codes_premium" in existantes and "utilise_par" in {r[1] for r in conn.execute("PRAGMA table_info(codes_premium)").fetchall()}:
            conn.execute("UPDATE codes_premium SET utilise_par=NULL WHERE utilise_par=?", (user_id,))
        for table, colonne in TABLES_UTILISATEUR.items():
            if table not in existantes:
                continue
            colonnes = {row[1] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()}
            if colonne not in colonnes:
                continue
            curseur = conn.execute(f"DELETE FROM {table} WHERE {colonne} = ?", (user_id,))
            supprimees[table] = max(curseur.rowcount, 0)
        conn.commit()
        return {
            "succes": True,
            "supprimees": supprimees,
            "avertissement": "Le résultat couvre les tables connues de cette base. Les journaux hors processus, sauvegardes et copies des fournisseurs/plateformes ne sont pas effacés par cet appel.",
        }
    except Exception as exc:
        if conn is not None:
            try:
                conn.rollback()
            except Exception:
                pass
        return {"succes": False, "supprimees": {}, "message": f"Effacement annulé ({type(exc).__name__})"}
    finally:
        if conn is not None:
            conn.close()


def anonymiser_journal(texte: str, identifiants: list[str | int] | None = None) -> dict[str, Any]:
    """Masque identifiants usuels et valeurs exactes passées en paramètre."""
    if not isinstance(texte, str):
        return {"succes": False, "texte": "", "message": "Le journal doit être une chaîne"}
    if identifiants is not None:
        if not isinstance(identifiants, list):
            return {"succes": False, "texte": "", "message": "Liste d'identifiants invalide"}
    else:
        identifiants = []
    resultat = masquer_texte(texte, identifiants)
    return {"succes": True, "texte": resultat, "message": "Journal anonymisé"}


# Projection fixe : aucun nom de table ou colonne ne vient d'une entrée externe.
_EXPORT_PERSONNEL = {
    "utilisateurs": ("user_id", ("username", "first_name", "status", "date_inscription", "date_expiration", "notifications_actives", "langue", "methode_paiement")),
    "consentements_utilisateur": ("user_id", ("version", "accepte", "modifie_le")),
    "compteurs_jour": ("user_id", ("date", "compteur")),
    "sessions_pronostic": ("user_id", ("competition", "etape", "equipe_dom", "equipe_ext", "equipes_dispo", "date_creation", "date_maj")),
    "bankroll": ("user_id", ("montant_total", "strategie", "pourcentage_mise")),
    "equipes_favorites": ("user_id", ("equipe", "date_ajout")),
    "paiements_attente": ("user_id", ("abonnement", "montant", "statut", "date_demande", "date_validation")),
    "credits_premium": ("user_id", ("jours", "source", "date_creation", "statut")),
    "engagement_utilisateurs": ("user_id", ("xp", "derniere_connexion", "dernier_spin", "serie_connexion")),
    "alertes_live_envoyees": ("user_id", ("match_id", "but_no")),
    "tickets_support": ("user_id", ("statut", "cree_le")),
    "litiges_paiement": ("user_id", ("statut", "resolu_le")),
    "avoirs_utilisateurs": ("user_id", ("montant", "modifie_le")),
    "administrateurs": ("user_id", ("nom", "ajoute_le")),
    "bannis": ("user_id", ("banni_le",)),
    "activite_utilisateur": ("user_id", ("derniere_activite",)),
    "resultats_pronostics": ("user_id", ("date_match", "home_team", "away_team", "competition", "pronostic_reco", "score_predit", "score_reel", "est_gagnant", "envoye_le")),
}


def exporter_donnees_utilisateur(
    user_id: int, principal_id: int | None = None
) -> dict[str, Any]:
    """Produit un export structuré des colonnes connues, sans données de tiers.

    L'appelant doit fournir l'identité authentifiée séparément. Les champs non
    allowlistés (preuves de paiement, IDs d'admin, motifs libres, références de
    crédit et détails d'audit) sont volontairement exclus.
    """
    if isinstance(user_id, bool) or not isinstance(user_id, int) or user_id <= 0:
        return {"succes": False, "message": "Identifiant utilisateur invalide"}
    if principal_id is None or verifier_acces_donnees(
        principal_id, "donnees_utilisateur", "export", user_id
    ).get("autorise") is not True:
        return {"succes": False, "message": "Accès aux données refusé"}

    conn = None
    donnees: dict[str, list[dict[str, Any]]] = {}
    try:
        conn = get_connection()
        conn.execute("BEGIN")
        tables = {
            row[0]
            for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        }
        for table, (colonne_proprietaire, colonnes_autorisees) in _EXPORT_PERSONNEL.items():
            if table not in tables:
                donnees[table] = []
                continue
            colonnes_presentes = {
                row[1] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()
            }
            if colonne_proprietaire not in colonnes_presentes:
                raise RuntimeError(f"Schéma incompatible pour {table}")
            projection = [col for col in colonnes_autorisees if col in colonnes_presentes]
            if not projection:
                raise RuntimeError(f"Schéma incomplet pour {table}")
            projection_sql = ", ".join(projection)
            rows = conn.execute(
                f"SELECT {projection_sql} FROM {table} WHERE {colonne_proprietaire} = ? "
                f"ORDER BY {projection_sql}",
                (user_id,),
            ).fetchall()
            donnees[table] = [dict(zip(projection, row, strict=False)) for row in rows]
        return {
            "succes": True,
            "schema_version": 1,
            "exported_at": datetime.now(UTC).isoformat(timespec="seconds"),
            "subject": {"telegram_user_id": user_id},
            "data": donnees,
            "limitations": [
            "Export fondé sur les tables connues de cette version et disponibles dans la base active.",
            "Les preuves de paiement, références techniques, motifs libres, journaux d'audit, historiques globaux, sauvegardes et copies de tiers sont exclus.",
            "Les tables absentes sont représentées par des listes vides; les colonnes allowlistées absentes sont omises si une projection reste possible, sinon l'export échoue sans données. Ce résultat n'inspecte pas les déploiements externes.",
            ],
        }
    except Exception as exc:
        if conn is not None:
            try:
                conn.rollback()
            except Exception:
                pass
        return {"succes": False, "message": f"Export indisponible ({type(exc).__name__})"}
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


TRAITEMENTS_DOCUMENTES = (
    {"id": "compte", "finalite": "Gérer les comptes, abonnements, préférences et consentements.", "donnees": ("identifiant Telegram", "nom public", "langue", "état d'abonnement", "choix de consentement"), "personnes": "utilisateurs du bot", "conservation": "Durées à valider par l'exploitant; aucune durée générale codée."},
    {"id": "pronostics", "finalite": "Gérer les sessions de pronostic et mesurer l'activité liée au service.", "donnees": ("sessions", "compteurs", "préférences", "récompenses"), "personnes": "utilisateurs du bot", "conservation": "Sessions et compteurs uniquement purgeables sur demande explicite."},
    {"id": "paiements", "finalite": "Suivre les demandes de paiement, crédits Premium et litiges.", "donnees": ("offre", "montant", "statut", "référence de preuve", "dates"), "personnes": "utilisateurs effectuant une demande", "conservation": "Politique spécifique à confirmer; exclue de la purge générique."},
    {"id": "support_securite", "finalite": "Traiter le support, les abus, bannissements et opérations d'administration.", "donnees": ("tickets", "statuts", "éléments de sécurité", "traces d'administration"), "personnes": "utilisateurs et administrateurs concernés", "conservation": "Politique et accès à valider; journaux hors base non effacés par l'API."},
    {"id": "diagnostic", "finalite": "Diagnostiquer les erreurs et assurer la disponibilité du bot.", "donnees": ("module", "opération", "résumé d'erreur", "métadonnées techniques minimisées"), "personnes": "utilisateurs concernés et exploitants", "conservation": "Cycle aval et durée à confirmer par l'exploitant."},
)


def documenter_traitement() -> tuple[dict[str, Any], ...]:
    """Retourne les fiches de traitement versionnées dans la documentation."""
    return tuple(dict(item) for item in TRAITEMENTS_DOCUMENTES)
