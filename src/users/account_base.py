# users/account_base.py
"""
Gestion de base des comptes utilisateurs.
- set_premium et ajouter_jours_premium sont UNIFIÉS (cumulables)
- Parsing de dates robuste (multi-format)
- Logs enrichis avec contexte utilisateur
"""

from datetime import datetime, timedelta

from core.utils.logs import log_error, log_info, log_warning
from users.database import (
    DatabaseError,
    db_execute,
    db_fetchall,
    db_fetchone,
    db_fetchone_dict_strict,
    db_fetchone_strict,
    get_connection,
)

# =========================================================
# PARSING DE DATES ROBUSTE
# =========================================================
_FORMATS_DATE = [
    "%Y-%m-%d %H:%M:%S.%f",   # 2026-11-20 20:38:00.123456
    "%Y-%m-%d %H:%M:%S",      # 2026-11-20 20:38:00
    "%Y-%m-%d %H:%M",         # 2026-11-20 20:38
    "%Y-%m-%dT%H:%M:%S",      # 2026-11-20T20:38:00
    "%Y-%m-%dT%H:%M:%S.%f",   # 2026-11-20T20:38:00.123456
    "%Y-%m-%d",               # 2026-11-20
]


def _parser_date(date_str):
    """
    Parse une date au format string vers datetime.
    Retourne None si aucun format ne fonctionne.
    """
    if not date_str:
        return None
    if isinstance(date_str, datetime):
        return date_str
    try:
        for fmt in _FORMATS_DATE:
            try:
                return datetime.strptime(str(date_str), fmt)
            except ValueError:
                continue
    except Exception as e:
        log_warning(
            message="Impossible de parser une date",
            module="ACCOUNTS",
            extra={"date_str": str(date_str)[:50]},
            exception=e,
        )
    return None


# =========================================================
# LECTURE UTILISATEUR
# =========================================================
def utilisateur_existe(user_id):
    """Vérifie si un utilisateur existe."""
    if not isinstance(user_id, int):
        log_warning(
            message="user_id invalide pour utilisateur_existe",
            module="ACCOUNTS",
            extra={"user_id": user_id},
        )
        return False
    row = db_fetchone_strict(
        "SELECT 1 FROM utilisateurs WHERE user_id = ?",
        params=[user_id],
        db_context={"table": "utilisateurs", "operation": "exists"},
    )
    return row is not None


def get_user_info(user_id):
    """Récupère toutes les infos d'un utilisateur sous forme de dict."""
    if not isinstance(user_id, int):
        log_warning(
            message="user_id invalide pour get_user_info",
            module="ACCOUNTS",
            extra={"user_id": user_id},
        )
        return None
    return db_fetchone_dict_strict(
        "SELECT * FROM utilisateurs WHERE user_id = ?",
        params=[user_id],
        db_context={"table": "utilisateurs", "operation": "read"},
    )


def get_user_status(user_id):
    """Retourne (status, date_expiration) ou ('free', None)."""
    info = get_user_info(user_id)
    if not info:
        return "free", None
    return info.get("status", "free"), info.get("date_expiration")


def compter_utilisateurs_par_statut():
    """Compte les comptes et Premium actifs à l'instant de la requête."""
    conn = None
    try:
        conn = get_connection()
        total = conn.execute("SELECT COUNT(*) FROM utilisateurs").fetchone()[0]
        premium = conn.execute(
            """SELECT COUNT(*) FROM utilisateurs
               WHERE lower(status) = 'premium'
                 AND datetime(date_expiration) > datetime('now', '+1 hour')"""
        ).fetchone()[0]
        gratuit = conn.execute(
            "SELECT COUNT(*) FROM utilisateurs WHERE lower(COALESCE(status, 'free')) = 'free'"
        ).fetchone()[0]
        return {"total": int(total or 0), "premium": int(premium or 0),
                "gratuit": int(gratuit or 0), "expire": max(int(total or 0) - int(premium or 0) - int(gratuit or 0), 0)}
    except Exception as exc:
        log_error("Impossible de compter les comptes par statut", "ACCOUNTS", exception=exc)
        return None
    finally:
        if conn is not None:
            conn.close()


