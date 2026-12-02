# users/credits.py
"""
Crédits de jours Premium, idempotents.

Chaque crédit a une RÉFÉRENCE unique (ex. "paiement:42", "code:PREM-XXXX",
"parrainage:123"). Un même crédit ne peut être appliqué qu'une seule fois,
même si la demande est répétée ou faite en parallèle.

Principe : on réserve la référence AVANT d'ajouter les jours. Si l'ajout
échoue, la réservation est libérée pour permettre une nouvelle tentative.
"""
from users.database import db_execute, db_fetchone
from core.utils.logs import log_error, log_info

_TABLE_SQL = """
    CREATE TABLE IF NOT EXISTS credits_premium (
        reference TEXT PRIMARY KEY,
        user_id INTEGER NOT NULL,
        jours INTEGER NOT NULL,
        source TEXT,
        date_creation TEXT DEFAULT CURRENT_TIMESTAMP
    )
"""


def _assurer_table():
    db_execute(_TABLE_SQL, db_context={"table": "credits_premium", "operation": "create"})


def deja_credite(reference):
    """True si cette référence a déjà été créditée."""
    _assurer_table()
    row = db_fetchone(
        "SELECT 1 FROM credits_premium WHERE reference = ?",
        params=[reference],
        db_context={"table": "credits_premium", "operation": "check"},
    )
    return row is not None


def crediter_premium(reference, user_id, jours, source="inconnue"):
    """Crédite `jours` une seule fois pour `reference`.

    La référence est d'abord réservée en statut « en_cours », puis marquée
    « applique » une fois les jours accordés. Un plantage entre les deux
    laisse donc une ligne « en_cours » reprise au prochain appel, au lieu
    d'une référence créditée sans jours accordés.

    Retourne :
      "ok"    : crédit appliqué maintenant
      "deja"  : déjà crédité auparavant (rien n'a été ajouté)
      "echec" : impossible (paramètres invalides, base ou ajout en erreur)
    """
    if not reference or not isinstance(user_id, int) or not isinstance(jours, int) or jours <= 0:
        return "echec"

    _assurer_table()
    _assurer_colonne_statut_credit()

    # 1. Réserver la référence en la marquant « en_cours » : une seule
    #    insertion peut réussir (clé primaire). En cas de conflit, on ne
    #    reprend que si la tentative précédente ne s'est jamais terminée.
    reserve = db_execute(
        "INSERT INTO credits_premium (reference, user_id, jours, source, statut) "
        "VALUES (?, ?, ?, ?, 'en_cours') "
        "ON CONFLICT(reference) DO UPDATE SET statut = 'en_cours' "
        "WHERE statut = 'en_cours'",
        params=[reference, user_id, jours, source],
        db_context={"table": "credits_premium", "operation": "reserve"},
    )
    if reserve is None:
        return "echec"
    if reserve == 0:
        return "deja"

    # 2. Appliquer le crédit
    from users.account_base import ajouter_jours_premium
    try:
        ok = ajouter_jours_premium(user_id, jours)
    except Exception as e:
        ok = False
        log_error(f"Ajout Premium en erreur ({reference})", "CREDITS", exception=e)

    if not ok:
        # 3. Libérer la réservation : une nouvelle tentative sera possible
        db_execute(
            "DELETE FROM credits_premium WHERE reference = ?",
            params=[reference],
            db_context={"table": "credits_premium", "operation": "release"},
        )
        return "echec"

    # 4. Marquer le crédit comme appliqué
    db_execute(
        "UPDATE credits_premium SET statut = 'applique' WHERE reference = ?",
        params=[reference],
        db_context={"table": "credits_premium", "operation": "apply"},
    )

    log_info(f"Crédit appliqué : +{jours}j pour {user_id} ({reference})", "CREDITS")
    return "ok"


def _assurer_colonne_statut_credit():
    """Ajoute la colonne `statut` à `credits_premium` si elle n'existe pas."""
    if getattr(_assurer_colonne_statut_credit, "_verifie", False):
        return
    try:
        db_execute(
            "ALTER TABLE credits_premium ADD COLUMN statut TEXT",
            params=[],
            db_context={"table": "credits_premium", "operation": "migration_statut"},
        )
    except Exception:
        # Colonne déjà présente : rien à faire.
        pass
    _assurer_colonne_statut_credit._verifie = True
