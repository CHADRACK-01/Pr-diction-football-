from types import SimpleNamespace

import pytest

from telegram_bot import consultation_handlers as handlers


BAD_HOME = '<b>Home & Co</b>'
BAD_AWAY = 'Away & <i>United</i>'
SAFE_HOME = '&lt;b&gt;Home &amp; Co&lt;/b&gt;'
SAFE_AWAY = 'Away &amp; &lt;i&gt;United&lt;/i&gt;'


class FakeBot:
    def __init__(self):
        self.callbacks = {}
        self.replies = []

    def message_handler(self, commands):
        def register(callback):
            self.callbacks[commands[0]] = callback
            return callback
        return register

    def reply_to(self, message, text, **kwargs):
        self.replies.append((text, kwargs))


def run_handler(register, command, text):
    bot = FakeBot()
    register(bot)
    bot.callbacks[command](SimpleNamespace(text=text, from_user=SimpleNamespace(id=123)))
    return bot.replies


def html_replies(replies):
    return [text for text, kwargs in replies if kwargs.get("parse_mode") == "HTML"]


def test_serie_escapes_team_in_progress_and_formatted_result(monkeypatch):
    monkeypatch.setattr(handlers, "calculer_serie_equipe", lambda team: {"serie": 1, "type": "victoire"})
    replies = run_handler(handlers.enregistrer_momentum_handlers, "serie", f"/serie {BAD_HOME}")
    rendered = "\n".join(html_replies(replies))
    assert SAFE_HOME in rendered
    assert BAD_HOME not in rendered
    assert "<b>" in rendered and "</b>" in rendered


def test_piege_escapes_teams_and_free_result_text(monkeypatch):
    monkeypatch.setattr(handlers, "detecter_piege", lambda *_: {"est_piege": True, "raison": "Résultat <script>&"})
    replies = run_handler(handlers.enregistrer_pieges_handlers, "piege", f"/piege {BAD_HOME} vs {BAD_AWAY}")
    rendered = "\n".join(html_replies(replies))
    assert SAFE_HOME in rendered and SAFE_AWAY in rendered
    assert "Résultat &lt;script&gt;&amp;" in rendered
    assert "<b>ATTENTION : MATCH PIÈGE</b>" in rendered
    assert "<script>" not in rendered


def test_comparer_escapes_team_in_progress_and_stats(monkeypatch):
    monkeypatch.setattr(handlers, "analyser_domicile_exterieur", lambda _: {
        "nom": BAD_HOME,
        "domicile": {"total": 1, "victoires": 1, "nuls": 0, "defaites": 0, "taux_victoire": 100},
        "exterieur": {"total": 1, "victoires": 0, "nuls": 1, "defaites": 0, "taux_victoire": 0},
    })
    replies = run_handler(handlers.enregistrer_comparateur_handlers, "comparer", f"/comparer {BAD_HOME}")
    rendered = "\n".join(html_replies(replies))
    assert rendered.count(SAFE_HOME) >= 2
    assert BAD_HOME not in rendered


def test_meteo_escapes_both_teams(monkeypatch):
    monkeypatch.setattr(handlers, "obtenir_ville_equipe", lambda _: "Paris")
    monkeypatch.setattr(handlers, "obtenir_meteo_reelle", lambda _: {
        "ville": "Paris", "fiable": False, "temperature": 0, "humidite": 0, "condition": "Inconnue",
    })
    replies = run_handler(handlers.enregistrer_meteo_handlers, "meteo", f"/meteo {BAD_HOME} vs {BAD_AWAY}")
    rendered = "\n".join(html_replies(replies))
    assert SAFE_HOME in rendered and SAFE_AWAY in rendered
    assert BAD_HOME not in rendered and BAD_AWAY not in rendered
    assert "<b>MÉTÉO DU MATCH</b>" in rendered


def test_cotes_escapes_teams_in_progress_and_formatted_result(monkeypatch):
    monkeypatch.setattr(handlers, "get_cotes_match", lambda *_: [])
    away_team = 'Away&<i>United</i>'
    safe_away_team = 'Away&amp;&lt;i&gt;United&lt;/i&gt;'
    replies = run_handler(handlers.enregistrer_bookmakers_handlers, "cotes", f"/cotes {BAD_HOME} vs {away_team}")
    rendered = "\n".join(html_replies(replies))
    assert SAFE_HOME in rendered and safe_away_team in rendered
    assert BAD_HOME not in rendered and away_team not in rendered


def test_cashout_escapes_teams_in_progress_and_formatted_result(monkeypatch):
    monkeypatch.setattr(handlers, "get_cote_actuelle", lambda *_: 2.1)
    monkeypatch.setattr(handlers, "simuler_cashout", lambda *_: {"montant_cashout": 100, "benefice_net": 0})
    replies = run_handler(handlers.enregistrer_cashout_handlers, "cashout", f"/cashout {BAD_HOME} vs {BAD_AWAY} 50 2.00")
    rendered = "\n".join(html_replies(replies))
    assert SAFE_HOME in rendered and SAFE_AWAY in rendered
    assert BAD_HOME not in rendered and BAD_AWAY not in rendered
    assert "<b>Cash-out" in rendered


def test_favorites_listing_escapes_saved_team_names(monkeypatch):
    monkeypatch.setattr(handlers, "lister_favoris", lambda _: [BAD_HOME])
    replies = run_handler(handlers.enregistrer_favoris_handlers, "favoris", "/favoris")
    rendered = "\n".join(html_replies(replies))
    assert SAFE_HOME in rendered
    assert BAD_HOME not in rendered
    assert "<b>TES ÉQUIPES FAVORITES</b>" in rendered
