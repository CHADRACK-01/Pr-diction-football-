"""Navigation hiérarchique dans le clavier Telegram du bas."""

from __future__ import annotations

from copy import copy
from dataclasses import dataclass

import telebot

ITEMS_PER_PAGE = 8
NAVIGATION_BUTTONS = frozenset({
    "⬅️ Retour",
    "🏠 Menu principal",
    "◀️ Page précédente",
    "Page suivante ▶️",
})


@dataclass(frozen=True)
class MenuItem:
    label: str
    children: tuple[MenuItem, ...] = ()
    command: str | None = None
    feature_id: str | None = None
    catalogue: bool = False
    admin_only: bool = False


def _feuilles(
    labels: tuple[str, ...],
    *,
    admin_only: bool = False,
) -> tuple[MenuItem, ...]:
    return tuple(MenuItem(label, admin_only=admin_only) for label in labels)


_MENU_UTILISATEUR = (
    MenuItem("⚽ Pronostics", children=_feuilles((
        "⚽ Faire un Pronostic",
        "📅 Matchs du Jour",
        "🎟️ Coupons",
        "🏆 Top Affiches",
        "📜 Historique",
        "📊 Statistiques",
    ))),
    MenuItem("📊 Analyses", children=_feuilles((
        "🎲 Monte Carlo",
        "🔴 Derby",
        "📈 Elo Live",
        "📅 Fatigue",
        "🛡️ Anti-perte",
        "💸 Cash-out Partiel",
    ))),
    MenuItem("👤 Mon compte", children=_feuilles((
        "🔔 Notifications",
        "💎 Premium",
        "🤝 Parrainage",
        "🌍 Langue",
        "💎 Devise",
        "🔔 Activer les notifications",
        "🔕 Désactiver les notifications",
        "🆔 Mon identifiant Telegram",
    ))),
    MenuItem("🔐 Confidentialité", children=(
        MenuItem("🔐 Confidentialité et consentement", command="/confidentialite"),
        MenuItem("📤 Exporter mes données", command="/exporter_mes_donnees"),
        MenuItem("🗑️ Effacer mes données", command="/effacer_mes_donnees"),
    )),
    MenuItem("🎁 Engagement", children=_feuilles((
        "🎁 Bonus Quotidien",
        "🎡 Roue",
        "⭐ Mes XP",
        "🤝 Parrainage",
    ))),
    MenuItem("📖 Aide", children=(
        MenuItem("📖 Aide et commandes", command="/aide"),
        MenuItem("❓ FAQ", command="/faq"),
        MenuItem("📚 Glossaire", command="/glossaire"),
        MenuItem("🎓 Tutoriel", command="/tutoriel"),
        MenuItem("💡 Exemples de commandes", command="/exemples"),
        MenuItem("🧾 Mon bilan", command="/bilan"),
        MenuItem("💰 Calculer une mise", command="/mise"),
    )),
    MenuItem("Catalogue des fonctionnalités", catalogue=True),
)

_MENU_ADMIN_ITEMS = _feuilles(
    (
        "👑 Panneau Admin",
        "📊 Fiabilité",
        "🔍 Comparer",
        "⚽ Série",
        "💰 Cotes",
        "📈 Bankroll",
        "💸 Cash-out",
        "⚠️ Piège",
        "🌦️ Météo",
        "🎯 Favoris",
        "🎟️ Code Promo",
        "📊 Stats Admin",
        "🚨 Panique",
        "📸 Preuves",
        "🎟️ Codes",
        "🔧 Features",
        "💱 Taux",
    ),
    admin_only=True,
)
_MENU_ADMIN = MenuItem(
    "🛠️ Administration",
    children=_MENU_ADMIN_ITEMS + (
        MenuItem("⚙️ Commandes avancées", children=(
            MenuItem("📈 Configuration des taux", command="/taux", admin_only=True),
            MenuItem("🧪 Vérification QA", command="/qa", admin_only=True),
            MenuItem("✅ Activer une fonctionnalité", command="/activer", admin_only=True),
            MenuItem("⏸️ Désactiver une fonctionnalité", command="/desactiver", admin_only=True),
            MenuItem("🧠 État du modèle", command="/modele", admin_only=True),
            MenuItem("⬆️ Promouvoir le modèle", command="/modele_promouvoir", admin_only=True),
            MenuItem("↩️ Restaurer le modèle", command="/modele_rollback", admin_only=True),
            MenuItem("❌ Annuler une action admin", command="/annuler", admin_only=True),
        ), admin_only=True),
    ),
    admin_only=True,
)

