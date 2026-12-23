# core/utils/logs.py
"""
Système de logs centralisé avec :
- Contexte utilisateur / API / DB enrichi
- Anti-flood par hash (déduplication 60s par défaut)
- Récap horaire des erreurs supprimées
- Envoi Telegram HTML échappé
- Fallback print si Telegram est down
- Détection automatique des handlers depuis la stack
- Métriques d'environnement (uptime, mémoire)
"""

import hashlib
import os
import re
import sys
import threading
import time
import traceback
from collections import deque
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional

import requests

from core.securite import nettoyer_html
from core.utils.anonymisation import masquer_texte

# =========================================================
# IMPORTS CONFIG (tolérants pour éviter les imports circulaires)
# =========================================================
try:
    from config import ADMIN_ID, LOG_DEDUP_WINDOW_SEC, LOG_RECAP_INTERVAL_SEC, TOKEN
except ImportError:
    TOKEN = os.environ.get("TELEGRAM_TOKEN", "")
    ADMIN_ID_RAW = os.environ.get("ADMIN_ID", "").strip()
    try:
        ADMIN_ID = int(ADMIN_ID_RAW) if ADMIN_ID_RAW else None
    except (ValueError, TypeError):
        ADMIN_ID = None
    LOG_DEDUP_WINDOW_SEC = int(os.environ.get("LOG_DEDUP_WINDOW_SEC", "60"))
    LOG_RECAP_INTERVAL_SEC = int(os.environ.get("LOG_RECAP_INTERVAL_SEC", "3600"))

TZ_KINSHASA = timezone(timedelta(hours=1))

# =========================================================
# ÉTAT GLOBAL (anti-flood, métriques, uptime)
# =========================================================
_START_TIME = time.time()
_LOCK = threading.Lock()

# Hash -> timestamp du dernier envoi
_DEDUP_CACHE: Dict[str, float] = {}
# Compteur des erreurs supprimées (module -> count)
_SUPPRIMEES: Dict[str, int] = {}
# Timestamp du dernier récap
_DERNIER_RECAP = time.time()

# File d'attente pour envois async (évite de bloquer)
_FILE_ENVOI: deque = deque(maxlen=500)

# Délai de garde par défaut après un refus HTTP 429 lorsque Telegram ne
# fournit pas d'en-tête Retry-After exploitable (0 = pas de garde).
_RETRY_APRES_DEFAUT = 0.0

# Dernier délai Retry-After demandé par Telegram (0 si aucun).
_DERNIER_RETRY_APRES = 0.0

# Condition et worker uniques qui sérialisent les envois Telegram.
_FILE_ENVOI_COND = threading.Condition()
_FILE_ENVOI_WORKER = None


class _ResultatEnvoi:
    """Résultat d'un envoi placé dans la file, attendu par l'appelant."""

    def __init__(self) -> None:
        self._evenement = threading.Event()
        self.reussi = False

    def definir(self, reussi: bool) -> None:
        self.reussi = reussi
        self._evenement.set()

    def attendre(self, timeout: float = 30.0) -> bool:
        self._evenement.wait(timeout)
        return self.reussi


# =========================================================
# HELPERS INTERNES
# =========================================================
def _hash_erreur(module: str, message: str) -> str:
    """Hash court pour la déduplication."""
    cle = f"{module}|{message[:120]}"
    return hashlib.sha1(cle.encode("utf-8", errors="ignore")).hexdigest()[:16]


def _doit_envoyer(hash_cle: str) -> bool:
    """
    Vérifie si on doit envoyer l'erreur (anti-flood).
    Retourne True si l'erreur n'a pas été envoyée récemment.
    """
    global _DERNIER_RECAP
    maintenant = time.time()
    with _LOCK:
        dernier = _DEDUP_CACHE.get(hash_cle, 0)
        if maintenant - dernier < LOG_DEDUP_WINDOW_SEC:
            # Flood : on incrémente le compteur de supprimées
            _SUPPRIMEES[hash_cle] = _SUPPRIMEES.get(hash_cle, 0) + 1
            return False
        _DEDUP_CACHE[hash_cle] = maintenant

        # Nettoyage du cache si trop gros
        if len(_DEDUP_CACHE) > 1000:
            seuil = maintenant - LOG_DEDUP_WINDOW_SEC * 10
            a_supprimer = [k for k, v in _DEDUP_CACHE.items() if v < seuil]
            for k in a_supprimer:
                del _DEDUP_CACHE[k]

        # Récap périodique
        if maintenant - _DERNIER_RECAP > LOG_RECAP_INTERVAL_SEC and _SUPPRIMEES:
            _envoyer_recap_supprimees()
            _DERNIER_RECAP = maintenant
            _SUPPRIMEES.clear()

    return True


