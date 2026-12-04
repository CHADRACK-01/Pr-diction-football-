# core/administration/alertes_live.py
"""Alertes de buts en direct avec déduplication persistante."""

from __future__ import annotations

import html
from typing import Any

from core.adaptateurs.base import FournisseurDonneesSportives
from core.adaptateurs.factory import creer_adaptateur_sportif
from core.utils.logs import log_info, log_error
from users.database import get_connection
from users.account_notifications import get_utilisateurs_notifies


def _initialiser_stockage(conn: Any) -> None:
    """Crée les tables de suivi idempotentes, sans migration externe."""
    conn.execute(
        """CREATE TABLE IF NOT EXISTS alertes_live_scores (
               match_id TEXT PRIMARY KEY,
               buts_total INTEGER NOT NULL DEFAULT 0,
               score_home INTEGER NOT NULL DEFAULT 0,
               score_away INTEGER NOT NULL DEFAULT 0
           )"""
    )
    conn.execute(
        """CREATE TABLE IF NOT EXISTS alertes_live_envoyees (
               match_id TEXT NOT NULL,
               but_no INTEGER NOT NULL,
               user_id INTEGER NOT NULL,
               PRIMARY KEY (match_id, but_no, user_id)
           )"""
    )
    conn.commit()


def _score_precedent(conn: Any, match_id: str) -> int:
    row = conn.execute(
        "SELECT buts_total FROM alertes_live_scores WHERE match_id = ?", (match_id,)
    ).fetchone()
    return int(row[0]) if row else 0


def _deja_envoye(conn: Any, match_id: str, but_no: int, user_id: int) -> bool:
    return conn.execute(
        "SELECT 1 FROM alertes_live_envoyees WHERE match_id = ? AND but_no = ? AND user_id = ?",
        (match_id, but_no, user_id),
    ).fetchone() is not None


def _marquer_envoye(conn: Any, match_id: str, but_no: int, user_id: int) -> None:
    conn.execute(
        "INSERT OR IGNORE INTO alertes_live_envoyees (match_id, but_no, user_id) VALUES (?, ?, ?)",
        (match_id, but_no, user_id),
    )
    conn.commit()


def _enregistrer_score(conn: Any, match_id: str, buts_total: int, score_home: int, score_away: int) -> None:
    conn.execute(
        """INSERT INTO alertes_live_scores (match_id, buts_total, score_home, score_away)
           VALUES (?, ?, ?, ?)
           ON CONFLICT(match_id) DO UPDATE SET buts_total=excluded.buts_total,
             score_home=excluded.score_home, score_away=excluded.score_away""",
        (match_id, buts_total, score_home, score_away),
    )
    conn.commit()


def verifier_buts_live(
    bot: Any,
    fournisseur: FournisseurDonneesSportives | None = None,
) -> int:
    """Détecte les buts et les notifie aux comptes ayant activé les notifications.

    Le marqueur par destinataire n’est ajouté qu’après le succès de ``send_message``.
    Le score global n’avance que si tous les envois de la nouvelle observation ont
    abouti, ce qui permet de réessayer les livraisons échouées au prochain passage.
    """
    if fournisseur is None:
        fournisseur = creer_adaptateur_sportif()

    try:
        resultat = fournisseur.get_matchs_live()
        if not resultat.succes:
            log_error(f"Impossible de récupérer les matchs live : {resultat.erreur}", "ALERTES_LIVE")
            raise RuntimeError("Fournisseur live indisponible")

        destinataires = get_utilisateurs_notifies()
        conn = get_connection()
        try:
            _initialiser_stockage(conn)
            envoyees = 0
            for match in resultat.donnees or []:
                try:
                    fixture = match.get("fixture", {})
                    statut = fixture.get("status", {}).get("short", "")
                    if statut not in {"1H", "HT", "2H", "ET", "BT", "P", "LIVE", "INT", "SUSP"}:
                        continue
                    match_id = fixture.get("id")
                    if match_id is None:
                        continue
                    match_id = str(match_id)
                    teams = match.get("teams", {})
                    goals = match.get("goals", {})
                    home = str(teams.get("home", {}).get("name") or "?")
                    away = str(teams.get("away", {}).get("name") or "?")
                    score_h = int(goals.get("home") or 0)
                    score_a = int(goals.get("away") or 0)
                    buts_total = score_h + score_a
                    precedent = _score_precedent(conn, match_id)
                    if buts_total < precedent:
                        # Correction/régression du score par le fournisseur : resynchroniser sans alerte.
                        _enregistrer_score(conn, match_id, buts_total, score_h, score_a)
                        continue
                    if buts_total == precedent:
                        _enregistrer_score(conn, match_id, buts_total, score_h, score_a)
                        continue

                    score_complet = f"{score_h}-{score_a}"
                    contenu = formater_alerte_but(home, away, score_h, score_a)
                    erreurs_envoi = False
                    for but_no in range(precedent + 1, buts_total + 1):
                        for user_id in destinataires:
                            if _deja_envoye(conn, match_id, but_no, int(user_id)):
                                continue
                            try:
                                bot.send_message(int(user_id), contenu, parse_mode="HTML")
                                _marquer_envoye(conn, match_id, but_no, int(user_id))
                                envoyees += 1
                            except Exception as exc:
                                erreurs_envoi = True
                                log_error("Échec d’envoi d’alerte but Telegram", "ALERTES_LIVE", exception=exc)
                    if not erreurs_envoi:
                        _enregistrer_score(conn, match_id, buts_total, score_h, score_a)
                    log_info(
                        f"Match live : {home} {score_complet} {away}",
                        "ALERTES_LIVE",
                        extra={"match_id": match_id, "score": score_complet},
                    )
                except Exception as exc:
                    log_error("Erreur traitement match live", "ALERTES_LIVE", exception=exc)
            return envoyees
        finally:
            conn.close()
    except Exception as exc:
        log_error("Erreur lors de la vérification des buts live", "ALERTES_LIVE", exception=exc)
        raise


def formater_alerte_but(
    match_home: str,
    match_away: str,
    score_home: int,
    score_away: int,
    buteur: str | None = None,
    minute: int | None = None,
) -> str:
    """Formate une notification HTML en échappant toutes les données externes."""
    minute_str = f" ({int(minute)}')" if minute is not None else ""
    buteur_str = html.escape(str(buteur), quote=False) if buteur else "Buteur inconnu"
    return (
        "⚽ <b>BUT !</b>\n"
        f"{html.escape(str(match_home), quote=False)} {int(score_home)} - {int(score_away)} "
        f"{html.escape(str(match_away), quote=False)}\n"
        f"🎯 {buteur_str}{minute_str}\n\n"
        "📱 Consultez votre pari pour vérifier s'il est validé."
    )
