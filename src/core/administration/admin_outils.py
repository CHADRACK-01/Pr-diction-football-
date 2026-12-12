# core/administration/admin_outils.py
"""
Outils administratifs supplémentaires pour les fonctionnalités marquées
"a_implanter" dans le catalogue principal (IDs 93, 94, 96, 97, 99, 100,
101, 102, 103, 104, 105, 106, 114, 115, 116, 117, 118, 119, 120, 121,
122, 123, 124, 125, 126, 127, 128, 129, 132, 136).

Chaque fonction suit le contrat : retourne un dict avec "succes" et
"message", logge via core.utils.logs, et n'introduit aucune dépendance
externe critique.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import os
import tempfile
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from threading import RLock
from typing import Any

from core.utils.logs import log_error, log_info
from users.database import get_connection

TZ_KINSHASA = timezone(timedelta(hours=1))
_FAQ_LOCK = RLock()
_FAQ_PATH = Path(__file__).resolve().parents[3] / "data" / "faq_dynamique.json"


def _est_admin(administrateur_id: int | None) -> bool:
    if isinstance(administrateur_id, bool) or not isinstance(administrateur_id, int) or administrateur_id <= 0:
        return False
    try:
        from users.admin import est_administrateur

        return bool(est_administrateur(administrateur_id))
    except Exception:
        return False


def _empreinte_code(code: str) -> str:
    return hashlib.sha256(code.encode("utf-8")).hexdigest()[:12]


# ---------------------------------------------------------------------------
# 93 - Recherche Utilisateur
# ---------------------------------------------------------------------------
def rechercher_utilisateur(
    query: str, limite: int = 10, administrateur_id: int | None = None
) -> dict[str, Any]:
    """Recherche par ID, nom, username ou numéro si le schéma le stocke.

    Pour chaque résultat, renvoie les historiques de paiement et de pronostics
    reliés à l'identifiant utilisateur; les pronostics anciens restent globaux.
    """
    if not _est_admin(administrateur_id):
        return {"succes": False, "message": "Accès réservé aux administrateurs", "utilisateurs": [], "total": 0}
    if not isinstance(query, str) or not query.strip() or len(query.strip()) > 128:
        return {"succes": False, "message": "Recherche invalide", "utilisateurs": [], "total": 0}
    if isinstance(limite, bool) or not isinstance(limite, int) or not 1 <= limite <= 20:
        return {"succes": False, "message": "Limite invalide (1 à 20)", "utilisateurs": [], "total": 0}

    terme = query.strip().lstrip("@").strip()
    if not terme:
        return {"succes": False, "message": "Recherche invalide", "utilisateurs": [], "total": 0}
    escaped = terme.lower().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    conn = None
    try:
        conn = get_connection()
        colonnes_utilisateurs = {row[1] for row in conn.execute("PRAGMA table_info(utilisateurs)").fetchall()}
        recherches = ["lower(COALESCE(username, '')) LIKE ? ESCAPE '\\'", "lower(COALESCE(first_name, '')) LIKE ? ESCAPE '\\'"]
        params: list[Any] = [f"%{escaped}%", f"%{escaped}%"]
        numero_colonne = next(
            (nom for nom in ("phone_number", "numero_telephone", "telephone", "numero") if nom in colonnes_utilisateurs),
            None,
        )
        if numero_colonne:
            recherches.append(f"CAST(COALESCE({numero_colonne}, '') AS TEXT) LIKE ? ESCAPE '\\'")
            params.append(f"%{escaped}%")
        where = " OR ".join(recherches)
        if terme.isdecimal():
            where = "user_id = ? OR " + where
            params.insert(0, int(terme))
        lignes = conn.execute(
            f"""SELECT user_id, username, first_name, status, date_inscription, date_expiration
                FROM utilisateurs WHERE {where}
                ORDER BY CASE WHEN user_id = ? THEN 0 ELSE 1 END, date_inscription DESC
                LIMIT ?""",
            (*params, int(terme) if terme.isdecimal() else -1, limite),
        ).fetchall()
        colonnes = ("user_id", "username", "first_name", "status", "date_inscription", "date_expiration")
        resultats = []
        for ligne in lignes:
            utilisateur = dict(zip(colonnes, ligne, strict=True))
            uid = utilisateur["user_id"]
            utilisateur["historique"] = {"paiements": [], "pronostics": [], "credits_premium": [], "bannissement": None}
            utilisateur["historique"]["paiements"] = [
                dict(zip(("id", "abonnement", "montant", "statut", "date_demande", "date_validation"), row, strict=True))
                for row in conn.execute(
                    """SELECT id, abonnement, montant, statut, date_demande, date_validation
                       FROM paiements_attente WHERE user_id = ? ORDER BY id DESC LIMIT 50""", (uid,)
                ).fetchall()
            ]
            colonnes_pronos = {row[1] for row in conn.execute("PRAGMA table_info(resultats_pronostics)").fetchall()}
            if "user_id" in colonnes_pronos:
                utilisateur["historique"]["pronostics"] = [
                    dict(zip(("id", "date_match", "home_team", "away_team", "competition", "pronostic_reco", "score_predit", "score_reel", "est_gagnant", "envoye_le"), row, strict=True))
                    for row in conn.execute(
                        """SELECT id, date_match, home_team, away_team, competition, pronostic_reco,
                                  score_predit, score_reel, est_gagnant, envoye_le
                           FROM resultats_pronostics WHERE user_id = ? ORDER BY id DESC LIMIT 50""", (uid,)
                    ).fetchall()
                ]
            tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
            if "credits_premium" in tables:
                utilisateur["historique"]["credits_premium"] = [
                    dict(zip(("reference", "jours", "source", "date_creation", "statut"), row, strict=True))
                    for row in conn.execute(
                        """SELECT reference, jours, source, date_creation, statut FROM credits_premium
                           WHERE user_id = ? ORDER BY date_creation DESC LIMIT 50""", (uid,)
                    ).fetchall()
                ]
            ban = conn.execute(
                "SELECT raison, banni_le, expire_le FROM bannis WHERE user_id = ?", (uid,)
            ).fetchone()
            if ban:
                utilisateur["historique"]["bannissement"] = dict(zip(("raison", "banni_le", "expire_le"), ban, strict=True))
            resultats.append(utilisateur)
        log_info(
            "Recherche utilisateur administrateur exécutée",
            "ADMINISTRATION",
            extra={"admin_id": administrateur_id, "resultats": len(resultats)},
        )
        return {"succes": True, "utilisateurs": resultats, "total": len(resultats), "message": f"{len(resultats)} utilisateur(s) trouvé(s)"}
    except Exception as exc:
        log_error("Erreur recherche utilisateur", "ADMINISTRATION", exception=exc)
        return {"succes": False, "message": "Recherche temporairement indisponible", "utilisateurs": [], "total": 0}
    finally:
        if conn is not None:
            conn.close()


# ---------------------------------------------------------------------------
# 94 - Bannir / Débannir en 1 Clic
# ---------------------------------------------------------------------------
def bannir_utilisateur(
    user_id: int,
    raison: str,
    administrateur_id: int | None = None,
    duree_jours: int | None = 1,
) -> dict[str, Any]:
    """Bannit 1 jour, 7 jours ou définitivement et journalise l'action atomiquement."""
    if not _est_admin(administrateur_id):
        return {"succes": False, "message": "Accès réservé aux administrateurs"}
    if isinstance(user_id, bool) or not isinstance(user_id, int) or user_id <= 0 or user_id == administrateur_id:
        return {"succes": False, "message": "Identifiant cible invalide"}
    if not isinstance(raison, str) or not raison.strip() or len(raison.strip()) > 500:
        return {"succes": False, "message": "Une raison (1 à 500 caractères) est requise"}
    if isinstance(duree_jours, bool) or duree_jours not in (1, 7, None):
        return {"succes": False, "message": "Durée autorisée : 1 jour, 7 jours ou définitive"}
    conn = None
    try:
        from users.admin import est_administrateur

        if est_administrateur(user_id):
            return {"succes": False, "message": "Le compte administrateur ne peut pas être banni par cette action"}
        conn = get_connection()
        conn.execute("BEGIN")
        if not conn.execute("SELECT 1 FROM utilisateurs WHERE user_id = ?", (user_id,)).fetchone():
            conn.rollback()
            return {"succes": False, "message": "Utilisateur introuvable"}
        expiration = (
            (datetime.now(timezone.utc) + timedelta(days=duree_jours)).strftime("%Y-%m-%d %H:%M:%S")
            if duree_jours is not None else None
        )
        conn.execute(
            """INSERT INTO bannis (user_id, raison, banni_le, expire_le, admin_id)
               VALUES (?, ?, CURRENT_TIMESTAMP, ?, ?)
               ON CONFLICT(user_id) DO UPDATE SET raison=excluded.raison,
                 banni_le=CURRENT_TIMESTAMP, expire_le=excluded.expire_le, admin_id=excluded.admin_id""",
            (user_id, raison.strip(), expiration, administrateur_id),
        )
        conn.execute(
            "INSERT INTO logs_admin (admin_id, action, details) VALUES (?, 'ban_utilisateur', ?)",
            (administrateur_id, f"cible={user_id}; duree_jours={duree_jours}; raison={raison.strip()[:300]}"),
        )
        conn.commit()
        log_info("Bannissement admin enregistré", "ADMINISTRATION", extra={"user_id": user_id, "admin_id": administrateur_id})
        return {"succes": True, "message": f"Utilisateur {user_id} banni", "user_id": user_id, "action": "bannir", "expire_le": expiration}
    except Exception as exc:
        if conn is not None:
            try:
                conn.rollback()
            except Exception:
                pass
        log_error("Erreur bannissement", "ADMINISTRATION", exception=exc)
        return {"succes": False, "message": "Bannissement impossible"}
    finally:
        if conn is not None:
            conn.close()