def _extraire_retry_apres(res) -> float:
    """Retourne le délai Retry-After demandé par Telegram (secondes)."""
    try:
        entete = res.headers.get("Retry-After")
    except Exception:
        entete = None
    if not entete:
        return _RETRY_APRES_DEFAUT
    try:
        return max(0.0, float(entete))
    except (TypeError, ValueError):
        return _RETRY_APRES_DEFAUT


def _gerer_echec_envoi(hash_cle: str) -> None:
    """Libère le créneau de déduplication pour pouvoir réessayer l'alerte.

    Un refus HTTP 429 impose un délai de garde (Retry-After) avant de
    réautoriser l'envoi, afin d'éviter la rafale de tentatives au démarrage.
    """
    global _DERNIER_RETRY_APRES
    retry_apres = _DERNIER_RETRY_APRES
    _DERNIER_RETRY_APRES = 0.0
    maintenant = time.time()
    with _LOCK:
        if retry_apres > 0:
            # On re-bloque le hash jusqu'à l'expiration du délai de garde.
            _DEDUP_CACHE[hash_cle] = maintenant - LOG_DEDUP_WINDOW_SEC + retry_apres
        else:
            _DEDUP_CACHE.pop(hash_cle, None)


def _boucle_envoi() -> None:
    """Consomme la file d'envoi : un seul worker sérialise les alertes."""
    while True:
        with _FILE_ENVOI_COND:
            while not _FILE_ENVOI:
                _FILE_ENVOI_COND.wait()
            texte, resultat = _FILE_ENVOI.popleft()
        try:
            reussi = _envoyer_telegram_sync(texte)
        except Exception as e:
            print(f"⚠️ Erreur dans _envoyer_async ({type(e).__name__}).")
            reussi = False
        resultat.definir(reussi)


def _identifiants_contextuels(user_context: Optional[Dict]) -> list[str]:
    """Collecte les valeurs à masquer dans le message et les détails associés."""
    if not user_context:
        return []
    return [
        str(user_context[cle])
        for cle in ("user_id", "chat_id", "username", "user_name")
        if user_context.get(cle) not in (None, "")
    ]


def _masquer(texte: Any, user_context: Optional[Dict] = None) -> str:
    return masquer_texte(str(texte), _identifiants_contextuels(user_context))


def journaliser_minimal(
    niveau: str,
    module: str,
    message: str,
    handler: str | None = None,
    user_context: dict[str, Any] | None = None,
    exception: Exception | None = None,
) -> str:
    """Écrit un résumé court assaini, sans contexte libre ni identifiants."""
    module_sûr = module if isinstance(module, str) and re.fullmatch(r"[A-Za-z0-9_.-]{1,40}", module) else "BOT"
    niveau_sûr = niveau.upper() if isinstance(niveau, str) and niveau.upper() in {"INFO", "WARNING", "ERROR", "CRITICAL"} else "INFO"
    résumé = _masquer(str(message)[:240], user_context)
    handler_sûr = handler if isinstance(handler, str) and re.fullmatch(r"[A-Za-z0-9_.-]{1,60}", handler) else None
    suffixe = f" exception={type(exception).__name__}" if exception is not None else ""
    ligne = f"[{module_sûr}]" + (f"[{handler_sûr}]" if handler_sûr else "") + f" {niveau_sûr}: {résumé}{suffixe}"
    print(ligne)
    return ligne