_COMMANDES_PAR_LIBELLE = {
    "📖 Aide et commandes": "/aide",
    "❓ FAQ": "/faq",
    "📚 Glossaire": "/glossaire",
    "🎓 Tutoriel": "/tutoriel",
    "💡 Exemples de commandes": "/exemples",
    "🔔 Activer les notifications": "/notif_on",
    "🔕 Désactiver les notifications": "/notif_off",
    "🆔 Mon identifiant Telegram": "/myid",
}

_ETATS: dict[int, dict] = {}
_BOUTONS_VISIBLES: dict[int, dict[str, MenuItem | str]] = {}
_CATALOGUE: tuple[MenuItem, ...] | None = None


def _charger_catalogue() -> tuple[MenuItem, ...]:
    global _CATALOGUE
    if _CATALOGUE is None:
        from core.catalogue_fonctionnalites import obtenir_catalogue

        catalogue = obtenir_catalogue()
        groupes: dict[str, list[MenuItem]] = {}
        for feature_id, info in sorted(
            catalogue.items(), key=lambda element: int(element[0]),
        ):
            nom = f"#{int(feature_id):03d} {info['nom']}"[:64]
            groupes.setdefault(info["groupe"], []).append(
                MenuItem(nom, feature_id=feature_id),
            )
        _CATALOGUE = tuple(
            MenuItem(
                f"{groupe} ({len(features)})",
                children=tuple(features),
            )
            for groupe, features in sorted(groupes.items(), key=lambda item: item[0].casefold())
        )
    return _CATALOGUE


def _libelle_bouton(item: MenuItem) -> str:
    if item.catalogue:
        return "🗂️ Catalogue des fonctionnalités"
    if item.children:
        return f"📂 {item.label}"[:64]
    return item.label[:64]


def _items_menu(user_id: int) -> tuple[MenuItem, ...]:
    try:
        from users import est_administrateur

        est_admin = est_administrateur(user_id)
    except Exception:
        est_admin = False
    return _MENU_UTILISATEUR + ((_MENU_ADMIN,) if est_admin else ())


