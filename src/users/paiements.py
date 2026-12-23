# users/paiements.py
"""
Gestion des demandes de paiement et codes Premium.
- Opérations atomiques (UPDATE ... WHERE statut='en_attente')
- Détection des race conditions via rowcount
- Logs enrichis
"""

import random
import re
import string
import hashlib
from datetime import datetime, timezone, timedelta

from users.database import (
    db_execute,
    db_fetchone,
    db_fetchall,
    db_fetchone_dict,
    db_fetchone_strict,
    DatabaseError,
    get_connection,
)
from core.utils.logs import log_info, log_error, log_warning


def _empreinte_code(code):
    return hashlib.sha256(str(code).encode("utf-8")).hexdigest()[:12]


def revenus_par_periode(periode="mensuel"):
    """Agrège uniquement les paiements validés, en CDF, sur le fuseau de Kinshasa."""
    if not isinstance(periode, str) or periode not in {"journalier", "hebdomadaire", "mensuel"}:
        return None
    aujourd_hui = datetime.now(timezone(timedelta(hours=1))).date()
    if periode == "journalier":
        debut = aujourd_hui
    elif periode == "hebdomadaire":
        debut = aujourd_hui - timedelta(days=aujourd_hui.weekday())
    else:
        debut = aujourd_hui.replace(day=1)
    conn = None
    try:
        conn = get_connection()
        rows = conn.execute(
            """SELECT COUNT(*), COALESCE(SUM(montant), 0)
               FROM paiements_attente
               WHERE lower(statut) = 'valide'
                 AND date(date_validation, '+1 hour') >= date(?)
                 AND date(date_validation, '+1 hour') <= date(?)""",
            (debut.isoformat(), aujourd_hui.isoformat()),
        ).fetchone()
        par_operateur = conn.execute(
            """SELECT COALESCE(NULLIF(operateur, ''), 'non_renseigne'), COUNT(*), COALESCE(SUM(montant), 0)
               FROM paiements_attente
               WHERE lower(statut) = 'valide'
                 AND date(date_validation, '+1 hour') >= date(?)
                 AND date(date_validation, '+1 hour') <= date(?)
               GROUP BY COALESCE(NULLIF(operateur, ''), 'non_renseigne')""", (debut.isoformat(), aujourd_hui.isoformat()),
        ).fetchall()
        par_abonnement = conn.execute(
            """SELECT COALESCE(NULLIF(abonnement, ''), 'non_renseigne'), COUNT(*), COALESCE(SUM(montant), 0)
               FROM paiements_attente
               WHERE lower(statut) = 'valide'
                 AND date(date_validation, '+1 hour') >= date(?)
                 AND date(date_validation, '+1 hour') <= date(?)
               GROUP BY COALESCE(NULLIF(abonnement, ''), 'non_renseigne')""", (debut.isoformat(), aujourd_hui.isoformat()),
        ).fetchall()
        return {
            "periode": periode, "nombre_paiements": int(rows[0] or 0), "total": int(rows[1] or 0),
            "devise": "CDF",
            "par_operateur": [{"nom": r[0], "nombre": int(r[1]), "total": int(r[2])} for r in par_operateur],
            "par_abonnement": [{"nom": r[0], "nombre": int(r[1]), "total": int(r[2])} for r in par_abonnement],
        }
    except Exception as exc:
        log_error("Impossible d'agréger les revenus validés", "PAIEMENTS", exception=exc)
        return None
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