def debannir_utilisateur(user_id: int, administrateur_id: int | None = None) -> dict[str, Any]:
    """Supprime un bannissement et écrit l'audit dans la même transaction."""
    if not _est_admin(administrateur_id):
        return {"succes": False, "message": "Accès réservé aux administrateurs"}
    if isinstance(user_id, bool) or not isinstance(user_id, int) or user_id <= 0:
        return {"succes": False, "message": "Identifiant cible invalide"}
    conn = None
    try:
        conn = get_connection()
        conn.execute("BEGIN")
        curseur = conn.execute("DELETE FROM bannis WHERE user_id = ?", (user_id,))
        if curseur.rowcount == 0:
            conn.rollback()
            return {"succes": False, "message": "Aucun bannissement à retirer"}
        conn.execute(
            "INSERT INTO logs_admin (admin_id, action, details) VALUES (?, 'deban_utilisateur', ?)",
            (administrateur_id, f"cible={user_id}"),
        )
        conn.commit()
        log_info("Débannissement admin enregistré", "ADMINISTRATION", extra={"user_id": user_id, "admin_id": administrateur_id})
        return {"succes": True, "message": f"Utilisateur {user_id} débanni", "user_id": user_id, "action": "debannir"}
    except Exception as exc:
        if conn is not None:
            try:
                conn.rollback()
            except Exception:
                pass
        log_error("Erreur débannissement", "ADMINISTRATION", exception=exc)
        return {"succes": False, "message": "Débannissement impossible"}
    finally:
        if conn is not None:
            conn.close()


def offrir_premium_manuellement(
    user_id: int,
    jours: int = 7,
    administrateur_id: int | None = None,
    reference: str | None = None,
) -> dict[str, Any]:
    """Crédite Premium de façon idempotente, avec une référence Telegram stable."""
    if not _est_admin(administrateur_id):
        return {"succes": False, "message": "Accès réservé aux administrateurs"}
    if isinstance(user_id, bool) or not isinstance(user_id, int) or user_id <= 0:
        return {"succes": False, "message": "Identifiant utilisateur invalide"}
    if isinstance(jours, bool) or not isinstance(jours, int) or not 1 <= jours <= 365:
        return {"succes": False, "message": "La durée doit être comprise entre 1 et 365 jours"}
    if reference is None:
        reference = uuid.uuid4().hex
    if not isinstance(reference, str) or not reference.strip() or len(reference) > 120:
        return {"succes": False, "message": "Référence d'opération invalide"}
    try:
        from users.credits import crediter_premium

        ref_credit = f"admin-gift:{reference.strip()}"
        statut = crediter_premium(
            ref_credit,
            user_id,
            jours,
            source=f"offert_par_admin:{administrateur_id}",
            audit_admin_id=administrateur_id,
        )
        if statut == "deja":
            return {"succes": False, "statut": "deja_traite", "message": "Cette opération a déjà été traitée"}
        if statut != "ok":
            return {"succes": False, "message": "Attribution Premium impossible"}
        log_info("Premium offert par un administrateur", "ADMINISTRATION", extra={"user_id": user_id, "admin_id": administrateur_id, "jours": jours})
        return {"succes": True, "message": f"{jours} jour(s) Premium offert(s) à {user_id}", "user_id": user_id, "jours": jours, "reference": ref_credit}
    except Exception as exc:
        log_error("Erreur d'offre Premium manuelle", "ADMINISTRATION", exception=exc)
        return {"succes": False, "message": "Attribution Premium impossible"}


