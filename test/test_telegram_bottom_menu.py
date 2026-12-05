"""Tests de navigation et de couverture du clavier Telegram hiérarchique."""

from types import SimpleNamespace

from telegram_bot import bottom_menu


class FauxBot:
    def __init__(self):
        self.handlers = []
        self.messages = []
        self.commandes = []

    def message_handler(self, func=None, **kwargs):
        def decorateur(handler):
            self.handlers.append((func, handler))
            return handler

        return decorateur

    def send_message(self, chat_id, texte, **kwargs):
        self.messages.append((texte, kwargs))

    def reply_to(self, message, texte, **kwargs):
        self.messages.append((texte, kwargs))

    def process_new_messages(self, messages):
        self.commandes.extend(message.text for message in messages)


def _cliquer(bot, user_id, texte):
    predicate, handler = bot.handlers[0]
    message = SimpleNamespace(
        text=texte,
        from_user=SimpleNamespace(id=user_id),
        chat=SimpleNamespace(id=user_id),
    )
    assert predicate(message)
    handler(message)


def _initialiser(monkeypatch, user_id=123):
    import users

    monkeypatch.setattr(users, "est_administrateur", lambda _: False)
    bottom_menu._ETATS.clear()
    bottom_menu._BOUTONS_VISIBLES.clear()
    bottom_menu._CATALOGUE = None
    bot = FauxBot()
    bottom_menu.enregistrer_navigation_handlers(bot)
    bottom_menu.creer_clavier_principal(user_id)
    return bot


def test_catalogue_700_est_parcourable_et_lance_le_routeur_de_statut(monkeypatch):
    user_id = 123
    bot = _initialiser(monkeypatch, user_id)
    boutons = bottom_menu._BOUTONS_VISIBLES[user_id]
    entree_catalogue = next(
        label for label, item in boutons.items()
        if isinstance(item, bottom_menu.MenuItem) and item.catalogue
    )
    _cliquer(bot, user_id, entree_catalogue)

    fonctionnalites_visitees = set()
    while True:
        boutons_categories = dict(bottom_menu._BOUTONS_VISIBLES[user_id])
        categories = [
            label for label, item in boutons_categories.items()
            if isinstance(item, bottom_menu.MenuItem) and item.children
        ]
        for categorie in categories:
            _cliquer(bot, user_id, categorie)
            while True:
                boutons_fonctions = dict(bottom_menu._BOUTONS_VISIBLES[user_id])
                for label, item in boutons_fonctions.items():
                    if isinstance(item, bottom_menu.MenuItem) and item.feature_id:
                        assert len(label) <= 64
                        fonctionnalites_visitees.add(item.feature_id)
                        _cliquer(bot, user_id, label)

                if "Page suivante ▶️" not in bottom_menu._BOUTONS_VISIBLES[user_id]:
                    break
                _cliquer(bot, user_id, "Page suivante ▶️")
            _cliquer(bot, user_id, "⬅️ Retour")

        if "Page suivante ▶️" not in bottom_menu._BOUTONS_VISIBLES[user_id]:
            break
        _cliquer(bot, user_id, "Page suivante ▶️")

    assert fonctionnalites_visitees == {str(feature_id) for feature_id in range(1, 701)}
    assert set(bot.commandes) == {f"/runtime700 {feature_id}" for feature_id in fonctionnalites_visitees}


def test_clavier_utilisateur_n_affiche_pas_les_rubriques_admin(monkeypatch):
    user_id = 456
    _initialiser(monkeypatch, user_id)

    labels = bottom_menu._BOUTONS_VISIBLES[user_id]
    clavier = bottom_menu.creer_clavier_principal(user_id)

    assert not any(
        isinstance(item, bottom_menu.MenuItem) and item.admin_only
        for item in labels.values()
    )
    assert "🏠 Menu principal" in labels
    assert max(len(ligne) for ligne in clavier.keyboard) <= 2


def test_sous_menu_aide_dispatch_vers_une_commande_existante(monkeypatch):
    user_id = 654
    bot = _initialiser(monkeypatch, user_id)
    aide = next(
        label for label, item in bottom_menu._BOUTONS_VISIBLES[user_id].items()
        if isinstance(item, bottom_menu.MenuItem) and item.label == "📖 Aide"
    )
    _cliquer(bot, user_id, aide)
    faq = next(
        label for label, item in bottom_menu._BOUTONS_VISIBLES[user_id].items()
        if isinstance(item, bottom_menu.MenuItem) and item.command == "/faq"
    )

    _cliquer(bot, user_id, faq)

    assert bot.commandes == ["/faq"]


def test_rubrique_admin_reverifie_les_droits_avant_execution(monkeypatch):
    import users

    user_id = 789
    monkeypatch.setattr(users, "est_administrateur", lambda _: True)
    bottom_menu._ETATS.clear()
    bottom_menu._BOUTONS_VISIBLES.clear()
    bot = FauxBot()
    bottom_menu.enregistrer_navigation_handlers(bot)
    bottom_menu.creer_clavier_principal(user_id)

    admin = next(
        label for label, item in bottom_menu._BOUTONS_VISIBLES[user_id].items()
        if isinstance(item, bottom_menu.MenuItem) and item.admin_only
    )
    _cliquer(bot, user_id, admin)
    monkeypatch.setattr(users, "est_administrateur", lambda _: False)

    bouton_admin = next(
        label for label, item in bottom_menu._BOUTONS_VISIBLES[user_id].items()
        if isinstance(item, bottom_menu.MenuItem) and item.admin_only
    )
    _cliquer(bot, user_id, bouton_admin)

    assert not bot.commandes
    assert any("réservée" in texte for texte, _ in bot.messages)