def _formater_contexte(user_context: Optional[Dict], api_context: Optional[Dict],
                       db_context: Optional[Dict], handler: Optional[str],
                       extra: Optional[Dict]) -> str:
    """Formate les blocs de contexte en HTML Telegram."""
    blocs = []

    if user_context:
        lignes = []
        if user_context.get("user_id"):
            lignes.append("   • ID : <code>[ID_MASQUÉ]</code>")
        if user_context.get("user_name"):
            lignes.append(f"   • Nom : {nettoyer_html(_masquer(user_context['user_name'], user_context))}")
        if user_context.get("username"):
            lignes.append("   • Username : [IDENTIFIANT_MASQUÉ]")
        if user_context.get("chat_id"):
            lignes.append("   • Chat ID : <code>[ID_MASQUÉ]</code>")
        if user_context.get("langue"):
            lignes.append(f"   • Langue : {nettoyer_html(user_context['langue'])}")
        if user_context.get("statut"):
            lignes.append(f"   • Statut : {nettoyer_html(user_context['statut'])}")
        if user_context.get("message_text"):
            msg = _masquer(str(user_context["message_text"])[:200], user_context)
            lignes.append(f"   • Message : <i>\"{nettoyer_html(msg)}\"</i>")
        if user_context.get("command"):
            lignes.append(f"   • Commande : {nettoyer_html(user_context['command'])}")
        if lignes:
            blocs.append("👤 <b>Utilisateur</b>\n" + "\n".join(lignes))

    if api_context:
        lignes = []
        if api_context.get("source"):
            lignes.append(f"   • Source : <b>{nettoyer_html(api_context['source'])}</b>")
        if api_context.get("url"):
            url = str(api_context["url"])[:300]
            lignes.append(f"   • URL : <code>{nettoyer_html(url)}</code>")
        if api_context.get("http_status"):
            lignes.append(f"   • Statut HTTP : <code>{nettoyer_html(api_context['http_status'])}</code>")
        if api_context.get("http_body"):
            body = str(api_context["http_body"])[:200]
            lignes.append(f"   • Réponse : <code>{nettoyer_html(_masquer(body, user_context))}</code>")
        if api_context.get("attempt"):
            lignes.append(f"   • Tentative : {nettoyer_html(api_context['attempt'])}")
        if api_context.get("duration_ms"):
            lignes.append(f"   • Durée : {api_context['duration_ms']} ms")
        if lignes:
            blocs.append("🌐 <b>API externe</b>\n" + "\n".join(lignes))

    if db_context:
        lignes = []
        if db_context.get("query"):
            query = _masquer(str(db_context["query"])[:300], user_context)
            lignes.append(f"   • Requête : <code>{nettoyer_html(query)}</code>")
        if db_context.get("table"):
            lignes.append(f"   • Table : {nettoyer_html(db_context['table'])}")
        if db_context.get("params"):
            params = _masquer(str(db_context["params"])[:200], user_context)
            lignes.append(f"   • Paramètres : <code>{nettoyer_html(params)}</code>")
        if lignes:
            blocs.append("🗄️ <b>Base de données</b>\n" + "\n".join(lignes))

    if handler:
        blocs.append(f"🔧 <b>Handler</b> : <code>{nettoyer_html(handler)}</code>")

    if extra:
        lignes = []
        for k, v in extra.items():
            valeur = _masquer(str(v)[:200], user_context)
            lignes.append(f"   • {nettoyer_html(k)} : {nettoyer_html(valeur)}")
        if lignes:
            blocs.append("📋 <b>Détails</b>\n" + "\n".join(lignes))

    return "\n\n".join(blocs)