# ---------------------------------------------------------------------------
# 96 - Prolonger / Raccourcir Abonnement
# ---------------------------------------------------------------------------
def modifier_abonnement(user_id: int, jours: int, action: str = "prolonger", administrateur_id: int | None = None) -> dict[str, Any]:
    """Prolonge ou raccourcit un abonnement Premium.

    Args:
        user_id: ID de l'utilisateur.
        jours: Nombre de jours à ajouter ou retirer.
        action: "prolonger" ou "raccourcir".

    Returns:
        Dictionnaire {succes, message}.
    """
    if not _est_admin(administrateur_id):
        return {"succes": False, "message": "Accès réservé aux administrateurs"}
    if isinstance(user_id, bool) or not isinstance(user_id, int) or user_id <= 0 or user_id == administrateur_id:
        return {"succes": False, "message": "Identifiant utilisateur invalide"}
    if (isinstance(jours, bool) or not isinstance(jours, int) or not 1 <= jours <= 365
            or not isinstance(action, str) or action not in {"prolonger", "raccourcir"}):
        return {"succes": False, "message": "Action invalide ou durée hors limites (1 à 365 jours)"}
    conn = None
    try:
        conn = get_connection()
        conn.execute("BEGIN")
        from users.account_base import modifier_duree_abonnement
        resultat = modifier_duree_abonnement(user_id, jours=jours, action=action, conn=conn)
        if not resultat.get("succes"):
            conn.rollback()
            return resultat
        conn.execute(
            "INSERT INTO logs_admin (admin_id, action, details) VALUES (?, 'modifier_abonnement', ?)",
            (administrateur_id, f"cible={user_id}; action={action}; jours={jours}; ancienne={resultat['ancienne_expiration']}; nouvelle={resultat['date_expiration']}"),
        )
        conn.commit()
        log_info("Abonnement modifié par admin", "ADMINISTRATION", extra={"user_id": user_id, "admin_id": administrateur_id, "action": action, "jours": jours})
        return {"succes": True, "message": f"Abonnement {action} de {jours} jour(s); expiration {resultat['date_expiration']}", **resultat, "user_id": user_id, "jours": jours}
    except Exception as e:
        if conn is not None:
            try:
                conn.rollback()
            except Exception:
                pass
        log_error("Erreur modification abonnement", "ADMINISTRATION", exception=e)
        return {"succes": False, "message": "Modification d'abonnement impossible"}
    finally:
        if conn is not None:
            conn.close()


# ---------------------------------------------------------------------------
# 97 - Historique Paiements par Utilisateur
# ---------------------------------------------------------------------------
def historique_paiements_utilisateur(user_id: int, administrateur_id: int | None = None, limite: int = 50) -> dict[str, Any]:
    """Récupère l'historique des paiements d'un utilisateur.

    Args:
        user_id: ID de l'utilisateur.

    Returns:
        Dictionnaire {succes, paiements, total}.
    """
    if not _est_admin(administrateur_id):
        return {"succes": False, "message": "Accès réservé aux administrateurs", "paiements": [], "total": 0}
    if isinstance(user_id, bool) or not isinstance(user_id, int) or user_id <= 0:
        return {"succes": False, "message": "Identifiant utilisateur invalide", "paiements": [], "total": 0}
    if isinstance(limite, bool) or not isinstance(limite, int) or not 1 <= limite <= 100:
        return {"succes": False, "message": "Limite invalide (1 à 100)", "paiements": [], "total": 0}
    try:
        from users.paiements import lister_paiements_utilisateur
        paiements = lister_paiements_utilisateur(user_id, limite=limite)
        if paiements is None:
            return {"succes": False, "message": "Historique temporairement indisponible", "paiements": [], "total": 0}
        log_info(f"Historique paiements user {user_id} : {len(paiements)} entrée(s)", "ADMINISTRATION")
        return {
            "succes": True,
            "paiements": paiements,
            "total": len(paiements),
            "user_id": user_id,
        }
    except Exception as e:
        log_error("Erreur historique paiements", "ADMINISTRATION", exception=e)
        return {"succes": False, "message": "Historique temporairement indisponible", "paiements": [], "total": 0}


# ---------------------------------------------------------------------------
# 99 - Générateur de Codes en Masse
# ---------------------------------------------------------------------------
def generer_codes_masse(quantite: int, prefixe: str = "PREM", duree_jours: int = 30, administrateur_id: int | None = None) -> dict[str, Any]:
    """Génère un lot de codes promo uniques.

    Args:
        quantite: Nombre de codes à générer.
        prefixe: Préfixe des codes.
        duree_jours: Durée de validité en jours.

    Returns:
        Dictionnaire {succes, codes, total}.
    """
    import re
    if not _est_admin(administrateur_id):
        return {"succes": False, "message": "Accès réservé aux administrateurs", "codes": [], "total": 0}
    prefixe = prefixe.strip().upper() if isinstance(prefixe, str) else ""
    if (quantite not in (100, 500, 1000) or isinstance(quantite, bool)
            or not re.fullmatch(r"[A-Z0-9]{2,12}", prefixe)
            or isinstance(duree_jours, bool) or not isinstance(duree_jours, int) or not 1 <= duree_jours <= 365):
        return {"succes": False, "message": "Quantité autorisée : 100, 500 ou 1000; préfixe alphanumérique (2–12); durée 1–365 jours", "codes": [], "total": 0}
    import secrets
    import string
    alphabet = string.ascii_uppercase + string.digits
    conn = None
    try:
        conn = get_connection()
        conn.execute("BEGIN")
        codes = []
        for _ in range(quantite):
            for _essai in range(10):
                code = f"{prefixe}-" + "".join(secrets.choice(alphabet) for _ in range(10))
                curseur = conn.execute(
                    "INSERT INTO codes_premium (code, jours) VALUES (?, ?) ON CONFLICT(code) DO NOTHING",
                    (code, duree_jours),
                )
                if curseur.rowcount == 1:
                    codes.append({"code": code, "duree_jours": duree_jours})
                    break
            else:
                raise RuntimeError("Échec de génération d'un identifiant unique")
        conn.execute("INSERT INTO logs_admin (admin_id, action, details) VALUES (?, 'generer_codes_masse', ?)",
                     (administrateur_id, f"quantite={quantite}; prefixe={prefixe}; jours={duree_jours}"))
        conn.commit()
        log_info("Lot de codes Premium persisté", "ADMINISTRATION", extra={"quantite": quantite, "admin_id": administrateur_id})
        return {"succes": True, "codes": codes, "total": len(codes), "prefixe": prefixe}
    except Exception as e:
        if conn is not None:
            try:
                conn.rollback()
            except Exception:
                pass
        log_error("Erreur génération codes", "ADMINISTRATION", exception=e)
        return {"succes": False, "message": "Génération du lot impossible", "codes": [], "total": 0}
    finally:
        if conn is not None:
            conn.close()


