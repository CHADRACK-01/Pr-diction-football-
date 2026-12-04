"""Régression : ne jamais exposer l'historique global comme historique personnel."""

from types import SimpleNamespace


def test_utilisateur_a_ne_voit_pas_historique_global_ni_donnees_de_b(monkeypatch):
    from telegram_bot.handlers import historique

    # Représente les lignes globales de resultats_pronostics : le schéma
    # historique ne leur associe aucun identifiant Telegram propriétaire.
    lignes_globales = [
        ("2026-12-01", "Match privé A", "Equipe", "1X", "2-0", 1),
        ("2026-12-02", "Match privé B", "Equipe", "X2", "0-1", 0),
    ]
    lectures = []

    class FauxBot:
        def message_handler(self, **_kwargs):
            return lambda callback: callback

        def reply_to(self, message, texte, **_kwargs):
            message.reponse = texte

    def ne_pas_lire_la_table():
        lectures.append(True)
        return lignes_globales

    monkeypatch.setattr(historique, "get_connection", ne_pas_lire_la_table, raising=False)
    monkeypatch.setattr(historique, "get_langue", lambda _user_id: "fr")
    handler = historique.enregistrer_historique_handlers(FauxBot())

    message_a = SimpleNamespace(from_user=SimpleNamespace(id=101), text="📜 Historique")
    handler(message_a)

    assert "indisponible" in message_a.reponse
    assert "Match privé A" not in message_a.reponse
    assert "Match privé B" not in message_a.reponse
    assert lectures == []


def test_utilisateur_b_ne_voit_pas_historique_global_ni_donnees_de_a(monkeypatch):
    from telegram_bot.handlers import historique

    lectures = []

    class FauxBot:
        def message_handler(self, **_kwargs):
            return lambda callback: callback

        def reply_to(self, message, texte, **_kwargs):
            message.reponse = texte

    monkeypatch.setattr(
        historique,
        "get_connection",
        lambda: lectures.append("lecture interdite"),
        raising=False,
    )
    monkeypatch.setattr(historique, "get_langue", lambda _user_id: "fr")
    handler = historique.enregistrer_historique_handlers(FauxBot())

    message_b = SimpleNamespace(from_user=SimpleNamespace(id=202), text="📜 Historique")
    handler(message_b)

    assert "indisponible" in message_b.reponse
    assert "Match privé A" not in message_b.reponse
    assert "Match privé B" not in message_b.reponse
    assert lectures == []