def abonnes_par_periode(periode="mensuel"):
    """Retourne une série quotidienne (inscriptions et Premium connus) pour 7/30/90 jours.

    La base ne conserve pas les transitions historiques Premium. Le churn retourné
    est donc un proxy calculé depuis les dates d'expiration encore présentes.
    """
    fenetres = {"journalier": 7, "hebdomadaire": 30, "mensuel": 90}
    if not isinstance(periode, str) or periode not in fenetres:
        return None
    from datetime import timedelta, timezone

    aujourd_hui = datetime.now(timezone(timedelta(hours=1))).date()
    debut = aujourd_hui - timedelta(days=fenetres[periode] - 1)
    conn = None
    try:
        conn = get_connection()
        comptes = conn.execute(
            """SELECT date(date_inscription), date(date_expiration), lower(COALESCE(status, 'free')),
                      date(premium_depuis)
               FROM utilisateurs"""
        ).fetchall()
        serie = []
        for offset in range(fenetres[periode]):
            jour = debut + timedelta(days=offset)
            jour_txt = jour.isoformat()
            nouveaux = sum(1 for r in comptes if r[0] == jour_txt)
            expirations = sum(1 for r in comptes if r[1] == jour_txt and r[2] != "premium")
            premium_actifs_connus = sum(
                1 for r in comptes if r[2] == "premium" and r[3] and r[3] <= jour_txt
                and r[1] and r[1] >= jour_txt
            )
            inscrits_cumules = sum(1 for r in comptes if r[0] and r[0] <= jour_txt)
            serie.append({"jour": jour_txt, "nouveaux": nouveaux,
                          "churn_estime": expirations, "comptes_inscrits_cumules": inscrits_cumules,
                          "premium_actifs_connus": premium_actifs_connus})
        return serie
    except Exception as exc:
        log_error("Impossible de calculer la croissance des abonnés", "ACCOUNTS", exception=exc)
        return None
    finally:
        if conn is not None:
            conn.close()


def _lire_info_strict(user_id):
    """Lit les champs utiles d'un utilisateur. Lève DatabaseError en cas de panne.

    Contrairement à get_user_info (qui renvoie None en cas d'erreur), cette
    fonction permet de distinguer « utilisateur introuvable » et « base en panne »
    avant une écriture.
    """
    row = db_fetchone_strict(
        "SELECT status, date_expiration, first_name, premium_depuis FROM utilisateurs WHERE user_id = ?",
        params=[user_id],
        db_context={"table": "utilisateurs", "operation": "read_strict"},
    )
    if row is None:
        return None
    return {
        "status": row[0] or "free",
        "date_expiration": row[1],
        "first_name": row[2],
        "premium_depuis": row[3],
    }


# =========================================================
# ENREGISTREMENT
# =========================================================
def enregistrer_utilisateur(user_id, username, first_name):
    """
    Enregistre un nouvel utilisateur (idempotent).
    Retourne True si créé, False si déjà existant ou échec.
    """
    if not isinstance(user_id, int):
        log_warning(
            message="user_id invalide pour enregistrer_utilisateur",
            module="ACCOUNTS",
            extra={"user_id": user_id},
        )
        return False

    if utilisateur_existe(user_id):
        return False

    rowcount = db_execute(
        """
        INSERT INTO utilisateurs (user_id, username, first_name, status)
        VALUES (?, ?, ?, 'free')
        ON CONFLICT (user_id) DO NOTHING
        """,
        params=[user_id, username or "", first_name or ""],
        db_context={"table": "utilisateurs", "operation": "insert"},
    )
    if rowcount and rowcount > 0:
        log_info(
            f"Nouvel utilisateur enregistré : {first_name} ({user_id})",
            "ACCOUNTS",
            user_context={"user_id": user_id, "user_name": first_name, "username": username},
        )
        return True
    return False


# =========================================================
# GESTION PREMIUM (UNIFIÉE)
# =========================================================
def _calculer_nouvelle_expiration(expiration_actuelle, status_actuel, jours_a_ajouter):
    """
    Calcule la nouvelle date d'expiration :
    - Si l'utilisateur est encore Premium et sa date est dans le futur :
      on ajoute les jours à la date existante (cumul)
    - Sinon : on part de maintenant + jours
    """
    maintenant = datetime.now()
    expiration_dt = _parser_date(expiration_actuelle)

    if status_actuel == "premium" and expiration_dt and expiration_dt > maintenant:
        return expiration_dt + timedelta(days=jours_a_ajouter)
    return maintenant + timedelta(days=jours_a_ajouter)