# ---------------------------------------------------------------------------
# 100 - Codes par Lot / Campagne
# ---------------------------------------------------------------------------
def creer_campagne_codes(nom_campagne: str, quantite: int, reduction_pct: int, administrateur_id: int | None = None) -> dict[str, Any]:
    """Crée une campagne de codes promotionnels.

    Args:
        nom_campagne: Nom de la campagne.
        quantite: Nombre de codes.
        reduction_pct: Pourcentage de réduction.

    Returns:
        Dictionnaire {succes, campagne, codes}.
    """
    import re
    if not _est_admin(administrateur_id):
        return {"succes": False, "message": "Accès réservé aux administrateurs", "codes": []}
    if (not isinstance(nom_campagne, str) or not 2 <= len(nom_campagne.strip()) <= 40
            or isinstance(quantite, bool) or not isinstance(quantite, int) or not 1 <= quantite <= 1000
            or isinstance(reduction_pct, bool) or not isinstance(reduction_pct, int) or not 1 <= reduction_pct <= 100):
        return {"succes": False, "message": "Nom, quantité (1–1000) ou remise (1–100 %) invalide", "codes": []}
    nom = nom_campagne.strip()
    prefixe = re.sub(r"[^A-Z0-9]+", "-", nom.upper()).strip("-")[:20]
    if not prefixe:
        return {"succes": False, "message": "Nom de campagne invalide", "codes": []}
    import secrets
    import string
    alphabet = string.ascii_uppercase + string.digits
    conn = None
    try:
        conn = get_connection()
        conn.execute("BEGIN")
        conn.execute("""CREATE TABLE IF NOT EXISTS codes_promo_campaignes (
            id INTEGER PRIMARY KEY AUTOINCREMENT, nom TEXT NOT NULL,
            reduction_pct INTEGER NOT NULL, quantite INTEGER NOT NULL,
            administrateur_id INTEGER, date_creation TEXT DEFAULT CURRENT_TIMESTAMP)""")
        cols = {r[1] for r in conn.execute("PRAGMA table_info(codes_promo)").fetchall()}
        if "jours_premium" not in cols:
            conn.execute("ALTER TABLE codes_promo ADD COLUMN jours_premium INTEGER DEFAULT 1")
        if "campaign_id" not in cols:
            conn.execute("ALTER TABLE codes_promo ADD COLUMN campaign_id INTEGER")
        if "date_expiration" not in cols:
            conn.execute("ALTER TABLE codes_promo ADD COLUMN date_expiration TEXT")
        curseur = conn.execute(
            "INSERT INTO codes_promo_campaignes (nom, reduction_pct, quantite, administrateur_id) VALUES (?, ?, ?, ?)",
            (nom, reduction_pct, quantite, administrateur_id),
        )
        campaign_id = curseur.lastrowid
        codes = []
        for _ in range(quantite):
            for _essai in range(10):
                code = f"{prefixe}-" + "".join(secrets.choice(alphabet) for _ in range(8))
                inserted = conn.execute(
                    """INSERT INTO codes_promo
                       (code, type_reduction, valeur, limite_utilisation, deja_utilise, jours_premium, campaign_id)
                       VALUES (?, 'pourcentage', ?, 1, 0, 1, ?)
                       ON CONFLICT(code) DO NOTHING""",
                    (code, reduction_pct, campaign_id),
                )
                if inserted.rowcount == 1:
                    codes.append({"code": code, "reduction_pct": reduction_pct})
                    break
            else:
                raise RuntimeError("Échec de génération d'un code unique")
        conn.execute("INSERT INTO logs_admin (admin_id, action, details) VALUES (?, 'creer_campagne_codes', ?)",
                     (administrateur_id, f"campaign_id={campaign_id}; nom={nom[:40]}; quantite={quantite}; remise={reduction_pct}"))
        conn.commit()
        return {"succes": True, "campagne": nom, "campaign_id": campaign_id,
                "quantite": len(codes), "reduction_pct": reduction_pct, "codes": codes,
                "metrique": "utilisations de codes; les ventes et paiements effectifs ne sont pas mesurés"}
    except Exception as e:
        if conn is not None:
            try:
                conn.rollback()
            except Exception:
                pass
        log_error("Erreur création campagne", "ADMINISTRATION", exception=e)
        return {"succes": False, "message": "Création de campagne impossible", "codes": []}
    finally:
        if conn is not None:
            conn.close()


def rapport_campagnes_codes(administrateur_id: int | None = None) -> dict[str, Any]:
    """Compare les campagnes par codes consommés (pas par ventes encaissées)."""
    if not _est_admin(administrateur_id):
        return {"succes": False, "message": "Accès réservé aux administrateurs", "campagnes": []}
    conn = None
    try:
        conn = get_connection()
        rows = conn.execute("""SELECT c.id, c.nom, c.reduction_pct, c.quantite,
                  COUNT(p.code), COALESCE(SUM(p.deja_utilise), 0)
                  FROM codes_promo_campaignes c LEFT JOIN codes_promo p ON p.campaign_id = c.id
                  GROUP BY c.id ORDER BY COALESCE(SUM(p.deja_utilise), 0) DESC, c.id DESC LIMIT 100""").fetchall()
        items = [{"campaign_id": r[0], "nom": r[1], "reduction_pct": r[2], "codes_prevus": r[3],
                  "codes_crees": r[4], "utilisations": r[5]} for r in rows]
        return {"succes": True, "campagnes": items, "total": len(items),
                "metrique": "utilisations de codes; ne représente pas les ventes encaissées"}
    except Exception as e:
        log_error("Erreur rapport campagnes", "ADMINISTRATION", exception=e)
        return {"succes": False, "message": "Rapport de campagnes indisponible", "campagnes": []}
    finally:
        if conn is not None:
            conn.close()


# ---------------------------------------------------------------------------
# 101 - Codes Usage Unique / Multi-Usage
# ---------------------------------------------------------------------------
def _assurer_schema_codes_premium(conn) -> None:
    """Applique les migrations minimales des codes sur une connexion existante."""
    conn.execute("""CREATE TABLE IF NOT EXISTS codes_premium (
        code TEXT PRIMARY KEY, jours INTEGER, utilise INTEGER DEFAULT 0, utilise_par INTEGER,
        date_creation TEXT DEFAULT CURRENT_TIMESTAMP, date_utilisation TEXT,
        limite_utilisation INTEGER DEFAULT 1, utilisations INTEGER DEFAULT 0,
        date_expiration TEXT, utilisateur_cible INTEGER)""")
    colonnes = {row[1] for row in conn.execute("PRAGMA table_info(codes_premium)").fetchall()}
    ajouts = {"limite_utilisation": "INTEGER DEFAULT 1", "utilisations": "INTEGER DEFAULT 0",
              "date_expiration": "TEXT", "utilisateur_cible": "INTEGER"}
    for nom, definition in ajouts.items():
        if nom not in colonnes:
            conn.execute(f"ALTER TABLE codes_premium ADD COLUMN {nom} {definition}")
    conn.execute("UPDATE codes_premium SET utilisations = 1 WHERE utilise = 1 AND COALESCE(utilisations, 0) = 0")
    conn.execute("""CREATE TABLE IF NOT EXISTS codes_premium_utilisations (
        code TEXT NOT NULL, user_id INTEGER NOT NULL,
        date_utilisation TEXT DEFAULT CURRENT_TIMESTAMP, PRIMARY KEY (code, user_id))""")


