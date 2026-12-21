from users.database import get_connection
from users.database.exceptions import DatabaseError
from core.utils.logs import log_error, log_warning


def _fermer(conn):
    if conn is not None:
        try:
            conn.close()
        except Exception as exc:
            log_warning("Impossible de fermer la connexion utilisateur", "ACCOUNTS", exception=exc)


def activer_notifications(user_id):
    """Active les notifications pour un utilisateur."""
    conn = None
    try:
        conn = get_connection()
        cur = conn.execute(
            "UPDATE utilisateurs SET notifications_actives = 1 WHERE user_id = ?",
            (user_id,),
        )
        conn.commit()
        return cur.rowcount > 0
    except Exception as exc:
        log_error(f"Impossible d'activer les notifications de {user_id}", "ACCOUNTS", exception=exc)
        return False
    finally:
        _fermer(conn)


def desactiver_notifications(user_id):
    """Désactive les notifications pour un utilisateur."""
    conn = None
    try:
        conn = get_connection()
        cur = conn.execute(
            "UPDATE utilisateurs SET notifications_actives = 0 WHERE user_id = ?",
            (user_id,),
        )
        conn.commit()
        return cur.rowcount > 0
    except Exception as exc:
        log_error(f"Impossible de désactiver les notifications de {user_id}", "ACCOUNTS", exception=exc)
        return False
    finally:
        _fermer(conn)


def get_utilisateurs_notifies():
    """Retourne la liste des utilisateurs qui ont activé les notifications."""
    conn = None
    try:
        conn = get_connection()
        rows = conn.execute(
            "SELECT user_id FROM utilisateurs WHERE notifications_actives = 1"
        ).fetchall()
        return [row[0] for row in rows]
    except Exception as exc:
        log_error(
            "Impossible de récupérer les utilisateurs notifiés",
            "ACCOUNTS",
            db_context={
                "fonction": "get_utilisateurs_notifies",
                "query": "SELECT user_id FROM utilisateurs WHERE notifications_actives = 1",
            },
            exception=exc,
        )
        raise DatabaseError(
            f"Impossible de récupérer les utilisateurs notifiés: {type(exc).__name__}: {exc}"
        ) from exc
    finally:
        _fermer(conn)


def get_tous_utilisateurs():
    """Retourne la liste de tous les utilisateurs enregistrés."""
    conn = None
    try:
        conn = get_connection()
        rows = conn.execute("SELECT user_id FROM utilisateurs").fetchall()
        return [row[0] for row in rows]
    except Exception as exc:
        log_error("Impossible de récupérer tous les utilisateurs", "ACCOUNTS", exception=exc)
        raise DatabaseError("Impossible de récupérer tous les utilisateurs") from exc
    finally:
        _fermer(conn)