def ajouter_jours_premium(user_id, jours):
    """
    Ajoute X jours de Premium à un utilisateur (cumulable).
    Remplace set_premium dans la majorité des cas.

    La nouvelle date d'expiration est calculée directement dans la requête
    (mise à jour atomique côté base) afin que deux crédits simultanés ne
    perdent plus de jours.
    Retourne True si succès, False sinon.
    """
    if not isinstance(user_id, int) or not isinstance(jours, int) or jours <= 0:
        log_warning(
            message="Paramètres invalides pour ajouter_jours_premium",
            module="ACCOUNTS",
            extra={"user_id": user_id, "jours": jours},
        )
        return False

    try:
        info = _lire_info_strict(user_id)
    except DatabaseError:
        # Panne DB : on n'écrit rien, le crédit sera libéré et pourra être réessayé
        return False
    if not info:
        log_error(
            message="Impossible d'ajouter du premium : utilisateur introuvable",
            module="ACCOUNTS",
            user_context={"user_id": user_id},
            extra={"jours_demandes": jours},
        )
        return False

    maintenant_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    modifier = f"+{jours} days"

    rowcount = db_execute(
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
        params=[maintenant_str, maintenant_str, maintenant_str, maintenant_str, modifier, user_id],
        db_context={"table": "utilisateurs", "operation": "add_premium"},
    )

    if rowcount is None or rowcount == 0:
        log_error(
            message="Échec de la mise à jour premium (0 ligne affectée)",
            module="ACCOUNTS",
            user_context={"user_id": user_id},
            extra={"jours": jours},
        )
        return False

    log_info(
        f"+{jours}j Premium pour {user_id}",
        "ACCOUNTS",
        user_context={"user_id": user_id, "user_name": info.get("first_name")},
        extra={"jours": jours},
    )
    return True


def set_premium(user_id, date_expiration):
    """
    Définit une date d'expiration absolue (admin only).
    ⚠️ Remplace la date existante, ne cumule PAS.
    Préférer ajouter_jours_premium pour les ajouts.
    """
    if not isinstance(user_id, int):
        log_warning(
            message="user_id invalide pour set_premium",
            module="ACCOUNTS",
            extra={"user_id": user_id},
        )
        return False

    if isinstance(date_expiration, datetime):
        date_expiration = date_expiration.strftime("%Y-%m-%d %H:%M:%S")
    else:
        parsed = _parser_date(date_expiration)
        if not parsed:
            log_error(
                message="Date d'expiration invalide pour set_premium",
                module="ACCOUNTS",
                user_context={"user_id": user_id},
                extra={"date_recue": str(date_expiration)},
            )
            return False
        date_expiration = parsed.strftime("%Y-%m-%d %H:%M:%S")

    try:
        info = _lire_info_strict(user_id)
    except DatabaseError:
        return False
    if not info:
        log_error(
            message="Impossible de définir premium : utilisateur introuvable",
            module="ACCOUNTS",
            user_context={"user_id": user_id},
            extra={"date_demandee": date_expiration},
        )
        return False

    rowcount = db_execute(
        """
        UPDATE utilisateurs
        SET status = 'premium',
            premium_depuis = CASE
                WHEN status = 'premium'
                     AND date_expiration IS NOT NULL
                     AND datetime(date_expiration) IS NOT NULL
                     AND datetime(date_expiration) > datetime('now')
                     AND premium_depuis IS NOT NULL
                THEN premium_depuis
                ELSE datetime('now')
            END,
            date_expiration = ?
        WHERE user_id = ?
        """,
        params=[date_expiration, user_id],
        db_context={"table": "utilisateurs", "operation": "set_premium"},
    )

    if rowcount is None or rowcount == 0:
        return False

    log_info(
        f"Utilisateur {user_id} passé en PREMIUM (expire {date_expiration})",
        "ACCOUNTS",
        user_context={"user_id": user_id},
        extra={"ancienne": info.get("date_expiration"), "nouvelle": date_expiration},
    )
    return True