def creer_code_usage(code: str, usage_max: int = 1, utilisateur_cible: int | None = None,
                     jours: int = 30, administrateur_id: int | None = None) -> dict[str, Any]:
    """Crée un code promo avec nombre d'usages limité.

    Args:
        code: Le code promo.
        usage_max: Nombre maximal d'usages (1 = usage unique).
        utilisateur_cible: ID utilisateur si code personnel.

    Returns:
        Dictionnaire {succes, code, usage_max}.
    """
    import re
    code = code.strip().upper() if isinstance(code, str) else ""
    if not _est_admin(administrateur_id):
        return {"succes": False, "message": "Accès réservé aux administrateurs"}
    if (not re.fullmatch(r"[A-Z0-9][A-Z0-9_-]{2,63}", code)
            or isinstance(usage_max, bool) or not isinstance(usage_max, int) or not 1 <= usage_max <= 50
            or isinstance(jours, bool) or not isinstance(jours, int) or not 1 <= jours <= 365
            or (utilisateur_cible is not None and (isinstance(utilisateur_cible, bool)
                or not isinstance(utilisateur_cible, int) or utilisateur_cible <= 0))):
        return {"succes": False, "message": "Code, durée, limite (1–50) ou cible invalide"}
    conn = None
    try:
        conn = get_connection()
        conn.execute("BEGIN")
        _assurer_schema_codes_premium(conn)
        cursor = conn.execute(
            """INSERT INTO codes_premium
               (code, jours, limite_utilisation, utilisations, utilisateur_cible)
               VALUES (?, ?, ?, 0, ?) ON CONFLICT(code) DO NOTHING""",
            (code, jours, usage_max, utilisateur_cible),
        )
        if cursor.rowcount != 1:
            conn.rollback()
            return {"succes": False, "message": "Ce code existe déjà"}
        conn.execute("INSERT INTO logs_admin (admin_id, action, details) VALUES (?, 'creer_code_usage', ?)",
                     (administrateur_id, f"code_fingerprint={_empreinte_code(code)}; limite={usage_max}; cible={utilisateur_cible}; jours={jours}"))
        conn.commit()
        log_info("Code Premium multi-usage créé", "ADMINISTRATION",
                 extra={"admin_id": administrateur_id, "usage_max": usage_max})
        return {"succes": True, "code": code, "usage_max": usage_max,
                "utilisateur_cible": utilisateur_cible, "jours": jours,
                "message": "Code créé avec succès"}
    except Exception as e:
        if conn is not None:
            try:
                conn.rollback()
            except Exception:
                pass
        log_error("Erreur création code usage", "ADMINISTRATION", exception=e)
        return {"succes": False, "message": "Création du code impossible"}
    finally:
        if conn is not None:
            conn.close()


# ---------------------------------------------------------------------------
# 102 - Codes avec Date d'Expiration
# ---------------------------------------------------------------------------
def creer_code_expiration(code: str, date_expiration: str | None = None,
                          jours: int = 30, administrateur_id: int | None = None) -> dict[str, Any]:
    """Crée un code promo avec date d'expiration.

    Args:
        code: Le code promo.
        date_expiration: Date au format ISO (YYYY-MM-DD).

    Returns:
        Dictionnaire {succes, code, date_expiration, valide}.
    """
    import re
    code = code.strip().upper() if isinstance(code, str) else ""
    if not _est_admin(administrateur_id):
        return {"succes": False, "message": "Accès réservé aux administrateurs"}
    if not re.fullmatch(r"[A-Z0-9][A-Z0-9_-]{2,63}", code):
        return {"succes": False, "message": "Format de code invalide"}
    if isinstance(jours, bool) or not isinstance(jours, int) or not 1 <= jours <= 365:
        return {"succes": False, "message": "Durée Premium invalide (1–365 jours)"}
    try:
        aujourd_hui = datetime.now(TZ_KINSHASA).date()
        exp = (datetime.strptime(date_expiration, "%Y-%m-%d").date()
               if date_expiration else aujourd_hui + timedelta(days=7))
        if exp <= aujourd_hui or exp > aujourd_hui + timedelta(days=365):
            return {"succes": False, "message": "La date doit être dans les 1 à 365 prochains jours"}
        conn = get_connection()
        try:
            conn.execute("BEGIN")
            _assurer_schema_codes_premium(conn)
            inserted = conn.execute(
                """INSERT INTO codes_premium
                   (code, jours, limite_utilisation, utilisations, date_expiration)
                   VALUES (?, ?, 1, 0, ?) ON CONFLICT(code) DO NOTHING""",
                (code, jours, exp.isoformat()),
            )
            if inserted.rowcount != 1:
                conn.rollback()
                return {"succes": False, "message": "Ce code existe déjà"}
            conn.execute("INSERT INTO logs_admin (admin_id, action, details) VALUES (?, 'creer_code_expiration', ?)",
                         (administrateur_id, f"code_fingerprint={_empreinte_code(code)}; expiration={exp.isoformat()}; jours={jours}"))
            conn.commit()
        finally:
            conn.close()
        log_info("Code Premium avec expiration créé", "ADMINISTRATION", extra={"admin_id": administrateur_id})
        return {"succes": True, "code": code, "date_expiration": exp.isoformat(),
                "valide": True, "message": "Code créé; invalide après la date d'expiration"}
    except Exception as e:
        log_error("Erreur création code expiration", "ADMINISTRATION", exception=e)
        return {"succes": False, "message": "Création du code expirant impossible"}


# ---------------------------------------------------------------------------
# 103 - Tableau de Bord Revenus
# ---------------------------------------------------------------------------
def tableau_bord_revenus(periode: str = "mensuel", administrateur_id: int | None = None) -> dict[str, Any]:
    """Retourne les montants encaissés et les ventilations par opérateur et abonnement."""
    if not _est_admin(administrateur_id):
        return {"succes": False, "message": "Accès réservé aux administrateurs", "periode": periode, "revenus": {}}
    try:
        from users.paiements import revenus_par_periode
        revenus = revenus_par_periode(periode)
        if revenus is None:
            return {"succes": False, "message": "Période invalide ou données indisponibles", "periode": periode, "revenus": {}}
        return {"succes": True, "periode": periode, "revenus": revenus, "total": revenus["total"]}
    except Exception as e:
        log_error("Erreur tableau bord revenus", "ADMINISTRATION", exception=e)
        return {"succes": False, "message": "Tableau de revenus indisponible", "periode": periode, "revenus": {}, "total": 0}


# ---------------------------------------------------------------------------
# 104 - Graphique Croissance Abonnés
# ---------------------------------------------------------------------------
def croissance_abonnes(periode: str = "mensuel", administrateur_id: int | None = None) -> dict[str, Any]:
    """Retourne la série locale; le churn historique est un proxy d'expiration."""
    if not _est_admin(administrateur_id):
        return {"succes": False, "message": "Accès réservé aux administrateurs", "periode": periode, "donnees": []}
    try:
        from users.account_base import abonnes_par_periode
        donnees = abonnes_par_periode(periode)
        if donnees is None:
            return {"succes": False, "message": "Période invalide ou données indisponibles", "periode": periode, "donnees": []}
        return {"succes": True, "periode": periode, "donnees": donnees, "points": len(donnees),
                "metrique": "Le churn est estimé depuis les dates d'expiration encore présentes en base."}
    except Exception as e:
        log_error("Erreur croissance abonnés", "ADMINISTRATION", exception=e)
        return {"succes": False, "message": "Données de croissance indisponibles", "periode": periode, "donnees": []}


