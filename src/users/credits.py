"""Crédits de jours Premium appliqués de façon atomique et idempotente."""
from datetime import datetime

from core.utils.logs import log_error, log_info
from users.database import db_execute, db_fetchall, get_connection

_TABLE_SQL = """
    CREATE TABLE IF NOT EXISTS credits_premium (
        reference TEXT PRIMARY KEY,
        user_id INTEGER NOT NULL,
        jours INTEGER NOT NULL,
        source TEXT,
        date_creation TEXT DEFAULT CURRENT_TIMESTAMP,
        statut TEXT DEFAULT 'applique'
    )
"""


def _assurer_table():
    """Crée la table de crédits, en faisant échouer explicitement l’opération."""
    if db_execute(
        _TABLE_SQL,
        db_context={"table": "credits_premium", "operation": "create"},
    ) is None:
        raise RuntimeError("Impossible de créer la table credits_premium")


def deja_credite(reference):
    """True si cette référence existe déjà dans le registre des crédits."""
    _assurer_table()
    rows = db_fetchall(
        "SELECT 1 FROM credits_premium WHERE reference = ?",
        params=[reference],
        db_context={"table": "credits_premium", "operation": "check"},
    )
    return bool(rows)


def _assurer_colonne_statut_credit():
    """Migre les anciennes tables et ne masque pas une panne SQL quelconque."""
    if getattr(_assurer_colonne_statut_credit, "_verifie", False):
        return
    from users.database import colonnes_table
    conn = None
    try:
        conn = get_connection()
        colonnes = colonnes_table(conn, "credits_premium")
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception as close_error:
                log_error("Fermeture de connexion de crédit impossible", "CREDITS", exception=close_error)
    if "statut" in colonnes:
        _assurer_colonne_statut_credit._verifie = True
        return
    resultat = db_execute(
        "ALTER TABLE credits_premium ADD COLUMN statut TEXT DEFAULT 'applique'",
        params=[],
        db_context={"table": "credits_premium", "operation": "migration_statut"},
    )
    if resultat is None:
        # Le helper historique transforme les erreurs SQL en None. Vérifier
        # explicitement si une autre instance a déjà appliqué la migration.
        conn = None
        try:
            conn = get_connection()
            colonnes = colonnes_table(conn, "credits_premium")
        finally:
            if conn is not None:
                try:
                    conn.close()
                except Exception as close_error:
                    log_error("Fermeture de connexion de crédit impossible", "CREDITS", exception=close_error)
        if "statut" not in colonnes:
            raise RuntimeError("Impossible d’ajouter la colonne statut à credits_premium")
    _assurer_colonne_statut_credit._verifie = True


def crediter_premium(reference, user_id, jours, source="inconnue", audit_admin_id=None):
    """Ajoute les jours une seule fois, dans la même transaction que la référence.

    Retourne ``ok`` si appliqué, ``deja`` si la référence existe et ``echec``
    si les paramètres, l’utilisateur ou la base empêchent l’opération.
    """
    if (
        not isinstance(reference, str)
        or not reference.strip()
        or not isinstance(user_id, int)
        or isinstance(user_id, bool)
        or not isinstance(jours, int)
        or isinstance(jours, bool)
        or jours <= 0
        or (audit_admin_id is not None and (
            not isinstance(audit_admin_id, int) or isinstance(audit_admin_id, bool) or audit_admin_id <= 0
        ))
    ):
        return "echec"

    conn = None
    transaction_ouverte = False
    try:
        _assurer_table()
        _assurer_colonne_statut_credit()
        conn = get_connection()
        conn.execute("BEGIN")
        transaction_ouverte = True
        insertion = conn.execute(
            "INSERT INTO credits_premium (reference, user_id, jours, source, statut) "
            "VALUES (?, ?, ?, ?, 'en_cours') ON CONFLICT(reference) DO NOTHING",
            (reference, user_id, jours, source),
        )
        if insertion.rowcount == 0:
            conn.rollback()
            transaction_ouverte = False
            return "deja"

        maintenant = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        mise_a_jour = conn.execute(
            """
            UPDATE utilisateurs
            SET status = 'premium',
                premium_depuis = CASE
                    WHEN status = 'premium'
                         AND date_expiration IS NOT NULL
                         AND datetime(date_expiration) IS NOT NULL
                         AND datetime(date_expiration) > datetime(?)
                         AND premium_depuis IS NOT NULL
                    THEN premium_depuis
                    ELSE ?
                END,
                date_expiration = datetime(
                    CASE
                        WHEN status = 'premium'
                             AND date_expiration IS NOT NULL
                             AND datetime(date_expiration) IS NOT NULL
                             AND datetime(date_expiration) > datetime(?)
                        THEN datetime(date_expiration)
                        ELSE datetime(?)
                    END,
                    ?
                )
            WHERE user_id = ?
            """,
            (maintenant, maintenant, maintenant, maintenant, f"+{jours} days", user_id),
        )
        if mise_a_jour.rowcount == 0:
            conn.rollback()
            transaction_ouverte = False
            return "echec"

        conn.execute(
            "UPDATE credits_premium SET statut = 'applique' WHERE reference = ?",
            (reference,),
        )
        if audit_admin_id is not None:
            conn.execute(
                "INSERT INTO logs_admin (admin_id, action, details) VALUES (?, 'offrir_premium', ?)",
                (audit_admin_id, f"user_id={user_id}; jours={jours}; reference={reference[:80]}"),
            )
        conn.commit()
        transaction_ouverte = False
        log_info(f"Crédit appliqué : +{jours}j pour {user_id} ({reference})", "CREDITS")
        return "ok"
    except Exception as exc:
        if conn is not None and transaction_ouverte:
            try:
                conn.rollback()
            except Exception as rollback_error:
                log_error("Rollback du crédit Premium impossible", "CREDITS", exception=rollback_error)
        log_error(f"Échec du crédit Premium ({reference})", "CREDITS", exception=exc)
        return "echec"
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception as close_error:
                log_error("Fermeture de connexion de crédit impossible", "CREDITS", exception=close_error)
