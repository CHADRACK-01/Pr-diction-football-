from datetime import datetime

from users.database import DatabaseError, db_fetchone_strict, get_connection
from core.utils.logs import log_info


def _fermer_connexion(conn):
    if conn is not None:
        try:
            conn.close()
        except Exception:
            pass


# =========================================================
# PARAMÈTRES DYNAMIQUES
# =========================================================
def get_parametre(cle, defaut=None):
    """Récupère un paramètre par sa clé (avec gestion d'erreur)."""
    conn = None
    try:
        conn = get_connection()
        result = conn.execute("SELECT valeur FROM parametres WHERE cle = ?", (cle,)).fetchone()
        return result[0] if result else defaut
    except Exception:
        return defaut
    finally:
        if conn is not None:
            conn.close()
def set_parametre(cle, valeur, description=""):
    """Définit ou met à jour un paramètre."""
    conn = None
    try:
        conn = get_connection()
        conn.execute("""
            INSERT INTO parametres (cle, valeur, description, modifie_le)
            VALUES (?, ?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT (cle) DO UPDATE
            SET valeur = excluded.valeur,
                description = excluded.description,
                modifie_le = CURRENT_TIMESTAMP
        """, (cle, str(valeur), description))
        conn.commit()
        return True
    except Exception as e:
        log_info(f"Erreur set_parametre : {e}", "ADMIN")
        return False
    finally:
        _fermer_connexion(conn)

def get_tous_parametres():
    """Récupère tous les paramètres."""
    conn = None
    try:
        conn = get_connection()
        cur = conn.execute("SELECT * FROM parametres ORDER BY cle")
        rows = cur.fetchall()
        columns = [desc[0] for desc in cur.description]
        return [dict(zip(columns, row)) for row in rows]
    except Exception:
        return []


# =========================================================
# ADMINISTRATEURS
# =========================================================
    finally:
        _fermer_connexion(conn)

def est_administrateur(user_id: int) -> bool:
    """
    Indique si ``user_id`` est un administrateur.

    Retourne ``True`` si l'identifiant correspond à ``ADMIN_ID`` ou s'il est
    présent dans la table ``administrateurs``, ``False`` sinon (y compris en
    cas d'erreur de la base de données).
    """
    from config import ADMIN_ID

    if ADMIN_ID is not None and user_id == ADMIN_ID:
        return True
    conn = None
    try:
        conn = get_connection()
        result = conn.execute("SELECT 1 FROM administrateurs WHERE user_id = ?", (user_id,)).fetchone()
        return result is not None
    except Exception:
        return False
    finally:
        _fermer_connexion(conn)

def ajouter_admin(user_id, nom=""):
    """Ajoute un administrateur."""
    conn = None
    try:
        conn = get_connection()
        conn.execute("""
            INSERT INTO administrateurs (user_id, nom)
            VALUES (?, ?)
            ON CONFLICT (user_id) DO NOTHING
        """, (user_id, nom))
        conn.commit()
        return True
    except Exception:
        return False
    finally:
        _fermer_connexion(conn)

def retirer_admin(user_id):
    """Retire un administrateur."""
    conn = None
    try:
        conn = get_connection()
        conn.execute("DELETE FROM administrateurs WHERE user_id = ?", (user_id,))
        conn.commit()
        return True
    except Exception:
        return False
    finally:
        _fermer_connexion(conn)

def get_tous_admins():
    """Récupère tous les administrateurs."""
    conn = None
    try:
        conn = get_connection()
        cur = conn.execute("SELECT * FROM administrateurs ORDER BY ajoute_le")
        rows = cur.fetchall()
        columns = [desc[0] for desc in cur.description]
        return [dict(zip(columns, row)) for row in rows]
    except Exception:
        return []


# =========================================================
# BANNISSEMENTS
# =========================================================
    finally:
        _fermer_connexion(conn)

def est_banni(user_id):
    """Vérifie si un utilisateur est banni.

    Fail-closed : si la base ne répond pas, on considère l'utilisateur comme
    banni plutôt que de laisser passer un utilisateur banni.
    Exception : si la table n'existe pas encore, personne n'est banni.
    """
    try:
        result = db_fetchone_strict(
            "SELECT 1 FROM bannis WHERE user_id = ? "
            "AND (expire_le IS NULL OR datetime(expire_le) > datetime('now'))",
            params=[user_id],
            db_context={"table": "bannis", "operation": "check"},
        )
        return result is not None
    except DatabaseError as e:
        if "no such table" in str(e).lower():
            return False
        return True