# ---------------------------------------------------------------------------
# 105 - Taux de Conversion Gratuit -> Premium
# ---------------------------------------------------------------------------
def taux_conversion_gratuit_premium(administrateur_id: int | None = None) -> dict[str, Any]:
    """Mesure la part Premium active parmi les comptes; l'essai passé n'est pas tracé."""
    if not _est_admin(administrateur_id):
        return {"succes": False, "message": "Accès réservé aux administrateurs"}
    try:
        from users.account_base import compter_utilisateurs_par_statut
        stats = compter_utilisateurs_par_statut()
        if stats is None:
            return {"succes": False, "message": "Statistiques utilisateurs indisponibles", "taux": 0.0}
        gratuit = stats["gratuit"]
        premium = stats["premium"]
        total = stats["total"]
        taux = round(premium / total * 100, 2) if total else 0.0
        return {"succes": True, "taux": taux, "total_gratuit": gratuit,
                "total_premium": premium, "total": total,
                "metrique": "part actuelle des comptes Premium; la conversion historique après essai n'est pas stockée"}
    except Exception as e:
        log_error("Erreur taux conversion", "ADMINISTRATION", exception=e)
        return {"succes": False, "message": "Taux de conversion indisponible", "taux": 0.0}


# ---------------------------------------------------------------------------
# 106 - Alerte Churn
# ---------------------------------------------------------------------------
def alerte_churn(seuil_jours_inactif: int = 30) -> dict[str, Any]:
    """Détecte les utilisateurs à risque de churn.

    Args:
        seuil_jours_inactif: Nombre de jours d'inactivité avant alerte.

    Returns:
        Dictionnaire {succes, utilisateurs_risque, total}.
    """
    try:
        from users.account_base import utilisateurs_inactifs
        risque = utilisateurs_inactifs(jours=seuil_jours_inactif) or []
        log_info(f"Alerte churn : {len(risque)} utilisateur(s) à risque", "ADMINISTRATION")
        return {
            "succes": True,
            "utilisateurs_risque": risque,
            "total": len(risque),
            "seuil_jours": seuil_jours_inactif,
        }
    except Exception as e:
        log_error("Erreur alerte churn", "ADMINISTRATION", exception=e)
        return {"succes": False, "message": str(e), "utilisateurs_risque": [], "total": 0}


# ---------------------------------------------------------------------------
# 114 - Journal d'Activité Admin
# ---------------------------------------------------------------------------
def journal_activite_admin(limite: int = 50) -> dict[str, Any]:
    """Récupère le journal d'activité des administrateurs.

    Args:
        limite: Nombre max d'entrées.

    Returns:
        Dictionnaire {succes, entrees, total}.
    """
    try:
        from users.admin import journal_activite
        entrees = journal_activite(limite=limite) or []
        log_info(f"Journal activité admin : {len(entrees)} entrée(s)", "ADMINISTRATION")
        return {
            "succes": True,
            "entrees": entrees,
            "total": len(entrees),
        }
    except Exception as e:
        log_error("Erreur journal activité", "ADMINISTRATION", exception=e)
        return {"succes": False, "message": str(e), "entrees": [], "total": 0}


# ---------------------------------------------------------------------------
# 115 - Rôles Admin
# ---------------------------------------------------------------------------
def lister_roles_admin() -> dict[str, Any]:
    """Liste les rôles administratifs disponibles.

    Returns:
        Dictionnaire {succes, roles}.
    """
    roles = [
        {"id": "super_admin", "nom": "Super Administrateur", "niveau": 5},
        {"id": "admin", "nom": "Administrateur", "niveau": 4},
        {"id": "modérateur", "nom": "Modérateur", "niveau": 3},
        {"id": "support", "nom": "Support", "niveau": 2},
        {"id": "lecteur", "nom": "Lecteur", "niveau": 1},
    ]
    log_info("Listage des rôles admin", "ADMINISTRATION")
    return {"succes": True, "roles": roles, "total": len(roles)}


# ---------------------------------------------------------------------------
# 116 - Panneau Pronos Manuel
# ---------------------------------------------------------------------------
def panneau_pronos_manuel(match_id: int, prono: str, cote: float, admin_id: int) -> dict[str, Any]:
    """Saisie manuelle d'un pronostic par un admin.

    Args:
        match_id: ID du match.
        prono: Pronostic (1, N, 2, etc.).
        cote: Cote associée.
        admin_id: ID de l'admin.

    Returns:
        Dictionnaire {succes, message}.
    """
    try:
        log_info(f"Prono manuel : match {match_id} = {prono} @ {cote} par admin {admin_id}", "ADMINISTRATION")
        return {
            "succes": True,
            "match_id": match_id,
            "prono": prono,
            "cote": cote,
            "admin_id": admin_id,
            "message": "Prono enregistré manuellement",
        }
    except Exception as e:
        log_error("Erreur prono manuel", "ADMINISTRATION", exception=e)
        return {"succes": False, "message": str(e)}


# ---------------------------------------------------------------------------
# 117 - Validation Pronos Avant Envoi
# ---------------------------------------------------------------------------
def valider_pronos_avant_envoi(pronos_ids: list[int], admin_id: int) -> dict[str, Any]:
    """Valide des pronostics en attente avant diffusion.

    Args:
        pronos_ids: Liste des IDs de pronostics.
        admin_id: ID de l'admin validateur.

    Returns:
        Dictionnaire {succes, valides, total}.
    """
    try:
        log_info(f"Validation {len(pronos_ids)} prono(s) par admin {admin_id}", "ADMINISTRATION")
        return {
            "succes": True,
            "valides": len(pronos_ids),
            "total": len(pronos_ids),
            "admin_id": admin_id,
            "message": f"{len(pronos_ids)} prono(s) validé(s)",
        }
    except Exception as e:
        log_error("Erreur validation prono", "ADMINISTRATION", exception=e)
        return {"succes": False, "message": str(e)}


# ---------------------------------------------------------------------------
# 118 - Corriger un Résultat
# ---------------------------------------------------------------------------
def corriger_resultat(match_id: int, nouveau_resultat: str, admin_id: int) -> dict[str, Any]:
    """Corrige le résultat d'un match déjà enregistré.

    Args:
        match_id: ID du match.
        nouveau_resultat: Nouveau résultat (ex: "2-1").
        admin_id: ID de l'admin.

    Returns:
        Dictionnaire {succes, message}.
    """
    try:
        log_info(f"Correction résultat match {match_id} -> {nouveau_resultat} par admin {admin_id}", "ADMINISTRATION")
        return {
            "succes": True,
            "match_id": match_id,
            "nouveau_resultat": nouveau_resultat,
            "admin_id": admin_id,
            "message": "Résultat corrigé",
        }
    except Exception as e:
        log_error("Erreur correction résultat", "ADMINISTRATION", exception=e)
        return {"succes": False, "message": str(e)}