def _afficher_menu(user_id: int, page: int | None = None):
    etat = _ETATS.setdefault(user_id, {"pile": [_items_menu(user_id)], "pages": [0]})
    items = etat["pile"][-1]
    nombre_pages = max(1, (len(items) + ITEMS_PER_PAGE - 1) // ITEMS_PER_PAGE)
    page = etat["pages"][-1] if page is None else page
    page = max(0, min(page, nombre_pages - 1))
    etat["pages"][-1] = page

    debut = page * ITEMS_PER_PAGE
    visibles = items[debut:debut + ITEMS_PER_PAGE]
    boutons: dict[str, MenuItem | str] = {}
    markup = telebot.types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
    clavier = []
    for item in visibles:
        libelle = _libelle_bouton(item)
        boutons[libelle] = item
        clavier.append(telebot.types.KeyboardButton(libelle))
    if clavier:
        markup.add(*clavier)

    if len(etat["pile"]) > 1:
        boutons["⬅️ Retour"] = "back"
        markup.row(telebot.types.KeyboardButton("⬅️ Retour"))
    navigation_pages = []
    if page:
        boutons["◀️ Page précédente"] = "previous"
        navigation_pages.append(telebot.types.KeyboardButton("◀️ Page précédente"))
    if page + 1 < nombre_pages:
        boutons["Page suivante ▶️"] = "next"
        navigation_pages.append(telebot.types.KeyboardButton("Page suivante ▶️"))
    if navigation_pages:
        markup.row(*navigation_pages)

    boutons["🏠 Menu principal"] = "home"
    markup.add(telebot.types.KeyboardButton("🏠 Menu principal"))
    _BOUTONS_VISIBLES[user_id] = boutons
    return markup


def creer_clavier_principal(user_id: int | None = None):
    """Réinitialise la navigation et retourne le clavier racine de l'utilisateur."""
    identifiant = user_id or 0
    _ETATS[identifiant] = {"pile": [_items_menu(identifiant)], "pages": [0]}
    return _afficher_menu(identifiant)


def libelles_boutons_menu() -> frozenset[str]:
    """Retourne les libellés statiques du clavier pour le fallback historique."""
    items = list(_MENU_UTILISATEUR) + [_MENU_ADMIN]
    libelles = set(NAVIGATION_BUTTONS)
    while items:
        item = items.pop()
        libelles.add(_libelle_bouton(item))
        items.extend(item.children)
    return frozenset(libelles)


def enregistrer_navigation_handlers(bot) -> None:
    """Enregistre le routeur des rubriques, pages et fonctionnalités du catalogue."""

    def action_executable(action) -> bool:
        if isinstance(action, str):
            return True
        if not isinstance(action, MenuItem):
            return False
        if action.catalogue or action.children or action.feature_id:
            return True
        return bool(action.command or _COMMANDES_PAR_LIBELLE.get(action.label))

    def est_bouton_menu(message):
        if not (message.from_user and message.text):
            return False
        action = _BOUTONS_VISIBLES.get(message.from_user.id, {}).get(message.text)
        if action is not None:
            # Ne capturer que les boutons que ce routeur sait réellement
            # exécuter : les autres libellés doivent atteindre leurs handlers
            # dédiés au lieu d'être absorbés sans réponse.
            return action_executable(action)
        # Le clavier envoyé peut survivre à un redémarrage du bot : reconnaître
        # malgré tout les boutons de navigation pour pouvoir y répondre.
        return message.text in NAVIGATION_BUTTONS

    @bot.message_handler(func=est_bouton_menu)
    def traiter_navigation(message):
        user_id = message.from_user.id
        texte = message.text
        etat = _ETATS.get(user_id)
        boutons = _BOUTONS_VISIBLES.get(user_id, {})
        action = boutons.get(texte)
        if etat is None:
            # État perdu (redémarrage) : réafficher le clavier racine au lieu de
            # laisser l'utilisateur sans réponse ni clavier.
            markup = creer_clavier_principal(user_id)
            bot.send_message(message.chat.id, "🏠 Menu principal", reply_markup=markup)
            return
        if action is None:
            # Bouton périmé (page ou clavier précédent) : resynchroniser le
            # clavier avec le menu courant.
            markup = _afficher_menu(user_id)
            bot.send_message(message.chat.id, "🔄 Clavier actualisé", reply_markup=markup)
            return

        if action == "home":
            markup = creer_clavier_principal(user_id)
            bot.send_message(message.chat.id, "🏠 Menu principal", reply_markup=markup)
            return
        if action == "back":
            etat["pile"].pop()
            etat["pages"].pop()
            markup = _afficher_menu(user_id)
            bot.send_message(message.chat.id, "⬅️ Retour", reply_markup=markup)
            return
        if action == "previous":
            markup = _afficher_menu(user_id, etat["pages"][-1] - 1)
            bot.send_message(message.chat.id, "◀️ Page précédente", reply_markup=markup)
            return
        if action == "next":
            markup = _afficher_menu(user_id, etat["pages"][-1] + 1)
            bot.send_message(message.chat.id, "Page suivante ▶️", reply_markup=markup)
            return

        item = action
        if not isinstance(item, MenuItem):
            return
        if item.admin_only:
            from users import est_administrateur

            if not est_administrateur(user_id):
                bot.reply_to(message, "⛔ Cette rubrique est réservée aux administrateurs.")
                return

        if item.catalogue:
            etat["pile"].append(_charger_catalogue())
            etat["pages"].append(0)
            markup = _afficher_menu(user_id)
            bot.send_message(
                message.chat.id,
                "🗂️ Catalogue — choisissez une catégorie :",
                reply_markup=markup,
            )
            return

        if item.children:
            etat["pile"].append(item.children)
            etat["pages"].append(0)
            markup = _afficher_menu(user_id)
            bot.send_message(
                message.chat.id,
                f"📂 {item.label}",
                reply_markup=markup,
            )
            return

        if item.feature_id:
            commande = f"/runtime700 {item.feature_id}"
        else:
            commande = item.command or _COMMANDES_PAR_LIBELLE.get(item.label)
        if commande:
            commande_message = copy(message)
            commande_message.text = commande
            bot.process_new_messages([commande_message])