def bannir_user(user_id, raison=""):
    """Bannit un utilisateur."""
    conn = None
    try:
        conn = get_connection()
        conn.execute("""
            INSERT INTO bannis (user_id, raison)
            VALUES (?, ?)
            ON CONFLICT (user_id) DO UPDATE SET raison = excluded.raison
        """, (user_id, raison))
        conn.commit()
        return True
    except Exception:
        return False
    finally:
        _fermer_connexion(conn)

def debannir_user(user_id):
    """Débannit un utilisateur."""
    conn = None
    try:
        conn = get_connection()
        conn.execute("DELETE FROM bannis WHERE user_id = ?", (user_id,))
        conn.commit()
        return True
    except Exception:
        return False
    finally:
        _fermer_connexion(conn)

def get_liste_bannis():
    """Récupère la liste des utilisateurs bannis."""
    conn = None
    try:
        conn = get_connection()
        cur = conn.execute("SELECT * FROM bannis ORDER BY banni_le DESC")
        rows = cur.fetchall()
        columns = [desc[0] for desc in cur.description]
        return [dict(zip(columns, row)) for row in rows]
    except Exception:
        return []


# =========================================================
# LOGS ADMIN
# =========================================================
    finally:
        _fermer_connexion(conn)

def log_admin(admin_id, action, details=""):
    """Enregistre une action d'administrateur."""
    conn = None
    try:
        conn = get_connection()
        conn.execute("""
            INSERT INTO logs_admin (admin_id, action, details)
            VALUES (?, ?, ?)
        """, (admin_id, action, details[:500]))
        conn.commit()
    except Exception:
        pass
    finally:
        _fermer_connexion(conn)

def get_logs_admin(limite=20):
    """Récupère les derniers logs administrateur."""
    conn = None
    try:
        conn = get_connection()
        cur = conn.execute("""
            SELECT * FROM logs_admin
            ORDER BY date_action DESC
            LIMIT ?
        """, (limite,))
        rows = cur.fetchall()
        columns = [desc[0] for desc in cur.description]
        return [dict(zip(columns, row)) for row in rows]
    except Exception:
        return []


# =========================================================
# STATISTIQUES GLOBALES
# =========================================================
    finally:
        _fermer_connexion(conn)

def get_stats_globales():
    """Récupère les statistiques globales du bot."""
    stats = {
        'total': 0, 'premium': 0, 'free': 0,
        'nouveaux_7j': 0, 'nouveaux_24h': 0, 'bannis': 0
    }
    conn = None
    try:
        conn = get_connection()
        try:
            maintenant = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            stats['total'] = conn.execute("SELECT COUNT(*) FROM utilisateurs").fetchone()[0]
            stats['premium'] = conn.execute(
                "SELECT COUNT(*) FROM utilisateurs "
                "WHERE status = 'premium' "
                "AND date_expiration IS NOT NULL "
                "AND date_expiration > ?",
                (maintenant,),
            ).fetchone()[0]
            stats['free'] = stats['total'] - stats['premium']
            stats['nouveaux_7j'] = conn.execute("""
                SELECT COUNT(*) FROM utilisateurs
                WHERE date_inscription >= datetime('now', '-7 days')
            """).fetchone()[0]
            stats['nouveaux_24h'] = conn.execute("""
                SELECT COUNT(*) FROM utilisateurs
                WHERE date_inscription >= datetime('now', '-1 day')
            """).fetchone()[0]
        except Exception:
            pass
        
        try:
            stats['bannis'] = conn.execute("SELECT COUNT(*) FROM bannis").fetchone()[0]
        except Exception:
            pass
        
    except Exception:
        pass
    finally:
        _fermer_connexion(conn)
    return stats


def get_liste_utilisateurs(limite=30, seulement_premium=False):
    """Récupère la liste des utilisateurs récents."""
    conn = None
    try:
        conn = get_connection()
        
        if seulement_premium:
            maintenant = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            cur = conn.execute("""
                SELECT user_id, first_name, username, status, date_inscription
                FROM utilisateurs
                WHERE status = 'premium'
                  AND date_expiration IS NOT NULL
                  AND date_expiration > ?
                ORDER BY date_inscription DESC
                LIMIT ?
            """, (maintenant, limite))
        else:
            cur = conn.execute("""
                SELECT user_id, first_name, username, status, date_inscription
                FROM utilisateurs
                ORDER BY date_inscription DESC
                LIMIT ?
            """, (limite,))
        
        rows = cur.fetchall()
        columns = [desc[0] for desc in cur.description]
        return [dict(zip(columns, row)) for row in rows]
    except Exception:
        return []
    finally:
        _fermer_connexion(conn)