def modifier_duree_abonnement(user_id, jours, action, conn=None):
    """Modifie la date d'expiration Premium pour une action administrateur.

    L'appelant peut transmettre une connexion déjà transactionnelle afin de
    regrouper la modification et son journal d'audit dans le même commit.
    Une prolongation repart de maintenant si l'abonnement est absent/expiré;
    une réduction est refusée si l'abonnement n'est pas actuellement actif.
    """
    if (isinstance(user_id, bool) or not isinstance(user_id, int) or user_id <= 0
            or isinstance(jours, bool) or not isinstance(jours, int) or not 1 <= jours <= 365
            or not isinstance(action, str) or action not in {"prolonger", "raccourcir"}):
        return {"succes": False, "message": "Paramètres de modification invalides"}

    owned = conn is None
    if owned:
        from users.database import get_connection
        conn = get_connection()
    try:
        row = conn.execute(
            "SELECT status, date_expiration, premium_depuis FROM utilisateurs WHERE user_id = ?",
            (user_id,),
        ).fetchone()
        if not row:
            return {"succes": False, "message": "Utilisateur introuvable"}
        status, expiration_brute, premium_depuis = row
        now = datetime.now()
        expiration = _parser_date(expiration_brute)
        if action == "raccourcir":
            if status != "premium" or expiration is None or expiration <= now:
                return {"succes": False, "message": "Seul un abonnement Premium actif peut être raccourci"}
            nouvelle = expiration - timedelta(days=jours)
            nouveau_statut = "premium" if nouvelle > now else "free"
            debut = premium_depuis if nouveau_statut == "premium" else premium_depuis
        else:
            nouvelle = (expiration if status == "premium" and expiration and expiration > now else now)
            nouvelle += timedelta(days=jours)
            nouveau_statut = "premium"
            debut = premium_depuis if status == "premium" and expiration and expiration > now and premium_depuis else now.strftime("%Y-%m-%d %H:%M:%S")

        expiration_txt = nouvelle.strftime("%Y-%m-%d %H:%M:%S")
        cur = conn.execute(
            "UPDATE utilisateurs SET status = ?, date_expiration = ?, premium_depuis = ? WHERE user_id = ?",
            (nouveau_statut, expiration_txt, debut, user_id),
        )
        if cur.rowcount != 1:
            return {"succes": False, "message": "Modification non appliquée"}
        return {"succes": True, "ancienne_expiration": expiration_brute,
                "date_expiration": expiration_txt, "status": nouveau_statut}
    finally:
        if owned:
            conn.close()


def est_premium(user_id):
    """Vérifie si un utilisateur est Premium (parsing robuste)."""
    try:
        row = db_fetchone_strict(
            "SELECT status, date_expiration FROM utilisateurs WHERE user_id = ?",
            params=[user_id], db_context={"table": "utilisateurs", "operation": "premium_check"},
        )
    except DatabaseError:
        return False
    status, expiration = (row[0] or "free", row[1]) if row else ("free", None)
    if status != "premium" or not expiration:
        return False

    expiration_dt = _parser_date(expiration)
    if expiration_dt is None:
        log_warning(
            message="Format de date d'expiration invalide",
            module="ACCOUNTS",
            user_context={"user_id": user_id},
            extra={"date_expiration": str(expiration)},
        )
        return False

    return expiration_dt > datetime.now()