# =========================================================
# DEMANDES DE PAIEMENT
# =========================================================
def creer_demande_paiement(user_id, abonnement, montant, preuve_photo_id,
                           operateur=None, reference_externe=None, numero_expediteur=None):
    """Crée une demande de paiement en attente. Retourne l'ID ou None."""
    if (isinstance(user_id, bool) or not isinstance(user_id, int) or user_id <= 0
            or not isinstance(abonnement, str) or not 1 <= len(abonnement) <= 64
            or isinstance(montant, bool) or not isinstance(montant, int) or montant <= 0
            or not isinstance(preuve_photo_id, str) or not 1 <= len(preuve_photo_id) <= 256):
        log_warning(
            message="user_id invalide pour creer_demande_paiement",
            module="PAIEMENTS",
            extra={"user_id": user_id},
        )
        return None
    champs_mobile = (operateur, reference_externe, numero_expediteur)
    if any(champ is not None for champ in champs_mobile):
        if (operateur not in {"airtel", "m-pesa", "orange"}
                or not isinstance(reference_externe, str)
                or not re.fullmatch(r"[A-Za-z0-9._/-]{1,128}", reference_externe)
                or not isinstance(numero_expediteur, str)
                or not re.fullmatch(r"\+?[0-9]{7,15}", numero_expediteur)):
            log_warning("Métadonnées Mobile Money invalides", "PAIEMENTS", extra={"user_id": user_id})
            return None

    try:
        conn = get_connection()
        try:
            conn.execute(
                """
                INSERT INTO paiements_attente
                (user_id, abonnement, montant, preuve_photo_id, operateur, reference_externe, numero_expediteur)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (user_id, abonnement, montant, preuve_photo_id, operateur, reference_externe, numero_expediteur),
            )
            conn.commit()
            row = conn.execute("SELECT last_insert_rowid()").fetchone()
            demande_id = row[0] if row else None
            log_info(
                f"Demande paiement #{demande_id} créée",
                "PAIEMENTS",
                user_context={"user_id": user_id},
                extra={"abonnement": abonnement, "montant": montant},
            )
            return demande_id
        finally:
            try:
                conn.close()
            except Exception as e:
                log_warning(
                    message="Impossible de fermer la connexion (creer_demande)",
                    module="PAIEMENTS",
                    exception=e,
                )
    except Exception as e:
        log_error(
            message="Impossible de créer la demande de paiement",
            module="PAIEMENTS",
            user_context={"user_id": user_id},
            extra={"abonnement": abonnement, "montant": montant},
            exception=e,
        )
        return None


def get_demande(demande_id):
    """Récupère une demande par ID."""
    return db_fetchone_dict(
        "SELECT * FROM paiements_attente WHERE id = ?",
        params=[demande_id],
        db_context={"table": "paiements_attente", "operation": "get"},
    )


def get_demandes_en_attente(limite=20):
    """Récupère les demandes en attente."""
    conn = None
    try:
        conn = get_connection()
        cur = conn.execute(
            """
            SELECT * FROM paiements_attente
            WHERE statut = 'en_attente'
            ORDER BY date_demande DESC
            LIMIT ?
            """,
            (limite,),
        )
        rows = cur.fetchall()
        columns = [d[0] for d in cur.description]
        return [dict(zip(columns, r)) for r in rows]
    except Exception as e:
        log_error(
            message="Impossible de récupérer les demandes en attente",
            module="PAIEMENTS",
            exception=e,
        )
        return []
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


def valider_demande(demande_id, admin_id):
    """
    Valide une demande de paiement.
    ATOMIQUE : ne valide que si statut='en_attente'.
    Retourne True si la validation a eu lieu, False si déjà traité ou échec.
    """
    if not isinstance(demande_id, int) or not isinstance(admin_id, int):
        log_warning(
            message="Paramètres invalides pour valider_demande",
            module="PAIEMENTS",
            extra={"demande_id": demande_id, "admin_id": admin_id},
        )
        return False

    rowcount = db_execute(
        """
        UPDATE paiements_attente
        SET statut = 'valide', date_validation = CURRENT_TIMESTAMP, admin_id = ?
        WHERE id = ? AND statut = 'en_attente'
        """,
        params=[admin_id, demande_id],
        db_context={"table": "paiements_attente", "operation": "valider"},
    )

    if rowcount is None:
        log_error(
            message="Erreur DB lors de la validation de la demande",
            module="PAIEMENTS",
            extra={"demande_id": demande_id, "admin_id": admin_id},
        )
        return False

    if rowcount == 0:
        log_warning(
            message="Validation impossible (déjà traitée ou inexistante)",
            module="PAIEMENTS",
            extra={"demande_id": demande_id, "admin_id": admin_id},
        )
        return False

    log_info(
        f"Demande #{demande_id} validée par admin {admin_id}",
        "PAIEMENTS",
        extra={"demande_id": demande_id, "admin_id": admin_id},
    )
    return True


def refuser_demande(demande_id, admin_id):
    """Refuse une demande (atomique)."""
    if not isinstance(demande_id, int) or not isinstance(admin_id, int):
        log_warning(
            message="Paramètres invalides pour refuser_demande",
            module="PAIEMENTS",
            extra={"demande_id": demande_id, "admin_id": admin_id},
        )
        return False

    rowcount = db_execute(
        """
        UPDATE paiements_attente
        SET statut = 'refuse', date_validation = CURRENT_TIMESTAMP, admin_id = ?
        WHERE id = ? AND statut = 'en_attente'
        """,
        params=[admin_id, demande_id],
        db_context={"table": "paiements_attente", "operation": "refuser"},
    )

    if rowcount is None:
        log_error(
            message="Erreur DB lors du refus de la demande",
            module="PAIEMENTS",
            extra={"demande_id": demande_id, "admin_id": admin_id},
        )
        return False

    if rowcount == 0:
        log_warning(
            message="Refus impossible (déjà traité ou inexistant)",
            module="PAIEMENTS",
            extra={"demande_id": demande_id, "admin_id": admin_id},
        )
        return False

    log_info(
        f"Demande #{demande_id} refusée par admin {admin_id}",
        "PAIEMENTS",
        extra={"demande_id": demande_id, "admin_id": admin_id},
    )
    return True


def reouvrir_demande(demande_id):
    """
    Remet une demande validée en attente après un échec de crédit Premium.

    Utilisée lorsqu'un paiement a été marqué « valide » mais que le crédit
    n'a pas pu être appliqué : la demande redevient traitante.
    Retourne True si la remise en attente a eu lieu, False sinon.
    """
    if not isinstance(demande_id, int):
        log_warning(
            message="demande_id invalide pour reouvrir_demande",
            module="PAIEMENTS",
            extra={"demande_id": demande_id},
        )
        return False

    rowcount = db_execute(
        """
        UPDATE paiements_attente
        SET statut = 'en_attente', date_validation = NULL, admin_id = NULL
        WHERE id = ? AND statut = 'valide'
        """,
        params=[demande_id],
        db_context={"table": "paiements_attente", "operation": "reouvrir"},
    )

    if not rowcount:
        log_warning(
            message="Réouverture impossible (demande non validée ou inexistante)",
            module="PAIEMENTS",
            extra={"demande_id": demande_id},
        )
        return False

    log_info(
        f"Demande #{demande_id} remise en attente",
        "PAIEMENTS",
        extra={"demande_id": demande_id},
    )
    return True


def compter_demandes_en_attente():
    """Compte les demandes en attente."""
    row = db_fetchone(
        "SELECT COUNT(*) FROM paiements_attente WHERE statut = 'en_attente'",
        db_context={"table": "paiements_attente", "operation": "count"},
    )
    return row[0] if row else 0


def lister_paiements_utilisateur(user_id, limite=50):
    """Retourne un historique borné, composé uniquement de champs existants."""
    from users.database import colonnes_table

    if (isinstance(user_id, bool) or not isinstance(user_id, int) or user_id <= 0
            or isinstance(limite, bool) or not isinstance(limite, int) or not 1 <= limite <= 100):
        return []
    conn = None
    try:
        conn = get_connection()
        colonnes = colonnes_table(conn, "paiements_attente")
        champs = ["id", "abonnement", "montant", "statut", "date_demande", "date_validation",
                  "preuve_photo_id", "admin_id"]
        champs.extend(nom for nom in ("operateur", "reference_externe", "numero_expediteur") if nom in colonnes)
        rows = conn.execute(
            f"SELECT {', '.join(champs)} FROM paiements_attente WHERE user_id = ? ORDER BY id DESC LIMIT ?",
            (user_id, limite),
        ).fetchall()
        return [dict(zip(champs, row, strict=True)) for row in rows]
    except Exception as exc:
        log_error("Impossible de lire l'historique des paiements", "PAIEMENTS", exception=exc,
                  extra={"user_id": user_id})
        return None
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


# =========================================================
# CODES PREMIUM
# =========================================================
def _generer_code_unique(conn, jours, prefix="PREM", max_tentatives=10):
    """Génère un code unique (INSERT ... ON CONFLICT DO NOTHING atomique)."""
    for tentative in range(max_tentatives):
        code = f"{prefix}-" + "".join(
            random.choices(string.ascii_uppercase + string.digits, k=8)
        )
        try:
            cur = conn.execute(
                """
                INSERT INTO codes_premium (code, jours)
                VALUES (?, ?)
                ON CONFLICT (code) DO NOTHING
                """,
                (code, jours),
            )
            rowcount = cur.rowcount if hasattr(cur, "rowcount") else 0
            if rowcount and rowcount > 0:
                return code
            # Collision : on réessaie
            log_warning(
                message=f"Collision de code (tentative {tentative + 1}/{max_tentatives})",
                module="PAIEMENTS",
                extra={"code_fingerprint": _empreinte_code(code)},
            )
        except Exception as e:
            log_error(
                message=f"Erreur INSERT code (tentative {tentative + 1})",
                module="PAIEMENTS",
                exception=e,
            )
    return None


def generer_code(jours, prefix="PREM"):
    """Génère un code Premium unique."""
    if not isinstance(jours, int) or jours <= 0:
        log_warning(
            message="Durée invalide pour generer_code",
            module="PAIEMENTS",
            extra={"jours": jours},
        )
        return None

    conn = None
    try:
        conn = get_connection()
        code = _generer_code_unique(conn, jours, prefix)
        if code:
            conn.commit()
            log_info(
                f"Code généré pour {jours}j",
                "PAIEMENTS",
                extra={"code_fingerprint": _empreinte_code(code), "jours": jours},
            )
        return code
    except Exception as e:
        log_error(
            message="Erreur lors de la génération de code",
            module="PAIEMENTS",
            extra={"jours": jours},
            exception=e,
        )
        return None
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception as e:
                log_warning(
                    message="Impossible de fermer la connexion (generer_code)",
                    module="PAIEMENTS",
                    exception=e,
                )


def generer_lot_codes(jours, quantite):
    """Génère un lot de codes."""
    if not isinstance(quantite, int) or quantite <= 0 or quantite > 100:
        log_warning(
            message="Quantité invalide pour generer_lot_codes",
            module="PAIEMENTS",
            extra={"quantite": quantite},
        )
        return []

    codes = []
    for _ in range(quantite):
        code = generer_code(jours)
        if code:
            codes.append(code)

    log_info(
        f"{len(codes)}/{quantite} codes générés pour {jours}j",
        "PAIEMENTS",
        extra={"jours": jours, "demande": quantite, "succes": len(codes)},
    )
    return codes


def utiliser_code(code, user_id):
    """
    Utilise un code Premium (table codes_premium, format PREM-XXXXXXXX).

    Cette fonction gère UNIQUEMENT les codes "premium" générés par
    generer_code() (table codes_premium). Les codes promo manuels
    (/codepromo) sont gérés par core.codes_promo.

    Retourne {"jours": N} si succès, {"erreur": "..."} sinon.
    """
    if (not isinstance(code, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{2,63}", code.strip())
            or isinstance(user_id, bool) or not isinstance(user_id, int) or user_id <= 0):
        return {"erreur": "Code invalide"}

    code = code.strip().upper()
    conn = None
    try:
        conn = get_connection()
        conn.execute("BEGIN")
        row = conn.execute(
            "SELECT jours, limite_utilisation, utilisations, date_expiration, utilisateur_cible "
            "FROM codes_premium WHERE code = ?", (code,),
        ).fetchone()
        if not row:
            conn.rollback()
            return {"erreur": "Code introuvable"}
        jours, limite, utilisations, expiration, cible = row
        if cible is not None and int(cible) != user_id:
            conn.rollback()
            return {"erreur": "Ce code est réservé à un autre utilisateur"}
        date_kinshasa = datetime.now(timezone(timedelta(hours=1))).date().isoformat()
        if expiration and str(expiration)[:10] < date_kinshasa:
            conn.rollback()
            return {"erreur": "Code expiré"}
        deja_utilise = conn.execute(
            "SELECT 1 FROM codes_premium_utilisations WHERE code = ? AND user_id = ?", (code, user_id)
        ).fetchone()
        if deja_utilise:
            conn.rollback()
            return {"erreur": "Ce code a déjà été utilisé par ton compte"}
        cursor = conn.execute(
            """UPDATE codes_premium
               SET utilisations = COALESCE(utilisations, 0) + 1,
                   utilise = CASE WHEN COALESCE(utilisations, 0) + 1 >= limite_utilisation THEN 1 ELSE 0 END,
                   utilise_par = CASE WHEN limite_utilisation = 1 THEN ? ELSE utilise_par END,
                   date_utilisation = COALESCE(date_utilisation, CURRENT_TIMESTAMP)
               WHERE code = ? AND COALESCE(utilisations, 0) < limite_utilisation
                 AND (date_expiration IS NULL OR date(date_expiration) >= date('now', '+1 hour'))
                 AND (utilisateur_cible IS NULL OR utilisateur_cible = ?)""",
            (user_id, code, user_id),
        )
        if cursor.rowcount != 1:
            conn.rollback()
            return {"erreur": "Code épuisé ou expiré"}
        conn.execute(
            "INSERT INTO codes_premium_utilisations (code, user_id) VALUES (?, ?)", (code, user_id)
        )
        conn.commit()
    except Exception as e:
        if conn is not None:
            try:
                conn.rollback()
            except Exception:
                pass
        log_error("Erreur DB lors de l'utilisation d'un code", "PAIEMENTS", user_context={"user_id": user_id},
                  extra={"code_fingerprint": _empreinte_code(code)}, exception=e)
        return {"erreur": "Erreur technique. Réessaie."}
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass

    log_info(
        f"Code Premium utilisé : +{jours}j pour {user_id}",
        "PAIEMENTS",
        user_context={"user_id": user_id},
        extra={"code_fingerprint": _empreinte_code(code), "jours": jours},
    )
    return {"jours": jours}


def liberer_code(code, user_id):
    """
    Rend un code Premium de nouveau disponible après un échec de crédit.

    Annule la consommation effectuée par ``utiliser_code`` : le code redevient
    utilisable. Retourne True si la libération a eu lieu, False sinon.
    """
    if (not isinstance(code, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{2,63}", code.strip())
            or isinstance(user_id, bool) or not isinstance(user_id, int) or user_id <= 0):
        return False

    code = code.strip().upper()
    conn = None
    try:
        conn = get_connection()
        conn.execute("BEGIN")
        cursor = conn.execute(
            "DELETE FROM codes_premium_utilisations WHERE code = ? AND user_id = ?", (code, user_id)
        )
        if cursor.rowcount:
            conn.execute(
                """UPDATE codes_premium SET utilisations = MAX(COALESCE(utilisations, 0) - 1, 0),
                       utilise = CASE WHEN MAX(COALESCE(utilisations, 0) - 1, 0) >= limite_utilisation THEN 1 ELSE 0 END,
                       utilise_par = CASE WHEN limite_utilisation = 1 THEN NULL ELSE utilise_par END,
                       date_utilisation = CASE WHEN MAX(COALESCE(utilisations, 0) - 1, 0) = 0 THEN NULL ELSE date_utilisation END
                   WHERE code = ?""", (code,),
            )
        else:
            # Compatibilité : codes antérieurs à la table des utilisations.
            cursor = conn.execute(
                """UPDATE codes_premium SET utilise = 0, utilisations = 0,
                       utilise_par = NULL, date_utilisation = NULL
                   WHERE code = ? AND utilise = 1 AND utilise_par = ?""", (code, user_id),
            )
        if cursor.rowcount != 1:
            conn.rollback()
            log_warning("Libération impossible (usage introuvable)", "PAIEMENTS",
                        user_context={"user_id": user_id}, extra={"code_fingerprint": _empreinte_code(code)})
            return False
        conn.commit()
    except Exception as e:
        if conn is not None:
            try:
                conn.rollback()
            except Exception:
                pass
        log_error("Échec de libération d'un code", "PAIEMENTS", exception=e,
                  user_context={"user_id": user_id}, extra={"code_fingerprint": _empreinte_code(code)})
        return False
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass

    log_info(
        "Code Premium libéré",
        "PAIEMENTS",
        user_context={"user_id": user_id},
        extra={"code_fingerprint": _empreinte_code(code)},
    )
    return True


def get_codes_disponibles(limite=50):
    """Récupère les codes non utilisés."""
    conn = None
    try:
        conn = get_connection()
        cur = conn.execute(
            """
            SELECT * FROM codes_premium
            WHERE utilise = 0
              AND (date_expiration IS NULL OR date(date_expiration) >= date('now', '+1 hour'))
            ORDER BY date_creation DESC
            LIMIT ?
            """,
            (limite,),
        )
        rows = cur.fetchall()
        columns = [d[0] for d in cur.description]
        return [dict(zip(columns, r)) for r in rows]
    except Exception as e:
        log_error(
            message="Impossible de récupérer les codes disponibles",
            module="PAIEMENTS",
            exception=e,
        )
        return []
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


def get_codes_utilises(limite=50):
    """Récupère les codes utilisés."""
    conn = None
    try:
        conn = get_connection()
        cur = conn.execute(
            """
            SELECT * FROM codes_premium
            WHERE utilise = 1
            ORDER BY date_utilisation DESC
            LIMIT ?
            """,
            (limite,),
        )
        rows = cur.fetchall()
        columns = [d[0] for d in cur.description]
        return [dict(zip(columns, r)) for r in rows]
    except Exception as e:
        log_error(
            message="Impossible de récupérer les codes utilisés",
            module="PAIEMENTS",
            exception=e,
        )
        return []
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


def compter_codes_disponibles():
    """Compte les codes non utilisés."""
    row = db_fetchone(
        "SELECT COUNT(*) FROM codes_premium WHERE utilise = 0",
        db_context={"table": "codes_premium", "operation": "count"},
    )
    return row[0] if row else 0