def _get_metriques() -> str:
    """Retourne les métriques d'environnement (uptime, mémoire)."""
    lignes = []
    uptime = time.time() - _START_TIME
    jours = int(uptime // 86400)
    heures = int((uptime % 86400) // 3600)
    minutes = int((uptime % 3600) // 60)
    lignes.append(f"   • Uptime : {jours}j {heures}h {minutes}min")

    try:
        import resource
        mem_mo = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
        lignes.append(f"   • Mémoire : {mem_mo:.0f} Mo")
    except ImportError:
        pass

    lignes.append(f"   • Python : {sys.version.split()[0]}")
    lignes.append(f"   • PID : {os.getpid()}")

    return "⚙️ <b>Environnement</b>\n" + "\n".join(lignes)


def _get_handler_depuis_stack() -> Optional[str]:
    """Détecte le handler (fonction appelante) depuis la stack."""
    try:
        stack = traceback.extract_stack()
        # On remonte la stack pour trouver un handler Telegram
        for frame in reversed(stack[:-3]):  # on saute les frames de logs
            nom = frame.name
            if nom.startswith("handle_") or nom.startswith("cmd_") or nom.startswith("traiter_"):
                return nom
    except Exception:
        pass
    return None


def _envoyer_telegram_sync(texte: str) -> bool:
    """Envoie un message à l'admin (synchrone, avec gestion d'erreur)."""
    global _DERNIER_RETRY_APRES
    if not TOKEN:
        print("⚠️ TOKEN manquant : impossible d'envoyer l'alerte Telegram.")
        _DERNIER_RETRY_APRES = 0.0
        return False
    if not ADMIN_ID:
        print("⚠️ ADMIN_ID manquant.")
        _DERNIER_RETRY_APRES = 0.0
        return False
    try:
        url = f"https://api.telegram.org/bot{TOKEN}/sendMessage"
        payload = {
            "chat_id": ADMIN_ID,
            "text": texte[:4000],
            "parse_mode": "HTML",
            "disable_web_page_preview": True,
        }
        res = requests.post(url, json=payload, timeout=5)
        if res.status_code != 200:
            # Ne PAS logguer via log_error (récursion infinie)
            print(f"⚠️ Telegram a refusé le message (HTTP {res.status_code}).")
            if res.status_code == 429:
                _DERNIER_RETRY_APRES = _extraire_retry_apres(res)
            else:
                _DERNIER_RETRY_APRES = 0.0
            return False
        _DERNIER_RETRY_APRES = 0.0
        return True
    except Exception as e:
        # Ne pas afficher {e} : l'exception peut contenir l'URL avec le token du bot
        print(f"⚠️ Impossible d'envoyer l'alerte à l'admin : {type(e).__name__}")
        _DERNIER_RETRY_APRES = 0.0
        return False


def _envoyer_async(texte: str) -> bool:
    """Dépose le message dans la file et renvoie le résultat de l'envoi.

    Un unique thread worker consomme ``_FILE_ENVOI`` : les envois sont donc
    sérialisés (plus un thread daemon par alerte) et plafonnés pendant une
    boucle de redémarrage.
    """
    global _FILE_ENVOI_WORKER
    resultat = _ResultatEnvoi()
    with _FILE_ENVOI_COND:
        if _FILE_ENVOI_WORKER is None or not _FILE_ENVOI_WORKER.is_alive():
            _FILE_ENVOI_WORKER = threading.Thread(target=_boucle_envoi, daemon=True)
            _FILE_ENVOI_WORKER.start()
        _FILE_ENVOI.append((texte, resultat))
        _FILE_ENVOI_COND.notify_all()
    return resultat.attendre()


def _envoyer_recap_supprimees():
    """Envoie un récapitulatif des erreurs supprimées par anti-flood."""
    if not _SUPPRIMEES:
        return
    lignes = ["📊 <b>RÉCAP ANTI-FLOOD</b>\n"]
    lignes.append(f"Fenêtre : {LOG_RECAP_INTERVAL_SEC // 60} min\n")
    for hash_cle, count in _SUPPRIMEES.items():
        lignes.append(f"   • <code>{hash_cle}</code> : {count} occurrence(s) supprimée(s)")
    texte = "\n".join(lignes)
    _envoyer_async(texte)


# =========================================================
# API PUBLIQUE
# =========================================================
def log_info(message: str, module: str = "BOT",
             user_context: dict[str, Any] | None = None,
             api_context: dict[str, Any] | None = None,
             db_context: dict[str, Any] | None = None,
             handler: str | None = None,
             extra: dict[str, Any] | None = None) -> None:
    """Log une information minimale, sans identifiant ajouté au préfixe."""
    journaliser_minimal("INFO", module, message, handler, user_context)


def log_warning(message: str, module: str = "BOT",
                user_context: dict[str, Any] | None = None,
                api_context: dict[str, Any] | None = None,
                db_context: dict[str, Any] | None = None,
                handler: str | None = None,
                exception: Exception | None = None,
                extra: dict[str, Any] | None = None) -> None:
    """Log un avertissement minimal + alerte assainie à l'administration."""
    message = _masquer(str(message)[:240], user_context)
    journaliser_minimal("WARNING", module, message, handler, user_context, exception)

    hash_cle = _hash_erreur(module, message)
    if not _doit_envoyer(hash_cle):
        return

    date_str = datetime.now(TZ_KINSHASA).strftime("%d/%m/%Y à %H:%M:%S")
    handler_final = handler or _get_handler_depuis_stack() or "N/A"

    blocs = [
        f"⚠️ <b>AVERTISSEMENT</b>\n",
        f"📅 {date_str} (Kinshasa)",
        f"🆔 <code>{hash_cle}</code>",
        f"📌 Module : <b>{nettoyer_html(module)}</b>",
    ]

    if handler_final != "N/A":
        blocs.append(f"🔧 Handler : <code>{nettoyer_html(handler_final)}</code>")

    blocs.append(f"\n📝 <b>Message</b> :\n{nettoyer_html(message)}")
    if exception:
        blocs.append(f"\nType d'erreur : <code>{nettoyer_html(type(exception).__name__)}</code>")

    texte = "\n".join(blocs)
    if _envoyer_async(texte) is False:
        _gerer_echec_envoi(hash_cle)


def log_error(message: str, module: str = "BOT",
              user_context: dict[str, Any] | None = None,
              api_context: dict[str, Any] | None = None,
              db_context: dict[str, Any] | None = None,
              handler: str | None = None,
              exception: Exception | None = None,
              extra: dict[str, Any] | None = None) -> None:
    """Log une erreur minimale + alerte assainie à l'administration."""
    message = _masquer(str(message)[:240], user_context)
    journaliser_minimal("ERROR", module, message, handler, user_context, exception)

    hash_cle = _hash_erreur(module, message)
    if not _doit_envoyer(hash_cle):
        return

    date_str = datetime.now(TZ_KINSHASA).strftime("%d/%m/%Y à %H:%M:%S")
    handler_final = handler or _get_handler_depuis_stack() or "N/A"

    blocs = [
        f"🚨 <b>ERREUR DÉTECTÉE</b>\n",
        f"📅 {date_str} (Kinshasa)",
        f"🆔 <code>{hash_cle}</code>",
        f"📌 Module : <b>{nettoyer_html(module)}</b>",
    ]

    if handler_final != "N/A":
        blocs.append(f"🔧 Handler : <code>{nettoyer_html(handler_final)}</code>")

    blocs.append(f"\n📝 <b>Message</b> :\n{nettoyer_html(message)}")

    if exception:
        blocs.append(f"\nType d'erreur : <code>{nettoyer_html(type(exception).__name__)}</code>")

    texte = "\n".join(blocs)
    if _envoyer_async(texte) is False:
        _gerer_echec_envoi(hash_cle)


def log_critical(message: str, module: str = "BOT",
                 user_context: dict[str, Any] | None = None,
                 api_context: dict[str, Any] | None = None,
                 db_context: dict[str, Any] | None = None,
                 handler: str | None = None,
                 exception: Exception | None = None,
                 extra: dict[str, Any] | None = None) -> None:
    """Log une erreur critique (TOUJOURS envoyé, 3 fois, même en flood)."""
    message = _masquer(str(message)[:240], user_context)
    journaliser_minimal("CRITICAL", module, message, handler, user_context, exception)

    date_str = datetime.now(TZ_KINSHASA).strftime("%d/%m/%Y à %H:%M:%S")
    handler_final = handler or _get_handler_depuis_stack() or "N/A"

    blocs = [
        f"🚨🚨 <b>ERREUR CRITIQUE</b> 🚨🚨\n",
        f"📅 {date_str} (Kinshasa)",
        f"📌 Module : <b>{nettoyer_html(module)}</b>",
    ]

    if handler_final != "N/A":
        blocs.append(f"🔧 Handler : <code>{nettoyer_html(handler_final)}</code>")

    blocs.append(f"\n📝 <b>Message</b> :\n{nettoyer_html(message)}")

    if exception:
        blocs.append(f"\nType d'erreur : <code>{nettoyer_html(type(exception).__name__)}</code>")

    texte = "\n".join(blocs)

    # Envoi garanti (3 fois, espacé de 2s)
    for i in range(3):
        _envoyer_async(texte)
        time.sleep(2)


def log_canal_action(action: str, succes: bool, details: str = "",
                     user_context: dict[str, Any] | None = None) -> None:
    """Log spécifique pour les actions sur le canal."""
    statut = "SUCCES" if succes else "ECHEC"
    journaliser_minimal("INFO" if succes else "WARNING", "CANAL", f"{statut}: {action}", user_context=user_context)
    if not succes:
        log_error(
            message=f"Échec action canal : {action}",
            module="CANAL",
            user_context=user_context,
        )