def expirer_premiums():
    """
    Repasse en 'free' les comptes premium dont l'abonnement est terminé.

    Le filtrage est fait en Python via _parser_date (et non en SQL) car les
    dates sont stockées en texte multi-format : une comparaison lexicographique
    ferait expirer à tort '2026-11-20' face à '2026-11-20 08:00:00'.

    Une date_expiration NULL est traitée comme expirée, ce qui est cohérent
    avec est_premium qui renvoie False sans date.

    Retourne le nombre de comptes basculés en 'free'. Lève DatabaseError si au
    moins une écriture a échoué (rowcount None), afin que la journée ne soit pas
    marquée comme traitée et que le job soit retenté au cycle suivant.
    """
    from users.database import DatabaseError

    rows = db_fetchall(
        "SELECT user_id, date_expiration FROM utilisateurs WHERE status = 'premium'",
        db_context={"table": "utilisateurs", "operation": "expiration_premium"},
    )
    if not rows:
        return 0

    maintenant = datetime.now()
    expires = []
    for row in rows:
        user_id = row[0]
        expiration = row[1] if len(row) > 1 else None
        expiration_dt = _parser_date(expiration)
        if expiration_dt is None or expiration_dt <= maintenant:
            expires.append((user_id, expiration))

    bascules = 0
    echecs = 0
    for user_id, expiration_lue in expires:
        rowcount = db_execute(
            "UPDATE utilisateurs SET status = 'free', premium_depuis = NULL "
            "WHERE user_id = ? AND status = 'premium' AND date_expiration IS ?",
            params=[user_id, expiration_lue],
            db_context={"table": "utilisateurs", "operation": "expire_premium"},
        )
        if rowcount is None:
            echecs += 1
        elif rowcount > 0:
            bascules += 1

    if bascules > 0:
        log_info(
            f"{bascules} abonnement(s) premium expiré(s) repassé(s) en free",
            "ACCOUNTS",
            extra={"nb_bascules": bascules},
        )

    if echecs > 0:
        raise DatabaseError(
            f"Échec d'écriture lors de l'expiration premium : {echecs} compte(s) non basculé(s)"
        )

    return bascules


def get_statut_label(user_id):
    """Retourne 'PREMIUM' ou 'FREE'."""
    return "PREMIUM" if est_premium(user_id) else "FREE"


# =========================================================
# LANGUE
# =========================================================
def get_langue(user_id):
    """Récupère la langue d'un utilisateur (fallback 'fr')."""
    row = db_fetchone(
        "SELECT langue FROM utilisateurs WHERE user_id = ?",
        params=[user_id],
        db_context={"table": "utilisateurs", "operation": "get_langue"},
    )
    if row and row[0]:
        return row[0]
    return "fr"


def set_langue(user_id, langue):
    """Change la langue d'un utilisateur.

    Les langues valides sont lues depuis core.translations.LANGUES_DISPONIBLES
    (source unique de vérité) — plus de hardcode ici.
    """
    # Import local pour éviter un cycle au chargement du module
    from core.translations import LANGUES_DISPONIBLES

    if langue not in LANGUES_DISPONIBLES:
        log_warning(
            message="Langue non supportée",
            module="ACCOUNTS",
            user_context={"user_id": user_id},
            extra={
                "langue_demandee": langue,
                "langues_valides": list(LANGUES_DISPONIBLES.keys()),
            },
        )
        return False

    rowcount = db_execute(
        "UPDATE utilisateurs SET langue = ? WHERE user_id = ?",
        params=[langue, user_id],
        db_context={"table": "utilisateurs", "operation": "set_langue"},
    )
    return rowcount is not None and rowcount > 0


def set_preference_mode_nuit(user_id, mode_nuit, economie_data=True):
    """Enregistre les options de rendu compact par utilisateur."""
    if (
        isinstance(user_id, bool)
        or not isinstance(user_id, int)
        or user_id <= 0
        or not isinstance(mode_nuit, bool)
        or not isinstance(economie_data, bool)
    ):
        return False
    rowcount = db_execute(
        """
        INSERT INTO preferences_utilisateur (user_id, mode_nuit, economie_data)
        VALUES (?, ?, ?)
        ON CONFLICT(user_id) DO UPDATE SET
            mode_nuit = excluded.mode_nuit,
            economie_data = excluded.economie_data,
            modifie_le = CURRENT_TIMESTAMP
        """,
        params=[user_id, int(mode_nuit), int(economie_data)],
        db_context={"table": "preferences_utilisateur", "operation": "set_mode_nuit"},
    )
    return rowcount is not None and rowcount > 0


def get_preference_mode_nuit(user_id):
    """Retourne les préférences mode nuit, avec valeurs par défaut prudentes."""
    if isinstance(user_id, bool) or not isinstance(user_id, int) or user_id <= 0:
        return {"mode_nuit": False, "economie_data": False}
    row = db_fetchone(
        "SELECT mode_nuit, economie_data FROM preferences_utilisateur WHERE user_id = ?",
        params=[user_id],
        db_context={"table": "preferences_utilisateur", "operation": "get_mode_nuit"},
    )
    if not row:
        return {"mode_nuit": False, "economie_data": False}
    return {"mode_nuit": bool(row[0]), "economie_data": bool(row[1])}