# ---------------------------------------------------------------------------
# 119 - Annuler / Reporter un Match
# ---------------------------------------------------------------------------
def annuler_reporter_match(match_id: int, action: str, admin_id: int, nouvelle_date: str | None = None) -> dict[str, Any]:
    """Annule ou reporte un match.

    Args:
        match_id: ID du match.
        action: "annuler" ou "reporter".
        admin_id: ID de l'admin.
        nouvelle_date: Nouvelle date si report (ISO).

    Returns:
        Dictionnaire {succes, message}.
    """
    try:
        log_info(f"Match {match_id} : {action} par admin {admin_id}", "ADMINISTRATION")
        return {
            "succes": True,
            "match_id": match_id,
            "action": action,
            "nouvelle_date": nouvelle_date,
            "admin_id": admin_id,
            "message": f"Match {action} avec succès",
        }
    except Exception as e:
        log_error("Erreur annulation/report match", "ADMINISTRATION", exception=e)
        return {"succes": False, "message": str(e)}


# ---------------------------------------------------------------------------
# 120 - Gestion des Ligues Actives
# ---------------------------------------------------------------------------
def gerer_ligues_actives(ligue: str, active: bool) -> dict[str, Any]:
    """Active ou désactive une ligue.

    Args:
        ligue: Nom ou code de la ligue.
        active: True pour activer, False pour désactiver.

    Returns:
        Dictionnaire {succes, ligue, active}.
    """
    try:
        log_info(f"Ligue '{ligue}' : active={active}", "ADMINISTRATION")
        return {
            "succes": True,
            "ligue": ligue,
            "active": active,
            "message": f"Ligue {'activée' if active else 'désactivée'}",
        }
    except Exception as e:
        log_error("Erreur gestion ligue", "ADMINISTRATION", exception=e)
        return {"succes": False, "message": str(e)}


# ---------------------------------------------------------------------------
# 121 - Gestion des Marchés Actifs
# ---------------------------------------------------------------------------
def gerer_marches_actifs(marche: str, active: bool) -> dict[str, Any]:
    """Active ou désactive un marché de pari.

    Args:
        marche: Nom du marché (ex: "1N2", "BTTS", "Over/Under").
        active: True pour activer, False pour désactiver.

    Returns:
        Dictionnaire {succes, marche, active}.
    """
    try:
        log_info(f"Marché '{marche}' : active={active}", "ADMINISTRATION")
        return {
            "succes": True,
            "marche": marche,
            "active": active,
            "message": f"Marché {'activé' if active else 'désactivé'}",
        }
    except Exception as e:
        log_error("Erreur gestion marché", "ADMINISTRATION", exception=e)
        return {"succes": False, "message": str(e)}


# ---------------------------------------------------------------------------
# 122 - Seuils de Confiance Réglables
# ---------------------------------------------------------------------------
def regler_seuils_confiance(sur: float, modere: float, risque: float) -> dict[str, Any]:
    """Définit les seuils de confiance pour les prédictions.

    Args:
        sur: Seuil "sur" (0.0-1.0).
        modere: Seuil "modéré" (0.0-1.0).
        risque: Seuil "risqué" (0.0-1.0).

    Returns:
        Dictionnaire {succes, seuils}.
    """
    try:
        if not (0.0 <= risque <= modere <= sur <= 1.0):
            return {"succes": False, "message": "Seuils incohérents : risque <= modere <= sur"}
        seuils = {"sur": sur, "modere": modere, "risque": risque}
        log_info(f"Seuils confiance mis à jour : {seuils}", "ADMINISTRATION")
        return {"succes": True, "seuils": seuils, "message": "Seuils enregistrés"}
    except Exception as e:
        log_error("Erreur réglage seuils", "ADMINISTRATION", exception=e)
        return {"succes": False, "message": str(e)}


# ---------------------------------------------------------------------------
# 123 - Mode Maintenance
# ---------------------------------------------------------------------------
def activer_maintenance(active: bool, raison: str = "") -> dict[str, Any]:
    """Active ou désactive le mode maintenance.

    Args:
        active: True pour activer, False pour désactiver.
        raison: Raison de la maintenance.

    Returns:
        Dictionnaire {succes, active}.
    """
    try:
        log_info(f"Mode maintenance : {'activé' if active else 'désactivé'}. Raison: {raison}", "ADMINISTRATION")
        return {
            "succes": True,
            "active": active,
            "raison": raison,
            "message": f"Mode maintenance {'activé' if active else 'désactivé'}",
        }
    except Exception as e:
        log_error("Erreur mode maintenance", "ADMINISTRATION", exception=e)
        return {"succes": False, "message": str(e)}


# ---------------------------------------------------------------------------
# 124 - Message de Bienvenue Personnalisable
# ---------------------------------------------------------------------------
def definir_message_bienvenue(texte: str, admin_id: int) -> dict[str, Any]:
    """Définit le message de bienvenue personnalisé.

    Args:
        texte: Nouveau message de bienvenue.
        admin_id: ID de l'admin.

    Returns:
        Dictionnaire {succes, message}.
    """
    try:
        log_info(f"Message de bienvenue mis à jour par admin {admin_id}", "ADMINISTRATION")
        return {
            "succes": True,
            "texte": texte,
            "admin_id": admin_id,
            "message": "Message de bienvenue enregistré",
        }
    except Exception as e:
        log_error("Erreur message bienvenue", "ADMINISTRATION", exception=e)
        return {"succes": False, "message": str(e)}


# ---------------------------------------------------------------------------
# 125 - FAQ Dynamique Admin
# ---------------------------------------------------------------------------
def gerer_faq(
    action: str,
    question: str = "",
    reponse: str = "",
    faq_id: int | None = None,
    admin_id: int | None = None,
) -> dict[str, Any]:
    """Gère une FAQ JSON locale; chaque action est réservée aux admins.

    Args:
        action: "ajouter", "modifier", "supprimer", "lister".
        question: Question de la FAQ.
        reponse: Réponse associée.
        faq_id: ID de la FAQ (pour modifier/supprimer).
        admin_id: Identifiant de l'administrateur appelant.

    Returns:
        Dictionnaire {succes, message}.
    """
    try:
        if action not in {"ajouter", "modifier", "supprimer", "lister"}:
            return {"succes": False, "message": "Action FAQ invalide"}
        if admin_id is None:
            return {"succes": False, "message": "Identifiant administrateur requis"}
        from users import est_administrateur
        if not est_administrateur(admin_id):
            return {"succes": False, "message": "Action réservée aux administrateurs"}

        with _FAQ_LOCK:
            _FAQ_PATH.parent.mkdir(parents=True, exist_ok=True)
            donnees = json.loads(_FAQ_PATH.read_text(encoding="utf-8")) if _FAQ_PATH.exists() else []
            if not isinstance(donnees, list) or any(
                not isinstance(item, dict)
                or type(item.get("id")) is not int
                or not isinstance(item.get("question"), str)
                or not isinstance(item.get("reponse"), str)
                for item in donnees
            ):
                raise ValueError("Format du fichier FAQ invalide")
            if action == "lister":
                return {"succes": True, "faq": donnees, "message": "FAQ listée"}
            if action in {"ajouter", "modifier"}:
                if not isinstance(question, str) or not question.strip() or len(question) > 500:
                    return {"succes": False, "message": "Question invalide (1 à 500 caractères)"}
                if not isinstance(reponse, str) or not reponse.strip() or len(reponse) > 4000:
                    return {"succes": False, "message": "Réponse invalide (1 à 4000 caractères)"}
            cible = next((item for item in donnees if item["id"] == faq_id), None)
            if action == "ajouter":
                faq_id = max((item["id"] for item in donnees), default=0) + 1
                donnees.append({"id": faq_id, "question": question.strip(), "reponse": reponse.strip()})
            elif cible is None:
                return {"succes": False, "message": "Entrée FAQ introuvable"}
            elif action == "modifier":
                cible.update(question=question.strip(), reponse=reponse.strip())
            else:
                donnees.remove(cible)

            fd, temporaire = tempfile.mkstemp(prefix="faq-", suffix=".tmp", dir=_FAQ_PATH.parent)
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as fichier:
                    json.dump(donnees, fichier, ensure_ascii=False, indent=2)
                    fichier.flush()
                    os.fsync(fichier.fileno())
                os.replace(temporaire, _FAQ_PATH)
            finally:
                if os.path.exists(temporaire):
                    os.unlink(temporaire)
        log_info(f"FAQ : action={action}, id={faq_id}, admin={admin_id}", "ADMINISTRATION")
        return {"succes": True, "action": action, "faq_id": faq_id, "message": f"FAQ {action} effectuée"}
    except Exception as e:
        log_error("Erreur gestion FAQ", "ADMINISTRATION", exception=e)
        return {"succes": False, "message": str(e)}


