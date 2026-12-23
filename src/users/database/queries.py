"""Helpers SQL standardisés et requêtes strictes."""

import re

from core.utils.logs import log_error, log_warning
from users.database.connection import get_connection
from users.database.exceptions import DatabaseError

_NOM_TABLE_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def _fermer(conn, db_context):
    if conn is not None:
        try:
            conn.close()
        except Exception as exc:
            log_warning(
                message="Impossible de fermer la connexion DB",
                module="DATABASE",
                db_context=db_context,
                exception=exc,
            )


def db_execute(query, params=None, db_context=None, commit=True):
    ctx = dict(db_context or {})
    ctx.setdefault("query", query)
    ctx.setdefault("params", params)
    conn = None
    try:
        conn = get_connection()
        cur = conn.execute(query, params or [])
        if commit:
            conn.commit()
        return cur.rowcount if hasattr(cur, "rowcount") else 0
    except Exception as exc:
        log_error(message="Échec d'exécution SQL", module="DATABASE", db_context=ctx, exception=exc)
        return None
    finally:
        _fermer(conn, ctx)


def db_fetchone(query, params=None, db_context=None):
    ctx = dict(db_context or {})
    ctx.setdefault("query", query)
    ctx.setdefault("params", params)
    conn = None
    try:
        conn = get_connection()
        return conn.execute(query, params or []).fetchone()
    except Exception as exc:
        log_error(message="Échec de lecture SQL (fetchone)", module="DATABASE", db_context=ctx, exception=exc)
        return None
    finally:
        _fermer(conn, ctx)


def db_fetchall(query, params=None, db_context=None):
    ctx = dict(db_context or {})
    ctx.setdefault("query", query)
    ctx.setdefault("params", params)
    conn = None
    try:
        conn = get_connection()
        return conn.execute(query, params or []).fetchall()
    except Exception as exc:
        ctx.setdefault("cause", repr(exc))
        log_error(message="Échec de lecture SQL (fetchall)", module="DATABASE", db_context=ctx, exception=exc)
        raise DatabaseError(
            f"Échec de lecture SQL (fetchall): {type(exc).__name__}: {exc} | query={query} | params={params!r}"
        ) from exc
    finally:
        _fermer(conn, ctx)


def colonnes_table(conn, table):
    """Retourne les colonnes d'une table sans jamais renvoyer un ensemble vide.

    Le driver de production refuse ``PRAGMA table_info``; on interroge donc la
    fonction table ``pragma_table_info('table')`` puis, en repli, un
    ``SELECT * ... LIMIT 0`` dont on lit ``cur.description``. Si les deux voies
    échouent, ``DatabaseError`` est levée : un ensemble vide ferait croire à une
    colonne absente et annoncerait un effacement RGPD sans suppression réelle.
    """
    if not isinstance(table, str) or not _NOM_TABLE_RE.match(table):
        raise DatabaseError(f"Nom de table invalide: {table!r}")
    ctx = {"table": table, "operation": "inspect_schema"}
    try:
        lignes = conn.execute(f"SELECT name FROM pragma_table_info('{table}')").fetchall()
        colonnes = {ligne[0] for ligne in lignes}
        if colonnes:
            return colonnes
    except Exception as exc:
        ctx["cause"] = repr(exc)
    try:
        curseur = conn.execute(f"SELECT * FROM {table} LIMIT 0")
        colonnes = {description[0] for description in curseur.description}
        if colonnes:
            return colonnes
    except Exception as exc:
        ctx.setdefault("cause", repr(exc))
    log_error(message="Échec de l'introspection des colonnes", module="DATABASE", db_context=ctx)
    raise DatabaseError(f"Impossible de lire les colonnes de la table {table}")


def db_fetchone_dict(query, params=None, db_context=None):
    ctx = dict(db_context or {})
    ctx.setdefault("query", query)
    ctx.setdefault("params", params)
    conn = None
    try:
        conn = get_connection()
        cur = conn.execute(query, params or [])
        row = cur.fetchone()
        if row is None:
            return None
        columns = [desc[0] for desc in cur.description]
        return dict(zip(columns, row))
    except Exception as exc:
        log_error(message="Échec de lecture SQL (fetchone_dict)", module="DATABASE", db_context=ctx, exception=exc)
        return None
    finally:
        _fermer(conn, ctx)


def db_fetchone_dict_strict(query, params=None, db_context=None):
    """Retourne une ligne nommée; lève DatabaseError si la lecture échoue."""
    ctx = dict(db_context or {})
    ctx.setdefault("query", query)
    ctx.setdefault("params", params)
    conn = None
    try:
        conn = get_connection()
        cur = conn.execute(query, params or [])
        row = cur.fetchone()
        if row is None:
            return None
        columns = [desc[0] for desc in cur.description]
        return dict(zip(columns, row))
    except Exception as exc:
        log_error(message="Échec de lecture SQL (fetchone_dict_strict)", module="DATABASE", db_context=ctx, exception=exc)
        raise DatabaseError(str(exc)) from exc
    finally:
        _fermer(conn, ctx)


def db_fetchone_strict(query, params=None, db_context=None):
    ctx = dict(db_context or {})
    ctx.setdefault("query", query)
    ctx.setdefault("params", params)
    conn = None
    try:
        conn = get_connection()
        return conn.execute(query, params or []).fetchone()
    except Exception as exc:
        log_error(message="Échec de lecture SQL (fetchone_strict)", module="DATABASE", db_context=ctx, exception=exc)
        raise DatabaseError(str(exc)) from exc
    finally:
        _fermer(conn, ctx)
