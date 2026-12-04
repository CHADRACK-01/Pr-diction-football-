from users.database import get_connection
from core.utils.logs import log_error, log_warning


def _fermer(conn):
    if conn is not None:
        try:
            conn.close()
        except Exception as exc:
            log_warning("Impossible de fermer la connexion de parrainage", "ACCOUNTS", exception=exc)


def get_parrain(user_id):
    """Récupère l'ID du parrain d'un utilisateur."""
    conn = None
    try:
        conn = get_connection()
        result = conn.execute(
            "SELECT parrain_id FROM utilisateurs WHERE user_id = ?", (user_id,)
        ).fetchone()
        return result[0] if result and result[0] else None
    except Exception as exc:
        log_error(f"Impossible de récupérer le parrain de {user_id}", "ACCOUNTS", exception=exc)
        return None
    finally:
        _fermer(conn)


def set_parrain(user_id, parrain_id):
    """Définit une seule fois le parrain ; True uniquement si une ligne est modifiée."""
    if user_id == parrain_id:
        return False
    conn = None
    try:
        conn = get_connection()
        cursor = conn.execute(
            "UPDATE utilisateurs SET parrain_id = ? "
            "WHERE user_id = ? AND parrain_id IS NULL",
            (parrain_id, user_id),
        )
        if cursor.rowcount != 1:
            conn.rollback()
            return False
        conn.commit()
        return True
    except Exception as exc:
        log_error(f"Impossible de définir le parrain de {user_id}", "ACCOUNTS", exception=exc)
        return False
    finally:
        _fermer(conn)


def compter_filleuls(user_id):
    """Compte le nombre de filleuls d'un utilisateur."""
    conn = None
    try:
        conn = get_connection()
        result = conn.execute(
            "SELECT COUNT(*) FROM utilisateurs WHERE parrain_id = ?", (user_id,)
        ).fetchone()
        return result[0] if result else 0
    except Exception as exc:
        log_error(f"Impossible de compter les filleuls de {user_id}", "ACCOUNTS", exception=exc)
        return 0
    finally:
        _fermer(conn)


def get_top_parrains(limite=10):
    """Retourne le classement des meilleurs parrains."""
    conn = None
    try:
        conn = get_connection()
        cur = conn.execute(
            """
            SELECT p.user_id, p.first_name, COUNT(f.user_id) as nb_filleuls
            FROM utilisateurs p
            INNER JOIN utilisateurs f ON f.parrain_id = p.user_id
            GROUP BY p.user_id, p.first_name
            ORDER BY nb_filleuls DESC
            LIMIT ?
            """,
            (limite,),
        )
        rows = cur.fetchall()
        columns = [desc[0] for desc in cur.description]
        return [dict(zip(columns, row)) for row in rows]
    except Exception as exc:
        log_error("Impossible de récupérer le classement des parrains", "ACCOUNTS", exception=exc)
        return []
    finally:
        _fermer(conn)


def get_filleuls(user_id, limite=20):
    """Retourne la liste des filleuls d'un utilisateur."""
    conn = None
    try:
        conn = get_connection()
        cur = conn.execute(
            """
            SELECT user_id, first_name, date_inscription
            FROM utilisateurs WHERE parrain_id = ?
            ORDER BY date_inscription DESC LIMIT ?
            """,
            (user_id, limite),
        )
        rows = cur.fetchall()
        columns = [desc[0] for desc in cur.description]
        return [dict(zip(columns, row)) for row in rows]
    except Exception as exc:
        log_error(f"Impossible de récupérer les filleuls de {user_id}", "ACCOUNTS", exception=exc)
        return []
    finally:
        _fermer(conn)


def get_palier_atteint(nb_filleuls):
    """Retourne le palier atteint en fonction du nombre de filleuls."""
    paliers = [
        (50, 30, "Legende"),
        (20, 15, "Or"),
        (10, 10, "Argent"),
        (5, 7, "Bronze"),
    ]
    for seuil, bonus, nom in paliers:
        if nb_filleuls >= seuil:
            return {"seuil": seuil, "bonus": bonus, "nom": nom}
    return None


def get_prochain_palier(nb_filleuls):
    """Retourne le prochain palier à atteindre."""
    paliers = [
        (5, 7, "Bronze"),
        (10, 10, "Argent"),
        (20, 15, "Or"),
        (50, 30, "Legende"),
    ]
    for seuil, bonus, nom in paliers:
        if nb_filleuls < seuil:
            return {"seuil": seuil, "bonus": bonus, "nom": nom, "restant": seuil - nb_filleuls}
    return None