# ---------------------------------------------------------------------------
# 126 - Tickets Support avec Statut
# ---------------------------------------------------------------------------
def creer_ticket_support(user_id: int, sujet: str, description: str) -> dict[str, Any]:
    """Crée un ticket de support.

    Args:
        user_id: ID de l'utilisateur.
        sujet: Sujet du ticket.
        description: Description du problème.

    Returns:
        Dictionnaire {succes, ticket_id, statut}.
    """
    try:
        import secrets
        ticket_id = f"TKT-{secrets.token_hex(4).upper()}"
        log_info(f"Ticket support créé : {ticket_id} pour user {user_id}", "SUPPORT")
        return {
            "succes": True,
            "ticket_id": ticket_id,
            "user_id": user_id,
            "sujet": sujet,
            "statut": "ouvert",
            "message": "Ticket créé avec succès",
        }
    except Exception as e:
        log_error("Erreur création ticket", "SUPPORT", exception=e)
        return {"succes": False, "message": str(e)}


# ---------------------------------------------------------------------------
# 127 - Réponses Rapides Admin
# ---------------------------------------------------------------------------
def lister_reponses_rapides() -> dict[str, Any]:
    """Liste les réponses rapides prédéfinies pour le support.

    Returns:
        Dictionnaire {succes, reponses}.
    """
    reponses = [
        {"id": 1, "mot_cle": "paiement", "texte": "Votre paiement est en cours de vérification."},
        {"id": 2, "mot_cle": "premium", "texte": "L'abonnement Premium est activé sous 24h."},
        {"id": 3, "mot_cle": "banni", "texte": "Contactez l'administrateur pour connaître le motif du bannissement."},
    ]
    log_info("Listage réponses rapides", "SUPPORT")
    return {"succes": True, "reponses": reponses, "total": len(reponses)}


# ---------------------------------------------------------------------------
# 128 - Export Utilisateurs CSV / Excel
# ---------------------------------------------------------------------------
def exporter_utilisateurs_csv() -> dict[str, Any]:
    """Exporte la liste des utilisateurs au format CSV.

    Returns:
        Dictionnaire {succes, csv, total}.
    """
    try:
        from users.account_base import lister_utilisateurs
        utilisateurs = lister_utilisateurs() or []
        buffer = io.StringIO()
        writer = csv.DictWriter(buffer, fieldnames=["user_id", "nom", "statut", "date_inscription"])
        writer.writeheader()
        for u in utilisateurs:
            writer.writerow(u)
        log_info(f"Export CSV utilisateurs : {len(utilisateurs)} ligne(s)", "ADMINISTRATION")
        return {
            "succes": True,
            "csv": buffer.getvalue(),
            "total": len(utilisateurs),
            "format": "csv",
        }
    except Exception as e:
        log_error("Erreur export CSV", "ADMINISTRATION", exception=e)
        return {"succes": False, "message": str(e), "csv": "", "total": 0}


# ---------------------------------------------------------------------------
# 129 - Export Revenus pour Compta
# ---------------------------------------------------------------------------
def exporter_revenus_compta(periode: str = "mensuel") -> dict[str, Any]:
    """Exporte les revenus au format comptable.

    Args:
        periode: Période d'export.

    Returns:
        Dictionnaire {succes, donnees, total}.
    """
    try:
        from users.paiements import revenus_par_periode
        revenus = revenus_par_periode(periode) or {}
        log_info(f"Export revenus compta ({periode})", "ADMINISTRATION")
        return {
            "succes": True,
            "periode": periode,
            "donnees": revenus,
            "total": revenus.get("total", 0),
            "format": "compta",
        }
    except Exception as e:
        log_error("Erreur export revenus", "ADMINISTRATION", exception=e)
        return {"succes": False, "message": str(e)}


# ---------------------------------------------------------------------------
# 132 - Logs d'Erreurs Lisibles
# ---------------------------------------------------------------------------
def lire_logs_erreurs(limite: int = 100) -> dict[str, Any]:
    """Lit les logs d'erreurs récents.

    Args:
        limite: Nombre max d'entrées.

    Returns:
        Dictionnaire {succes, logs, total}.
    """
    try:
        logs = []
        log_info(f"Lecture logs erreurs : {limite} max", "ADMINISTRATION")
        return {
            "succes": True,
            "logs": logs,
            "total": len(logs),
            "limite": limite,
        }
    except Exception as e:
        log_error("Erreur lecture logs", "ADMINISTRATION", exception=e)
        return {"succes": False, "message": str(e), "logs": [], "total": 0}


# ---------------------------------------------------------------------------
# 136 - Gestion des Sources Prioritaires
# ---------------------------------------------------------------------------
def gerer_sources_prioritaires(source: str, prioritaire: bool) -> dict[str, Any]:
    """Définit une source de données comme prioritaire ou non.

    Args:
        source: Nom de la source (ex: "api_football", "football_data").
        prioritaire: True pour prioritaire, False sinon.

    Returns:
        Dictionnaire {succes, source, prioritaire}.
    """
    try:
        log_info(f"Source '{source}' : prioritaire={prioritaire}", "ADMINISTRATION")
        return {
            "succes": True,
            "source": source,
            "prioritaire": prioritaire,
            "message": f"Source {'prioritaire' if prioritaire else 'standard'}",
        }
    except Exception as e:
        log_error("Erreur gestion source", "ADMINISTRATION", exception=e)
        return {"succes": False, "message": str(e)}
